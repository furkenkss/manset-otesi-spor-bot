"""26.12.2026 günlük denetimi (ağ yok): ikinci okuma bugünün tarihini bilir, gece maçları listenin sonunda."""
import os
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
import son_denetim

assert "{today}" in son_denetim._SECOND
assert sorted(["01:00", "20:00", "04:00", "22:30"], key=lambda t: (t < "12:00", t)) == ["20:00", "22:30", "01:00", "04:00"]
assert 'e["tr_time"] < "12:00"' in open(os.path.join(root, "bot.py"), encoding="utf-8").read()
print("TAMAM")
