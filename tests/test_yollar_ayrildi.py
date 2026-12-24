""""YOLLAR AYRILDI" kartı testi (ağ yok, Chrome yok). Çalıştır: python tests/test_yollar_ayrildi.py

Modülün yanlış karar verdiği başlıklar sondaki BİLİNEN HATALAR bölümünde DOĞRU beklentiyle durur:
diğer bütün denetimler geçtikten sonra test onları listeleyip başarısız olur.
"""
import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests  # noqa: E402
from PIL import Image  # noqa: E402

import takim_logo  # noqa: E402
import yollar_ayrildi as ya  # noqa: E402


def _ag_yasak(*a, **k):
    raise AssertionError(f"testte ağ isteği yapıldı: {a[:1]}")


requests.get = requests.post = _ag_yasak
takim_logo.get = lambda name, sport="futbol": Image.new("RGBA", (64, 64), (200, 20, 30, 255))  # sahte logo

# ---------------------------------------------------------------- is_departure

OLUMLU = [
    ("Çorum FK'de Burak Yılmaz ile yollar ayrıldı!", ""),
    ("Galatasaray'da Frederic Dusart ile yollar ayrıldı", ""),
    ("Fenerbahçe'de Barış Göktürk istifa etti!", ""),
    ("Trabzonspor'da Şenol Güneş istifa etti", ""),
    ("Beşiktaş, Giovanni van Bronckhorst ile yollarını ayırdı", ""),
    ("Samsunspor'da Thomas Reis dönemi sona erdi", "Kulüp, Thomas Reis ile yollarını ayırdı."),
    ("Konyaspor'da İlhan Palut görevden alındı", ""),
    ("Kayserispor, teknik direktör Burak Yılmaz'ın görevine son verdi", ""),
    ("Göztepe'de Stanimir Stoilov ile yollar resmen ayrıldı", ""),
    ("Antalyaspor'da sözleşme feshedildi: Alex de Souza gitti", ""),
    ("Sivasspor, Bülent Uygun ile yollarını ayırdığını açıkladı", ""),
    ("Alanyaspor'da Fatih Tekke istifasını açıkladı", ""),
    ("Eyüpspor'da Arda Turan ile yollar ayrılmıştır", ""),
    ("Kocaelispor'da Selçuk İnan'ın sözleşmesi karşılıklı olarak feshedildi", ""),
    ("Kasımpaşa'da Sami Uğurlu görevinden ayrıldı", ""),
    ("Galatasaray'da ayrılık: Sportif direktör Cenk Ergün istifasını sundu", ""),
    ("Fenerbahçe, Tadic ile yollarını ayırdı", ""),
]
for t, s in OLUMLU:
    assert ya.is_departure(t, s), t

# Olumsuzlar, özet "yollar ayrıldı" dese bile başlık yüzünden elenmeli
_OZET = "Kulüpten yapılan açıklamada yollar ayrıldı denildi."
OLUMSUZ = [
    "Galatasaray'da ayrılık iddiası: Icardi ile yollar ayrıldı",          # iddia
    "Fenerbahçe'de Tadic ile yollar ayrıldı mı?",                          # soru
    "Beşiktaş'ta Solskjaer ile yollar ayrılabilir",
    "Trabzonspor'da yıldız isim ayrılacak",
    "Samsunspor'da Thomas Reis ayrılıyor",
    "Galatasaray'da Nelsson ayrılmak istiyor",
    "Fenerbahçe'de ayrılık kapıda",
    "Beşiktaş'ta ayrılık eşiğinde",
    "Fenerbahçe, Victor Osimhen ile sözleşme imzaladı",                    # transfer imzası
    "Galatasaray yeni transferi ile anlaştı",
    "Beşiktaş Türkiye Kupası'na veda etti",                                # kupaya veda
    "Fenerbahçe Avrupa'ya veda etti",
    "Galatasaray kupaya veda etti",
    "Trabzonspor taraftarı başkanı istifaya çağırdı",                      # taraftarın isteği
    "Beşiktaş'ta tribünlerden istifa sesleri",
    "Taraftarlar Fenerbahçe yönetiminin istifasını istedi",
    "Fenerbahçe'de Mourinho istifa etmeyecek",
    "Burak Yılmaz ayrılık sonrası ilk açıklamasını yaptı",                 # ayrılık sonrası
    "Okan Buruk'tan ayrılık sözleri",
    "Galatasaray'da Dusart'ın yerine gelen isim belli oldu",               # yerine gelen
    "Arda Güler sakatlığı nedeniyle antrenmandan ayrıldı",                 # sakatlık
    "Eski teknik direktör hayata veda etti",                               # vefat
    "Ünlü futbolcu eşinden boşandı, yollar ayrıldı",
    "Kocaelispor maç sonucu: Selçuk İnan istifa etti mi",
]
for t in OLUMSUZ:
    assert not ya.is_departure(t, _OZET), t
