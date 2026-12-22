"""Gol maketi verisi testleri (ağ ve Gemini yok). Çalıştır: python3 tests/test_gol_maket_veri.py"""
import copy, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gol_maket_veri as v  # noqa: E402

# Gerçek maç yazılarından gol ve gol olmayan cümleler
G = {
    "torreira": "10. dakikada Jakobs'un sol kanattan ortasında penaltı noktasında topla bulunan Barış Alper Yılmaz, dokunuşuyla meşin yuvarlağı Torreira'ya aktardı. Bu oyuncunun altıpas gerisinden vuruşunda, top ağlarla buluştu: 1-0.",
    "cedric": "89. dakikada Alanyaspor beraberliği yakaladı. Hadergjonaj'ın sağ taraftan kullandığı kornerde ön direkteki Lima'nın arka direğe çevirdiği topta Cedric, yaptığı dokunuşla ağları sarstı: 1-1.",
    "vlahovic": "74. dakikada siyah-beyazlı takım bir gol daha buldu. Savunmadan çıkmaya çalışan Çaykur Rizespor'da Varesanovic'ten topu kapan Salih Özcan, pasını bekletmeden ceza sahası çizgisi üzerindeki Orkun Kökçü'ye çıkardı. Orkun'un ara pasıyla ceza sahası sol çaprazında topla buluşan Vlahovic, şık bir vuruşla meşin yuvarlağı kalecinin solundan filelere gönderdi: 3-0.",
    "kyziridis": "22. dakikada konuk ekip beraberlik golünü buldu. Sağdan ceza sahasına giren Göktan Gürpüz, Gouveia'dan sıyrıldıktan sonra topu içeriye çevirdi. Kyziridis'in ilk vuruşunda İrfan Can Eğribayat gole izin vermezken kaleciden dönen topu takip eden Yunan futbolcunun ikinci şutunda meşin yuvarlak filelere gitti: 1-1.",
    "greenwood": "51. dakikada Fenerbahçe'de Archie Brown'ın sol kanatta çizgiye indi. Brown'ın pasında Greenwood kale önünde tek vuruşla topu ağlarla buluşturdu. 3-1",
    "muriqi": "46. dakikada Fenerbahçe'de Archie Brown'ın sol kanattan ortasında Vedat Muriqi ön direkte topa dokundu ve Onana'yı mağlup etti: 2-1",
    "skriniar": "44. dakikada Fenerbahçe'de Greenwood'un kullandığı köşe vuruşunda Milan Skriniar kafayla topu ağlara yolladı: 1-1",
    "cerny": "44. dakikada Beşiktaş öne geçti. Vlahovic'in pasıyla ceza sahası içi sağ çaprazında topla buluşan Cerny'nin sol ayağıyla yerden sert şutunda, meşin yuvarlak yakın köşeden yan direğin içine çarparak filelerle buluştu: 1-0.",
    "saba": "10. dakikada ev sahibi ekip farkı 2'ye çıkardı. Dia Saba, sağ çaprazdan kullandığı serbest vuruşta topu barajın üzerinden aşırarak ağlarla buluşturdu: 2-0.",
    "orban": "14. dakikada Dia Saba'nın ara pasıyla ceza sahasında kaleciyle karşı karşıya kalan Orban, topu ağlarla gönderdi ve Amed Sportif Faaliyetler'i 3-0 öne geçirdi.",
    "koita": "19. dakikada Gençlerbirliği 1-0 öne geçti. Traore'nin sağ kanattan ceza sahasına ortasında Koita, kafa vuruşuyla topu ağlara gönderdi.",
    "folcarelli": "43. dakikada Trabzonspor, öne geçti. Muçi'nin sağdan ortasında savunmadan seken topu önünde bulan Folcarelli, gelişine bir vuruşma meşin yuvarlağı kaleci Gutesa'nın sol tarafından filelere gönderdi: 0-1",
    "gulliksen": "90+5. dakikada Kocaelispor'un golü geldi. Berkan Kutlu'nun orta alandan pasında savunmanın arkasında topla buluşan Gulliksen ceza alanı içine girerek kaleci Onana ile karşı karşıya kaldı. Bu oyuncunun yerden şutunda, meşin yuvarlak Onana'nın solundan filelere gitti: 0-1.",
}
NO_GOAL = [
    "Siyah-beyazlı ekipte galibiyet gollerini 44. dakikada Cerny, 50. dakikada Olaitan ve 74. dakikada Vlahovic kaydetti.",
    "Karşılaşmaya hızlı başlayan sarı-kırmızılılar, 11. dakikada Lucas Torreira'nın golüyle öne geçti.",
    "12. dakikada Fenerbahçe'de Greenwood bir anda Kasımpaşa savunmasının arkasına sarktı. Greenwood'un pasında Muriqi topu ağlara yolladı ancak ofsayt gerekçesiyle gol iptal edildi.",
    "58. dakikada Samsunspor'da Bayo'nun kaydettiği gol iptal edildi.",
    "34. dakikada Trabzonspor tehlikeli bir atağı gole dönüştüremedi. Mustafa Eskihellaç'ın sol taraftan pasında, ceza alanı içide Saviolo'nun vuruşunda filelere doğru giden top Nakayama'ya çarparak uzaklaştı.",
    "29. dakikada kazanılan penaltı atışında topun başına Vedat Muric geçti. Bu futbolcunun vuruşunda kaleci Onana gole izin vermedi.",
    "10. dakikada ev sahibi takım gole çok yaklaştı. Koita'nın pasında penaltı noktasının solunda topla buluşan Tongya'nın şutunda Çağlar Söyüncü meşin yuvarlağı çizgiden çıkardı.",
    "84. dakikada ceza alanı dışından Aral Şimşir'in sert şutunda top direkten döndü.",
]


