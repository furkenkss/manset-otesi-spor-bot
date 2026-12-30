"""30.12.2026 denetimi: küme düşen kulüp etiketi; NBA listesi bütün maçlar bitmeden çıkmaz."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402

c = bot.classify_sport_category
assert c("Antalyaspor Başkanı kulübün 105 milyon euro borcu olduğunu açıkladı", "") == "1. LİG"
assert c("Antalyaspor'dan Galatasaray'a transfer olan oyuncu konuştu", "") != "1. LİG"
assert 'g["state"] in ("pre", "in") for g in games_yest' in Path(bot.__file__).read_text(encoding="utf-8")
print("OK")
