"""Otomasyon/spam sinyali azaltma testleri (ağ yok, sahte requests/time). Çalıştır: python3 tests/test_spam_korumasi.py"""
import importlib
import json
import os
import random
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
os.environ.pop("ENABLE_FIRST_COMMENT", None)

bot = importlib.import_module("bot")
import account_guard as ag  # noqa: E402
import ops_plus  # noqa: E402

TR = timezone(timedelta(hours=3))
SLEEPS = []
bot.time.sleep = lambda s=0, *a, **k: SLEEPS.append(s)
time.sleep = bot.time.sleep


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


def fresh():
    d = Path(tempfile.mkdtemp())
    data = {"urls": [], "daily_counts": {}, "special_days": {}}
    ag.bind(data, d / "posted.json")
    ag._last_publish_mono = 0.0
    ag._run_publishes = 0
    SLEEPS.clear()
    bot.POSTED_FILE = d / "posted.json"
    bot.DRY_RUN = False
    bot.IG_USER_ID, bot.IG_ACCESS_TOKEN = "1", "tok"
    bot._PUBLISH_HALTED = False
    bot._PUBLISHED_IDS.clear()
    bot.send_ops_notification = lambda *a, **k: None
    bot.run_management_board_review = lambda **k: {"approved": True, "log": []}
    bot._final_gate = lambda kind, caption="", *a: caption  # son denetim ayrı test edilir (test_son_denetim.py)
    bot.son_denetim.consume_pass = lambda: True
    bot.run_post_publish_team = lambda **k: {"mert": {}, "critical_issues": []}
    bot.editor_audit_published_post = lambda *a, **k: None
    bot._ensure_public_image_ok = lambda *a, **k: True
    return data


calls = []


def install_ok_graph():
    calls.clear()

    def fake_post(url, *a, **k):
        calls.append(url.rsplit("/", 1)[-1])
        return Resp(200, {"id": f"id{len(calls)}"})

    def fake_get(url, *a, **k):
        return Resp(200, {"status_code": "FINISHED", "data": []})

    bot.requests.get, bot.requests.post = fake_get, fake_post


CAP = "[SPOR] Deneme haber\n\nÖzet metni.\n\n@mansetotesispor\n#a #b #c #d #e #f #g"

# 1) İlk yorum varsayılan kapalı; açık değilse API'ye yorum çağrısı gitmez
fresh()
check(ag.first_comment_enabled() is False, "ilk yorum varsayılan kapalı")
rr = []
fake = type("R", (), {"post": staticmethod(lambda *a, **k: rr.append(a) or Resp(200, {"id": "c"})),
                      "get": staticmethod(lambda *a, **k: Resp(200, {"data": []}))})
out = ops_plus.post_first_summary_comment("m1", "özet", "tok", requests_mod=fake)
check(out.get("posted") is False and not rr, "post_first_summary_comment kapalıyken yorum atmaz")
os.environ["ENABLE_FIRST_COMMENT"] = "1"
check(ag.first_comment_enabled() is True, "ENABLE_FIRST_COMMENT=1 ile açılır")
out = ops_plus.post_first_summary_comment("m1", "özet", "tok", requests_mod=fake)
check(out.get("posted") is True and rr, "açıkken yorum atılır")
os.environ.pop("ENABLE_FIRST_COMMENT")
seen = {}
bot.run_post_publish_team = lambda **k: seen.update(k) or {"mert": {}, "critical_issues": []}
fresh()
bot.run_post_publish_team = lambda **k: seen.update(k) or {"mert": {}, "critical_issues": []}
install_ok_graph()
bot.publish_feed_post("http://x/i.jpg", CAP)
check(seen.get("first_comment_fn") is None, "publish_feed_post ilk yorum fonksiyonunu vermiyor")

# 1b) Yorum temizliği: 6 saatte bir ve yayından 30 dk sonra
now = time.time()
fresh()
ag.record_publish("feed", now=now - 10 * 60)
check(not ag.comment_cleanup_allowed(now), "yayından 10 dk sonra yorum temizliği yok")
check(ag.comment_cleanup_allowed(now + 31 * 60), "31 dk sonra serbest")
ag.note_comment_cleanup(now + 31 * 60)
check(not ag.comment_cleanup_allowed(now + 3 * 3600), "temizlikten 3 saat sonra yok")
check(ag.comment_cleanup_allowed(now + 7 * 3600), "6 saat sonra serbest")
fresh()
ag.record_publish("feed", now=time.time())
rr.clear()
res = ops_plus.hide_spam_comments_via_api("m1", "tok", requests_mod=fake)
check(res.get("skipped") and not rr, "hide_spam_comments_via_api yayın sonrası atlanır")

# 2) Aynı turda iki yayın arası 75-150 sn bekleme ve Story konteyneri beklemeden sonra
fresh()
install_ok_graph()
order = []
orig_sleep = bot.time.sleep
bot.time.sleep = lambda s=0, *a, **k: (order.append(("sleep", s)), SLEEPS.append(s))
ag.time.sleep = bot.time.sleep
check(bot.publish_feed_post("http://x/i.jpg", CAP) is True, "Post yayınlandı")
n_before = len(calls)
SLEEPS.clear()
order.clear()
ag.record_publish("feed")  # (publish_feed_post zaten kaydetti; mono saati yeni)
bot.STORY_IMAGE = Path(tempfile.mkdtemp()) / "none.jpg"
check(bot.publish_story("http://x/s.jpg") is True, "Story yayınlandı")
big = [s for s in SLEEPS if s >= 60]
check(big and 75 <= big[0] <= 150, f"iki yayın arası 75-150 sn bekleme ({big})")
first_big = next(i for i, o in enumerate(order) if o[0] == "sleep" and o[1] >= 60)
check(first_big == 0, "bekleme Story konteyneri oluşturulmadan önce")
bot.time.sleep = orig_sleep

