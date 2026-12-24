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
print("TÜM TESTLER GEÇTİ")