def step(tip, oyuncu, bolge, alinti, **kw):
    return {"tip": tip, "oyuncu": oyuncu, "bolge": bolge, "alinti": alinti, **kw}


def goal(golcu, adimlar, takim="ev", kaleci=""):
    return {"golcu": golcu, "takim": takim, "kaleci": kaleci, "adimlar": adimlar}


GOOD = {
    "greenwood": goal("Greenwood", [
        step("calim", "Brown", "sol_cizgi", "Archie Brown'ın sol kanatta çizgiye indi"),
        step("pas", "Archie Brown", "sol_cizgi", "Brown'ın pasında"),
        step("sut", "Greenwood", "kale_onu", "Greenwood kale önünde tek vuruşla", ayak="", kose="")]),
    "torreira": goal("Torreira", [
        step("orta", "Jakobs", "sol_kanat", "Jakobs'un sol kanattan ortasında"),
        step("indirme", "Barış Alper Yılmaz", "penalti_noktasi", "dokunuşuyla meşin yuvarlağı Torreira'ya aktardı"),
        step("sut", "Torreira", "altipas_gerisi", "altıpas gerisinden vuruşunda")]),
    "vlahovic": goal("Vlahovic", [
        step("top_kapma", "Salih Özcan", "bilinmiyor", "Varesanovic'ten topu kapan Salih Özcan"),
        step("pas", "Salih Özcan", "bilinmiyor", "pasını bekletmeden"),
        step("ara_pas", "Orkun", "ceza_sahasi", "Orkun'un ara pasıyla"),
        step("sut", "Vlahovic", "sol_capraz", "şık bir vuruşla", kose="kaleci_sol", ayak="sag")]),
    "cedric": goal("Cedric", [
        step("korner", "Hadergjonaj", "sag_korner", "Hadergjonaj'ın sağ taraftan kullandığı kornerde"),
        step("indirme", "Lima", "on_direk", "arka direğe çevirdiği topta"),
        step("sut", "Cedric", "arka_direk", "yaptığı dokunuşla ağları sarstı")], "dep"),
    "kyziridis": goal("Kyziridis", [
        step("calim", "Göktan Gürpüz", "ceza_sahasi", "Gouveia'dan sıyrıldıktan sonra"),
        step("pas", "Göktan Gürpüz", "ceza_sahasi", "topu içeriye çevirdi"),
        step("kurtarilan_sut", "Kyziridis", "bilinmiyor", "Kyziridis'in ilk vuruşunda"),
        step("sut", "Kyziridis", "bilinmiyor", "ikinci şutunda")], "dep", "İrfan Can Eğribayat"),
}


def test_goal_paragraphs():
    for name, line in G.items():
        out = v.goal_paragraphs(line)
        assert out == [{"minute": line.split(".")[0], "text": line}], (name, out)
    assert v.goal_paragraphs("\n(İzlemek için tıklayınız)\n".join(NO_GOAL)) == []
    mixed = "\n".join([NO_GOAL[0], G["cerny"], "İzlemek için tıklayın!", NO_GOAL[7], G["gulliksen"]])
    assert [p["minute"] for p in v.goal_paragraphs(mixed)] == ["44", "90+5"]


