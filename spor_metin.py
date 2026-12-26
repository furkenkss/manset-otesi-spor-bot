"""Spor kart metni editörü: bilgiyi saklamayan başlık/özet.

Üç görev (hepsi kural tabanlı; yalnız kapalı ifade çözülemezse tur başına EN ÇOK 1 Gemini isteği):
 S1  Kapalı ifade açıcı: "8 gol yiyen takım", "yıldız futbolcu", "ünlü teknik direktör", "konuk takım", "o isim" gibi
     başlık kalıplarını özet/gövdedeki gerçek isimle değiştirir. İsim bulunamazsa haber ATLANIR (link işaretlenir).
     Sansasyon temizliği (olay istek, flaş, ünlem...) `neutral_headline` ile yapılır (bot.py'de önce o çalışır).
 S2  Skorsuz maç başlığı: sonuç bildiren ama skoru olmayan başlığı ESPN'in son 36 saatteki biten maçlarıyla
     eşleştirip "... : Trabzonspor 5-0 Kayserispor" biçiminde zenginleştirir; golcü/dakika özet başına eklenir.
     Eşleşme yok ya da birden çok aday varsa haber ATLANIR.
 S5  "Puan durumuna etkisi": Süper Lig sonucu haberinde tek satır ("Bu sonuçla X 32 puanla 3. sıraya yükseldi.").
     Tablo maçı içermiyorsa (ya da emin olunamıyorsa) satır basılmaz.

Ağ/anahtar bu modülde değil: bot.py `fetch_scoreboard`, `fetch_standings`, `generate` işlevlerini verir (testte sahte).
Hata durumunda bot.py güvenli tarafta kalır (yayını bozmaz).
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

import tr_names
import neutral_headline as _nh
import takim_logo

# ----------------------------------------------------------------------------
# Ortak yardımcılar
# ----------------------------------------------------------------------------
STATE = {"closed_calls": 0}          # tur başına Gemini bütçesi (süreç = bir tur)
MAX_CLOSED_GEMINI_CALLS = 1
_EV_CACHE: dict = {}
_ST_CACHE: dict = {}

_FOLD = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                       "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u"})


def reset_state() -> None:
    STATE["closed_calls"] = 0
    _EV_CACHE.clear()
    _ST_CACHE.clear()


def _fold(s: str) -> str:
    """ASCII'ye indirgenmiş küçük harf; harf/rakam dışı her şey tek boşluk."""
    s = (s or "").translate(_FOLD).lower().replace("i̇", "i")
    return " " + re.sub(r"[^a-z0-9]+", " ", s).strip() + " "


def _tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


# Süper Lig + bilinen büyük kulüpler (kural tabanlı isim bulma ve "bu bir futbol haberi" sinyali)
BIG_CLUBS = [
    "Real Madrid", "Barcelona", "Atletico Madrid", "Atlético Madrid", "Sevilla", "Valencia", "Villarreal", "Real Sociedad",
    "Athletic Bilbao", "Manchester United", "Manchester City", "Liverpool", "Arsenal", "Chelsea", "Tottenham",
    "Newcastle", "Aston Villa", "West Ham", "Everton", "Bournemouth", "Brighton", "Fulham", "Wolverhampton",
    "Bayern Münih", "Borussia Dortmund", "Dortmund", "Bayer Leverkusen", "Leipzig", "Juventus", "Milan", "Inter",
    "Napoli", "Roma", "Lazio", "Atalanta", "Fiorentina", "PSG", "Paris Saint-Germain", "Marsilya", "Monaco", "Lyon",
    "Ajax", "PSV", "Feyenoord", "Benfica", "Porto", "Sporting", "Celtic", "Rangers", "Shakhtar", "Şahtar",
    "Kızılyıldız", "Dinamo Kiev", "Olympiakos", "Panathinaikos", "Lecce", "Genoa", "Bologna", "Torino",
]


def _team_table() -> list[str]:
    names = set(BIG_CLUBS)
    for v in tr_names.TEAM_FIXES.values():
        if len(v) >= 5:
            names.add(v)
    return sorted(names, key=len, reverse=True)


def find_clubs(text: str, extra: list | tuple = ()) -> list[str]:
    """Metindeki bilinen kulüp adları (metindeki yazımıyla, ilk görünme sırasıyla, tekrarsız)."""
    text = takim_logo.without_person_names(text)
    found: list[tuple[int, str]] = []
    seen = set()
    for name in list(extra) + _team_table():
        f = _fold(name).strip()
        if not f:
            continue
        for m in re.finditer(r"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9])" + re.escape(name) + r"(?![A-Za-zÇĞİÖŞÜçğıöşü0-9])", text or "", re.IGNORECASE):
            key = _fold(m.group(0))
            if key in seen:
                continue
            # daha uzun bir adın içinde kalan kısa ad (Manchester City içindeki "City" vb.) tekrar sayılmaz
            if any(m.start() >= s and m.end() <= e for s, e, _ in [(x[0], x[0] + len(x[1]), x[1]) for x in found]):
                continue
            seen.add(key)
            found.append((m.start(), m.group(0)))
    found.sort()
    return [n for _, n in found]


