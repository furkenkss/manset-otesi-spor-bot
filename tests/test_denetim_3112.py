"""31.12.2026 denetimi: site artığı, kesme işareti, takip satırı, özgün kart metni (ağ yok)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402
import site_artigi  # noqa: E402

assert site_artigi.clean_title("Fenerbahçe Tarfin - Nesibe Aydın Okulları: 64-65 (Maç sonucu-yazılı özet)") == "Fenerbahçe Tarfin - Nesibe Aydın Okulları: 64-65"
assert site_artigi.clean_title("TÜBİTAKtan yeni buluş") == "TÜBİTAK'tan yeni buluş"
assert site_artigi.clean_title("TÜBİTAK'tan yeni buluş") == "TÜBİTAK'tan yeni buluş"
assert site_artigi.clean_title("MEBde atama") == "MEB'de atama"
text = ("Ligin ikinci kısmında çok daha iyisini ortaya koymak istiyoruz.' sözlerini sarf etti. 'ÜST ÜSTE GALİBİYETLER ELDE "
        "ETMEMİZ GEREKİYOR' Sarı-lacivertli ekibin galibiyet serisine ihtiyacı olduğunu vurguladı.")
assert site_artigi.strip_site_header(text).startswith("Sarı-lacivertli"), site_artigi.strip_site_header(text)
ok = "Bakan 'Zam yok.' dedi. Açıklama Ankara'da yapıldı ve toplantı iki saat sürdü."
assert site_artigi.strip_site_header(ok) == ok

listed = "1. Birinci haber.\n\n2. İkinci haber.\n\n@hesap\n#spor"
out = bot.put_reel_follow_line(listed, "x")
assert out.startswith("1. Birinci haber.\n\n2. İkinci haber.\n\n") and out.endswith("@hesap\n#spor") and "takip et" in out, out

src = (Path(__file__).resolve().parent.parent / "original_content.py").read_text()
assert "Her gün bir" not in src and "@manset.otesi'yi" not in src
assert 'f"{head}. {body}" if ":" in head' in src

import gecenin_sonuclari as g  # noqa: E402

sec = [("EUROLEAGUE", [{"home": "Bayern Munich", "away": "Besiktas", "home_score": "72", "away_score": "74", "goals": [], "note": ""}])]
assert "Bayern Münih 72-74 Beşiktaş" in g.caption_lines(sec), g.caption_lines(sec)
assert g.hashtags(sec) == "#maçsonuçları #euroleague"
print("OK")
