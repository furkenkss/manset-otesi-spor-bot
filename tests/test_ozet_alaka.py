"""Özet başka haberin metninden gelmesin (ağ yok). Çalıştır: python3 tests/test_ozet_alaka.py"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402

KONYA = "Konya'nın Karatay ilçesinde kısmi olarak çöken binanın enkazında arama kurtarma çalışmaları sürüyor."
LIG = "Trendyol Süper Lig'de 16. haftanın ardından puan durumu ve gelecek haftanın programı belli oldu."
DEVAM = "Ligde ikinci yarı ocak ayında oynanacak karşılaşmalarla başlayacak ve mayıs sonunda tamamlanacak."


class R:
    status_code = 200

    def __init__(self, text):
        self.text = text


def run(paras, rss="Trendyol Süper Lig'de görünüm", title="Trendyol Süper Lig'de görünüm"):
    page = f'<title>{title}</title>' + "".join(f"<p>{p}</p>" for p in paras)
    bot.requests.get = lambda *a, **k: R(page)
    return bot.enrich_summary_from_url("https://x/1", rss)


assert run([KONYA]) == "Trendyol Süper Lig'de görünüm", "başka haberin metni özet olmaz, RSS özeti kalır"
assert run([KONYA, LIG, DEVAM]) == f"{LIG} {DEVAM}", "haberin kendi metninden başlar"
assert run([LIG, DEVAM]) == f"{LIG} {DEVAM}", "normal haber değişmez"
assert run([KONYA], rss="", title="") == KONYA, "karşılaştıracak başlık yoksa eski davranış"
long = [LIG + " " + DEVAM] * 12
assert 900 <= len(run(long)) < 1200, "uzunluk sınırı korunur"
print("TÜM TESTLER GEÇTİ")
