"""Özgün kart sıklığı (ağ yok). Çalıştır: python3 tests/test_ozgun_siklik.py"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import original_content as oc  # noqa: E402

TR = timezone(timedelta(hours=3))


def test_weekly_gap():
    for d in ({"original_content": {"last_card": "2026-12-24"}}, {"daily_counts": {"2026-12-24": {"originals": 1}}}):
        for day, ok in ((24, False), (27, False), (30, False), (31, True)):
            assert oc.card_due(d, datetime(2026, 12, day, 9, 20, tzinfo=TR)) is ok, day


def test_sunday_quiz_is_not_a_card():
    d = {"daily_counts": {"2026-12-27": {"originals": 1}}}
    assert oc.card_due(d, datetime(2026, 12, 29, 9, 20, tzinfo=TR))


def test_sunday_quiz_ignores_gap():
    sunday = datetime(2026, 12, 27, 21, 40, tzinfo=TR)
    d = {"daily_counts": {"2026-12-26": {"originals": 1}}}
    assert oc.card_due(d, sunday)
    import weekly_quiz
    d["weekly_quiz"] = {weekly_quiz.week_key(sunday): {}}
    assert not oc.card_due(d, sunday)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("OK", n)
