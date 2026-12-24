"""Haftalık etkileşim: Reels izlenme ölçümleri ve geri düşme (ağ yok). Çalıştır: python3 tests/test_insights_weekly.py"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("DRY_RUN", None)

import insights_weekly as iw  # noqa: E402

MONDAY = datetime(2026, 12, 21, 9, 0, tzinfo=iw.TR_TZ)


class Resp:
    def __init__(self, payload, status=200):
        self.status_code, self._p = status, payload

    def json(self):
        return self._p


def reject(message, code=100):
    return Resp({"error": {"code": code, "message": message}}, 400)


def media(**values):
    return Resp({"data": [{"media_product_type": "REELS", "timestamp": datetime.now(timezone.utc).isoformat(),
                           "caption": "Haber", "like_count": 1, "comments_count": 0,
                           "insights": {"data": [{"name": k, "values": [{"value": v}]} for k, v in values.items()]}}]})


class Req:
    """media: sırayla dönecek medya yanıtları."""
    def __init__(self, *responses):
        self.responses, self.fields = list(responses), []

    def get(self, url, params=None, timeout=None):
        self.fields.append(params["fields"])
        if url.endswith("/media"):
            return self.responses.pop(0)
        return Resp({"followers_count": 7, "media_count": 1})


def run(*responses):
    data, req = {}, Req(*responses)
    ok = iw.maybe_run_weekly(data, MONDAY, req, "1", "t", "https://x")
    return ok, (next(iter(data["insights_weekly"].values())) if ok else None), req.fields


def test_tam_olcumler_iki_cagri():
    ok, rec, fields = run(media(reach=100, saved=1, shares=2, views=150, ig_reels_avg_watch_time=4500,
                                reels_skip_rate=40))
    r = rec["by_type"]["REELS"]
    assert ok and len(fields) == 2 and rec["followers"] == 7 and "note" not in rec
    assert (r["views"], r["avg_watch_sec"], r["skip_rate"]) == (150, 4.5, 40)
    text = iw.format_report("h", rec)
    assert "izlenme 150" in text and "ort. izleme 4.5 sn" in text and "ilk 3 sn'de geçen %40" in text


def test_yalniz_skip_rate_reddi():
    _, rec, fields = run(reject("(#100) metric[5] reels_skip_rate is not supported"),
                         media(reach=100, views=150, ig_reels_avg_watch_time=4000))
    assert len(fields) == 3 and "reels_skip_rate" not in fields[1] and "ig_reels_avg_watch_time" in fields[1]
    assert rec["by_type"]["REELS"]["avg_watch_sec"] == 4 and "skip_rate" not in rec["by_type"]["REELS"]


def test_karisik_liste_reddi():
    _, rec, fields = run(reject("(#100) The Media Insights API does not support the ig_reels_avg_watch_time metric "
                                "for this media product type."), media(reach=100, saved=0, shares=0, views=150))
    assert "reach,saved,shares,views)" in fields[1] and rec["followers"] == 7
    assert rec["by_type"]["REELS"]["reach"] == 100 and "izlenme süresi alınamadı" in rec["note"]


def test_ilgisiz_hata_insightssiz():
    _, rec, fields = run(reject("(#10) izin yok", 10), media())
    assert len(fields) == 3 and "insights" not in fields[1] and rec["followers"] == 7
    assert "views" not in rec["by_type"]["REELS"]


def test_cift_geri_dusme_uc_cagriyi_asmaz():
    bad = reject("metric must be one of: reach, views, ig_reels_avg_watch_time, reels_skip_rate")
    ok, rec, fields = run(bad, reject("başka hata"), media())
    assert ok and len(fields) == 3 and rec["followers"] is None


def test_limit_yeniden_denemez():
    ok, _, fields = run(reject("limit", 4))
    assert not ok and len(fields) == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)
