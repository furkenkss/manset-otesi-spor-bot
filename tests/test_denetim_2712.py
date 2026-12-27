"""27.12.2026 günlük denetimi (ağ yok): zirve yarışı geçişi hata sayılmaz."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import son_denetim

assert "Zirve yarışı animasyonunda" in son_denetim._PROMPT
print("TAMAM")
