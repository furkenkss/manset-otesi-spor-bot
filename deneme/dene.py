"""Bugünkü hatalı paylaşımlar + temiz örnekler: eski ve yeni son denetim, gerçek Gemini, yayın yok."""
import json, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D)); sys.path.insert(0, str(D.parent))
import eski_sd, son_denetim as yeni_sd

def cap(t, s, h="@mansetotesispor", e="#spor #futbol"): return f"{t}\n\n{s}\n\n{h}\n{e}"
def art(t, s): return {"title": t, "summary": s}
MEN = art('Galatasaraylı yıldızın menajerinden transfer itirafı. "Türkiye\'den isteyenler var"', "Galatasaray'da ara transfer döneminin başlamasına az bir süre kala çalışmalar sürüyor. Cimbom'un yıldız futbolcusu hakkında dikkat çeken bir açıklama geldi.")
CAL = art("Galatasaray'dan transferde dev çalım. Fenerbahçe istiyordu Cimbom devreye girdi", "Trendyol Süper Lig'e verilen arayı lider olarak tamamlayan Galatasaray'da önemli gelişmeler yaşanıyor. Teknik Direktör Okan Buruk'un raporu doğrultusunda yönetim görüşmelerine devam ediyor.")
OTO = art("İstanbul-Tekirdağ arası 1 saatin altına düşüyor", "Kınalı-Malkara Otoyolu'nun tamamlanmasıyla İstanbul ve Tekirdağ arası ulaşım süresi 1 saatin altına düşecek.")
YOL = art("Emin İmanov Galatasaray yönetim kurulu üyeliğinden istifa etti", "Emin İmanov Galatasaray Sportif Sınai ve Ticari Yatırımlar A.Ş. üyeliğinden istifa etti.")
# ad, tür, haber, açıklama, engellenmeli mi
CASES = [
    ("liste1", "story", None, "", False),
    ("liste2", "story", None, "", True),
    ("tarihte", "story", None, "", True),
    ("menajer", "post", MEN, cap(MEN["title"], MEN["summary"]), True),
    ("calim", "post", CAL, cap(CAL["title"], CAL["summary"]), True),
    ("otoyol", "post", OTO, cap(OTO["title"], OTO["summary"], "@manset.otesi", "#gündem"), True),
    ("yollar", "post", YOL, cap(YOL["title"], YOL["summary"]), True),
    ("deprem_cantasi", "story", None, "", False),
]
for i in range(1, len(list(D.glob("kontrol*.json"))) + 1):
    j = json.loads((D / f"kontrol{i}.json").read_text())
    bad = "sayfayı" in j["summary"]
    c = cap(j["title"], j["summary"], "@manset.otesi", "#gündem") if j["repo"] == "haber" else cap(j["title"], j["summary"], e="#spor")
    CASES.append((f"kontrol{i}", "post", j, c, bad))
# Maç listesi: ekran görüntüsü 1 animasyonun ortasında (3 satır), tam liste 2'de; canlıdaki gibi iki tam listeyi
# temsil etmesi için önce tam liste gösterilir, ikinci Story'de aynı maçlar gelir
CASES[0], CASES[1] = ("liste2", "story", None, "", False), ("liste1", "story", None, "", True)

CASES = CASES[:2]
for label, sd in (("YENİ", yeni_sd),):
    data = {}; sd.bind(data); score = []
    for name, kind, article, caption, want in CASES:
        if label == "ESKİ" and not want and not name.startswith("liste"):
            continue
        sd.begin(); sd.current_article = article
        handle = "@manset.otesi" if name == "otoyol" or (article or {}).get("repo") == "haber" else "@mansetotesispor"
        out = sd.gate(kind, [D / f"{name}.jpg"], caption, handle)
        got = out is None
        why = "; ".join(f"{e['tur']}: {e['aciklama']}" for e in sd.blocked().get("hatalar", []))
        if out is not None:
            sd.consume_pass()
            sd.published(name)
        elif hasattr(sd, "turn_skipped") and sd.turn_skipped():
            why = "DENETLENEMEDİ"
        score.append((name, want, got))
        print(f"SONUÇ {label} {name}: {'ENGEL' if got else 'ONAY'} (beklenen {'ENGEL' if want else 'ONAY'}) {why}", flush=True)
        time.sleep(5)
        if out is not None:
            sd.MAX_REVIEWS_PER_DAY = 999
            sd.review_published(handle, notify=lambda title, msg, **k: print(f"SONUÇ SONRASI {name}: {msg.splitlines()[1]}", flush=True))
            time.sleep(5)
    print(f"ÖZET {label}: yakalanan {sum(w and g for _, w, g in score)}/{sum(w for _, w, _ in score)}, yanlış alarm {sum(g and not w for _, w, g in score)}/{sum(not w for _, w, _ in score)}")
