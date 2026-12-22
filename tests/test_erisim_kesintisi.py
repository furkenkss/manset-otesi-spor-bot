"""Hesap erişimi kesintisi (code 100 / subcode 33) testleri, ağ yok. Çalıştır: python3 tests/test_erisim_kesintisi.py"""
import json, os, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot, account_guard as ag  # noqa: E402

bot.IG_USER_ID, bot.IG_ACCESS_TOKEN, bot.DRY_RUN = "17841400000", "tok", False


def govde(nesne):
    return json.dumps({"error": {"message": f"Unsupported post request. Object with ID '{nesne}' does not exist, cannot be loaded "
                                            "due to missing permissions, or does not support this operation.",
                                 "code": 100, "type": "GraphMethodException", "error_subcode": 33}})


HESAP, MEDYA = govde("17841400000"), govde("998877")
BASKA_100 = json.dumps({"error": {"message": "Invalid parameter", "code": 100, "error_subcode": 2207001}})


class R:
    def __init__(self, status, text):
        self.status_code, self.text = status, text

    def json(self):
        return json.loads(self.text)


class Istek:
    """Sahte requests: yalnız get, verilen yanıtı döner ve çağrıları sayar."""
    def __init__(self, yanit):
        self.yanit, self.n = yanit, 0

    def get(self, *a, **k):
        self.n += 1
        return self.yanit


def check(c, m):
    assert c, m
    print("OK ", m)


sent = []
bot.send_ops_notification = lambda *a, **k: sent.append(a)
bot.write_step_summary = lambda *a, **k: None


def hit(text, step="reel_create", status=400):
    try:
        bot.ig_check_response(R(status, text), step)
    except SystemExit as e:
        return e.code
    return "no-exit"


def sifirla():
    ag.bind({}, None)
    sent.clear()


OGLEN = datetime(2026, 12, 22, 13, 0, tzinfo=ag.TR_TZ)

sifirla()
check(hit(HESAP) == 0, "hesap 100/33: SystemExit(0), kırmızı hata yok")
check(ag.access_lost() and ag.cooldown_message() == "", "kesinti yazıldı, soğuma başlamadı")
check(len(sent) == 1 and "code 100/33" in sent[0][1], "Telegram uyarısı gitti")
check(not ag.nonessential_api_allowed(), "yayın dışı Graph çağrıları da durur")
check(hit(HESAP, "story_create") == 0 and len(sent) == 1, "kesinti sürerken ikinci uyarı yok")

bot.SKIP_JITTER = False
bot.requests = Istek(R(400, HESAP))
check(bot.account_guard_gate("reel", OGLEN) == (False, 0) and bot.requests.n == 0, "saat dolmadan yoklamasız atlanır")

for elle in (True, False):
    bot.SKIP_JITTER = elle
    ag._state()["access_lost"]["probed_at"] = 0
    bot.requests = Istek(R(400, HESAP))
    check(bot.account_guard_gate("reel", OGLEN) == (False, 0) and bot.requests.n == 1, f"erişim yokken tur tek yoklamayla atlanır (elle={elle})")

bot.SKIP_JITTER = True
bot.requests = Istek(R(200, json.dumps({"data": [{"quota_usage": 3}]})))
check(bot.account_guard_gate("reel", OGLEN)[0] is True and not ag.access_lost(), "erişim dönünce tur sürer")
check("geri geldi" in sent[-1][0], "geri geldi bildirimi")
check(bot.account_guard_gate("reel", OGLEN)[0] is True and bot.requests.n == 1, "erişim varken fazladan yoklama yok")
check(hit(HESAP) == 0 and len(sent) == 3, "yeni kesinti yeniden bildirilir")

sifirla()
bot.SKIP_JITTER = False
bot.requests = Istek(R(400, HESAP))
check(bot.account_guard_gate("reel", OGLEN) == (False, 0) and len(sent) == 1, "tur başı kota sorgusunda da yakalanır")

sifirla()
check(hit(MEDYA, "status_check") == 0 and not ag.access_lost() and len(sent) == 1, "medya 100/33: yalnız bu tur atlanır")
check(hit(HESAP, status=200) == 0 and ag.access_lost(), "200 gövdesindeki hata da yakalanır")

sifirla()
GECERSIZ = json.dumps({"error": {"message": "Error validating access token", "code": 190, "error_subcode": 459}})
ag.note_token("eski")
check(hit(GECERSIZ) == 0 and ag.access_lost() and len(sent) == 1, "code 190: kırmızı hata yok, kesinti yazıldı")
check(not ag.access_probe_due(), "hemen yeniden yoklanmaz")
ag.note_token("yeni")
check(ag.access_probe_due(), "token değişince hemen yoklanır")

sifirla()
check(hit(BASKA_100) == 1 and not ag.access_lost(), "diğer code 100 hataları kırmızı kalır")
print("TAMAM")