# ----------------------------------------------------------------------------
# Türkçe ek getirme (kapalı ifadenin sonundaki hâl eki isme taşınır)
# ----------------------------------------------------------------------------
_VOWELS = "aeıioöuü"


def _last_vowel(name: str) -> str:
    for ch in reversed(_tr_lower(name)):
        if ch in _VOWELS:
            return ch
    return "e"


def _suffix_kind(suf: str) -> str | None:
    s = _tr_lower(suf)
    if s == "":
        return "none"
    if re.fullmatch(r"n?(?:ın|in|un|ün)", s):
        return "gen"
    if re.fullmatch(r"y?[ae]", s):
        return "dat"
    if re.fullmatch(r"y?[ıiuü]", s):
        return "acc"
    if re.fullmatch(r"[dt][ae]", s):
        return "loc"
    if re.fullmatch(r"[dt][ae]n", s):
        return "abl"
    return None


def attach_suffix(name: str, kind: str) -> str:
    """İsme hâl eki ekler (kesme işaretiyle): Güler + abl -> Güler'den; Bournemouth + gen -> Bournemouth'un."""
    if kind == "none":
        return name
    last = _tr_lower(name)[-1:]
    v = _last_vowel(name)
    ends_vowel = last in _VOWELS
    if re.search(r"(?:^|\s)[BCÇDFGĞHJKLMNPRSŞTVYZ]{2,3}$", name):   # "Çorum FK" harf harf okunur (fe-ke): FK'den, FK'ye
        last, v, ends_vowel = "e", "e", True
    back = v in "aıou"
    rounded = v in "oöuü"
    if back:
        hi = "u" if rounded else "ı"
    else:
        hi = "ü" if rounded else "i"
    lo = "a" if back else "e"
    voiceless = last in "fstkçşhp"
    if kind == "gen":
        suf = ("n" if ends_vowel else "") + hi + "n"
    elif kind == "dat":
        suf = ("y" if ends_vowel else "") + lo
    elif kind == "acc":
        suf = ("y" if ends_vowel else "") + hi
    elif kind == "loc":
        suf = ("t" if voiceless else "d") + lo
    elif kind == "abl":
        suf = ("t" if voiceless else "d") + lo + "n"
    else:
        return name
    return f"{name}'{suf}"


# ----------------------------------------------------------------------------
# S1: kapalı ifadeler
# ----------------------------------------------------------------------------
# (tür, desen). Desenler başlıkta büyük/küçük harf duyarsız; "Adı sonradan gelen" (ör. "yıldız futbolcu Arda ...")
# durumlar kapalı sayılmaz.
_NOT_NAMED = r"(?!\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü])"
_ADJ = r"(?:yıldız|ünlü|eski|deneyimli|tecrübeli|genç|usta|efsane|sürpriz|büyük|dünyaca\s+ünlü|dev|başarılı)"
_ROLE = (r"(?:futbolcu|oyuncu|isim|teknik\s+direktör|çalıştırıcı|kaleci|golcü|hoca|teknik\s+adam|forvet|"
         r"orta\s+saha|savunmacı|yıldız|ismi|ism)")
CLOSED_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("team_goals", re.compile(r"(?i:(\d+\s+gol\s+yiyen\s+))(?i:(takım|ekip|ekib|kulüp))(\w*)" + _NOT_NAMED)),
    ("team", re.compile(r"(?i:\b(?:konuk|ev\s+sahibi|rakip)\s+)(?i:(takım|ekip|ekib))(\w*)" + _NOT_NAMED)),
    ("anadolu", re.compile(r"\b(?i:Anadolu\s+)(?i:(kulüb|kulüp))(?!l[ae]r)(\w*)" + _NOT_NAMED)),
    ("person", re.compile(r"(?i:\b" + _ADJ + r"\s+)(?i:(" + _ROLE + r"))(\w*)" + _NOT_NAMED)),
    ("person", re.compile(r"(?i:\b(?:o|bu)\s+)(?i:(isim|futbolcu|oyuncu))(\w*)" + _NOT_NAMED)),
    # "3 isim verdi, biri ezeli rakipten": isimler başlıkta yok ("3 isim verdi: Osimhen, Sane" kapalı sayılmaz)
    ("names", re.compile(r"(?i:\b\d+\s+)(?i:(isim|ismi|futbolcu|oyuncu))()\s+(?i:verdi|saydı|açıkladı|paylaştı|söyledi)\b(?!\s*:)")),
]
# İsimler metinden doldurulamazsa başlığın yalnız bu merak uyandıran kısmı atılır, haber boşa gitmez
_COUNT_TEASE_RE = re.compile(r"\s*,?\s*(?:diyerek\s+)?\d+\s+(?:isim|ismi|futbolcu|oyuncu)\s+(?:verdi|saydı|açıkladı|paylaştı|söyledi)\b"
                             r"(?:\s*[,.]?\s*(?:biri|birisi|ikisi)\b[^.!?]*)?[.!?…]*\s*$", re.IGNORECASE)
