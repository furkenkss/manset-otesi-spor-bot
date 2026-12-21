"""Caption başındaki köşeli parantezli etiketi ([GÜNDEM], [SON DAKİKA], [MAÇ GÜNÜ] ...) sona hashtag olarak taşır.

Kullanıcı isteği (21.12.2026): Instagram'da "devamı" demeden görünen tek kısım ilk satır; orada [gündem] gibi
bir etiket boşa yer kaplıyor ve paylaşımı bot işi gibi gösteriyordu. İlk satır artık haberin kendisi,
kategori sondaki hashtag satırının başında (#gündem). Ağ çağrısı yok, kural tabanlı.
"""
from __future__ import annotations

import re

MAX_TAGS = 5  # account_guard.MAX_HASHTAGS ile aynı (açıklamada en çok 5 hashtag)

_LEAD_LABEL_RE = re.compile(r"^\[([^\]\n]{1,40})\][ \t]*(.*)$")
_HASHTAG_RE = re.compile(r"#[\wçğıöşüâîûÇĞİÖŞÜÂÎÛ]+")


def tr_lower(text: str) -> str:
    """Türkçe küçük harf: I -> ı, İ -> i (str.lower() 'İ'yi 'i̇' yapar)."""
    return (text or "").replace("I", "ı").replace("İ", "i").lower()


def label_to_hashtag(label: str) -> str:
    """'GÜNDEM' -> '#gündem', 'SÜPER LİG' -> '#süperlig', 'SON DAKİKA' -> '#sondakika', '1. LİG' -> '#1lig'."""
    core = re.sub(r"[^0-9a-zçğıöşüâîû]", "", tr_lower(label))
    return f"#{core}" if core else ""


def _is_hashtag_line(line: str) -> bool:
    toks = line.split()
    return bool(toks) and all(t.startswith("#") for t in toks)


def move_label_to_hashtag(caption: str, max_tags: int = MAX_TAGS) -> str:
    """İlk satır '[ETİKET] metin' ise: ilk satır 'metin' olur, etiket sondaki hashtag satırının başına eklenir.

    - Etiket tek başına bir satırsa ('[SÜPER LİG PUAN DURUMU]') başlık olarak köşeli parantezsiz kalır, hashtag eklenmez.
    - Aynı hashtag zaten varsa (büyük/küçük harf fark etmez) tekrar eklenmez, başa alınır.
    - Hashtag satırı en çok `max_tags` etiket tutar; yoksa en sona yeni satır olarak eklenir.
    """
    text = caption or ""
    if not text.lstrip().startswith("["):
        return text
    lines = text.strip().split("\n")
    m = _LEAD_LABEL_RE.match(lines[0].strip())
    if not m:
        return text
    label, rest = m.group(1).strip(), m.group(2).strip()
    if not rest:
        lines[0] = label  # tek başına başlık: parantezsiz başlık olarak kalsın
        return "\n".join(lines)
    lines[0] = rest
    tag = label_to_hashtag(label)
    if not tag:
        return "\n".join(lines)
    if len(lines) > 1 and _is_hashtag_line(lines[-1]):
        existing = [t for t in lines[-1].split() if tr_lower(t) != tag]
        lines[-1] = " ".join([tag] + existing[: max(max_tags - 1, 0)])
    else:
        lines.append(tag)
    return "\n".join(lines)


def caption_category_key(caption: str) -> str:
    """Raporlar için kategori anahtarı: eski '[ETİKET]' ya da yeni sondaki hashtag satırının ilk etiketi ('#gündem')."""
    cap = (caption or "").strip()
    m = _LEAD_LABEL_RE.match(cap.split("\n", 1)[0].strip()) if cap else None
    if m:
        return label_to_hashtag(m.group(1))
    lines = [ln.strip() for ln in cap.splitlines() if ln.strip()]
    if lines and _is_hashtag_line(lines[-1]):
        return tr_lower(lines[-1].split()[0])
    return ""
