"""29.12.2026 denetimi: uydurma skor, deprem büyüklüğü, X sınırı, yapay zekâ notu."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402
import isimsiz  # noqa: E402
import x_paylasim as x  # noqa: E402

assert x.weight("(coverr.co)") == 25
assert x.weight("Dolar 51.66 TL oldu. Sonra") == len("Dolar 51.66 TL oldu. Sonra")
assert x._sentences("Uzman Prof. Dr. Aziz Çelik açıkladı. Sonra.") == ["Uzman Prof. Dr. Aziz Çelik açıkladı.", "Sonra."]
assert isimsiz._FILLER_RE.search("Maliyetine ilişkin herhangi bir bilgi metinde yer almıyor.")
assert not isimsiz._FILLER_RE.search("Madde kanun metninde yer almıyor.")


class _R:
    status_code = 200

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": "Rockets 107-126 Thunder maçında Alperen Şengün 36 sayı attı."}]}}]}


import os  # noqa: E402
os.environ["GEMINI_API_KEY"] = "test"
bot.generate_content = lambda *a, **k: (_R(), "m")
kart = bot.build_direct_card_summary("Rockets Thunder'a yenildi", "Alperen Şengün 36 sayı attı ama Rockets maçı kaybetti.")
assert "107" not in kart and "36" in kart, kart

assert bot.classify_sport_category("Kayserispor'da Ömer Erdoğan imzayı attı", "Trendyol 1. Lig ekibi Kayserispor, Ömer Erdoğan ile anlaştı.") == "1. LİG"
print("OK")