_LEMMA_FIX = {"ekib": "ekip", "ism": "isim"}


def find_closed(title: str) -> list[dict]:
    """Başlıktaki kapalı ifadeler: [{kind, start, end, prefix, suffix, text}]. Çakışanlar tek sayılır."""
    out: list[dict] = []
    for kind, pat in CLOSED_PATTERNS:
        for m in pat.finditer(title or ""):
            if any(m.start() < o["end"] and m.end() > o["start"] for o in out):
                continue
            if kind == "team_goals":
                prefix, suffix = m.group(1), m.group(3)
            elif kind == "team":
                prefix, suffix = "", m.group(2)
            elif kind == "anadolu":       # "kulübünden" -> "den": iyelik eki (ü/ün) isme taşınmaz
                prefix, suffix = "", re.sub(r"^ün?(?=.)|^ü$", "", m.group(2))
            else:
                prefix, suffix = "", m.group(2) if (m.lastindex or 0) >= 2 else m.group(m.lastindex)
            out.append({"kind": kind, "start": m.start(), "end": m.end(), "prefix": prefix,
                        "suffix": suffix, "text": m.group(0)})
    out.sort(key=lambda o: o["start"])
    return out


def has_closed(title: str) -> bool:
    return bool(find_closed(title))


_STOP_NAME_TOKENS = {
    "süper", "lig", "şampiyonlar", "avrupa", "konferans", "türkiye", "dünya", "kupası", "kupa", "milli", "takım",
    "teknik", "direktör", "başkan", "başkanı", "federasyon", "futbol", "basın", "toplantı", "toplantısı",
    "maç", "maçı", "hafta", "sezon", "stadyumu", "stadı", "kulübü", "spor", "kulüp", "genel", "müdürü", "yönetim",
}
_NAME_RE = re.compile(r"[A-ZÇĞİÖŞÜ][a-zçğıöşüâîû]+(?:['’][a-zçğıöşü]+)?(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüâîû]+(?:['’][a-zçğıöşü]+)?){1,2}")


def _person_candidates(body: str, club_names: list[str]) -> list[str]:
    """Gövdedeki "Ad Soyad" adayları (cümle başında olmayanlar, kulüp/kurum sözcüğü içermeyenler)."""
    cands: dict[str, str] = {}
    clubs_f = [_fold(c) for c in club_names]
    for m in _NAME_RE.finditer(body or ""):
        raw = re.sub(r"['’][a-zçğıöşü]+$", "", m.group(0))
        pre = (body[: m.start()]).rstrip()
        if not pre or pre[-1] in ".!?:\n":
            continue                      # cümle başı: "Bugün Arda ..." gibi yanlış adaylar
        toks = raw.split()
        if any(_tr_lower(t) in _STOP_NAME_TOKENS for t in toks):
            continue
        rf = _fold(raw)
        if any(c and (c in rf or rf in c) for c in clubs_f):
            continue
        if find_clubs(raw):
            continue
        key = _fold(toks[-1])
        cands.setdefault(key, raw)
    return list(cands.values())


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _rule_name(entry: dict, body: str, extra_clubs: list) -> str:
    """Kapalı ifade için gerçek ismi kural tabanlı bul; bulunamazsa ''."""
    kind = entry["kind"]
    clubs = find_clubs(body, extra_clubs)
    if kind == "team_goals":
        n = re.search(r"\d+", entry["prefix"]).group(0)
        sent_clubs: list[str] = []
        for s in _split_sentences(body):
            if re.search(r"\b" + n + r"\s+gol\b", s, re.IGNORECASE) and re.search(
                    r"yedi|yediği|yiyen|yenildi|dağıldı|kaybetti|mağlup", s, re.IGNORECASE):
                for c in find_clubs(s, extra_clubs):
                    if _fold(c) not in [_fold(x) for x in sent_clubs]:
                        sent_clubs.append(c)
        if len(sent_clubs) == 1:
            return sent_clubs[0]
        if not sent_clubs and len(clubs) == 1:
            return clubs[0]
        return ""
    if kind == "anadolu":
        rest = [c for c in clubs if not re.search(r"galatasaray|fenerbahçe|beşiktaş|trabzonspor", _tr_lower(c))]
        return rest[0] if len(rest) == 1 else ""
    if kind == "team":
        return ""      # iki takımdan hangisi olduğu gövdeden güvenle çıkmaz: Gemini ya da atla
    # person
    persons = _person_candidates(body, clubs)
    return persons[0] if len(persons) == 1 else ""


