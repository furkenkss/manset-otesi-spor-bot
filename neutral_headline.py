"""Tarafsız başlık editörü: yüklü/yanlı/sansasyonel ifadeleri olguyu koruyarak nötrleştirir.

İki katman:
 (a) Kural tabanlı (ağ yok, Gemini harcamaz): yargılayıcı nitelemeler ve sansasyon kalıpları silinir.
     Silme sonrası dilbilgisi bozulursa (sahipsiz ek, boşalmış başlık, çift kelime...) kural UYGULANMAZ.
 (b) Kural yetmediyse ve başlıkta hâlâ yüklü ifade varsa tek kısa Gemini isteği (gemini_client zinciri).
     Çıktı doğrulanır: orijinaldeki tüm sayılar ve özel isimler korunmalı, yeni sayı/isim eklenmemeli,
     bozuk Türkçe olmamalı. Doğrulama düşerse kural sonucu, o da yoksa orijinal başlık kullanılır.

Resmi "terör örgütü" nitelemeleri (PKK, FETÖ, DEAŞ vb.) ve ajans dili korunur; yalnız yorum/yargı katan
nitelemeler hedeflenir. Tekrar kontrolü için orijinal başlık `article["title_orig"]` içinde tutulur.
İki repoda (haber + spor) aynı çekirdek; spor reposunda ek olarak "SPOR SANSASYON KALIPLARI" bölümü vardır.
"""
from __future__ import annotations

import re

_UP = "A-ZÇĞİÖŞÜ"
_ORG = r"(?:PKK|KCK|PYD|YPG|FETÖ|PDY|DEAŞ|IŞİD|DHKP|MLKP|HDP|DEAS)"

# Yargı/suç bağlamı: "katil" burada nitelemeden çok hukuki sözcüktür, dokunma
_CRIME_CTX_RE = re.compile(
    r"zanlı|sanık|şüpheli|tutuklan|yakalan|gözaltı|cinayet|mahkeme|ceza|dava|hüküm|iddianame|katili|katiller",
    re.IGNORECASE,
)

# (desen, yerine) çiftleri; sırayla uygulanır. Hepsi küçük/büyük harf duyarsız.
_RULES: list[tuple[re.Pattern, str]] = []


def _r(pat: str, repl: str = "") -> None:
    _RULES.append((re.compile(pat, re.IGNORECASE), repl))


# "Fransa'da sular durulmuyor! Sarı ..." -> "Fransa'da Sarı ..." (yer bilgisi kalır, sansasyon cümlesi gider)
_r(r"(\b[\wÇĞİÖŞÜçğıöşü]+['’](?:da|de|ta|te|dan|den|tan|ten))\s+(?:sular\s+durulmuyor|ortalık\s+karıştı|"
   r"ortalık\s+savaş\s+alanına\s+döndü|ipler\s+koptu|kıyamet\s+koptu|gerilim\s+tırmanıyor)\s*[!:]+\s*(?=[" + _UP + r"])", r"\1 ")
# Baştaki ünlemli çığlıklar: "Flaş! ", "Şok! ", "Son dakika flaş gelişme: "
_r(r"^\s*(?:flaş|şok|skandal|olay|bomba|dehşet|inanılmaz|müthiş|korkunç)(?:\s+(?:gelişme|haber|iddia|açıklama))?\s*[!:]+\s*")
_r(r"^\s*(?:flaş|şok)\s+(?:flaş|şok)\b[\s!:]*")
# Yüklü sıfatlar (devlet/kişi için yargılayıcı); yalnız büyük harfli ada bağlıysa ve resmi örgüt değilse
_r(r"\b(?:eli\s+kanlı|kanlı\s+elli)\s+(?=(?!" + _ORG + r")[" + _UP + r"])")
_r(r"\b(?:terörist|terör\s+devleti|soykırımcı|işgalci\s+ve\s+katil|katil|cani|hain|alçak|rezil|kasap|"
   r"faşist|diktatör)\s+(?=(?!" + _ORG + r")[" + _UP + r"])")
