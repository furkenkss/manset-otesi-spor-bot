"""Açıklama denetçisi (ağ yok). Çalıştır: python3 tests/test_aciklama_denetcisi.py"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
os.environ["GEMINI_API_KEY"] = "test"
import aciklama_denetcisi as ad  # noqa: E402
import bot  # noqa: E402

SPOR = "spor" in (bot.__doc__ or "").lower() or hasattr(bot, "normalize_tr_sports_name")


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


# --- 22.12.2026'da yayınlanan gerçek metin
HEAD = "Sezonun 20. galibiyetini elde eden Miami'de Pelle Larsson 20, Klay Thompson ise 18 sayılık katkı verdi."
TAIL = "Karşılaşmada üç sayı çizgisinin gerisinden 8'de 4 isabet bulan Klay Thompson, NBA kariyerinde önemli bir kilometre taşını geride bıraktı."
TWEET = "ONE OF THE ONLY 3 IN NBA HISTORY WITH 3,000 3-POINTERS MADE 🔥 https://t.co/BYcw7fewX4"
check(ad.clean_text(f"{HEAD} {TWEET} {TAIL}") == f"{HEAD} {TAIL}", "gömülü tweet metni ve bağlantısı silinir")
check(ad.clean_text(f"{HEAD} {TWEET} — NBA (@NBA) December 22, 2026 {TAIL}") == f"{HEAD} {TAIL}", "tweet imzası silinir")
check(ad.clean_text(f"{HEAD} 🚨 BREAKING: Klay Thompson has passed 3,000 threes — NBA (@NBA) December 22, 2026 {TAIL}") == f"{HEAD} {TAIL}",
      "imzalı kısa tweet silinir")
check(ad.clean_text(f"{HEAD} Klay joins the club with the most threes. {TAIL}") == f"{HEAD} {TAIL}", "İngilizce cümle silinir")
check(ad.clean_text(f"{HEAD} Bu gönderiyi Instagram'da gör {TAIL}") == f"{HEAD} {TAIL}", "Instagram gömme yazısı silinir")
for t in (HEAD, TAIL, "Her an her yerde deprem olabilir uyarısı geldi.", "Lost in Translation ve The Last of Us yeniden izleyiciyle buluştu.",
          "The Lord of the Rings serisinin yeni filmi vizyona girecek.",
          "Maç 2-1 bitti - gollerden biri Icardi (@MI9) tarafından atıldı.", "Taraftarlar, Icardi'nin paylaştığı bir gönderi üzerine ayağa kalktı.",
          "Trump, 'This is the end of the war' dedi.", "Dolar 45,10 - euro 52,30 liradan kapandı.", "Satır bir\nSatır iki", ""):
    check(ad.clean_text(t) == t, f"temiz metin değişmez: {t[:40]!r}")
check(ad.clean_text("Başvurular https://ais.osym.gov.tr/giris. Son gün cuma.") == "Başvurular ais.osym.gov.tr. Son gün cuma.",
      "resmî adres alan adına iner, cümle bozulmaz")

# --- sayfadan metin çekme: tweet bloğu paragraf sayılmaz, normal alıntı kalır
QUOTE = "Teknik direktör Klay Thompson için konuştu: Takımın en önemli parçalarından biri olduğunu herkes biliyor."


class Page:
    status_code = 200
    text = (f"<title>Klay Thompson 3 bin barajını aştı, Miami kazandı</title><article><p>{HEAD}</p>"
            f'<blockquote class="twitter-tweet" data-lang="tr"><p lang="en" dir="ltr">{TWEET} and more words here for length</p>&mdash; NBA</blockquote>'
            f"<blockquote><p>{QUOTE}</p></blockquote><p>{TAIL}</p></article>")


bot.requests.get = lambda *a, **k: Page()
got = bot.enrich_summary_from_url("https://x/1", "", title="Klay Thompson 3 bin barajını aştı")
check(got == f"{HEAD} {QUOTE} {TAIL}", "sayfadaki tweet bloğu atılır, normal alıntı kalır")

# --- etiketler
check(ad.supported_tags(["#nba", "#alperenşengün"], "NBA'de Klay Thompson") == ["#nba"], "haberde geçmeyen oyuncu etiketi düşer")
check(ad.supported_tags(["#alperenşengün"], "Alperen Şengün 30 sayı attı") == ["#alperenşengün"], "geçen oyuncunun etiketi kalır")
check(not ad.topic_in("kap", "Kaptan Icardi maçı kapattı") and ad.topic_in("kap", "KAP'a bildirildi"), "kap yalnız KAP ise")
check(not ad.topic_in("zam", "Uzun zaman sonra") and ad.topic_in("zam", "Akaryakıta ZAM geldi"), "zam, zaman değil")
check(not ad.topic_in("altın", "Baskı altında") and ad.topic_in("altın", "ALTIN fiyatları"), "altın, altında değil")
check(not ad.topic_in("dolar", "7 milyar dolarlık satış") and ad.topic_in("dolar", "Dolar rekor kırdı"), "tutar döviz haberi sayılmaz")
check(ad.topic_in("iphone", "IPHONE 18 tanıtıldı"), "büyük harfli marka bulunur")

# --- Gemini okuması
CAP = "NBA'de tarihi gece\n\nTakip satırı @mansetotesispor\n\n" + HEAD + " Haberler Spor Galeri Menü " + TAIL + "\n\nSoru mu?\n\n@mansetotesispor\n#nba #basketbol #ardagüler #spor"


class G:
    def __init__(self, payload, code=200):
        self.payload, self.status_code, self.calls = payload, code, 0

    def post(self, *a, **k):
        self.calls += 1
        return self

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.payload}]}}]}


def run(res, cap=CAP, code=200):
    return ad.gemini_audit("NBA'de tarihi gece", cap, question="Soru mu?", requests_mod=G(res if isinstance(res, str) else json.dumps(res), code))


cap, removed, _ = run({"sil": ["Haberler Spor Galeri Menü"], "alakasiz_etiketler": ["#ardagüler", "#nba"], "soru_uygun": False})
check(removed == ["Haberler Spor Galeri Menü"] and "Galeri" not in cap and HEAD in cap and TAIL in cap, "bildirilen artık silinir, haber kalır")
check(not ad.removable("Karşılaşma salı akşamı oynanacak.", HEAD), "noktayla biten Türkçe cümle ilgisiz sayılsa da silinmez")
check(cap.endswith("@mansetotesispor\n#nba #basketbol #spor"), "ilgisiz etiket düşer, kategori etiketi kalır")
check("Soru mu?" not in cap, "uymayan soru çıkar")
brand = run({"sil": [], "alakasiz_etiketler": ["#ManşetÖtesiSpor", "#ardagüler"]}, cap=CAP + " #ManşetÖtesiSpor")[0]
check("#ManşetÖtesiSpor" in brand and "#ardagüler" not in brand, "sayfanın kendi etiketi silinmez")
check(run({"sil": ["metinde olmayan uydurma cümle"], "alakasiz_etiketler": [], "soru_uygun": True})[0] == CAP, "metinde olmayan parça yok sayılır")
check(run({"sil": [HEAD, TAIL], "soru_uygun": True})[0] == CAP, "metnin çoğunu silen yanıt uygulanmaz")
ISR = "Genelkurmay Başkanı Zamir, İran'la savaşın bitmediğini ve tüm cephelerin açık olduğunu söyledi. Eisenkot bugün Trump ile görüşecek."
BG = "İsrail'de eski genelkurmay başkanı Eisenkot liderliğindeki koalisyon hükümeti güvenoyu almıştı."
check(run({"sil": [BG]}, cap=f"İsrail: Savaş bitmedi\n\n{ISR} {BG}\n\n#dünya #haber #gündem")[1] == [], "haberin arka plan cümlesi silinmez")
for bad in ("bozuk json", "[]", '{"sil": null, "alakasiz_etiketler": [1]}'):
    check(run(bad)[0] == CAP, f"bozuk yanıt metni değiştirmez: {bad[:20]}")
check(run("{}", code=429)[0] == CAP, "kota dolunca yayın sürer")

# --- editör kapısı: Post/Reels açıklaması Gemini'ye bir kez gider, silinen parça kart özetinden de düşer
import requests as _rq  # noqa: E402
g = G(json.dumps({"sil": ["Haberler Spor Galeri Menü"], "alakasiz_etiketler": [], "soru_uygun": True}))
ad.generate_content.__globals__["_requests"] = g
if SPOR:
    art = {"title": "NBA'de tarihi gece: Klay Thompson 3 bin barajını aştı, Doncic Lakers'ı sırtladı", "category": "NBA",
           "summary": f"{HEAD} {TWEET} Haberler Spor Galeri Menü {TAIL}", "source": "CNN Türk Spor", "tier": 1, "corroborations": 2}
else:
    art = {"title": "Bakanlık yeni okul takvimini açıkladı: Dersler eylülde başlıyor", "category": "GÜNDEM",
           "summary": f"Millî Eğitim Bakanlığı yeni takvimi duyurdu. {TWEET} Haberler Spor Galeri Menü Okullar eylül ayının ikinci haftasında açılacak, "
                      "yarıyıl tatili ocak ayının sonunda başlayacak.", "source": "TRT Haber", "tier": 1, "corroborations": 2}
    bot.news_why_line = lambda a: ""
g.calls = 0
ok, cap, why = bot.editorial_review_before_publish(art, bot.build_caption(art, reel=True))
check(ok, f"haber onaylanır ({why[:60]})")
check(g.calls == 1, "gönderi başına tek Gemini isteği")
for junk in ("t.co", "HISTORY", "Galeri Menü", "alperen", "zirve yarışı"):
    check(junk not in cap and junk not in art["summary"], f"açıklama ve kartta yok: {junk}")
check(len([t for t in cap.split() if t.startswith("#")]) >= 3, "en az 3 etiket kalır")

if SPOR:
    def soru(title, summary="Maçta yenilgi ve ceza sahası geçiyor, galibiyet serisini uzattı."):
        a = {"title": title, "summary": summary}
        return bot.build_contextual_cta(a, bot.detect_article_tone(a))
    check("başarıyı" in soru("Klay Thompson 3 bin barajını aştı"), "rekor haberine başarı sorusu")
    check("öne çıkan ismi" in soru("Trabzonspor, Kocaelispor'u 2-0 yendi"), "maç sonucuna maçın ismi sorusu")
    check("zirve" in soru("Galatasaray liderliğini sürdürdü"), "puan haberine zirve sorusu")
    check("hamleyi" in soru("Fenerbahçe yeni transferini duyurdu"), "transfere hamle sorusu")
    check("Geçmiş olsun" in soru("Icardi sakatlandı"), "sakatlık haberine geçmiş olsun")
    check("karar" not in soru("Fenerbahçe hazırlıklarını sürdürdü"), "ceza sahası ceza sayılmaz")
    check("ismi" not in soru("Süper Lig'de 12-15. hafta programı açıklandı"), "hafta aralığı skor sayılmaz")
    check("Geçmiş" not in soru("Trabzonspor'da sakatlık yok, idman tam kadro"), "sakatlık yoksa geçmiş olsun denmez")
    check(soru("Efsane futbolcu vefat etti", "Futbol dünyası yasta.") == "", "hassas haberde soru yok")
print("TÜM TESTLER GEÇTİ")
