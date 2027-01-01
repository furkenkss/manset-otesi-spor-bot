# -*- coding: utf-8 -*-
"""Haber metninin başındaki/sonundaki site artıklarını temizler (kural tabanlı, ağ yok; iki repoda aynı dosya).

Bazı siteler menü, etiket, başlık ve editör satırını haber metniyle aynı blokta veriyor:
"Trend: # Transfer ... Foto Galeri <başlık> 21.12.2026 22:30 Anadolu Ajansı <haber>" (NTV),
"Futbol Haberleri <başlık> <etiketler> <başlık> Editör: Ad Soyad <haber>" (Ajansspor). Haber cümlesine kadarı atılır.
Metin böyle bir kalıpla BAŞLAMIYORSA baş kısmına dokunulmaz.
"""
from __future__ import annotations

import re

_W = r"[A-ZÇĞİÖŞÜ][\wçğıöşüâîû.\-]*"
_NAV_START_RE = re.compile(rf"^\s*(?:Trend\s*:|HABERLER\b|Son Dakika Haberleri\b|(?:{_W}\s+){{1,3}}Haberleri\b)")
# Kesim noktaları: editör satırı, yayın saati (varsa ardından ajans adı)
_EDITOR_RE = re.compile(rf"Editör\s*:\s*{_W}\s+{_W}\s*")
_STAMP_RE = re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}\s*[-–]?\s*\d{1,2}:\d{2}\s*"
                       r"(?:(?:Anadolu Ajansı|AA|DHA|İHA|NTV|Demirören Haber Ajansı|İhlas Haber Ajansı)\b\s*)?")
_PREFIX_RE = re.compile(rf"^\s*(?:HABERLER\s+)?(?:Son Dakika Haberleri|(?:{_W}\s+){{1,3}}Haberleri)\b[\s.…:|]*")
_TAIL_RE = re.compile(
    r"\s*(?:Haberlerimizi Google['’]?\s?da Takip Edin|(?:Haberin\s+)?Devamı için tıklayınız|"
    r"\|\s*(?:Anadolu Ajansı|NTV|TRT Haber|Hürriyet|Milliyet|Sabah|Sözcü)\s*$)[\s.!]*", re.I)
# Haber metninin içine karışan bülten / "tercih edilen kaynak" çağrısı cümlesi (23.12.2026: son denetim Reels'i engelledi)
_PROMO_RE = re.compile(
    r"(?:Gelişmelerden anında haberdar olun|(?:Türkiye ve [Dd]ünyadaki )?[Ee]n güncel gelişmelerden haberdar olmak|"
    r"Google['’]?\s?da tercih edilen kaynak|Bu bir sıcak gelişme haberidir|Kısa süre içinde güncellenecektir|"
    r"Güncellemeler için (?:lütfen )?sayfayı)[^.!?…]*[.!?…]?"
    r"|[^.!?…]*@AACanli[^.!?…]*hesaplarını takip edebilirsiniz[.!?]?")
# Site telif notu: buradan sonrası haber değildir
_COPYRIGHT_RE = re.compile(r"\s*(?:www\.)?[\w\-]+\.com(?:\.tr)?\s+internet sitesinde yayınlanan\b.*$", re.I | re.S)
# Anadolu Ajansı dil menüsü: "... EDITION Türkçe English ... Bahasa Indonesia Español Spor Futbol <başlık> <haber>"
_EDITION_RE = re.compile(r"\bEDITION\s+Türkçe\s+English\b.{0,160}?\bEspañol\b\s*", re.S)
# Fotoğraf künyesi: "Reuters Son olarak ..." ("Reuters Haber Ajansı", "Reuters'a konuşan" dokunulmaz)
_CREDIT_RE = re.compile(r"^\s*(?:Reuters|AFP|Getty Images|Depo Photos|Shutterstock|IMAGO)\s+(?=[A-ZÇĞİÖŞÜ])")
# Ajans cümlenin öznesiyse ("Reuters ABD'li yetkililere dayandırdığı haberinde") künye değildir
_AGENCY_SUBJECT_RE = re.compile(r"haber|muhabir|ajans|aktar|dayandır|bildir|duyur|yazdı|göre|şirket|enstitü|institute|\binc\b", re.I)
# AA muhabir/tarih satırı: "Fatih Erel 22 Aralık 2026 • Güncelleme: 22 Aralık 2026 İSTANBUL"
_DAY = r"\d{1,2}\s+(?:Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)\s+20\d{2}"
_BYLINE_RE = re.compile(rf"(?:(?<=[.!?…]\s)(?:{_W}[\s,]+){{1,6}})?{_DAY}\s*•\s*Güncelleme\s*:\s*{_DAY}\s*(?:[A-ZÇĞİÖŞÜ]{{3,}}(?:/[A-ZÇĞİÖŞÜ]+)?\s+)?")
_HEAD_LIMIT = 900   # menü/başlık bloğu bundan uzun olmaz; haberin içindeki tarihler kesilmesin
_MIN_REST = 45

