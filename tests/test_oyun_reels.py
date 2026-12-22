"""Oyun Reels'i sıklık ve tekrar testleri (ağ yok). Çalıştır: python3 tests/test_oyun_reels.py"""
import os, re, sys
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


def _pub(data, now, cap, res, ctx):
    pub.append((now, ctx, cap))
    return ok["v"]


bot._publish_video_special = _pub
START = datetime(2026, 12, 22, 19, 45, tzinfo=bot.TR_TZ)


def test_60_days_no_repeat():
    d = {}
    for i in range(60):
        for h in (0, 1, 2):
            bot.try_game_reel(START + timedelta(days=i, hours=h), d)
    days = [p[0].date() for p in pub]
    assert all((b - a).days >= 2 for a, b in zip(days, days[1:])) and len(pub) == 30, len(pub)
    kinds = [p[1].split(":")[0] for p in pub]
    assert kinds[0] == "sim" and all(a != b for a, b in zip(kinds, kinds[1:])), kinds
    careers = [p[1] for p in pub if p[1].startswith("career")]
    assert len(careers) == len(set(careers))
    pairs = [p[1].split(":")[2] for p in pub if p[1].startswith("sim")]
    assert len(set(pairs)) == len(pairs), pairs
    assert all(k == {"comment_cta": False} for k in built)
    for _n, _c, cap in pub:
        assert not gunluk_seri.BAIT_RE.search(cap) and len(re.findall(r"#\w+", cap)) <= 5, cap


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
