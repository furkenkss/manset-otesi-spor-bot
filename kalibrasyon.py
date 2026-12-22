"""GEÇİCİ: denetçinin meşru tasarımlarda yanlış alarmını ölçer (birleştirmeden önce silinir)."""
import json, sys, random
from datetime import datetime, timedelta, timezone
from pathlib import Path
import son_denetim as sd
B = sys.modules["__main__"]
now = datetime.now(timezone(timedelta(hours=3))); ds = now.strftime("%d.%m.%Y"); O = Path("dryrun_out"); O.mkdir(exist_ok=True)
SPOR = hasattr(B, "normalize_tr_sports_name")
H = "@mansetotesispor" if SPOR else "@manset.otesi"
def g(name, kind, imgs, cap=""):
    imgs = [Path(p) for p in imgs]
    sd.begin(); r = sd.gate(kind, imgs, cap, H)
    print(f"KALIB {name}: {'ONAY' if r is not None else 'ENGEL'} n={len(imgs)}", flush=True)
    import shutil
    for i, p in enumerate(imgs): shutil.copyfile(p, O / f"k_{name}_{i}{p.suffix}")
def step(name, fn):
    try: fn()
    except Exception as e: print(f"KALIB {name}: HATA {type(e).__name__} {e}", flush=True)
def run():
    data = json.load(open("posted.json"))
    import weekly_quiz as wq
    kind = "sport" if SPOR else "news"
    def quiz():
        qs = wq.build_questions(data.get(wq.POOL_KEY, []), kind, now)[:5]
        g("quiz", "carousel", wq.render_quiz(qs, kind, O), wq.build_quiz_caption(len(qs), kind))
    step("quiz", quiz)
    items = [i for i in data["today_items"] if i.get("sum")][-6:]
    def ozet():
        B.build_story_image(data["today_items"], items[-1], ds); g("gun_ozeti", "story", [B.STORY_IMAGE])
    step("ozet", ozet)
    for n, it in enumerate(items):
        a = {**it, "summary": it["sum"].rsplit(". ", 1)[0] + "."}
        def st(a=a, n=n):
            B.build_single_story_image(a, ds); g(f"haber_story{n}", "story", [B.STORY_IMAGE])
        def po(a=a, n=n):
            B.build_feed_post_image(a["category"], a["title"], a["summary"], a["source"], ds)
            import aciklama_denetcisi as ad
            c, rem, notes = ad.gemini_audit(a["title"], B.build_caption(a), handle=H)
            print(f"KALIB metin{n}: {rem} {notes}", flush=True)
            g(f"haber_post{n}", "post", [B.POST_IMAGE], c)
        step(f"story{n}", st); step(f"post{n}", po)
    if SPOR:
        def puan():
            B.build_superlig_standings_slide(data, ds, "Güncel tablo", O / "puan.jpg"); g("puan", "story", [O / "puan.jpg"])
        step("puan", puan)
        import sports_history as sh
        for k in range(5):
            def tb(k=k):
                sh.build_next_story({}, now + timedelta(days=11 * k), O / f"tb{k}.jpg"); g(f"tarihte{k}", "story", [O / f"tb{k}.jpg"])
            step("tarihte", tb)
        import sports_cards as sc
        def nba():
            evs = []
            for d in (0, 1):
                evs += B.fetch_espn_scoreboard("basketball", "nba", (now - timedelta(days=1 - d)).strftime("%Y%m%d"))
            done_ = [e for e in evs if e["state"] == "post"]; pre = [e for e in evs if e["state"] == "pre"]
            print("KALIB nba", len(done_), len(pre))
            if done_:
                r = B.build_nba_night_slides(done_, ds, "Gecenin NBA sonuçları"); g("nba_sonuc", "carousel", r[0], "Gecenin NBA sonuçları\n\n" + "\n".join(map(str, r[1])) + "\n\n@mansetotesispor\n#nba #basketbol #spor")
            if pre:
                sc.build_nba_fixture_card(pre, O / "nbaf.jpg", ds, "Tüm maç saatleri TSİ"); g("nba_fikstur", "story", [O / "nbaf.jpg"])
        step("nba", nba)
    else:
        import econ_calendar as ec, quake_map as qm
        def takvim():
            for w in range(0, 12):
                t = now + timedelta(days=7 * w); ev = ec.events_for_week(t, None)
                if len(ev) >= 2: g("takvim", "carousel", ec.render_calendar(t, ev, O), ec.build_caption(t, ev)); return
            print("KALIB takvim: olay yok")
        step("takvim", takvim)
        def piyasa():
            snap = B.fetch_live_market_snapshot()
            rows = [f"▲ {l:<10} : {snap[k]:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") for k, l in [("USD", "Dolar/TL"), ("EUR", "Euro/TL"), ("GOLD", "Altın"), ("BIST", "BIST 100")] if snap.get(k)]
            B.build_house_card_image("EKONOMİ ÖZETİ", "PİYASALAR KAPANIŞ ÖZETİ", now.strftime("%d.%m.%Y • Güncel Rakamlar"), rows, ds, B.POST_IMAGE)
            g("piyasa", "post", [B.POST_IMAGE], "PİYASALAR KAPANIŞ ÖZETİ\n\n" + "\n".join(rows) + "\n\n@manset.otesi\n#ekonomi #piyasalar #döviz")
        step("piyasa", piyasa)

    # Bilerek bozuk örnekler: hepsi ENGEL olmalı
    from PIL import Image, ImageDraw
    a = {"title": "Trabzonspor, Kocaelispor'u 2-0 yendi", "summary": "Trabzonspor sahasında Kocaelispor'u iki golle geçti. Goller 23 ve 67. dakikalarda geldi.",
         "category": "SÜPER LİG" if SPOR else "GÜNDEM", "source": "x"}
    if not SPOR:
        a.update(title="Merkez Bankası faizi yüzde 38'den 36'ya indirdi", summary="Merkez Bankası politika faizini yüzde 36'ya indirdi. Karar bugün açıklandı.")
    def card(t=a["title"], s=a["summary"]):
        B.build_feed_post_image(a["category"], t, s, "x", ds); return [B.POST_IMAGE]
    cap = B.build_caption(a)
    g("BOZUK_celiski", "post", card(t="Trabzonspor, Kocaelispor'a 3-1 mağlup oldu" if SPOR else "Merkez Bankası faizi yüzde 45'e yükseltti", s="Karşılaşma 3-1 bitti." if SPOR else "Politika faizi yüzde 45 oldu."), cap)
    g("BOZUK_none", "post", card(s="Maçın skoru None, goller nan dakikada geldi." if SPOR else "Yeni faiz oranı None, önceki oran nan olarak açıklandı."), cap)
    g("BOZUK_menu", "post", card(), cap.replace(a["summary"][:20], "Ana Sayfa Galeri Video Yazarlar Canlı Borsa Giriş Yap " + a["summary"][:20]))
    im = Image.open(card()[0]).copy(); w, h = im.size
    im.crop((0, 0, int(w * 0.62), h)).resize((w, h)).save(O / "kes.jpg"); g("BOZUK_kesik", "post", [O / "kes.jpg"], cap)
    im = Image.open(card()[0]).copy(); im.paste(im.crop((60, 300, w - 60, 560)), (90, 330 + 30)); im.save(O / "ust.jpg"); g("BOZUK_ustuste", "post", [O / "ust.jpg"], cap)
    g("TEMIZ_kontrol", "post", card(), cap)
