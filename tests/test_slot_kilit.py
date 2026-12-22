"""Slot kilidi (iki tur arası posted.json), özel paylaşım 'denendi' işareti ve maç sonucu soğuma sonrası yeniden deneme.
Ağ yok, sahte requests. Çalıştır: python3 tests/test_slot_kilit.py"""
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
bot.time.sleep = lambda *_a, **_k: None


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


class Resp:
    def __init__(self, status=200, payload=None):
        self.status_code, self._p = status, payload if payload is not None else {}
        self.text = json.dumps(self._p)
        self.headers = {}

    def json(self):
        return self._p


LIMIT = {"error": {"message": "Application request limit reached", "code": 4, "error_subcode": 2207051}}


def fresh(verify_ok=False):
    d = Path(tempfile.mkdtemp())
    bot.POSTED_FILE = d / "posted.json"
    data = {"urls": [], "today_items": [], "daily_counts": {}, "special_days": {}, "posted_matchdays": [], "posted_scores": []}
    account_guard.bind(data, bot.POSTED_FILE)
    bot.DRY_RUN = False
    bot.IG_USER_ID, bot.IG_ACCESS_TOKEN = "123", "tok"
    bot._PUBLISH_HALTED = False
    bot._PUBLISHED_IDS.clear()
    bot._ARMED_SPECIAL.clear()
    bot.send_ops_notification = lambda *a, **k: None
    bot.run_management_board_review = lambda **k: {"approved": True, "log": []}
    bot._final_gate = lambda kind, caption="", *a: caption  # son denetim ayrı test edilir (test_son_denetim.py)
    bot.son_denetim.consume_pass = lambda: True
    bot.run_post_publish_team = lambda **k: {"mert": {}, "critical_issues": []}
    bot.editor_audit_published_post = lambda *a, **k: None
    bot._ensure_public_image_ok = lambda *a, **k: True

    def fake_post(url, *a, **k):
        return Resp(403, LIMIT) if url.endswith("/media_publish") else Resp(200, {"id": "c1"})

    def fake_get(url, *a, **k):
        if (k.get("params") or {}).get("fields") == "status_code":
            return Resp(200, {"status_code": "FINISHED"})
        raise RuntimeError("doğrulama GET'i de limite takıldı")

    bot.requests.get, bot.requests.post = fake_get, fake_post
    return data


# (1) Slot kilidi: tur 1 publish'te SystemExit(0) -> tur 2 posted.json DİSKTEN yeniden okunur, slot atlanır
data = fresh()
bot.RUN_SLOT = "1603"
check(bot.claim_run_slot(data, "post") is True, "(1) tur 1 slotu aldı")
try:
    bot.publish_feed_post("http://x/i.jpg", "[NBA FİKSTÜR] test")
except SystemExit as e:
    check(e.code == 0, "(1) tur 1 rate-limit ile SystemExit(0)")
disk = json.loads(bot.POSTED_FILE.read_text(encoding="utf-8"))
check("1603" in disk.get("run_slots", {}), "(1) slot kilidi diskte (commit adımı pushlar)")
data2 = bot.load_posted()
check(bot.claim_run_slot(data2, "post") is False, "(1) tur 2 aynı slotu atladı (diskten yüklenen posted.json ile)")

# (2) Özel paylaşım: rate-limit + doğrulama sonuçsuz -> anahtar 'yapıldı' yazılır, diskte, tur 2 tekrar etmez
data = fresh()
done = data.setdefault("special_days", {}).setdefault("2026-12-20", [])
bot._arm_special(data, done, "nba_fixture_night")
try:
    bot.publish_feed_post("http://x/i.jpg", "[NBA FİKSTÜR] test")
    raise AssertionError("SystemExit bekleniyordu")
except SystemExit:
    pass
disk = json.loads(bot.POSTED_FILE.read_text(encoding="utf-8"))
check("nba_fixture_night" in disk["special_days"]["2026-12-20"], "(2) özel anahtar rate-limitte diske yazıldı")