# Başlık ayrılıktan söz etse de gerçekleştiğini söyleyen cümle yoksa sayılmaz
assert not ya.is_departure("Trabzonspor'da ayrılık", "Yönetim konuyu görüşecek.")
assert not ya.is_departure("Galatasaray kafilesi İstanbul'dan ayrıldı", "Kafile maç için yola çıktı.")
assert not ya.is_departure("Galatasaray antrenman yaptı", _OZET)  # başlıkta ayrılık yok
assert not ya.is_departure("", "") and not ya.is_departure("Ayrılık", None)

# ---------------------------------------------------------------- grounded / validate

BASLIK = "Trabzonspor'da Şenol Güneş istifa etti"
METIN = ("Trabzonspor'da teknik direktör Şenol Güneş istifa etti. Güneş, 10 maçta 4 galibiyet, 2 beraberlik ve "
         "4 mağlubiyet aldı. Deneyimli teknik adam görevini yönetime bıraktı.")
KAYNAK = f"{BASLIK} {METIN}"

assert ya.grounded("Deneyimli teknik adam görevini yönetime bıraktı.", KAYNAK)
assert ya.grounded("Güneş, 10 maçta 4 galibiyet aldı.", KAYNAK)
assert not ya.grounded("Güneş, 12 maçta 4 galibiyet aldı.", KAYNAK)                  # uydurma sayı
assert not ya.grounded("Deneyimli teknik adam görevini Fenerbahçe yönetimine bıraktı.", KAYNAK)  # uydurma özel ad
assert not ya.grounded("Tazminat krizi büyük kavgaya dönüştü.", KAYNAK)              # uydurma sözcükler
assert not ya.grounded("", KAYNAK)

HAM = {"kesin": True, "ad": "Şenol Güneş", "kulup": "Trabzonspor", "gorev": "Teknik Direktör",
       "bilgi": "Deneyimli teknik adam görevini yönetime bıraktı", "mac": 10, "galibiyet": 4, "beraberlik": 2, "maglubiyet": 4}


def dogrula(**degisen):
    return ya.validate({**HAM, **degisen}, BASLIK, METIN)


ok = dogrula()
assert ok == {"ad": "Şenol Güneş", "kulup": "Trabzonspor", "spor": "futbol", "gorev": "Teknik Direktör",
              "bilgi": "Deneyimli teknik adam görevini yönetime bıraktı.", "karne": (10, 4, 2, 4), "karne_tam": True, "maclar": []}, ok
assert dogrula(kesin=False) is None and dogrula(kesin="true") is None
assert dogrula(ad="Fatih Terim") is None                     # haberde olmayan isim
assert dogrula(ad="Güneş") is None and dogrula(ad="") is None
assert dogrula(kulup="Fenerbahçe") is None                   # haberde olmayan kulüp
assert dogrula(kulup="Bilinmeyenspor") is None               # logosu bilinmeyen kulüp
assert dogrula(gorev="Kaleci")["gorev"] == ""                # haberde geçmeyen görev
assert dogrula(gorev="Patron")["gorev"] == ""                # listede olmayan görev
assert dogrula(bilgi="Güneş 3 milyon euro tazminat alacak.")["bilgi"] == ""  # uydurma sayı
assert dogrula(bilgi="Kısa.")["bilgi"] == ""
# Karne: toplam tutmuyorsa ya da sayı haberde yoksa None (kartın kalanı geçerli)
assert dogrula(beraberlik=3)["karne"] is None
assert dogrula(mac=12, beraberlik=4)["karne"] is None        # toplam tutuyor ama 12 haberde yok
assert dogrula(galibiyet=None)["karne"] is None
assert dogrula(mac=None)["karne"] is None
assert dogrula(mac="on")["karne"] is None
assert dogrula(beraberlik=None)["karne"] == (10, 4, 2, 4)    # beraberlik farktan hesaplanır
assert ya.validate({}, BASLIK, METIN) is None

# ---------------------------------------------------------------- league_record

TID = takim_logo.url("Trabzonspor").rsplit("/", 1)[1].split(".")[0]
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=ya.TR_TZ)


