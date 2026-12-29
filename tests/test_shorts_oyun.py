"""Oyun videoları testleri (ağ yok). Çalıştır: python3 tests/test_shorts_oyun.py"""
import subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import shorts_oyun as o  # noqa: E402

NOW = datetime(2026, 12, 22, 13, 7, tzinfo=timezone(timedelta(hours=3)))
N_TEAMS, ROUNDS = 12, 9


class Resp:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def fake_get(break_table=False):
    """Düşük numaralı takım hep kazanır (tek devreli lig, ilk 9 tur)."""
    ids = list(range(N_TEAMS))
    games, ring = [], ids[:]
    for r in range(ROUNDS):
        for i in range(N_TEAMS // 2):
            games.append((r, ring[i], ring[-1 - i]))
        ring = [ring[0], ring[-1], *ring[1:-1]]
    score = lambda t, op: {"value": 2.0 if t < op else 0.0}

    def get(url, **kw):
        if "standings" in url:
            pts = {t: 3 * sum(t == min(a, b) for _, a, b in games if t in (a, b)) for t in ids}
            return Resp({"children": [{"standings": {"entries": [
                {"team": {"id": str(t), "displayName": f"Takım {t}"},
                 "stats": [{"name": "gamesPlayed", "value": ROUNDS}, {"name": "points", "value": pts[t] + (break_table and t == 3)}]}
                for t in ids]}}]})
        t = int(url.split("/")[-2])
        return Resp({"team": {"color": "000000"}, "events": [
            {"date": f"2026-09-{r + 1:02d}", "competitions": [{"status": {"type": {"completed": True}}, "competitors": [
                {"team": {"id": str(a)}, "score": score(a, b)}, {"team": {"id": str(b)}, "score": score(b, a)}]}]}
            for r, a, b in games if t in (a, b)]})
    return get


o.crest = lambda name, size, team_id=None: None  # ağ yok: logosuz (renkli) sürüm de üretilebilmeli


def test_bank():
    import json
    raw = json.loads(o.CAREER_PATH.read_text(encoding="utf-8"))
    bank = o.load_careers()
    assert len(bank) == len(raw) >= 15 and len({c["id"] for c in bank}) == len(bank)
    hist = []
    while (c := o.pick_career(hist)):
        assert c["name"].split()[-1] not in c["title"] + c["description"]
        hist.append(c["key"])
    assert len(set(hist)) == len(bank)  # hepsi bitince None: aynı futbolcu tekrar çıkmaz


def test_sim_tekrar():
    assert all(x in o.CLUBS for p in o.PAIRS for x in p)
    hist, seen = [], []
    for day in range(60):
        item = o.pick_sim(hist, NOW + timedelta(days=day))
        if item:
            hist.append(item["key"])
            seen.append((day, item["home"], item["away"]))
    assert len({s[1:] for s in seen[:len(o.PAIRS)]}) == len(o.PAIRS)
    for i, (d, *pair) in enumerate(seen):
        assert all(d - d2 >= o.PAIR_DAYS for d2, *p2 in seen[:i] if p2 == pair)


def test_sim_oyun():
    diffs = []
    for i in range(12):
        frames, events, score = o.good_match(f"t{i}")
        goals = [e for e in events if e[1] == "gol"]
        assert sum(score) == len(goals) and frames[-1][2] == tuple(score) and len(frames) == int(o.SIM_SEC * o.FPS)
        diffs.append(score[0] - score[1])
    assert min(diffs) < 0 < max(diffs)  # hep aynı taraf kazanmıyor
    assert o.good_match("t0")[2] == o.good_match("t0")[2]


def test_race():
    item = o.pick_race([], NOW, get=fake_get())
    assert item["rounds"] == ROUNDS and item["league"] == "Süper Lig" and item["key"] == "race:2026-12-22:tur.1:9"
    ranks = o.race_ranks(item["teams"], ROUNDS)
    assert ranks[-1]["Takım 0"] == 0 and sorted(ranks[-1].values()) == list(range(N_TEAMS))
    assert o.pick_race([item["key"]], NOW, get=fake_get())["league"] == "Premier Lig"
    done = [f"race:2026-12-20:{lg}:9" for lg, _ in o.RACE_LEAGUES]
    assert o.pick_race(done, NOW, get=fake_get()) is None
    assert o.pick_race(done, NOW + timedelta(days=30), get=fake_get()) is None  # yeni maç oynanmadı
    assert o.pick_race([], NOW, get=fake_get(break_table=True)) is None

    def boom(*a, **k):
        raise OSError("ağ yok")
    assert o.pick_race([], NOW, get=boom) is None


def test_sira():
    order = o.game_order(["career:a", "sim:2026-12-20:x", "race:2026-12-21:tur.1:16", "quiz:1"])
    assert order == ["common", "logoquiz", "rules", "blind", "memory", "career", "sim", "race"]
    o.crest = lambda name, size, team_id=None: o.Image.new("RGBA", (size, size), (200, 30, 40, 255))
    hist, kinds = [], []
    for day in range(16):
        item = o.pick_game(hist, NOW + timedelta(days=day), get=fake_get(), derbies=list(o.PAIRS))
        hist.append(item["key"])
        kinds.append(item["type"])
    expected = [g for g in o.GAMES if g != "blind"]  # sahte ağ puan tablosu vermez, kör sıralama atlanır
    assert kinds[:len(expected)] == expected and all(a != b for a, b in zip(kinds, kinds[1:]))


def test_derbi_yalniz_derbi_haftasinda():
    """TikTok/Shorts: yaklaşan derbi yoksa simülasyon çıkmaz, sıradaki türe geçilir (furkan 22.12.2026)."""
    hist = [f"{k}:2026-12-20:x" for k in o.GAMES if k != "sim"]  # sıra simülasyonda
    assert o.game_order(hist)[0] == "sim"
    item = o.pick_game(hist, NOW, get=fake_get(), derbies=[])
    assert item and item["type"] != "sim"
    item = o.pick_game(hist, NOW, get=fake_get(), derbies=[("Fenerbahçe", "Beşiktaş")])
    assert item["type"] == "sim" and (item["home"], item["away"]) == ("Fenerbahçe", "Beşiktaş")
    assert item["description"].startswith("Fenerbahçe - Beşiktaş maçına az kaldı.")
    # 40 gün içinde yapılmış derbi tekrar çıkmaz
    assert o.pick_game(hist + [item["key"]], NOW, get=fake_get(), derbies=[("Fenerbahçe", "Beşiktaş")])["type"] != "sim"
    # derbi listesi verilmezse oyun_reels.game_derbies sorulur; program okunamazsa derbi yok
    import oyun_reels
    oyun_reels._GAME_CACHE.clear()

    def boom(*a, **k):
        raise OSError("ağ yok")
    item = o.pick_game(hist, NOW, get=boom)
    assert item and item["type"] != "sim"


def test_cizim():
    """Bütün kareler çizilebilir; yazı yalnız güvenli alanda; kısa bir mp4 sesli çıkar."""
    items = [o.pick_sim([], NOW), o.pick_race([], NOW, get=fake_get()), *({**c, **{k: v for k, v in o.pick_career([]).items()
             if k in ("type", "cta")}} for c in o.load_careers())]
    ys = []
    orig = o._text
    o._text = lambda d, x, y, text, size, *a, **k: (ys.append(y + size / 2), orig(d, x, y, text, size, *a, **k))[1]
    for item in items:
        frame, audio = o.SCENES[item["type"]](item)
        assert 14 < audio.dur < 45
        for t in (0, audio.dur * .4, audio.dur - .1):
            assert frame(t).size == (o.W, o.H)
    o._text = orig
    assert max(ys) <= o.SAFE_BOTTOM, max(ys)
    audio = o._Audio(1.0)
    audio.tone(0, 440)
    out = Path(tempfile.mkdtemp()) / "x.mp4"
    o._encode(frame, audio, out)
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout.split()
    assert streams == ["h264", "aac"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)
