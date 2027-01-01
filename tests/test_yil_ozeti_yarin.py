""""2026'da takımın" ve sporda "Yarın ne var?" (ağ yok). Çalıştır: python3 tests/test_yil_ozeti_yarin.py"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

import os
os.environ["YARIN_REELS"] = "1"  # akışta kapalı; kod yolu yine denenir
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import yarin  # noqa: E402
import yil_ozeti  # noqa: E402

TR = timezone(timedelta(hours=3))
NOW = datetime(2027, 1, 8, 21, tzinfo=TR)


def _ev(home, away, t="19:00", label="Süper Lig", state="pre", substate=""):
    return {"home": home, "away": away, "tr_time": t, "label": label, "tr_date": "2027-01-09", "state": state,
            "substate": substate}


def test_year_window():
    assert yil_ozeti.due({}, datetime(2026, 12, 28, 12, tzinfo=TR))
    assert not yil_ozeti.due({}, datetime(2026, 12, 28, 20, tzinfo=TR))
    assert not yil_ozeti.due({}, datetime(2027, 1, 2, 12, tzinfo=TR))
    data = {}
    yil_ozeti.mark_done(data, datetime(2026, 12, 28, 12, tzinfo=TR))
    assert not yil_ozeti.due(data, datetime(2026, 12, 29, 12, tzinfo=TR))


def test_year_numbers_are_consistent():
    c = yil_ozeti.content(lambda t, s: Image.new("RGBA", (s, s)))
    assert len(c["scenes"]) == 5 and c["caption"].count("#") <= 5
    import json
    for name, d in json.loads(yil_ozeti.DATA_FILE.read_text(encoding="utf-8"))["takimlar"].items():
        for part in (d["lig"], d["avrupa"]):
            assert part["O"] == part["G"] + part["B"] + part["M"], name


def test_year_needs_every_logo():
    assert yil_ozeti.content(lambda t, s: None) is None


def test_tomorrow_needs_enough_matches():
    day = "2027-01-09"
    assert yarin.pick([_ev("Eyüpspor", "Göztepe")], day) == []
    assert len(yarin.pick([_ev("Galatasaray", "Göztepe")], day)) == 1
    assert yarin.pick([_ev("Galatasaray", "Göztepe", substate="postponed")], day) == []


def test_tomorrow_pages_are_balanced():
    events = [_ev(f"A{i}", f"B{i}", f"1{i}:00") for i in range(7)]
    c = yarin.content(NOW, events, lambda m: "beIN Sports 1", lambda h, a: None)
    assert [len(s["rows"]) for s in c["scenes"]] == [4, 3]
    assert "beIN Sports 1" in c["caption"] and c["scenes"][0]["rows"][0][0].endswith("beIN Sports 1")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("OK")