# Metne karışan BÜYÜK HARFLİ ara başlık (24.12.2026: "JAMES HARDEN ... İLK 10'A GİRDİ", "KOBİ'LER ... OLUŞTURDU").
# Yalnız cümle arasında, fiille biten ve ardından yeni cümle başlayan uzun dizi: kurum/kısaltma dizilerine dokunulmaz.
_CAPS_WORD = r"[\"“'‘(]*[A-ZÇĞİÖŞÜÂÎÛ0-9][A-ZÇĞİÖŞÜÂÎÛ0-9'’.,%:\-]*[\"”'’)?]*"
_SUBHEAD_RE = re.compile(rf"(?:^|(?<=[.!?…]\s)|(?<=[.!?…][\"”]\s))(?:{_CAPS_WORD}\s+){{4,}}{_CAPS_WORD}"
                         r"(?=\s+[\"“]?(?:[A-ZÇĞİÖŞÜ][a-zçğıöşü'’]|\d))")
_CAPS_VERB_RE = re.compile(r"(?:D[IİUÜ]|T[IİUÜ]|[AE]C[AE]K|YOR|M[IİUÜ]Ş)[\"”'’)?]*$")
# Basın toplantısı dolgusu: "Bakan Uraloğlu NTV'nin sorularını yanıtladı."
_INTERVIEW_RE = re.compile(
    r"(?:^|(?<=[.!?…]\s))[^.!?…]{0,80}?\b(?:NTV|CNN ?Türk|TRT Haber|A Haber|Habertürk|AA|Anadolu Ajansı)"
    r"(?:['’](?:n?[ıiuü]n|y?[ae]))?\s+sorularını\s+(?:yanıtladı|cevapladı|cevaplandırdı)\.\s*")


def _drop_subhead(m: "re.Match") -> str:
    block = m.group(0)
    long_words = [w for w in block.split() if sum(c.isalpha() for c in w) >= 4]
    return "" if len(long_words) >= 3 and _CAPS_VERB_RE.search(block) else block


# Fotoğraf alt yazısından kalan sözcük: "Resmi Beşiktaş'ın sezon başında..." ("Resmi Gazete'de" kalır)
_IMG_ALT_RE = re.compile(r"^\s*Resmi\s+(?!Gazete|Site|Kurum)(?=[A-ZÇĞİÖŞÜ][a-zçğıöşü]+['’])")


