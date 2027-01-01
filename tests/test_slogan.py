"""Slogan cümlesi ("Galatasaray işi bitirdi, anlaşma tamam!") yayınlanmaz (ağ yok)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("DRY_RUN", None)

import site_artigi as sa  # noqa: E402
import son_denetim as sd  # noqa: E402

SLOGAN = "Galatasaray işi bitirdi, anlaşma tamam!"
body = "Real Madrid, JJ Gabriel'i kadrosuna kattığını duyurdu."
assert sa.strip_site_header(f"{body} {SLOGAN} Oyuncu altyapıda forma giyecek.") == f"{body} Oyuncu altyapıda forma giyecek."
assert sa.slogans("Real Madrid'den transfer", f"{body} {SLOGAN}") == [SLOGAN]
assert sa.slogans("İŞİ BİTİRDİ! Dev anlaşma")
assert not sa.slogans("Anlaşma tamamlandı", "Trabzonspor üçüncü golle maçta işi bitirdi. Transfer için anlaşma tamamlandı!")

sd._ask = lambda *a, **k: None
for article in ({"title": "Real Madrid'den transfer", "summary": f"{body} Oyuncu 16 yaşında ve forvet oynuyor. {SLOGAN}"},
                {"title": "Galatasaray transferde işi bitirdi", "summary": body}):
    sd.begin()
    sd.current_article = article
    seen = []
    assert sd.gate("story", [], "", "@x", notify=lambda *a, **k: seen.append(a[1])) is None
    assert "slogan" in seen[0]
    fixed = sd.repair_article(article)
    assert fixed == article["title"].startswith("Real") and (not fixed or "bitirdi," not in article["summary"])
import shorts_denetim  # noqa: E402

assert any("slogan" in i for i in shorts_denetim.check_text({"title": "Galatasaray işi bitirdi", "key": "k"}, {}))
print("OK")
