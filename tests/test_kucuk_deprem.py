"""4,0 altı deprem hiçbir yoldan paylaşılmaz; 4,0+ Türkiye depremi tek 1. kademe kaynakla hemen tetiklenir (29.12.2026)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import acil_tarama  # noqa: E402
import category_desks as cd  # noqa: E402
import son_denetim  # noqa: E402

SMALL = "Kayseri'de 3.5 büyüklüğünde deprem"
BIG = "Kayseri'de 4,2 büyüklüğünde deprem"


def test_esik():
    assert cd.is_small_quake(SMALL)
    assert cd.is_small_quake("Van'da 3,9'luk artçı deprem")
    assert cd.is_small_quake("Kayseri'de korkutan deprem", "Deprem 3.5 büyüklüğünde ölçüldü.")
    assert not cd.is_small_quake(BIG)
    assert not cd.is_small_quake("Van'da 5.7 büyüklüğünde deprem", "Ardından 3.1 büyüklüğünde artçı deprem oldu.")
    assert not cd.is_small_quake("Depremzedelere yeni konut müjdesi")
    assert cd.alert_quake_reason(BIG)
    assert not cd.alert_quake_reason(SMALL)
    assert not cd.alert_quake_reason("Japonya'da 4,8 büyüklüğünde deprem")


def test_tarayici():
    item = {"source": "AA", "tier": 1, "title": BIG, "summary": "", "pub_ts": 1000.0}
    assert acil_tarama.find_big_news([item], 1060.0, "haber")
    small = [dict(item, title=SMALL), dict(item, title=SMALL, source="TRT")]
    assert acil_tarama.find_big_news(small, 1060.0, "haber") is None


def test_son_kapi():
    son_denetim.current_article = {"title": SMALL}
    assert any("deprem" in i for i in son_denetim.rule_issues("story", [], ""))
    son_denetim.current_article = None
    assert any("deprem" in i for i in son_denetim.rule_issues("reel", [], f"[SON DAKİKA] {SMALL}"))
    assert not any("deprem" in i for i in son_denetim.rule_issues("reel", [], f"{BIG}\n\nAyrıntılar"))


if __name__ == "__main__":
    for f in (test_esik, test_tarayici, test_son_kapi):
        f()
        print("OK ", f.__name__)
