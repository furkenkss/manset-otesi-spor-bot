"""Başka kanalın hazır "SON DAKİKA" görseli karta girmesin (ağ yok). Çalıştır: python3 tests/test_gorsel_secimi.py"""
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
os.environ["GEMINI_API_KEY"] = "x"
import bot  # noqa: E402
import gorsel_secimi as g  # noqa: E402
from PIL import Image  # noqa: E402

NTV = "https://images.ntv.com.tr/son-dakika-gorselleri/son-kirmizi(6).jpg"  # 23.12.2026'da yayına çıkan görsel
for u in (NTV, "https://x.com/i/son-dakika.jpg", "https://x.com/a1b2c3-sondakika-haberi-2.webp", "https://x.com/Breaking%20News.png"):
    assert g.template_url(u), u
for u in ("https://images.ntv.com.tr/images/trumpeisenkot-522265.JPG", "https://x.com/son-dakika-konyada-bina-coktu.jpg",
          "https://x.com/son-dakika/konya-enkaz.jpg", "https://image.cnnturk.com/i/cnnturk/75/1200x675/6b2b6afa6b4105aa367ff9a6.jpg", ""):
    assert not g.template_url(u), u


class Resp:
    def __init__(self, content=b"", text="", code=200, js=None):
        self.content, self.text, self.status_code, self._js = content, text, code, js

    def json(self):
        return self._js


def photo(seed: int) -> bytes:
    small = Image.effect_noise((64, 36), 90 + seed).convert("RGB")
    buf = io.BytesIO()
    small.resize((1280, 720), Image.Resampling.BICUBIC).save(buf, "JPEG", quality=97)
    return buf.getvalue()


PHOTOS = {"https://a/sablon.jpg": photo(1), "https://b/enkaz.jpg": photo(2), NTV: photo(3)}


class Net:
    """Sahte ağ: Gemini sıradaki yanıtı verir, fotoğraflar PHOTOS'tan gelir."""
    def __init__(self, *kinds):
        self.kinds, self.asked, self.got = list(kinds), 0, []

    def get(self, url, **_kw):
        self.got.append(url)
        return Resp(content=PHOTOS[url]) if url in PHOTOS else Resp(code=404)

    def post(self, *_a, **_kw):
        self.asked += 1
        kind = self.kinds.pop(0)
        if kind is None:
            return Resp(code=429)
        text = json.dumps({"tur": kind[0], "guven": kind[1], "neden": "deneme"})
        return Resp(js={"candidates": [{"content": {"parts": [{"text": text}]}}]})


os.chdir(tempfile.mkdtemp())
OUT = Path("bg.jpg")
bot.is_valid_article_photo = lambda p: True
bot.detect_image_corruption_or_glitch = lambda p: (False, "")
MAIN = {"title": "Fenerbahçe'de Nene ameliyat edildi, derbide yok", "summary": "", "source": "NTV", "category": "FUTBOL", "link": "",
        "image_url": "https://a/sablon.jpg"}
BACKUP = dict(MAIN, title="Nene ameliyat edildi: Fenerbahçe derbide eksik", source="AA", link="https://b/h", image_url="https://b/enkaz.jpg")
BACKUP["kw"] = bot.extract_keywords(BACKUP["title"])


def run(net, fn, *args, **kw):
    g._cache.clear()
    g._checks = 0
    bot.requests = net
    return fn(*args, **kw)


# Adresinden belli olan görsel indirilmez bile
net = Net()
assert not run(net, bot.fetch_article_image, dict(MAIN, image_url=NTV), OUT) and NTV not in net.got and not net.asked
# Gemini kararları
for kind, ok in ((("foto", 95), True), (("sablon", 95), False), (("kanal_logosu", 85), False), (("yayin_ekrani", 90), False),
                 (("sablon", 60), True), (("alakasiz", 85), True), (("alakasiz", 95), False)):
    assert run(Net(kind), bot.fetch_article_image, dict(MAIN), OUT) is ok, kind
# Gemini'ye ulaşılamazsa fotoğraf kullanılır
assert run(Net(None, None, None), bot.fetch_article_image, dict(MAIN), OUT)
# Reddedilen görselin yerine aynı olayın başka kaynaktaki fotoğrafı
net = Net(("sablon", 95), ("foto", 95))
assert run(net, bot.fetch_article_image_with_backup, dict(MAIN), OUT, [dict(BACKUP)])
assert net.got[-1] == "https://b/enkaz.jpg"
# Aynı görsel iki kez sorulmaz; turda en çok MAX_CHECKS istek
net = Net(("foto", 95))
assert run(net, bot.fetch_article_image, dict(MAIN), OUT) and bot.fetch_article_image(dict(MAIN), OUT) and net.asked == 1
g._cache.clear()
g._checks = g.MAX_CHECKS
assert bot.fetch_article_image(dict(MAIN), OUT) and net.asked == 1
print("Haber görseli denetimi: tamam")
