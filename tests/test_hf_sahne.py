# -*- coding: utf-8 -*-
"""HyperFrames fikstür ve quiz sahnesi: sayfalama, kanca, eski sahneye dönüş."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import data_reels as dr  # noqa: E402
import hf_sahne  # noqa: E402
import takim_logo  # noqa: E402

takim_logo.get = lambda *a, **k: None  # testte ağ yok
B = {"label": "MANŞET ÖTESİ SPOR", "handle": "@x", "accent": (234, 179, 8)}


def rows(n, home="Konyaspor"):
    return [{"time": "20:00", "home": home, "away": f"Takım {i}", "tv": "", "group": "TÜRKİYE"} for i in range(n)]


def data(r):
    return hf_sahne.fixture_data(r, "GÜNÜN FİKSTÜRÜ", "", "27.12.2026", "Saatler TSİ", B,
                                 hf_sahne.fixture_duration(len(r)))[0]


# çok maçta sayfa eklenir, hiçbir maç kesilmez, yerleşim güvenli alanda kalır
for n, pages in ((1, 1), (6, 1), (7, 2), (16, 3), (30, 5)):
    d = data(rows(n))
    assert len(d["pages"]) == pages and sum(map(len, d["pages"])) == n, (n, d["pages"])
    assert all(r["y"] + r["h"] <= 1385 for p in d["pages"] for r in p)
    assert d["hookSec"] + pages * d["pageSec"] <= d["duration"]
assert data(rows(7))["pages"][1][0]["group"] == "TÜRKİYE"
assert hf_sahne.fixture_duration(3) == 15.0 and hf_sahne.fixture_duration(30) > 25

# kanca: büyük takım adıyla, yoksa genel soru
assert data(rows(2, "Galatasaray"))["hook"]["line"] == "Galatasaray"
assert data(rows(2))["hook"]["line"] == "Günün maçları"


# çizilemezse: 8 maça kadar eski sahne, fazlasında video yok (çağıran sayfalı karta döner)
def boom(*a, **k):
    raise RuntimeError("yok")


hf_sahne._render = boom
called = []
dr.render_fixture_reel = lambda *a, **k: called.append(a) or "eski"
args = ("GÜNÜN FİKSTÜRÜ", "", "27.12.2026", "Saatler TSİ", B)
assert hf_sahne.render_fixture("a.mp4", rows(3), *args) == "eski" and called
try:
    hf_sahne.render_fixture("a.mp4", rows(9), *args)
    raise AssertionError("9 maç kesilerek çizilmemeli")
except RuntimeError:
    pass
print("test_hf_sahne OK")