def mac(gun: int, atilan: int, yenilen: int, bitti=True) -> dict:
    """gun: NOW'a göre gün farkı (eksi: geçmiş)."""
    tarih = (NOW + timedelta(days=gun)).strftime("%Y-%m-%dT%H:%MZ")
    return {"date": tarih, "competitions": [{"status": {"type": {"completed": bitti}}, "competitors": [
        {"team": {"id": "999999", "displayName": f"Rakip{gun}"}, "score": {"value": float(yenilen)}},
        {"team": {"id": TID, "displayName": "Trabzonspor"}, "score": {"value": float(atilan)}}]}]}


def sahte_get(olaylar):
    cagri = []

    class Yanit:
        def json(self):
            return {"events": olaylar}

    def get(url, **k):
        cagri.append(url)
        return Yanit()

    return get, cagri


OLAYLAR = [mac(-7, 0, 1), mac(-35, 5, 0), mac(-28, 2, 0), mac(-21, 1, 1), mac(-14, 0, 2),  # sırasız
           mac(-3, 9, 9, bitti=False), mac(3, 0, 4)]                                       # oynanmamış ve `now` sonrası
get, cagri = sahte_get(OLAYLAR)
rows = ya.league_record("Trabzonspor", (4, 1, 1, 2), get=get, now=NOW)
assert [(a, b) for _, a, b, _ in rows] == [(2, 0), (1, 1), (0, 2), (0, 1)], rows  # son 4, eskiden yeniye
assert rows[-1][0] == "Rakip-7" and f"/teams/{TID}/schedule" in cagri[0]
assert ya.league_record("Trabzonspor", (4, 2, 1, 1), get=get, now=NOW) == []     # karne tutmuyor
assert ya.league_record("Trabzonspor", (6, 3, 1, 2), get=get, now=NOW) == []     # eksik maç
# `now` verilmezse ileri tarihli maç da sayılır; verilince sayılmaz
assert ya.league_record("Trabzonspor", (4, 1, 1, 2), get=get) == []
assert len(ya.league_record("Trabzonspor", (4, 1, 1, 2), get=get, now=NOW)) == 4
# 4..40 dışı maç sayısı ve bilinmeyen kulüpte istek yok; hata boş liste
get, cagri = sahte_get(OLAYLAR)
assert ya.league_record("Trabzonspor", (3, 1, 1, 1), get=get) == []
assert ya.league_record("Trabzonspor", (41, 41, 0, 0), get=get) == []
assert ya.league_record("Bilinmeyenspor", (4, 1, 1, 2), get=get) == [] and cagri == []
assert ya.league_record("Trabzonspor", (4, 1, 1, 2), get=_ag_yasak) == []

# ---------------------------------------------------------------- record_line


def satirlar(*skorlar):
    return [(f"R{i}", a, b, NOW) for i, (a, b) in enumerate(skorlar)]


W_, D_, L_ = (1, 0), (1, 1), (0, 1)
assert ya.record_line((5, 2, 0, 3), satirlar(W_, W_, L_, L_, L_)) == "Son 3 lig maçını kaybetti, 5 maçta 6 puan topladı."
assert ya.record_line((5, 3, 0, 2), satirlar(L_, L_, W_, W_, W_)) == "Son 3 lig maçını kazandı, 5 maçta 9 puan topladı."
assert ya.record_line((5, 2, 1, 2), satirlar(W_, W_, D_, L_, L_)) == "Ligde 5 maçta 7 puan topladı."  # seri 3'ten kısa
assert ya.record_line((4, 0, 0, 4), satirlar(L_, L_, L_, L_)) == "Ligde 4 maçta 0 puan topladı."       # hepsi: "son" denmez

# ---------------------------------------------------------------- pick_style

tam = {**ok, "maclar": satirlar(W_, W_, L_, L_, L_), "karne": (5, 2, 0, 3)}
state = {}
sira = []
for i in range(5):
    s = ya.pick_style(state, tam)
    sira.append(s)
    state.setdefault("son", {})[s] = f"2026-12-23T10:0{i}:00+03:00"
assert sira == ["cerceve", "kesim", "karne", "poster", "cerceve"], sira


def secenekler(info):
    st, out = {}, set()
    for i in range(8):
        s = ya.pick_style(st, info)
        out.add(s)
        st.setdefault("son", {})[s] = f"{i:02d}"
    return out


