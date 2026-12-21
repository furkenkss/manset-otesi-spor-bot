"""Maçkolik fikstür/skor testleri (ağ yok, sahte yanıt; alanlar 20-22.12.2026 gerçek yanıtından).
Çalıştır: python3 tests/test_mackolik.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

bot = importlib.import_module("bot")


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def ms(y, mo, d, hh, mm):  # TSİ saat -> UTC milisaniye
    return int(datetime(y, mo, d, hh - 3, mm, tzinfo=timezone.utc).timestamp() * 1000)


COMPS = {
    "c1": {"id": "c1", "name": "Ziraat Türkiye Kupası", "country": {"name": "Türkiye"}, "sport": "S"},
    "c2": {"id": "c2", "name": "Trendyol Süper Lig", "country": {"name": "Türkiye"}, "sport": "S"},
    "c3": {"id": "c3", "name": "Nesine 3. Lig", "country": {"name": "Türkiye"}, "sport": "S"},
}


def match(i, comp, home, away, t, state, substate, sh="", sa="", pen=None):
    return {"id": i, "competitionId": comp, "homeTeam": {"name": home}, "awayTeam": {"name": away},
            "mstUtc": t, "state": state, "substate": substate,
            "score": {"home": sh, "away": sa, "ht": None, "agg": None, "pen": pen}}


MATCHES = {
    "m1": match("m1", "c1", "Galatasaray", "Sarıyer", ms(2026, 12, 22, 20, 30), "pre", "notStarted"),
    "m2": match("m2", "c1", "Konyaspor", "Bodrum FK", ms(2026, 12, 22, 14, 0), "post", "fullTime", "1", "1", {"home": 4, "away": 3}),
    "m3": match("m3", "c1", "Ertelenen", "Takım", ms(2026, 12, 22, 17, 0), "pre", "postponed"),
    "m4": match("m4", "c2", "Gençlerbirliği", "Çorum FK", ms(2026, 12, 22, 19, 0), "post", "fullTime", "2", "1"),
    "m5": match("m5", "c3", "Düzcespor", "Yalova FK", ms(2026, 12, 22, 13, 0), "post", "fullTime", "2", "2"),
}


class FakeResp:
    status_code = 200

    def __init__(self, payload):
        self._p = payload

    def json(self):
        return self._p


calls = []


def fake_get(url, params=None, headers=None, timeout=None):
    calls.append(url)
    return FakeResp({"status": "success", "data": {"competitions": COMPS, "matches": MATCHES}})


bot.requests.get = fake_get
evs = bot.fetch_mackolik_fixtures("2026-12-22")
labels = sorted({e["label"] for e in evs})
check(labels == ["Süper Lig", "Türkiye Kupası"], f"yalnız tanımlı yarışmalar ({labels})")
by = {e["home"]: e for e in evs}
check(by["Galatasaray"]["tr_time"] == "20:30" and by["Galatasaray"]["tr_date"] == "2026-12-22", "TSİ saat/tarih")
check(by["Ertelenen"]["substate"] == "postponed", "substate taşınıyor")

up = [e["home"] for e in evs if bot.mackolik_upcoming(e, "2026-12-22")]
check(up == ["Galatasaray"], f"fikstürde yalnız oynanacak maç, ertelenen yok ({up})")
fin = [e for e in evs if bot.mackolik_finished(e, "2026-12-22")]
check(sorted(e["home"] for e in fin) == ["Gençlerbirliği", "Konyaspor"], "biten maçlar")
check(bot.mackolik_score_line(by["Konyaspor"]) == "Konyaspor 1 - 1 Bodrum FK (P 4-3)", "penaltı eki")
check(bot.mackolik_score_line(by["Gençlerbirliği"]) == "Gençlerbirliği 2 - 1 Çorum FK", "normal skor")
check(not bot.mackolik_finished(by["Galatasaray"], "2026-12-22"), "başlamamış maç skor sayılmaz")


def bad_get(url, params=None, headers=None, timeout=None):
    class R:
        status_code = 200

        def json(self):
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
    return R()


bot.requests.get = bad_get
bot.time.sleep = lambda *_a: None
check(bot.fetch_mackolik_fixtures("2026-12-22") is None, "boş/HTML yanıtta None (ESPN'e düşer)")

# Sonuç kartı: gol listesi boş Kupa maçı çizilebiliyor
import sports_cards  # noqa: E402
paths = sports_cards.build_league_results_cards(
    "ZİRAAT TÜRKİYE KUPASI",
    [{"home": "Konyaspor", "away": "Bodrum FK", "home_score": "1", "away_score": "1", "goals": []},
     {"home": "Galatasaray", "away": "Sarıyer", "home_score": "3", "away_score": "0", "goals": []}],
    "22.12.2026", "kupa_test", accent=(225, 29, 72), src_note="")
check(paths and all(Path(p).exists() for p in paths), f"Kupa sonuç kartı çizildi ({len(paths)} slayt)")
print("Tüm Maçkolik testleri geçti.")
