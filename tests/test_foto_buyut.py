"""Haber fotoğrafının büyük aslı ve yayın ölçüleri (ağ yok). Çalıştır: python3 tests/test_foto_buyut.py"""
import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import foto_buyut as fb  # noqa: E402
import kalite  # noqa: E402
import son_denetim  # noqa: E402
from PIL import Image  # noqa: E402

# --- adres kuralları (23.12.2026'da gerçek sunucularda ölçüldü)
AA = "https://web-cdnprod.aa.com.tr/uploads/Contents/2026/12/23/thumbs_b_c_e497.jpg"
CNN = "https://image.cnnturk.com/i/cnnturk/75/1200x675/6b2bd28bb94489a51a2afc93.jpg"
for url, want in (
        (AA, "https://web-cdnprod.aa.com.tr/uploads/Contents/2026/12/23/e497.jpg"),
        (CNN, "https://image.cnnturk.com/i/cnnturk/100/0x0/6b2bd28bb94489a51a2afc93.jpg"),
        ("https://iasbh.tmgrup.com.tr/49/1200/675/0/135/2048/1286?u=https://isbh.tmgrup.com.tr/sbh/a-1.jpg", "https://isbh.tmgrup.com.tr/sbh/a-1.jpg"),
        ("https://img.piri.net/mncropresize/1200/675/piri/ys/img/a.webp", "https://img.piri.net/piri/ys/img/a.webp"),
        ("https://images.ntv.com.tr/images/a-1.jpg?format=webp&width=1200", "https://images.ntv.com.tr/images/a-1.jpg"),
        ("https://images.euronews.com/articles/stories/10/04/1200x675_cmsv2_ab-1.jpg", "https://images.euronews.com/articles/stories/10/04/1920x1080_cmsv2_ab-1.jpg")):
    assert fb.larger_urls(url)[0] == want, (url, fb.larger_urls(url))
assert fb.larger_urls("https://trthaberstatic.cdn.wp.trt.com.tr/resimler/2508000/a-2509307.jpg") == []
# Sayfadaki aynı fotoğraf: küçük kopya ve sunucunun şişirdiği ölçülü kopya denenmez
page = ('<img src="https://image.cnnturk.com/i/cnnturk/75/1920x1080/6b2bd28bb94489a51a2afc93.jpg">'
        '<img src="https://x.com/foto-konya-enkaz_400x225.jpg"><img src="https://x.com/foto-konya-enkaz_2000x1125.jpg">')
assert fb.larger_urls(CNN, page) == ["https://image.cnnturk.com/i/cnnturk/100/0x0/6b2bd28bb94489a51a2afc93.jpg"]
assert "https://x.com/foto-konya-enkaz.jpg" in fb.larger_urls("https://x.com/foto-konya-enkaz_800x450.jpg", page, 800)
assert not any("400x225" in u for u in fb.larger_urls("https://x.com/foto-konya-enkaz_800x450.jpg", page, 800))


def scene(seed: int, w=2400, h=1350) -> Image.Image:
    """Hem büyük şekli hem ince ayrıntısı olan sahte fotoğraf."""
    base = Image.effect_noise((16, 9), 120 + seed).resize((w, h), Image.Resampling.BICUBIC)
    return Image.blend(base, Image.effect_noise((w, h), 40), 0.35).convert("RGB")


def jpg(im, q=90) -> bytes:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return b.getvalue()


class R:
    def __init__(self, content=b"", code=200, text=""):
        self.content, self.status_code, self.text = content, code, text


class Net:
    def __init__(self, files):
        self.files, self.got = files, []

    def get(self, url, **_kw):
        self.got.append(url)
        if self.files.get(url) == "hata":
            raise OSError("ağ yok")
        return R(self.files[url]) if url in self.files else R(code=404)


