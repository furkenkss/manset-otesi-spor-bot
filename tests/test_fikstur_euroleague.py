"""Fikstürde EuroLeague ve ayrı Süper Lig Reels'i (kullanıcı isteği 21.12.2026). Ağ yok, sahte yanıtlar.
Çalıştır: python3 tests/test_fikstur_euroleague.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

bot = importlib.import_module("bot")
TR = bot.TR_TZ


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def ms(y, mo, d, hh, mm):  # TSİ saat -> UTC milisaniye
    return int(datetime(y, mo, d, hh - 3, mm, tzinfo=timezone.utc).timestamp() * 1000)


class FakeResp:
    status_code = 200

    def __init__(self, payload, status=200):
        self._p = payload
        self.status_code = status

    def json(self):
        return self._p


# 1) Yarışma adı eşleşmesi
check(bot._is_euroleague_name("Turkish Airlines EuroLeague"), "sponsorlu EuroLeague adı")
check(bot._is_euroleague_name("Euroleague"), "sade ad")
check(not bot._is_euroleague_name("EuroCup"), "EuroCup değil")
check(not bot._is_euroleague_name("EuroLeague Women"), "kadınlar ligi değil")
check(not bot._is_euroleague_name("Türkiye Sigorta Basketbol Süper Ligi"), "BSL değil")

# 2) Maçkolik basketbol ayrıştırma
seen_params = []
COMPS = {"b1": {"id": "b1", "name": "Turkish Airlines EuroLeague", "country": {"name": "Avrupa"}, "sport": "B"},
         "b2": {"id": "b2", "name": "Türkiye Sigorta Basketbol Süper Ligi", "country": {"name": "Türkiye"}, "sport": "B"}}
MATCHES = {
    "x1": {"id": "x1", "competitionId": "b1", "homeTeam": {"name": "Anadolu Efes"}, "awayTeam": {"name": "Real Madrid"},
           "mstUtc": ms(2026, 12, 23, 20, 30), "state": "pre", "substate": "notStarted"},
    "x2": {"id": "x2", "competitionId": "b1", "homeTeam": {"name": "Olympiakos"}, "awayTeam": {"name": "Fenerbahçe Beko"},
           "mstUtc": ms(2026, 12, 23, 21, 15), "state": "pre", "substate": "postponed"},
    "x3": {"id": "x3", "competitionId": "b2", "homeTeam": {"name": "Bursaspor"}, "awayTeam": {"name": "Karşıyaka"},
           "mstUtc": ms(2026, 12, 23, 19, 0), "state": "pre", "substate": "notStarted"},
}


def fake_get(url, params=None, headers=None, timeout=None):
    seen_params.append(params or {})
    return FakeResp({"status": "success", "data": {"competitions": COMPS, "matches": MATCHES}})


bot.requests.get = fake_get
evs = bot.fetch_mackolik_euroleague("2026-12-23")
check(seen_params[-1].get("sports[]") == "Basketball", "Maçkolik'e basketbol istendi")
check(sorted(e["home"] for e in evs) == ["Anadolu Efes", "Olympiakos"], f"yalnız EuroLeague maçları ({evs})")
check(evs[0]["tr_time"] in ("20:30", "21:15") and evs[0]["label"] == "EuroLeague", "TSİ saat ve etiket")

now = datetime(2026, 12, 23, 10, 30, tzinfo=TR)
day_games = bot.euroleague_day_games("2026-12-23", now)
check([g["home"] for g in day_games] == ["Anadolu Efes"], "ertelenen maç fikstüre girmez")

# 3) EuroLeague API tarihleri: utcDate önce, dilimsiz yerel saat UTC sanılmaz
check(bot._euroleague_dt({"utcDate": "2026-12-23T17:30:00Z", "date": "2026-12-23T18:30:00"}).strftime("%H:%M") == "20:30",
      "utcDate TSİ'ye çevrilir")
check(bot._euroleague_dt({"date": "2026-12-23T20:45:00"}).strftime("%H:%M") == "22:45",
      "dilimsiz yerel saat Orta Avrupa saati sayılır (UTC değil)")
check(bot._euroleague_dt({"date": "2026-12-23T20:45:00+01:00"}).strftime("%Y-%m-%d %H:%M") == "2026-12-23 22:45",
      "dilimli tarih")
check(bot._euroleague_dt({}) is None, "tarih yoksa None")


# 4) Maçkolik yanıt vermezse EuroLeague API'si
def fake_get_api(url, params=None, headers=None, timeout=None):
    if "mackolik" in url:
        return FakeResp(None, status=503)
    return FakeResp({"data": [
        {"utcDate": "2026-12-23T17:45:00Z", "played": False,
         "local": {"club": {"name": "Fenerbahce Beko Istanbul", "abbreviatedName": "Fenerbahce"}, "score": 0},
         "road": {"club": {"name": "Panathinaikos", "abbreviatedName": "Panathinaikos"}, "score": 0}},
        {"utcDate": "2026-12-22T17:45:00Z", "played": True,
         "local": {"club": {"name": "A"}, "score": 80}, "road": {"club": {"name": "B"}, "score": 70}},
    ]})


bot.requests.get = fake_get_api
bot.time.sleep = lambda *_a: None
day_games = bot.euroleague_day_games("2026-12-23", now)
check([g["home"] for g in day_games] == ["Fenerbahce"] and day_games[0]["tr_time"] == "20:45",
      f"Maçkolik yoksa EuroLeague API'den ({day_games})")

# 4b) Maçkolik adlarına EuroLeague arması bağlanır (Maçkolik logosu GitHub'da 403)
MATCHES_LOGO = {
    "y1": {"id": "y1", "competitionId": "b1", "homeTeam": {"id": 77, "name": "Hapoel Tel Aviv"},
           "awayTeam": {"id": 78, "name": "Partizan Mozzart Bet"}, "mstUtc": ms(2026, 12, 23, 20, 0),
           "state": "pre", "substate": "notStarted"},
}


def fake_get_logo(url, params=None, headers=None, timeout=None):
    if "mackolik" in url:
        return FakeResp({"status": "success", "data": {"competitions": COMPS, "matches": MATCHES_LOGO}})
    return FakeResp({"data": [
        {"utcDate": "2026-12-23T17:00:00Z", "played": False,
         "local": {"club": {"name": "Hapoel IBI Tel Aviv", "abbreviatedName": "Hapoel Tel Aviv",
                            "images": {"crest": "https://media.euroleague.net/hta.png"}}},
         "road": {"club": {"name": "Partizan Mozzart Bet Belgrade", "abbreviatedName": "Partizan",
                           "images": {"crest": "https://media.euroleague.net/par.png"}}}},
    ]})


bot.requests.get = fake_get_logo
day_games = bot.euroleague_day_games("2026-12-23", now)
check([g["home"] for g in day_games] == ["Hapoel Tel Aviv"], f"Maçkolik maçı ({day_games})")
check(bot.takim_logo.url("Partizan Mozzart Bet") == "https://media.euroleague.net/par.png",
      f"deplasman arması EuroLeague'den ({bot.takim_logo.url('Partizan Mozzart Bet')})")
check("mackolik" not in (bot.takim_logo.url("Hapoel Tel Aviv") or ""), "Maçkolik logo adresi kaydedilmez")

# 5) Carousel 10 görsel sınırında EuroLeague kesilmez
groups = {}
for lbl, n in (("Süper Lig", 2), ("PL", 20), ("La Liga", 10), ("Serie A", 10), ("Bundesliga", 9), ("Ligue 1", 9),
               ("EuroLeague", 5)):
    groups[lbl] = [(1, f"{12 + i % 9:02d}:00", f"{12 + i % 9:02d}:00 | Ev{i}-Dep{i} ({lbl})") for i in range(n)]
_hl, pages = bot.plan_fixture_carousel(groups)
titles = [t for t, _s, _r in pages]
check(len(pages) <= 9, f"en çok 9 lig sayfası ({len(pages)})")
check(bot.country_title("Basketbol EuroLeague") in titles, f"EuroLeague sayfası kalır ({titles})")
check(titles.count(bot.country_title("İngiltere")) < 3, "fazlalık en kalabalık ülkeden (İngiltere) düşülür")

# 6) Süper Lig carousel'den ayrılır mı
n9 = datetime(2026, 12, 23, 10, 24, tzinfo=TR)
check(not bot.superlig_reel_takes_fixture([], datetime(2027, 1, 5, 9, 0, tzinfo=TR)), "deneme haftasında Süper Lig carousel'de")
bot.deneme_haftasi.active = lambda now: False
check(bot.superlig_reel_takes_fixture([], n9), "Reels henüz denenmediyse Süper Lig ayrı")
check(bot.superlig_reel_takes_fixture([bot.SUPERLIG_FIXTURE_REEL_KEY], n9.replace(hour=16)), "Reels yayınlandıysa ayrı")
check(not bot.superlig_reel_takes_fixture([bot.SUPERLIG_FIXTURE_REEL_FAIL], n9), "Reels üretilemediyse carousel'de")
check(not bot.superlig_reel_takes_fixture([], n9.replace(hour=15)), "pencere kapandıysa carousel'de")

# 7) collect_fixture_groups: yalnız istenen etiket, EuroLeague'de Türk takımı öne
calls = {"espn": [], "el": 0}
bot.fetch_mackolik_fixtures = lambda d, tries=3: [
    {"label": "Süper Lig", "home": "Galatasaray", "away": "Kasımpaşa", "tr_time": "20:00", "tr_date": d, "state": "pre", "substate": ""},
    {"label": "PL", "home": "Arsenal", "away": "Chelsea", "tr_time": "22:00", "tr_date": d, "state": "pre", "substate": ""}]


def fake_espn(sport, lg, date):
    calls["espn"].append(lg)
    return []


def fake_el(day_key, now_tr):
    calls["el"] += 1
    return [{"home": "Olympiakos", "away": "Monaco", "tr_time": "20:00"},
            {"home": "Anadolu Efes", "away": "Real Madrid", "tr_time": "20:30"}]


bot.fetch_espn_scoreboard = fake_espn
bot.euroleague_day_games = fake_el
day = datetime(2026, 12, 23, 6, 24, tzinfo=TR)
only = bot.collect_fixture_groups(day, now, labels=("Süper Lig",))
check(list(only) == ["Süper Lig"] and calls["el"] == 0 and calls["espn"] == [], "Süper Lig Reels'i yalnız Süper Lig çeker")
allg = bot.collect_fixture_groups(day, now)
check(set(allg) == {"Süper Lig", "PL", "EuroLeague"}, f"tüm gruplar ({sorted(allg)})")
el = sorted(allg["EuroLeague"])
check(el[0][0] == 0 and "Anadolu Efes" in el[0][2], "EuroLeague'de Türk takımı öne çıkan")

# 8) Süper Lig fikstür açıklaması
cap = bot.superlig_fixture_caption(["20:00 | Galatasaray-Kasımpaşa (Süper Lig)", "17:00 | Göztepe-Rizespor (Süper Lig)"], now)
check(cap.index("Göztepe") < cap.index("Galatasaray"), "açıklamada maçlar saat sırasıyla")
check("#süperlig" in cap and "23.12.2026" in cap, "etiket ve tarih")
print("\nTüm fikstür/EuroLeague testleri geçti.")
