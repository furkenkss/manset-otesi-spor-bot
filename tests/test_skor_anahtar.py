"""Skor/maç günü anahtarı yazım farkına dayanıklı mı. Çalıştır: python3 tests/test_skor_anahtar.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tr_names  # noqa: E402

n = tr_names.norm_key


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


check(n("2026-12-20|tur.1|Genclerbirli|Çorum FK") == n("2026-12-20|tur.1|Gençlerbirliği|Çorum FK"), "Genclerbirli = Gençlerbirliği")
check(n("2026-12-20|tur.1|Beşiktaş|Çaykur Rizespor") == n("2026-12-20|tur.1|Besiktas|Caykur Rizespor"), "Beşiktaş = Besiktas")
check(n("2026-12-20|tur.1|Beşiktaş|Çaykur Rizespor") != n("2026-12-20|tur.1|Beşiktaş|Göztepe"), "farklı maç ayrı")
check(n("2026-12-20|tur.1|Beşiktaş|Göztepe") != n("2026-12-21|tur.1|Beşiktaş|Göztepe"), "farklı gün ayrı")
