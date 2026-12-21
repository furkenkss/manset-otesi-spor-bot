"""API erişim engeli (code 200 / 5258005) testleri, ağ yok. Çalıştır: python3 tests/test_api_engeli.py"""
import json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot, account_guard as ag  # noqa: E402

BODY = json.dumps({"error": {"message": "API access blocked.", "code": 200, "type": "OAuthException", "error_subcode": 5258005}})
LIMIT = json.dumps({"error": {"message": "Application request limit reached", "code": 4, "error_subcode": 2207051}})


class R:
    def __init__(self, status, text):
        self.status_code, self.text = status, text

    def json(self):
        return json.loads(self.text)


def check(c, m):
    assert c, m
    print("OK ", m)


sent = []
bot.send_ops_notification = lambda *a, **k: sent.append(a)


def hit(text, step="story_create"):
    try:
        bot.ig_check_response(R(400, text), step)
    except SystemExit as e:
        return e.code
    return "no-exit"


ag.bind({}, None)
check(ag.classify_error(BODY) == "api_blocked", "sınıflandırma api_blocked")
check(ag.classify_error(LIMIT) == "app_block", "2207051 değişmedi")
t0 = time.time()
check(hit(BODY) == 0, "story_create: SystemExit(0)")
st = ag._state()
check(abs(st["cooldown_until"] - (t0 + 24 * 3600)) < 60, "soğuma ~24 saat")
check(ag.API_BLOCKED_REASON == st["cooldown_reason"], "neden metni")
check(len(sent) == 1 and "code 200 / 5258005" in sent[0][1], "ilk bildirim gitti")
check(hit(BODY, "reel_create") == 0, "reel_create: SystemExit(0)")
check(len(sent) == 1, "24 saatte ikinci bildirim yok")
check(ag.cooldown_message() != "", "soğuma mesajı (elle çalıştırma da uyar)")
st["cooldown_until"] = 0  # tekrar vuruşta 24 saatten uzamaz
ag.record_block("api_blocked", "x"); ag.record_block("api_blocked", "x")
check(st["cooldown_until"] < time.time() + 24 * 3600 + 60, "24 saatten fazla uzamaz")

# JSON gövdeli 200 yanıtı
ag.bind({}, None); sent.clear()
try:
    bot.ig_check_response(R(200, json.dumps({"error": {"code": 200, "error_subcode": 5258005}})), "reel_create")
    code = "no-exit"
except SystemExit as e:
    code = e.code
check(code == 0, "payload hatasında da exit 0")

# token değişimi kaldırır
ag.bind({}, None)
ag.note_token("eski")
hit(BODY)
check(ag.cooldown_message() != "", "soğuma var")
check(ag.note_token("yeni") is True and ag.cooldown_message() == "", "token değişince api_blocked kalktı")

# 2207051 token değişince kalkmaz
ag.bind({}, None)
ag.note_token("a")
ag.record_block(ag.classify_error(LIMIT), "post_publish")
check(ag.note_token("b") is False and ag.cooldown_message() != "", "2207051 token ile kalkmaz")
print("TAMAM")
