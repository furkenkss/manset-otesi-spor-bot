"""Takım logosu testleri (ağ yok). Çalıştır: python3 tests/test_takim_logo.py"""
import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
from PIL import Image, ImageChops  # noqa: E402
import bot  # noqa: E402
import sports_cards as sc  # noqa: E402
import takim_logo as tl  # noqa: E402

TMP = Path(tempfile.mkdtemp())
REAL_FETCH = tl.fetch


def _logo(url):
    return Image.new("RGBA", (200, 200), (200, 30, 30, 255)) if url else None


def test_names():
    ids = {"Galatasaray": 432, "Fenerbahce": 436, "Beşiktaş": 1895, "Ç. Rizespor": 7656, "Amed SK": 132335, "Başakşehir": 7914,
           "Erzurumspor FK": 19267, "B. Dortmund": 124, "M'gladbach": 268, "Man. United": 360, "Atl. Madrid": 1068,
           "Bayern Münih": 132, "Inter": 110, "PSG": 160, "Gençlerbirliği": 996}
    for name, i in ids.items():
        assert tl.url(name).endswith(f"/{i}.png"), (name, tl.url(name))
    assert tl.url("Rockets", "nba").endswith("/nba/500/hou.png")
    assert tl.url("Spurs", "nba").endswith("/sa.png") and "soccer" in tl.url("Spurs")  # iki spor karışmaz
    assert tl.url("Bilinmeyen Kulüp") == "" and tl.url("") == ""


def test_headlines():
    t = lambda s: [n for n, _ in tl.teams_in(s)]
    assert t("Galatasaray'da Fenerbahçe derbisi hazırlığı") == ["Galatasaray", "Fenerbahçe"]
    assert t("Beşiktaşlılar tribünü doldurdu") == ["Beşiktaş"]
    assert t("Inter Miami, Messi ile kazandı") == ["Inter Miami"]
    assert t("Rizespor deplasmanda kazandı") == ["Rizespor"]
    for s in ("Beşiktaş Belediyesi duyurdu", "Galatasaray Üniversitesi rektörü", "Monaco Grand Prix'si başlıyor",
              "Milli takım kampı başladı", "Beşiktaş ilçesinde kaza", ""):
        assert t(s) == [], s
    assert tl.teams_in("Alperen Şengün Rockets'ı sırtladı") == [("Houston Rockets", "nba")]


def test_person_name_is_not_club():
    t = lambda s: [n for n, _ in tl.teams_in(s)]
    # 26.12.2026: oyuncunun adı "Milan", AC Milan logosu çıktı
    assert t("Fenerbahçe'nin en istikrarlı ismi Milan Skriniar") == ["Fenerbahçe"]
    assert t("FENERBAHÇE'DE MİLAN ŠKRINIAR") == ["Fenerbahçe"]
    assert t("FENERBAHCE'DE MILAN SKRINIAR") == ["Fenerbahçe"]
    assert t("Everton Ribeiro'dan veda") == []
    assert t("Inter Milan kazandı") == ["Inter"]
    for s in ("Milan'dan transfer atağı", "Milan derbisi Inter'in", "Milan Teknik Direktörü konuştu",
              "AC Milan Skriniar için teklif yaptı", "Milan, Leao ile anlaştı", "Milan Juventus'u yendi"):
        assert "Milan" in t(s), s
    assert t("Everton, Liverpool'u yendi") == ["Everton", "Liverpool"]
    from kisi_foto import person_names
    assert "Milan Skriniar" in person_names({"title": "Kaptan Milan Skriniar konuştu"})
    import spor_metin
    assert spor_metin.find_clubs("Fenerbahçe'de Milan Skriniar") == ["Fenerbahçe"]


def test_summary_only_own_club():
    tl.fetch = _logo
    n = lambda s: len(tl.news_logos("Klay Thompson 3 bin üçlük barajını aştı", s))
    assert n("Chicago Bulls karşısında 18 sayı attı.") == 0      # rakip
    assert n("Eski Galatasaray futbolcusu emekli oldu.") == 0
    assert n("Icardi, Galatasaray ile Fenerbahçe maçında yok.") == 0
    assert n("Galatasaray'ın yıldızı antrenmana çıktı.") == 1
    assert n("Beşiktaşlı oyuncu sakatlandı.") == 1
    assert n("Dallas Mavericks forması giyen oyuncu 18 sayı attı.") == 1


