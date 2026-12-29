"""Günlük Reels serisi: haberde "CEBİNE DOKUNAN 3 GELİŞME", sporda "GECENİN 3 OLAYI" (iki repoda aynı dosya).

Amaç: Reels'i yabancılar izliyor ama takip etmiyor; her gün aynı biçimde gelen numaralı bölüm takip için sebep verir.
Mevcut bir Reels turunun YERİNE geçer: günlük Reels sayısı ve tempo değişmez.

Instagram kurallarına karşı sınırlar (22.12.2026 kontrolü):
- Yalnız kendi çizdiğimiz grafik: haber fotoğrafı, yayıncı görüntüsü yok (özgün içerik şartı). Takımla ilgili maddede
  ilgili kulübün logosu görünür (kullanıcı kuralı 22.12.2026; logoları bot.py `logos` ile verir).
- Takip çağrısı koşulsuz; "yorum yaz / etiketle / beğen" ve karşılık vaadi yok (etkileşim yemi).
- Açıklama her gün o günün haberlerinden oluşur, takip satırı döner. "Her akşam" denir, saat sözü verilmez
  (GitHub gecikebilir; tutulmayan söz vermeyelim).
- Yatırım yönlendirmesi, kripto, ölüm/suç/dava haberi seriye girmez.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from PIL import ImageDraw

import data_reels as dr
import hf_kart
import isimsiz

ITEMS = 3
INTRO_SEC = 3.4
ITEM_SEC = 5.0
DURATION = INTRO_SEC + ITEMS * ITEM_SEC
MAX_TRIES = 2          # aynı gün en çok bu kadar tur denenir; sonra tur normal haber Reels'ine kalır
MAX_HEAD = 90
MAX_DETAIL = 130
KICK_H = 100            # maç saati + kanal şeridinin boyu
STATE_KEY = "gunluk_seri"
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")

SERIES = {
    "news": {
        "name": ("CEBİNE", "DOKUNAN", "3 GELİŞME"),
        "caption": "Cebine dokunan 3 gelişme",
        "hours": (19, 20, 21, 22),
        "note": "Bilgilendirme amaçlıdır, yatırım tavsiyesi değildir.",
        "outro": "Her akşam cebine dokunan 3 gelişme, 20 saniyede",
        "follow": ("Her akşam cebine dokunan 3 gelişme için @manset.otesi'ni takip et.",
                   "Serinin yeni bölümü her akşam @manset.otesi'nde: takip et.",
                   "Zam, maaş, faiz: günün özeti her akşam burada, @manset.otesi'ni takip et."),
        "handle": "@manset.otesi", "tags": ("#ekonomi", "#gündem"),
    },
    "sport": {
        "name": ("GECENİN", "3 OLAYI"),
        "caption": "Gecenin 3 olayı",
        "hours": (22, 23, 0, 1, 2),
        "note": "",
        "outro": "Her gece sporun 3 olayı, 20 saniyede",
        "follow": ("Her gece sporun 3 olayı için @mansetotesispor'u takip et.",
                   "Serinin yeni bölümü her gece @mansetotesispor'da: takip et.",
                   "Maçı kaçırsan da özeti her gece burada, @mansetotesispor'u takip et."),
        "handle": "@mansetotesispor", "tags": ("#spor", "#ManşetÖtesiSpor"),
    },
}

# Açılış kancası (furkan 27.12.2026): ilk karede izleyiciye kendisini ilgilendirdiğini söyler; bilgi altında açıkça yazar
_HOOKS = {
    "ASGARİ ÜCRET": "ASGARİ ÜCRETLİYSEN BAK", "EMEKLİ": "EMEKLİYSEN BAK", "MAAŞ": "MAAŞ ALIYORSAN BAK",
    "AKARYAKIT": "ARACIN VARSA BAK", "FATURA": "FATURA ÖDÜYORSAN BAK", "KİRA": "EVİN YA DA KİRAN VARSA BAK",
    "ENFLASYON": "ALIM GÜCÜN İÇİN BAK", "KART": "KREDİ KARTIN VARSA BAK", "FAİZ": "PARAN YA DA BORCUN VARSA BAK",
    "KREDİ": "KREDİ ÇEKECEKSEN BAK", "VERGİ": "VERGİ ÖDÜYORSAN BAK", "ALTIN": "ALTININ VARSA BAK",
    "DÖVİZ": "DOLAR VE EURO NE OLDU?", "FİYAT": "ALIŞVERİŞ YAPIYORSAN BAK", "DESTEK": "DESTEK BEKLİYORSAN BAK",
    "İŞ İLANI": "İŞ ARIYORSAN BAK", "BORSA": "BORSADA PARAN VARSA BAK",
}
_HOOK_DEFAULT = "BU SENİ İLGİLENDİRİYOR"

_B = r"(?<![\wçğıöşü])"
# (etiket, desen, puan): sıra önemli, ilk eşleşen konu olur
_NEWS_TOPICS = (
    ("ASGARİ ÜCRET", r"asgari ücre", 60),
    ("EMEKLİ", r"emekli|bağ-?kur|ssk\b", 55),
    ("MAAŞ", r"maaş|memur zamm|ikramiye|kıdem tazminat|toplu sözleşme", 50),
    ("AKARYAKIT", r"akaryakıt|benzin|motorin|lpg\b|otogaz", 55),
    ("FATURA", r"elektrik (?:fiyat|tarife|fatura|zamm)|doğalgaz|fatura", 50),
    ("KİRA", r"kira(?:\b|cı|lar|ya|da|sı)|konut|tapu|aidat", 45),
    ("ENFLASYON", r"enflasyon|tüfe\b|tüik", 45),
    ("KART", r"kredi kart|kartlı (?:harcama|ödeme)|kart borc|asgari ödeme", 42),
    ("FAİZ", r"faiz|merkez bankası|tcmb|mevduat", 42),
    ("KREDİ", r"kredi", 40),
    ("VERGİ", r"vergi|mtv\b|kdv\b|ötv\b|harç|yeniden değerleme", 45),
    ("ALTIN", r"altın(?:ın|da|a|ı)?\b", 35),
    ("DÖVİZ", r"döviz|(?:dolar|euro)(?:/tl| kuru| ne kadar| \d+[.,]\d+ (?:tl|lira))|kurlar", 32),
    ("FİYAT", r"zam(?:m[ıi]|lı|lan|lar|\b)|fiyat|indirim", 40),
    ("DESTEK", r"destek(?: öde|ler)|hibe|burs\b|sosyal yardım|teşvik", 40),
    ("İŞ İLANI", r"(?:işçi|personel|memur|öğretmen) (?:al|ata)|istihdam|işsizlik", 38),
    ("BORSA", r"borsa|bist\b", 15),
)
_NEWS_EXCLUDE = (r"öldü|ölü\b|hayatını|yaralı|cinayet|saldırı|terör|şehit|gözaltı|tutuk|dava|mahkeme|mütalaa|savcı|operasyon|"
                 r"cumhurbaşkanlığı seçim|erken seçim|chp|ak parti|dem parti|mhp|imamoğlu|savaş|füze|deprem|kripto|bitcoin|coin|"
                 r"avrupa merkez bankası|amb'|\bamb\b|fed\b|ecb\b|sendikasyon|tahvil|bono\b|halka arz|bilanço|net kâr|güne (?:yükseliş|düşüş|artı|eksi)|güne .{0,30}başladı|hisse (?:öneri|tavsiye)|hedef fiyat|alım sinyal|kazandıran|zengin|uzman|iddia|kahin|burç|bahis|kumar|şans oyun")
_SPORT_TOPICS = (
    ("NBA", r"nba\b|lakers|alperen|cedi osman", 28),
    ("BASKETBOL", r"basketbol|euroleague|potada|mct technic|anadolu efes|fenerbahçe beko|beşiktaş gain", 26),
    ("VOLEYBOL", r"voleybol|filenin|sultanlar ligi|efeler ligi|medicana|vakıfbank|eczacıbaşı", 26),
    ("TRANSFER", r"transfer|kadrosuna kat|imzala|bonservis|kiralık|sözleşme|temasl?ara başla|görüşme", 38),
    ("SAKATLIK", r"sakat|ameliyat|sahalardan uzak", 34),
    ("CEZA", r"ceza(?!yir)|pfdk|tahkim|kırmızı kart|fifa'dan", 34),
    ("MİLLİ TAKIM", r"milli takım|a milli|montella|milliler", 36),
    ("REKOR", r"rekor|tarihi|ilk kez|barajını", 36),
    ("AVRUPA", r"uefa|şampiyonlar ligi|avrupa ligi|konferans ligi|real madrid|premier lig|la liga", 30),
    ("SÜPER LİG", r"süper lig", 30),
    ("FUTBOL", r"galatasaray|fenerbahçe|beşiktaş|trabzonspor", 30),
)
_SPORT_EXCLUDE = (r"öldü|hayatını kaybet|vefat|cenaze|kalp krizi|kavga|saldırı|şiddet|tutuk|gözaltı|bahis|iddaa|şike|filistin|israil|"
                  r"iddia|muhtemel")
_SPORT_TITLE_EXCLUDE = r"canlı yayın|hangi kanalda|saat kaçta"  # metinde kanal bilgisi olabilir, başlıkta rehber haberidir
# "Gecenin olayı" olmuş bitmiş olaydır: maç duyurusu yalnız maç henüz başlamadıysa ve saati biliniyorsa ("kickoff") girer
_UPCOMING_RE = re.compile(r"konuk edecek|konuk olacak|karşılaşacak|karşı karşıya gel(?:ecek|iyor)|sahaya çıkacak|"
                          r"\d{2}[.:]\d{2}['’]?\w*\s+(?:\w+\s+){0,2}(?:başlayacak|oynanacak)|maçın(?:ın)? konuğu|"
                          r"maç(?:ında|ta) (?:\w+ ){0,2}(?:oynamayacak|olmayacak|forma giymeyecek|görev alamayacak)")
_BIG_CLUBS = ("galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor")
_TEASE_RE = re.compile(r"\?|\.\.\.|…|işte |belli oldu$|flaş|bomba|şok|fitil|ne zaman|ne kadar|sorgulama|ekranı|cepte|dikkat|tablosu|sıcak|istedi$|itiraf|dikkat çeken|gündem oldu|olay (?:söz|açıklama)", re.I)
_DIRTY_RE = re.compile(
    r"Edit[öo]r\s*:|\bEDITION\b|\bEnglish\b|Fran[çc]ais|Espa[ñn]ol|Foto Galeri|t[ıi]klay[ıi]n|Son Dakika Haberleri|"
    r"Google['’]?\s?da|\bHaberleri\b|abone ol|#|https?://|www\.|\||Ã|Ä|Å|â€|\ufffd|[\u0400-\u04FF\u0600-\u06FF]", re.I)
# Etkileşim yemi: serinin kendi metinlerine ve Gemini çıktısına uygulanır
BAIT_RE = re.compile(r"yorum(?:lar)?(?:a|da)?\s+yaz|yoruma|etiketle|beğen(?:meyi|\b)|numarasını|paylaşmayı unutma|kaydetmeyi unutma|"
                     r"takip edene|çekiliş|hediye|kazan(?:mak|ın)\b", re.I)


# ---------------------------------------------------------------- durum
def series_day(now_tr: datetime) -> str:
    """Gece yarısından sonraki tur (00-03) bir önceki günün bölümüdür: aynı gece iki bölüm çıkmaz."""
    return (now_tr - timedelta(hours=4)).strftime("%Y-%m-%d")


def due(data: dict, now_tr: datetime, kind: str) -> bool:
    st = data.get(STATE_KEY) or {}
    day = series_day(now_tr)
    tries = st.get("tries") or {}
    return (now_tr.hour in SERIES[kind]["hours"] and st.get("last") != day
            and int(tries.get(day, 0)) < MAX_TRIES)


def note_try(data: dict, now_tr: datetime) -> None:
    st = data.setdefault(STATE_KEY, {})
    day = series_day(now_tr)
    st["tries"] = {day: int((st.get("tries") or {}).get(day, 0)) + 1}


def next_no(data: dict) -> int:
    return int((data.get(STATE_KEY) or {}).get("no", 0)) + 1


def mark_done(data: dict, now_tr: datetime, items: list) -> None:
    """Yalnız yayın başarılıysa çağrılır. Yeni (daha önce paylaşılmamış) haberler 24 saatlik tekrar kilidine girer."""
    st = data.setdefault(STATE_KEY, {})
    st["no"] = next_no(data)
    st["last"] = series_day(now_tr)
    st["recent"] = (st.get("recent") or [])[-12:] + [it["t"][:140] for it in items]
    for it in items:
        if not it.get("fresh"):
            continue
        if it.get("link"):
            data.setdefault("urls", []).append(it["link"])
        data.setdefault("today_items", []).append({
            "category": it.get("c", ""), "source": it.get("source", ""), "title": it["t"],
            "sum": str(it.get("s", ""))[:240], "d": now_tr.strftime("%Y-%m-%d"), "seri": True})


# ---------------------------------------------------------------- metin yardımcıları
def _low(s: str) -> str:
    return dr._tr_lower(str(s or "")).replace("’", "'")


def _fold(s: str) -> str:
    return _low(s).translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))


def _stems(s: str) -> set:
    return {w[:5] for w in re.findall(r"[a-z0-9]+", _fold(s)) if len(w) >= 4 or w.isdigit()}


def _same_event(a: str, b: str) -> bool:
    x, y = _stems(a), _stems(b)
    common = len(x & y)
    return common >= 4 or (bool(x and y) and common / min(len(x), len(y)) >= 0.5)


def _numbers(text: str) -> set:
    """Metindeki sayılar; '8 bin 939' ve '8.939' aynı sayılır."""
    t = re.sub(r"(\d+) bin (\d{1,3})(?!\d)", lambda m: f"{m.group(1)}{int(m.group(2)):03d}", str(text or ""))
    out = set()
    for n in re.findall(r"\d+(?:[.,]\d+)*", t):
        out.add(re.sub(r"\.(?=\d{3}(?:\D|$))", "", n).replace(",", "."))
    return out


def clean_text(s: str, title: str = "") -> str:
    """Site artığını ve yarım kalan son cümleyi atar; hâlâ kirliyse boş döner (karta basılmaz)."""
    text = " ".join(str(s or "").split())
    try:
        import site_artigi
        text = site_artigi.strip_site_header(text, title)
    except Exception:
        pass
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ\"“'])", text)
    if parts and not re.search(r"[.!?][\"”')]?$", parts[-1]):
        parts = parts[:-1]
    good = []
    for p in parts:
        if _DIRTY_RE.search(p) or re.search(r"(?:\b[A-ZÇĞİÖŞÜ][\w.']*\s+){7,}", p):
            continue
        good.append(p)
    return " ".join(good)


# Konu adı yalnız küçük etikettir, büyük basılmaz: tek başına "KART"/"EKONOMİ" yer tutucu gibi duruyordu (25-26.12.2026)
_SHOWN_TOPIC = {"KART": "KREDİ KARTI"}

def topic_of(text: str, kind: str) -> tuple:
    low = _low(text)
    for label, pat, pts in (_NEWS_TOPICS if kind == "news" else _SPORT_TOPICS):
        if re.search(_B + "(?:" + pat + ")", low):
            return label, pts
    return "", 0


# Sayı, büyüklük sözcükleriyle birlikte bütün alınır: "1 milyon 750 bin liraya" karta "1 milyon" diye çıkmıştı (26.12.2026)
_NUM = r"(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?!\d|[.,]\d)"
_SCALE = r"(?:trilyon|milyar|milyon|bin(?!a|ic|ek))"
_TIME = r"(?i:saat|gün|hafta|ay|yıl|yaş|puan|gol|sayı|maç|kişi|" + "|".join(m.lower() for m in MONTHS) + ")"
_BIN = rf"{_NUM} bin(?!a|ic|ek)"
_MILYON = rf"(?:{_NUM} trilyon(?: {_NUM} milyar)?(?: {_NUM} milyon)?|{_NUM} milyar(?: {_NUM} milyon)?|{_NUM} milyon)(?: {_BIN})?"
_SCALED = rf"(?:{_MILYON}|{_BIN})"
_TAIL = rf"(?: \d{{1,3}}(?![\d.,]*\d)(?! ?(?:{_TIME}|{_SCALE})))?"   # "8 bin 939"; "750 bin 3 gün" değil
_FREE = r"(?<![\w.,])(?<!\d[-–])"
_RANGE = rf"(?:{_NUM} ?[-–] ?)?"
_CUR = r" (?:lira|TL|euro|avro|dolar)"
_BIG_RES = (
    re.compile(rf"(?:%\s?|[Yy]üzde )({_RANGE}{_NUM})"),
    re.compile(rf"{_FREE}({_RANGE}(?:{_SCALED}{_TAIL}|{_NUM}){_CUR}|{_RANGE}{_MILYON}{_TAIL})"),
    re.compile(rf"{_FREE}({_RANGE}{_SCALED}{_TAIL}|\d{{1,3}}(?:\.\d{{3}})+(?!\d|,\d))"),
    re.compile(rf"{_FREE}({_RANGE}{_NUM} (?:baz puan|gün|puan|gol|sayı|maç|yıl|hafta|ay))(?![\wçğıöşü])"),
)
_KURUS_RE = re.compile(rf"(?:{_FREE}({_SCALED}{_TAIL}|{_NUM}) lira )?(?<![\d.,])(\d{{1,2}}) kuruş")
_NUM_WORD_RE = re.compile(r"(?:bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|doksan|yüz|bin)\s$", re.I)


def _figures(title: str, kind: str) -> list:
    """Metindeki büyük yazılabilecek veriler, bütün hâlleriyle ve öncelik sırasıyla."""
    t = " ".join(str(title or "").split())
    t = re.sub(r"(?<![\d.,])(\d+) buçuk\b", r"\1,5", t)
    t = re.sub(r"(?<!\w)[Bb]in (\d{1,3})(?=" + _CUR + ")",
               lambda m: m.group(0) if re.search(r"\d\s$", t[:m.start()]) or _NUM_WORD_RE.search(t[:m.start()])
               else f"1.{int(m.group(1)):03d}", t)  # "bin 500 lira" -> 1.500
    out = []
    if kind == "sport":
        out += [f"{m.group(1)}-{m.group(2)}" for m in re.finditer(r"(?<![\d.,-])(\d{1,3})\s?-\s?(\d{1,3})(?![\d.,-])", t)]
    for m in _KURUS_RE.finditer(t):  # "2 lira 15 kuruş" -> 2,15 TL (kuruş düşerse yanlış bilgi olur)
        n = m.group(1) or "0"
        k = re.fullmatch(r"(\d+) bin(?: (\d{1,3}))?", n)
        n = f"{k.group(1)}.{int(k.group(2) or 0):03d}" if k else n
        if re.fullmatch(r"[\d.]+", n):
            out.append(f"{n},{int(m.group(2)):02d} TL")
    if out and kind != "sport":
        t = _KURUS_RE.sub(" ", t)  # kuruşlu tutarın lirası ayrıca aday olmasın
    for i, rx in enumerate(_BIG_RES):
        for m in rx.finditer(t):
            if i and _NUM_WORD_RE.search(t[:m.start()]):
                continue  # "iki bin 500 lira": sayının başı yazıyla, yarısı büyütülmez
            out.append("%" + m.group(1) if i == 0 else re.sub(r"\blira\b", "TL", m.group(1)))
    return out


def big_figure(title: str, kind: str) -> str:
    """Başlıktaki en çarpıcı veri. Bulunamazsa boş (kartta büyük yazı olmaz, başlık büyür)."""
    return next(iter(_figures(title, kind)), "")


def _whole_figure(big: str, head: str, kind: str) -> str:
    """Gemini'nin vurgusu başlıktaki tutarın yalnız bir parçasıysa ("1 milyon") bütününü verir."""
    norm = re.sub(r"[Yy]üzde ", "%", re.sub(r"\blira\b", "TL", big))
    all_figs = _figures(head, kind)
    if all_figs and norm not in all_figs and re.search(r"kuruş|buçuk|(?<!\d )\bbin \d", _low(head)):
        return all_figs[0]  # bu yazılışlar rakama çevrildi ("2 lira 15 kuruş" -> 2,15): parçası sayıyla eşleşmez
    figs = [f for f in all_figs if _numbers(norm) <= _numbers(f)]
    if not figs or any(f in norm for f in figs):
        return norm
    same = [f for f in figs if f.startswith("%") == norm.startswith("%")]
    return (same or figs)[0]