assert secenekler(ok) == {"cerceve", "kesim", "poster"}                        # maç yoksa karne yok
assert secenekler({**ok, "bilgi": "", "karne": None}) == {"cerceve", "poster"}  # bilgi yoksa kesim de yok
assert "kesim" in secenekler({**tam, "bilgi": ""})                             # karne cümlesi bilgi sayılır

# ---------------------------------------------------------------- page

GUN, RENK, BOY, ODAK = NOW, ("#7d1a3a", "#7cc4f2"), (1200, 800), (0.5, 0.3)
for stil in ya.STYLES:
    doc = ya.page(stil, tam, GUN, RENK, BOY, ODAK)
    assert doc and doc.startswith("<!doctype html>") and "ŞENOL GÜNEŞ" in doc, stil
    kotu = {**tam, "ad": "A <b> & B", "bilgi": "<script>x</script>", "maclar": [] if stil != "karne" else tam["maclar"]}
    doc = ya.page(stil, kotu, GUN, RENK, BOY, ODAK)
    assert "&lt;B&gt; &amp; B" in doc and "A <B>" not in doc and "<script>" not in doc, stil
    if stil in ("cerceve", "kesim"):
        kotu["karne"] = None
        assert "&lt;script&gt;" in ya.page(stil, kotu, GUN, RENK, BOY, ODAK), stil
    uzun = {**tam, "ad": "Maximiliano Wolfgang Schwarzenbergerhoffmann Della Montagna Grande Uzunsoyadlıoğulları"}
    assert ya.page(stil, uzun, GUN, RENK, BOY, ODAK) is None, stil

# ---------------------------------------------------------------- build

gecici = Path(tempfile.mkdtemp(prefix="ya_test_"))
foto = gecici / "foto.jpg"
Image.new("RGB", (800, 600), (40, 40, 40)).save(foto)
cagri = []


class Hata:
    status_code = 500


def bozuk(payload, **k):
    cagri.append(1)
    return Hata(), "sahte"


def patlayan(payload, **k):
    cagri.append(1)
    raise RuntimeError("Gemini yok")


for uretec in (bozuk, patlayan):
    cagri.clear()
    art, data = {"title": BASLIK, "summary": METIN}, {}
    assert ya.build(art, foto, gecici / "k.jpg", data, NOW, generate=uretec) is None
    assert ya.build(art, foto, gecici / "k.jpg", data, NOW, generate=uretec) is None
    assert len(cagri) == 1 and art["_ayrilik"] == {} and data == {}

# Ayrılık değilse Gemini hiç çağrılmaz
cagri.clear()
assert ya.build({"title": "Trabzonspor antrenman yaptı", "summary": ""}, foto, gecici / "k.jpg", {}, NOW, generate=bozuk) is None
assert cagri == []


class Tamam:
    status_code = 200

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({**HAM, "mac": None})}]}}]}


def calisan(payload, **k):
    cagri.append(1)
    return Tamam(), "sahte"


# Story + Post: ikinci çağrıda Gemini yok, tasarım aynı. Çizim (Chrome) sahte.
asil_render = ya.render
cizilen = []
ya.render = lambda stil, info, photo, out, *a: cizilen.append(stil) or out
art, data = {"title": BASLIK, "summary": METIN}, {}
assert ya.build(art, foto, gecici / "s.jpg", data, NOW, generate=calisan) == gecici / "s.jpg"
assert ya.build(art, foto, gecici / "p.jpg", data, NOW, generate=calisan) == gecici / "p.jpg"
assert len(cagri) == 1 and cizilen == ["cerceve", "cerceve"] and data["yollar_ayrildi"]["son"] == {"cerceve": NOW.isoformat()}
# Çizim olmazsa None ve tasarım kullanılmış sayılmaz
ya.render = lambda *a: None
data = {}
assert ya.build({"title": BASLIK, "summary": METIN}, foto, gecici / "k.jpg", data, NOW, generate=calisan) is None
assert not data["yollar_ayrildi"].get("son")
# Fotoğraf yoksa ya da doğrulanamazsa kart yine çizilir, fotoğrafsız; photo_fn ada göre fotoğraf seçer
gelen = []
ya.render = lambda stil, info, photo, out, day, focus, rival, credit="": gelen.append((photo, credit)) or out
for foto_ver, ek in ((None, {}), (gecici / "yok.jpg", {}), (None, {"photo_fn": lambda i: (foto, "Foto: X")}),
                     (foto, {"photo_fn": lambda i: (None, "")})):
    assert ya.build({"title": BASLIK, "summary": METIN}, foto_ver, gecici / "k.jpg", {}, NOW, generate=calisan, **ek)
