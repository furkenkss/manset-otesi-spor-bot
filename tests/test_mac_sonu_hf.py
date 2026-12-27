"""HyperFrames maç sonu sahnesinin verisi ve eski sahneye dönüş (ağ, Node, tarayıcı yok).
Çalıştır: python3 tests/test_mac_sonu_hf.py"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

import mac_sonu_hf as h


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


BRAND = {"label": "MANŞET ÖTESİ SPOR", "handle": "@mansetotesispor", "accent": (220, 38, 38)}


def goal(minute, side, player="A", **kw):
    return dict(minute=minute, side=side, player=player, **kw)


d = h.build_data("Fenerbahçe", "Trabzonspor", 2, 1, "Süper Lig",
                 [goal("46'", "home"), goal("10'", "away", "B"), goal("90+4'", "home")], BRAND,
                 stats=[("Şut", "14", "12")], verdict="FENERBAHÇE KAZANDI")
check([g["minute"] for g in d["goals"]] == ["10'", "46'", "90+4'"], "goller dakika sırasında")
check(d["goals"][-1]["score"] == [2, 1] and d["win"] == 0 and d["track"], "koşan skor, kazanan, çizgi")
check(d["span"] == 90 and d["tStats"] < d["duration"], "uzatma dakikası 90 sayılır; istatistik sonda")
d = h.build_data("Trabzonspor", "Samsunspor", 1, 1, "Süper Kupa", [goal("5'", "home")], BRAND,
                 details=[("İlk yarı", "1-0"), ("Penaltılar", "4-3")], verdict="TRABZONSPOR PENALTILARLA KAZANDI")
check(d["goals"] == [] and d["win"] == 0 and d["tStats"] == 0.3, "skoru tutmayan goller gösterilmez; penaltı kazananı")
d = h.build_data("Kasımpaşa", "Fenerbahçe", 0, 0, "Süper Lig", [], BRAND, verdict="BERABERE")
check(d["win"] == -1 and d["conf"] == [] and d["tStats"] is None, "beraberlikte konfeti yok")
d = h.build_data("Galatasaray", "Rizespor", 6, 0, "Süper Lig", [goal(f"{m}'", "home") for m in (1, 2, 3, 4, 5, 6)], BRAND)
check(not d["track"] and d["goals"][2]["sub"] == "HAT-TRICK", "çok golde çizgi yok, hat-trick yazılır")

# Kurulu değilse ya da çizim patlarsa eski sahneye aynı parametrelerle dönülür
called = {}
h.old.render = lambda out, *a, **k: called.update(k, out=out)
h._render = lambda *a: (_ for _ in ()).throw(RuntimeError("node yok"))
h.render("a.mp4", home="A", away="B", home_score=0, away_score=0, competition="x", goals=[], brand=BRAND,
         duration=8.0, final_frame="a.jpg")
check(str(called["out"]) == "a.mp4" and called["duration"] == 8.0 and called["final_frame"] == "a.jpg",
      "hata olursa eski sahne")
print("Tüm HyperFrames maç sonu testleri geçti.")