def _cut_amount(head: str, source: str) -> bool:
    """Başlık, kaynaktaki bileşik tutarın yalnız ilk parçasını mı yazıyor ("1 milyon 750 bin" yerine "1 milyon")."""
    amounts = lambda x: set(re.findall(_FREE + _SCALED + _TAIL, x))
    src = amounts(source)
    return any(a not in src and any(b.startswith(a + " ") for b in src) for a in amounts(head))


# Haber metninde açıkça yazan yayıncı (uzun ad önce: "beIN Sports 1", "S Sport 2")
_CHANNEL_RE = re.compile(_B + r"(beın sports (?:haber|max ?\d|\d)|bein sports (?:haber|max ?\d|\d)|s sport plus|s sport 2|s sport|trt spor yıldız|trt spor|trt 1|"
                         r"a spor|a2|atv|ht spor|tivibu spor ?\d?|tabii|tv8,5|tv8|dmax|exxen|ekol sports)(?![\wçğıöşü])")
_CHANNEL_NAMES = {"trt spor": "TRT Spor", "trt spor yıldız": "TRT Spor Yıldız", "trt 1": "TRT 1", "a spor": "A Spor", "a2": "A2", "atv": "ATV",
                  "ht spor": "HT Spor", "s sport": "S Sport", "s sport 2": "S Sport 2", "s sport plus": "S Sport Plus", "tabii": "tabii",
                  "tv8": "TV8", "tv8,5": "TV8,5", "dmax": "DMAX", "exxen": "Exxen", "ekol sports": "Ekol Sports"}


