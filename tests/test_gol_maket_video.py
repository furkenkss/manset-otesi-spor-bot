"""Maket gol: resmi videodan gol gelişimi (ağ yok). Çalıştır: python3 tests/test_gol_maket_video.py"""
import json, sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gol_maket as gm  # noqa: E402
import gol_maket_video as v  # noqa: E402


def S(tip, bolge="bilinmiyor", ayak="", kose="", oyuncu="bilinmiyor"):
    return dict(tip=tip, oyuncu=oyuncu, bolge=bolge, ayak=ayak, kose=kose)


def test_two_of_three_wins_and_single_details_dropped():
    looks = [[S("orta", "sag_kanat"), S("kafa", "altipas", kose="uzak")],
             [S("orta", "sag_kanat", oyuncu="Uydurma"), S("kafa", "arka_direk", kose="uzak")],
             [S("pas", "sol_kanat"), S("sut", "ceza_yayi")]]
    steps, why = v.agree(looks, "Nene", "Mert Müldür")
    assert not why and [s["tip"] for s in steps] == ["orta", "kafa"]
    assert steps[0]["oyuncu"] == "Mert Müldür" and steps[0]["bolge"] == "sag_kanat"
    assert steps[1]["oyuncu"] == "Nene" and steps[1]["bolge"] == "bilinmiyor" and steps[1]["kose"] == "uzak"
    assert v.agree(looks, "Nene")[0][0]["oyuncu"] == "bilinmiyor"                # asist verisi yoksa ad yazılmaz


def test_disagreement_and_missing_assist_rejected():
    assert v.agree([[S("orta"), S("kafa")], [S("top_kapma"), S("sut")], None], "Nene")[0] is None
    assert v.agree([[S("orta"), S("kafa")]], "Nene")[0] is None
    seken = [S("orta"), S("savunmadan_seken"), S("sut")]
    assert "asist" in v.agree([seken, seken], "Nene", "Kerem")[1]
    long1 = [S("top_kapma"), S("pas"), S("calim"), S("sut")]
    assert len(v.agree([long1, [S("pas"), S("sut")]], "Nene")[0]) == 2           # ortak son bölüm


def test_official_channel_and_goal_match():
    req = lambda name: NS(get=lambda *a, **k: NS(status_code=200, json=lambda: {"author_name": name, "title": "GOL | Nene | Fenerbahçe 2-1 Erzincanspor"}))
    url = "https://youtu.be/0IQ6K1LN__s"
    assert v.info(url, req("GameDay Goals")) is None and v.info("https://x.com/a", req("A Spor")) is None
    i = v.info(url, req("A Spor"))
    rows = [dict(player="Dorgeles Nene", score=(1, 0)), dict(player="Atabey Çiçek", score=(1, 1)), dict(player="Dorgeles Nene", score=(2, 1))]
    assert v.goal_of_title(i["title"], rows) is rows[2]
    assert v.goal_of_title("Nene'den harika gol!", rows) is None                 # hangi golü olduğu belli değil


def test_busy_model_retried_and_double_corner_merged():
    ans = {"gol_var": True, "adimlar": [S("korner", "sag_korner", oyuncu="H"), S("orta", "sag_cizgi", oyuncu="H"), S("kafa", "altipas", oyuncu="C")]}
    seq = [503, 200]

    def generate(payload, timeout=0, models=None):
        used.append(tuple(models))
        code = seq.pop(0)
        if code != 200:
            return NS(status_code=code, text="yoğun"), ""
        return NS(json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(ans)}]}}]}), models[0]
    used, wait, v.BUSY_WAIT = [], v.BUSY_WAIT, 0
    try:
        steps = v._look("u", "p", generate, 0)
        seq[:] = [400]
        assert v._look("u", "p", generate, 0) is None and not seq                # kalıcı hata yinelenmez
    finally:
        v.BUSY_WAIT = wait
    assert [s["tip"] for s in steps] == ["korner", "kafa"] and len(used) == 3
    assert all("lite" not in m for ms in used for m in ms)


def test_stored_reading_of_nene_goal():
    looks = v._stored("https://www.youtube.com/watch?v=0IQ6K1LN__s")
    g = dict(player="Dorgeles Nene", minute="38", side="home", assist="Levent Mercan")
    goal, why = v.read_goal({"url": "https://www.youtube.com/watch?v=0IQ6K1LN__s"}, g, "Fenerbahçe", "Erzincanspor", generate=None)
    assert len(looks) == 3 and not why
    assert [(s["tip"], s["oyuncu"]) for s in goal["adimlar"]] == [("serbest_vurus", "Levent Mercan"), ("calim", "Dorgeles Nene"), ("sut", "Dorgeles Nene")]
    for seed in range(8):
        gm.sahne.build(goal, seed)


def test_lower_league_logo_fallbacks():
    import tempfile
    from PIL import Image
    tl, d = gm.takim_logo, dict(home="Fenerbahçe", away="Erzincanspor")
    old, got = tl.fetch, []
    try:
        tl.register("Erzincanspor", "https://mackolik/x")
        tl.fetch = lambda u: got.append(u) or (None if "mackolik" in u else Image.new("RGBA", (50, 50), "red"))
        with tempfile.TemporaryDirectory() as t:
            gm.prepare(d, Path(t))                                               # logo yok: baş harfli disk
            assert (Path(t) / "logo_away.png").exists()
        tl.register_backup("Erzincanspor", "https://bein/erz.png")
        assert tl.get("Erzincanspor") is not None and got[-1] == "https://bein/erz.png"
        tl.fetch = lambda u: None
        try:
            gm.prepare(d, Path("/tmp/yok_logo"))
            assert False
        except RuntimeError:
            pass
    finally:
        tl.fetch = old


def test_find_goal_from_video_end_to_end():
    ans = {"gol_var": True, "adimlar": [S("orta", "sag_kanat"), S("kafa", "altipas")]}
    calls = []

    def generate(payload, **k):
        calls.append(payload["contents"][0]["parts"][0]["file_data"]["file_uri"])
        return NS(json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(ans)}]}}]}), "m"
    ev = dict(home_score="2", away_score="1", home_id="home", goals=[
        dict(minute="26'", player="Dorgeles Nene", team_id="home", assist="Mert Müldür"),
        dict(minute="33'", player="Atabey Çiçek", team_id="away"), dict(minute="38'", player="Dorgeles Nene", team_id="home", assist="Mert Müldür")])
    old = v.info
    try:
        v.info = lambda u: {"url": u, "title": "GOL | Nene | Fenerbahçe 2-1 Erzincanspor", "channel": "A Spor"}
        match, pick, goal = gm.find_goal(ev, "Fenerbahçe", "Erzincanspor", lambda n: "Fener" in n, generate=generate, videos=["u"])
        ans["gol_var"] = False
        assert gm.find_goal(ev, "Fenerbahçe", "Erzincanspor", lambda n: True, generate=generate, videos=["u"]) is None
    finally:
        v.info = old
    assert calls[:3] == ["u"] * 3 and pick["minute"] == "38" and pick["score"] == (2, 1)
    d = gm.compose(match, goal, pick, seed=3)
    cap = gm.caption(match, pick, goal, "Türkiye Kupası")
    assert "görüntülerine" in d["note"] and "görüntüleri izlenerek" in cap and "anlatım" not in cap and "Mert Müldür" in cap


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
