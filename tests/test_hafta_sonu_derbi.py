"""Hafta Sonu Rehberi yalnız derbi olan hafta sonu çıkar (25.12.2026). Ağ yok. Çalıştır: python3 tests/test_hafta_sonu_derbi.py"""
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

import bot  # noqa: E402


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


ids = bot.oyun_reels.shorts_oyun.ESPN_IDS


def match(home, away, day, hid=None, aid=None):
    return {"home": home, "away": away, "home_id": str(hid or ids.get(home, 1)), "away_id": str(aid or ids.get(away, 2)),
            "tr_date": day, "tr_time": "20:00", "state": "pre"}


check(bot.is_weekend_derby(match("Fenerbahçe", "Galatasaray", "x")), "ev/deplasman sırası önemsiz")
check(not bot.is_weekend_derby(match("Aston Villa", "Leeds United", "x", 362, 357)), "sıradan maç derbi değil")

NOW = datetime(2026, 12, 25, 20, 27, tzinfo=bot.TR_TZ)  # cuma
cards: list = []
board: dict = {}
bot.fetch_espn_scoreboard = lambda sport, lg, d: board.get((lg, d), [])
bot.qa_auditor_assistant = lambda *a, **k: (True, {"rows": k["rows"], "caption": k["caption"]}, "")
bot.build_table_card_image = lambda badge, title, sub, rows, *a, **k: cards.append((badge, rows))
bot.upload_to_imgbb = lambda p: "https://x/p.jpg"
bot.publish_feed_post = lambda *a, **k: True
bot.publish_story = lambda u: True
bot.save_posted = lambda data: None
bot.write_step_summary = lambda *a, **k: None


def run():
    cards.clear()
    data: dict = {"urls": []}
    out = bot.try_special_post_or_story("story", NOW, data, "25.12.2026")
    return out, data["special_days"]["2026-12-25"]


normal = [match(f"Ev{i}", f"Dep{i}", "2026-12-26", 100 + i, 200 + i) for i in range(9)]
board[("eng.1", "20261226")] = normal
board[("ita.1", "20261226")] = [match("Como", "Lecce", "2026-12-26", 301, 302)]
out, done = run()
check(not out and not cards and "weekend_guide" not in done, "derbisiz hafta sonu rehber çıkmaz")

board[("ita.1", "20261227")] = [match("Milan", "Inter", "2026-12-27"), match("Como", "Lecce", "2026-12-27", 301, 302)]
out, done = run()
rows = cards[0][1] if cards else []
check(out and "weekend_guide" in done, "İtalya derbisi olan hafta sonu rehber çıkar")
check(any("Milan" in r for r in rows) and len(rows) == 8, "derbi ilk 8'de")
check(not any("Como" in r for r in rows), "derbi liglerinden yalnız derbi listelenir")