# Sansasyon sıfatları/kalıpları
_r(r"\b(?:çok|herkesin)\s+konuşulacak\s+")
_r(r"\bherkes(?:in)?\s+(?:bunu|bunları)\s+konuşuyor\b[\s!:,]*")
_r(r"\bbomba\s+(?=(?:iddia|açıklama|gelişme|transfer|karar|haber|itiraf|sözler|hamle))")
_r(r"\bşok(?:e\s+eden)?\s+(?=(?:iddia|gelişme|karar|açıklama|ifade|görüntü|görüntüler|olay|sözler|itiraf|haber|zam|hamle|sonuç|etki|bilanço|rapor|detay|detaylar))")
_r(r"\bşoke\s+eden\s+")
_r(r"\bskandal\s+(?=(?:karar|açıklama|iddia|görüntü|görüntüler|sözler|hamle|gelişme|ifade|olay|tavır|tepki|zam))")
_r(r"\bolay\s+(?=(?:yaratan|yaratacak|iddia|açıklama|karar|sözler|hamle|transfer|görüntü|görüntüler|tepki|itiraf))")
_r(r"\bflaş\s+(?=(?:gelişme|karar|açıklama|iddia|haber|hamle))")
_r(r"\bkan\s+donduran\s+")
_r(r"\b(?:yürek\s+burkan|yürek\s+sızlatan|içler\s+acısı|akılalmaz|akıl\s+almaz|inanılmaz|dehşete\s+düşüren|"
   r"nefes\s+kesen|çılgın|şaşırtan|şaşkına\s+çeviren)\s+(?=\w)")
_r(r"\b(?:inanamayacaksınız|şaşıracaksınız|bakın\s+ne\s+oldu)\b[\s!:,.]*")

# --- SPOR SANSASYON KALIPLARI (yalnız spor reposu) ---
# "Kimse ne olduğunu anlamadı..." gibi cümle sonu tık tuzakları (başlık kesilmiş olsa bile) silinir
_r(r"\s*[!?.:]+\s*(?:kimse|herkes|hiç\s+kimse)\s+(?:ne\s+olduğunu|ne\s+yaptığını|bunu|buna|bu\s+golü|bu\s+hareketi)[^!?]*[!?.…]*\s*$")
_r(r"\b(?:kimse|herkes)\s+ne\s+olduğunu\s+anlamadı\b[\s!:,.…]*")
_r(r"\b(?:neye\s+uğradığını\s+şaşırdı|ağzı\s+açık\s+kaldı|şoke\s+oldu)\b[\s!:,.…]*")
# "olay istek", "olay hareket", "olay gol" -> "olay" sansasyon sıfatı silinir
_r(r"\bolay\s+(?=(?:istek|hareket|gol|çıkış|davranış|talep|cevap|yanıt|tavır|paylaşım|kutlama|jest|tepki|sözler))")
_r(r"\b(?:şaşırtan|şaşırtıcı|akılalmaz|akıl\s+almaz|büyük\s+şok|şok\s+eden)\s+(?=\w)")
_r(r"\bbomba\s+(?=(?:transfer|iddia|açıklama|gelişme|karar|haber|hamle|teklif))")
_r(r"\bflaş\s+flaş\b[\s!:]*")
_r(r"\b(?:yürekleri\s+ağza\s+getiren|nefes\s+kesen|çılgın)\s+(?=\w)")


_LOADED_LEFTOVER_RE = re.compile(
    r"siyasi\s+enkaz|kan\s+dondur|sular\s+durulm|herkes\w*\s+(?:bunu\s+)?konuş|çılgına\s+döndü|ortalık\s+(?:yan|karış|savaş)|"
    r"küplere\s+bin|çıldır|pes\s+dedirt|tarihi\s+gaf|eli\s+kanlı|\bkatil\b|\bterörist\b|\bcani\b|\bhain\b|"
    r"\brezil\b|fiyasko|kıyamet\s+kop|ipler\s+kop|yer\s+yerinden\s+oyna|ateş\s+püskürt|dehşet\s+saç|"
    r"çok\s+konuşulacak|\bşok\b|\bskandal\b|bomba\s+(?:iddia|açıklama|gelişme)|\bflaş\b|!|yürek\s+burk|"
    r"tokat\s+gibi|fena\s+çaktı|ağzını\s+bozdu|ağır\s+bombardıman|pervasız|rezalet|utanç\s+verici|"
    r"görülmemiş\s+skandal|sapık|olay\s+(?:istek|hareket)|kimse\s+ne\s+olduğunu|neye\s+uğradığını",
    re.IGNORECASE,
)

_MOJIBAKE_RE = re.compile(r"(?:Ã[¼¶§œ–‡]|Ä[±Ÿ°žŸ]|Å[Ÿž]|â€|\ufffd|Ã\xa0)")


def _tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def has_loaded_phrase(title: str) -> bool:
    """Başlıkta (kural sonrası bile) yüklü/sansasyonel ifade var mı?"""
    t = title or ""
    # Resmi örgüt adı geçen "terörist" ifadeleri ajans dilidir; "terörist" tek başına yüklü sayılmaz
    if re.search(_ORG, t) and re.search(r"\bterörist\b", t, re.IGNORECASE):
        t = re.sub(r"\bterörist\b", "", t, flags=re.IGNORECASE)
    return bool(_LOADED_LEFTOVER_RE.search(t))


