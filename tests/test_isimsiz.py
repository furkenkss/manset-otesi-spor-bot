"""Okur kim/ne olduğunu öğreniyor mu (isimsiz.py): ağ yok, sahte Gemini. Çalıştır: python3 tests/test_isimsiz.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image  # noqa: E402

import aciklama_denetcisi  # noqa: E402
import isimsiz  # noqa: E402
import son_denetim  # noqa: E402

T1 = "Galatasaraylı yıldızın menajerinden olay transfer itirafı! \"Türkiye'den isteyenler var\""
T2 = "Galatasaray'dan transferde dev çalım. Fenerbahçe istiyordu Cimbom devreye girdi"
SUM = ("Trendyol Süper Lig'e verilen arayı lider olarak tamamlayan Galatasaray'da önemli gelişmeler yaşanıyor. "
       "Sarı-kırmızılılarda ara transfer döneminim başlamasına kısa bir süre kala temaslar hız kazandı.")
FULL = ("G.SARAY'DAN SÖRLOTH SÜRPRİZİ! Galatasaray, Atletico Madrid'de forma giyen Alexander Sörloth'u istiyor. "
        "Fenerbahçe de Sörloth ile ilgileniyordu.")
GOOD = "Galatasaray, Fenerbahçe'nin de istediği Alexander Sörloth için devreye girdi"


def gen(payload_answer, code=200):
    class R:
        status_code = code

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload_answer)}]}}]}
    return lambda payload, timeout=20: (R(), "m")


def run(title, generate, summary=SUM, full=FULL):
    isimsiz.reset_state()
    art = {"title": title, "summary": summary, "link": "x"}
    return isimsiz.apply(art, generate, fetch_text=lambda link: full), art


# Ad haberin tam metninden yazılır, özete de girer
ok, art = run(T2, gen({"anlasiliyor": False, "baslik": GOOD}))
assert ok and art["title"] == GOOD and art["title_orig"] == T2 and "Sörloth" in art["summary"], art
assert not isimsiz.find(art["title"])
# Gemini "anlaşılıyor" dese de hiç ad taşımayan saklama geçmez
assert not run(T2, gen({"anlasiliyor": True, "baslik": ""}))[0]
assert not run(T1, gen({"anlasiliyor": True, "baslik": ""}))[0]
# Metinde olmayan ad/sayı, yine saklayan ya da boş başlık: atlanır (kalıcı)
for bad in ("", "Galatasaray, Victor Osimhen için devreye girdi", "Galatasaray 40 milyonluk Sörloth için devreye girdi",
            "Galatasaray'dan transferde sürpriz hamle geldi"):
    assert not run(T2, gen({"anlasiliyor": False, "baslik": bad}))[0] and not isimsiz.temporary(), bad
# Menajerin adı oyuncu diye yazılamaz
full = "Galatasaraylı futbolcunun menajeri Pablo Bentancur, Türkiye'den isteyen kulüpler var dedi."
assert not run(T1, gen({"anlasiliyor": False, "baslik": "Galatasaraylı yıldız Pablo Bentancur'a Türkiye'den talip var"}), full=full)[0]

# Gemini yoksa / yanıt vermezse şüpheli haber geçmez (bekletilir), açık haber geçer
for g in (None, gen({}, code=429), gen({"bozuk": 1})):
    for t in (T1, T2, "Merkez Bankası'ndan flaş karar", "Beşiktaş'ta transfer harekatı", "Milyonlarca emekliyi ilgilendiren gelişme"):
        assert not run(t, g)[0] and isimsiz.temporary(), t
    for t in ("Galatasaray 3-0 Kasımpaşa", "Trabzonspor, Richarlison ile 3 yıllık sözleşme imzaladı",
              "Merkez Bankası politika faizini yüzde 35'e indirdi"):
        assert run(t, g)[0], t
# Başlıkta başka ad olsa da asıl kişi yoksa geçmez; Türkçesiz ya da konuyu değiştiren başlık reddedilir
t3 = "Okan Buruk 'Onu transfer edin' dedi! Türkiye'ye dönüyor"
assert not run(t3, gen({"anlasiliyor": True, "ana_kisi": "Alexander Sörloth", "baslik": ""}))[0]
for bad in ("Galatasaray Alexander Sorloth icin devreye girmis durumda", "Alexander Sörloth için transfer görüşmeleri başladı"):
    assert not run(T2, gen({"anlasiliyor": False, "baslik": bad}))[0], bad

# Sıradan kişinin adı şart değil; "anlaşılmıyor" deyip aynı başlığı vermek haberi eletmez
t4 = "Tekirdağ'da kamyon ile otomobil kafa kafaya çarpıştı: 1 ölü"
assert run(t4, gen({"anlasiliyor": True, "ana_kisi": "Ali Veli", "baslik": ""}), full="Kazada Ali Veli öldü.")[0]
t5 = "Akkuyu NGS'de tarihi adım: Fiziksel başlatma başlıyor"
assert run(t5, gen({"anlasiliyor": False, "baslik": t5}))[0]

# Anlaşılır haber olduğu gibi kalır
t = "Kenan Yıldız Juventus ile sözleşme uzattı"
ok, art = run(t, gen({"anlasiliyor": True, "baslik": ""}))
assert ok and art["title"] == t

# Son denetim: isimsiz başlık hiçbir yoldan yayınlanmaz
isimsiz.reset_state()
im = Image.effect_noise((1080, 1350), 90).convert("RGB")
for t in (T1, T2):
    assert any("adı yazmıyor" in i for i in son_denetim.rule_issues("post", [im], t + "\n\n" + SUM)), t
assert not son_denetim.rule_issues("post", [im], GOOD + "\n\n" + SUM)
assert "döneminin başlamasına" in aciklama_denetcisi.clean_text(SUM)
# Açıklama haberin asıl bilgisinden yazılır; bilgi yoksa haber atlanır (24.12.2026)
YOL = "Türkiye ile Irak arasında Kalkınma Yolu için mutabakat zaptı imzalandı"
METIN = ("Türkiye ile Irak arasında inşaat ve finansman mutabakat zaptı imzalandı. Bakan Uraloğlu, 1200 kilometrelik "
         "hattın Basra'daki Faw Limanı'ndan Türkiye sınırına uzanacağını ve finansmanın ortak sağlanacağını söyledi.")
OZET = ("Türkiye ile Irak, Kalkınma Yolu için inşaat ve finansman mutabakat zaptı imzaladı. Bakan Uraloğlu'na göre 1200 "
        "kilometrelik hat Basra'daki Faw Limanı'ndan Türkiye sınırına uzanacak.")
BOS = "Mutabakat zaptı imzalandı. Bakan Uraloğlu NTV'nin sorularını yanıtladı."
ok, art = run(YOL, gen({"anlasiliyor": True, "baslik": "", "bilgi_var": True, "ozet": OZET}), summary=BOS, full=METIN)
assert ok and art["summary"] == OZET, art
for extra in (" Hattın maliyeti 3000 dolar olacak.", " Hat ayrıca Umm Kasr limanına uzanacak.", " Bakan sorularını yanıtladı."):
    ok, art = run(YOL, gen({"anlasiliyor": True, "baslik": "", "bilgi_var": True, "ozet": OZET + extra}), summary=BOS, full=METIN)
    assert ok and art["summary"] == OZET, (extra, art["summary"])
assert not run("Meğer Amedspor'a gelmeden her şeyi açıklamış", None)[0]
for bad in (OZET.replace("1200", "3000").split(". ")[1], "Kısa."):
    ok, art = run(YOL, gen({"anlasiliyor": True, "baslik": "", "bilgi_var": True, "ozet": bad}), summary=BOS, full=METIN)
    assert ok and art["summary"] == BOS, bad
assert not run(YOL, gen({"anlasiliyor": True, "baslik": "", "bilgi_var": False, "ozet": ""}), summary=BOS, full=BOS)[0]
assert not isimsiz.temporary()
# Bülten/video tanıtımı yapay zekâ ne derse desin geçmez
for t in ("60 saniyede ekonomide bugün (24 Aralık 2026)", "24 Aralık 2026 tarihinde ekonomide öne çıkan gelişmeler"):
    assert not run(t, gen({"anlasiliyor": True, "baslik": "", "bilgi_var": True}))[0], t
assert not isimsiz.is_digest("Asgari ücret toplantısında öne çıkan rakam: 36 bin 521 lira")

# Merak sözlü transfer/ayrılık başlığında başka kulüp adı ya da cümle başı sözcüğü kişi adı yerine geçmez (24.12.2026)
OK = gen({"anlasiliyor": True, "ana_kisi": "", "baslik": ""})
for t in ("Göztepe'den transferde dev çalım. Samsunspor istiyordu", "Galatasaray'da flaş ayrılık: Resmen açıklandı",
          "Galatasaray'da flaş istifa: KAP'a bildirildi", "Kasımpaşa'dan bomba transfer"):
    assert isimsiz.find(t) and not run(t, OK)[0], t
# Adı ya da öznesi belli gerçek başlıklar elenmez
for t in ("Leroy Sane Hull City'ye mi gidiyor? Galatasaray'da flaş transfer gelişmesi", "Galatasaray'da Boteli gelişmesi: İşte yeni transfer formülü",
          "Nübel'den flaş Süper Lig itirafı", "Berkan Kutlu'dan Trabzonspor maçı sonrası transfer itirafı",
          "Samsunspor'un transfer yasağında flaş gelişme", "Göztepe sürpriz yaptı: Kasımpaşa'yı deplasmanda yendi",
          "Paribu'dan sürpriz teklif: Borsa devri için imza atıldı", "Galatasaray'a Osimhen müjdesi! Almanya'daki doktoru konuştu"):
    assert not isimsiz.find(t) and run(t, OK)[0], t

# Paylaşım/mesaj haberinde ne dendiği kartta yoksa haber boştur (26.12.2026: "Trabzonspor'dan Muhammed Salah paylaşımı")
PT = "Trabzonspor'dan Muhammed Salah paylaşımı"
PS = ("Trabzonspor, sezonun ilk yarısına damga vuran yeni transferi Muhammed Salah hakkında resmi sosyal medya hesabı "
      "üzerinden övgü dolu bir paylaşım yaptı.")
for g in (None, gen({"anlasiliyor": True, "baslik": "", "bilgi_var": True, "ozet": PS})):
    assert not run(PT, g, summary=PS, full=PS)[0]
    soz = 'Kulüp, Salah\'ın fotoğrafını "Fırtınanın yeni kralı" notuyla paylaştı.'
    ok, art = run(PT, g, summary=PS, full=PS + " " + soz)
    assert ok and art["summary"].startswith(soz), art["summary"]
assert not isimsiz.says_nothing("Fatih Tekke'den Salah sözleri: \"Dünya yıldızı\"", "")
assert not isimsiz.says_nothing("Galatasaray Kasımpaşa'yı 3-1 yendi", "Okan Buruk açıklama yaptı.")

# Hava uyarısında il sayısı yetmez, adlar kartta olmalı (27.12.2026: "dört ili sarı kodla uyardı")
HT = "Kar geliyor: Dört ile sarı kodlu uyarı"
HS = "Meteoroloji dört ili kar yağışı nedeniyle sarı kodla uyardı."
liste = isimsiz._province_lists("<ul><li>Antalya,</li><li>Burdur</li><li>Isparta</li><li><a>Mersin</a></li></ul>")
assert liste == ["İller: Antalya, Burdur, Isparta, Mersin."], liste
ok, art = run(HT, None, summary=HS, full=HS + " " + liste[0])
assert ok and art["title"].endswith(": Antalya, Burdur, Isparta, Mersin"), art["title"]
assert art["summary"].startswith("Uyarıda adı geçen iller: Antalya"), art["summary"]
assert not run(HT, None, summary=HS, full=HS)[0]

# Yağmur ve kar illeri ayrı yazılır (29.12.2026); metin ayırmıyorsa tahmin edilmez
WS = isimsiz.weather_split
A = "Gök gürültülü sağanak: Antalya, Burdur ve Isparta. Karla karışık yağmur: Sakarya, Düzce."
assert WS(A) == "Yağmur: Antalya, Burdur, Isparta. Karla karışık yağmur: Sakarya, Düzce.", WS(A)
B = "Antalya ve Muğla'da sağanak, Erzurum ile Kars'ta kar bekleniyor."
assert WS(B) == "Yağmur: Antalya, Muğla. Kar: Erzurum, Kars.", WS(B)
C = "İzmir çevrelerinde kuvvetli yağmur, Van'da ise yoğun kar yağışı bekleniyor."
assert WS(C) == "Yağmur: İzmir. Kar: Van.", WS(C)
assert WS("Yağmur ve kar beklenen iller: Antalya, Kars.") == ""
assert WS("Kars ve Ardahan'da kar bekleniyor.") == ""
ok, art = run(HT, None, summary=HS, full=B)
assert ok and art["summary"].startswith("Yağmur: Antalya, Muğla. Kar: Erzurum, Kars."), art["summary"]
assert art["title"].endswith("Antalya, Muğla, Erzurum, Kars"), art["title"]

# Sayı söyleyen başlık: hepsinin adı karta girer, eksikse haber atlanır (29.12.2026 PS Plus)
OYUNLAR = ["No More Heroes 3", "Resident Evil Village", "Omega Quintet", "Like a Dragon: Infinite Wealth", "Tin Hearts", "Tails Noir"]
sayfa = "<article><p>PS Plus kataloğundan altı oyun ocakta ayrılıyor.</p><ul>" + "".join(f"<li>{o}</li>" for o in OYUNLAR) + "</ul></article>"
metin = isimsiz.full_text("https://x", type("R", (), {"get": staticmethod(lambda *a, **k: type("C", (), {"status_code": 200, "text": sayfa})())}))
assert all(o in metin for o in OYUNLAR), metin
BASLIK6 = "PS Plus'tan Ocak 2027'de 6 oyun kaldırılıyor"
yanit = {"anlasiliyor": True, "baslik": "", "bilgi_var": True, "ozet": "", "liste": OYUNLAR}
ok, art = run(BASLIK6, gen(yanit), summary="Abonelerin üç haftası var.", full=metin)
assert ok and art["summary"].startswith("Listedekiler: No More Heroes 3, ") and "Tails Noir" in art["summary"], art["summary"]
for eksik in (OYUNLAR[:2], OYUNLAR[:5] + ["Uydurma Oyun"]):
    assert not run(BASLIK6, gen({**yanit, "liste": eksik}), summary="Abonelerin üç haftası var.", full=metin)[0]
assert not run(BASLIK6, None, summary="Abonelerin üç haftası var.", full=metin)[0] and isimsiz.temporary()
assert not isimsiz._ITEM_COUNT_RE.search("PlayStation 5 oyun konsolu zamlandı")

for ham, beklenen in (("Axios: Trump çip yasasından endişeli", "Axios iddiası: Trump çip yasasından endişeli"),
                      ("Galatasaray: Yeni forvet yolda", "İddia: Galatasaray: Yeni forvet yolda")):
    a = {"title": ham}
    isimsiz._mark_claim(a)
    assert a["title"] == beklenen, a["title"]

print("TÜM TESTLER GEÇTİ")
