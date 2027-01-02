"""Gecenin Sonuçları: bütün ligler tek paylaşımda, tur kaçarsa sabah; tek maçlık detaylı sonuç yalnız dört büyüklere.
Ağ yok. Çalıştır: python3 tests/test_gecenin_sonuclari.py"""
import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
import bot  # noqa: E402
import deneme_haftasi  # noqa: E402
import gecenin_sonuclari as gs  # noqa: E402
from PIL import Image  # noqa: E402

deneme_haftasi.FIRST = deneme_haftasi.LAST = date(2000, 1, 1)  # olağan kurallar sınanır

TR = timezone(timedelta(hours=3))
DAY = "2026-12-21"


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def at(d, h, m=0):
    return datetime(2026, 12, d, h, m, tzinfo=TR)


# --- zaman penceresi
check(gs.target_day(at(21, 23, 22)) == (DAY, True), "23:22 -> o gün")
check(gs.target_day(at(22, 1, 10)) == (DAY, True), "01:10 -> önceki gün, gece")
check(gs.target_day(at(22, 8, 56)) == (DAY, False), "08:56 -> kaçan gece")
check(gs.target_day(at(22, 17)) is None and gs.target_day(at(22, 4)) is None, "pencere dışı")


# --- veri
def mk(label, home, away, t, hs="", as_="", state="post", sub="fullTime", pen=None):
    return {"label": label, "home": home, "away": away, "tr_time": t, "tr_date": DAY, "state": state, "substate": sub,
            "home_score": hs, "away_score": as_, "pen": pen}


def es(home, away, t, hs, as_, goals=(), state="post"):
    return {"id": home, "home": home, "away": away, "tr_time": t, "tr_date": DAY, "home_score": hs, "away_score": as_,
            "state": state, "home_id": "1", "away_id": "2", "goals": list(goals), "home_logo": "h", "away_logo": "a",
            "status_detail": "FT", "start_ts": at(21, *map(int, t.split(":"))).timestamp()}


def gol(team, player, minute):
    return {"team_id": team, "player": player, "minute": minute}


MK = [mk("Süper Lig", "Kayserispor", "Kocaelispor", "17:00", "2", "2"),
      mk("Süper Lig", "Trabzonspor", "Göztepe", "20:00", "0", "1"),
      mk("Türkiye Kupası", "Konyaspor", "Bodrum FK", "14:00", "1", "1", pen={"home": 4, "away": 3}),
      mk("PL", "Chelsea", "Aston Villa", "23:00", "0", "2"),
      mk("PL", "Ertelenen", "Takım", "18:00", state="pre", sub="postponed")]
ESPN = {"tur.1": [es("Trabzonspor", "Goztepe", "20:00", "0", "1", [gol("2", "J. Silva", "90'")]),
                  es("Kayserispor", "Kocaelispor", "17:00", "2", "2", [gol("1", "Eksik Liste", "5'")])],
        "eng.1": [es("Chelsea", "Aston Villa", "23:00", "0", "2", [gol("2", "Alysson", "9'"), gol("2", "Alysson", "37'")])]}
state = {"mk": MK}
bot.fetch_mackolik_fixtures = lambda d, tries=3: None if state["mk"] is None else (state["mk"] if d == DAY else [])
bot.fetch_espn_scoreboard = lambda sport, lg, d=None: ESPN.get(lg, []) if d == DAY.replace("-", "") else []
bot.fetch_euroleague_games = lambda d: []
sections, pending = bot._football_result_sections(DAY)
check([t for t, _ in sections] == ["SÜPER LİG", "ZİRAAT TÜRKİYE KUPASI", "PREMIER LİG"] and pending == 0,
      "bütün ligler öncelik sırasıyla, ertelenen maç bekletmiyor")
sl = sections[0][1]
check(sl[0]["home"] == "Trabzonspor" and sl[0]["goals"][0]["player"] == "J. Silva", "dört büyükler önde, golcü ESPN'den")
check(sl[1]["goals"] == [], "skoru tutmayan gol listesi gösterilmiyor")
cap = gs.caption_lines(sections)
check("Konyaspor 1-1 Bodrum FK (pen. 4-3)" in cap and "Chelsea 0-2 Aston Villa" in cap, "açıklamada bütün skorlar")
check("Diğer" in gs.caption_lines([("LİG", sl * 40)]), "sığmayan maç sayısı yazılıyor, satır kesilmiyor")
state["mk"] = None
check([t for t, _ in bot._football_result_sections(DAY)[0]] == ["SÜPER LİG", "PREMIER LİG"], "Maçkolik yoksa ESPN")
state["mk"] = MK

# --- çizim: 1-90 maç, sınırlar
for n in (1, 5, 12, 13, 36, 90):
    ms = [dict(sl[0], home=f"Takım {i}") for i in range(n)]
    secs = [(f"LİG {k}", ms[k::7]) for k in range(7) if ms[k::7]]
    paths = gs.build_cards(secs, f"c{n}", "21 Aralık Pazartesi")
    hidden = gs.build_story(secs, Path("s.jpg"), "21 Aralık Pazartesi")
    assert 1 <= len(paths) <= 10 and Image.open(paths[0]).size == (1080, 1350) and Image.open("s.jpg").size == (1080, 1920)
    assert hidden == 0 or n == 90, (n, hidden)
