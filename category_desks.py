"""Kategori masaları: her kategori için kural tabanlı yayın öncesi denetçi.

Gemini kotası harcamaz; her turda, kart/Reels/Story üretilmeden ÖNCE seçilen haber üzerinde çalışır.
İki repoda (haber + spor) aynı dosyadır.

Masalar:
- Görüntü Vaadi Masası (tüm kategoriler): Bizde yayıncı videosu yok (telif). Başlık/özet "O anlar kamerada",
  "kameraya yansıdı", "görüntüler ortaya çıktı" diyorsa bu vaat temizlenir; aksi halde kullanıcı video bekleyip
  sabit fotoğraf görür (sıfır tık tuzağı).
- Afet / Son Dakika Masası (GÜNDEM, DÜNYA): Deprem büyüklüğünü metinden okur. Türkiye'de >= 5.0 ya da dünyada
  >= 6.5 taze deprem haberi "büyük olay" sayılır ve SON DAKİKA etiketi alır. Anma, yıl dönümü, senaryo, uzman
  uyarısı gibi gerçek olay olmayan deprem haberleri elenir.
- Kategori Uyum Masası: kart etiketinin (EKONOMİ, TEKNOLOJİ...) içerikle uyuşmasını bot.py'deki
  refine_news_category yapar; burada yalnızca not düşülür.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

# ----------------------------------------------------------------------------
# Görüntü vaadi (video yokken "o anlar kamerada" demek)
# ----------------------------------------------------------------------------
_VP_CORE = (
    r"(?:kamerada|kameralarda|kameraya\s+yansıdı|kameralara\s+yansıdı|kameraya\s+takıldı|kameralara\s+takıldı|"
    r"kamerayla\s+görüntülendi|kameralar\s+tarafından\s+görüntülendi|güvenlik\s+kamerasında|"
    r"güvenlik\s+kameralarında|cep\s+telefonu\s+kamerasında|cep\s+telefonuyla\s+görüntülendi|"
    r"görüntülendi|kayda\s+alındı|kayıt\s+altına\s+alındı|anbean\s+kaydedildi|saniye\s+saniye\s+kaydedildi|"
    r"ortaya\s+çıktı)"
)
# Başlığın ayrı bir parçası olarak gelen vaat: "...: O anlar kamerada", "- İşte o görüntüler", "O anlar..."
_VP_END = r"[\s!.…?]*"
_VP_SEGMENT_RE = re.compile(
    r"^\s*(?:işte\s+)?(?:o\s+)?(?:an(?:ı|ları|lar)|görüntü(?:ler|leri)?|video(?:su)?|dehşet\s+anları|panik\s+anları)?"
    r"\s*(?:saniye\s+saniye\s+|anbean\s+)?" + _VP_CORE + _VP_END + r"$|"
    # "O anlar", "İşte o anlar", "O anlar böyle görüntülendi", "İşte o görüntüler", "O kareler ..." (en çok 4 ek sözcük)
    r"^\s*(?:işte\s+)?(?:o|bu)\s+(?:anlar|anları|anı|görüntüler|görüntüleri|görüntü|kareler|kareleri|saniyeler)\b(?:\s+\S+){0,4}" + _VP_END + r"$|"
    r"^\s*(?:anbean|saniye\s+saniye)\b(?:\s+\S+){0,4}" + _VP_END + r"$|"
    r"^\s*(?:video|izle|görüntülü\s+haber|video\s+haber)" + _VP_END + r"$",
    re.IGNORECASE,
)
# Başlık parçalayıcı: iki nokta, dikey çizgi, tire ve cümle sonu (! ? ... …) ayracı
_VP_SPLIT_RE = re.compile(r"(\s*[:|]\s*|\s+[-–—]\s+|(?<=[!?…])\s+|(?<=\.\.\.)\s+)")
# Başlığın sonunda bitişik gelen vaat: "Van'da deprem anı kameraya yansıdı"
_VP_TAIL_RE = re.compile(
    r"\s+(?:ve\s+)?(?:o\s+)?(?:an(?:ı|ları|lar)|görüntü(?:ler|leri)?)\s+(?:saniye\s+saniye\s+|anbean\s+)?" + _VP_CORE + r"\s*[!.]*\s*$",
    re.IGNORECASE,
)
_VP_TAIL_VERB_RE = re.compile(
    r"\s+(?:saniye\s+saniye\s+|anbean\s+)?(?:kameraya\s+yansıdı|kameralara\s+yansıdı|kamerada|"
    r"kameraya\s+takıldı|kameralara\s+takıldı|güvenlik\s+kamerasında|kayda\s+alındı)\s*[!.]*\s*$",
    re.IGNORECASE,
)
# Vaat silinince kalan başlık çekimli bir fiille bitiyorsa tam cümledir ("... döndü", "... kapattı")
_FINITE_END_RE = re.compile(r"(?:dı|di|du|dü|tı|ti|tu|tü|yor|acak|ecek|mış|miş|muş|müş)(?:lar|ler)?[\s.!?,…]*$", re.IGNORECASE)
# Abartı / görüntü vaadi taşıyan başlık: sade bir başlık yazılamadan paylaşılmaz (bkz. isimsiz.py)
SENSATIONAL_RE = re.compile(r"savaş\s+alan|korku\s+dolu|dehşet|panik\s+an|şoke\s|yürek|film\s+gibi|nefes\s+kes|kamerada|kameraya|"
                            r"kameralara|\bo\s+anlar", re.IGNORECASE)
_VP_TAG_RE = re.compile(r"\s*[\(\[]\s*(?:video|görüntülü|izle|foto\s*galeri)\s*[\)\]]\s*", re.IGNORECASE)
# Özetteki vaat cümleleri
_VP_SENTENCE_RE = re.compile(
    r"(?:o\s+anlar|o\s+görüntüler|anları|anı|görüntüler)\s+(?:saniye\s+saniye\s+|anbean\s+)?" + _VP_CORE + r"|"
    r"kameraya\s+yansı|kameralara\s+yansı|güvenlik\s+kamera|cep\s+telefonu\s+kamera|"
    r"videoyu\s+izle|haberin\s+videosu|görüntüleri\s+izle|videoya\s+bakın|görüntülerde\s+(?:görül|yer\s+al)|"
    r"kameralar\s+tarafından|kameraya\s+takıl|"
    # Kısa, tek başına duran vaat cümleleri: "O anlar...", "İşte o anlar.", "Anbean kaydedildi.", "İşte o görüntüler."
    r"^\s*(?:işte\s+)?(?:o|bu)\s+(?:anlar|anları|anı|görüntüler|görüntüleri|görüntü|kareler|kareleri)\b(?:\s+\S+){0,5}[\s.!?…]*$|"
    r"^\s*(?:anbean|saniye\s+saniye)\b(?:\s+\S+){0,5}[\s.!?…]*$",
    re.IGNORECASE,
)


def _tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def _strip_tail(text: str) -> str:
    out = _VP_TAIL_RE.sub("", text).strip()
    out = _VP_TAIL_VERB_RE.sub("", out).strip()
    return re.sub(r"\s*[:\-–—|,]\s*$", "", out).strip()


def strip_video_promise_title(title: str) -> str:
    """Video olmayan paylaşımda başlıktaki görüntü vaadini temizler. Yarım başlık bırakmaz (24.12.2026:
    "...savaş alanına döndü: Korku dolu anlar kamerada" -> "...: Korku dolu" diye yayınlandı)."""
    t = _VP_TAG_RE.sub(" ", title or "")
    t = re.sub(r"\s+", " ", t).strip()
    segs = [s.strip() for s in _VP_SPLIT_RE.split(t)[0::2] if s.strip()]
    if len(segs) > 1:
        # Vaat taşıyan parça BÜTÜNÜYLE atılır; sonundan sözcük koparılmaz
        kept = [s for s in segs if not (_VP_SEGMENT_RE.match(s) or _VP_TAIL_RE.search(s) or _VP_TAIL_VERB_RE.search(s))]
        if len(kept) == len(segs):
            return t
        if kept:
            return re.sub(r"[\s!:…]+$", "", ": ".join(kept))
    cut = _strip_tail(t)
    if cut == t or not cut or _FINITE_END_RE.search(cut):
        return cut
    # Kalan yarım kalacaksa ("Feci kazada dehşet") başlık olduğu gibi bırakılır; anlaşılırlık denetimi yeniden yazar
    return t


def strip_video_promise_summary(summary: str) -> str:
    """Özetten 'o anlar kameraya yansıdı', 'videoyu izleyin' gibi cümleleri çıkarır."""
    s = re.sub(r"\s+", " ", summary or "").strip()
    if not s:
        return s
    sentences = re.split(r"(?<=[.!?])\s+", s)
    kept = [x for x in sentences if not _VP_SENTENCE_RE.search(x)]
    if not kept:
        return s
    return " ".join(kept).strip()


def has_video_promise(text: str) -> bool:
    t = text or ""
    if _VP_SENTENCE_RE.search(t) or _VP_TAG_RE.search(t) or _VP_TAIL_VERB_RE.search(t):
        return True
    segs = _VP_SPLIT_RE.split(re.sub(r"\s+", " ", t).strip())[0::2]
    return len(segs) > 1 and any(_VP_SEGMENT_RE.match(x) for x in segs)


# ----------------------------------------------------------------------------
# Deprem / büyük olay
# ----------------------------------------------------------------------------
_MAG_RE = re.compile(
    r"(?<![\d.,])(\d{1,2}[.,]\d{1,2}|\d)\s*(?:['’`]?\s*(?:lık|lik|luk|lük)\b|"
    r"büyüklüğünde|büyüklüğündeki|şiddetinde|şiddetindeki|büyüklüğünde(?:ki)?|magnitude|richter)",
    re.IGNORECASE,
)
_MAG_RE2 = re.compile(r"(?:büyüklüğü|şiddeti|büyüklük)\s*(?:ise\s*)?:?\s*(\d{1,2}[.,]\d{1,2})", re.IGNORECASE)

_QUAKE_NOT_EVENT = (
    "yıl dönümü", "yıldönümü", "anma", "anıldı", "tatbikat", "senaryo", "beklenen deprem", "olası deprem",
    "olası bir deprem", "beklentisi", "uzmanı", "uzmanlar", "prof.", "profesör", "6 şubat",
    "depremlerin ardından", "depremlerinin ardından", "depremlerinden etkilenen", "depremlerinde",
    "deprem sigortası", "dask", "kentsel dönüşüm", "deprem konutu", "deprem konutları", "deprem bölgesinde",
    "deprem riski", "fay hattı", "deprem mi", "son depremler", "nerede deprem", "hissedildi mi", "sallandı mı",
    "depremzede", "konteyner", "kura", "hak sahipleri", "anahtar teslim",
)
_TR_PLACES = (
    "türkiye", "adana", "adıyaman", "afyon", "ağrı", "aksaray", "amasya", "ankara", "antalya", "ardahan", "artvin",
    "aydın", "balıkesir", "bartın", "batman", "bayburt", "bilecik", "bingöl", "bitlis", "bolu", "burdur", "bursa",
    "çanakkale", "çankırı", "çorum", "denizli", "diyarbakır", "düzce", "edirne", "elazığ", "erzincan", "erzurum",
    "eskişehir", "gaziantep", "giresun", "gümüşhane", "hakkari", "hatay", "ığdır", "ısparta", "isparta", "istanbul",
    "izmir", "kahramanmaraş", "karabük", "karaman", "kars", "kastamonu", "kayseri", "kırıkkale", "kırklareli",
    "kırşehir", "kilis", "kocaeli", "konya", "kütahya", "malatya", "manisa", "mardin", "mersin", "muğla", "muş",
    "nevşehir", "niğde", "ordu", "osmaniye", "rize", "sakarya", "samsun", "siirt", "sinop", "sivas", "şanlıurfa",
    "şırnak", "tekirdağ", "tokat", "trabzon", "tunceli", "uşak", "van", "yalova", "yozgat", "zonguldak",
    "marmara", "ege", "akdeniz", "afad", "kandilli",
)


def earthquake_magnitude(text: str) -> float | None:
    """'5.7'lik', '5,7 büyüklüğünde', 'büyüklüğü 4.9' gibi ifadelerden deprem büyüklüğünü okur."""
    tl = _tr_lower(text)
    if "deprem" not in tl and "sarsıntı" not in tl:
        return None
    vals = []
    for m in list(_MAG_RE.finditer(tl)) + list(_MAG_RE2.finditer(tl)):
        try:
            v = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        if 2.0 <= v <= 9.9:
            vals.append(v)
    return max(vals) if vals else None