def text_channel(text: str) -> str:
    """Haberin kendi yazdığı yayın kanalı ('canlı yayınlanacak' cümlesinden); yoksa boş."""
    for sent in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ])", str(text or "")):
        low = _low(sent)
        m = _CHANNEL_RE.search(low) if re.search(r"yayın|ekran", low) else None
        if m:
            name = m.group(1).replace("beın", "bein")
            return _CHANNEL_NAMES.get(name) or (name.replace("bein sports", "beIN Sports").replace("haber", "Haber").replace("max", "MAX")
                                                .replace("tivibu spor", "Tivibu Spor"))
    return ""


def kickoff_label(when: datetime, channel: str = "") -> str:
    """'23 Aralık 20:30 • A Spor'. Gün tarihle yazılır: video ertesi gün de izleniyor, 'yarın' yanlış anlaşılır."""
    return f"{when.day} {MONTHS[when.month - 1]} {when:%H:%M}" + (f" • {channel}" if channel else "")


# ---------------------------------------------------------------- seçim
def score_item(it: dict, kind: str, now_tr: datetime) -> int:
    """0 ya da altı: seriye girmez."""
    title, summ = it.get("t", ""), it.get("s", "")
    low = _low(f"{it.get('t_orig') or ''} {title} {summ}")
    if re.search(_B + "(?:" + (_NEWS_EXCLUDE if kind == "news" else _SPORT_EXCLUDE) + ")", low):
        return 0
    if kind == "sport" and (re.search(_SPORT_TITLE_EXCLUDE, _low(title)) or (_UPCOMING_RE.search(low) and not it.get("kickoff"))):
        return 0
    if len(title) < 20 or _DIRTY_RE.search(title):
        return 0
    if kind == "news" and it.get("c") in ("TEKNOLOJİ", "DÜNYA", "İLGİNÇ"):
        return 0  # çoğu yabancı kuruluş haberi (22.12.2026 denemesi: yabancı vakfın dolar hibesi)
    label, pts = topic_of(title, kind)
    if not label:
        label, pts = topic_of(summ, kind)
        pts //= 2
    if not label:
        return 0
    it["topic"] = label
    pts += 15 if big_figure(title, kind) else 0
    if _TEASE_RE.search(title):
        pts -= 18  # bilgi saklayan başlık
    if kind == "sport":
        pts += 18 if any(c in low for c in _BIG_CLUBS) else 0
        if re.search(r"konuk (?:edecek|olacak|ediyor|oluyor)|karşılaşacak|karşı karşıya|yarın", _low(title)):
            pts -= 25  # henüz oynanmamış maç "gecenin olayı" değil
    elif it.get("world"):
        return 0  # yabancı ülke ekonomisi okurun cebine dokunmuyor
    if it.get("d") and it["d"] < now_tr.strftime("%Y-%m-%d") and now_tr.hour >= 4:
        pts -= 12  # dünkü haber geride
    return pts


