"""Detaylı Maç Günü kartı testleri (ağ yok, sahte ESPN yanıtı).
Çalıştır: python3 tests/test_mac_gunu.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

from PIL import Image  # noqa: E402

bot = importlib.import_module("bot")
m = importlib.import_module("match_day_card")


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


KICK = datetime(2027, 1, 17, 16, 0, tzinfo=timezone.utc)
NAMES = {"1": "Goztepe", "2": "Besiktas", "3": "Caykur Rizespor", "4": "Kasimpasa"}


def game(days_ago, h, a, hs, as_, completed=True, base=KICK):
    def c(side, t, s):
        return {"homeAway": side, "team": {"id": t, "displayName": NAMES[t], "logos": [{"href": f"https://l/{t}.png"}]}, "score": {"value": float(s), "displayValue": str(s)}}
    return {"date": (base - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%MZ"),
            "competitions": [{"status": {"type": {"state": "post", "completed": completed}}, "competitors": [c("home", h, hs), c("away", a, as_)]}]}


def row(t, rank, pts, played, gf, ga):
    st = dict(rank=rank, points=pts, gamesPlayed=played, pointsFor=gf, pointsAgainst=ga)
    return {"team": {"id": t}, "stats": [{"name": k, "value": float(v)} for k, v in st.items()]}


SCHED = {
    # ESPN yeniden eskiye verir; ertelenen (completed=False) ve maç günü sonrası kayıt sayılmamalı
    ("1", None): [game(-7, "1", "3", 9, 0), game(3, "1", "3", 5, 5, completed=False), game(7, "1", "2", 1, 2), game(14, "3", "1", 0, 2),
                  game(21, "1", "4", 1, 1), game(28, "4", "1", 0, 1), game(35, "1", "3", 0, 3), game(42, "3", "1", 1, 0)],
    ("2", None): [game(7, "1", "2", 1, 2), game(14, "2", "3", 3, 0), game(21, "4", "2", 0, 0)],
    ("1", 2025): [game(380, "2", "1", 4, 0), game(400, "1", "3", 1, 0)],
}
TABLE = {"children": [{"standings": {"entries": [row("1", 10, 7, 6, 5, 7), row("2", 2, 7, 3, 5, 1)]}}]}


def fake_get(url, params=None):
    if url.endswith("/standings"):
        return TABLE
    return {"events": SCHED.get((url.split("/teams/")[1].split("/")[0], (params or {}).get("season")), [])}


ev = {"home": "Goztepe", "away": "Besiktas", "home_id": "1", "away_id": "2", "start_ts": KICK.timestamp(), "state": "pre",
      "tr_time": "19:00", "tr_date": "2027-01-17", "venue": "Göztepe Gürsel Aksel Stadi", "home_logo": "", "away_logo": ""}
st = m.fetch_stats(ev, "tur.1", get=fake_get)
check([x["res"] for x in st["home"]["form"]] == list("MGBGM"), "son 5 maç eskiden yeniye; ertelenen ve sonraki maç sayılmadı")
check(st["home"]["points"] == [0, 0, 3, 4, 7, 7] and st["away"]["points"] == [1, 4, 7], "maç maç puan toplandı")
check(st["home"]["venue"] == (0, 1, 2), "iç saha karnesi")
check([(x["gf"], x["ga"], x["home"]) for x in st["h2h"]] == [(0, 4, False), (1, 2, True)], "aralarındaki maçlar geçen sezonu da kapsıyor")
check(m.h2h_summary(st) == (0, 0, 2), "aralarındaki maç özeti")
rows = {r[0]: r for r in m.compare_rows(st)}
check(rows["SIRALAMA"][1:3] == ("10.", "2.") and rows["MAÇ BAŞI GOL"][1:3] == ("0,8", "1,7"), "karşılaştırma satırları")
cap = m.caption_lines(st, "Göztepe", "Beşiktaş")
check("Göztepe 10. (7 puan), Beşiktaş 2. (7 puan)" in cap and "Göztepe M-G-B-G-M" in cap and "2 lig maçı" in cap, "açıklama satırları")

bad = m._side(m.parse_schedule({"events": SCHED[("2", None)]}, "2", KICK.timestamp()), {"played": 4, "pts": 9, "pos": 1, "gf": 1, "ga": 1}, False)
check(bad["points"] == [], "tabloyla tutmayan puan grafiği çizilmez")
check(m.parse_table({"children": [{}, {}]}) == {}, "çok gruplu tabloda sıra gösterilmez")
check(m.fetch_stats(ev, "tur.1", get=lambda *a, **k: {}) == {}, "veri yoksa boş")


def boom(*a, **k):
    raise OSError("ağ yok")


check(m.fetch_stats(ev, "tur.1", get=boom) == {}, "ağ hatası fırlatmaz")
check(m.team_code("Çaykur Rizespor") == "RİZ" and m.team_code("KAA Gent") == "GEN" and m.team_code("FC Lugano") == "LUG", "takım kısaltmaları")
check(m.venue_name("Göztepe Gürsel Aksel Stadi").endswith("Stadı") and m.venue_name("Gaziantep Stadium") == "Gaziantep Stadyumu", "stat adı")
for h, a in (("Fenerbahçe", "Göztepe"), ("Konyaspor", "Kocaelispor"), ("Galatasaray", "Fenerbahçe")):
    check(m._far(*m.pick_colors(h, a)), f"renkler ayrışıyor: {h}-{a}")

sizes = {False: (1080, 1350), True: (1080, 1920)}
for story, size in sizes.items():
    for name, s in (("tam", st), ("h2h yok", dict(st, h2h=[])),
                    ("yalnız form", dict(st, h2h=[], home=dict(st["home"], row=None, points=[], venue=None)))):
        out = Path(f"k{int(story)}.jpg")
        ok = m.build_card(ev, "Göztepe", "Beşiktaş", "SÜPER LİG", ev["venue"], "17.01.2027", s, out, is_story=story)
        check(ok and Image.open(out).size == size, f"kart çizildi ({name}, {'story' if story else 'post'})")
seen = []
logo = Image.new("RGBA", (210, 160), (200, 0, 0, 255))
m.build_card(ev, "Göztepe", "Beşiktaş", "SÜPER LİG", "", "17.01.2027", st, Path("logo.jpg"), home_logo=logo, away_logo=logo,
             logo_fn=lambda u: seen.append(u) or logo)
check(Image.open("logo.jpg").getpixel((214, 188))[0] > 180, "kulüp logosu daireye basıldı")
check(len(seen) == 8 and set(seen) == {"https://l/1.png", "https://l/2.png", "https://l/3.png", "https://l/4.png"}, "son 5 maçta her rakip için logo istendi")
check("PUAN" not in [r[0] for r in m.compare_rows(st, False)], "grafik varken PUAN satırı tekrarlanmaz")
check(m.build_card(ev, "a", "b", "x", "", "", {}, Path("yok.jpg")) is False, "istatistiksiz detaylı kart çizilmez")

# bot akışı: yayın sahte
calls = {"post": [], "story": 0, "sade": 0}
bot.fetch_espn_scoreboard = lambda sp, lg, d=None: [dict(ev)] if lg == "tur.1" else []
bot.upload_to_imgbb = lambda p: "https://x/" + Path(p).name
bot.publish_feed_post = lambda url, c: calls["post"].append(c) or True
bot.publish_story = lambda url: calls.__setitem__("story", calls["story"] + 1) or True
bot.save_posted = lambda d: None
_poster = bot.build_matchday_poster_image
bot.build_matchday_poster_image = lambda *a, **k: calls.__setitem__("sade", calls["sade"] + 1) or _poster(*a, **k)
now = datetime(2027, 1, 17, 12, 0, tzinfo=bot.TR_TZ)


def run(getter):
    m.fetch_stats.__defaults__ = (getter,)
    data = {"daily_counts": {"2027-01-17": {}}, "posted_matchdays": []}
    return bot.try_big_club_matchday_card(now, data, "17.01.2027"), data


ok, data = run(fake_get)
check(ok and calls["story"] == 1 and calls["sade"] == 0 and len(data["posted_matchdays"]) == 1, "detaylı kart Post + Story yayınlandı")
check("Aralarındaki son 2 lig maçı" in calls["post"][0] and "#maçgünü" in calls["post"][0], "açıklamada istatistik var")
ok, _ = run(boom)
check(ok and calls["sade"] == 2 and "Sıralama" not in calls["post"][1], "veri yoksa sade karta düştü")
print("\nTüm testler geçti")