_PAST_YEAR_RE = re.compile(r"\b(?:19\d{2}|20[01]\d|202[0-5])\b")


def is_real_earthquake_event(text: str) -> bool:
    """Taze, gerçek bir deprem haberi mi? (anma, geçmiş deprem, uzman uyarısı, konut haberi değil)"""
    tl = _tr_lower(text)
    if "deprem" not in tl:
        return False
    if _PAST_YEAR_RE.search(tl):
        return False
    return not any(x in tl for x in _QUAKE_NOT_EVENT)


_MONTHS = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")
_DATE_RE = re.compile(r"(?<![\d.,])(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s+(" + "|".join(_MONTHS) + r")\b")


def only_old_dates(text: str, today: date | None = None) -> bool:
    """Metinde anılan günlerin hepsi 2 gün ya da daha eskiyse True (4 gün önceki deprem yeni SON DAKİKA olmasın)."""
    today = today or datetime.now(timezone(timedelta(hours=3))).date()
    ages = []
    for m in _DATE_RE.finditer(_tr_lower(text)):
        try:
            day = date(today.year, _MONTHS.index(m.group(3)) + 1, int(m.group(2) or m.group(1)))
        except ValueError:
            continue
        ages.append((today - day).days % 365)  # gelecek tarih büyük çıkmasın: aşağıda ayrıca elenir
    return bool(ages) and all(2 <= a <= 60 for a in ages)


