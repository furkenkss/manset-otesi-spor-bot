"""1.01.2027 denetimi: kendi "Günün özeti" Story'miz ve numaralı derlemeler engellenmez (ağ yok)."""
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("DRY_RUN", None)

import son_denetim as sd  # noqa: E402

prompts = []


def fake(payload, **k):
    prompts.append(payload["contents"][0]["parts"][0]["text"])
    return None, ""


sd.generate_content = fake
sd.NO_SECOND_HOURS = ()
sd.bas_denetci.lessons = lambda: ""
sd.bind({sd.STATE_KEY: {"yayinlar": [{"gun": sd._today(), "grup": "akis", "baslik": "Yurtseven transferi"}]}})

sd._second_opinion("reel", "@x", "1. Courtois 3 hafta yok.\n\n2. Yurtseven imzaladı.", [], "")
assert "Yurtseven transferi" not in prompts[-1], "derleme tekrar sayılmamalı"
sd._second_opinion("reel", "@x", "Yurtseven imzaladı", [], "")
assert "Yurtseven transferi" in prompts[-1]

src = (Path(__file__).resolve().parent.parent / "son_denetim.py").read_text()
assert 'if (current_article or {}).get("link"):\n        import isimsiz' in src


def rules_for(article):
    sd.begin()
    sd.current_article = article
    seen = []
    sd._ask = lambda *a, **k: None
    sd.gate("story", [], "", "@x", notify=lambda *a, **k: seen.append(a[1]))
    return " ".join(seen)


assert "haber değil" not in rules_for({"title": "Günün özeti", "summary": "a | b"})
assert "haber değil" in rules_for({"title": "Günün özeti", "summary": "", "link": "https://x/haber"})

import bot  # noqa: E402
import site_artigi  # noqa: E402

assert bot.split_turkish_sentences("Şüpheli Mahsun E. yakalanarak tutuklandı.") == ["Şüpheli Mahsun E. yakalanarak tutuklandı."]
assert site_artigi.clean_title("Kapıya geldi: ’Seni takip ediyoruz’ notu") == "Kapıya geldi: 'Seni takip ediyoruz’ notu"
assert site_artigi.clean_title("Ankara’da kar") == "Ankara’da kar"
body = "Real Madrid, JJ Gabriel'i kadrosuna kattığını duyurdu ve oyuncu altyapıda forma giyecek."
assert site_artigi.strip_site_header(body + " Galatasaray işi bitirdi, anlaşma tamam!") == body
print("OK")
assert bot.classify_sport_category("İddia: Hadj Moussa'da 5 milyon euronun üzerinde indirime gidildi",
                                   "Beşiktaş anlaşmaya vardı. Oyuncu milli takımda da oynuyor.") == "TRANSFER"
assert bot.classify_sport_category("Yurtseven 2029'a kadar PAOK'ta", "Milli basketbolcu NBA G Ligi'nde oynamıştı.") != "NBA"
print("OK spor")
