"""Oyun Reels'i sıklık ve tekrar testleri (ağ yok). Çalıştır: python3 tests/test_oyun_reels.py"""
import os, re, sys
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

pub, ok = [], {"v": True}
bot.save_posted = lambda d: None
bot.write_step_summary = lambda *a, **k: None
bot.oyun_reels.shorts_oyun.build = lambda *a, **k: built.append(k) or "x"
bot.video_reels.probe_media = lambda p: {"duration": 20.0}
bot.video_reels.verify_reel = lambda *a: (True, "ok")
built = []


def _pub(data, now, cap, res, ctx, cover=""):
    pub.append((now, ctx, cap))
    return ok["v"]


bot._publish_video_special = _pub
START = datetime(2026, 12, 22, 19, 45, tzinfo=bot.TR_TZ)


bot.fetch_mackolik_fixtures = lambda d, **k: []


def espn(when, home=432, away=436, state="pre", lg="tur.1", detail=""):
    return lambda sport, league, month: [{"home_id": str(home), "away_id": str(away), "state": state, "status_detail": detail,
                                         "start_ts": when.timestamp()}] if league == lg and month == f"{when:%Y%m}" else []


def test_60_days_derby_only_in_its_week():
    derby = START + timedelta(days=20)
    bot.fetch_espn_scoreboard = espn(derby)
    d = {}
    for i in range(60):
        for h in (0, 1, 2):
            bot.try_game_reel(START + timedelta(days=i, hours=h), d)
    days = [p[0].date() for p in pub]
    assert all((b - a).days >= 2 for a, b in zip(days, days[1:])) and len(pub) == 30, len(pub)
    sims = [p for p in pub if p[1].startswith("sim")]
    assert len(sims) == 1 and timedelta(0) < derby - sims[0][0] <= timedelta(days=6), sims
    assert sims[0][1].endswith("galatasaray-fenerbahce") and "maçına az kaldı" in sims[0][2]
    careers = [p[1] for p in pub if p[1].startswith("career")]
    assert len(careers) == len(set(careers)) == 29
    assert all(k == {"comment_cta": False} for k in built)
    for _n, _c, cap in pub:
        assert not gunluk_seri.BAIT_RE.search(cap) and len(re.findall(r"#\w+", cap)) <= 5, cap


def test_upcoming_derbies():
    f = lambda **k: oy.upcoming_derbies(START, espn(**k))
    soon = START + timedelta(days=3)
    assert f(when=soon) == [("Galatasaray", "Fenerbahçe")] == f(when=soon, home=436, away=432)  # ev sahibi fark etmez
    assert f(when=START + timedelta(days=7)) == [] and f(when=START - timedelta(hours=1)) == []
    assert f(when=soon, state="post") == [] and f(when=soon, detail="Postponed") == [] and f(when=soon, away=997, home=995) == []
    assert oy.upcoming_derbies(START, lambda *a: []) == []
    mk = lambda day: [{"home": "Beşiktaş", "away": "Galatasaray", "state": "pre", "substate": "", "tr_date": day, "tr_time": "20:30"}] \
        if day == "2026-12-24" else None
    assert oy.upcoming_derbies(START, espn(when=soon), mk) == [("Beşiktaş", "Galatasaray"), ("Galatasaray", "Fenerbahçe")]
    both = lambda sp, lg, m: espn(when=soon)(sp, lg, m) + espn(when=START + timedelta(days=1), home=256, away=257, lg="sco.1")(sp, lg, m)
    assert oy.upcoming_derbies(START, both) == [("Galatasaray", "Fenerbahçe"), ("Celtic", "Rangers")]  # yerli derbi önce
    # 40 gün içinde çıkmış derbi tekrar etmez, kariyere düşer
    d = {"oyun_reels": {"history": ["sim:2026-12-20:galatasaray-fenerbahce"]}}
    assert oy.pick(d, START, [("Galatasaray", "Fenerbahçe")])["type"] == "career"


class _R:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_game_derbies_light_readers():
    """TikTok/Shorts'un hafif okuyucuları: ESPN ve Maçkolik yanıtından derbi bulur, okunamazsa derbi yok."""
    from datetime import timezone
    ev = {"date": (START + timedelta(days=2)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
          "competitions": [{"status": {"type": {"state": "pre", "shortDetail": "12/24"}},
                            "competitors": [{"homeAway": "home", "team": {"id": "436"}},
                                            {"homeAway": "away", "team": {"id": "1895"}}]}]}
    mk_day = (START + timedelta(days=4)).strftime("%Y-%m-%d")
    mk_ts = int((START + timedelta(days=4)).timestamp() * 1000)

    def get(url, params=None, **k):
        if "espn" in url:
            return _R({"events": [ev] if "/tur.1/" in url and params["dates"] == f"{START:%Y%m}" else []})
        if params.get("matchDate") == mk_day:
            return _R({"status": "success", "data": {"matches": {"1": {
                "homeTeam": {"name": "Trabzonspor"}, "awayTeam": {"name": "Galatasaray"}, "state": "pre", "mstUtc": mk_ts}}}})
        return _R({"status": "success", "data": {"matches": {}}})
    oy._GAME_CACHE.clear()
    assert oy.game_derbies(START, get) == [("Fenerbahçe", "Beşiktaş"), ("Trabzonspor", "Galatasaray")]
    oy._GAME_CACHE.clear()

    def boom(*a, **k):
        raise OSError("ağ yok")
    assert oy.game_derbies(START, boom) == []
    oy._GAME_CACHE.clear()


def test_failed_publish_not_marked_and_one_try_a_day():
    ok["v"] = False
    d = {}
    assert bot.try_game_reel(START, d) is False
    assert "last" not in d["oyun_reels"] and not oy.due(d, START + timedelta(hours=1))
    assert oy.due(d, START + timedelta(days=1))
    ok["v"] = True


def test_only_evening():
    assert not oy.due({}, START.replace(hour=15)) and not oy.due({}, START.replace(hour=22))


def test_build_error_falls_through():
    real = bot.oyun_reels.shorts_oyun.build
    bot.oyun_reels.shorts_oyun.build = lambda *a, **k: 1 / 0
    try:
        assert bot.try_game_reel(START, {}) is False
    finally:
        bot.oyun_reels.shorts_oyun.build = real


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            f()
            print("OK", n)
