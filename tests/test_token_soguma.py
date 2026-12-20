"""Token değişimi ve turlar arası yayın aralığı testleri (ağ yok). Çalıştır: python tests/test_token_soguma.py"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
import account_guard as ag  # noqa: E402

TR = timezone(timedelta(hours=3))


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def fresh():
    ag.bind({}, None)


now_tr = datetime(2026, 12, 20, 15, 0, tzinfo=TR)
now = now_tr.timestamp()

# 1) Token değişince code 4 + 2207051 soğuması kalkmaz
fresh()
ag.note_token("eski-token", now=now)
h = ag.record_block(ag.classify_error('{"error":{"code":4,"error_subcode":2207051}}'), "post_publish", now=now)
check(h == 1, "2207051 ilk soğuma 1 saat")
check(ag.note_token("yeni-token", now=now + 60) is False, "token değişti: 2207051 soğuması kaldırılmadı")
check(ag._state()["cooldown_until"] > now + 60, "soğuma sürüyor")
check("hesap yayın kısıtı" in ag._state()["cooldown_reason"], "neden metni hesap yayın kısıtı")

# 2) Saf uygulama limiti (code 17) token değişince kalkar
fresh()
ag.note_token("a", now=now)
ag.record_block(ag.classify_error('{"error":{"code":17}}'), "post_publish", now=now)
check(ag.note_token("b", now=now + 60) is True, "saf uygulama limiti token değişince kalktı")

# 3) Turlar arası 8 dk aralık
def gate(minutes_ago, mode="story"):
    fresh()
    ag.record_publish("story", now=now - minutes_ago * 60)
    return ag.check_turn(mode, now_tr)

ok, wait, why = gate(5)
check(ok and 180 <= wait <= 180 + 60 + 1, f"5 dk önceki Story: tur ~3 dk ertelendi (wait={wait})")
ok, wait, why = gate(5, "reel")
check(ok and wait >= 180, "5 dk önceki Story: akış turu da ertelendi")
ok, wait, why = gate(9)
check(ok and wait == 0, "9 dk önceki Story: izinli")

# 4) Elle çalıştırma muaf (bot kapısı)
import importlib  # noqa: E402
bot = importlib.import_module("bot")
fresh()
ag.record_publish("story", now=time.time() - 120) if (time := __import__("time")) else None
bot.SKIP_JITTER, bot.DRY_RUN = True, False
ok, wait = bot.account_guard_gate("story", datetime.now(TR))
check(ok and wait == 0, "elle çalıştırma 2 dk aralıktan muaf")
print("Tüm testler geçti")
