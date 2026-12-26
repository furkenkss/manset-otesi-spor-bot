# -*- coding: utf-8 -*-
"""Ek fotoğraf uygunluğu (kural tabanlı, ağ yok).

Reels kurgusunda ve yedek görselde başka bir haberin fotoğrafı ancak AYNI OLAYI anlatıyorsa kullanılır.
Eskiden iki ortak sözcük yetiyordu: "Fenerbahçe" + "Beşiktaş" geçen her haber eşleşiyor, basketbol haberine
Göztepe futbolcularının fotoğrafı giriyordu (21.12.2026). Artık:
- branş aynı olmalı (basketbol / voleybol / motor / tenis / futbol),
- öteki haberin başlığında bu haberde hiç geçmeyen bir kulüp olmamalı,
- kulüp adları ve genel spor sözcükleri dışında en az 2 ortak sözcük (oyuncu adı, olay) olmalı.
"""
from __future__ import annotations

import re

import takim_logo

_BRANCHES = (
    ("voleybol", re.compile(r"\b(?:voleybol|filenin|sultanlar ligi|efeler ligi|vakıfbank|eczacıbaşı|smaçör|set vermedi)")),
    ("basketbol", re.compile(r"\b(?:basketbol|basket\b|euroleague|eurocup|nba|wnba|bsl\b|pota(?:da|sı|sına|ya|nın)?\b|ribaund|"
                             r"anadolu efes|fenerbahçe beko|beşiktaş gain|alperen şengün|adem bona)")),
    ("motor", re.compile(r"\b(?:formula 1|f1\b|motogp|grand prix)")),
    ("tenis", re.compile(r"\b(?:tenis|wimbledon|roland garros|atp\b|wta\b)")),
)
_CATEGORY_BRANCH = {"BASKETBOL": "basketbol", "NBA": "basketbol", "KADIN BASKETBOLU": "basketbol",
                    "VOLEYBOL": "voleybol", "KADIN VOLEYBOLU": "voleybol", "FORMULA 1": "motor"}

_CLUBS = (
    "galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor", "başakşehir", "samsunspor", "göztepe", "eyüpspor",
    "konyaspor", "antalyaspor", "alanyaspor", "kasımpaşa", "rizespor", "sivasspor", "kayserispor", "gaziantep",
    "hatayspor", "demirspor", "bodrum", "kocaelispor", "gençlerbirliği", "karagümrük", "erzurumspor", "çorum",
    "amedspor", "bandırmaspor", "sakaryaspor", "ankaragücü", "bursaspor", "esenler", "anadolu efes", "bahçeşehir",
    "türk telekom", "tofaş", "karşıyaka", "real madrid", "barcelona", "atletico", "manchester united",
    "manchester city", "liverpool", "arsenal", "chelsea", "tottenham", "newcastle", "bayern", "dortmund",
    "leverkusen", "juventus", "inter", "milan", "napoli", "roma", "lazio", "psg", "marsilya", "monaco", "lyon",
    "ajax", "benfica", "porto", "sevilla", "villarreal", "real sociedad",
)
_CLUB_RE = re.compile(r"\b(" + "|".join(re.escape(c) for c in _CLUBS) + r")(?=['’]|\b|spor|l[ıiuü]|d[ae]n?\b|n[ıiuü]n\b)")

# Konuyu belirlemeyen sözcükler (ilk 5 harf karşılaştırılır)
_GENERIC = {w[:5] for w in (
    "açıklama", "açıkladı", "açıklandı", "ağırlayacak", "avrupa", "basketbol", "başkan", "başkanı", "belirlendi", "belli",
    "bonservis", "büyük", "canlı", "çarpıcı", "dakika", "derbi", "derbisi", "detay", "dikkat", "eksik", "erkek", "erken",
    "euroleague", "flaş", "futbol", "futbolcu", "galibiyet", "geldi", "gelişme", "golcü", "günü", "haber",
    "hafta", "hakem", "hangi", "hazırlık", "ilgili", "işte", "kadın", "kadro", "kadrosu", "kanalda", "karar",
    "karşılaşma", "konferans", "konuştu", "kulübü", "kupası", "ligde", "ligi", "maçı", "maçın", "mağlubiyet",
    "milli", "muhtemel", "müjde", "oldu", "olay", "oyuncu", "öncesi", "önemli", "rakip", "resmen", "resmi", "saat",
    "sakat", "sakatlık", "sezon", "sonra", "sonrası", "sonuç", "sözleri", "spor", "sürpriz", "süper", "şampiyon",
    "takım", "taraftar", "teklif", "teknik", "direktör", "transfer", "trendyol", "türkiye", "voleybol", "yayın",
    "yeni", "yıldız", "zaman", "istiyor", "talep", "rekor",
)}


def _low(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def branch(article: dict) -> str:
    """Haberin branşı; başka branş işareti yoksa futbol. Önce başlık, sonra kategori, sonra özet."""
    title = _low(article.get("title_orig") or article.get("title", ""))
    for name, rx in _BRANCHES:
        if rx.search(title):
            return name
    if article.get("category") in _CATEGORY_BRANCH:
        return _CATEGORY_BRANCH[article["category"]]
    summary = _low(article.get("summary", ""))
    for name, rx in _BRANCHES:
        if rx.search(summary):
            return name
    return "futbol"


def clubs(text: str) -> set:
    return set(_CLUB_RE.findall(_low(takim_logo.without_person_names(text))))


def _story_words(title: str) -> set:
    text = _CLUB_RE.sub(" ", _low(title))
    text = re.sub(r"['’][a-zçğıöşüâîû]+", " ", text)
    return {w[:5] for w in re.findall(r"[a-zçğıöşüâîû0-9]{4,}", text)} - _GENERIC


def same_story(main: dict, other: dict) -> bool:
    """other haberinin fotoğrafı main haberinde kullanılabilir mi (aynı olay)?"""
    if not other or other.get("link") == main.get("link"):
        return False
    if branch(main) != branch(other):
        return False
    mt = main.get("title_orig") or main.get("title", "")
    ot = other.get("title_orig") or other.get("title", "")
    if clubs(ot) - clubs(f"{mt} {main.get('summary', '')}"):
        return False
    return len(_story_words(mt) & _story_words(ot)) >= 2


def related_same_story(main: dict, candidates: list | None, limit: int = 3) -> list:
    return [c for c in (candidates or []) if same_story(main, c)][:limit]


def links_to_other_page(page_part: str, img_pos: int, article_link: str) -> bool:
    """<img> başka bir habere giden <a> içinde mi ("ilgili haber" kutusu)? Görsel dosyasına (galeri/büyütme)
    ya da haberin kendisine giden bağlantı sayılmaz."""
    before = page_part[:img_pos]
    opens = list(re.finditer(r"<a\b[^>]*>", before, flags=re.I | re.S))
    if not opens or re.search(r"</a\s*>", before[opens[-1].end():], flags=re.I):
        return False
    m = re.search(r'\bhref=["\'](.*?)["\']', opens[-1].group(0), flags=re.I | re.S)
    href = (m.group(1).strip() if m else "").split("#")[0].split("?")[0]
    if not href or href.lower().startswith("javascript"):
        return False
    if re.search(r"\.(?:jpe?g|png|webp|avif)$", href, flags=re.I):
        return False
    path = re.sub(r"^https?://[^/]+", "", href).rstrip("/")
    own = re.sub(r"^https?://[^/]+", "", (article_link or "").split("#")[0].split("?")[0]).rstrip("/")
    return path != own
