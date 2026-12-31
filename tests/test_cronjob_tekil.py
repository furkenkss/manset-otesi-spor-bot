"""cronjob_sync çift başlıklı iş temizliği testi (ağ yok). Çalıştır: python tests/test_cronjob_tekil.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cronjob_sync as cs  # noqa: E402

calls = []


class FakeResp:
    def __init__(self, data):
        self.status_code = 200
        self.text = "x"
        self._d = data

    def json(self):
        return self._d


class FakeReq:
    def request(self, method, url, **kw):
        calls.append((method, url))
        if method == "GET":
            T = "MO manset-otesi-spor-bot 1603 post"
            return FakeResp({"jobs": [
                {"jobId": 30, "title": T, "enabled": True},
                {"jobId": 10, "title": T, "enabled": False},
                {"jobId": 20, "title": T, "enabled": True},
                {"jobId": 40, "title": "MO manset-otesi-spor-bot 9999 post", "enabled": True},
                {"jobId": 50, "title": "baska is", "enabled": True},
            ]})
        return FakeResp({"jobId": 99})


for action in ("sync", "refresh"):
    calls.clear()
    c = cs.CronJobClient("k", req=FakeReq())
    desired = {"MO manset-otesi-spor-bot 1603 post": {"title": "x"}}
    rep = cs.sync(c, desired, "o/manset-otesi-spor-bot", action, sleep=lambda s: None)
    dels = sorted(u.rsplit("/", 1)[1] for m, u in calls if m == "DELETE")
    assert dels == ["10", "30", "40"], dels
    assert len(rep["duplicates"]) == 2 and len(rep["deleted"]) == 1, rep
    assert not any(m == "PUT" for m, _ in calls) and not rep["created"], calls
    if action == "refresh":
        assert [u.rsplit("/", 1)[1] for m, u in calls if m == "PATCH"] == ["20"], calls
    print("OK ", action, "2 çift + 1 fazla silindi, oluşturma yok")

# tek seferlik hata mail üretmez: slot işi 2, 5 dakikalık tarama 6 art arda hatada bildirir
slot = {"cron": "3 13 * * *", "minute": 3, "hours": [13], "mode": "post", "slot": "1303"}
job, = cs.build_jobs([slot], "o/r", "x.yml", "t").values()
scan, = cs.build_scan_job("o/r", "t", Path(__file__).resolve().parent.parent / ".github/workflows").values()
assert job["notification"]["onFailureCount"] == 2 and scan["notification"]["onFailureCount"] == 6
assert job["notification"]["onFailure"] and scan["notification"]["onDisable"]
print("OK  hata bildirimi eşiği")
