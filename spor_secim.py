# -*- coding: utf-8 -*-
"""
Spor haber seçimi dengesi (yalnız sıralama; yayın sayısı değişmez, yeni cron yok).

- Basketbol payı: günde en az 2 BASKETBOL/NBA haberi. 13:00'ten sonra 0 ya da 19:00'dan sonra <2 ise uygun
  basketbol adayı öne alınır.
- Yurt dışındaki Türk sporcu: günde en az 1 haber. 15:00'ten sonra 0 ise uygun aday öne alınır.
  Listede yalnız oyuncu adı vardır; kulüp bilgisi KODLANMAZ (değişir).
- Uygun aday yoksa normal seçim. Son dakika / büyük olay muaf. Sayaç today_items gün damgasından (`d`) hesaplanır,
  posted.json'a yeni alan eklenmez. Ağ çağrısı yok.
"""
from __future__ import annotations

import re

MIN_DAILY_BASKET = 2
BASKET_ZERO_HOUR = 13   # bu saatten sonra basketbol 0 ise öne al
BASKET_TWO_HOUR = 19    # bu saatten sonra 2'den azsa öne al
TURK_ZERO_HOUR = 15     # bu saatten sonra yurt dışındaki Türk sporcu haberi 0 ise öne al
DAY_START_HOUR = 4      # yayın günü 04:00 TSİ'de başlar (00-04 arası saat 24+ sayılır)

BASKET_CATEGORIES = ("BASKETBOL", "NBA")

# Yalnız ad; kulüp yok. Soyadı tek başına eşleşmesin diye tam ad.
TURK_ABROAD_PLAYERS = (
    "arda güler", "kenan yıldız", "alperen şengün", "ferdi kadıoğlu", "hakan çalhanoğlu", "orkun kökçü",
    "cengiz ünder", "merih demiral", "çağlar söyüncü", "zeki çelik", "can uzun", "kerem aktürkoğlu",
    "ozan kabak", "mert müldür", "yunus akgün", "berke özer", "cedi osman", "furkan korkmaz",
    "ömer faruk yurtseven", "şehmus hazer", "ercan kara", "mert günok", "samet akaydin",
)
_TURK_RE = re.compile("|".join(re.escape(n) for n in TURK_ABROAD_PLAYERS))


def _tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def _text(it: dict) -> str:
    return _tr_lower(f"{it.get('title', '')} {it.get('summary', it.get('sum', ''))}")


def exempt(article: dict) -> bool:
    return bool(article.get("desk_major_event") or article.get("is_breaking") or article.get("breaking"))


def is_basket(article: dict) -> bool:
    return article.get("category") in BASKET_CATEGORIES


def has_turk_abroad(article: dict) -> bool:
    return bool(_TURK_RE.search(_text(article)))


def eligible_basket(article: dict) -> bool:
    return is_basket(article) and not exempt(article)


def eligible_turk(article: dict) -> bool:
    return has_turk_abroad(article) and not exempt(article)


def eff_hour(hour: int | None) -> int | None:
    """Gece yarısından sonraki saatler (00-04) önceki yayın gününün devamıdır."""
    if hour is None:
        return None
    return hour + 24 if hour < DAY_START_HOUR else hour


def _today(today_items: list, day_key: str):
    # Gün damgası yoksa bu turda eklenmiş sayılır (selection_balance ile aynı kural)
    for it in today_items or []:
        if isinstance(it, dict) and it.get("d", day_key) == day_key:
            yield it


def count_basket_today(today_items: list, day_key: str) -> int:
    return sum(1 for it in _today(today_items, day_key) if is_basket(it))


def count_turk_today(today_items: list, day_key: str) -> int:
    return sum(1 for it in _today(today_items, day_key) if has_turk_abroad(it))


def basket_needed(n: int, hour: int | None) -> bool:
    h = eff_hour(hour)
    if h is None:
        return False
    if n <= 0 and h >= BASKET_ZERO_HOUR:
        return True
    return n < MIN_DAILY_BASKET and h >= BASKET_TWO_HOUR


def turk_needed(n: int, hour: int | None) -> bool:
    h = eff_hour(hour)
    return h is not None and n <= 0 and h >= TURK_ZERO_HOUR


def preferred(pool: list, today_items: list, day_key: str, hour: int | None) -> list | None:
    """Kota devredeyse uygun adayları (sıra korunur) döner; yoksa/gerekmiyorsa None. Basketbol önce, sonra Türk sporcu."""
    if basket_needed(count_basket_today(today_items, day_key), hour):
        got = [c for c in pool if eligible_basket(c)]
        if got:
            return got
    if turk_needed(count_turk_today(today_items, day_key), hour):
        got = [c for c in pool if eligible_turk(c)]
        if got:
            return got
    return None
