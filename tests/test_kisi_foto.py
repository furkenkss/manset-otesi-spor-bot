"""Kişi kartında yalnız doğrulanmış fotoğraf (ağ yok). Çalıştır: python tests/test_kisi_foto.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kisi_foto  # noqa: E402

SOZCU = "https://sozcu01.sozcucdn.com/sozcu/production/uploads/images/2026/12/537jpg-jaAT0ymDb0evpIDO8hQN0w.jpg"
assert not kisi_foto.file_matches(SOZCU, "Emin İmanov")
assert kisi_foto.file_matches("https://x.com/i/emin-imanov-995580.jpg?w=10", "Emin İmanov")
assert kisi_foto.file_matches("https://x.com/barisgokturk.jpg", "Barış Göktürk")
# Başlıktan üretilen ad kanıt sayılmaz
assert not kisi_foto.file_matches("https://x.com/fenerbahcede-baris-gokturk-istifa-etti-1.jpg", "Barış Göktürk")

U = "https://x.com/u/abcdef123456.jpg"
assert kisi_foto.captioned(f'<figure><img src="{U}"><figcaption>Emin İmanov</figcaption></figure>', U, "Emin İmanov")
assert not kisi_foto.captioned(f'<figure><img src="{U}"><figcaption>RAMS Park</figcaption></figure>', U, "Emin İmanov")
assert not kisi_foto.captioned(f'<img src="{U}" alt="Emin İmanov istifa"><p>Emin İmanov</p>', U, "Emin İmanov")


class Yanit:
    def __init__(self, veri=None, text=""):
        self.status_code, self.text, self._veri = 200, text, veri

    def json(self):
        return self._veri


def vikipedi(baslik, giris):
    return lambda url, **k: Yanit({"query": {"pages": {"1": {"title": baslik, "extract": giris, "pageimage": "a.jpg"}}}}
                                  if "wikipedia" in url else {"query": {"pages": {"1": {}}}})


out = Path(tempfile.mkdtemp()) / "k.jpg"
# Adaş (kulüp geçmiyor) ve Commons'ta olmayan dosya alınmaz
assert kisi_foto.wikimedia("Emin İmanov", "Galatasaray", out, vikipedi("Emin İmanov", "Azerbaycanlı güreşçi.")) is None
assert kisi_foto.wikimedia("Emin İmanov", "Galatasaray", out, vikipedi("Emin İmanov", "Galatasaray yöneticisi.")) is None

# find: Sözcü'nün başka kişiyi gösteren fotoğrafı seçilmez
indirilen = []


def indir(haber, yol):
    indirilen.append(haber["image_url"])
    return True


def ag(url, **k):
    return Yanit({"query": {"pages": {"1": {"missing": ""}}}}) if "wiki" in url else Yanit(text=f"<figure><img src='{SOZCU}'></figure>")


haber = {"image_url": "https://x.com/galatasaray-logo-1.jpg", "link": "https://x.com/h"}
assert kisi_foto.find(haber, "Emin İmanov", "Galatasaray", [{"image_url": SOZCU, "link": "https://s.com/h"}], out,
                      indir, lambda a: [], ag) == (None, "")
assert not indirilen
assert kisi_foto.find({"image_url": "https://x.com/emin-imanov.jpg"}, "Emin İmanov", "Galatasaray", [], out,
                      indir, lambda a: [], ag) == (out, "")

# Ödünç fotoğraf: haberde kişi varsa yalnız dosya adı onu gösteren
kisili = {"title": "Galatasaray'da istifa kararı", "summary": "Yönetim Kurulu üyesi Emin İmanov istifa etti."}
baska = [{"image_url": SOZCU}, {"image_url": "https://x.com/emin-imanov.jpg"}]
assert kisi_foto.borrowable(kisili, baska) == baska[1:]
takim = {"title": "Galatasaray, RAMS Park'ın zeminini yeniliyor", "summary": "Çalışmalar başladı."}
assert kisi_foto.borrowable(takim, baska) == baska
print("test_kisi_foto: tamam")