# 3) Isınma: soğuma sonrası 3 saat tur başına tek yayın; soğuma bitişinden 15 dk önce tur yok
now = time.time()
fresh()
h = ag.record_block("app_block", "post_publish", now=now - 3600 - 1)  # 1 saatlik soğuma 1 sn önce bitti
until = ag._state()["cooldown_until"]
check(until < now, "soğuma bitti")
now_tr = datetime.fromtimestamp(until + 5 * 60, TR).replace(hour=14)  # saat kuralları karışmasın
# gerçek zamanı sabitleyemediğimiz için doğrudan zaman damgası ile test: until'e göre 14:00 TSİ
base = datetime(2026, 12, 20, 14, 0, tzinfo=TR).timestamp()
ag._state()["cooldown_until"] = base - 5 * 60
ok, wait, why = ag.check_turn("post", datetime.fromtimestamp(base, TR))
check(ok is False and "yeni bitti" in why, f"soğuma bitişinden 5 dk sonra tur atlanır: {why}")
ok, wait, why = ag.check_turn("post", datetime.fromtimestamp(base + 11 * 60, TR))
check(ok is True, f"16. dk tur serbest: {why}")
ag._state()["log"].append([base + 11 * 60 - 10 * 60, "feed"])
ok, wait, why = ag.check_turn("post", datetime.fromtimestamp(base + 11 * 60, TR))
check(ok and wait >= 15 * 60 - 60, f"ısınmada son yayından 25 dk kuralı ertelenir (wait={wait})")
ag._state()["cooldown_until"] = base - 4 * 3600
ag._state()["log"] = []
ok, wait, why = ag.check_turn("post", datetime.fromtimestamp(base, TR))
check(ok and wait == 0, "3 saat sonra ısınma biter, tur serbest")
check(ag.warmup_until(base) == 0, "ısınma penceresi dışında")

# 3b) Isınmada aynı turda ikinci yayın engellenir (Post sonrası Story)
fresh()
ag._state()["cooldown_until"] = time.time() - 30 * 60
ag._state()["cooldown_warmup"] = True
install_ok_graph()
check(bot.publish_feed_post("http://x/i.jpg", CAP) is True, "ısınmada ilk yayın (Post) serbest")
n = len(calls)
SLEEPS.clear()
check(bot.publish_story("http://x/s.jpg") is False, "ısınmada aynı turda Story atlanır")
check(len(calls) == n, "Story için konteyner bile oluşturulmadı")
# saf uygulama limiti ısınma sayılmaz
fresh()
ag.record_block("app", "x", now=time.time() - 3700)
check(ag.warmup_until() == 0, "saf istek limiti soğumasında ısınma yok")

# 4) Hashtag <=5 ve CTA dönüşü
rng = random.Random(3)
fresh()
cap = "[SPOR] Başlık\n\nGövde\n\n@mansetotesispor\n#süperlig #futbol #galatasaray #fenerbahçe #beşiktaş #trabzonspor #spor"
out = ag.limit_hashtags(cap, rng=rng)
tags = re.findall(r"#\w+", out)
check(len(tags) <= 5, f"hashtag en çok 5: {tags}")
check(tags[:2] == ["#süperlig", "#futbol"], "baştaki konu etiketleri korunur")
sets = set()
for _ in range(10):
    sets.add(tuple(sorted(re.findall(r"#\w+", ag.limit_hashtags(cap, rng=rng)))))
check(len(sets) > 1, "etiket kümesi dönüşümlü")
pool = bot._all_cta_pool()
check(len(pool) >= 5, "CTA havuzu yeterli")
fresh()
prev = None
for i in range(30):
    c = ag.rotate_cta(f"Başlık {i}\n\n{pool[0]}\n\n@x", pool, rng=rng)
    line = [ln for ln in c.split("\n") if ln.strip() in {p.strip() for p in pool}][0]
    check(line != prev, f"art arda aynı CTA yok ({i})") if i < 3 else None
    assert line != prev, "art arda aynı CTA"
    prev = line
check(len(ag._state()["recent_ctas"]) <= ag.CTA_RECENT_KEEP, "son CTA'lar sınırlı tutulur")
fresh()
c1 = bot._guard_caption(CAP, "t")
check(len(re.findall(r"#\w+", c1)) <= 5, "_guard_caption hashtag<=5")
ag.note_caption(c1)
check(bot._guard_caption(CAP, "t") is None, "aynı gövde 24 saatte ikinci kez paylaşılmaz")
check(bot._guard_caption(CAP.replace("Deneme", "Başka"), "t") is not None, "farklı gövde serbest")

# 5) media_publish 2207051 sonrası yeniden deneme yok
fresh()
cnt = {"pub": 0}


def post_limit(url, *a, **k):
    if url.endswith("/media_publish"):
        cnt["pub"] += 1
        return Resp(403, {"error": {"message": "Application request limit reached", "code": 4, "error_subcode": 2207051}})
    return Resp(200, {"id": "c1"})


bot.requests.post = post_limit
bot.requests.get = lambda url, *a, **k: Resp(200, {"status_code": "FINISHED", "data": []})
try:
    bot.publish_feed_post("http://x/i.jpg", CAP.replace("Deneme", "Limit"))
    code = None
except SystemExit as e:
    code = e.code
check(cnt["pub"] == 1, f"media_publish 2207051 sonrası tek deneme (çağrı={cnt['pub']})")
check(code == 0 and ag.cooldown_message() != "", "tur atlandı ve soğuma başladı")

print("TÜM TESTLER GEÇTİ")