def test_split():
    assert tl.split_match("Galatasaray-Paris Saint-Germain") == ("Galatasaray", "Paris Saint-Germain")
    assert tl.split_match("Boluspor-Sarıyer") == ("Boluspor", "Sarıyer")
    assert tl.split_match("tek") == ("", "")


def test_short_name_finds_logo():
    short = bot._card_team("Borussia Mönchengladbach")
    assert short != "Borussia Mönchengladbach" and tl.url(short), short


def test_failures_do_not_raise():
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise OSError("ağ yok")
    old, tl.requests = tl.requests, type("R", (), {"get": staticmethod(boom)})
    tl._cache.clear()
    try:
        for i in range(12):
            assert REAL_FETCH(f"https://x/{i}.png") is None
        assert len(calls) == tl.MAX_FAILS  # site kapalıysa tur uzamaz
    finally:
        tl.requests, tl._fails = old, 0
        tl._cache.clear()


def _differs(a, b):
    return ImageChops.difference(Image.open(a).convert("RGB"), Image.open(b).convert("RGB")).getbbox() is not None


def test_cards_show_logo_and_survive_without():
    rows = [{"pos": str(i + 1), "team": n, "p": 1, "w": 1, "d": 0, "l": 0, "gd": "0", "pts": 3} for i, n in enumerate(("Galatasaray", "Yok FK"))]
    g = [{"away_name": "Rockets", "home_name": "Lakers", "away_full": "Houston Rockets", "home_full": "Los Angeles Lakers",
          "away_abbr": "HOU", "home_abbr": "LAL", "away_score": "101", "home_score": "99", "tr_time": "03:00"}]
    fns = {
        "puan": lambda p, lf: sc.build_standings_card(rows, p, "x", "y", logo_fn=lf and tl.get),
        "nba": lambda p, lf: sc.build_nba_results_card(g, p, "x", "y", logo_fn=lf and tl.get_nba),
        "nba_story": lambda p, lf: sc.build_nba_results_story(g, p, "x", "y", logo_fn=lf and tl.get_nba),
        "nba_fikstur": lambda p, lf: sc.build_nba_fixture_card(g, p, "x", "y", logo_fn=lf and tl.get_nba),
        "mac": lambda p, lf: sc.build_match_result_card("Galatasaray", "Fenerbahçe", 1, 0, "L", "x", p,
                                                        logos=lf and tl.pair("Galatasaray", "Fenerbahçe")),
    }
    for name, fn in fns.items():
        a, b, c = (TMP / f"{name}{k}.jpg" for k in "abc")
        tl.fetch = _logo
        fn(a, True)
        fn(b, None)
        assert _differs(a, b), name
        tl.fetch = lambda u: None  # logo inmedi: kart yine çıkar, logosuz haliyle aynı
        fn(c, True)
        assert not _differs(b, c), name


def test_news_and_fixture_cards():
    for fetch, label in ((_logo, "var"), (lambda u: None, "yok")):
        tl.fetch = fetch
        bot.POST_IMAGE, bot.STORY_IMAGE = TMP / f"p_{label}.jpg", TMP / f"s_{label}.jpg"
        bot.build_feed_post_image("FUTBOL", "Galatasaray kampa girdi", "Özet cümlesi burada yer alıyor.", "X", "22.12.2026")
        bot.build_single_story_image({"category": "FUTBOL", "title": "Galatasaray kampa girdi", "summary": "Özet cümlesi.",
                                      "source": "X"}, "22.12.2026")
        bot.build_table_card_image("F", "T", "S", ["20:00 | Galatasaray-Boluspor (Süper Lig)"], "", "22.12.2026", TMP / f"t_{label}.jpg")
    for k in "pst":
        assert _differs(TMP / f"{k}_var.jpg", TMP / f"{k}_yok.jpg"), k


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            tl.fetch = REAL_FETCH
            print("OK", k)
