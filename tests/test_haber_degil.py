"""Haber olmayan içerik paylaşılmaz (31.12.2026: Diken editörlerinin "yılın en'leri" seçkisi Story oldu)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import isimsiz

DEGIL = [
    "Unutmayalım, biraz da gülümseyelim diye: Diken editörleri yılın 'en'lerini seçti",
    "Editörlerimiz 2026'nın en iyi dizilerini seçti",
    "2026'nın en'leri: Yılın konuşulan isimleri",
    "Son dakika dünya: 2026'da neler yaşadı? İşte yılın özeti",
    "2026 yılında dünya voleyboluna Türkiye damgası",
    "Anadolu Ajansı yılın kareleri",
    "Haftanın karikatürleri",
    "2026'ya damga vuran olaylar",
    "Kendinizi test edin: Yılın gündemini ne kadar hatırlıyorsunuz",
]
HABER = [
    "TDK açıkladı: 2026 yılının kelimesi 'gerçeklik' seçildi",
    "Japonya Merkez Bankası politika faizini 31 yılın en yüksek seviyesine çıkardı",
    "AK Parti'de yılın son MYK'sı: Emekli maaşı masada",
    "Ayın en çok satan otomobili belli oldu",
    "Karikatür davasında tahliye kararı",
    "Bakan açıkladı: 2026'da ihracat rekor kırdı",
    "Meclis Genel Kurulu 2027 bütçesini kabul etti",
]


class HaberDegil(unittest.TestCase):
    def test_secki_ve_dokum_elenir(self):
        for title in DEGIL:
            self.assertTrue(isimsiz.is_not_news(title), title)

    def test_haber_gecer(self):
        for title in HABER:
            self.assertFalse(isimsiz.is_not_news(title), title)

    def test_adres(self):
        self.assertTrue(isimsiz.is_not_news("Başlık", link="https://www.diken.com.tr/galeri-x/"))
        self.assertTrue(isimsiz.is_not_news("Başlık", link="https://www.sozcu.com.tr/yazarlar/x"))
        self.assertFalse(isimsiz.is_not_news("Başlık", link="https://www.ntv.com.tr/turkiye/galeri-x-1"))

    def test_apply_ve_yapay_zeka(self):
        self.assertFalse(isimsiz.apply({"title": DEGIL[0]}, fetch_text=None))

        class Resp:
            status_code = 200

            def json(self):
                text = '{"anlasiliyor": true, "bilgi_var": true, "haber_degil": true}'
                return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

        isimsiz.STATE["calls"] = 0
        art = {"title": "Okurların gözünden bu kışın sofraları", "summary": "Derleme."}
        self.assertFalse(isimsiz.apply(art, generate=lambda *a, **k: (Resp(), "m"), fetch_text=None))


if __name__ == "__main__":
    unittest.main()
