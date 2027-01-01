"""Quiz Reels'i sıklık, çakışma ve tekrar testleri (ağ yok). Çalıştır: python3 tests/test_quiz_reels.py"""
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
import quiz_reels as qz  # noqa: E402

START = datetime(2026, 12, 23, 19, 45, tzinfo=bot.TR_TZ)
pub, ok = [], {"v": True}
bot.save_posted = lambda d: None
bot.write_step_summary = lambda *a, **k: None
bot.quiz_reels.build = lambda *a, **k: "x"
bot.oyun_reels.shorts_oyun.build = lambda *a, **k: "x"
bot.oyun_reels.upcoming_derbies = lambda *a, **k: []
bot.video_reels.probe_media = lambda p: {"duration": 30.0}
bot.video_reels.verify_reel = lambda *a: (True, "ok")


def _pub(data, now, cap, res, ctx, cover=""):
    if ok["v"]:
        pub.append((now, ctx, cap))
    return ok["v"]


bot._publish_video_special = _pub


def test_60_days():
    d = {}
    for i in range(60):
        for h in (0, 1, 2):
            now = START + timedelta(days=i, hours=h)
            bot.try_game_reel(now, d) or bot.try_quiz_reel(now, d)
    quiz = [p for p in pub if p[1].startswith("quiz")]
    game_days = {p[0].date() for p in pub if not p[1].startswith("quiz")}
    days = [p[0].date() for p in quiz]
    assert 10 <= len(days) <= 20 and all((b - a).days >= 3 for a, b in zip(days, days[1:])), days
    assert not game_days & set(days) and all(x.weekday() != 6 for x in days)
    asked = [q for p in quiz for q in p[1][5:].split("+")]
    assert len(asked) == len(set(asked)) == 3 * len(quiz)
    for _n, _c, cap in quiz:
        assert not gunluk_seri.BAIT_RE.search(cap) and len(re.findall(r"#\w+", cap)) <= 5, cap


def test_no_leak_between_questions_and_bank_runs_out():
    d, n = {}, 0
    while (item := qz.pick(d, START + timedelta(days=n))):
        qs = item["questions"]
        assert len({qz._group(q) for q in qs}) == 3
        assert not any(qz._leaks(a, b) for a in qs for b in qs if a is not b), [q["id"] for q in qs]
        qz.mark_done(d, START, item)
        n += 1
    assert n >= 20, n
    assert qz.pick({"quiz_reels": {"used": [q["id"] for q in qz.shorts_content.load_quiz_bank()]}}, START) is None


def test_failed_publish_not_marked():
    ok["v"] = False
    d = {}
    assert bot.try_quiz_reel(START, d) is False
    assert "used" not in d["quiz_reels"] and not qz.due(d, START + timedelta(hours=1)) and qz.due(d, START + timedelta(days=1))
    ok["v"] = True


def test_text_fits_and_logo_does_not_give_answer():
    qz.shorts_logo.find = lambda n: qz.Image.new("RGBA", (50, 50), "red")
    for q in qz.shorts_content.load_quiz_bank():
        assert qz._fit(q["question"], 60, 920, 3, "ExtraBold")[0] >= 44, q["id"]
        assert qz._fit(q["fact"], 38, 900, 3, "SemiBold")[0] >= 34, q["id"]
        top, opts = qz._logos(q)
        shown = [c for c in (q.get("clubs") or ())[:2]]
        if any(qz.takim_logo.key(re.sub(r"\s+basket$", "", c)) == qz.takim_logo.key(qz._answer(q)) for c in shown):
            assert len(top) < len(shown), q["id"]
        assert len(opts) in (0, 4)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            f()
            print("OK", n)