def test_goal_paragraph_joins_next_line():
    head, tail = G["greenwood"].split(" Brown'ın", 1)
    out = v.goal_paragraphs(f"{head}\nBrown'ın{tail}\nStat: Chobani")
    assert out == [{"minute": "51", "text": G["greenwood"]}], out


class Resp:
    def __init__(self, text):
        self.text = text

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.text}]}}]}


def test_extract():
    seen = {}

    def gen(payload, timeout=0):
        seen.update(payload)
        return Resp("```json\n" + json.dumps(GOOD["greenwood"], ensure_ascii=False) + "\n```"), "m"

    assert v.extract(G["greenwood"], "Fenerbahçe", "Trabzonspor", gen) == GOOD["greenwood"]
    assert seen["generationConfig"] == {"temperature": 0, "responseMimeType": "application/json"}
    assert G["greenwood"] in seen["contents"][0]["parts"][0]["text"]
    assert v.extract("x", "a", "b", lambda *a, **k: (None, "")) is None
    assert v.extract("x", "a", "b", lambda *a, **k: (Resp("bozuk"), "m")) is None
    assert v.extract("x", "a", "b", lambda *a, **k: (Resp("{}"), "m")) is None


def test_validate_good():
    for name, g in GOOD.items():
        out, why = v.validate(copy.deepcopy(g), G[name])
        assert out and why == "", (name, why)
        assert [s["tip"] for s in out["adimlar"]] == [s["tip"] for s in g["adimlar"]]
    out = v.validate(GOOD["greenwood"], G["greenwood"])[0]
    assert out["adimlar"][0]["oyuncu"] == "Archie Brown" and out["adimlar"][0]["bolge"] == "sol_cizgi"
    out = v.validate(GOOD["vlahovic"], G["vlahovic"])[0]
    assert out["adimlar"][2]["oyuncu"] == "Orkun Kökçü", out
    assert out["adimlar"][-1]["kose"] == "kaleci_sol" and out["adimlar"][-1]["ayak"] == "", "metinde ayak yok"
    assert v.validate(GOOD["torreira"], G["torreira"])[0]["adimlar"][1]["oyuncu"] == "Barış Alper Yılmaz"
    assert v.validate(GOOD["kyziridis"], G["kyziridis"])[0]["kaleci"] == "İrfan Can Eğribayat"


def test_validate_bad():
    def run(change, name="torreira"):
        g = copy.deepcopy(GOOD[name])
        change(g)
        return v.validate(g, G[name])

    out, why = run(lambda g: g["adimlar"][0].update(oyuncu="Icardi"))
    assert out is None and "Icardi" in why
    assert run(lambda g: g["adimlar"][0].update(alinti="Jakobs'un sağdan ortasında"))[0] is None
    assert run(lambda g: g["adimlar"][0].update(tip="rovasata"))[0] is None
    assert run(lambda g: g["adimlar"].pop())[0] is None, "son adım gol vuruşu değil"
    assert run(lambda g: g.update(golcu="Jakobs"))[0] is None
    assert run(lambda g: g.update(golcu="Osimhen"))[0] is None
    assert run(lambda g: g.update(adimlar=[]))[0] is None
    assert run(lambda g: g.update(adimlar=g["adimlar"] * 3))[0] is None
    assert run(lambda g: g["adimlar"][-1].update(tip="penalti"))[0] is None
    assert run(lambda g: g.update(takim="x"))[0] is None
    # Uydurma bölge ve köşe silinir, gol reddedilmez
    out = run(lambda g: (g["adimlar"][0].update(bolge="sag_kanat"), g["adimlar"][-1].update(kose="uzak", ayak="sol")))[0]
    assert out["adimlar"][0]["bolge"] == "bilinmiyor"
    assert out["adimlar"][-1]["kose"] == "" and out["adimlar"][-1]["ayak"] == ""
    out = run(lambda g: g["adimlar"][-1].update(bolge="savunma_arkasi"))[0]
    assert out["adimlar"][-1]["bolge"] == "bilinmiyor"


