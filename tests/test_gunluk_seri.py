"""Günlük Reels serisi testleri (ağ yok). Çalıştır: python3 tests/test_gunluk_seri.py"""
import json, os, re, sys
os.environ["GUNLUK_SERI"] = "1"  # akışta kapalı; kod yolu yine denenir
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import follow_outro  # noqa: E402
import gunluk_seri as gs  # noqa: E402

KIND = "news" if hasattr(bot, "NEWS_VIDEO_BRAND") else "sport"
HOUR = 19 if KIND == "news" else 22
published = []
state = {"ok": True}


def at(h, d=22):
    return datetime(2026, 12, d, h, 30, tzinfo=bot.TR_TZ)


NEWS = [
    ("Asgari ücret için komisyon üçüncü toplantısını 24 Aralık'ta yapacak", "Asgari Ücret Tespit Komisyonu üçüncü kez toplanacak."),
    ("Motorine 2 lira 15 kuruş indirim yapıldı", "İndirim gece yarısından itibaren pompaya yansıdı."),
    ("Ocak 2027 emekli zammında ilk oran yüzde 9,49 oldu", "SSK ve Bağ-Kur emeklileri için beş aylık fark hesaplandı."),
    ("Konut kredisi faizleri yüzde 2,69 seviyesine geriledi", "Kamu bankaları yeni oranı bugün uygulamaya aldı."),
]
SPORT = [
    ("Galatasaray, Richarlison transferi için Tottenham ile görüşüyor", "Sarı-kırmızılı kulüp devre arasında golcü arıyor."),
    ("Klay Thompson NBA'de 3 bin üçlük barajını aştı", "Miami karşılaşmayı kazanarak 20. galibiyetini aldı."),
    ("Fenerbahçe Basketbol'da iki oyuncu derbide yok", "Kadroda iki eksik bulunuyor ve hazırlıklar sürüyor."),
    ("Kayserispor FIFA'dan ceza aldı", "Kulüp eski futbolcularına ödeme yapacak ve faiz de işleyecek."),
]
ROWS = NEWS if KIND == "news" else SPORT


def data(rows=ROWS):
    return {"urls": [], "daily_counts": {}, "today_items": [
        {"title": t, "sum": s, "category": "X", "source": "S", "d": "2026-12-22"} for t, s in rows]}


bot.fetch_candidate_news = lambda urls: []
bot.generate_content = lambda *a, **k: (None, "")
bot.save_posted = lambda d: None
bot.write_step_summary = lambda *a, **k: None
bot.video_reels.render_data_reel = lambda *a, **k: {"credit": "", "records": []}
bot.video_reels.fetch_recent_quakes = lambda **k: ([], "")
if KIND == "sport":
    bot.haftalik_siralama.due = lambda *a: None  # haftalık sıralama serisi ayrı test edilir (tests/test_haftalik_siralama.py)
    bot.fetch_espn_scoreboard = lambda *a, **k: []
    bot.fetch_superlig_standings = lambda *a, **k: []
    bot.fetch_mackolik_fixtures = lambda *a, **k: []
    bot.fetch_euroleague_games = lambda *a, **k: []


def _pub(d, now, cap, res, ctx):
    published.append((ctx, cap))
    return state["ok"]


bot._publish_video_special = _pub


def test_once_per_day_and_numbering():
    d = data()
    published.clear()
    assert bot.try_video_special_reel(at(HOUR), d, "") is True
    assert published[-1][0] == "seri 1", published
    assert not gs.due(d, at(HOUR + 1), KIND), "aynı gün ikinci bölüm çıkmamalı"
    if KIND == "sport":
        assert not gs.due(d, at(0, 23), KIND), "gece yarısından sonra aynı gecenin ikinci bölümü çıkmamalı"
    d["today_items"] = [dict(i, d="2026-12-23") for i in d["today_items"]]
    assert gs.due(d, at(HOUR, 23), KIND)
    assert gs.next_no(d) == 2


def test_failed_publish_falls_through_and_retries():
    d = data()
    state["ok"] = False
    try:
        assert bot.try_daily_series_reel(at(HOUR), d) is False
        assert gs.next_no(d) == 1 and gs.due(d, at(HOUR + 1), KIND)
        assert bot.try_daily_series_reel(at(HOUR + 1), d) is False
        assert not gs.due(d, at(HOUR + 1), KIND), "2 denemeden sonra tur normal habere kalmalı"
    finally:
        state["ok"] = True