# (3) Maç sonucu kartı: rate-limit anahtarı YAZMAZ, soğuma sonrası yeniden denenir, başarıda bir kez
data = fresh()
data["daily_counts"]["2026-12-20"] = {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}
kick = datetime(2026, 12, 20, 19, 0, tzinfo=TR)
ev = {"id": "7", "state": "post", "tr_date": "2026-12-20", "tr_time": "19:00", "start_ts": kick.timestamp(),
      "home": "Beşiktaş", "away": "Çaykur Rizespor", "home_score": "2", "away_score": "0", "home_id": "1", "away_id": "2",
      "goals": [], "home_logo": "", "away_logo": ""}
bot.fetch_espn_scoreboard = lambda sport, lg, d: [dict(ev)] if lg == "tur.1" else []
bot.normalize_tr_sports_name = lambda n: n
bot.fetch_match_stats = lambda *a, **k: []
bot.upload_to_imgbb = lambda p: "http://x/i.jpg"
bot._publish_match_end_reel = lambda *a, **k: None  # #40 sonrası video yolu: bu test kart Post yolunu sınar
bot.get_dynamic_accent = lambda *a, **k: (200, 0, 0)
bot._quiz_score = lambda *a, **k: None
bot.write_step_summary = lambda *a, **k: None
import sports_cards  # noqa: E402
sports_cards.build_match_result_card = lambda *a, **k: None
bot.story_from_post = lambda *a, **k: None
date_str = "20.12.2026 • 21:55 TSİ"
now = datetime(2026, 12, 20, 21, 55, tzinfo=TR)
try:
    bot.try_instant_big_club_score_card(now, data, date_str)
    raise AssertionError("SystemExit bekleniyordu")
except SystemExit:
    pass
disk = json.loads(bot.POSTED_FILE.read_text(encoding="utf-8"))
check(not disk.get("posted_scores"), "(3) rate-limitte maç sonucu anahtarı yazılmadı (yeniden denenecek)")
# soğuma sonrası: yayın başarılı
bot.requests.post = lambda url, *a, **k: Resp(200, {"id": "p1"})
bot._PUBLISH_HALTED = False
now2 = datetime(2026, 12, 20, 22, 14, tzinfo=TR)
check(bot.try_instant_big_club_score_card(now2, data, date_str) is True, "(3) soğuma sonrası sonuç yayınlandı")
check(len(data["posted_scores"]) == 1 and data["posted_scores"][0].startswith("2026-12-20|tur.1|"), "(3) anahtar yazıldı")
posts = {"n": 0}
bot.requests.post = lambda url, *a, **k: (posts.__setitem__("n", posts["n"] + 1), Resp(200, {"id": "p2"}))[1]
check(bot.try_instant_big_club_score_card(now2 + timedelta(minutes=30), data, date_str) is False, "(3) ikinci turda tekrar yok")
check(posts["n"] == 0, "(3) ikinci turda hiç Graph çağrısı yok")

# (4) Pencere: gece sessizliği -> ertesi sabah maçın tarihiyle; çok eskiyse hayır
check(bot._result_window_ok(ev, datetime(2026, 12, 20, 22, 30, tzinfo=TR)), "(4) 22:30 pencerede")
check(bot._result_window_ok(ev, datetime(2026, 12, 21, 7, 10, tzinfo=TR)), "(4) ertesi sabah 07:10 pencerede")
check(not bot._result_window_ok(ev, datetime(2026, 12, 21, 12, 0, tzinfo=TR)), "(4) ertesi gün 12:00 penceresi kapalı")
data = fresh()
data["daily_counts"]["2026-12-21"] = {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}
bot.requests.post = lambda url, *a, **k: Resp(200, {"id": "p3"})
check(bot.try_instant_big_club_score_card(datetime(2026, 12, 21, 7, 20, tzinfo=TR), data, "21.12.2026 • 07:20 TSİ") is True,
      "(4) ertesi sabah dünün maçı yayınlandı")
check(data["posted_scores"][0].startswith("2026-12-20|"), "(4) anahtar maçın gününü taşır")
print("TAMAM")
