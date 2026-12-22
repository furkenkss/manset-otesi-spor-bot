"""Oyuncak maket gol Reels'i testleri (ağ ve tarayıcı yok). Çalıştır: python3 tests/test_gol_maket.py"""
import json, os, re, sys, tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import gol_maket as gm  # noqa: E402
import gol_maket_sahne as sahne  # noqa: E402
import gol_maket_ses  # noqa: E402
import gunluk_seri  # noqa: E402


def S(tip, oyuncu, bolge="bilinmiyor", **k):
    return dict(tip=tip, oyuncu=oyuncu, bolge=bolge, alinti="x", **k)


def G(*steps, kaleci=""):
    steps[-1].setdefault("ayak", "")
    steps[-1].setdefault("kose", "")
    return dict(golcu=steps[-1]["oyuncu"], takim="ev", kaleci=kaleci, adimlar=list(steps))


GOALS = {
    "cizgiye inip pas": G(S("calim", "Archie Brown", "sol_kanat"), S("pas", "Archie Brown", "sol_cizgi"), S("sut", "Greenwood", "kale_onu")),
    "top kapma": G(S("top_kapma", "Salih Özcan"), S("pas", "Salih Özcan"), S("ara_pas", "Orkun Kökçü", "ceza_yayi"), S("sut", "Vlahovic", "sol_capraz", kose="kaleci_sol")),
    "korner": G(S("korner", "Hadergjonaj", "sag_korner"), S("indirme", "Lima", "on_direk"), S("sut", "Cedric", "arka_direk")),
    "kaleciden dönen": G(S("calim", "Göktan", "sag_kanat"), S("pas", "Göktan"), S("kurtarilan_sut", "Kyziridis"), S("sut", "Kyziridis"), kaleci="İrfan Can"),
    "serbest vuruş": G(S("serbest_vurus", "Dia Saba", "sag_capraz_disi")),
    "savunmadan seken": G(S("savunmadan_seken", "Kharebashvili", "sol_kanat"), S("sut", "Umut Güneş", "sol_capraz", kose="uzak")),
    "kafa": G(S("orta", "Traore", "sag_kanat"), S("kafa", "Koita", "ceza_sahasi")),
    "uzun ara pası": G(S("ara_pas", "Berkan Kutlu", "orta_alan"), S("sut", "Gulliksen", "savunma_arkasi", kose="kaleci_sol"), kaleci="Onana"),
    "yalnız asist": G(S("pas", "bilinmiyor"), S("sut", "Olaitan", "ceza_disi")),
}


def test_every_goal_type_builds_clean_scene():
    for name, g in GOALS.items():
        for seed in range(6):
            sc = sahne.build(g, seed)
            assert 2 < sc["goal"] < 14, (name, sc["goal"])
            b = sc["ball"]
            at = b[int(round(sc["goal"] * 60))]
            assert abs(at[0] - 34) < 3.4 and abs(at[1]) < .5, (name, at)          # top iki direğin arasından girer
            assert (b[: int(sc["goal"] * 60) - 1, 1] > -.2).all(), name
            assert 9 <= sum(p["team"] != "G" for p in sc["players"]) <= 20, name


def test_ball_side_follows_text():
    left, right = sahne.build(GOALS["cizgiye inip pas"]), sahne.build(GOALS["kafa"])
    assert left["ball"][60][0] < 25 and right["ball"][60][0] > 43
    assert sahne.build(GOALS["top kapma"])["gx"] > 34                            # kalecinin solu = hücumun sağı


MATCH = dict(home="Beşiktaş", away="Rizespor", home_score=3, away_score=0, home_color="", away_color="", goals=[
    dict(minute="44'", minute_text="44", player="V. Cerny", side="home"),
    dict(minute="74'", minute_text="74", player="D. Vlahovic", side="home", penalty=False)])
PICK = dict(minute="74", side="home", score=(3, 0), player="D. Vlahovic", espn_minute="74", text="")


def test_compose_timeline_and_texts():
    for name, g in GOALS.items():
        d = gm.compose(MATCH, g, PICK, seed=1)
        json.dumps(d)
        vg, vr, ve, dur = d["v"]
        assert 0 < vg < vr < ve < dur <= 32, (name, d["v"])
        t = [c[0] for c in d["caps"]]
        assert t == sorted(t) and len(set(t)) == len(t), (name, t)
        assert all("None" not in c[1] + c[2] and "bilinmiyor" not in c[1] + c[2] for c in d["caps"])
        assert d["score"] == ["2-0", "3-0"] and d["scorer"] in {p["name"] for p in d["players"]}
        assert sum(r[2] for r in d["goals"]) == 1


def test_caption_rules():
    for g in GOALS.values():
        cap = gm.caption(MATCH, PICK, g, "Süper Lig")
        assert not gunluk_seri.BAIT_RE.search(cap) and len(re.findall(r"#\w+", cap)) <= 5, cap
        assert "bilinmiyor" not in cap and "temsilidir" in cap