def _club(it: dict) -> str:
    low = _low(it.get("t", ""))
    return next((c for c in _BIG_CLUBS if c in low), "")


def rank_items(pool: list, kind: str, now_tr: datetime, recent: list, limit: int = 6) -> list:
    """Puana göre sıralı, birbirinden farklı olaylar; önce konu çeşitliliği, yetmezse aynı konudan tamamlanır."""
    scored = []
    for it in pool:
        s = 1000 if it.get("ready") else score_item(it, kind, now_tr)
        if s > 0 and not any(_same_event(it["t"], r) for r in recent):
            scored.append((s, it))
    scored.sort(key=lambda x: -x[0])
    uniq = []
    for _s, it in scored:
        if not any(_same_event(f"{it['t']}", f"{u['t']}") or _same_match(it, u) for u in uniq):
            uniq.append(it)
    first, rest, topics, clubs = [], [], set(), set()
    for it in uniq:
        cl = _club(it) if kind == "sport" else ""
        if it.get("ready") or (it.get("topic") not in topics and (not cl or cl not in clubs)):
            first.append(it)
            topics.add(it.get("topic"))
            clubs.add(cl)
        else:
            rest.append(it)
    return (first + rest)[:limit]


def _same_match(a: dict, b: dict) -> bool:
    """Skor kartı zaten varsa aynı maçın haberi ikinci madde olmaz."""
    for x, y in ((a, b), (b, a)):
        teams = x.get("teams")
        if teams:
            low = _low(f"{y.get('t', '')} {y.get('s', '')}")
            if all(_low(t) in low for t in teams):
                return True
    return False


def match_item(home: str, away: str, hs, as_, league: str, goals: list) -> dict:
    """Biten maçtan doğrudan veriyle madde (Gemini'ye gitmez): skor + golcü/dakika kartta görünür."""
    parts = [f"{g['minute']} {g['player']}".strip() for g in goals if g.get("player")]
    detail = ""
    for n in range(len(parts), 0, -1):
        cand = "Goller: " + ", ".join(parts[:n]) + (" ve diğerleri" if n < len(parts) else "")
        if len(cand) <= MAX_DETAIL:
            detail = cand
            break
    if not detail and str(hs) == "0" and str(as_) == "0":
        detail = "Karşılaşma golsüz tamamlandı."
    title = f"{home} {hs}-{as_} {away}"
    return {"t": title, "s": detail, "c": league, "topic": league, "big": f"{hs}-{as_}", "head": f"{home} - {away}",
            "detail": detail, "ready": True, "teams": (home, away)}


def fx_item(usd: list, eur: list) -> dict | None:
    """Dolar/TL ve Euro/TL günlük referans kurundan hazır madde (bir haftalık değişimle). Veri eksikse None."""
    if len(usd) < 6 or len(eur) < 6:
        return None

    def change(p):
        pct = round((p[-1][1] - p[-6][1]) / p[-6][1] * 100, 2)
        return "değişmedi" if pct == 0 else f"yüzde {dr._fmt_tr(abs(pct))} " + ("arttı" if pct > 0 else "azaldı")
    u, e = dr._fmt_tr(usd[-1][1]), dr._fmt_tr(eur[-1][1])
    head = f"Dolar {u} TL, son bir haftada {change(usd)}"
    return {"t": head, "s": "", "c": "EKONOMİ", "topic": "DÖVİZ", "big": f"{u} TL", "head": head, "ready": True,
            "detail": f"Euro {e} TL oldu ve son bir haftada {change(eur)}. Günlük referans kurdur."}


# ---------------------------------------------------------------- metin yazımı (Gemini + kural)
def _prompt(items: list, kind: str) -> str:
    rows = "\n".join(f"[{i}] BAŞLIK: {it['t']} | METİN: {it.get('s') or '-'}" for i, it in enumerate(items))
    ask = ("etki: haberin Türkiye'de yaşayan sıradan bir vatandaşın gelirine, giderine, borcuna ya da iş imkânına etkisi "
           "(3 doğrudan, 2 belirgin, 1 dolaylı, 0 yok; şirket, banka, borsa, yabancı kuruluş ve kurum içi haber 0)." if kind == "news"
           else "etki: haberin spor izleyicisi için önemi (3 çok önemli: sonuç, imza, sakatlık, ceza; 1 sıradan; 0 haber değeri yok).")
    return (
        "Türkçe haber editörüsün. Aşağıdaki her haber için bir video kartı metni yaz.\n"
        "KURALLAR:\n"
        "- YALNIZCA verilen başlık ve metindeki bilgiyi kullan. Tahmin, yorum, dış bilgi, tavsiye YOK.\n"
        f"- baslik: en çok {MAX_HEAD - 20} karakter, tam cümle, kendi sözcüklerinle; asıl bilgiyi (isim, oran, tutar) açıkça söyle. "
        "Oran, tutar, kadro sayısı varsa başlıkta da yaz ('oranlar belli oldu' DEĞİL, 'ilk oran yüzde 9,49 oldu'). "
        "Başlık tek başına anlaşılsın: fiyat, ücret, zam ya da kira yazıyorsan NEYİN ya da KİMİN olduğunu da yaz. "
        "Soru, ünlem, merak uyandırıp bilgi saklama yok. Haber bir kişiyle ilgiliyse (transfer, ayrılık, sakatlık) adını yaz; "
        "adı metinde yoksa o haberi atla.\n"
        "- vurgu: haberdeki en önemli veri, en çok 12 karakter, metindeki rakamla birebir (örnek: %9,49 ya da 8.939 ya da 2-1). "
        "Tutarı bölme: '1 milyon 750 bin lira' yerine '1 milyon' yazma (bu durumda uzun olabilir). "
        "Başlıkta ya da metinde oran, tutar veya skor varsa mutlaka yaz; rakam yoksa boş bırak.\n"
        f"- detay: başlıkta OLMAYAN ek bilgiyi veren tek tam cümle, en çok {MAX_DETAIL - 15} karakter. Ek bilgi yoksa boş bırak.\n"
        "- Haber bir teklif, beklenti ya da görüşmeyse bunu açıkça belirt; kesinleşmiş gibi yazma.\n"
        f"- {ask}\n"
        "- Listedeki HER haber için bir kayıt yaz; yalnız metni anlaşılmayan haberi atla.\n"
        'ÇIKTI: yalnızca JSON dizisi: [{"id":0,"etki":2,"baslik":"...","vurgu":"...","detay":"..."}]\n\nHABERLER:\n' + rows)


def _names_ok(text: str, source: str) -> bool:
    """Cümle başı dışındaki her özel ad kaynakta geçmeli."""
    src = re.findall(r"[a-z0-9]+", _fold(source))
    start = True
    for tok in text.replace("-", " ").split():
        core = tok.strip("\"“”'’.,;:!?()")
        first, start = start, tok[-1:] in ".!?:"
        if not core or not core[0].isupper():
            continue
        apostrophe = re.search(r"['’]", core)
        stem = re.sub(r"[^a-z0-9]", "", _fold(re.split(r"['’]", core)[0]))
        if not stem or (first and not apostrophe) or stem in ("tl", "turkiye", "avrupa"):
            continue
        if not any(w.startswith(stem[:5]) for w in src):
            return False
    return True