def test_works_when_daily_special_limit_full():
    d = data()
    d["video_specials"] = {"2026-12-22": ["a", "b", "c"]}
    assert bot.try_video_special_reel(at(HOUR), d, "") is True
    assert bot.try_video_special_reel(at(HOUR), d, "") is False


def test_too_few_items():
    d = data(ROWS[:2])
    published.clear()
    assert bot.try_daily_series_reel(at(HOUR), d) is False and not published


def test_caption_rules():
    items = gs.pick_episode(KIND, data(), at(HOUR))
    assert len(items) == 3
    caps = [gs.build_caption(KIND, items, n, at(HOUR), gs.SERIES[KIND]["follow"][n % 3]) for n in range(3)]
    assert len(set(caps)) == 3
    for c in caps:
        assert not gs.BAIT_RE.search(c), c
        assert "takip et" in c[:300].lower() and len(re.findall(r"#\w+", c)) <= 5
        assert "19:30" not in c and "20.00" not in c
        clean = bot.sanitize_and_validate_caption(bot.put_reel_follow_line(c))
        assert clean.lower().count("takip et") == 1, clean
    for cfg in gs.SERIES.values():
        assert not any(gs.BAIT_RE.search(x) for x in (cfg["outro"], *cfg["follow"]))


def test_sensitive_and_invest_excluded():
    now = at(HOUR)
    for t in ("İBB yolsuzluk davasında 1.234 sayfalık mütalaa verildi", "Kripto para yatırımcısına vergi geliyor iddiası",
              "Uzman isimden altın yorumu: Bu seviyeden alım yapın", "Maaşını alamayan işçi hayatını kaybetti"):
        assert gs.score_item({"t": t, "s": ""}, "news", now) <= 0, t
    for t in ("Süper Lig'de bahis soruşturması: 3 futbolcu tutuklandı", "Galatasaray maçı hangi kanalda, saat kaçta?"):
        assert gs.score_item({"t": t, "s": ""}, "sport", now) <= 0, t
    assert gs.topic_of("Zaman yönetimi eğitimi başladı", "news")[0] == ""


def test_ai_text_grounding():
    it = {"t": "Sağlık Bakanlığı 8 bin 939 işçi alacak", "s": "Başvurular 22-28 Aralık 2026 tarihleri arasında yapılacak."}
    ok = {"baslik": "Sağlık Bakanlığı 8.939 sürekli işçi alacak", "vurgu": "8.939", "detay": "Başvurular 22-28 Aralık arasında yapılacak."}
    v = gs.validate_ai(ok, it)
    assert v and v["big"] == "8.939" and v["detail"], v
    assert gs.validate_ai(dict(ok, baslik="Sağlık Bakanlığı 9.500 işçi alacak"), it) is None
    assert gs.validate_ai(dict(ok, baslik="Kararı duyuran Mehmet Şimşek 8.939 işçi dedi"), it) is None
    assert gs.validate_ai(dict(ok, vurgu="%50"), it)["big"] == "8.939"
    assert gs.validate_ai(dict(ok, detay="Başvuru için yorumlara yazın."), it)["detail"] == ""


def test_shifted_ids_matched_to_right_news():
    items = [{"t": t, "s": s} for t, s in NEWS]
    raw = json.dumps([{"id": i + 1, "baslik": t} for i, (t, _s) in enumerate(NEWS)])

    class R:
        def json(self): return {"candidates": [{"content": {"parts": [{"text": raw}]}}]}
    out = gs.write_texts(items, "news", lambda *a, **k: (R(), "m"))
    assert len(out) == 3 and all(o["head"] == o["t"] for o in out), out


def test_ai_cannot_add_claims():
    it = {"t": "Klay Thompson 3 bin barajını aştı", "s": "Miami maçında 18 sayı attı."}
    assert gs.validate_ai({"baslik": "Klay Thompson 3 bin üçlükle NBA'de bir ilki başardı"}, dict(it, s=it["s"] + " NBA")) is None
    assert gs.validate_ai({"baslik": "Klay Thompson 3 bin barajını aştı"}, it)