def _is_turkey_related(text: str) -> bool:
    tl = _tr_lower(text)
    return any(re.search(r"\b" + re.escape(p), tl) for p in _TR_PLACES)


MIN_SHARED_QUAKE = 4.0  # furkan 29.12.2026: altındaki deprem hiçbir yerde paylaşılmaz
ALERT_QUAKE = 4.0       # Türkiye'de bu ve üzeri, 5 dakikalık tarayıcıyla hemen paylaşılır


def _quake_headline_mag(title: str, text: str = "") -> float | None:
    """Başlık deprem diyorsa büyüklük: önce başlıktan, başlıkta yoksa metinden."""
    if not re.search(r"deprem|sarsıntı|sallan|sarsıl", _tr_lower(title)):
        return None
    return earthquake_magnitude(f"{title} deprem") or earthquake_magnitude(f"{title} {text}")


def is_small_quake(title: str, text: str = "") -> bool:
    mag = _quake_headline_mag(title, text)
    return mag is not None and mag < MIN_SHARED_QUAKE


def alert_quake_reason(title: str, text: str = "") -> str:
    """Türkiye'de 4,0+ taze deprem: tek 1. kademe kaynak yeter (29.12.2026: 2 saatlik tarama 25 dk geciktirdi)."""
    mag = _quake_headline_mag(title, text)
    blob = f"{title} {text}"
    if mag is None or mag < ALERT_QUAKE or not is_real_earthquake_event(blob) or not _is_turkey_related(blob) or only_old_dates(blob):
        return ""
    return f"Türkiye'de {mag:.1f} büyüklüğünde deprem"


