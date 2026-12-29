"""furkan 30.12.2026: transfer iddia karnesi ve "İlk 11'ini sen kur"."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import iddia_karnesi as k
import ilk11

TR = timezone(timedelta(hours=3))
NOW = datetime(2027, 1, 10, 12, tzinfo=TR)


class _Resp:
    def __init__(self, obj, code=200):
        self.status_code, self.obj = code, obj

    def json(self):
        return self.obj


def _gemini(found):
    text = json.dumps({"iddialar": found})
    return lambda payload, timeout=0: (_Resp({"candidates": [{"content": {"parts": [{"text": text}]}}]}), "m")


def _data():
    return {"iddia_karnesi": {"tohum": True}, "today_items": [
        {"title": "İddia: Beşiktaş, Florian Thauvin ile ilgileniyor", "sum": "", "d": "2027-01-02"},
        {"title": "İddia: Fenerbahçe, Kaio Jorge'yi transfer etmek istiyor", "sum": "", "d": "2027-01-02"},
        {"title": "İddia: Galatasaray, Tammy Abraham için temasta", "sum": "", "d": "2027-01-03"}]}


def test_kanit_iki_kaynak():
    data = _data()
    k.see("Florian Thauvin resmen Beşiktaş'ta", "", "A")
    k.see("Beşiktaş, Thauvin transferini açıkladı", "", "B")
    k.see("Kaio Jorge, resmen Milan'da", "", "A")
    k.see("Milan, Kaio Jorge transferini duyurdu", "", "B")
    k.see("Tammy Abraham resmen Galatasaray'da", "", "A")          # tek kaynak: açık kalır
    k.harvest(data, NOW)
    k.extract(data, _gemini([{"i": 0, "oyuncu": "Florian Thauvin", "kulup": "Beşiktaş"},
                             {"i": 1, "oyuncu": "Kaio Jorge", "kulup": "Fenerbahçe"},
                             {"i": 2, "oyuncu": "Tammy Abraham", "kulup": "Galatasaray"}]))
    rows, open_count = k.resolved(data)
    assert [(r["oyuncu"], r["oldu"]) for r in rows] == [("Florian Thauvin", True), ("Kaio Jorge", False)]
    assert open_count == 1
    c = k.content(rows, open_count)
    assert "2 iddiadan 1" in c["caption"] and len(c["scenes"]) == 2
    k.mark_done(data, NOW, rows)
    assert k.resolved(data)[0] == []


def test_uydurma_ad_ve_ayrilik_sayilmaz():
    data = _data()
    k.harvest(data, NOW)
    k.extract(data, _gemini([{"i": 0, "oyuncu": "Lionel Messi", "kulup": "Beşiktaş"}]))
    assert not any(c["oyuncu"] for c in data["iddia_karnesi"]["iddialar"])
    claim = {"oyuncu": "Florian Thauvin", "kulup": "Beşiktaş", "d": "2027-01-01"}
    leave = [{"t": "Thauvin Beşiktaş'tan ayrıldı", "src": s, "d": "2027-01-05"} for s in ("A", "B")]
    assert k.outcome(claim, leave) is None


def test_kadro():
    def athlete(name, no, pos, apps=5):
        return {"displayName": name, "jersey": str(no), "position": {"abbreviation": pos},
                "statistics": {"splits": {"categories": [{"stats": [{"name": "appearances", "value": apps}]}]}}}
    squad = [athlete("Kaleci", 1, "G")] + [athlete(f"Def {i}", 2 + i, "D") for i in range(7)] + \
        [athlete(f"Orta {i}", 10 + i, "M") for i in range(4)] + [athlete(f"For {i}", 20 + i, "F") for i in range(2)] + \
        [athlete("Genç", 90, "F", apps=0)]
    got = ilk11.squad("Galatasaray", get=lambda *a, **kw: _Resp({"athletes": squad}))
    assert len(got["F"]) == 2 and len(got["D"]) == 7
    assert ilk11.squad("Galatasaray", get=lambda *a, **kw: _Resp({"athletes": squad[:5]})) is None
    ev = {"home": "Galatasaray", "away": "Alanyaspor", "state": "pre", "substate": "", "tr_date": "2027-01-11", "tr_time": "19:00"}
    match = ilk11.next_match({}, NOW, lambda day: [ev] if day == "2027-01-11" else [])
    c = ilk11.content(match, got)
    assert len(c["scenes"]) == 7 and "Galatasaray - Alanyaspor" in c["caption"]
    assert "Kaleciler: 1 Kaleci" in c["caption"]
    data = {}
    ilk11.mark_done(data, NOW, match)
    assert not ilk11.due(data, NOW + timedelta(days=1)) and ilk11.next_match(data, NOW, lambda d: [ev]) is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