def test_match_goals():
    paras = [{"minute": m, "text": G[n]} for m, n in (("44", "skriniar"), ("46", "muriqi"), ("51", "greenwood"))]

    def eg(minute, player, side):
        return {"minute": minute, "player": player, "side": side, "own_goal": False, "penalty": False}

    espn = [eg("10'", "Mohamed Salah", "away"), eg("43'", "Milan Skriniar", "home"),
            eg("45'+1'", "V. Muric", "home"), eg("51'", "Mason Greenwood", "home")]
    out = v.match_goals(paras, espn, 3, 1)
    assert [(r["minute"], r["score"]) for r in out] == [("44", (1, 1)), ("46", (2, 1)), ("51", (3, 1))], out
    assert out[0]["player"] == "Milan Skriniar" and out[0]["side"] == "home"
    assert v.match_goals(paras, espn, 3, 0) == [], "gol listesi skoru tutmuyor"
    assert v.match_goals(paras, [eg("51'", "Edin Dzeko", "home")], 1, 0) == []
    assert v.match_goals(paras, [eg("70'", "Mason Greenwood", "home")], 1, 0) == []
    late = v.match_goals([{"minute": "90+5", "text": G["gulliksen"]}], [eg("90'+5'", "T. Gulliksen", "away")], 0, 1)
    assert late[0]["score"] == (0, 1)


def page(*slugs):
    return "".join(f'<a href="/haber/{s}">x</a>' for s in slugs)


def article(line):
    return (f"<header>menü</header><article><h1>Başlık</h1><script>var a=1</script><p>{line}</p>"
            "<p>(İzlemek için tıklayınız)</p><h3>TRENDYOL SÜPER LİG ÖZETLERİ İÇİN TIKLAYIN</h3>"
            "<p>ilgili haber</p></article><footer>alt</footer>")


def fake(pages):
    calls = []

    def get(path):
        calls.append(path)
        return pages.get(path, "")

    return get, calls


def test_find_report():
    get, calls = fake({
        "/lig/super-lig": page("besiktas-caykur-rizesporu-agirlayacak-2-eksik", "caykur-rizespor-besiktas-3",
                               "besiktas-caykur-rizespor-2", "besiktas-caykur-rizespor-12"),
        "/haber/besiktas-caykur-rizespor-12": article(G["cerny"].replace("'", "&#x27;"))})
    text = v.find_report("Beşiktaş", "Rizespor", get)
    assert text == f"Başlık\n{G['cerny']}", repr(text)
    assert calls == ["/lig/super-lig", "/haber/besiktas-caykur-rizespor-12"]


def test_find_report_via_other_report_and_sponsors():
    get, calls = fake({
        "/takim/fenerbahce": page("fenerbahce-erzincanspor", "kasimpasa-fenerbahce-16"),
        "/haber/kasimpasa-fenerbahce-16": page("fenerbahce-trabzonspor-15"),
        "/haber/fenerbahce-trabzonspor-15": article(G["muriqi"])})
    assert G["muriqi"] in v.find_report("Fenerbahçe", "Trabzonspor", get)
    assert len(calls) <= v.MAX_REQUESTS
    for slug, home, away in (("galatasaray-corendon-alanyaspor-5", "Galatasaray", "Alanyaspor"),
                             ("genclerbirligi-arca-corum-fk", "Gençlerbirliği", "Çorum FK"),
                             ("basaksehir-erzurumspor-fk", "Istanbul Basaksehir", "Erzurumspor FK"),
                             ("amedspor-goztepe", "Amed SFK", "Göztepe"),
                             ("kizilyildiz-trabzonspor-2", "Red Star Belgrade", "Trabzonspor")):
        get, _ = fake({"/lig/super-lig": page(slug), f"/haber/{slug}": article(G["muriqi"])})
        assert v.find_report(home, away, get), slug


def test_find_report_failures():
    get, calls = fake({})
    assert v.find_report("Galatasaray", "Alanyaspor", get) is None
    assert len(calls) <= v.MAX_REQUESTS

    def boom(path):
        raise OSError("ağ yok")

    assert v.find_report("Galatasaray", "Alanyaspor", boom) is None
    many = [f"konyaspor-goztepe-{i}" for i in range(20)]
    get, calls = fake({"/lig/super-lig": page(*many), **{f"/haber/{s}": page() + " " for s in many}})
    assert v.find_report("Galatasaray", "Alanyaspor", get) is None
    assert len(calls) <= v.MAX_REQUESTS, calls


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            f()
            print("OK", n)