def test_big_figure_explained_on_card():
    it = {"t": "Kartlı ödemeler 3 trilyon lirayı aştı", "s": "Artış yüzde 34 oldu."}
    v = gs.validate_ai({"baslik": "Kartlı ödemeler 3 trilyon lirayı aştı", "vurgu": "%34", "detay": ""}, it)
    assert v["big"] == "3 trilyon TL" or v["big"] == "3 trilyon", v


def test_impact_zero_dropped_and_side_figure_not_big():
    it = {"t": "Trabzonspor, Aksel Baran Potur için temaslara başladı", "s": "Futbolcu bu sezon 5 gol attı."}
    v = gs.validate_ai({"etki": 2, "baslik": it["t"], "vurgu": "5 gol", "detay": "Futbolcu bu sezon 5 gol attı."}, it, "sport")
    assert v["big"] == "" and gs.topic_of(v["head"], "sport")[0] == "TRANSFER", v
    assert gs.validate_ai({"etki": 0, "baslik": it["t"]}, it, "sport") is None and it["skip"]


def test_basketball_and_clock():
    assert gs.topic_of("Galatasaray MCT Technic, Cibona Zagreb'i konuk edecek", "sport")[0] == "BASKETBOL"
    it = {"t": "Galatasaray yarın saat 20.00'de sahada", "s": ""}
    assert gs.validate_ai({"baslik": it["t"], "vurgu": "20.00"}, it, "sport")["big"] == ""
    assert gs.topic_of("Kariyer değiştirenlere 200 bin dolar verilecek", "news")[0] != "DÖVİZ"
    assert gs.topic_of("Dolar kuru haftaya yükselişle girdi", "news")[0] == "DÖVİZ"


def test_vague_head_rejected():
    it = {"t": "Emekli zammında ilk oran yüzde 9,49", "s": "Oranlar belli oldu."}
    assert gs.validate_ai({"baslik": "Emekli zammında oranlar belli oldu"}, it) is None
    assert gs.validate_ai({"baslik": "Emekli zammında ilk oran yüzde 9,49"}, it)["big"] == "%9,49"


def test_vague_statement_head():
    for h in ("Belözoğlu, Asensio hakkında açıklama yaptı", "Başkan transfer üzerine konuştu"):
        assert gs._VAGUE_RE.search(h)
    assert not gs._VAGUE_RE.search("Kulüp, Asensio'nun üç hafta yok olduğunu açıkladı")


def test_topic_label_not_misleading():
    # Fiyat düşerken karta büyük "ZAM" yazılmıştı (22.12.2026 denemesi)
    assert gs.topic_of("Palamut bolluğu nedeniyle balık fiyatları üç yıl önceki seviyeye indi", "news")[0] == "FİYAT"
    assert gs.topic_of("Kasım ayında kartlı ödemelerin tutarı 3 trilyon lirayı aştı", "news")[0] == "KART"
    assert all(lbl != "ZAM" for lbl, _p, _n in gs._NEWS_TOPICS)


def test_fx_filler():
    fx = gs.fx_item([("d", 42.0)] * 5 + [("d", 42.21)], [("d", 50.0)] * 6)
    fx2 = gs.fx_item([("d", 42.0)] * 5 + [("d", 42.21)], [("d", 50.0)] * 5)
    assert fx2 is None and fx["big"] == "42,21 TL" and "yüzde 0,50 arttı" in fx["head"] and "değişmedi" in fx["detail"], fx
    assert len(fx["detail"]) <= gs.MAX_DETAIL
    items = gs.pick_episode("news", data(NEWS[:2]), at(19), filler=lambda: fx)
    assert len(items) == 3 and items[-1] is fx
    assert gs.pick_episode("news", data(NEWS[:1]), at(19), filler=lambda: fx) == []


def test_gemini_used_and_broken_json_safe():
    class R:
        def __init__(self, t): self.t = t
        def json(self): return {"candidates": [{"content": {"parts": [{"text": self.t}]}}]}
    # Gemini hiçbirini uygun bulmadıysa kural tabanlı metinle zorlanmaz
    assert gs.pick_episode(KIND, data(), at(HOUR), generate=lambda *a, **k: (R("[]"), "m")) == []
    for txt in ("bozuk", json.dumps([None])):
        assert len(gs.pick_episode(KIND, data(), at(HOUR), generate=lambda *a, **k: (R(txt), "m"))) == 3


