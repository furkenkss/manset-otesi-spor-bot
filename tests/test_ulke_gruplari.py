"""Maç listelerinde ülke başlıkları testleri (ağ yok). Çalıştır: python3 tests/test_ulke_gruplari.py"""
import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402

ROWS = ["23:00 | Inter-Lazio (İtalya Süper Kupası)", "20:30 | Fenerbahçe-Erzincanspor (Türkiye Kupası)",
        "14:30 | Konyaspor-Ümraniyespor (Türkiye Kupası)", "18:00 | Everton-Man. City (PL • beIN Sports 1)", "9:30 | A Takımı-B Takımı (Bilinmeyen)"]


def test_grouping():
    g = bot.group_rows_by_country(ROWS)
    assert [h for h, _ in g] == ["TÜRKİYE", "İNGİLTERE", "İTALYA", "DİĞER MAÇLAR"], g
    assert [r[:5] for r in g[0][1]] == ["14:30", "20:30"]
    days = bot.group_rows_by_country(["Paz 20:00 | A-B (PL)", "Cmt 21:00 | C-D (Süper Lig)", "Paz 14:00 | E-F (Süper Lig)"])
    assert [h for h, _ in days] == ["CUMARTESİ • TÜRKİYE", "PAZAR • TÜRKİYE", "PAZAR • İNGİLTERE"], days
    cap = bot.country_caption(ROWS)
    assert cap.startswith("TÜRKİYE\n14:30") and "\n\nİTALYA\n23:00" in cap


def test_every_league_has_country():
    for lbl in list(bot.MACKOLIK_COMPETITIONS.values()) + [x[1] for x in bot.FIXTURE_COMPETITIONS] + bot._FIXTURE_ORDER:
        assert bot.league_country(lbl) != bot.OTHER_COUNTRY, lbl


def test_carousel_pages_by_country():
    mk = lambda lbl, times, big=1: [(big, t, f"{t} | Ev-Dep ({lbl})") for t in times]
    groups = {"Süper Lig": mk("Süper Lig", ["20:00", "17:00"], 0), "1. Lig": mk("1. Lig", ["19:00", "13:30"]),
              "PL": mk("PL", ["18:30", "15:00"]), "FA Cup": mk("FA Cup", ["16:00"]), "Serie A": mk("Serie A", ["22:45", "20:00"])}
    hl, pages = bot.plan_fixture_carousel(groups)
    assert [p[0] for p in pages] == ["TÜRKİYE", "İNGİLTERE", "İTALYA"]
    assert [r[:5] for r in pages[0][2]] == ["13:30", "17:00", "19:00", "20:00"]
    assert [r[:5] for r in pages[1][2]] == ["15:00", "16:00", "18:30"]
    assert len(hl) == 8 and bot.plan_fixture_carousel({"PL": mk("PL", ["18:30"])})[1] == []


def test_cards_draw():
    tmp = Path(tempfile.mkdtemp())
    rows = [f"2{i}:00 | Ev-Dep ({l})" for i, l in enumerate(["PL", "La Liga", "Serie A", "Bundesliga"])] + \
           [f"1{i}:00 | Ev-Dep ({l})" for i, l in enumerate(["Süper Lig", "Şamp. Ligi", "Ligue 1", "EuroLeague"])]
    for story in (False, True):
        bot.build_table_card_image("F", "T", "S", rows, "", "22.12.2026", tmp / "a.jpg", is_story=story, by_country=True)
    assert (tmp / "a.jpg").stat().st_size > 10000
    assert [x["group"] for x in bot._fixture_rows_to_dicts(rows[:2])] == ["İNGİLTERE", "İSPANYA"]


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            print("OK", k)