def test_kits_never_alike():
    teams = [*gm.KITS, "Kızılyıldız", "Real Madrid"]
    for h in teams:
        for a in teams:
            if h != a:
                x, y = gm.kits(h, a, "d00000", "ffffff")
                assert x[:3] != y[:3] and gm._dist(x[0], y[0]) + gm._dist(x[1], y[1]) > 120, (h, a, x, y)


def test_audio_file():
    import wave
    with tempfile.TemporaryDirectory() as t:
        d = gm.compose(MATCH, GOALS["kafa"], PICK)
        vg, vr, ve, dur = d["v"]
        gol_maket_ses.write(Path(t) / "s.wav", dur, vg, vr, ve, (d["K"], d["K2"]), d["kicks"])
        w = wave.open(str(Path(t) / "s.wav"))
        assert abs(w.getnframes() / w.getframerate() - dur) < .05


REPORT = ("44. dakikada Beşiktaş öne geçti. Vlahovic'in pasıyla ceza sahası içi sağ çaprazında topla buluşan Cerny'nin sol ayağıyla "
          "yerden sert şutunda, meşin yuvarlak yakın köşeden yan direğin içine çarparak filelerle buluştu: 1-0.\n"
          "50. dakikada Beşiktaş, penaltıdan bir gol daha buldu: 2-0.")
EV = dict(tr_date="2026-12-20", home="Beşiktaş", away="Rizespor", home_id="1", away_id="2", home_score="2", away_score="0", state="post",
          goals=[dict(minute="44'", player="V. Cerny", team_id="1"), dict(minute="50'", player="J. Olaitan", team_id="1", penalty=True)])


class _R:
    def __init__(self, obj):
        self.obj = obj

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(self.obj, ensure_ascii=False)}]}}]}


def _gen(obj):
    return lambda payload, timeout=40: (_R(obj), "m")


GOOD = {"golcu": "Cerny", "takim": "dep", "kaleci": "", "adimlar": [
    {"tip": "pas", "oyuncu": "Vlahovic", "bolge": "orta_alan", "alinti": "Vlahovic'in pasıyla"},
    {"tip": "sut", "oyuncu": "Cerny", "bolge": "sag_capraz", "ayak": "sol", "kose": "yakin", "alinti": "Cerny'nin sol ayağıyla yerden sert şutunda"}]}


def test_find_goal_uses_espn_side_and_text():
    m, pick, goal = gm.find_goal(EV, "Beşiktaş", "Rizespor", bot.gecenin_sonuclari.is_big4, REPORT, _gen(GOOD))
    assert goal["takim"] == "ev" and goal["adimlar"][0]["bolge"] == "bilinmiyor" and pick["score"] == (1, 0)
    fake = json.loads(json.dumps(GOOD))
    fake["adimlar"][0]["oyuncu"] = "Orkun"                                      # yazıda olmayan oyuncu
    assert gm.find_goal(EV, "Beşiktaş", "Rizespor", bot.gecenin_sonuclari.is_big4, REPORT, _gen(fake)) is None
    corner = json.loads(json.dumps(GOOD))
    corner["adimlar"][0]["tip"] = "korner"                                      # yazıda korner yok
    assert gm.find_goal(EV, "Beşiktaş", "Rizespor", bot.gecenin_sonuclari.is_big4, REPORT, _gen(corner)) is None


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=bot.TR_TZ)


def _wire(build, publish=True):
    pub = []
    bot.save_posted = lambda d: None
    bot.write_step_summary = lambda *a, **k: None
    bot.fetch_espn_scoreboard = lambda s, lg, d: [EV] if lg == "tur.1" and d == "20261220" else []
    bot.gol_maket.build = build
    bot.video_reels.probe_media = lambda p: {"duration": 22.0}
    bot.video_reels.verify_reel = lambda *a: (True, "ok")
    bot._publish_video_special = lambda *a: pub.append(a) or publish
    return pub


def test_bot_once_per_match_and_day():
    d = {}
    pub = _wire(lambda *a, **k: {"title": "t", "caption": "c"})
    assert bot.try_goal_model_reel(NOW.replace(hour=3), d) is False              # gece
    assert bot.try_goal_model_reel(NOW, d) is True
    assert bot.try_goal_model_reel(NOW + timedelta(hours=2), d) is False         # aynı gün
    d["gol_maket"]["last"] = "2026-12-01"
    assert bot.try_goal_model_reel(NOW, d) is False and len(pub) == 1            # aynı maç


def test_bot_failures_fall_through():
    d = {}

    def boom(*a, **k):
        raise RuntimeError("çizim")
    pub = _wire(boom)
    for _ in range(6):
        assert bot.try_goal_model_reel(NOW, d) is False
    assert d["gol_maket"]["tries"] == {gm.match_key(EV): gm.MAX_TRIES} and not pub
    d = {}
    _wire(lambda *a, **k: {"title": "t", "caption": "c"}, publish=False)
    assert bot.try_goal_model_reel(NOW, d) is False and not d["gol_maket"].get("done")


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
