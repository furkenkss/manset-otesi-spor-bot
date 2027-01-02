"""Bir haftalık az ama güçlü denemesi, spor. Ağ yok. Çalıştır: python3 tests/test_deneme_haftasi.py"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import deneme_haftasi as d  # noqa: E402

NOW = datetime(2027, 1, 5, 20, tzinfo=timezone(timedelta(hours=3)))


def art(title, cat="SÜPER LİG"):
    return {"title": title, "category": cat}


BIG = art("Galatasaray, Kayserispor'u 3-0 yendi")
STAR = art("Diomande saldırıya uğradı", "AVRUPA")
TRANSFER = art("Göztepe, Norveçli stoperle anlaşma sağladı", "TRANSFER")
RESULT = art("Samsunspor, Alanyaspor'u 2-1 mağlup etti")
BASKET = art("Fenerbahçe Beko, Real Madrid'i devirdi", "BASKETBOL")
PLAIN = art("Kocaelispor kampı Antalya'da başladı")


def log(n, now=NOW):
    return {"account_guard": {"log": [[now.timestamp() - 60 * i, "feed"] for i in range(n)] + [[now.timestamp(), "story"]] * 5}}


def test_topics():
    assert [d.is_strong(a) for a in (STAR, TRANSFER, BIG, RESULT, BASKET, PLAIN)] == [True, True, False, False, False, False]
    assert [d.is_weak(a) for a in (STAR, TRANSFER, BIG, RESULT, BASKET, PLAIN)] == [False, False, False, True, True, True]
    assert d.is_strong(art("Brezilyalı futbolcu Arthur Sales, hayatını kaybetti", "FUTBOL"))
    assert not d.is_strong(art("Cezayirli oyuncu antrenmana çıktı")) and not d.is_strong(art("Trabzonspor başkanından yeni yıl mesajı"))
    assert d.is_strong(dict(art("Rashica Başakşehir'e sıcak bakıyor"), title_orig="Beşiktaşlı Milot Rashica Başakşehir'e sıcak bakıyor"))
    assert d.is_weak(art("Konyaspor'da yönetim kurulu istifa etti")) and not d.is_weak(art("Muşspor galibiyetinin ardından Okan Buruk'tan zemin açıklaması"))


def test_decide():
    assert d.videos_today(log(3), NOW) == 3
    assert d.decide("reel", BIG, log(2), NOW, 3) == "video" and d.decide("reel", BIG, log(13), NOW, 3) == "story" and d.decide("reel", STAR, log(d.allowed_by_now(NOW)), NOW, 3) == "video"
    assert d.decide("reel", RESULT, log(0), NOW, 3) == "story" and d.decide("post", BASKET, log(0), NOW, d.STORY_ROOM) == "skip"
    assert d.decide("story", BASKET, log(0), NOW, 3) == "video"  # Story turu kendi akışında kalır


def test_order_and_end():
    al = [RESULT, BIG, STAR]
    assert d.order("reel", al, NOW) == [[STAR], [BIG, STAR], al] and d.order("story", al, NOW)[0] == [RESULT, BIG]
    after = NOW + timedelta(days=5)
    assert d.order("reel", al, after) == [al] and d.video_pool(al, after) == al and d.decide("reel", RESULT, log(30), after, 0) == "video"


def test_pace():
    hours = [d.allowed_by_now(NOW.replace(hour=h, minute=42)) for h in (8, 12, 16, 20, 23)]
    assert hours == sorted(hours) and hours[0] >= 1 and hours[-1] == d.MAX_VIDEOS, hours


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("tamam")