assert gelen == [(None, ""), (None, ""), (foto, "Foto: X"), (None, "")]
ya.render = asil_render
# Fotoğrafsız tasarımda <img foto> yok, kulüp logosu var
for stil in ya.STYLES:
    govde = ya.page(stil, tam, GUN, RENK, None, ODAK)
    assert govde and "foto.jpg" not in govde and "logo.png" in govde, stil
# Sportif A.Ş. üyeliği kulüp yönetim kurulu üyeliği diye yazılmaz
imanov = {"kesin": True, "ad": "Emin İmanov", "kulup": "Galatasaray", "gorev": "Yönetim Kurulu Üyesi"}
kap = "Bağımsız Yönetim Kurulu üyesi Emin İmanov, Sportif A.Ş Bağımsız Yönetim Kurulu üyeliğinden istifa etti."
assert ya.validate(imanov, "Galatasaray'da istifa", kap)["gorev"] == "Sportif A.Ş. Yönetim Kurulu Üyesi"

# ---------------------------------------------------------------- BİLİNEN HATALAR (doğru beklenti)

hatalar = []
for beklenen, t, s in [
    # Kesinleşmiş ayrılık tanınmıyor (_NOT_RE: anlaş, nedeni, sonrası, mağlubiyet)
    (True, "Rizespor'da İlhan Palut ile karşılıklı anlaşarak yollar ayrıldı", ""),
    (True, "Hatayspor'da teknik direktör sağlık sorunları nedeniyle istifa etti", ""),
    (True, "Derbi sonrası Sergen Yalçın istifa etti", ""),
    (True, "Antalyaspor'da mağlubiyetin ardından Emre Belözoğlu istifa etti", ""),
    # _TITLE_RE "ayrılığı" biçimini bilmiyor
    (True, "Gaziantep FK'de Selçuk İnan ayrılığı resmen açıklandı", "Kulüpten yapılan açıklamada yollar ayrılmıştır denildi."),
    # Ayrılık olmayan haber tanınıyor
    (False, "Arda Güler milli takımdan ayrıldı", ""),
    (False, "Arda Güler sakatlanınca milli takımdan ayrıldı", ""),
    (False, "Okan Buruk istifa etti haberleri asılsız", ""),
    (False, "Burak Yılmaz'dan veda mesajı", "Çorum FK ile yollar ayrılmıştır. Deneyimli hoca taraftara veda etti."),
]:
    if ya.is_departure(t, s) != beklenen:
        hatalar.append(f"{'tanınmadı' if beklenen else 'yanlış tanındı'}: {t}")
# Cümlenin ilk sözcüğündeki uydurma özel ad denetlenmiyor
if ya.grounded("Mourinho görevini yönetime bıraktı, teknik adam istifa etti.", KAYNAK):
    hatalar.append("grounded: cümle başındaki uydurma ad kabul edildi (Mourinho görevini yönetime bıraktı...)")

assert not hatalar, "BİLİNEN MODÜL HATALARI:\n  " + "\n  ".join(hatalar)
# 23.12.2026 deneme turu: alıntıdan kalan birinci kişi cümlesi karta girmez; rakamı yazmayan karne işaretlenir
_h = "Fenerbahçe Başkan Vekili Barış Göktürk istifa etti. Seçim sonrasında başkanla taban tabana zıt görüşlerimiz sebebiyle istifa ettim. 9 maçta 3 galibiyet"
_v = {"kesin": True, "ad": "Barış Göktürk", "kulup": "Fenerbahçe", "gorev": "Başkan Vekili", "mac": 9, "galibiyet": 3, "beraberlik": 0,
      "maglubiyet": 6, "bilgi": "Seçim sonrasında başkanla taban tabana zıt görüşlerimiz sebebiyle istifa ettim."}
_r = ya.validate(_v, "", _h)
assert _r["bilgi"] == "" and _r["karne"] == (9, 3, 0, 6) and _r["karne_tam"] is False, _r


class _Sayfa:
    status_code, encoding = 200, "utf-8"
    text = "<nav><p>" + "menü " * 20 + "</p></nav><p>kısa</p><p>Burak Y&#305;lmaz yönetiminde çıkılan <b>9 maçta</b> 3 galibiyet alındı.</p>"


assert ya.page_text("https://x", lambda *a, **k: _Sayfa) == "Burak Yılmaz yönetiminde çıkılan 9 maçta 3 galibiyet alındı."
assert ya.page_text("") == ""

print("yollar_ayrildi testleri geçti")