# Kesinlik/üstünlük iddiaları: kaynakta aynı ifade yoksa Gemini eklemiş demektir (22.12.2026 denemesi: "NBA tarihinde bir ilk")
_CLAIMS = (r"bir ilk", r"ilk kez|ilk defa", r"rekor", r"kesinleş", r"garanti", r"resmen|resmî|resmi", r"tarihi\b", r"tarihinde|tarihinin",
           r"en (?:çok|az|yüksek|büyük|düşük|iyi|kötü|fazla)", r"\btek\b", r"şampiyon", r"imzala", r"anlaş")


def _claims_ok(text: str, source: str) -> bool:
    t, src = _low(text), _low(source)
    return all(re.search(p, src) for p in _CLAIMS if re.search(p, t))


# Rakamı saklayan başlık: "oranlar belli oldu" gibi
_VAGUE_RE = re.compile(r"belli oldu|netleş|açıklandı$|duyuruldu$|dikkat çek|açıklama(?:lar)? yaptı$|değerlendirmelerde bulundu$|(?:hakkında|üzerine) konuştu$", re.I)


def _text_ok(text: str, source: str, limit: int) -> bool:
    return bool(text) and len(text) <= limit and not _DIRTY_RE.search(text) and not BAIT_RE.search(text) \
        and not isimsiz._FILLER_RE.search(text) and _numbers(text) <= _numbers(source) and _names_ok(text, source) \
        and _claims_ok(text, source)


def hides_name(head: str, it: dict) -> bool:
    """Okur kim olduğunu öğrenemiyor (isimsiz.py). Haberin kendi başlığı adı saklıyorsa yazılan başlıkta ad şart:
    "Fenerbahçe'nin istediği oyuncu için devreye girdi" kalıba uymaz ama yine isimsizdir."""
    return bool(isimsiz.find(head)) or (bool(isimsiz.find(it["t"])) and not isimsiz.has_name(head))


def validate_ai(obj: dict, it: dict, kind: str = "news") -> dict | None:
    source = f"{it['t']} {it.get('s', '')}"
    try:
        impact = int(obj.get("etki", 2))
    except (TypeError, ValueError):
        impact = 2
    if impact <= 0:
        it["skip"] = True  # seriye uygun değil: ikinci denemede sorulmaz
        return None
    head = " ".join(str(obj.get("baslik") or "").split()).rstrip(".!")
    vague = bool(_VAGUE_RE.search(head)) and not re.search(r"\d", head)
    if len(head) < 15 or "?" in head or vague or not _text_ok(head, source, MAX_HEAD):
        print(f"[SERİ] Gemini başlığı reddedildi ({len(head)} krk{', bilgi saklıyor' if vague else ''}, sayı farkı {sorted(_numbers(head) - _numbers(source))}, "
              f"iddia {'uygun' if _claims_ok(head, source) else 'kaynakta yok'}, "
              f"ad {'uygun' if _names_ok(head, source) else 'kaynakta yok'}): {head[:90]}")
        return None
    if _cut_amount(head, source):
        print(f"[SERİ] Gemini başlığı reddedildi (tutar yarım): {head[:90]}")
        return None
    if hides_name(head, it):
        print(f"[SERİ] Gemini başlığı reddedildi (kim olduğu yazmıyor): {head[:90]}")
        return None
    detail = " ".join(str(obj.get("detay") or "").split())
    if detail and (not _text_ok(detail, source, MAX_DETAIL) or not re.search(r"[.!][\"”']?$", detail)):
        detail = ""
    big = " ".join(str(obj.get("vurgu") or "").split())
    # Büyük rakam başlığın rakamı olmalı: yan bilgi büyüyünce kart yanlış okunuyor (22.12.2026: transfer haberinde "5 gol")
    is_clock = re.fullmatch(r"\d{1,2}[.:]\d{2}", big) and "saat" in _low(head)
    if not re.search(r"\d", big) or is_clock or re.fullmatch(r"\d{1,3}", big) or not _numbers(big) <= _numbers(head):
        big = big_figure(head, kind)
    else:
        big = _whole_figure(big, head, kind)
        if len(big) > 14 and big not in _figures(head, kind):
            big = big_figure(head, kind)
    return {"head": head, "detail": detail, "big": big, "etki": impact}


def _match_id(obj: dict, todo: list, used) -> int:
    """Metnin hangi habere ait olduğu: model id'yi kaydırabiliyor (yedek modelde görüldü), en çok ortak sözcüğe bakılır."""
    st = _stems(str(obj.get("baslik") or ""))
    best, best_n = -1, 1
    for i, it in enumerate(todo):
        n = len(st & _stems(f"{it['t']} {it.get('s', '')}")) + (0.5 if str(obj.get("id")) == str(i) else 0)
        if i not in used and n > best_n:
            best, best_n = i, n
    return best


def _rule_text(it: dict, kind: str) -> dict | None:
    """Gemini yoksa: başlık olduğu gibi + özetin ilk temiz cümlesi. Bilgi saklayan ya da uzun başlık elenir."""
    head = " ".join(it["t"].split()).rstrip(".!")
    if len(head) > 105 or _TEASE_RE.search(head) or hides_name(head, it):
        return None
    detail = ""
    for s in re.split(r"(?<=[.!?])\s+", it.get("s") or ""):
        if 30 <= len(s) <= MAX_DETAIL and re.search(r"[.!]$", s) and not BAIT_RE.search(s) and not isimsiz._FILLER_RE.search(s) \
                and not _same_event(s, head):
            detail = s
            break
    return {"head": head, "detail": detail, "big": big_figure(head, kind)}


def _ask(todo: list, kind: str, generate) -> dict | None:
    """{sıra: doğrulanmış metin}. Gemini yanıt vermediyse ya da yanıt bozuksa None."""
    try:
        r, model = generate({"contents": [{"parts": [{"text": _prompt(todo, kind)}]}],
                             "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}, timeout=40)
        if not model or r is None:
            return None
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        out = {}
        for obj in json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)):
            i = _match_id(obj, todo, out)
            if i >= 0:
                out[i] = validate_ai(obj, todo[i], kind)
        return out
    except Exception as exc:
        print(f"[SERİ] Gemini hatası: {str(exc)[:100]}")
        return None


def write_texts(items: list, kind: str, generate=None) -> list:
    """Maddelere head/detail/big ekler; yazılamayan ya da doğrulanamayan maddeyi atar. İlk ITEMS madde döner.
    Gemini yanıt verdiyse atladığı/yanlış yazdığı habere güvenilmez; kural tabanlı metin yalnız Gemini hiç yoksa.
    Eksik bölüm uygunsuz haberle tamamlanmaz: kalanlar bir kez daha sorulur, yine eksikse sonraki turda denenir."""
    answered = False
    for _attempt in range(2 if generate else 0):
        todo = [it for it in items if not it.get("head") and not it.get("skip")]
        if not todo or len(items) - len(todo) >= ITEMS:
            break
        ai = _ask(todo, kind, generate)
        if ai is None:
            break
        answered = True
        for i, txt in ai.items():
            if txt:
                todo[i].update(txt)
                # Konu etiketi yazılan başlığa göre: tam metinde geçen yan konu karta büyük yazılmasın
                branch = topic_of(f"{todo[i]['t']} {todo[i].get('s', '')}", kind)[0] if kind == "sport" else ""
                todo[i]["topic"] = (branch if branch in ("NBA", "BASKETBOL", "VOLEYBOL") else "") or topic_of(txt["head"], kind)[0] \
                    or topic_of(todo[i]["t"], kind)[0] \
                    or ("EKONOMİ" if kind == "news" else todo[i].get("topic", ""))
    if not answered:
        for it in items:
            if not it.get("head"):
                it.update(_rule_text(it, kind) or {})
    # Hazır maç maddesi önce, sonra etkisi yüksek olan; eşitlikte puan sırası
    # Açılışta ilk madde büyük gösterilir: eşit etkide rakamlı olan öne
    done = sorted((it for it in items if it.get("head")),
                  key=lambda it: (-9 if it.get("ready") else -it.get("etki", 2), not it.get("big")))
    out = []
    for it in done:
        # Ayrı haberler aynı olaya ait olabilir (başlıklar yeniden yazılınca belli olur)
        if not any(_same_event(it["head"], o["head"]) for o in out):
            out.append(it)
    return out[:ITEMS]


