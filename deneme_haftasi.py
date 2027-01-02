"""Bir haftalık "az ama güçlü" denemesi, spor sayfası (kullanıcı onayı 2.01.2027). FIRST-LAST dışında hiçbir kural işlemez.

Ölçüm (23.12-2.01): transfer 241, dört büyükler 197-228, maç sonucu 132, basketbol/voleybol 125 izlenme; günde 14-20 video.
- Günde yaklaşık MAX_VIDEOS video, güne yayılarak. Sıra dışı kalan haber Story olur; Story'de de yer yoksa tur boş geçer.
- Futbol dışı sporlar ve dört büyüklerin olmadığı maç sonuçları hep Story. Dört büyüklerin maç sonucu videosu ve son dakika
  bu kurallara girmez (ayrı yollardan çıkar). "Gecenin Sonuçları" akışa değil yalnız Story'ye çıkar.
- Reels/Post turunda önce dört büyükler, transfer ve olay haberi denenir; Story turu bunları tüketmez.
Ağ çağrısı yok.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime

FIRST, LAST = date(2027, 1, 3), date(2027, 1, 9)
MAX_VIDEOS = 11
STORY_ROOM = 12          # Story sayısı buna ulaştıysa haber Story'ye çevrilmez (günlük 16'nın kalanı zamanlı Story'lerin)
DAY_START, DAY_END = 8, 24
PUBLISH_KEY = "account_guard"

FOOTBALL = ("SÜPER LİG", "TÜRKİYE KUPASI", "1. LİG", "AVRUPA", "MİLLİ TAKIM", "TRANSFER", "RESMİ TRANSFER", "FUTBOL")
_BIG4_RE = re.compile(r"\b(?:galatasaray|fenerbahçe|beşiktaş|trabzonspor|cimbom|siyah[- ]beyazlı|sarı[- ]kırmızılı|sarı[- ]lacivertli|"
                      r"bordo[- ]mavili)", re.IGNORECASE)
_OTHER_SPORT_RE = re.compile(r"\b(?:basketbol|voleybol|hentbol|nba|euroleague|eurocup|all[- ]star|vakıfbank|eczacıbaşı|anadolu efes|"
                             r"sultanlar ligi|efeler ligi|filenin|potanın|tenis|formula 1|motogp|güreş|boks|atletizm|beko|medicana|opet)",
                             re.IGNORECASE)
_SCORE_RE = re.compile(r"(?<!\d)\d{1,2}\s?-\s?\d{1,2}(?!\d|\s?(?:ocak|şubat|mart|nisan|mayıs|haziran|yaş))", re.IGNORECASE)
_RESULT_RE = re.compile(r"\b(?:mağlup etti|yendi|yenildi|berabere|galip|galibiyet|kazandı|kaybetti|farklı geçti|puanları paylaştı|maç sonucu)",
                        re.IGNORECASE)
_EVENT_RE = re.compile(r"\b(?:transfer\w*|imza\w*|anlaş\w*|bonservis\w*|teklif\w*|ayrıl\w*|veda\w*|kadro dışı|sakatlan\w*|sakatlığ\w*|"
                       r"istifa\w*|görevine son|pfdk|ceza\w*|kavga\w*|olay\w*|saldırı\w*|gözaltı\w*|tutuklan\w*|soruşturma\w*)", re.IGNORECASE)


def _low(s) -> str:
    return str(s or "").replace("İ", "i").replace("I", "ı").lower()


def active(now_tr: datetime) -> bool:
    return FIRST <= now_tr.date() <= LAST


def is_big4(article: dict) -> bool:
    return bool(_BIG4_RE.search(_low(article.get("title_orig") or article.get("title"))))


def is_weak(article: dict) -> bool:
    """Futbol dışı spor ya da dört büyüklerin olmadığı maç sonucu: video olmaz."""
    title = _low(article.get("title_orig") or article.get("title"))
    if article.get("category") not in FOOTBALL or _OTHER_SPORT_RE.search(title):
        return True
    return not _BIG4_RE.search(title) and bool(_SCORE_RE.search(title) or _RESULT_RE.search(title))


def is_strong(article: dict) -> bool:
    """Dört büyüklerin futbol haberi, transfer ya da olay."""
    if is_weak(article):
        return False
    title = _low(article.get("title_orig") or article.get("title"))
    return bool(_BIG4_RE.search(title) or _EVENT_RE.search(title)) or article.get("category") in ("TRANSFER", "RESMİ TRANSFER")


def videos_today(data: dict, now_tr: datetime) -> int:
    """Bugün (TSİ) akışta çıkan video/gönderi sayısı; kayıt hesap korumasının yayın günlüğü."""
    start = now_tr.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return sum(1 for e in (data.get(PUBLISH_KEY) or {}).get("log", []) if e[1] == "feed" and float(e[0]) >= start)


def allowed_by_now(now_tr: datetime) -> int:
    """Günün bu saatine kadar çıkabilecek video sayısı: MAX_VIDEOS sabahtan geceye eşit yayılır."""
    hour = now_tr.hour + now_tr.minute / 60
    return max(1, min(MAX_VIDEOS, math.ceil(MAX_VIDEOS * (hour - DAY_START + 1) / (DAY_END - DAY_START))))


def order(mode: str, candidates: list, now_tr: datetime) -> list:
    """Denenecek aday havuzları, sırayla. Deneme dışında yalnız tam liste."""
    if not active(now_tr):
        return [candidates]
    if mode == "story":
        pools = [[c for c in candidates if not is_strong(c)]]
    else:
        pools = [[c for c in candidates if is_strong(c)], [c for c in candidates if not is_weak(c)]]
    return [p for p in pools if p] + [candidates]


def video_pool(candidates: list, now_tr: datetime) -> list:
    """Video turunda ilk haber elenirse sıradaki de video olabilecek haberlerden gelir."""
    return [c for c in candidates if not is_weak(c)] if active(now_tr) else candidates


def decide(mode: str, article: dict, data: dict, now_tr: datetime, stories: int) -> str:
    """"video" (olduğu gibi), "story" ya da "skip"."""
    if mode not in ("reel", "post") or not active(now_tr):
        return "video"
    if not is_weak(article) and videos_today(data, now_tr) < allowed_by_now(now_tr):
        return "video"
    return "story" if stories < STORY_ROOM else "skip"