def _tidy(t: str) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    t = re.sub(r"\s+([,.:;!?])", r"\1", t)
    t = re.sub(r"([:;,])\s*\1+", r"\1", t)
    t = re.sub(r"^[\s:;,.\-–—!]+", "", t)
    t = re.sub(r"\s*[:;,\-–—]\s*$", "", t)
    # baş harf büyük
    if t:
        t = {"i": "İ", "ı": "I"}.get(t[0], t[0].upper()) + t[1:]
    return t.strip()


def _grammar_ok(t: str) -> bool:
    """Silme sonrası başlık hâlâ düzgün mü? Sahipsiz ek, çift kelime, boşalmış başlık = hayır."""
    if len(t) < 20:
        return False
    if re.search(r"(?<![\wÇĞİÖŞÜçğıöşü])['’]\w", t):          # sahipsiz "'nun" eki
        return False
    words = _tr_lower(t).split()
    for a, b in zip(words, words[1:]):
        if a == b and len(a) > 2:                              # "karar karar"
            return False
    if re.search(r"[:;,]\s*[:;,.]", t):
        return False
    if re.match(r"^(?:ve|veya|ile|ama|fakat|de|da|ki|mi|mı|için)\b", _tr_lower(t)):
        return False
    return True


def _fix_midbang(t: str) -> str:
    """Ünlemler: sondakiler silinir; ortadakiler (ardından büyük harf gelirse) noktaya, aksi halde silinir."""
    t = re.sub(r"!+\s*$", "", t)
    t = re.sub(r"^((?:\S+\s+){0,2}\S+)!+\s+(?=[" + _UP + r"])", r"\1: ", t)   # kısa çığlık -> iki nokta
    t = re.sub(r"!+\s+(?=[" + _UP + r"])", ". ", t)
    t = re.sub(r"!+", "", t)
    return t


def rule_neutralize(title: str) -> str:
    """Kural katmanı. Dilbilgisi bozulursa ilgili kural atlanır; hiçbiri uygulanamazsa orijinal döner."""
    cur = re.sub(r"\s+", " ", title or "").strip()
    if not cur:
        return title or ""
    crime = bool(_CRIME_CTX_RE.search(cur))
    for pat, repl in _RULES:
        if crime and "cani" in pat.pattern:
            # katil/cani/terörist sıfat kuralı hukuki bağlamda atlanır
            continue
        new = pat.sub(repl, cur)
        if new == cur:
            continue
        new = _tidy(new)
        if _grammar_ok(new):
            cur = new
    if "!" in cur:
        new = _tidy(_fix_midbang(cur))
        if _grammar_ok(new):
            cur = new
    return cur


# ----------------------------------------------------------------------------
# Gemini katmanı + doğrulama
# ----------------------------------------------------------------------------
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
_TOKEN_RE = re.compile(r"[\wÇĞİÖŞÜçğıöşü]+(?:['’][\wçğıöşü]+)?")


def _numbers(t: str) -> set[str]:
    return {n.replace(".", "").replace(",", "") for n in _NUM_RE.findall(t or "")}


def _names(t: str) -> list[tuple[str, bool]]:
    """Cümle ortasındaki büyük harfli sözcükler (özel ad adayları): (kök, hepsi_büyük_mü)."""
    out = []
    toks = list(_TOKEN_RE.finditer(t or ""))
    for i, m in enumerate(toks):
        w = m.group(0)
        stem = re.split(r"['’]", w)[0]
        if len(stem) < 2 or not stem[0].isalpha() or not (stem[0].isupper()):
            continue
        # cümle/başlık başındaki sözcük özel ad sayılmaz (ama kısaltmalar sayılır)
        prev = (t[: m.start()]).rstrip()
        sentence_start = (i == 0) or prev.endswith((".", "!", "?", ":", "|", "–", "-", "“", '"'))
        allcaps = stem.isupper() and len(stem) >= 2
        if sentence_start and not allcaps:
            continue
        out.append((stem, allcaps))
    return out


def _stem_in(stem: str, text_l: str, allcaps: bool) -> bool:
    s = _tr_lower(stem)
    if allcaps:
        return s in text_l
    return s[: max(4, len(s) - 3)] in text_l


