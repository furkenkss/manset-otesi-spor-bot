"""Haftalık gol krallığı / puan durumu serisi testleri (ağ yok). Çalıştır: python3 tests/test_haftalik_siralama.py"""
import os, sys
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import deger_siralamasi as kule  # noqa: E402
import haftalik_siralama as hs  # noqa: E402

hs.takim_logo.get = lambda n, *a: Image.new("RGBA", (60, 60), (200, 30, 30, 255))
TUE = datetime(2026, 12, 29, 18, 12, tzinfo=bot.TR_TZ)
THU = datetime(2026, 12, 24, 18, 12, tzinfo=bot.TR_TZ)
GOALS = [16, 15, 11, 10, 9, 9, 9, 9, 8, 7, 7, 6, 6, 6, 6]


class Resp:
    def __init__(self, d, code=200):
        self.d, self.status_code = d, code

    def json(self):
        return self.d


def espn(played, goals=GOALS, fail=()):
    """played: {lig: takım başına maç}"""
    def get(url, **k):
        lg = url.split("/soccer/")[1].split("/")[0]
        if lg in fail:
            return Resp({}, 500)
        p = played[lg]
        teams = [{"id": str(i), "displayName": f"{lg} Takım{i}", "color": "aa0000", "alternateColor": "ffffff"} for i in range(1, 19)]
        if url.endswith("/teams"):
            return Resp({"sports": [{"leagues": [{"teams": [{"team": t} for t in teams]}]}]})
        if url.endswith("/statistics"):
            return Resp({"stats": [{"name": "goalsLeaders", "leaders": [
                {"value": float(g), "displayValue": f"Matches: {p - i % 3}, Goals: {g}",
                 "athlete": {"id": str(900 + i), "displayName": f"Oyuncu {i}", "team": {"id": str(i % 18 + 1)}}} for i, g in enumerate(goals)]}]})
        ent = []
        for i, t in enumerate(teams):
            w = max(0, p - i)
            st = dict(rank=i + 1, gamesPlayed=p, wins=w, ties=0, losses=p - w, points=3 * w, pointDifferential=9 - i, pointsFor=30 - i)
            ent.append({"team": t, "stats": [{"name": n, "value": float(v)} for n, v in st.items()],
                        "note": {"description": "Relegated"} if i > 14 else None})
        return Resp({"children": [{"standings": {"entries": ent}}]})
    return get


ALL = {lg: 16 for lg, _ in hs.LEAGUES}


def test_windows():
    assert hs.due({}, TUE) == "puan" and hs.due({}, THU) == "gol"
    assert [h for h in range(24) if hs.due({}, THU.replace(hour=h))] == [17, 18, 22]  # 19-21 oyun ve quiz Reels'lerinin
    assert not any(hs.due({}, TUE + timedelta(days=d)) for d in (1, 3, 4, 5, 6))
    data = {}
    for _ in range(hs.MAX_TRIES):
        assert hs.due(data, THU)
        hs.note_try(data, THU, "gol")
    assert hs.due(data, THU) is None and hs.due(data, THU + timedelta(days=7)) == "gol"


def test_ties_not_split_and_shared_rank():
    table = hs.fetch_table("tur.1", espn(ALL))
    p = hs.fetch_scorers("tur.1", table, espn(ALL))
    assert [x["gol"] for x in p] == GOALS[:11] and [x["sira"] for x in p] == [1, 2, 3, 4, 5, 5, 5, 5, 9, 10, 10]
    nine = [x["mac"] for x in p if x["gol"] == 9]
    assert nine == sorted(nine)
    assert len(hs.fetch_scorers("tur.1", table, espn(ALL, [15, 9, 9, 8, 8, 7, 7, 7, 7] + [6] * 9))) == 9
    for bad in ([5] * 20, [9, 8]):
        try:
            hs.fetch_scorers("tur.1", table, espn(ALL, bad))
        except ValueError:
            continue
        raise AssertionError(bad)


def test_transfers_do_not_stop_series():
    """Ocak transferleri: liste sonundaki yabancı takım önemsiz; zirvedeki golcü ligden ayrılsa da eski kulübüyle kalır."""
    table = hs.fetch_table("tur.1", espn(ALL))

    def moved(i):
        def get(url, **k):
            r = espn(ALL)(url, **k)
            if url.endswith("/statistics"):
                r.d["stats"][0]["leaders"][i]["athlete"]["team"]["id"] = "99999"
            return r
        return get
    assert len(hs.fetch_scorers("tur.1", table, moved(14))) == 11
    p = hs.fetch_scorers("tur.1", table, moved(0), {"900": "tur.1 Takım1"})
    assert p[0]["takim"] == "tur.1 Takım1"