def _substitute(title: str, entry: dict, name: str) -> str | None:
    kind = _suffix_kind(_LEMMA_FIX_SUFFIX(entry))
    if kind is None:
        return None
    repl = entry["prefix"] + attach_suffix(name, kind)
    return title[: entry["start"]] + repl + title[entry["end"]:]


def _LEMMA_FIX_SUFFIX(entry: dict) -> str:
    return entry["suffix"]


def _cap_stems(t: str) -> list[str]:
    """Büyük harfle başlayan sözcük kökleri (başlıktaki ilk sözcük dahil)."""
    out = []
    for m in _nh._TOKEN_RE.finditer(t or ""):
        w = re.split(r"['’]", m.group(0))[0]
        if len(w) >= 3 and w[0].isalpha() and w[0].isupper():
            out.append(w)
    return out


def validate_closed_rewrite(orig: str, new: str, body: str) -> tuple[bool, str]:
    new = (new or "").strip()
    if not new or "\n" in new:
        return False, "boş/çok satır"
    if len(new) < 20 or len(new) > len(orig) + 45:
        return False, "uzunluk"
    if "!" in new or re.search(r"[*_`#<>{}\[\]]", new) or _nh._MOJIBAKE_RE.search(new):
        return False, "bozuk karakter/ünlem"
    if _nh._numbers(orig) != _nh._numbers(new):
        return False, "sayılar değişti"
    if has_closed(new):
        return False, "kapalı ifade sürüyor"
    if _nh.has_loaded_phrase(new):
        return False, "hâlâ yüklü"
    if not _nh._grammar_ok(new):
        return False, "dilbilgisi"
    orig_l, body_l, new_l = _tr_lower(orig), _tr_lower(body), _tr_lower(new)
    added = [w for w in _cap_stems(new) if not _nh._stem_in(w, orig_l, w.isupper())]
    if not added:
        return False, "isim eklenmedi"
    for w in added:
        if not _nh._stem_in(w, body_l, w.isupper()):
            return False, f"isim gövdede yok: {w}"
    for stem, caps in _nh._names(orig):
        if not _nh._stem_in(stem, new_l, caps):
            return False, f"özel ad düştü: {stem}"
    return True, "ok"