def test_fresh_items_locked_and_flagged():
    d = data([])
    items = [{"t": f"Haber {i} başlığı", "s": "", "head": "h", "fresh": True, "link": f"u{i}", "c": "X"} for i in range(3)]
    gs.mark_done(d, at(HOUR), items)
    assert d["urls"] == ["u0", "u1", "u2"] and all(i["seri"] for i in d["today_items"])


def test_same_match_not_twice():
    m = gs.match_item("Trabzonspor", "Kocaelispor", 0, 1, "Süper Lig", [{"minute": "63'", "player": "Gulliksen"}])
    assert m["big"] == "0-1" and "63' Gulliksen" in m["detail"]
    pool = [m, {"t": "Trabzonspor sahasında Kocaelispor'a yenildi", "s": "", "c": "SÜPER LİG", "d": "2026-12-22"}]
    assert len(gs.rank_items(pool, "sport", at(22), [])) == 1


def test_big_figure():
    assert gs.big_figure("Motorine 2 lira 15 kuruş zam", "news") == "2,15 TL"
    assert gs.big_figure("Emekli zammı yüzde 9,49 oldu", "news") == "%9,49"
    assert gs.big_figure("Bakanlık 8 bin 939 işçi alacak", "news") == "8 bin 939"
    assert gs.big_figure("2026-2027 sezonu başladı", "sport") == ""
    assert gs.big_figure("Trabzonspor 0-1 Kocaelispor", "sport") == "0-1"


def test_whole_compound_figures():
    """26.12.2026: "1 milyon 750 bin lira" kartta "1 milyon" diye çıktı."""
    for t, want in {
        "Kentsel dönüşüme 1 milyon 750 bin liraya kadar destek": "1 milyon 750 bin TL",
        "Bütçe 2 milyar 350 milyon 400 bin liraya çıktı": "2 milyar 350 milyon 400 bin TL",
        "Asgari ücret net 36 bin 521 lira oldu": "36 bin 521 TL",
        "Yatırımlar 2,3 trilyon lirayı aştı": "2,3 trilyon TL", "Destek 1.750.000 TL oldu": "1.750.000 TL",
        "5 milyon 200 bin emekliye ödeme": "5 milyon 200 bin", "Prim 1,5 puan indi": "1,5 puan",
        "Ceza 1.052 lira 15 kuruş": "1.052,15 TL", "Ceza 1 bin 52 lira 50 kuruş": "1.052,50 TL",
        "Ödeme bin 500 lira oldu": "1.500 TL", "Ödeme iki bin 500 lira oldu": "", "Ceza 1 buçuk milyon lira": "1,5 milyon TL",
        "Zam yüzde 20-25 bekleniyor": "%20-25", "Destek 25-30 bin lira": "25-30 bin TL",
        "Başvuran 5 milyon 26 Aralık'ta açıklandı": "5 milyon", "750 bin 3 gün içinde yatacak": "750 bin", "12 binada tadilat": "",
    }.items():
        assert gs.big_figure(t, "news") == want, (t, gs.big_figure(t, "news"))


def test_ai_figure_not_cut():
    it = {"t": "İzmir'de kentsel dönüşüme 1 milyon 750 bin liraya kadar destek", "s": "Oran yüzde 50 olacak."}
    for v in ("1 milyon", "1 milyon TL", "750 bin TL", "1 milyon 750 bin lira", "", "%50"):
        assert gs.validate_ai({"baslik": it["t"], "vurgu": v}, it)["big"] == "1 milyon 750 bin TL", v
    assert gs.validate_ai({"baslik": "İzmir'de kentsel dönüşüme 1 milyon liraya kadar destek"}, it) is None
    k = {"t": "Motorine 2 lira 15 kuruş zam", "s": ""}
    assert gs.validate_ai({"baslik": k["t"], "vurgu": "15 kuruş"}, k)["big"] == "2,15 TL"
    b = {"t": "Zam yüzde 2 buçuk olacak", "s": ""}
    assert gs.validate_ai({"baslik": b["t"], "vurgu": "%2"}, b)["big"] == "%2,5"
    z = {"t": "Emekliye yüzde 20 zam ve 20 bin lira ikramiye", "s": ""}
    assert gs.validate_ai({"baslik": z["t"], "vurgu": "%20"}, z)["big"] == "%20"