print("OK  1-90 maçta en çok 10 slayt, 36 maç tek Story'ye sığıyor")
for rows_n in range(1, 40):  # sayfalama maç kaybetmez
    m = gs._measure([("A", [sl[0]] * rows_n), ("B", [sl[1]] * 3)], True)
    pages = gs._paginate(m, 930)
    assert sum(len(r) for p in pages for _t, r in p) == rows_n + 3
    assert all(sum(gs.HEAD_H + sum(x[2] + gs.ROW_GAP for x in r) for _t, r in p) <= 930 + gs.ROW_GAP for p in pages)
print("OK  sayfalama maç kaybetmiyor, taşmıyor")

# --- yayın akışı
pub = []
bot.upload_to_imgbb = lambda p: f"https://x/{p}"
bot.save_posted = lambda d: None
bot.write_step_summary = lambda *a, **k: None
bot._cached_team_logo = lambda u: None
bot.build_superlig_standings_slide = lambda *a, **k: []
bot.publish_feed_post = lambda u, c: pub.append("post") or True
bot.publish_carousel_post = lambda u, c, review_image=None: pub.append("carousel") or True
bot.publish_story = lambda u: pub.append("story") or True


def run(mode, now, data):
    pub.clear()
    return bot.try_football_results(mode, now, data), list(pub)


paused = {"v": False}
bot._feed_paused = lambda: paused["v"]
data = {}
state["mk"] = MK + [mk("La Liga", "Bilbao", "Betis", "23:00", "1", "0", state="live", sub="none")]
check(run("post", at(21, 23, 22), data) == (False, []), "gece bitmemiş maç varken beklenir")
state["mk"] = MK
ok, p = run("breaking", at(22, 0, 56), data)
check(ok and p[-1] == "story" and len(p) == 2, "maçlar bitince gece gönderi + Story")
check(run("breaking", at(22, 8, 56), data) == (False, []) and run("story", at(22, 8, 4), data) == (False, []), "ikinci kez çıkmaz")

# Deneme haftasında sonuçlar yalnız Story'ye çıkar
deneme_haftasi.FIRST, deneme_haftasi.LAST = date(2026, 12, 1), date(2026, 12, 31)
data = {}
check(run("post", at(21, 23, 50), data) == (True, ["story"]) and data["shared_results"], "deneme haftasında yalnız Story")
check(run("breaking", at(22, 8, 56), data) == (False, []) and not bot.football_results_due(data, at(22, 9)), "denemede ikinci kez çıkmaz")
deneme_haftasi.FIRST = deneme_haftasi.LAST = date(2000, 1, 1)

data = {}
paused["v"] = True
check(run("story", at(22, 8, 4), data) == (True, ["story"]), "akış duraklatılmışken sabah Story çıkar")
ok, p = run("breaking", at(22, 8, 56), data)
check(ok and p in (["post"], ["carousel"]), "duraklatmada da gönderi denenir (Reels olarak çıkar), Story tekrarlanmaz")
paused["v"] = False

data = {}
bot.publish_feed_post = lambda u, c: False
bot.publish_carousel_post = lambda u, c, review_image=None: False
bot.publish_story = lambda u: False
for _ in range(3):
    assert run("breaking", at(22, 8, 56), data)[0] is False
check("daily_scores" in data["special_days"][DAY], "reddedilen gönderi en çok 3 kez denenir")
_orig, calls = bot.try_football_results, []
bot.try_football_results = lambda mode, now, d: calls.append(mode) or True
check(bot.try_night_results_reel_turn(at(22, 1, 23), {}) and calls == ["breaking"], "gece yarısı sonrası Reels turu sonuçları dener")
check(not bot.try_night_results_reel_turn(at(22, 23, 39), {}) and len(calls) == 1, "akşam Reels turu sonuçlara ayrılmaz")
bot.try_football_results = _orig
data = {}
check(bot.football_results_due(data, at(21, 23, 22)) and not bot.football_results_due(data, at(21, 18)), "sınır doluyken yalnız kendi saatinde")

# --- tek maçlık detaylı sonuç yalnız dört büyükler
pub.clear()
bot.publish_story = lambda u: pub.append("story") or True
bot.publish_feed_post = lambda u, c: pub.append(c.splitlines()[0]) or True
bot.fetch_match_stats = lambda *a, **k: []
bot._publish_match_end_reel = lambda *a, **k: None
ESPN["tur.1"] = [es("Başakşehir", "Kocaelispor", "19:00", "2", "0"), es("Kayserispor", "Konyaspor", "17:00", "1", "0")]
state["mk"] = MK
data = {"daily_counts": {DAY: {}}}
check(bot.try_instant_big_club_score_card(at(21, 22), data, "21.12.2026 • 22:00 TSİ") is False and not pub,
      "Başakşehir ve diğer Süper Lig maçları tek tek paylaşılmaz")
state["mk"] = [mk("Türkiye Kupası", "Fenerbahçe", "Erzincanspor", "19:00", "3", "0")]
check(bot.try_instant_big_club_score_card(at(21, 22), data, "21.12.2026 • 22:00 TSİ") is True
      and "Fenerbahçe 3-0 Erzincanspor" in pub[0], "dört büyüklerin Türkiye Kupası sonucu paylaşılır")
check(bot.try_instant_big_club_score_card(at(21, 22, 30), data, "x") is False, "aynı kupa maçı tekrarlanmaz")
print("Tüm Gecenin Sonuçları testleri geçti.")
