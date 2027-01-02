"""Deneme haftası (24-31.12.2026): her akşam bir oyun videosu (ağ yok). Çalıştır: python3 tests/test_oyun_denemesi.py"""
import copy, os, re, sys
os.environ["GUNLUK_SERI"] = "1"  # akışta kapalı; kod yolu yine denenir
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import gunluk_seri  # noqa: E402
import oyun_reels as oy  # noqa: E402
from PIL import Image  # noqa: E402

pub, state = [], {"publish": True, "broken": set(), "logo": True}
o = oy.shorts_oyun
bot.save_posted = lambda d: None
bot.write_step_summary = lambda *a, **k: None
o.crest = lambda name, size, team_id=None: Image.new("RGBA", (size, size), "red") if state["logo"] else None


def _build(item, path, comment_cta=True):
    assert comment_cta is False
    if item["type"] in state["broken"]:
        raise RuntimeError("bozuk")


def _quiz_build(item, path):
    if "quiz" in state["broken"]:
        raise RuntimeError("bozuk")


o.build = _build
bot.quiz_reels.build = _quiz_build
o._league_race = lambda league, get: {"rounds": 17, "teams": {f"T{i}": {"id": str(i)} for i in range(18)}}
bot.video_reels.probe_media = lambda p: {"duration": 25.0}
bot.video_reels.verify_reel = lambda *a: (True, "ok")
bot.fetch_espn_scoreboard = lambda *a: []
bot.fetch_mackolik_fixtures = lambda *a, **k: []


def _pub(data, now, cap, res, ctx, cover=""):
    if state["publish"]:
        pub.append((now, ctx, cap))
    return state["publish"]


bot._publish_video_special = _pub

# posted.json'un 24.12 sabahındaki hâli: 22'sinde derbi, 23'ünde quiz çıktı
SEED = {"oyun_reels": {"tried": "2026-12-22", "last": "2026-12-22", "history": ["sim:2026-12-22:galatasaray-fenerbahce"]},
        "quiz_reels": {"tried": "2026-12-23", "last": "2026-12-23", "used": ["bolt09-sure", "gs-1989-yari-final", "cl2025-psg"]}}


def at(day, hour=19, minute=42):
    return datetime(2026, 12, 1, hour, minute, tzinfo=bot.TR_TZ) + timedelta(days=day - 1)


def kind(key):
    return key.split(":")[0]


def turn(now, data):
    """main'deki Reels turunun oyun sırası: deneme varsa deneme, yoksa eski kurallar."""
    if oy.trial_active(now):
        return bot.try_trial_game_reel(now, data)
    return bot.try_trial_game_reel(now, data) or bot.try_game_reel(now, data) or bot.try_quiz_reel(now, data)


def run(first, last, data):
    pub.clear()
    for day in range(first, last + 1):
        for hour, minute in ((19, 42), (20, 39), (21, 5)):
            turn(at(day, hour, minute), data)
    return [(p[0].day, kind(p[1])) for p in pub]


def test_8_days_one_video_each_evening():
    data = copy.deepcopy(SEED)
    got = run(24, 31, data)
    assert got == [(24, "career"), (25, "logoquiz"), (26, "race"), (27, "career"), (28, "quiz"), (29, "logoquiz"),
                   (30, "race"), (31, "career")], got
    assert all(a[1] != b[1] for a, b in zip(got, got[1:])) and got[0][1] != "quiz"
    assert len({p[1] for p in pub}) == len(pub)  # aynı futbolcu/eşleşme/soru tekrar yok
    used = data["quiz_reels"]["used"]
    assert len(used) == len(set(used)) == 6
    for _n, _c, cap in pub:
        assert not gunluk_seri.BAIT_RE.search(cap) and len(re.findall(r"#\w+", cap)) <= 5, cap