def published_items(data: dict, now_tr: datetime) -> list:
    """Son bir günde kendi paylaştığımız (zaten doğrulanmış) haberler."""
    min_day = (now_tr - timedelta(hours=24)).strftime("%Y-%m-%d")
    out = []
    for it in data.get("today_items", []) or []:
        if not it.get("title") or str(it.get("d", now_tr.strftime("%Y-%m-%d"))) < min_day:
            continue
        out.append({"t": str(it["title"]).strip(), "t_orig": it.get("title_orig", ""),
                    "s": clean_text(it.get("sum") or it.get("summary") or "", it["title"]),
                    "c": it.get("category", ""), "d": it.get("d", ""), "link": it.get("link", "")})
    return out


def _open_name(it: dict, generate) -> bool:
    """Paylaştığımız haber isimsiz süzgecinden önce ya da onsuz çıkmış olabilir (24.12.2026: "transferde dev çalım" 3. madde oldu).
    Başlığı adı saklıyorsa haber sayfasından ad yazılır; yazılamıyorsa madde seriye girmez."""
    if not isimsiz.find(it["t"]):
        return True
    art = {"title": it["t"], "summary": it.get("s", ""), "link": it.get("link", "")}
    if not isimsiz.apply(art, generate):
        return False
    it["t_orig"] = it.get("t_orig") or it["t"]
    it["t"], it["s"] = art["title"], clean_text(art.get("summary", ""), art["title"])[:700]
    return True


def pick_episode(kind: str, data: dict, now_tr: datetime, *, matches=(), fetch_fresh=None, prepare=None, enrich=None, is_world=None,
                 generate=None, filler=None, kickoff=None, stale=None) -> list:
    """Bölümün 3 maddesi ya da boş liste. Önce yeni RSS adayları ve paylaştıklarımız birlikte puanlanır;
    yalnız seçilen yeni adaylar `prepare` (sayfa metni + doğrulama) adımına gider.
    kickoff(madde) -> henüz oynanmamış maçın 'gün saat • kanal' yazısı ya da '' (sporda bot.py verir).
    stale(madde) -> doğruysa madde önceki günün maç sonucudur, bu gecenin olayı sayılmaz."""
    def is_stale(it):
        try:
            return bool(stale) and not it.get("ready") and stale(it)
        except Exception as exc:
            print(f"[SERİ] Maç günü denetlenemedi: {str(exc)[:80]}")
            return False
    def add_kickoff(it):
        if kickoff and not it.get("ready"):
            try:
                it["kickoff"] = kickoff(it)
            except Exception as exc:
                print(f"[SERİ] Maç saati bulunamadı: {str(exc)[:80]}")
    pool = list(matches) + published_items(data, now_tr)
    if fetch_fresh:
        try:
            cands = fetch_fresh() or []
            used = set(data.get("urls") or [])
            # Paylaştıklarımızın özeti kısa/kirli saklanıyor: akışta duran aslından bağlantısını al, tam metni okunabilsin
            links = {_fold(c["title"]): c.get("link", "") for c in cands}
            for it in pool:
                it["link"] = it.get("link") or links.get(_fold(it.get("t_orig") or it["t"])) or links.get(_fold(it["t"]), "")
            for c in cands:
                if c.get("link") in used:
                    continue
                if float(c.get("age_minutes") or 0) <= 20 * 60:
                    pool.append({"t": c["title"], "s": clean_text(c.get("summary", ""), c["title"]), "c": c.get("category", ""),
                                 "source": c.get("source", ""), "link": c.get("link", ""), "fresh": True, "_art": c})
        except Exception as exc:
            print(f"[SERİ] Yeni haberler alınamadı, paylaşılanlarla devam: {str(exc)[:100]}")
    if kind == "news" and is_world:
        for it in pool:
            it["world"] = bool(is_world({"title": it["t"], "summary": it.get("s", ""), "category": it.get("c", "")}))
    pool = [it for it in pool if not is_stale(it)]
    for it in pool:
        add_kickoff(it)
    ranked = rank_items(pool, kind, now_tr, (data.get(STATE_KEY) or {}).get("recent") or [], limit=18)
    ready = []
    for it in ranked:
        if len(ready) >= 10:
            break
        art = it.get("_art")
        if art is not None and prepare:
            try:
                if not prepare(art):
                    continue
            except Exception as exc:
                print(f"[SERİ] Haber hazırlanamadı: {str(exc)[:80]}")
                continue
            it["t"], it["s"] = art["title"], clean_text(art.get("summary", ""), art["title"])[:700]
            add_kickoff(it)
            if score_item(it, kind, now_tr) <= 0:
                continue  # tam metin gelince seri dışı kaldı (dava, siyaset, yatırım...)
        elif not it.get("ready") and not _open_name(it, generate):
            print(f"[SERİ] Atlandı (kim olduğu yazmıyor): {it['t'][:90]}")
            continue
        elif it.get("link") and enrich and not it.get("ready"):
            try:
                full = clean_text(enrich(it["link"], it.get("s", ""), it["t"]), it["t"])[:700]
                if len(full) > len(it.get("s", "")):
                    it["s"] = full
            except Exception as exc:
                print(f"[SERİ] Tam metin alınamadı: {str(exc)[:80]}")
            add_kickoff(it)
            if score_item(it, kind, now_tr) <= 0:
                continue
        ready.append(it)
    items = write_texts(ready, kind, generate)
    if filler and len(items) == ITEMS - 1:  # "her akşam" sözü tutulsun: tek eksik madde canlı veriyle tamamlanır
        try:
            extra = filler()
        except Exception as exc:
            print(f"[SERİ] Veri maddesi alınamadı: {str(exc)[:80]}")
            extra = None
        if extra and not any(it.get("topic") == extra["topic"] for it in items):
            items.append(extra)
    print(f"[SERİ] {len(pool)} aday, {len(ranked)} uygun, {len(items)} madde: " + " | ".join(i["head"] for i in items))
    return items if len(items) == ITEMS else []


# ---------------------------------------------------------------- açıklama
def date_tr(now_tr: datetime) -> str:
    d = now_tr - timedelta(hours=4)
    return f"{d.day} {MONTHS[d.month - 1]}"


def build_caption(kind: str, items: list, no: int, now_tr: datetime, follow_line: str) -> str:
    cfg = SERIES[kind]
    rows = []
    for n, it in enumerate(items, 1):
        head = it["t"] if it.get("teams") else it["head"]
        rows.append(f"{n}. {head}." + (f" {it['detail']}" if it.get("detail") else "")
                    + (f" Maç: {it['kickoff']}." if it.get("kickoff") else ""))
    # Hashtag o günün konularından (içerikle ilgisiz etiket yok), toplam en çok 5
    topics = [re.sub(r"[^a-zçğıöşü0-9]", "", dr._tr_lower(it.get("topic") or "")) for it in items]
    tags = list(cfg["tags"]) + [f"#{t}" for t in topics if t]
    # İlk satır haberin kendisi: "devamı" kesiminden önce görünen tek yer orası (kullanıcı isteği 21.12.2026)
    return "\n\n".join([rows[0], follow_line, *rows[1:], f"{cfg['caption']} | {date_tr(now_tr)}, Bölüm {no}"]
                       + ([cfg["note"]] if cfg["note"] else []) + [f"{cfg['handle']}\n{' '.join(dict.fromkeys(tags))}"])