def validate_rewrite(orig: str, new: str, max_len: int | None = None) -> tuple[bool, str]:
    """Gemini çıktısı: olgu, sayı ve özel adlar korunmuş mu; yeni bilgi eklenmiş mi; Türkçe sağlam mı."""
    new = (new or "").strip()
    if not new:
        return False, "boş"
    if "\n" in new or len(new) > (max_len or max(len(orig), 40)):
        return False, "uzun/çok satır"
    if len(new) < 20 or len(new.split()) < 3:
        return False, "çok kısa"
    if _MOJIBAKE_RE.search(new) or re.search(r"[*_`#<>{}\[\]]", new):
        return False, "bozuk karakter/işaret"
    if re.search(r"\.{3}|…\s*$", new) and not re.search(r"\.{3}|…", orig):
        return False, "üç nokta"
    if new.endswith("!") or "!" in new:
        return False, "ünlem"
    if re.match(r"^(?:başlık|tarafsız|nötr|işte)\b", _tr_lower(new)):
        return False, "açıklama öneki"
    if _numbers(orig) != _numbers(new):
        return False, "sayılar değişti"
    new_l = _tr_lower(new)
    for stem, caps in _names(orig):
        if not _stem_in(stem, new_l, caps):
            return False, f"özel ad düştü: {stem}"
    orig_l = _tr_lower(orig)
    for stem, caps in _names(new):
        if not _stem_in(stem, orig_l, caps):
            return False, f"yeni özel ad: {stem}"
    if not _grammar_ok(new):
        return False, "dilbilgisi"
    if has_loaded_phrase(new):
        return False, "hâlâ yüklü"
    # Yeni içerik sözcüğü oranı: orijinalde olmayan sözcükler çoğunluktaysa yeni bilgi riski
    ow = {w[:5] for w in re.findall(r"\w+", orig_l) if len(w) > 3}
    nw = [w[:5] for w in re.findall(r"\w+", new_l) if len(w) > 3]
    if nw and sum(1 for w in nw if w not in ow) / len(nw) > 0.5:
        return False, "çok yeni sözcük"
    return True, "ok"


_AI_CACHE: dict[str, str] = {}


def _ai_rewrite(title: str, max_len: int, requests_mod=None) -> str:
    try:
        from gemini_client import generate_content
    except Exception:
        return ""
    prompt = (
        "Bir Türk haber ajansı editörüsün. Aşağıdaki haber başlığını tarafsız yeniden yaz. Kurallar: "
        "1) Olguyu, tüm özel isimleri ve tüm sayıları AYNEN koru. 2) Yargı, hakaret, benzetme ve sansasyon ifadelerini çıkar "
        "(ör. 'eli kanlı', 'enkaz', 'sular durulmuyor', 'çok konuşulacak', 'şok', 'skandal'). "
        "3) Yeni bilgi, yorum veya tahmin EKLEME. 4) Ünlem ve üç nokta kullanma. 5) Resmi örgüt adlarını (PKK, FETÖ, DEAŞ) ve "
        "'terör örgütü' gibi yerleşik ajans dilini değiştirme. "
        f"6) En fazla {max_len} karakter, tek satır, ajans üslubu, doğru Türkçe. "
        "Sadece yeni başlığı döndür; tırnak, açıklama veya ek metin yazma.\n\n"
        f"Başlık: {title}"
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}],
               "generationConfig": {"temperature": 0.1, "maxOutputTokens": 80}}
    try:
        resp, _m = generate_content(payload, timeout=8, requests_mod=requests_mod)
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


def neutralize_title(title: str, use_ai: bool = True, requests_mod=None) -> tuple[str, str]:
    """(yeni_başlık, yöntem). yöntem: 'temiz' | 'kural' | 'gemini' | 'kural+orijinal'. Hata durumunda orijinal döner."""
    orig = re.sub(r"\s+", " ", title or "").strip()
    if not orig:
        return title or "", "temiz"
    try:
        ruled = rule_neutralize(orig)
        method = "kural" if ruled != orig else "temiz"
        if has_loaded_phrase(ruled) and use_ai:
            key = ruled
            if key in _AI_CACHE:
                cand = _AI_CACHE[key]
            else:
                cand = _ai_rewrite(ruled, max_len=max(len(ruled), 60), requests_mod=requests_mod)
                _AI_CACHE[key] = cand
            if cand:
                ok, why = validate_rewrite(orig, cand, max_len=max(len(orig), 60))
                if ok:
                    return cand, "gemini"
                print(f"[TARAFSIZ-BASLIK] Gemini çıktısı reddedildi ({why}): {cand[:80]}")
            return ruled, ("kural+orijinal" if method == "temiz" else "kural")
        return ruled, method
    except Exception as exc:  # asla yayını bozma
        print(f"[TARAFSIZ-BASLIK] hata, orijinal kullanılıyor: {str(exc)[:80]}")
        return orig, "temiz"


def apply_neutral_title(article: dict, use_ai: bool = True, requests_mod=None) -> str:
    """Haberin başlığını yerinde nötrleştirir; orijinal `title_orig`'te kalır (tekrar kontrolü onunla çalışır)."""
    if not isinstance(article, dict):
        return ""
    orig = article.get("title", "") or ""
    new, method = neutralize_title(orig, use_ai=use_ai, requests_mod=requests_mod)
    if new and new != orig and len(new) >= 20:
        article.setdefault("title_orig", orig)
        article["title"] = new
        print(f"[TARAFSIZ-BASLIK] ({method}) {orig[:90]}  ->  {new[:90]}")
        return method
    return "temiz"
