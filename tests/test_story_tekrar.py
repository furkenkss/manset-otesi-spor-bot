"""Aynı maç listesi iki Story'de çıkmaz (24.12.2026). Ağ yok. Çalıştır: python3 tests/test_story_tekrar.py"""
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


done: list = []
bot.mark_list_story(done, ["13:00 | Gaziantep-Balıkesirspor (Kupa)", "17:00 | Göztepe-Çorum FK (Kupa)"])
check(bot.shown_in_list_story(done, "13:00 | Gaziantep FK-Balikesirspor (Kupa)"), "farklı yazılan aynı maç tanınır")
check(not bot.shown_in_list_story(done, "19:00 | Trabzonspor-Sebat Spor (Kupa)"), "listede olmayan maç yeni")
bot.mark_list_story(done, ["23:00 | Newcastle-Man. City (PL • beIN Sports 4)", "18:00 | Tottenham-Bournemouth (PL)"])
check(bot.shown_in_list_story(done, "23:00 | Newcastle United-Manchester City (PL)"), "iki adı da uzun yazılan aynı maç tanınır")
check(bot._short_team("Manchester United") == "Man. United", "kısaltma takımı belirsiz bırakmaz")
check(not bot.shown_in_list_story(done, "23:00 | Leicester City-Manchester United (PL)"), "aynı saatteki başka maç yeni")

NOW = datetime(2026, 12, 24, 10, 42, tzinfo=bot.TR_TZ)
pages: list = []
shown: list = []
ev = [{"label": next(iter(bot.MACKOLIK_ONLY_LABELS)), "home": h, "away": a, "tr_time": t} for t, h, a in (("13:00", "Gaziantep", "Balıkesirspor"), ("19:00", "Trabzonspor", "Sebat Spor"))]
bot.fetch_espn_scoreboard = lambda *a, **k: []
bot.fetch_mackolik_fixtures = lambda *a, **k: ev
bot.mackolik_upcoming = lambda *a, **k: True
bot.euroleague_day_games = lambda *a, **k: []
bot.add_exact_channels = lambda rows, now: rows
bot.build_table_card_image = lambda badge, title, sub, rows, *a, **k: pages.append((title, rows))
bot.upload_to_imgbb = lambda p: "https://x/s.jpg"
bot.publish_story = lambda u: shown.append(u) or True
bot.sports_history.build_next_story = lambda *a, **k: None
bot.save_posted = lambda data: None
bot.write_step_summary = lambda *a, **k: None


def run(done_specials: list) -> dict:
    pages.clear()
    shown.clear()
    data = {"special_days": {"2026-12-24": done_specials}, "daily_counts": {}}
    bot.try_special_post_or_story("story", NOW, data, "24.12.2026")
    return data


data = run(list(done))
check(len(shown) == 1 and pages[0][0] == "GÜNÜN DİĞER MAÇLARI" and len(pages[0][1]) == 1 and "Trabzonspor" in pages[0][1][0],
      "yalnız gösterilmeyen maç Story'ye girer")
check(bot.shown_in_list_story(data["special_days"]["2026-12-24"], "19:00 | Trabzonspor-Sebat Spor (Kupa)"), "gösterilen maç işaretlenir")
full: list = []
bot.mark_list_story(full, ["13:00 | Gaziantep-Balıkesirspor (Kupa)", "19:00 | Trabzonspor-Sebat Spor (Kupa)"])
data = run(full)
check(not shown and "matchday" in data["special_days"]["2026-12-24"], "hepsi gösterildiyse Maç Günü Story'si çıkmaz")