def test_break_moves_to_other_leagues_and_back():
    """Devre arası: Süper Lig tablosu değişmezken aynı bölüm yinelenmez, lig dönünce Süper Lig'e dönülür."""
    data, played, seen = {"video_standings_week": "2026-52"}, dict(ALL), []
    day = THU
    for step in range(9):
        kind = hs.due(data, day)
        ep = hs.pick(data, kind, day, espn(played))
        seen.append((kind, ep and ep["league"]))
        if ep:
            hs.mark_done(data, day, ep)
        day += timedelta(days=5 if kind == "gol" else 2)
        if step == 6:
            played["tur.1"] = 17
    assert seen[0] == ("gol", "tur.1") and seen[1][0] == "puan" and seen[1][1] != "tur.1", seen
    assert len(set(seen[:7])) == 7 and seen[7][1] == seen[8][1] == "tur.1", seen
    assert all(a[1] != b[1] for a, b in zip(seen[:6], seen[1:7])), seen


def test_no_new_round_no_episode_and_error_keeps_superlig():
    data = {}
    for lg, _ in hs.LEAGUES:
        hs.mark_done(data, THU, {"kind": "gol", "league": lg, "total": 16 * 18, "rows": []})
    assert hs.pick(data, "gol", THU, espn(ALL)) is None
    assert hs.pick(data, "gol", THU, espn(dict(ALL, **{"tur.1": 1}))) is None         # yeni sezonun ilk haftası
    assert hs.pick({}, "gol", THU, espn(ALL, fail=("tur.1",))) is None                # geçici hata: başka lig geçmesin


def test_labels_captions_and_frames():
    for kind in ("puan", "gol"):
        ep = hs.pick({}, kind, THU, espn(ALL))
        assert ep["when"] == "16. hafta sonrası"
        cap = bot.sanitize_and_validate_caption(bot.put_reel_follow_line(hs.caption(kind, ep["label"], ep["rows"], ep["when"])))
        assert len(cap) < 2100 and cap.count("#") <= 5 and "yorum" not in cap.lower(), cap
        assert all(r["ad"] in cap for r in ep["rows"])
        frame, audio = kule.scene(ep["spec"], ep["logos"])
        times, table_t, dur = kule.clock(len(ep["rows"]))
        for t in (0, .5, 1.9, times[0], times[-1], table_t - .01, table_t + 1, dur):
            assert frame(t).size == (1080, 1920)
    assert hs.table_spec("X", [dict(r, puan=9) for r in ep and hs.fetch_table("tur.1", espn(ALL))], "")["bilgi"][0] == "Zirvede puanlar eşit"
    assert hs.round_label([{"mac": m} for m in [16] * 10 + [15] * 8], THU) == "24 Aralık itibarıyla"


def test_uncertain_publish_not_repeated():
    """Yayın sonucu belirsizken tur kesilirse (sys.exit) bölüm işaretli kalır."""
    bot.save_posted = lambda d: None
    bot.video_reels.verify_reel = lambda *a: (True, "ok")
    rr, rp = hs.render, hs.pick
    hs.render, hs.pick = lambda *a: 20.0, lambda d, k, n: rp(d, k, n, espn(ALL))
    bot._publish_video_special = lambda *a, **k: sys.exit(0)
    data = {}
    try:
        bot.try_ranking_series_reel(THU, data, "gol")
    except SystemExit:
        pass
    hs.render, hs.pick = rr, rp
    assert hs.due(data, THU) is None and "tur.1" in data[hs.STATE_KEY]["gol"]["ligler"]


def test_marked_only_after_publish():
    bot.save_posted = lambda d: None
    bot.write_step_summary = lambda *a, **k: None
    bot.shorts_telegram.send_reel_for_shorts = lambda *a, **k: None
    bot.video_reels.verify_reel = lambda *a: (True, "ok")
    hs.render = lambda *a: 20.0
    real, hs.pick = hs.pick, lambda d, k, n: real(d, k, n, espn(ALL))
    out = {"v": False}
    bot._publish_video_special = lambda *a, **k: out["v"]
    data = {}
    assert not bot.try_ranking_series_reel(THU, data, "gol") and hs.due(data, THU) == "gol"
    out["v"] = True
    assert bot.try_ranking_series_reel(THU, data, "gol") and hs.due(data, THU) is None
    assert data[hs.STATE_KEY]["gol"]["ligler"]["tur.1"]["mac"] == 16 * 18


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
