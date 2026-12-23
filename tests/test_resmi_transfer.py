"""RESMİ TRANSFER etiketi ve isim saklayan başlık (Nübel röportajı, 22.12.2026). Çalıştır: python3 tests/test_resmi_transfer.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot  # noqa: E402
import spor_metin as sm  # noqa: E402

NUBEL = "Nübel'den Süper Lig itirafı. \"Başka bir seviyede\" diyerek 3 isim verdi, biri ezeli rakipten"
NUBEL_SUM = ("Resmi Beşiktaş'ın sezon başında kadrosuna kattığı Alman kaleci Alexander Nübel, RTL Sport'a çok özel açıklamalarda "
             "bulundu. Transfer döneminde sözleşme imzaladı.")
CASES = [
    # (başlık, özet, resmi transfer mi)
    (NUBEL, NUBEL_SUM, False),
    ("Richarlison imzayı attı: İşte Trabzonspor'un yeni transferinin sözleşme süresi ve maliyeti...", "Trabzonspor transferi bitirdi.", True),
    ("Beşiktaş, Reggie Perry'yi kadrosuna kattı", "Pivot ile sözleşme imzalandığı açıklandı.", True),
    ("Fenerbahçe yeni transferini KAP'a bildirdi", "Sözleşme 3 yıllık.", True),
    ("Galatasaray, Yusuf Demir transferini resmen açıkladı", "Kulüp resmi açıklama yaptı.", True),
    ("Trabzonspor'a imza attı", "3 yıllık sözleşme.", True),
    ("Osimhen galibiyete imza attı", "Geçen yıl kadrosuna kattığı yıldızın transferi konuşuldu, sözleşme uzadı.", False),
    ("Icardi rekora imza attı", "Transfer döneminde sözleşme imzaladı.", False),
    ("Galatasaray, Barış Alper'in sözleşmesini uzattı", "Yeni sözleşme imzaladı, resmi açıklama geldi.", False),
    ("Beşiktaş kaleciyi kadrosuna kattı mı?", "Transfer iddiası.", False),
    ("Fenerbahçe derbide Beşiktaş'ı yendi", "Bu sezon kadrosuna kattığı golcü attı. Sözleşme.", False),
]
for title, summary, want in CASES:
    art = {"title": title, "summary": summary, "tier": 1}
    assert bot.detect_official_transfer(art) is want, title
    assert (bot.classify_sport_category(title, summary) == "RESMİ TRANSFER") is want, title
assert bot.classify_sport_category(NUBEL, NUBEL_SUM) == "SÜPER LİG"
assert not bot.detect_official_transfer({"title": CASES[2][0], "summary": CASES[2][1], "tier": 2})

# İsim saklayan başlık: Gemini isimleri metinden yazar; yazamazsa merak uyandıran kısım atılır
BODY = "Alexander Nübel, 'Osimhen, Sane ve Orkun başka bir seviyede' dedi."


class R:
    status_code = 200

    def __init__(self, t):
        self.t = t

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.t}]}}]}


def gen(text):
    sm.reset_state()
    return lambda payload, timeout=8: (R(text), "m")


good = "Nübel'den Süper Lig itirafı: 3 isim için \"Başka bir seviyede\" dedi: Osimhen, Sane, Orkun"
assert sm.resolve_closed(NUBEL, BODY, gen(good)) == (good, "gemini")
SHORT = "Nübel'den Süper Lig itirafı: \"Başka bir seviyede\""
for bad in ("YOK", good.replace("Orkun", "Icardi")):   # metinde olmayan isim reddedilir
    assert sm.resolve_closed(NUBEL, BODY, gen(bad)) == (SHORT, "kısaltma"), sm.resolve_closed(NUBEL, BODY, gen(bad))
assert not sm.has_closed("Nübel 3 isim verdi: Osimhen, Sane, Orkun")
print("TÜM TESTLER GEÇTİ")
