"""Meta hatasında yayın doğrulama ve özel kart çift paylaşım kilidi testleri (ağ yok, sahte requests).
Çalıştır: python3 tests/test_yayin_dogrulama.py"""
import importlib
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

bot = importlib.import_module("bot")
import account_guard  # noqa: E402

TR = timezone(timedelta(hours=3))
time.sleep = lambda *_a, **_k: None  # bekleme yok
bot.time.sleep = lambda *_a, **_k: None


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


class Resp:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._p = payload if payload is not None else {}
        self.text = json.dumps(self._p)
        self.headers = {}

    def json(self):
        return self._p


LIMIT = {"error": {"message": "Application request limit reached", "code": 4, "error_subcode": 2207051}}
CAPTION = "[MAÇ GÜNÜ] Beşiktaş - Çaykur Rizespor (SÜPER LİG)\n\nBugün saat 17:00 TSİ'de başlayacak karşılaşma"


def ts(delta_sec):
    return datetime.fromtimestamp(time.time() - delta_sec, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


def setup(media_items=None, verify_raises=False):
    """Yeni durum + sahte Graph. media_items: doğrulama GET'inin döndüreceği liste."""
    d = Path(tempfile.mkdtemp())
    bot.POSTED_FILE = d / "posted.json"
    data = {"urls": [], "today_items": [], "daily_counts": {}, "special_days": {}, "posted_matchdays": []}
    account_guard.bind(data, bot.POSTED_FILE)
    bot.DRY_RUN = False
    bot.IG_USER_ID, bot.IG_ACCESS_TOKEN = "123", "tok"
    bot._PUBLISH_HALTED = False
    bot._PUBLISHED_IDS.clear()
    bot.send_ops_notification = lambda *a, **k: None
    bot.run_management_board_review = lambda **k: {"approved": True, "log": []}
    bot._final_gate = lambda kind, caption="", *a: caption  # son denetim ayrı test edilir (test_son_denetim.py)
    bot.son_denetim.consume_pass = lambda: True
    bot.run_post_publish_team = lambda **k: {"mert": {}, "critical_issues": []}
    bot.editor_audit_published_post = lambda *a, **k: None
    calls = {"verify": 0}

    def fake_post(url, *a, **k):
        if url.endswith("/media_publish"):
            return Resp(403, LIMIT)
        return Resp(200, {"id": "container1"})

    def fake_get(url, *a, **k):
        params = k.get("params") or {}
        if params.get("fields") == "status_code":
            return Resp(200, {"status_code": "FINISHED"})
        calls["verify"] += 1
        if verify_raises:
            raise RuntimeError("ağ yok")
        return Resp(200, {"data": media_items or []})

    bot.requests.get, bot.requests.post = fake_get, fake_post
    return data, calls


def run_publish():
    try:
        return ("ret", bot.publish_feed_post("http://x/img.jpg", CAPTION))
    except SystemExit as e:
        return ("exit", e.code)


# (a) 403 code 4 + doğrulama listesinde yeni gönderi var -> yayınlanmış sayılır
data, calls = setup([{"id": "999", "caption": CAPTION, "timestamp": ts(30), "media_product_type": "FEED"}])
r = run_publish()
check(r == ("ret", True), f"(a) yayınlanmış sayıldı: {r}")
check(calls["verify"] == 1, "(a) tek doğrulama GET'i")
check(account_guard.cooldown_message() == "" and account_guard.feed_paused(), "(a) hesap soğuması yok, akış duraklatıldı")
check(bot._PUBLISH_HALTED is True, "(a) tur içi ek yayın durduruldu")
check(any(e[1] == "feed" for e in account_guard._state()["log"]), "(a) record_publish yazıldı")
check(bot.publish_story("http://x/s.jpg") is False, "(a) aynı turda ikinci yayın yapılmıyor")

# (b) doğrulama listesinde yok -> eski davranış (exit 0, soğuma, işaretlenmez)
data, calls = setup([{"id": "1", "caption": "başka bir gönderi", "timestamp": ts(30)},
                     {"id": "2", "caption": CAPTION, "timestamp": ts(3600)}])
r = run_publish()
check(r == ("exit", 0), f"(b) eski davranış exit 0: {r}")
check(account_guard.cooldown_message() != "", "(b) soğuma başladı")
check(not bot._PUBLISH_HALTED and not account_guard._state()["log"], "(b) yayın kaydı yok")

# (c) doğrulama GET'i istisna fırlatırsa eski davranış
data, calls = setup(verify_raises=True)
r = run_publish()
check(r == ("exit", 0), f"(c) doğrulama hatası -> eski davranış: {r}")
check(account_guard.cooldown_message() != "", "(c) soğuma başladı")

# (a2) Story: yeni story varsa yayınlanmış sayılır, bu turda bilinen id sayılmaz
data, calls = setup([{"id": "s1", "timestamp": ts(20)}])
bot.requests.post = lambda url, *a, **k: Resp(403, LIMIT) if url.endswith("/media_publish") else Resp(200, {"id": "c2"})
bot._ensure_public_image_ok = lambda *a, **k: True
try:
    r = ("ret", bot.publish_story("http://x/s.jpg"))
except SystemExit as e:
    r = ("exit", e.code)
check(r == ("ret", True), f"(a2) story yayınlanmış sayıldı: {r}")

# (d) normal başarı etkilenmez ve doğrulama GET'i atılmaz
data, calls = setup([])
bot.requests.post = lambda url, *a, **k: Resp(200, {"id": "pub1"})
r = run_publish()
check(r == ("ret", True), "(d) normal başarı")
check(calls["verify"] == 0, "(d) doğrulama çağrısı yok")
check(account_guard.cooldown_message() == "" and not bot._PUBLISH_HALTED, "(d) soğuma yok")
check("pub1" in bot._PUBLISHED_IDS, "(d) yayın id'si kaydedildi")

# (e) Maç Günü kartı: Post çıkar, Story Meta hatasıyla sys.exit -> ikinci turda tekrar paylaşılmaz
data, calls = setup()
now = datetime(2026, 12, 20, 12, 0, tzinfo=TR)
ev = {"state": "pre", "tr_date": "2026-12-20", "home": "Besiktas", "away": "Caykur Rizespor",
      "tr_time": "17:00", "venue": "", "home_logo": "", "away_logo": ""}
bot.fetch_espn_scoreboard = lambda sport, lg, d: [ev] if lg == "tur.1" else []
bot.normalize_tr_sports_name = lambda n: n
bot.build_matchday_poster_image = lambda *a, **k: None
bot.upload_to_imgbb = lambda p: "http://x/i.jpg"
bot.write_step_summary = lambda *a, **k: None
published = {"post": 0, "story": 0}


def fake_feed(url, caption):
    published["post"] += 1
    return True


def fake_story_exit(url):
    published["story"] += 1
    raise SystemExit(0)  # Meta rate-limit -> ig_check_response sys.exit(0)


bot.publish_feed_post, bot.publish_story = fake_feed, fake_story_exit
data["daily_counts"]["2026-12-20"] = {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}
try:
    bot.try_big_club_matchday_card(now, data, "20.12.2026 • 12:00 TSİ")
except SystemExit:
    pass
check(published == {"post": 1, "story": 1}, "(e) 1. tur: Post + Story denendi")
saved = json.loads(bot.POSTED_FILE.read_text(encoding="utf-8"))
check(len(saved["posted_matchdays"]) == 1, "(e) Post çıkar çıkmaz posted.json'a işlendi")
# 2. tur: posted.json'u diskten yeniden yükle
data2 = {**saved}
data2.setdefault("daily_counts", {}).setdefault("2026-12-20", {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
res = bot.try_big_club_matchday_card(now + timedelta(hours=2), data2, "20.12.2026 • 14:00 TSİ")
check(res is False and published["post"] == 1, "(e) 2. tur: Maç Günü tekrar paylaşılmadı")

print("TÜM TESTLER GEÇTİ")
