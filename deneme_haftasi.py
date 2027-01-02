"""Bir haftalık "az ama güçlü" denemesi, spor sayfası (kullanıcı onayı 2.01.2027). FIRST-LAST dışında hiçbir kural işlemez.

Ölçüm (23.12-1.01, 176 video; 300+ izlenen): tanınan yıldızın transferi ya da olayı 10/20, dört büyüklerin futbol haberi 10/56,
maç programı, sonuç listesi ve özet 0/37, basketbol/voleybol 0/21, küçük kulübün atama/istifa/sponsor haberi 0/11.
- Günde en çok MAX_VIDEOS video, güne yayılarak. Sırası dolan haber Story olur; Story'de de yer yoksa tur boş geçer.
- Hep Story: futbol dışı spor, dört büyüklerin olmadığı maç sonucu, küçük kulübün yönetim/sponsor haberi, Gecenin Sonuçları.
  Süper Lig fikstür videosu bu hafta çıkmaz (fikstür zaten Story'de). Dört büyüklerin maç sonucu videosu ve son dakika etkilenmez.
- Güçlü haber (yıldız, transfer, olay) önce denenir ve sırasını EXTRA kadar aşabilir; Story turu bunları tüketmez.
Ağ çağrısı yok.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta

FIRST, LAST = date(2027, 1, 3), date(2027, 1, 9)
MAX_VIDEOS = 13
EXTRA = 2
STORY_ROOM = 12          # Story sayısı buna ulaştıysa haber Story'ye çevrilmez (günlük 16'nın kalanı zamanlı Story'lerin)
DAY_START, DAY_END = 8, 24
NIGHT_END = 4            # gece yarısından sonraki video önceki günden sayılır, sabahın sırasını yemez
PUBLISH_KEY = "account_guard"

FOOTBALL = ("SÜPER LİG", "TÜRKİYE KUPASI", "1. LİG", "AVRUPA", "MİLLİ TAKIM", "TRANSFER", "RESMİ TRANSFER", "FUTBOL")
# Metin _low ile küçültülür; IGNORECASE kullanma (ı/i karışır)
_BIG4_RE = re.compile(r"\b(?:galatasaray|fenerbahçe|beşiktaş|trabzonspor|cimbom|siyah[- ]beyazlı|sarı[- ]kırmızılı|sarı[- ]lacivertli|"
                      r"bordo[- ]mavili)")
_OTHER_SPORT_RE = re.compile(r"\b(?:basketbol|voleybol|hentbol|nba|euroleague|eurocup|all[- ]star|vakıfbank|eczacıbaşı|anadolu efes|"
                             r"sultanlar ligi|efeler ligi|filenin|potanın|tenis|formula 1|motogp|güreş|boks|atletizm|beko|medicana|opet)")
_SCORE_RE = re.compile(r"(?<!\d)\d{1,2}\s?-\s?\d{1,2}(?!\d|\s?(?:ocak|şubat|mart|nisan|mayıs|haziran|yaş))")
_RESULT_RE = re.compile(r"\b(?:mağlup etti|yendi|yenildi|berabere|galip|galibiyetle|kazandı|(?<!hayatını )(?<!yaşamını )kaybetti|"
                        r"farklı geçti|puanları paylaştı|maç sonucu)")
_TRANSFER_RE = re.compile(r"\b(?:transfer\w*|imzala\w*|imza attı(?! performans)|anlaş(?:tı|ma|mak|ıyor)\w*|bonservis\w*|teklif\w*|kiralık|kiralan\w*|"
                          r"kadrosuna kat\w*|renklerine bağla\w*|istiyor|peşinde|sıcak bakıyor|gündem\w*)")
_EVENT_RE = re.compile(r"\b(?:hayatını kaybe\w*|kadro dışı|sakatlan\w*|sakatlığ\w*|görevine son|pfdk|ceza(?:sı|lar|ya|yı|landır\w*)?\b|kavga\w*|"
                       r"saldırı\w*|saldırdı|gözaltı\w*|tutuklan\w*|soruşturma\w*|ayrılı\w*|ayrıldı|ayrılabilir|veda etti|terk etti)")
_STAR_RE = re.compile(r"\b(?:ronaldo|messi|mbapp|haaland|neymar|lewandowski|salah|vinicius|yamal|bellingham|kane|modric|de bruyne|arda güler|"
                      r"kenan yıldız|hakan çalhanoğlu|osimhen|icardi|lukaku|mourinho|guardiola|ancelotti|donnarumma|lookman|richarlison|"
                      r"real madrid|barcelona|liverpool|manchester|chelsea|arsenal|bayern|juventus|inter\b|milan\b|psg)")
_CLUB_NEWS_RE = re.compile(r"\b(?:istifa\w*|sponsor\w*|olağan(?:üstü)? kongre|yönetim kurulu|başkan(?:ı|lığa|lığına)?\b|sportif direktör|"
                           r"teknik direktör\w* (?:getir|ata)\w*|kamp\w*|hazırlık\w*)")
_SOFT_RE = re.compile(r"\b(?:yeni yıl|mesaj\w*|sağlık raporu|bülten\w*|taziye|kutla\w*|doğum günü)")


def _low(s) -> str:
    return str(s or "").replace("İ", "i").replace("I", "ı").lower()


def active(now_tr: datetime) -> bool:
    return FIRST <= now_tr.date() <= LAST


def _title(article: dict) -> str:
    """Kısaltılmış ve özgün başlık birlikte: kulüp adı yalnız birinde geçebiliyor."""
    return _low(f"{article.get('title') or ''} | {article.get('title_orig') or ''}")


def is_weak(article: dict) -> bool:
    """Futbol dışı spor, dört büyüklerin olmadığı maç sonucu ya da küçük kulübün yönetim haberi: video olmaz."""
    title = _title(article)
    if article.get("category") not in FOOTBALL or _OTHER_SPORT_RE.search(title):
        return True
    if _BIG4_RE.search(title) or _EVENT_RE.search(title):
        return False
    if _SCORE_RE.search(title) or _RESULT_RE.search(title):
        return True
    return bool(_CLUB_NEWS_RE.search(title)) and not (_TRANSFER_RE.search(title) or _STAR_RE.search(title))


def is_strong(article: dict) -> bool:
    """Dört büyüklerin ya da tanınan bir ismin transferi/olayı."""
    title = _title(article)
    if is_weak(article) or _SOFT_RE.search(title):
        return False
    if _STAR_RE.search(title) or _EVENT_RE.search(title) or article.get("category") in ("TRANSFER", "RESMİ TRANSFER"):
        return True
    return bool(_TRANSFER_RE.search(title))


def videos_today(data: dict, now_tr: datetime) -> int:
    """Bugün akışta çıkan video/gönderi sayısı (gün NIGHT_END'de başlar); kayıt hesap korumasının yayın günlüğü."""
    day = now_tr - timedelta(hours=NIGHT_END)
    start = (day.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=NIGHT_END)).timestamp()
    return sum(1 for e in (data.get(PUBLISH_KEY) or {}).get("log", []) if e[1] == "feed" and float(e[0]) >= start)


def allowed_by_now(now_tr: datetime) -> int:
    """Günün bu saatine kadar çıkabilecek video sayısı: MAX_VIDEOS sabahtan geceye eşit yayılır."""
    if now_tr.hour < NIGHT_END:
        return MAX_VIDEOS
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
    room = allowed_by_now(now_tr) + (EXTRA if is_strong(article) else 0)
    if not is_weak(article) and videos_today(data, now_tr) < room:
        return "video"
    return "story" if stories < STORY_ROOM else "skip"
