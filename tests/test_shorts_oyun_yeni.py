"""Kural anlatımı, kör sıralama, hafıza testi: içerik seçimi (ağ yok). Çalıştır: pytest tests/test_shorts_oyun_yeni.py"""
import datetime
import json

import haftalik_siralama as hs
import shorts_oyun as o
import shorts_oyun_ek as ek
import shorts_oyun_yeni as y
import tiktok_ozgun

NOW = datetime.datetime(2026, 12, 30, 13, 7, tzinfo=datetime.timezone(datetime.timedelta(hours=3)))


def test_rules_bank_does_not_repeat_until_exhausted_then_oldest():
    bank = json.loads(y.BANK.read_text(encoding="utf-8"))["items"]
    hist = []
    for n in range(len(bank)):
        item = y.pick_rules(hist, NOW + datetime.timedelta(days=n))
        hist.append(item["key"])
        assert 8 <= len(item["title"]) <= 100
        assert y.rules_times(item)[-1] + 5 <= 60
    assert len({k.split(":")[2] for k in hist}) == len(bank)
    assert y.pick_rules(hist, NOW)["key"].split(":")[2] == hist[0].split(":")[2]


def test_blind_needs_distinct_points_and_rotates_league(monkeypatch):
    table = [{"ad": f"Takım {i}", "puan": 40 - 2 * (i // 2 if i < 4 else i), "sira": i + 1, "mac": 16} for i in range(12)]
    monkeypatch.setattr(hs, "fetch_table", lambda league, get: table)
    first = y.pick_blind([], NOW)
    assert len({t["puan"] for t in first["teams"]}) == 5
    second = y.pick_blind([first["key"]], NOW)
    assert second["league"] != first["league"]


def test_memory_rounds_have_unique_initials_and_answer(monkeypatch):
    monkeypatch.setattr(ek, "_crest", lambda name, size: object())
    for n in range(20):
        item = y.pick_memory([], NOW + datetime.timedelta(days=n))
        assert [len(r["teams"]) for r in item["rounds"]] == [4, 6, 9]
        for r in item["rounds"]:
            assert len({ek._initials(t) for t in r["teams"]}) == len(r["teams"])
            assert sorted(r["after"]) == list(range(len(r["teams"])))
            assert r["teams"][r["gone"]] not in item["title"] + item["description"]


def test_new_games_are_in_rotation_and_narrated(monkeypatch):
    assert set(y.TYPES) <= set(o.GAMES) and "value" not in o.GAMES
    monkeypatch.setattr(ek, "_crest", lambda name, size: object())
    for item in (y.pick_rules([], NOW), y.pick_memory([], NOW)):
        times = [t for t, _ in tiktok_ozgun.narration(item)]
        assert times and times == sorted(times)