def major_earthquake_reason(text: str, title: str | None = None) -> str:
    """Büyük deprem ise kısa gerekçe, değilse boş string döner. title verilirse depremin BAŞLIKTA geçmesi şarttır:
    özete sızan başka haberin deprem cümlesi dava haberini "Afet Masası" son dakikası yapıyordu (21.12.2026)."""
    if title is not None and not re.search(r"deprem|sarsıntı|sallan|sarsıl|\b[4-9][.,]\d\b", _tr_lower(title)):
        return ""
    if not is_real_earthquake_event(text):
        return ""
    mag = earthquake_magnitude(text)
    if mag is None:
        return ""
    if mag >= 5.0 and _is_turkey_related(text):
        return f"Türkiye'de {mag:.1f} büyüklüğünde deprem"
    if mag >= 6.5:
        return f"{mag:.1f} büyüklüğünde büyük deprem"
    return ""


# ----------------------------------------------------------------------------
# Masa turu
# ----------------------------------------------------------------------------
def desk_review(article: dict, allow_video_promise: bool = False) -> list[str]:
    """Haberi yerinde düzeltir (title/summary) ve büyük olayları işaretler. Yapılanların listesini döner.

    article["desk_major_event"]: büyük olay gerekçesi (SON DAKİKA etiketi için)
    """
    notes: list[str] = []
    if not article:
        return notes
    title = article.get("title", "") or ""
    summary = article.get("summary", "") or ""

    if not allow_video_promise:
        if has_video_promise(title) or has_video_promise(summary) or _VP_TAIL_RE.search(title):
            article["video_haberi"] = True  # haberin görüntüsü bizde yok: yalnız görüntüden ibaretse paylaşılmaz
        new_title = strip_video_promise_title(title)
        if new_title != title:
            if len(new_title) >= 20:
                notes.append(f"Görüntü Vaadi Masası: başlıktaki video vaadi silindi ('{title}' → '{new_title}')")
                article["title"] = new_title
            else:
                # Başlık vaatten ibaretse özetin ilk cümlesini başlık yap
                first = re.split(r"(?<=[.!?])\s+", strip_video_promise_summary(summary))[0].rstrip(".").strip()
                if 20 <= len(first) <= 140:
                    article["title"] = first
                    notes.append("Görüntü Vaadi Masası: başlık özetin ilk cümlesiyle değiştirildi")
                elif new_title:
                    article["title"] = new_title
        new_sum = strip_video_promise_summary(summary)
        if new_sum != summary.strip() and new_sum:
            article["summary"] = new_sum
            notes.append("Görüntü Vaadi Masası: özetteki video vaadi cümlesi silindi")

    blob = f"{article.get('title', '')} {article.get('summary', '')}"
    reason = major_earthquake_reason(blob, title=article.get("title", ""))
    if reason and not only_old_dates(blob):
        article["desk_major_event"] = reason
        notes.append(f"Afet Masası: {reason} → SON DAKİKA adayı")
    return notes