def test_no_generic_word_in_big_type():
    """Rakamsız maddede konu adı yalnız küçük etikettir; sığmayan rakam bölümü düşürmez."""
    dr, seen, frames = gs.dr, [], []
    old = dr._text, dr._encode, dr._fit_text
    scenes, gs.hf_kart.scenes = gs.hf_kart.scenes, lambda *a, **k: False  # Pillow kareleri denetlenir
    dr._text = lambda d, xy, s, f, *a, **k: (seen.append((s, f.size)), old[0](d, xy, s, f, *a, **k))[1]
    dr._encode = lambda fr, *a, **k: frames.extend(im.size for i, im in enumerate(fr) if i % 60 == 0)
    items = [{"head": "Üretici birlikleri yeni çiğ süt sözleşmelerinden memnun", "detail": "", "big": "", "topic": tp, "c": "EKONOMİ"} for tp in ("KART", "")]
    items.append({"head": "Bütçe açığı arttı", "detail": "", "big": "888 milyar 888 milyon 888 bin 888 dolar", "topic": "FİYAT", "c": "EKONOMİ"})
    try:
        gs.render_series_reel("x.mp4", "news", items, 1, "26 Aralık 2026", {"handle": "@manset.otesi", "accent": (220, 38, 38)})
    finally:
        dr._text, dr._encode, dr._fit_text = old
        gs.hf_kart.scenes = scenes
    assert any("sözleşmelerinden" in s for s, _z in seen)  # büyüyen başlıkta sözcük bölünmez
    assert frames and {s for s, _z in seen} >= {"KREDİ KARTI", "EKONOMİ", "FİYAT"}
    assert all(z <= 40 for s, z in seen if s in ("KART", "KREDİ KARTI", "EKONOMİ", "FİYAT")), seen


def test_outro_reason_single_use():
    follow_outro.set_next_reason("Her akşam")
    follow_outro.append_follow_outro("/yok.mp4", KIND)
    assert follow_outro._next_reason == ""


def test_upcoming_match_and_volleyball_label():
    now = datetime(2026, 12, 22, 22, 15)
    base = {"c": "SPOR", "d": "2026-12-22 12:00"}
    t1 = dict(base, t="Galatasaray MCT Technic, Cibona Zagreb'i konuk edecek", s="Karşılaşma saat 20.00'de başlayacak.")
    assert gs.score_item(t1, "sport", now) <= 0
    t2 = dict(base, t="Fenerbahçe Medicana, Aras Kargo'yu 3-0 yendi", s="Sultanlar Ligi'nde sarı lacivertliler kazandı.")
    assert gs.score_item(t2, "sport", now) > 0
    assert gs.topic_of(t2["t"], "sport")[0] == "VOLEYBOL"


def test_channel_from_text_and_strip():
    assert gs.text_channel("Maç yarın oynanacak. Karşılaşma HT Spor'dan canlı yayınlanacak.") == "HT Spor"
    assert gs.text_channel("Mücadele beIN Sports 2'de yayınlanacak.") == "beIN Sports 2"
    assert gs.text_channel("TRT Spor'a konuşan başkan transferi anlattı.") == ""
    now = at(22)
    it = {"t": "Galatasaray yarın Muşspor'u konuk edecek", "s": "Karşılaşma saat 20.30'da başlayacak.", "c": "SPOR", "d": "2026-12-22"}
    assert gs.score_item(dict(it), "sport", now) <= 0
    it["kickoff"] = gs.kickoff_label(at(20, 23), "A Spor / ATV")
    assert it["kickoff"] == "23 Aralık 20:30 • A Spor / ATV" and gs.score_item(it, "sport", now) > 0
    out = dict({"c": "SPOR", "d": "2026-12-22"}, t="Fenerbahçe'de 8 yabancı futbolcu Erzincanspor maçında oynamayacak", s="")
    assert gs.score_item(out, "sport", now) == 0  # maç başladıysa bayat haber
    items = [dict(it, head="Galatasaray, Muşspor'u konuk edecek", detail="", big="", topic="FUTBOL")] * 3
    assert "Maç: 23 Aralık 20:30 • A Spor / ATV." in gs.build_caption("sport", items, 1, now, "takip")


