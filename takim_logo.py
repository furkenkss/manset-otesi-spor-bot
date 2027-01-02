"""Takım logoları: takımla ilgili her paylaşımda kulübün orijinal logosu görünsün (kullanıcı kuralı 22.12.2026).

- `get(ad)`: takım adından logo (Türkçe, ESPN ve Maçkolik yazımları). Kimlikler `assets/takim_logolari.json` içinde
  (ESPN takım listelerinden bir kez çıkarıldı); maç verisiyle gelen adresler `register` ile eklenir.
- `teams_in(metin)`: haber başlığında geçen kulüpler. Yalnız bilinen kulüp listesi: yanlış logo, logosuzluktan kötüdür.
- Logo inmezse None döner, çağıran kart logosuz ya da baş harfle çizilir; hiçbir hata paylaşımı durdurmaz.
Yeni takım kartı/video eklerken bu modülü kullan.
"""
from __future__ import annotations

import json
import re
import unicodedata
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageChops, ImageDraw

import tr_names

_INDEX_PATH = Path(__file__).resolve().parent / "assets" / "takim_logolari.json"
_URLS = {"futbol": "https://a.espncdn.com/i/teamlogos/soccer/500/{}.png",
         "nba": "https://a.espncdn.com/i/teamlogos/nba/500/{}.png"}
TIMEOUT = (4, 8)
MAX_FAILS = 4          # art arda bu kadar bağlantı hatasında bu tur başka logo denenmez (tur uzamasın)
PLATE = (238, 241, 246)  # logonun arkasındaki açık disk: koyu logo lacivert zeminde kaybolmasın

_index: dict | None = None
_extra: dict = {"futbol": {}, "nba": {}}
_cache: dict = {}
_fails = 0


def fold(text: str) -> str:
    """Küçük harf, Türkçe/aksanlı harfler ASCII; boşluk ve noktalama korunur."""
    s = (text or "").translate(tr_names._FOLD).replace("ø", "o").replace("Ø", "o").replace("ß", "ss")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(name))


def _load() -> dict:
    global _index
    if _index is None:
        try:
            _index = json.loads(_INDEX_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"Takım logo listesi okunamadı: {exc}")
            _index = {}
    return _index


def register(name: str, url: str, sport: str = "futbol") -> None:
    """Maç verisiyle gelen logo adresi. Listedeki kimlik önceliklidir."""
    k = key(name)
    if k and str(url or "").startswith("http"):
        _extra[sport].setdefault(k, url)


def register_backup(name: str, url: str, sport: str = "futbol") -> None:
    """Kayıtlı adres inmiyorsa (Maçkolik GitHub'a 403) yerine geçecek logo adresi."""
    if str(url or "").startswith("http") and get(name, sport) is None:
        _extra[sport][key(name)] = url


def alias(short: str, full: str, sport: str = "futbol") -> None:
    """Kartta kısaltılmış yazılan ad da aynı logoyu bulsun."""
    if key(short) != key(full) and not url(short, sport):
        register(short, url(full, sport), sport)


def url(name: str, sport: str = "futbol") -> str:
    """Logo adresi ya da ''. Yalnız tam ad eşleşir (sondaki FK/SK/BB gibi ekler önemsiz); tahmin yok."""
    k = key(name)
    idx = _load().get(sport) or {}
    cands = [k]
    if sport == "futbol":
        base = re.sub(r"[\s.]+(?:f\.?k|s\.?k|j\.?k|f\.?c|a\.?s|bb|c\.?f)\.?$", "", fold(name).strip())
        cands.append(key(base))
    for c in cands:
        if len(c) < 3:
            continue
        if c in idx:
            return _URLS[sport].format(idx[c])
        if c in _extra[sport]:
            return _extra[sport][c]
    return ""


