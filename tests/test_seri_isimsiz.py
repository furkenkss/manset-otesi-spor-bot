"""Günlük seri maddesi kim olduğunu söylemeli (24.12.2026: "transferde dev çalım" 3. madde oldu). Ağ yok.
Çalıştır: python3 tests/test_seri_isimsiz.py"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import os
os.environ["GUNLUK_SERI"] = "1"  # akışta kapalı; kod yolu yine denenir
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gunluk_seri as gs  # noqa: E402
import isimsiz  # noqa: E402

BAD = "Galatasaray'dan transferde dev çalım. Fenerbahçe istiyordu Cimbom devreye girdi"
GOOD = "Galatasaray, Fenerbahçe'nin de istediği Alexander Sörloth için devreye girdi"
FULL = "Galatasaray, Atletico Madrid'de oynayan Alexander Sörloth'u istiyor. Fenerbahçe de Sörloth ile ilgileniyordu."
NOW = datetime(2026, 12, 24, 23, 43, tzinfo=timezone(timedelta(hours=3)))
ROWS = [(BAD, "Sarı-kırmızılılarda ara transfer dönemi öncesi temaslar hız kazandı."),
        ("Klay Thompson NBA'de 3 bin üçlük barajını aştı", "Miami karşılaşmayı kazanarak 20. galibiyetini aldı."),
        ("Kayserispor FIFA'dan ceza aldı", "Kulüp eski futbolcularına ödeme yapacak.")]
EXTRA = ("Trabzonspor, Richarlison ile 3 yıllık sözleşme imzaladı", "Brezilyalı golcü sağlık kontrolünden geçti.")


def gen(clarity):
    """Sahte Gemini: başlık denetimine `clarity`, seri metnine haberin kendi başlığını döndürür."""
    def _g(payload, timeout=0):
        text = payload["contents"][0]["parts"][0]["text"]
        if "HABERLER:" in text:
            rows = [r.split("BAŞLIK: ")[1].split(" | METİN:")[0] for r in text.split("HABERLER:\n")[1].split("\n")]
            out = [{"id": i, "etki": 3, "baslik": t, "vurgu": "", "detay": ""} for i, t in enumerate(rows)]
        else:
            out = clarity

        class R:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}
        return R(), "m"
    return _g


def episode(rows, generate):
    isimsiz.reset_state()
    data = {"today_items": [{"title": t, "sum": s, "d": "2026-12-24", "link": f"x{i}"} for i, (t, s) in enumerate(rows)]}
    return [it["head"] for it in gs.pick_episode("sport", data, NOW, generate=generate)]


isimsiz.apply.__defaults__ = (None, lambda link: FULL)  # haber sayfası yerine sabit metin
OPEN, CLOSED = {"anlasiliyor": False, "baslik": GOOD}, {"anlasiliyor": True, "baslik": ""}

# Ad haber sayfasında varsa başlık açılır; yoksa ya da Gemini yoksa madde girmez, sıradaki haber yerini alır
heads = episode(ROWS, gen(OPEN))
assert GOOD in heads and BAD not in heads, heads
for g in (gen(CLOSED), None):
    assert episode(ROWS, g) == [], g
    heads = episode(ROWS + [EXTRA], g)
    assert len(heads) == 3 and not any("çalım" in h for h in heads), heads

# Yazılan başlık adı saklıyorsa kabul edilmez (kalıba uymayan biçimiyle de)
isimsiz.reset_state()
item = {"t": BAD, "s": FULL}
for bad in (BAD, "Galatasaray, Fenerbahçe'nin istediği oyuncu için devreye girdi"):
    assert gs.validate_ai({"etki": 3, "baslik": bad}, item, "sport") is None, bad
assert gs.validate_ai({"etki": 3, "baslik": GOOD}, item, "sport")["head"] == GOOD
assert gs._rule_text(item, "sport") is None

print("TÜM TESTLER GEÇTİ")