BIG_AA = AA.replace("thumbs_b_c_", "")
big = scene(1)
small = jpg(big.resize((864, 486), Image.Resampling.LANCZOS), 80)
size = lambda b: Image.open(io.BytesIO(b)).size  # noqa: E731
assert size(fb.best(small, AA, requests_mod=Net({BIG_AA: jpg(big)}))) == (2400, 1350) and not fb.small()
# Kırpılmamış asıl (3:2) da aynı fotoğraftır
tall = scene(2, 2400, 1600)
crop = jpg(tall.crop((0, 60, 2400, 1410)).resize((864, 486), Image.Resampling.LANCZOS), 80)
assert size(fb.best(crop, AA, requests_mod=Net({BIG_AA: jpg(tall)}))) == (2400, 1600)
# Başka fotoğraf, sunucunun şişirdiği kopya, 404, ağ hatası, bozuk dosya: elimizdeki kalır
fake = jpg(Image.open(io.BytesIO(small)).resize((1920, 1080), Image.Resampling.BICUBIC), 95)
print("ayrıntı: gerçek", round(fb._detail(big, 864), 2), "şişirilmiş", round(fb._detail(fb._open(fake), 864), 2))
for other in (jpg(scene(7)), fake, None, "hata", b"x" * 30_000):
    assert fb.best(small, AA, requests_mod=Net({BIG_AA: other} if other else {})) == small
    assert fb.small()
# 6000 piksellik ajans fotoğrafı küçültülür; büyük fotoğraf için ek indirme yapılmaz
net = Net({})
assert max(size(fb.best(jpg(scene(3, 4200, 2362)), AA, requests_mod=net))) == fb.MAX_SIDE and not net.got

# --- bot akışı: RSS'in 864x486 kopyası yerine asıl kullanılır
bot.gorsel_secimi.check_photo = lambda *a, **k: (True, "uygun")
bot.crosscheck_decoders = lambda *a, **k: False
bot.detect_image_corruption_or_glitch = lambda *a, **k: (False, "")
with tempfile.TemporaryDirectory() as d:
    out = Path(d, "bg.jpg")
    bot.requests = Net({AA: small, BIG_AA: jpg(big)})
    assert bot.fetch_article_image({"title": "Örnek haber", "image_url": AA}, out)
    with Image.open(out) as im:
        assert im.size == (2400, 1350)

    # büyük aslı "bozuk" sayılırsa indirilen küçük kopya kullanılır (23.12.2026: Sabah 2047x1364 renk gürültüsü)
    def glitch(p, *a, **k):
        with Image.open(p) as im:
            return (im.width > 2000, "deneme")
    bot.detect_image_corruption_or_glitch = glitch
    bot.requests = Net({AA: small, BIG_AA: jpg(big)})
    assert bot.fetch_article_image({"title": "Örnek haber", "image_url": AA}, out)
    with Image.open(out) as im:
        assert im.width < 2000 and fb.small()
    bot.detect_image_corruption_or_glitch = lambda *a, **k: (False, "")

    # küçük kalan fotoğraf: aynı olayın büyük fotoğrafı varsa o, yoksa eldeki
    def fetch(b, path):
        fb._width = b["w"]
        Image.new("RGB", (b["w"], 600)).save(path)
        return True
    for others, want in (([{"w": 900}, {"w": 1600}], 1600), ([{"w": 900}], 700), ([], 700)):
        Image.new("RGB", (700, 400)).save(out)
        fb._width = 700
        fb.prefer_large(out, others, fetch)
        with Image.open(out) as im:
            assert im.width == want
        assert not Path(d, "bg_buyuk.jpg").exists()
fb.begin()
assert not fb.small()  # kendi çizdiğimiz harita "küçük" sayılmaz

# --- yerleşim: 16:9 fotoğrafın iki yanındaki kişiler büyük fotoğrafta da kesilmez
wide = Image.new("RGB", (2880, 1620), (40, 90, 40))
wide.paste((250, 0, 0), (0, 0, 200, 1620))
wide.paste((0, 0, 250), (2680, 0, 2880, 1620))
for h in (1350, 1920):
    layer = bot._photo_base_layer(wide, 1080, h, 0.28)
    assert layer.size == (1080, h)
    left, right = layer.getpixel((8, 200)), layer.getpixel((1071, 200))
    assert left[0] > 180 and right[2] > 180, (left, right)

# --- Full HD altı görsel yayına çıkmaz
cap = "Yeterince uzun ve düzgün bir açıklama metni."
noise = lambda w, h: Image.effect_noise((w, h), 80).convert("RGB")  # noqa: E731
assert not son_denetim.rule_issues("post", [noise(1080, 1350)], cap)
assert not son_denetim.rule_issues("story", [noise(1080, 1920)], "")
assert son_denetim.rule_issues("post", [noise(1000, 1250)], cap)
assert son_denetim.rule_issues("story", [noise(720, 1280)], "")
assert "12M" in kalite.VIDEO and kalite.JPEG["subsampling"] == 0
print("test_foto_buyut: tamam")