def _ai_resolve_closed(title: str, body: str, generate) -> str:
    if generate is None or STATE["closed_calls"] >= MAX_CLOSED_GEMINI_CALLS:
        return ""
    STATE["closed_calls"] += 1
    prompt = (
        "Bir spor editörüsün. Aşağıdaki başlıkta okuyucudan bilgi saklayan kapalı ifadeler var "
        "(ör. 'X gol yiyen takım', 'yıldız futbolcu', 'ünlü teknik direktör', 'konuk takım', 'o isim', '3 isim verdi'). "
        "Bu ifadeyi METİNDE geçen gerçek isimle (kulüp ya da kişi adı) değiştirerek başlığı yeniden yaz. Kurallar: "
        "1) Başlıktaki tüm sayıları ve diğer özel adları AYNEN koru. 2) İsim yalnızca metinde geçiyorsa yaz; emin değilsen "
        "tam olarak YOK yaz. 3) Ünlem, üç nokta, tık tuzağı ifadesi kullanma. 4) Tek satır, doğru Türkçe, ek halleri doğru. "
        "5) Sadece yeni başlığı döndür; tırnak veya açıklama yazma.\n\n"
        f"Başlık: {title}\n\nMetin: {(body or '')[:1500]}"
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": 90}}
    try:
        resp, _m = generate(payload, timeout=8)
        if resp is None or getattr(resp, "status_code", 0) != 200:
            return ""
        cands = resp.json().get("candidates") or []
        if not cands:
            return ""
        parts = (cands[0].get("content") or {}).get("parts") or []
        txt = "".join(p.get("text", "") for p in parts).strip()
        txt = txt.splitlines()[0].strip() if txt else ""
        return txt.strip().strip('"“”\'‘’').strip()
    except Exception:
        return ""


def resolve_closed(title: str, body: str, generate=None, extra_clubs: list | tuple = ()) -> tuple[str, str]:
    """(yeni_başlık, yöntem). Kapalı ifade yoksa (title,'temiz'); çözülemezse ('', 'atla')."""
    entries = find_closed(title)
    if not entries:
        return title, "temiz"
    new_title = title
    ok_rule = True
    # sondan başa: dizinler kaymasın
    for e in reversed(entries):
        name = _rule_name(e, body, list(extra_clubs))
        sub = _substitute(new_title, e, name) if name else None
        if sub is None:
            ok_rule = False
            break
        new_title = sub
    if ok_rule:
        ok, why = validate_closed_rewrite(title, new_title, body)
        if ok:
            return new_title, "kural"
        print(f"[SPOR-METIN] kural sonucu doğrulanamadı ({why}): {new_title[:80]}")
    cand = _ai_resolve_closed(title, body, generate)
    if cand and cand.strip().lower() != "yok":
        ok, why = validate_closed_rewrite(title, cand, body)
        if ok:
            return cand, "gemini"
        print(f"[SPOR-METIN] Gemini çıktısı reddedildi ({why}): {cand[:80]}")
    if all(e["kind"] == "names" for e in entries):
        cut = re.sub(r"[.!:]\s+(?=[\"“][^\"”]+[\"”]$)", ": ", _COUNT_TEASE_RE.sub("", title)).strip(" ,;:")
        if cut != title and len(cut) >= 20 and len(cut.split()) >= 3 and not has_closed(cut) and _nh._grammar_ok(cut):
            return cut, "kısaltma"
    return "", "atla"


# ----------------------------------------------------------------------------
# S2: skorsuz maç başlığı
# ----------------------------------------------------------------------------
SCORE_RE = re.compile(r"(?<![\d.:/\-–])(\d{1,2})\s*[-–]\s*(\d{1,2})(?![\d.:/\-–])")
RESULT_RE = re.compile(
    r"galibiyet|mağlubiyet|yenilgi|yenildi|\byendi\b|\byenerek\b|beraberlik|berabere|puan\s+kayb|puan\s+(?:bıraktı|çaldı)|"
    r"gol\s+yağdırdı|gollük|gol\s+yedi|hezimet|\bdağıttı\b|farklı\s+(?:geçti|kazandı)|\bgollü\b|\bgalip\s+geldi\b",
    re.IGNORECASE,
)
FUTURE_RE = re.compile(r"oynayacak|karşılaşacak|karşılaşıyor|hazırlanıyor|ilk\s*11|muhtemel|kadrosu|kaçta|hangi\s+kanal|canlı\s+yayın|maç\s+önü|bekleniyor", re.IGNORECASE)
OTHER_SPORT_RE = re.compile(r"basketbol|voleybol|euroleague|\bnba\b|hentbol|tenis|formula|motogp|güreş|boks|atletizm|filenin|sultanlar", re.IGNORECASE)
FOOTBALL_WORDS_RE = re.compile(r"\blig(?:i|inde)?\b|\bgol\b|futbol|maçı|maçta|derbi|\bkupa|teknik\s+direktör", re.IGNORECASE)

LEAGUES_STAGE1 = [("soccer", "tur.1"), ("soccer", "uefa.champions"), ("soccer", "uefa.europa"), ("soccer", "uefa.europa.conf")]
LEAGUES_STAGE2 = [("soccer", "eng.1"), ("soccer", "esp.1"), ("soccer", "ita.1"), ("soccer", "ger.1"), ("soccer", "fra.1")]
WINDOW_HOURS = 36


def title_has_score(title: str) -> bool:
    return bool(SCORE_RE.search(title or ""))


def is_result_headline(title: str, lead: str = "") -> bool:
    t = title or ""
    return bool(RESULT_RE.search(t)) and not FUTURE_RE.search(t) and not OTHER_SPORT_RE.search(f"{t} {lead}")


def is_football_context(title: str, lead: str = "") -> bool:
    blob = f"{title} {lead}"
    return bool(find_clubs(blob)) or bool(FOOTBALL_WORDS_RE.search(title or ""))


def _dates_for(now: datetime) -> list[str]:
    days = [0, 1] + ([2] if now.hour < 12 else [])
    return [(now - timedelta(days=d)).strftime("%Y%m%d") for d in days]


def collect_events(fetch_scoreboard, now: datetime, leagues: list) -> list[dict]:
    """Son 36 saatte biten maçlar (lig etiketi `_lg` ile). Aynı (lig, gün) tur içinde önbelleklenir."""
    out, seen = [], set()
    cutoff = now.timestamp() - WINDOW_HOURS * 3600
    for sport, lg in leagues:
        for d in _dates_for(now):
            key = (sport, lg, d)
            if key not in _EV_CACHE:
                try:
                    _EV_CACHE[key] = fetch_scoreboard(sport, lg, d) or []
                except Exception:
                    _EV_CACHE[key] = []
            for ev in _EV_CACHE[key]:
                if ev.get("state") != "post" or not ev.get("id") or (lg, ev["id"]) in seen:
                    continue
                if ev.get("start_ts") and ev["start_ts"] < cutoff:
                    continue
                if ev.get("home_score", "") == "" or ev.get("away_score", "") == "":
                    continue
                seen.add((lg, ev["id"]))
                e = dict(ev)
                e["_lg"] = lg
                out.append(e)
    return out


def _name_variants(ev: dict, side: str) -> list[str]:
    names = {ev.get(side, ""), ev.get(f"{side}_full", "")}
    extra = set()
    for n in names:
        parts = _fold(n).split()
        if len(parts) >= 2 and parts[0] in ("caykur", "fatih", "istanbul", "mke", "ankara", "yeni", "adana", "ankaragucu"):
            rest = " ".join(parts[1:])
            if len(rest) >= 6:
                extra.add(rest)
    out = [_fold(n).strip() for n in names if n and len(_fold(n).strip()) >= 3] + list(extra)
    return [o for o in out if o]


def _mentions(folded_text: str, variants: list[str]) -> int:
    """Metinde takım adı geçiyorsa ilk konumu, yoksa -1."""
    best = -1
    for v in variants:
        i = folded_text.find(f" {v} ")
        if i == -1:
            # "galatasaray'ın" -> "galatasaray in": ad + boşluk ile bulunur; "fenerbahceli" gibi ek yapışık gelirse ad önekidir
            m = re.search(r"(?<![a-z0-9])" + re.escape(v) + r"(?:li|lu|ya|ye|nin|nun)?(?![a-z0-9])", folded_text)
            i = m.start() if m else -1
        if i != -1 and (best == -1 or i < best):
            best = i
    return best


def match_events(events: list[dict], title: str, lead: str = "", score: tuple | None = None) -> list[dict]:
    """Başlık (yoksa özet girişi) ile eşleşen biten maçlar. Birden çoksa özetteki rakip adıyla daraltılır."""
    ft, fl = _fold(title), _fold(lead)
    cands = []
    for ev in events:
        hv, av = _name_variants(ev, "home"), _name_variants(ev, "away")
        ht, at = _mentions(ft, hv), _mentions(ft, av)
        hl, al = _mentions(fl, hv), _mentions(fl, av)
        in_title = (ht != -1) + (at != -1)
        if in_title == 0 and ((hl == -1) + (al == -1)) == 2:
            continue
        if in_title == 0 and not (hl != -1 or al != -1):
            continue
        if score is not None:
            try:
                hs, as_ = int(ev["home_score"]), int(ev["away_score"])
            except Exception:
                continue
            if (hs, as_) not in (score, (score[1], score[0])):
                continue
        total = in_title * 2 + (hl != -1) + (al != -1)
        cands.append((in_title > 0, total, ev, ht, at))
    if not cands:
        return []
    title_hits = [c for c in cands if c[0]]
    pool = title_hits or cands
    top = max(c[1] for c in pool)
    best = [c for c in pool if c[1] == top]
    return [c[2] for c in best]


def _goal_line(ev: dict) -> str:
    goals = [g for g in (ev.get("goals") or []) if g.get("player")]
    if not goals or len(goals) > 8:
        return ""
    by_side = {"home": [], "away": []}
    for g in goals:
        side = "home" if g.get("team_id") == ev.get("home_id") else "away"
        tag = " (k.k.)" if g.get("own_goal") else (" (pen.)" if g.get("penalty") else "")
        by_side[side].append(f"{g.get('minute', '')} {g['player']}{tag}".strip())
    parts = []
    if by_side["home"]:
        parts.append(f"{ev['home']}: " + ", ".join(by_side["home"]))
    if by_side["away"]:
        parts.append(f"{ev['away']}: " + ", ".join(by_side["away"]))
    return "Goller: " + "; ".join(parts) + "."


def enrich_with_event(article: dict, ev: dict) -> str:
    """Başlığa skor ekler, özet başına skor+gol satırını koyar. Eklenen skor metnini döner."""
    title = article.get("title", "")
    score_txt = f"{ev['home']} {ev['home_score']}-{ev['away_score']} {ev['away']}"
    new = f"{title.rstrip('.:; ')}: {score_txt}"
    if len(new) > 110:
        new = score_txt
    article.setdefault("title_orig", title)
    article["title"] = new
    head = f"Maç sonucu: {score_txt}."
    gl = _goal_line(ev)
    article["summary"] = (f"{head} {gl} " if gl else f"{head} ") + (article.get("summary", "") or "")
    return score_txt


# ----------------------------------------------------------------------------
# S5: puan durumuna etkisi
# ----------------------------------------------------------------------------
SNAP_KEEP = 6


def _row_key(name: str) -> str:
    return _fold(name).strip()


def _rows_to_map(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        try:
            out[_row_key(r["team"])] = [int(float(r["p"])), int(float(r["pts"])), int(float(r["pos"]))]
        except Exception:
            continue
    return out


def record_standings(data: dict, rows: list[dict], now_ts: float | None = None) -> None:
    """Tablo oynanan maç sayısı değiştiyse anlık görüntü saklar (maç öncesi kıyas için). Hata vermez."""
    try:
        m = _rows_to_map(rows)
        if not m:
            return
        snaps = data.setdefault("standings_snap", [])
        total = sum(v[0] for v in m.values())
        if snaps and snaps[-1].get("total") == total:
            return
        snaps.append({"ts": now_ts or time.time(), "total": total, "rows": m})
        data["standings_snap"] = snaps[-SNAP_KEEP:]
    except Exception:
        pass


def _find_row(table: dict, name_variants: list[str]):
    for v in name_variants:
        if v in table:
            return v, table[v]
    for v in name_variants:
        for k, val in table.items():
            if k.startswith(v) or v.startswith(k):
                if min(len(k), len(v)) >= 5:
                    return k, val
    return None, None


def _exp_points(own: int, opp: int) -> int:
    return 3 if own > opp else (1 if own == opp else 0)


def standing_line(ev: dict, subject_side: str, data: dict, fetch_standings, events: list, now: datetime) -> str:
    """"Bu sonuçla X 32 puanla 3. sıraya yükseldi." ya da ''. Emin değilse ''."""
    if ev.get("_lg") != "tur.1" or fetch_standings is None:
        return ""
    try:
        rows = _ST_CACHE.get("rows")
        if rows is None:
            rows = fetch_standings(limit=None) or []
            _ST_CACHE["rows"] = rows
        table = _rows_to_map(rows)
        if len(table) < 10:
            return ""
        other = "away" if subject_side == "home" else "home"
        sk, srow = _find_row(table, _name_variants(ev, subject_side))
        ok_, orow = _find_row(table, _name_variants(ev, other))
        if not srow or not orow:
            return ""
        try:
            hs, as_ = int(ev["home_score"]), int(ev["away_score"])
        except Exception:
            return ""
        s_goals, o_goals = (hs, as_) if subject_side == "home" else (as_, hs)
        p_now, pts_now, pos_now = srow
        # Tur içinde bir kez anlık görüntü sakla
        record_standings(data, rows, now.timestamp())

        verified = False
        trend = None
        snaps = list(data.get("standings_snap") or [])
        window_start = now.timestamp() - WINDOW_HOURS * 3600
        # Takımın bu aralıkta biten Süper Lig maçları (ESPN verisinden)
        team_evs = [e for e in events if e.get("_lg") == "tur.1" and subject_side and (
            e.get("home_id") == ev.get("home_id" if subject_side == "home" else "away_id") or
            e.get("away_id") == ev.get("home_id" if subject_side == "home" else "away_id"))]
        sid = ev.get("home_id" if subject_side == "home" else "away_id")
        for snap in reversed(snaps[:-1] if snaps and snaps[-1].get("ts", 0) >= now.timestamp() - 5 else snaps):
            if snap.get("ts", 0) < window_start or snap.get("ts", 0) > (ev.get("start_ts") or now.timestamp()):
                continue
            prev = (snap.get("rows") or {}).get(sk)
            if not prev:
                continue
            after = [e for e in team_evs if e.get("start_ts", 0) > snap["ts"]]
            exp_pts = 0
            for e in after:
                try:
                    eh, ea = int(e["home_score"]), int(e["away_score"])
                except Exception:
                    exp_pts = None
                    break
                exp_pts += _exp_points(eh, ea) if e.get("home_id") == sid else _exp_points(ea, eh)
            if exp_pts is None:
                continue
            if p_now - prev[0] == len(after) and pts_now - prev[1] == exp_pts and len(after) >= 1:
                verified = True
                trend = "up" if pos_now < prev[2] else ("down" if pos_now > prev[2] else "same")
                break
        if not verified:
            # Kıyas yok: tablo yalnızca iki takım da tablonun en çok maç oynayanı kadar maç oynamışsa ve maçın üzerinden
            # yeterli süre geçmişse güvenilir say (ESPN tablosu gecikebilir)
            pmax = max(v[0] for v in table.values())
            old_enough = (ev.get("start_ts") or 0) and (now.timestamp() - ev["start_ts"]) >= 265 * 60
            if not (srow[0] == orow[0] == pmax and old_enough):
                return ""
        team = ev.get(subject_side, "")
        if trend == "up":
            tail = f"{pos_now}. sıraya yükseldi."
        elif trend == "down":
            tail = f"{pos_now}. sıraya geriledi."
        elif trend == "same":
            tail = f"{pos_now}. sıradaki yerini korudu."
        else:
            tail = f"{pos_now}. sırada."
        # "32 puanla 3. sıraya yükseldi" biçimi
        return f"Bu sonuçla {team} {pts_now} puanla {tail}"
    except Exception as exc:
        print(f"[SPOR-METIN] puan durumu satırı atlandı: {exc}")
        return ""


# ----------------------------------------------------------------------------
# Ana giriş
# ----------------------------------------------------------------------------
class Result:
    def __init__(self, ok: bool = True, reason: str = "", notes: list | None = None):
        self.ok, self.reason, self.notes = ok, reason, notes or []

    def __bool__(self):
        return self.ok


def prepare_article(article: dict, *, data: dict, now: datetime, fetch_scoreboard=None, fetch_standings=None,
                    generate=None, use_ai_neutral: bool = True, extra_clubs: list | tuple = ()) -> Result:
    """Haberi yerinde düzeltir. ok=False: haber bu tur kartta basılmaz (bot.py linki işaretler, sayaç artmaz)."""
    notes: list[str] = []
    if not isinstance(article, dict):
        return Result(True)
    # 1) Tarafsız başlık (sansasyon/ünlem); orijinal title_orig'te kalır
    try:
        m = _nh.apply_neutral_title(article, use_ai=use_ai_neutral)
        if m != "temiz":
            notes.append(f"tarafsız başlık ({m})")
    except Exception as exc:
        print(f"[SPOR-METIN] tarafsız başlık atlandı: {exc}")
    title = article.get("title", "") or ""
    body = f"{article.get('summary', '')}"

    # 2) S1: kapalı ifade
    if has_closed(title):
        new_title, how = resolve_closed(title, body, generate=generate, extra_clubs=extra_clubs)
        if how == "atla" or not new_title:
            return Result(False, f"kapalı ifade açılamadı: {title[:80]}", notes)
        article.setdefault("title_orig", article.get("title_orig") or title)
        article["title"] = new_title
        notes.append(f"kapalı ifade açıldı ({how}): {title[:60]} -> {new_title[:60]}")
        title = new_title

    # 3) S2 + S5: maç sonucu
    lead = re.sub(r"\s+", " ", body)[:400]
    football = is_football_context(title, lead)
    res_like = is_result_headline(title, lead) and football
    has_score = title_has_score(title) and football
    if fetch_scoreboard is None or not (res_like or has_score):
        return Result(True, notes=notes)

    events: list[dict] = []
    cands: list[dict] = []
    score = None
    if has_score:
        m = SCORE_RE.search(title)
        score = (int(m.group(1)), int(m.group(2)))
        # Skor zaten başlıkta: yalnız Süper Lig puan satırı için eşleşme dener (bulunamazsa sorun değil)
        events = collect_events(fetch_scoreboard, now, [("soccer", "tur.1")])
        cands = match_events(events, title, lead, score=score)
        if len(cands) != 1:
            cands = []
    else:
        events = collect_events(fetch_scoreboard, now, LEAGUES_STAGE1)
        cands = match_events(events, title, lead)
        if not cands and not find_clubs(title, extra_clubs):
            more = collect_events(fetch_scoreboard, now, LEAGUES_STAGE2)
            events += more
            cands = match_events(more, title, lead)
        if len(cands) != 1:
            why = "eşleşen biten maç yok" if not cands else f"{len(cands)} aday maç (belirsiz)"
            return Result(False, f"skorsuz maç başlığı, {why}: {title[:80]}", notes)

    if not cands:
        return Result(True, notes=notes)
    ev = cands[0]

    if not has_score:
        # Aynı maç için maç sonu kartı zaten yayınlandıysa tekrar etme
        key = f"{ev.get('tr_date', '')}|{ev['_lg']}|{ev['home']}|{ev['away']}"
        posted = {tr_names.norm_key(k) for k in (data.get("posted_scores") or [])}
        if tr_names.norm_key(key) in posted:
            return Result(False, f"bu maçın sonucu kartı zaten yayınlandı: {ev['home']} {ev['home_score']}-{ev['away_score']} {ev['away']}", notes)
        txt = enrich_with_event(article, ev)
        notes.append(f"skor eklendi: {txt}")
        article["score_enriched"] = True
        title = article["title"]

    # S5 için takım: başlıkta önce geçen; ikisi de geçiyorsa kazanan
    ft = _fold(title)
    hp, ap = _mentions(ft, _name_variants(ev, "home")), _mentions(ft, _name_variants(ev, "away"))
    if hp != -1 and ap != -1:
        try:
            hs, as_ = int(ev["home_score"]), int(ev["away_score"])
        except Exception:
            hs = as_ = 0
        side = "home" if hs > as_ else ("away" if as_ > hs else ("home" if hp < ap else "away"))
    elif hp != -1:
        side = "home"
    elif ap != -1:
        side = "away"
    else:
        side = "home"
    line = standing_line(ev, side, data, fetch_standings, events, now)
    if line:
        article["standing_line"] = line
        notes.append(f"puan durumu: {line}")
    return Result(True, notes=notes)
