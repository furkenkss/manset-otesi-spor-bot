"""Özet paylaşımlarında her başlığın altına asıl bilgiyi veren tek cümle (furkan 25.12.2026: "direk içeriği ver").

Kural tabanlıdır, Gemini harcamaz: 25.12.2026 sabahı kota doluyken "Günün 5 Manşeti" yalnız başlıklardan oluştu,
iki hava uyarısı yan yana çıktı ve dolar kartında "bugün kaç lira?" yazdı.
"""
import re

import isimsiz

MAX_LINE = 240

_PROVINCE_RE = isimsiz.PROVINCE_RE

# Aynı konudan özet başına bir madde
_GROUPS = (
    ("hava", re.compile(r"meteoroloj|(?:sarı|turuncu|kırmızı)[\"”']?\s+kod|sağanak|fırtına|kar yağışı", re.I)),
    ("döviz", re.compile(r"(?<!\w)(?:dolar|euro|döviz)(?!\w)[^.]*(?:kur|kaç|ne kadar|fiyat|TL)", re.I)),
    ("altın", re.compile(r"(?<!\w)altın(?!\w)[^.]*(?:fiyat|kaç|ne kadar|gram|ons)|gram altın", re.I)),
    ("akaryakıt", re.compile(r"akaryakıt|benzin|motorin|(?<!\w)LPG(?!\w)", re.I)),
)
# Bilgi vermeyen cümle: soru, merak uyandırma, tanıtım
_EMPTY_RE = re.compile(r"\?|(?<!\w)(?:peki|işte|merak\w*|detaylar\w*|belli oldu|haberimiz\w*|tıklayın\w*|araştır\w*)(?!\w)", re.I)


def topic_group(title: str) -> str:
    return next((name for name, rx in _GROUPS if rx.search(title or "")), "")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“])", re.sub(r"\s+", " ", text or "")) if s.strip()]


def _words(text: str) -> set:
    return {w[:5] for w in re.findall(r"\w{4,}", isimsiz._nh._tr_lower(text))}


def _usable(sentence: str, title: str) -> bool:
    if not 30 <= len(sentence) <= MAX_LINE or not sentence.endswith((".", "!")):
        return False
    if _EMPTY_RE.search(sentence) or isimsiz._FILLER_RE.search(sentence):
        return False
    words = _words(sentence)
    return len(words - _words(title)) >= 2  # başlığın tekrarı bilgi değildir


def _outside_quotes(sentences: list[str]):
    """Yarıda başlayan alıntı cümlesi ("Rektör böyle bir karar almıştır") kimin sözü olduğu belli olmadan yayınlanmaz."""
    depth = 0
    for sentence in sentences:
        inside = depth > 0
        depth = max(0, depth + sentence.count("“") - sentence.count("”"))
        if sentence.count('"') % 2:
            depth = 0 if inside else 1
        if not inside and depth == 0:
            yield sentence


def content_line(title: str, summary: str, full: str = "") -> str:
    """Başlığın altında yayınlanacak bilgi cümlesi; yoksa ""."""
    if topic_group(title) == "hava":
        split = isimsiz.weather_split(f"{summary} {full}")
        if split:
            return split
        # "Bazı iller" değil, hangi iller: liste birkaç cümleye bölünebildiği için il sayan cümlelerin hepsi okunur
        listed = [s for s in _sentences(f"{summary} {full}") if len(set(_PROVINCE_RE.findall(s))) >= 2]
        cities = list(dict.fromkeys(_PROVINCE_RE.findall(" ".join([title] + listed))))
        if listed and len(cities) >= 2:
            return "Uyarıda adı geçen iller: " + ", ".join(cities[:20]) + "."
    for sentence in _outside_quotes(_sentences(summary)):
        if _usable(sentence, title):
            return sentence
    stems = _words(title)
    return next((s for s in _outside_quotes(_sentences(full)[:40]) if _usable(s, title) and len(_words(s) & stems) >= 2), "")
