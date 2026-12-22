"""Akış (Post/Carousel) 2207051 duraklatması testleri (sahte requests). Çalıştır: python3 tests/test_akis_bekleme.py"""
import json, os, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot, account_guard  # noqa: E402

LIMIT_BODY = json.dumps({"error": {"message": "Application request limit reached", "code": 4, "error_subcode": 2207051}})
CAP = "Test başlık haber metni\n\n@mansetotesispor #gündem"


class R:
    def __init__(self, status=200, payload=None, text=None):
        self.status_code = status
        self._p = payload if payload is not None else {}
        self.text = text if text is not None else json.dumps(self._p)

    def json(self):
        return self._p


def iso(ago=60):
    return datetime.fromtimestamp(time.time() - ago, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


def setup(listing_items, fail_url_suffix="/media_publish"):
    tmp = Path(tempfile.mkdtemp()) / "posted.json"
    tmp.write_text("{}")
    data = {}
    account_guard.bind(data, tmp)
    account_guard._bound["data"] = data
    account_guard._last_publish_mono = 0
    account_guard.in_quiet_hours = lambda _n: False
    bot._PUBLISH_HALTED = False
    bot._PUBLISHED_IDS.clear()
    bot.DRY_RUN = False
    notes = []
    bot.send_ops_notification = lambda *a, **k: notes.append(" ".join(str(x) for x in a))
    bot.account_guard.pace_before_publish = lambda *a, **k: None

    def post(url, **kw):
        if url.endswith(fail_url_suffix):
            return R(403, text=LIMIT_BODY)
        return R(200, {"id": "c1"})

    def get(url, **kw):
        if url.endswith("/media") or url.endswith("/stories"):
            return R(200, {"data": listing_items})
        return R(200, {"status_code": "FINISHED"})

    bot.requests.post, bot.requests.get = post, get
    bot.time.sleep = lambda *_: None
    bot.CONTAINER_POLL_SCHEDULE = (0,)
    bot.run_management_board_review = lambda **k: {"approved": True, "log": []}
    bot._final_gate = lambda kind, caption="", *a: caption  # son denetim ayrı test edilir (test_son_denetim.py)
    bot.son_denetim.consume_pass = lambda: True
    bot.run_post_publish_team = lambda **k: {"mert": {}, "critical_issues": []}
    return data, notes


def _later():
    return datetime.now(timezone(timedelta(hours=3))) + timedelta(minutes=30)


def test_verified_feed_pause():
    data, notes = setup([{"id": "m9", "caption": CAP, "timestamp": iso(30), "media_product_type": "FEED"}])
    assert bot.publish_feed_post("http://x/i.jpg", CAP) is True
    st = data["account_guard"]
    assert "cooldown_until" not in st and not st["app_blocks"], "hesap soğuması olmamalı"
    left = st["feed_pause_until"] - time.time()
    assert abs(left - 3 * 3600) < 60, left
    assert len(st["feed_pauses"]) == 1 and st["feed_pauses"][0]["step"] == "post_publish"
    assert any("Akış gönderileri 3 saat duraklatıldı; Story/Reels devam ediyor" in n for n in notes), notes
    assert bot._PUBLISH_HALTED
    now_tr = _later()
    ok, _w, why = account_guard.check_turn("story", now_tr)
    assert ok, why
    ok, _w, why = account_guard.check_turn("reel", now_tr)
    assert ok, why
    for m in ("post", "original"):  # turlar artık atlanmaz: Post/Carousel Reels olarak çıkar
        ok, _w, why = account_guard.check_turn(m, now_tr)
        assert ok, (m, why)
    # Reels üretilemiyorsa (burada barındırma yok) yayın fonksiyonları duraklatmada hiç istek atmaz
    bot.GITHUB_REPOSITORY = ""
    bot._PUBLISH_HALTED = False
    assert bot.publish_feed_post("http://x/i.jpg", CAP) is False
    assert bot.publish_carousel_post(["http://x/1.jpg"], CAP) == ""
    print("feed pause) OK: 3 saat, soğuma yok, turlar sürer, akış gönderisi atılmaz")


def test_second_within_24h_is_6h():
    data, notes = setup([{"id": "m9", "caption": CAP, "timestamp": iso(30)}])
    account_guard.record_feed_pause("post_publish", now=time.time() - 5 * 3600)  # eskisi bitmiş
    bot.publish_feed_post("http://x/i.jpg", CAP)
    st = data["account_guard"]
    assert abs(st["feed_pause_until"] - time.time() - 6 * 3600) < 60
    assert len(st["feed_pauses"]) == 2 and "cooldown_until" not in st
    print("ikinci) OK: 24 saatte ikinci -> 6 saat")


def test_unverified_full_cooldown():
    data, notes = setup([{"id": "m1", "caption": "başka gönderi", "timestamp": iso(30)}])
    try:
        bot.publish_feed_post("http://x/i.jpg", CAP)
    except SystemExit as e:
        assert e.code == 0
    else:
        raise AssertionError("exit(0) beklenirdi")
    st = data["account_guard"]
    assert st["cooldown_until"] > time.time() and not st.get("feed_pauses") and not st.get("feed_pause_until")
    ok, _w, _why = account_guard.check_turn("story", _later())
    assert not ok
    print("doğrulanamadı) OK: tam soğuma")


def test_story_step_full_cooldown():
    data, notes = setup([{"id": "s5", "timestamp": iso(20)}])
    assert bot.publish_story("http://x/s.jpg") is True
    st = data["account_guard"]
    assert st["cooldown_until"] > time.time() and not st.get("feed_pause_until") and not st.get("feed_pauses")
    print("story) OK: story adımı -> tam soğuma")


def test_feed_create_step_full_cooldown():
    data, notes = setup([{"id": "m9", "caption": CAP, "timestamp": iso(30)}], fail_url_suffix="/media")
    try:
        bot.publish_feed_post("http://x/i.jpg", CAP)
    except SystemExit as e:
        assert e.code == 0
    else:
        raise AssertionError
    st = data["account_guard"]
    assert st["cooldown_until"] > time.time() and not st.get("feed_pause_until")
    print("create) OK: create adımı doğrulanamaz -> tam soğuma")


def test_manual_gate_and_prune():
    data, notes = setup([])
    account_guard.record_feed_pause("carousel_publish")
    bot.SKIP_JITTER = True
    ok, _ = bot.account_guard_gate("post", datetime.now())
    assert ok is True
    ok, _ = bot.account_guard_gate("story", datetime.now())
    assert ok is True
    bot.SKIP_JITTER = False
    old = time.time() - 15 * 86400
    data["account_guard"]["feed_pauses"].insert(0, {"ts": old, "step": "x", "hours": 3})
    account_guard.check_turn("story", _later())
    assert all(e["ts"] != old for e in data["account_guard"]["feed_pauses"])
    print("manuel/prune) OK")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("TÜM TESTLER GEÇTİ")