def fetch(link: str) -> Image.Image | None:
    """Adresteki logo (RGBA, boş kenarları kırpılmış). Aynı turda her adres bir kez istenir."""
    global _fails
    if not str(link or "").startswith("http"):
        return None
    if link not in _cache:
        if _fails >= MAX_FAILS:
            return None
        _cache[link] = None
        try:
            r = requests.get(link, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
            _fails = 0
            if r.status_code == 200 and len(r.content) > 500:
                img = Image.open(BytesIO(r.content)).convert("RGBA")
                box = img.getchannel("A").getbbox()
                if box:
                    _cache[link] = img.crop(box)
            if _cache[link] is None:
                print(f"Takım logosu kullanılamadı (HTTP {r.status_code}): {link}")
        except Exception as exc:
            _fails += 1
            print(f"Takım logosu inmedi: {link} ({str(exc)[:80]})")
    logo = _cache[link]
    return logo.copy() if logo is not None else None


def get(name: str, sport: str = "futbol") -> Image.Image | None:
    first = url(name, sport)
    logo = fetch(first)
    if logo is None:
        # Listedeki adres inmiyor (ESPN'de Eskişehirspor 404): maç verisiyle gelen adres denenir
        other = _extra[sport].get(key(name), "")
        if other != first:
            logo = fetch(other)
    return logo


def get_nba(name: str) -> Image.Image | None:
    return get(name, "nba")


def pair(home: str, away: str, sport: str = "futbol") -> tuple | None:
    """Maçın iki logosu. Biri yoksa ona baş harf rozeti (24.12.2026: Eskişehirspor logosu inmeyince Beşiktaş'ınki de
    çıkmamıştı); ikisi de yoksa None."""
    h, a = get(home, sport), get(away, sport)
    if h is None and a is None:
        return None
    return (h if h is not None else initials_logo(home), a if a is not None else initials_logo(away))


def crest(logo: Image.Image, size: int, plate: bool = True) -> Image.Image:
    """size x size saydam görsel: açık disk üstünde logo (kenarları yumuşak)."""
    k = 3
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if plate:
        m = Image.new("L", (size * k, size * k), 0)
        ImageDraw.Draw(m).ellipse([0, 0, size * k - 1, size * k - 1], fill=255)
        out.paste(PLATE + (255,), (0, 0), m.resize((size, size), Image.Resampling.LANCZOS))
    lg = logo.convert("RGBA")
    # Köşegen diske sığsın: kare logonun köşesi taşmasın
    f = size * (0.84 if plate else 1.0) / ((lg.width ** 2 + lg.height ** 2) ** 0.5 if plate else max(lg.size))
    lg = lg.resize((max(1, round(lg.width * f)), max(1, round(lg.height * f))), Image.Resampling.LANCZOS)
    out.alpha_composite(lg, ((size - lg.width) // 2, (size - lg.height) // 2))
    return out


def paste(img: Image.Image, logo: Image.Image | None, cx: float, cy: float, size: int, alpha: float = 1.0) -> bool:
    """Logoyu diskiyle (cx, cy) merkezine yapıştırır (RGB ya da RGBA görsel). Logo yoksa False."""
    if logo is None or alpha <= 0.01:
        return False
    c = logo if logo.info.get("crest") == size else crest(logo, size)
    x, y = int(round(cx - size / 2)), int(round(cy - size / 2))
    if alpha < 0.995:
        c = c.copy()
        c.putalpha(ImageChops.multiply(c.getchannel("A"), Image.new("L", c.size, int(255 * alpha))))
    if img.mode == "RGBA":
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        layer.paste(c, (x, y))
        img.alpha_composite(layer)
    else:
        img.paste(c, (x, y), c)
    return True


def ready(logo: Image.Image | None, size: int) -> Image.Image | None:
    """Videoda her karede yeniden küçültülmesin diye hazır disk."""
    if logo is None:
        return None
    c = crest(logo, size)
    c.info["crest"] = size
    return c


# ---------------------------------------------------------------- haber başlığından kulüp
# (başlıkta aranan yazım, logo adı, spor). Şehir ya da sıradan sözcükle karışan tek kelimelik adlar (Lens, Como, Heat,
# Magic, Kings) bilerek yok.
_NEWS = [(n, n, "futbol") for n in (
    "Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor", "Başakşehir", "Samsunspor", "Göztepe", "Eyüpspor", "Kasımpaşa",
    "Konyaspor", "Alanyaspor", "Antalyaspor", "Kayserispor", "Sivasspor", "Gençlerbirliği", "Kocaelispor", "Gaziantep FK",
    "Çaykur Rizespor", "Rizespor", "Fatih Karagümrük", "Karagümrük", "Erzurumspor", "Amedspor", "Çorum FK", "Bodrum FK",
    "Hatayspor", "Adana Demirspor", "Ankaragücü", "Bursaspor", "Pendikspor", "İstanbulspor", "Ümraniyespor", "Denizlispor",
    "Giresunspor",
    "Real Madrid", "Barcelona", "Atletico Madrid", "Athletic Bilbao", "Villarreal", "Real Sociedad", "Real Betis",
    "Manchester City", "Manchester United", "Liverpool", "Arsenal", "Chelsea", "Tottenham", "Newcastle United", "Newcastle",
    "Aston Villa", "Everton", "Leeds United", "Norwich City", "West Ham", "Nottingham Forest", "Crystal Palace",
    "Bayern Münih", "Bayern Munich", "Bayern", "Borussia Dortmund", "Dortmund", "Bayer Leverkusen", "Leverkusen",
    "Eintracht Frankfurt", "RB Leipzig", "Borussia Mönchengladbach",
    "Juventus", "Inter Miami", "Inter", "Milan", "Napoli", "Roma", "Lazio", "Atalanta", "Fiorentina",
    "Paris Saint-Germain", "PSG", "Marsilya", "Marseille", "Monaco", "Ajax", "PSV", "Feyenoord", "Benfica", "Porto",
    "Sporting Lizbon", "Celtic", "Olympiakos", "Panathinaikos", "Club Brugge", "Al Nassr", "Al Hilal", "Shakhtar Donetsk")]
_NEWS += [(n, full, "nba") for n, full in (
    ("Houston Rockets", "Houston Rockets"), ("Rockets", "Houston Rockets"), ("Los Angeles Lakers", "Los Angeles Lakers"),
    ("Lakers", "Los Angeles Lakers"), ("Golden State Warriors", "Golden State Warriors"), ("Warriors", "Golden State Warriors"),
    ("Boston Celtics", "Boston Celtics"), ("Celtics", "Boston Celtics"), ("Milwaukee Bucks", "Milwaukee Bucks"),
    ("Bucks", "Milwaukee Bucks"), ("Denver Nuggets", "Denver Nuggets"), ("Nuggets", "Denver Nuggets"),
    ("New York Knicks", "New York Knicks"), ("Knicks", "New York Knicks"), ("LA Clippers", "LA Clippers"),
    ("Clippers", "LA Clippers"), ("Dallas Mavericks", "Dallas Mavericks"), ("Mavericks", "Dallas Mavericks"),
    ("Cleveland Cavaliers", "Cleveland Cavaliers"), ("Cavaliers", "Cleveland Cavaliers"),
    ("Minnesota Timberwolves", "Minnesota Timberwolves"), ("Timberwolves", "Minnesota Timberwolves"),
    ("Oklahoma City Thunder", "Oklahoma City Thunder"), ("Miami Heat", "Miami Heat"), ("Chicago Bulls", "Chicago Bulls"),
    ("Phoenix Suns", "Phoenix Suns"), ("San Antonio Spurs", "San Antonio Spurs"), ("San Antonio", "San Antonio Spurs"),
    ("Washington Wizards", "Washington Wizards"), ("Wizards", "Washington Wizards"), ("Philadelphia 76ers", "Philadelphia 76ers"),
    ("Orlando Magic", "Orlando Magic"), ("Toronto Raptors", "Toronto Raptors"), ("Sacramento Kings", "Sacramento Kings"),
    ("Atlanta Hawks", "Atlanta Hawks"), ("Brooklyn Nets", "Brooklyn Nets"), ("Detroit Pistons", "Detroit Pistons"))]
_NEWS_MAP = {fold(n): (full, sp) for n, full, sp in _NEWS}
_NEWS_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(re.escape(n) for n in sorted(_NEWS_MAP, key=len, reverse=True)) + r")"
    r"(?:l[iu](?:lar|ler)?)?(?![a-z0-9])"
    # Kulüp değil ilçe, okul, şehir, stat adı ya da başka kulüp
    r"(?!\s+(?:univers|lise|beledi|ilce|kaymakam|meydan|adasi|sahil|iskele|stad|fatih terim|grand prix|gp\b|turu?\b|gezi))")
_CASE_WORDS = {"inter", "milan", "roma", "porto", "monaco", "celtic"}  # küçük harfle yazılmışsa kulüp sayılmaz


# Kişi adı da olan kulüp adları ("Milan Skriniar", "Everton Ribeiro"; 26.12.2026: Skriniar haberine AC Milan logosu çıktı).
# Ardından büyük harfli bir soyadı geliyorsa kişidir; kulüpten söz eden devam sözcükleri (ve başka kulüp adı) hariç.
_PERSON_FIRST_RE = re.compile(r"(?<!\w)(?<!AC )(Milan|M[Iİ]LAN|Everton|EVERTON)[ \t]+(?=([^\W\d_]+))")
_CLUB_NEXT = ("derbi", "kulub", "kulup", "teknik", "mac", "forvet", "yildiz", "transfer", "taraftar", "yonetim", "forma",
              "baskan", "cephe", "serie", "sampiyon", "avrupa", "uefa", "lig", "kupa", "defans", "kaleci", "futbolcu",
              "oyuncu", "golcu", "stoper", "kanat", "orta", "efsane", "kadro", "deplasman", "galibiyet")


def without_person_names(text: str) -> str:
    """Kulüp aranacak metinden kişi adı olan "Milan"/"Everton"u ve "Inter Milan"daki fazladan "Milan"ı çıkarır."""
    src = unicodedata.normalize("NFC", text or "")
    src = re.sub(r"(?<!\w)(Inter|INTER) (?:Milan|M[Iİ]LAN)(?!\w)", r"\1", src)

    def drop(m):
        nxt = m.group(2)
        low = fold(nxt)
        if not nxt[0].isupper() or low in _NEWS_MAP or low.startswith(_CLUB_NEXT):
            return m.group(0)
        return ""

    return _PERSON_FIRST_RE.sub(drop, src)


def teams_in(text: str, limit: int = 3) -> list:
    """Metinde adı geçen kulüpler, geçiş sırasıyla: [(ad, spor)]. Aynı logo bir kez."""
    src = without_person_names(text)
    low = fold(src)
    same = len(low) == len(src)
    out, seen = [], set()
    for m in _NEWS_RE.finditer(low):
        n = m.group(1)
        if n in _CASE_WORDS and same and not src[m.start()].isupper():
            continue
        full, sp = _NEWS_MAP[n]
        link = url(full, sp)
        if link and link not in seen:
            seen.add(link)
            out.append((full, sp))
    return out[:limit]


# Özetten yalnız haberdeki kişinin kendi kulübü alınır; rakip ya da eski takım logosu yanlış olur
# ("Chicago Bulls karşısında 18 sayı attı" haberinde Bulls logosu çıkmamalı)
_OWN_RE = re.compile(r"^(?:l[iu]\b|['’]?\s*(?:(?:n?[iu]n)\s+)?(?:[a-z0-9]+\s+){0,2}"
                     r"(?:yildizi|futbolcusu|oyuncusu|kaptani|kalecisi|golcusu|teknik direktoru|bas antrenoru|baskani|formasi giyen)\b)")


def news_logos(title: str, summary: str = "", limit: int = 3) -> list:
    """Haber kartı için logolar: başlıktaki kulüpler; başlıkta yoksa özette kişinin kendi kulübü olarak anılan tek kulüp."""
    teams = teams_in(title, limit)
    if not teams and len(teams_in(summary, 3)) == 1:
        low = fold(without_person_names(summary))
        for m in _NEWS_RE.finditer(low):
            before = low[max(0, m.start() - 12):m.start()]
            if _OWN_RE.search(low[m.end(1):]) and not re.search(r"\b(?:eski|rakip)\s+$", before):
                teams = [_NEWS_MAP[m.group(1)]]
                break
    return [lg for lg in (get(n, sp) for n, sp in teams) if lg is not None]


def paste_row(img: Image.Image, logos: list, right: int, cy: int, size: int, gap: int = 12) -> int:
    """Logoları sağa yaslı yan yana çizer; soldaki boş x sınırını döner."""
    x = right
    for lg in reversed(logos):
        paste(img, lg, x - size / 2, cy, size)
        x -= size + gap
    return x


def initials(name: str) -> str:
    words = [w for w in re.split(r"[\s\-_/.]+", str(name or "")) if any(c.isalpha() for c in w)]
    if not words:
        return "?"
    return tr_names.tr_upper(words[0][:3] if len(words) == 1 else words[0][0] + words[1][0])


def _plate_initials(name: str, size: int) -> Image.Image:
    """Logosu hiçbir kaynakta olmayan kulüp (alt lig rakibi) için aynı boyda disk: satır tek taraflı kalmasın."""
    from sports_cards import _font
    k = 3
    m = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(m)
    d.ellipse([0, 0, size * k - 1, size * k - 1], fill=PLATE + (255,))
    txt = initials(name)
    d.text((size * k // 2, size * k // 2), txt, font=_font(int(size * k * (0.34 if len(txt) > 2 else 0.42)), True),
           fill=(30, 41, 59, 255), anchor="mm")
    return m.resize((size, size), Image.Resampling.LANCZOS)


def initials_logo(name: str, size: int = 200) -> Image.Image:
    """Kendi diskini çizen kartlar için: yalnız harfler (saydam zemin)."""
    from sports_cards import _font
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((size // 2, size // 2), initials(name), font=_font(int(size * 0.42), True), fill=(30, 41, 59, 255), anchor="mm")
    return im


def match_crests(home: str, away: str, size: int, sport: str = "futbol") -> tuple | None:
    """Maç satırı için iki hazır disk. İkisinin de logosu yoksa None; yalnız biri yoksa ona baş harfli disk."""
    logos = [get(home, sport), get(away, sport)]
    if logos[0] is None and logos[1] is None:
        return None
    out = []
    for lg, name in zip(logos, (home, away)):
        c = ready(lg, size) if lg is not None else _plate_initials(name, size)
        c.info["crest"] = size
        out.append(c)
    return tuple(out)


def split_match(text: str) -> tuple[str, str]:
    """'Galatasaray-Paris Saint-Germain' -> iki takım adı. Adın içinde tire olabilir: iki yanı da tanınan bölme seçilir."""
    parts = [p.strip() for p in str(text or "").split("-")]
    if len(parts) < 2:
        return "", ""
    best = None
    for i in range(1, len(parts)):
        h, a = "-".join(parts[:i]), "-".join(parts[i:])
        n = bool(url(h)) + bool(url(a))
        if best is None or n > best[0]:
            best = (n, h, a)
    return best[1], best[2]