def _low(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").replace("’", "'").lower()


def _cut_repeated_title(text: str, title: str) -> str:
    """Haberin sonuna başlık bir daha yazılmışsa (yeni blok, çoğu kez yarım tırnakla biter) oradan sonrasını atar."""
    t = _low(title).strip(" .!?…\"'”“")
    low = _low(text)
    if len(t) < 25 or len(low) != len(text):
        return text
    i = low.find(t, 200)
    if i < 0 or not text[:i].rstrip().endswith((".", "!", "?", "…", '"', "”")):
        return text
    return text[:i].rstrip()


def strip_site_header(text: str, title: str = "") -> str:
    if not text:
        return text or ""
    text = _cut_repeated_title(_COPYRIGHT_RE.sub("", text), title)
    text = re.sub(r" {2,}", " ", _SUBHEAD_RE.sub(_drop_subhead, _QUOTE_HEAD_RE.sub("", _ORPHAN_QUOTE_RE.sub("", _INTERVIEW_RE.sub("", _TEASER_RE.sub("", text)))))).strip()
    out = _IMG_ALT_RE.sub("", _BYLINE_RE.sub("", _TAIL_RE.sub(" ", _PROMO_RE.sub(" ", text))).strip())
    no_credit = _CREDIT_RE.sub("", out)
    if len(no_credit) >= _MIN_REST and not _AGENCY_SUBJECT_RE.search(re.split(r"[.!?]\s", no_credit)[0]):
        out = no_credit
    edition = _EDITION_RE.search(out[:_HEAD_LIMIT])
    if not edition and not _NAV_START_RE.match(out):
        return out
    cut = edition.end() if edition else 0
    for rx in (_EDITOR_RE, _STAMP_RE):
        for m in rx.finditer(out[:_HEAD_LIMIT]):
            cut = max(cut, m.end())
    t = _low(title).strip(" .!?…")
    if len(t) >= 15:
        low = _low(out)
        if len(low) == len(out):  # konumlar birebir aynı olmalı
            i = low[:_HEAD_LIMIT].rfind(t)
            if i >= 0:
                cut = max(cut, i + len(t))
    rest = out[cut:].lstrip(" .!?…|:-–—") if cut else _PREFIX_RE.sub("", out)
    return rest if len(rest) >= _MIN_REST else out


# Başlık artıkları (26.12.2026: "Beşiktaş Fuzul-Körfez Basket:101-87 (MAÇ SONUCU)" kartta aynen çıktı)
_TITLE_TAG = r"(?:MA[ÇçC]\s+(?:SONUCU(?:\s*[-–—]\s*YAZILI\s+[ÖöO]ZET)?|[ÖöO]ZET[İIiı])|[ÖöO]ZET(?:\s+[İIiı]ZLE)?)"
_TITLE_TAG_RE = re.compile(rf"\s*\(\s*{_TITLE_TAG}\s*\)|\s*[|–—-]\s*{_TITLE_TAG}\s*$|^\s*{_TITLE_TAG}\s*[|:–—-]\s*", re.I)
# Kesme işareti düşmüş kurum adı (30.12.2026: "TÜBİTAKtan Görünmezlik Pelerini")
_ACRONYM_RE = re.compile(r"\b(TÜBİTAK|TÜİK|TBMM|BDDK|TCMB|AFAD|SGK|MEB|SPK|TDK|TOKİ|YÖK|ÖSYM)(?=(?:t[ae]n?|d[ae]n?|n[ıiuü]n|y[ae])\b)")
# Alıntının ortasından başlayan metin ve tırnak içinde büyük harfli ara başlık (30.12.2026:
# "...ortaya koymak istiyoruz.' sözlerini sarf etti. 'ÜST ÜSTE GALİBİYETLER ELDE ETMEMİZ GEREKİYOR' Sarı...")
_ORPHAN_QUOTE_RE = re.compile(r"^[^'‘“\"]{0,300}?[.!?…]['’”\"]\s*(?:sözlerini|ifadelerini|dedi|diye)\b[^.!?…]*[.!?…]\s*")
_QUOTE_HEAD_RE = re.compile(r"['‘“\"](?:[A-ZÇĞİÖŞÜÂÎÛ0-9,\-]+\s+){3,}[A-ZÇĞİÖŞÜÂÎÛ0-9,\-]+['’”\"]\s+(?=[A-ZÇĞİÖŞÜ][a-zçğıöşü])")  # ardından yeni cümle: tırnaklı pankart yazısı kalır
# Ters açılış tırnağı (31.12.2026: "kadar geldi: ’Seni her yerde...")
_OPEN_QUOTE_RE = re.compile(r"(^|[\s(:])’(?=[A-ZÇĞİÖŞÜ])")
# Başka habere davet eden slogan (31.12.2026: Real Madrid haberinin sonunda "Galatasaray işi bitirdi, anlaşma tamam!";
# furkan 1.01.2027: paylaşmadan önce denetle ve engelle)
_SLOGAN = r"(?:(?:anlaşma|imza)(?:lar)? tamam(?!lan)|işi(?:ni)? bitir(?:di(?:ler)?|iyor(?:lar)?)\b)"
_SLOGAN_RE = re.compile(_SLOGAN, re.I)
_TEASER_RE = re.compile(rf"(?<=[.!?…])\s+[^.!?…]{{0,80}}{_SLOGAN}[^.!?…]{{0,40}}!['’”\"]?", re.I)
_GLUED_COLON_RE = re.compile(r"(?<=[^\W\d_]):(?=[^\s/:])")


_QUAKE_KM_RE = re.compile(r"\[\s*\d+(?:[.,]\d+)?\s*km\s*\]\s*")  # AFAD ham başlığındaki "[173.73 km]"


def slogans(headline: str, text: str = "") -> list:
    """Yayından önce engellenecek slogan cümleleri: başlıktaki her "işi bitirdi / anlaşma tamam", metinde yalnız ünlemlisi
    (ünlemsiz "maçta işi bitirdi" haber cümlesidir)."""
    out = [headline.strip()] if _SLOGAN_RE.search(headline or "") else []
    return out + [s.strip() for s in re.findall(r"[^.!?…\n]+[.!?…]*", text or "")
                  if s.rstrip().endswith("!") and _SLOGAN_RE.search(s) and s.strip() not in out]


def clean_title(title: str) -> str:
    """Başlıktaki "(MAÇ SONUCU)" gibi site etiketini siler, iki noktadan sonraki eksik boşluğu koyar."""
    t = str(title or "")
    out = _ACRONYM_RE.sub(r"\1'", _GLUED_COLON_RE.sub(": ", _TITLE_TAG_RE.sub("", _QUAKE_KM_RE.sub("", _OPEN_QUOTE_RE.sub(r"\1'", t))))).strip()
    return out or t
