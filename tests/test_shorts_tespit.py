"""Tespit cümlesi ve YouTube açıklama son satırı (shorts_tespit.py)."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import shorts_denetim
import shorts_generator
import shorts_oyun as o
import shorts_tespit as t
import tiktok_telegram

NOW = datetime(2026, 12, 24, 12, 0)


def career(*lands):
    return {"type": "career", "stops": [["2000", "K", x] for x in lands]}


def test_kariyer():
    assert t.sentence("game", career("İtalya", "İtalya", "İspanya", "Fransa"), NOW) == \
        "Yoldaki 4 durak 3 ülkede; en sık İtalya (2 durak)."
    assert "her biri ayrı" in t.sentence("game", career("A", "B", "C", "D"), NOW)
    assert "tek ülkede: İtalya" in t.sentence("game", career(*["İtalya"] * 4), NOW)
    assert "2 farklı ülkeye" in t.sentence("game", career("A", "A", "B", "B"), NOW)
    for c in o.load_careers():
        item = {**c, "type": "career"}
        s = t.sentence("game", item, NOW)
        assert s and c["name"] not in s and o._font(28, "Bold").getlength(s) <= 940, s


def test_quiz_cevabi_vermez():
    q = {"question": "2000 finalinde kim kazandı?", "options": ["Arsenal", "B", "C", "D"], "correct_index": 0}
    s = t.sentence("quiz", q, NOW)
    assert s == "Sorudaki 2000 yılından bu yana 26 yıl geçti." and "Arsenal" not in s
    assert not t.sentence("quiz", {**q, "options": ["2002", "B", "C", "D"]}, NOW)  # cevap sayı
    assert not t.sentence("quiz", {**q, "question": "1999-2000 sezonunda kim?"}, NOW)
    assert not t.sentence("quiz", {**q, "question": "Kim kazandı?"}, NOW)


def test_diger_turler():
    cmp_item = {"left": "A", "right": "B", "stats": [("Atılan gol", 30, 20), ("Yenilen gol", 10, 12)]}
    assert t.sentence("comparison", cmp_item, NOW) == "A gol averajında 12 gol önde."
    match = {"hook": "A - B", "bullets": ["A 1. (40 puan), B 3. (35 puan)"], "form": ["", ""]}
    assert t.sentence("match", match, NOW) == "İki takım arasında 5 puan fark var."
    form = {"hook": "A - B", "bullets": [], "form": ["G G M B G", "M M G B G"]}
    assert t.sentence("match", form, NOW) == "Son 5 maçta galibiyet: A 3, B 2."
    assert not t.sentence("match", {**form, "form": ["G G G", ""]}, NOW)
    assert t.sentence("history", {"yil": 2000, "badge": "TARİHTE BU HAFTA"}, NOW) == "2000 yılından bu yana 26 yıl geçti."
    assert not t.sentence("history", {}, NOW)
    assert not t.sentence("news", {"title": "x"}, NOW)
    assert t.sentence("game", {"type": "logoquiz", "teams": ["Galatasaray", "Milan", "Ajax", "Göztepe"]}, NOW) == \
        "Bu dört armanın 2 tanesi Türk kulübüne ait."
    assert not t.sentence("game", {"type": "logoquiz", "teams": ["Milan", "Ajax", "Roma", "Porto"]}, NOW)
    race = {"type": "race", "rounds": 1, "teams": {"a": {"rows": [(0,), (3,)]}, "b": {"rows": [(0,), (1,)]}}}
    assert t.sentence("game", race, NOW) == "1 maçın sonunda ilk iki sıra arasında 2 puan var."
    sim = t.sentence("game", {"type": "sim", "seed": "sim:2026-12-24:a-b"}, NOW)
    assert "gol var" in sim and "kazan" not in sim


def test_mac_sonu():
    g = lambda *rows: [{"minute": m, "side": s} for m, s in rows]
    assert t.match_end("A", "B", 2, 1, g(("5'", "away"), ("50'", "home"), ("70'", "home"))) == "A geriye düştüğü maçı kazandı."
    assert t.match_end("A", "B", 1, 0, g(("90'+3'", "home"))) == "Galibiyet golü 90+3. dakikada geldi."
    assert t.match_end("A", "B", 1, 1, g(("10'", "home"), ("80'", "away"))) == "B geriden gelip beraberliği yakaladı."
    assert t.match_end("A", "B", 2, 0, g(("50'", "home"), ("60'", "home"))) == "Gollerin tamamı ikinci yarıda geldi."
    assert t.match_end("A", "B", 2, 0, g(("45'+2'", "home"), ("60'", "home"))) == "İlk gol 45+2. dakikada geldi."
    assert not t.match_end("A", "B", 2, 0, g(("5'", "home")))  # eksik gol
    assert not t.match_end("A", "B", 0, 0, [])
    assert not t.match_end("A", "B", None, 0, [])


def test_aciklama_ve_denetim():
    assert t.with_footer("x") == f"x\n\n{t.FOOTER}"
    assert t.with_footer(t.with_footer("x")) == t.with_footer("x")
    long = t.with_footer("a" * 6000)
    assert len(long) == 5000 and long.endswith(t.FOOTER)
    item = {**career("İtalya", "İtalya", "İspanya", "Fransa"), "name": "Gizli Oyuncu", "title": "Bu futbolcu kim?",
            "description": "Tahmin et.", "cta": "Kaçta bildin?", "hashtags": ["#Futbol"], "key": "career:x"}
    item["tespit"] = t.sentence("game", item, NOW)
    meta = shorts_generator.build_meta("game", item)
    assert meta["description"].endswith(t.FOOTER) and meta["description"].count("@mansetotesispor") == 1
    assert item["tespit"] in meta["description"]
    assert not shorts_denetim.check_text(meta, item)
    tik = tiktok_telegram.build_caption(item)
    assert item["tespit"] in tik and t.FOOTER not in tik


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)
