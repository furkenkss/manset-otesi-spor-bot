"""Reels ek fotoğraf uygunluğu testleri (ağ yok). Çalıştır: python tests/test_foto_uygunluk.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
os.chdir(tempfile.mkdtemp())

from PIL import Image  # noqa: E402

import bot  # noqa: E402
import cizim_denetcisi as cd  # noqa: E402
import foto_uygunluk as fu  # noqa: E402


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def art(title, cat="SÜPER LİG", summary="", link=None):
    return {"title": title, "category": cat, "summary": summary, "link": link or "https://x/" + title,
            "source": "S", "image_url": "", "kw": bot.extract_keywords(title)}


# 21.12.2026'da yayına çıkan yanlış eşleşmeler
MAIN = art("Beşiktaş derbisi öncesi Fenerbahçe'de iki eksik belli oldu", "BASKETBOL",
           "Fenerbahçe Erkek Basketbol Takımı'nda Braxton Key ve Nicolo Melli forma giyemeyecek.",
           "https://ajansspor.com/haber/besiktas-derbisi-741503")
WRONG = [art("Göztepe'den rekor talep! Fenerbahçe, Beşiktaş ve Trabzonspor istiyordu", "TRANSFER"),
         art("Fenerbahçe'ye lazım! Beşiktaş ve Trabzonspor ne alaka!"),
         art("Arda Okan Kurtulan'ın bonservisi belirlendi! Beşiktaş, Fenerbahçe ve Trabzonspor", "TRANSFER"),
         art("Beşiktaş derbisi öncesi Fenerbahçe'de Skriniar ve Talisca belli oldu")]
for w in WRONG:
    check(not fu.same_story(MAIN, w), f"alakasız: {w['title'][:50]}")
check(fu.same_story(MAIN, art("Fenerbahçe Beko'da Beşiktaş maçı öncesi iki isim yok: Melli ve Key", "BASKETBOL")) is False,
      "başlıkta ortak ayırt edici sözcük yoksa kullanılmaz")
check(fu.same_story(art("Beşiktaş, Reggie Perry'yi kadrosuna kattı", "RESMİ TRANSFER", "Beşiktaş Erkek Basketbol Takımı"),
                    art("Reggie Perry resmen Beşiktaş'ta", "BASKETBOL")), "aynı transfer haberi eşleşir")
check(not fu.same_story(art("Fenerbahçe'de Orkun Yılmaz ameliyat oldu"), art("Orkun Yılmaz ameliyat edildi: Göztepe açıkladı")),
      "haberde geçmeyen kulüp varsa kullanılmaz")

# Sayfadaki "ilgili haber" kutusu
PAGE = ('<article><img src="https://c/ana.jpg"><a href="/haber/baska-haber-1"><img src="https://c/ilgili.jpg"></a>'
        '<a href="https://c/buyuk.jpg"><img src="https://c/galeri.jpg"></a>'
        '<a href="/haber/besiktas-derbisi-741503"><img src="https://c/kendi.jpg"></a>'
        '<a href="/etiket/x">etiket</a><img src="https://c/govde.jpg"></article>')


class R:
    def __init__(self, text="", payload=None, status=200):
        self.text, self._p, self.status_code = text, payload, status

    def json(self):
        return self._p


_get = bot.requests.get
bot.requests.get = lambda *a, **k: R(PAGE)
urls = bot._page_photo_urls(MAIN)
bot.requests.get = _get
check(urls == ["https://c/ana.jpg", "https://c/galeri.jpg", "https://c/kendi.jpg", "https://c/govde.jpg"],
      "başka habere bağlantılı görsel alınmaz")

# Kurgudaki yedek haberler
tried = []
_fai = bot.fetch_article_image
bot.fetch_article_image = lambda a, out: tried.append(a["title"]) or False
_ppu = bot._page_photo_urls
bot._page_photo_urls = lambda a, limit=8: []
bot.collect_article_photos(MAIN, WRONG, Path("w"))
bot.fetch_article_image, bot._page_photo_urls = _fai, _ppu
check(tried == [MAIN["title"]], "alakasız yedek haberlerin fotoğrafı hiç denenmez")

# Görsel denetimi
paths = []
for i in range(3):
    p = Path(f"p{i}.jpg")
    Image.new("RGB", (900, 600), (40 * i, 90, 120)).save(p)
    paths.append(p)


class Req:
    def __init__(self, obj=None, status=200):
        self.obj, self.status, self.n = obj, status, 0

    def post(self, *a, **k):
        self.n += 1
        return R(payload={"candidates": [{"content": {"parts": [{"text": json.dumps(self.obj)}]}}]}, status=self.status)


os.environ["GEMINI_API_KEY"] = "k"
rq = Req({"photos": [{"index": 1, "ok": False, "reason": "futbol"}, {"index": 2, "ok": True}]})
check(cd.keep_related_photos(paths, MAIN, rq) == [paths[0], paths[2]] and rq.n == 1, "yalnız onaylı ek kalır, tek istek")
check(cd.keep_related_photos(paths, MAIN, Req({"photos": [{"index": 0, "ok": False}]})) == paths[:1],
      "yanıtta olmayan ek kullanılmaz, ana fotoğraf kalır")
check(cd.keep_related_photos(paths, MAIN, Req({}, 429)) == paths[:1], "denetim yapılamazsa yalnız ana fotoğraf")
os.environ.pop("GEMINI_API_KEY")
check(cd.keep_related_photos(paths, MAIN) == paths[:1], "anahtar yoksa yalnız ana fotoğraf")

# Kurgu fonksiyonu gerçekten denetimi çağırıyor ve ekler elenince tek fotoğraflı Reels'e dönüyor
import contextlib  # noqa: E402
import io  # noqa: E402

bot.collect_article_photos = lambda *a, **k: list(paths)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    done = bot.build_photo_montage_reel(MAIN, "d", [], {})
check(done is False and "ek fotoğraf denetimi yapılamadı" in buf.getvalue(), "kurgu denetimi çağırıyor")
print("TÜM TESTLER GEÇTİ")