# ---------------------------------------------------------------- çizim (1080x1920, data_reels stili)
def render_series_reel(out_path, kind, items, no, date_str, brand, duration=DURATION, audio_path=None, logos=None):
    """logos: madde başına takım logoları ([[PIL, ...], ...]); yoksa logosuz çizilir.
    Açılış (seri adı + 3 maddenin verisi) ve her madde için bir sahne. Metin sığmazsa ValueError: kesik kart yayınlanmaz."""
    cfg = SERIES[kind]
    brand = dr._check_brand(brand)
    accent = brand["accent"]
    if len(items) != ITEMS:
        raise ValueError("Seri bölümü 3 madde ister.")
    # Marka hapı ve kaynak notu zeminde; hap üstünde Instagram arayüzü yok
    base = dr._make_base(brand, cfg["note"], [(0.88, 0.17, 340, 0.55), (0.05, 0.85, 280, 0.25)])
    bright = dr._lighten(accent, 0.42)

    def fit(text, w, size, mn, bold, lines):
        f, ls, s = dr._fit_text(text, w, size, mn, bold, lines)
        if ls and ls[-1].endswith("…"):
            raise ValueError(f"Metin karta sığmadı: {text[:60]}")
        return f, ls, s

    ep = f"BÖLÜM {no}  •  {date_str}"
    name_font = min((fit(ln, dr.CONTENT_W, 148, 70, True, 1)[0] for ln in cfg["name"]), key=lambda f: f.size)
    logos = [list(x)[:2] for x in (logos or [])] + [[]] * ITEMS
    if any(logos):
        import takim_logo
    tease_logos = [[takim_logo.ready(lg, 84) for lg in logos[i]] for i in range(ITEMS)]

    def fit_big(text, w, size, mn):
        """Büyük veri tek satıra sığmazsa None: bölüm düşmez, başlık tek başına yazılır."""
        try:
            return fit(text, w, size, mn, True, 1) if text else None
        except ValueError:
            return None

    def topic(it):
        return _SHOWN_TOPIC.get(it.get("topic"), it.get("topic")) or it.get("c") or ""

    news = kind == "news"  # para serisinde açılış: kanca + ilk gelişme büyük + sıradaki ikisi
    teasers = []
    for i, it in enumerate(items):
        lead = news and i == 0
        # Büyük veri açılışta yalnız ilk maddede ve skorda: "300-500 TL FİYAT" neyin fiyatı olduğunu söylemiyordu (27.12.2026)
        big = fit_big(it.get("big"), dr.CONTENT_W - 92, 150, 60) if lead else \
            fit_big(it.get("big"), 330, 62, 30) if it.get("teams") else None
        label = it["head"]
        room = (500 if big and not lead else dr.CONTENT_W - 90) - 94 * len(tease_logos[i])
        size, lines = (52, 3) if lead else (40, 2 if news else 3)
        try:
            lab = fit(label, room, size, 24, True, lines)
        except ValueError:  # logoyla sığmıyorsa açılışta logosuz; maddenin kendi sahnesinde logo yine var
            tease_logos[i] = []
            lab = fit(label, 500 if big and not lead else dr.CONTENT_W - 90, size, 24, True, lines)
        teasers.append((big, lab, topic(it)))
    hook = fit(_HOOKS.get(items[0].get("topic"), _HOOK_DEFAULT), dr.CONTENT_W, 100, 64, True, 2) if news else None

    def place_logos(big, body_h, n):
        """Sahnede logoların yeri: büyük verinin sağı > üstü > sığmazsa konu satırının sağ ucu. (yer, boy)"""
        if not n:
            return "", 0
        for size in (190, 150):
            if big and dr._tw(big[0], big[1][0]) + n * (size + 20) + 20 <= dr.CONTENT_W:
                return "side", size
        if 440 + 150 + 30 + body_h <= dr.CONTENT_BOTTOM:
            return "top", 150
        return "label", 84

    scenes = []
    for it in items:
        big = fit_big(it.get("big"), dr.CONTENT_W, 230, 70)
        scenes.append({"big": big, "big_h": big[2] * 1.15 + 36 if big else 0,
                       "head": fit(it["head"], dr.CONTENT_W, 74, 50, True, 4),
                       "detail": fit(it["detail"], dr.CONTENT_W - 88, 44, 34, False, 4) if it.get("detail") else None,
                       "kick": fit("Maç: " + it["kickoff"], dr.CONTENT_W - 88, 46, 30, True, 1) if it.get("kickoff") else None,
                       "topic": dr._tr_upper(topic(it))})
        s = scenes[-1]
        det = s["detail"]
        lgs = logos[len(scenes) - 1]
        rest = (54 + len(det[1]) * det[2] * 1.35 + 76 if det else 0) + (KICK_H + 28 if s["kick"] else 0)
        if not big:  # rakamsız maddede büyük yazı yok: başlığın kendisi, alana sığdığı kadar büyür
            room = dr.CONTENT_BOTTOM - 440 - rest - (180 if lgs else 0)
            for size in range(100, s["head"][2], -6):
                f = dr._font(size, True)
                lines = dr._wrap(it["head"], f, dr.CONTENT_W)
                if len(lines) * size * 1.2 <= room and all(dr._tw(f, w) <= dr.CONTENT_W for w in it["head"].split()):
                    s["head"] = (f, lines, size)
                    break
        body = s["big_h"] + len(s["head"][1]) * s["head"][2] * 1.2 + rest
        s["logo_at"], size = place_logos(s["big"], body, len(lgs))
        s["logo_size"], s["logos"] = size, [takim_logo.ready(lg, size) for lg in lgs]

    def progress(im, idx, frac):
        gap, y = 14, 322
        w = (dr.CONTENT_W - gap * (ITEMS - 1)) / ITEMS
        for i in range(ITEMS):
            x = dr.SAFE_X + i * (w + gap)
            dr._rr(im, x, y, x + w, y + 10, 5, (51, 65, 85))
            f = 1.0 if i < idx else frac if i == idx else 0.0
            if f > 0.02:
                dr._rr(im, x, y, x + w * f, y + 10, 5, bright)

    marks: list = []  # son çizilen sahnenin parça kutuları (HyperFrames katmanları)

    def mark(x0, y0, x1, y1, kind):
        marks.append((max(0, x0), max(0, y0), min(dr.W, x1), min(dr.H, y1), kind))

    def block(y0, y1, kind="head"):
        mark(dr.SAFE_X - 8, y0, dr.SAFE_X + dr.CONTENT_W + 8, y1, kind)

    def row(im, d, i, y, h, a, title=""):
        """Açılıştaki tek madde kutusu: (skor) + başlığın tamamı; title verilirse üstünde konu etiketi."""
        block(y, y + h + 1, "row")
        bg, (lf, ll, ls), _tp = teasers[i]
        x0 = dr.SAFE_X + (1 - a) * 80
        dr._rr(im, x0, y, x0 + dr.CONTENT_W, y + h, 24, dr.CARD, a)
        dr._rr(im, x0, y, x0 + 12, y + h, 6, accent, a)
        cy = y + h / 2
        for j, lg in enumerate(reversed(tease_logos[i])):
            takim_logo.paste(im, lg, x0 + dr.CONTENT_W - 24 - 42 - j * 94, cy, 84, a)
        tx = x0 + 46
        if title:
            d.text((tx, y + 16), title, font=dr._font(28, True), fill=bright)
            cy += 18
        if bg:
            d.text((tx, cy), bg[1][0], font=bg[0], fill=bright, anchor="lm")
            tx += 360
        yy = cy - (len(ll) - 1) * ls * 0.6
        for ln in ll:
            d.text((tx, yy), ln, font=lf, fill=dr.WHITE, anchor="lm")
            yy += ls * 1.2

    def news_intro(im, d, t):
        dr._text(d, (dr.SAFE_X, 310), " ".join(cfg["name"]), dr._font(46, True), bright, 1)
        dr._text(d, (dr.SAFE_X, 372), ep, dr._font(30, True), dr.GREY, 1)
        hf, hl, hs = hook
        block(300, 422, "big")
        y = 434
        for ln in hl:  # ilk karede tam görünür (kapak ve kaydırmayı durduran kare)
            d.text((dr.SAFE_X, y), ln, font=hf, fill=dr.WHITE)
            y += hs * 1.14
        block(430, y + 16, "big")
        y += 26
        big, (lf, ll, ls), tp = teasers[0]
        big_h = big[2] * 1.2 if big else 0
        h = 96 + big_h + len(ll) * ls * 1.2
        block(y, y + h + 1, "row")
        dr._rr(im, dr.SAFE_X, y, dr.SAFE_X + dr.CONTENT_W, y + h, 28, dr.CARD, 1)
        dr._rr(im, dr.SAFE_X, y, dr.SAFE_X + 14, y + h, 7, accent, 1)
        d.text((dr.SAFE_X + 46, y + 24), tp, font=dr._font(32, True), fill=dr.GREY)
        yy = y + 72
        if big:
            d.text((dr.SAFE_X + 46, yy), big[1][0], font=big[0], fill=bright)
            yy += big_h
        for ln in ll:
            d.text((dr.SAFE_X + 46, yy), ln, font=lf, fill=dr.WHITE)
            yy += ls * 1.2
        y += h + 20
        rh = min(170, (dr.CONTENT_BOTTOM - y - 16) / 2)
        for i in (1, 2):
            a = dr._ease(dr._seg(t, 0.35 + i * 0.2, 0.3))
            if a > 0.01:
                row(im, d, i, y, rh, a, teasers[i][2])
            y += rh + 16

    def intro(im, d, t):
        if news:
            return news_intro(im, d, t)
        y = 372
        dr._text(d, (dr.SAFE_X, y), ep, dr._font(38, True), dr.GREY, 1)
        block(y - 8, y + 66, "big")
        y += 78
        step = int(name_font.size * 1.12)
        for i, ln in enumerate(cfg["name"]):
            dx = (1 - dr._ease(dr._seg(t, 0.0 + i * 0.06, 0.3))) * -60
            d.text((dr.SAFE_X + dx, y), ln, font=name_font, fill=bright if "3" in ln else dr.WHITE)
            mark(dr.SAFE_X - 8, y, dr.SAFE_X + dr.CONTENT_W + 8, y + step, "big")
            y += step
        y = max(y + 40, 960)
        for i in range(ITEMS):
            a = dr._ease(dr._seg(t, 0.15 + i * 0.12, 0.3))
            if a > 0.01:
                row(im, d, i, y + i * 160, 140, a)

    def scene(im, d, idx, t):
        s = scenes[idx]
        progress(im, idx, min(1.0, t / ITEM_SEC))
        f = dr._font(34, True)
        lab = f"{idx + 1}/{ITEMS}"
        dr._text(d, (dr.SAFE_X, 366), lab, f, bright, 1)
        lab_right = dr.SAFE_X + dr._tw(f, lab) + 24 + dr._tw(f, s["topic"]) + 8
        dr._text(d, (dr.SAFE_X + dr._tw(f, lab) + 24, 366), s["topic"], f, dr.GREY, 1)
        mark(dr.SAFE_X - 8, 358, lab_right, 420, "head")
        hf, hl, hs = s["head"]
        det = s["detail"]
        head_h = len(hl) * hs * 1.2
        det_h = (len(det[1]) * det[2] * 1.35 + 76) if det else 0
        at, size = s["logo_at"], s["logo_size"]
        total = s["big_h"] + head_h + (54 + det_h if det else 0) + (size + 30 if at == "top" else 0) \
            + (KICK_H + 28 if s["kick"] else 0)
        y = 440 + max(0, (dr.CONTENT_BOTTOM - 440 - total) * 0.42)
        a = dr._ease(dr._seg(t, 0.0, 0.35))
        n = len(s["logos"])
        for j, lg in enumerate(s["logos"]):
            if at == "top":
                cx, cy = dr.SAFE_X + size / 2 + j * (size + 24), y + size / 2
            else:
                cx = dr.SAFE_X + dr.CONTENT_W - size / 2 - (n - 1 - j) * (size + 20)
                cy = y + s["big"][2] * 0.6 if at == "side" else 386
            takim_logo.paste(im, lg, cx, cy + (1 - a) * 50, size, a)
            mark(cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2, "row")
        if at == "top":
            y += size + 30
        if s["big"]:
            bf, bl, _bs = s["big"]
            dr._text(d, (dr.SAFE_X, y + (1 - a) * 50), bl[0], bf, bright, a)
            mark(dr.SAFE_X - 8, y - 6, dr.SAFE_X + dr._tw(bf, bl[0]) + 14, y + s["big_h"] - 4, "big")
            y += s["big_h"]
        a = dr._ease(dr._seg(t, 0.12, 0.35))
        head_top = y - 4
        for ln in hl:
            dr._text(d, (dr.SAFE_X, y + (1 - a) * 40), ln, hf, dr.WHITE, a)
            y += hs * 1.2
        block(head_top, y + 14, "head" if s["big"] else "big")
        if det:
            y += 54
            a = dr._ease(dr._seg(t, 0.45, 0.4))
            if a > 0.01:
                block(y, y + det_h + 1, "row")
                y0 = y + (1 - a) * 40
                dr._rr(im, dr.SAFE_X, y0, dr.SAFE_X + dr.CONTENT_W, y0 + det_h, 26, dr.CARD, a)
                dr._rr(im, dr.SAFE_X, y0, dr.SAFE_X + 12, y0 + det_h, 6, accent, a)
                yy = y0 + 38
                for ln in det[1]:
                    d.text((dr.SAFE_X + 48, yy), ln, font=det[0], fill=dr._mix(dr.CARD, (226, 232, 240), a))
                    yy += det[2] * 1.35
            y += det_h
        if s["kick"]:  # henüz oynanmamış maç: gün, saat ve ardından kanal
            y += 28 if det else 54
            a = dr._ease(dr._seg(t, 0.6, 0.35))
            kf, kl, _ks = s["kick"]
            block(y, y + KICK_H + 1, "row")
            dr._rr(im, dr.SAFE_X, y, dr.SAFE_X + dr.CONTENT_W, y + KICK_H, 26, accent, a)
            dr._text(d, (dr.SAFE_X + 48, y + KICK_H / 2 + 1), kl[0], kf, dr._on_color(accent), a, anchor="lm")

    pages, gap = [], 14
    width = (dr.CONTENT_W - gap * (ITEMS - 1)) / ITEMS
    for idx in range(-1, ITEMS):
        marks.clear()
        full = base.copy()
        d = ImageDraw.Draw(full)
        intro(full, d, 9.0) if idx < 0 else scene(full, d, idx, 1.2)
        bg, bar = base.copy(), None
        if idx >= 0:
            for k in range(ITEMS):
                x = dr.SAFE_X + k * (width + gap)
                dr._rr(bg, x, 322, x + width, 332, 5, bright if k < idx else (51, 65, 85))
            bar = [dr.SAFE_X + idx * (width + gap), width]
        start = 0.0 if idx < 0 else INTRO_SEC + idx * ITEM_SEC
        end = INTRO_SEC if idx < 0 else duration if idx == ITEMS - 1 else start + ITEM_SEC
        pages.append({"full": full, "bg": bg, "rects": list(marks), "start": start, "len": end - start, "bar": bar})
    if hf_kart.scenes(out_path, base, pages, duration, bright, audio_path):
        return out_path
    n = int(round(duration * dr.FPS))
    settled = {}

    def frame(t):
        idx = -1 if t < INTRO_SEC else min(ITEMS - 1, int((t - INTRO_SEC) / ITEM_SEC))
        local = t if idx < 0 else t - INTRO_SEC - idx * ITEM_SEC
        if local > 1.2:  # hareket bitti: sahne bir kez çizilir, yalnız ilerleme çubuğu akar
            if idx not in settled:
                im = base.copy()
                d = ImageDraw.Draw(im)
                intro(im, d, 9.0) if idx < 0 else scene(im, d, idx, 1.0)
                settled[idx] = im
            im = settled[idx].copy()
            if idx >= 0:
                progress(im, idx, min(1.0, local / ITEM_SEC))
            return im
        im = base.copy()
        d = ImageDraw.Draw(im)
        intro(im, d, local) if idx < 0 else scene(im, d, idx, local)
        return im

    return dr._encode((frame(i / dr.FPS) for i in range(n)), out_path, dr.FPS, duration, audio_path)
