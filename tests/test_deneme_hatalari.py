"""23.12.2026 deneme turunda bulunan hatalar (ağ yok). Çalıştır: python3 tests/test_deneme_hatalari.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import site_artigi  # noqa: E402


def art(title, summary, category="SÜPER LİG"):
    return dict(title=title, summary=summary, category=category, tier=1, lang="tr", corroborations=3,
                trusted_corroborations=2, source="X")


# Haber metnindeki sıradan ifade ("ilk 11'de başlayan", "öne sürüldü") büyük haberi elemez
assert bot.verify_sports_relevance(art("Fenerbahçe'de korkutan sakatlık: Hastaneye kaldırıldı",
    "Fenerbahçe maçında ilk 11'de başlayan Kojo Oppong sakatlandı. Transfer iddiası öne sürüldü. Futbolcu hastaneye götürüldü."))
assert not bot.verify_sports_relevance(art("Fenerbahçe'de ilk 11 belli oldu mu", "Fenerbahçe maçında teknik direktör kadroyu açıklayacak."))
a = art("Türk Telekom 3 sayıyla mağlup oldu", "Türk Telekom, Siauliai Basketbol karşısında 87-84 mağlup oldu.", "FUTBOL")
bot.verify_sports_relevance(a)
assert a["category"] == "BASKETBOL", a["category"]
t = 'Jankat Yılmaz: "Bütün kupalara talibiz"'
body = ('Galatasaray kalecisi Jankat Yılmaz maç sonu basın mensuplarına uzun uzun konuştu ve galibiyetten memnun olduğunu söyledi. "Hem rakip takımı hem de kendi takım arkadaşlarımı tebrik ederim. '
        'Bizim için güzel bir maç oldu, bol gollü oldu. Tebrik ederim herkesi." Jankat Yılmaz: "Bütün kupalara talibiz. Çünkü')
assert site_artigi.strip_site_header(body, t).endswith('herkesi."')
print("OK")
