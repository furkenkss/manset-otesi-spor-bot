# -*- coding: utf-8 -*-
"""Hesap denetimi düzeltmeleri (24.12.2026). Çalıştır: python3 tests/test_denetim_listesi.py"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import isimsiz  # noqa: E402

fails = 0


def check(name, cond):
    global fails
    fails += 0 if cond else 1
    print(("OK   " if cond else "HATA ") + name)


art = {"title": "Olise rekor bonservisle Real Madrid'e"}
isimsiz._mark_claim(art)
check("söylenti başlığı işaretlenir", art["title"].startswith("İddia: "))
art = {"title": "Trabzonspor, Richarlison'u resmen açıkladı"}
isimsiz._mark_claim(art)
check("resmi açıklama işaretlenmez", not art["title"].startswith("İddia"))
check("bülten başlığı elenir", isimsiz.is_digest("24 Aralık 2026 tarihinde ekonomide öne çıkan gelişmeler"))

import original_content  # noqa: E402,F401

root = Path(__file__).resolve().parent.parent
banned = ("arkadaşına gönder", "birine gönder", "numarasını yaz", "numarasını yorumlara", "arkadaşını etiketle",
          "tahminini yorumlara")
for name in ("original_content.py", "weekly_quiz.py", "match_day_card.py"):
    if (root / name).exists():
        text = (root / name).read_text(encoding="utf-8").lower()
        check(f"{name}: etkileşim yemi yok", not any(b in text for b in banned))

import takim_logo  # noqa: E402

takim_logo.get = lambda name, sport="futbol": None if "Eskişehir" in name else object()
pair = takim_logo.pair("Beşiktaş", "Eskişehirspor")
check("tek eksik logo baş harfle tamamlanır", pair is not None and pair[1] is not None)
takim_logo.get = lambda name, sport="futbol": None
check("iki logo da yoksa logosuz", takim_logo.pair("A", "B") is None)
print("HATA SAYISI:", fails)
sys.exit(1 if fails else 0)