def test_old_behaviour_from_new_year():
    data = copy.deepcopy(SEED)
    run(24, 31, data)
    pub.clear()
    for day in range(32, 62):  # 1.01 - 30.01.2027
        for hour in (19, 20, 21):
            now = at(day, hour)
            assert not oy.trial_active(now) and not oy.trial_due(data, now)
            turn(now, data)
    assert len({p[0].date() for p in pub}) == len(pub)  # akşamda tek oyun videosu
    race = [p[0] for p in pub if kind(p[1]) == "race"]
    assert race and all(r.weekday() == 0 for r in race) and len(race) <= 5  # haftalık zirve yarışı yalnız pazartesi
    pub[:] = [p for p in pub if kind(p[1]) != "race"]
    games = [p[0].date() for p in pub if not p[1].startswith("quiz")]
    quiz = [p[0].date() for p in pub if p[1].startswith("quiz")]
    assert {kind(p[1]) for p in pub} <= {"career", "sim", "quiz"}  # logo bilmecesi yalnız denemede
    assert all((b - a).days >= 2 for a, b in zip(games, games[1:])) and all((b - a).days >= 3 for a, b in zip(quiz, quiz[1:]))
    assert len(pub) < 30
    assert not oy.trial_active(at(23)) and oy.trial_active(at(24, 0)) and oy.trial_active(at(31, 23))


def test_failed_kind_moves_to_next_and_all_failed_falls_through():
    data = copy.deepcopy(SEED)
    state["broken"] = {"career", "logoquiz"}
    assert run(24, 24, data) == [(24, "race")]
    state["broken"] = {"career", "logoquiz", "race", "quiz"}
    data = copy.deepcopy(SEED)
    assert run(24, 24, data) == [] and data["oyun_reels"]["tried"] == "2026-12-22"
    state["broken"] = set()
    assert bot.try_trial_game_reel(at(24, 20, 39), data) is True  # üretim hatası akşamı kilitlemez


def test_no_logo_no_video_with_logos():
    state["logo"] = False
    try:
        assert run(24, 24, copy.deepcopy(SEED)) == []  # logosuz tür çıkmaz (logoquiz armayı ayrıca ister)
    finally:
        state["logo"] = True


def test_failed_publish_not_marked_no_second_try():
    data = copy.deepcopy(SEED)
    state["publish"] = False
    assert bot.try_trial_game_reel(at(24), data) is False
    assert data["oyun_reels"]["history"] == SEED["oyun_reels"]["history"] and "kinds" not in data["oyun_reels"]
    state["publish"] = True
    assert not oy.trial_due(data, at(24, 20)) and oy.trial_due(data, at(25))


def test_derby_week_sim_first_but_not_twice_in_a_row():
    real = oy.upcoming_derbies
    oy.upcoming_derbies = lambda *a, **k: [("Fenerbahçe", "Beşiktaş"), ("Trabzonspor", "Galatasaray")]
    try:
        got = run(24, 31, copy.deepcopy(SEED))
    finally:
        oy.upcoming_derbies = real
    assert [k for _, k in got[:3]] == ["sim", "career", "sim"] and len(got) == 8, got
    assert sum(k == "sim" for _, k in got) == 2 and all(a[1] != b[1] for a, b in zip(got, got[1:]))


def test_sunday_no_quiz_and_only_evening():
    assert at(27).weekday() == 6 and "quiz" not in oy.trial_order({}, at(27))
    assert not oy.trial_due({}, at(24, 18)) and not oy.trial_due({}, at(24, 22))
    assert not oy.trial_due({"quiz_reels": {"last": "2026-12-24"}}, at(24))


def test_video_special_uses_trial_even_when_daily_limit_full():
    data = copy.deepcopy(SEED)
    data["video_specials"] = {"2026-12-24": ["a", "b", "c"]}
    pub.clear()
    assert bot.try_video_special_reel(at(24), data, "") is True and kind(pub[0][1]) == "career"


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            f()
            print("OK", n)