def test_kickoff_lookup():
    if KIND != "sport":
        return
    ev = {"label": "Türkiye Kupası", "home": "Galatasaray", "away": "Muşspor", "tr_time": "20:30", "tr_date": "2026-12-23",
          "state": "pre", "substate": ""}
    pl = dict(ev, label="PL", home="Man. City", away="Everton")
    old = bot.fetch_mackolik_fixtures, bot.fetch_euroleague_games, bot.fetch_bein_guide
    bot.fetch_mackolik_fixtures = lambda d, **k: [dict(ev), dict(pl)] if d == "2026-12-23" else []
    bot.fetch_euroleague_games = lambda n: []
    bot.fetch_bein_guide = lambda n: [("beIN Sports 3", "20:30", "Manchester City - Everton")] if n.day == 23 else []
    try:
        f = bot._series_kickoff(at(22))
        assert f({"t": "Galatasaray kupada Muşspor'u ağırlıyor", "s": ""}) == "23 Aralık 20:30 • A Spor / ATV"
        assert f({"t": "Galatasaray, Muşspor maçını TRT Spor'da canlı yayında oynayacak", "s": ""}).endswith("• TRT Spor")
        assert f({"t": "Manchester City, Everton'ı konuk edecek", "s": ""}) == "23 Aralık 20:30 • beIN Sports 3"
        assert f({"t": "Galatasaray yeni transferini açıkladı", "s": ""}) == ""
        ev["away"] = "Muş Spor"
        f2 = bot._series_kickoff(at(22))
        assert f2({"t": "Galatasaray'da Mustafa sakatlandı", "s": ""}) == "" and f2({"t": "Galatasaray, Muşspor'u ağırlıyor", "s": ""})
        assert f({"t": "Galatasaray Kadın Futbol Takımı Muşspor ile oynayacak", "s": ""}) == ""
        t = {"t": "Beşiktaş GAIN yarın Bursaspor ile karşılaşacak", "s": "Maç saat 19.00'da S Sport ekranlarında yayınlanacak.", "d": "2026-12-22"}
        assert f(t) == "23 Aralık 19:00 • S Sport"
        assert f(dict(t, d="2026-12-20")) == ""
        assert bot._series_kickoff(at(21, 23))({"t": "Galatasaray kupada Muşspor'u ağırlıyor", "s": ""}) == ""  # başladı
    finally:
        bot.fetch_mackolik_fixtures, bot.fetch_euroleague_games, bot.fetch_bein_guide = old


def test_cup_result_and_stale_match():
    if KIND != "sport":
        return
    old = bot.fetch_mackolik_fixtures, bot.bein_enrich_cup_event
    row = lambda lbl, h, a, hs, as_, day: {"label": lbl, "home": h, "away": a, "home_score": hs, "away_score": as_, "tr_time": "20:30",
                                           "tr_date": day, "state": "post", "substate": "", "pen": None}
    days = {"2026-12-21": [row("Süper Lig", "Trabzonspor", "Kocaelispor", "0", "1", "2026-12-21")],
            "2026-12-22": [row("Türkiye Kupası", "Fenerbahçe", "Erzincanspor", "3", "0", "2026-12-22"),
                           row("Türkiye Kupası", "Kasımpaşa", "Yeşilyurt SK", "2", "0", "2026-12-22")]}
    bot.fetch_mackolik_fixtures = lambda d, **k: days.get(d, [])
    bot.bein_enrich_cup_event = lambda ev: dict(ev, goals=[{"minute": "31'", "player": "Nene"}])
    try:
        for now in (at(23), at(0, 23)):
            assert [(m["t"], m["detail"]) for m in bot._series_matches(now)] == [("Fenerbahçe 3-0 Erzincanspor", "Goller: 31' Nene")]
            st = bot._series_stale(now)
            assert st({"t": "Trabzonspor, Süper Lig'de 218 gün sonra sahasında kaybetti"})
            assert not st({"t": "Trabzonspor, Aksel Baran Potur transferi için temaslara başladı"})
            assert not st({"t": "Fenerbahçe kupada Erzincanspor'u 3-0 yendi"}) and not st({"t": "Lakers 110-100 kazandı"})
    finally:
        bot.fetch_mackolik_fixtures, bot.bein_enrich_cup_event = old


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            f()
            print("OK", n)
