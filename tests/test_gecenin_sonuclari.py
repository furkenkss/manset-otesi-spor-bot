"""Gecenin Sonuçları: bütün ligler tek paylaşımda, tur kaçarsa sabah; tek maçlık detaylı sonuç yalnız dört büyüklere.
Ağ yok. Çalıştır: python3 tests/test_gecenin_sonuclari.py"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
import bot  # noqa: E402
import gecenin_sonuclari as gs  # noqa: E402
from PIL import Image  # noqa: E402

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

# --- Maçkolik maç sayfası (21.12.2026 gerçek sayfa biçimi)
import html as _h, json as _j  # noqa: E402,E401
KE = {"keyEvents": [{"type": "goal", "subType": "goal", "position": "home", "timeMin": "6", "playerName": "C. Sylla"},
                    {"type": "card", "subType": "yc", "position": "away", "timeMin": "9", "playerName": "X"},
                    {"type": "goal", "subType": "own-goal", "position": "home", "timeMin": "90 +1", "playerName": "E. Valeri"},
                    {"type": "goal", "subType": "penalty-goal", "position": "away", "timeMin": "70", "playerName": "J. Maja"}]}
GS = {"home": {"possesionPercentage": 53, "shotsOnTarget": 6}, "away": {"shotsOnTarget": 3}}
PAGE = "".join(f'<div class="w" data-module="{k}"\n  data-settings="{_h.escape(_j.dumps(v))}">' for k, v in (("key-events", KE), ("game-stats", GS)))
_real_get = bot.requests.get
bot.requests.get = lambda u, **k: type("R", (), {"status_code": 200, "text": PAGE, "url": "u"})()
g, st = bot.fetch_mackolik_match({"url": "u", "home_score": "2", "away_score": "1"})
check([(x["minute"], x["side"], x["tag"]) for x in g] == [("6'", "home", ""), ("90'+1'", "home", " (k.k.)"), ("70'", "away", " (pen.)")],
      "maç sayfasından goller")
check(st == [("Topla oynama", "%53", "%47"), ("İsabetli şut", "6", "3")], "maç sayfasından istatistik")
check(bot.fetch_mackolik_match({"url": "u", "home_score": "4", "away_score": "1"})[0] == [], "skorla tutmayan goller atılıyor")
bot.requests.get = _real_get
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

data = {}
paused["v"] = True
check(run("story", at(22, 8, 4), data) == (True, ["story"]), "akış duraklatılmışken sabah Story çıkar")
check(run("breaking", at(22, 8, 56), data) == (False, []), "duraklatma sürerken gönderi yok")
paused["v"] = False
ok, p = run("breaking", at(22, 10, 56), data)
check(ok and p in (["post"], ["carousel"]), "duraklatma bitince gönderi, Story tekrarlanmaz")

data = {}
bot.publish_feed_post = lambda u, c: False
bot.publish_carousel_post = lambda u, c, review_image=None: False
bot.publish_story = lambda u: False
for _ in range(3):
    assert run("breaking", at(22, 8, 56), data)[0] is False
check("daily_scores" in data["special_days"][DAY], "reddedilen gönderi en çok 3 kez denenir")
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
