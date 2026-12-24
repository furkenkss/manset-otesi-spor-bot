"""Dikey haber kartı (dikey_kart.py) ve Reels eşi. Çalıştır: python3 tests/test_dikey_kart.py"""
import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dikey_kart, post_reels  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

TMP = Path(tempfile.mkdtemp())
os.chdir(TMP)


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
uzun = "Ticaret Bakanlığı fahiş fiyat denetimlerini bütün illerde hızlandırdığını ve cezaları artırdığını açıkladı " * 2
tf, tl, sf, sl = dikey_kart.layout(d, uzun, uzun)
check(" ".join(tl) == " ".join(uzun.split()), "uzun başlık kesilmiyor")
check(not sl or " ".join(sl) == " ".join(uzun.split()), "özet ya tam ya hiç")
height = len(tl) * int(tf.size * 1.22) + (26 + len(sl) * int(sf.size * 1.38) + 48 if sl else 0)
check(dikey_kart.TEXT_Y + height <= dikey_kart.BOTTOM, "yazı alt güvenli alanın üstünde")

for size in ((1280, 720), (600, 900), (3000, 800)):
    Image.new("RGB", size, (90, 120, 150)).save("f.jpg")
    check(dikey_kart.hero(Path("f.jpg")).size == (1080, dikey_kart.HERO), f"fotoğraf alanı {size}")

Image.new("RGB", (1080, 1350), (10, 20, 40)).save("kart.jpg")
Image.new("RGB", (1080, 1920), (200, 10, 10)).save("dikey.jpg")
post_reels.dikey_kaydet(Path("kart.jpg"), Path("dikey.jpg"))
check(post_reels.dikey("kart.jpg") == Path("dikey.jpg"), "kartın dikey eşi bulunuyor")
with Image.open(post_reels.compose_frame(Path("dikey.jpg"), Path("k.png"))) as im:
    check(im.getpixel((2, 2))[0] > 180 and im.getpixel((1077, 1917))[0] > 180, "9:16 kart tam ekran")
Image.new("RGB", (1080, 1350), (1, 2, 3)).save("kart.jpg")
check(post_reels.dikey("kart.jpg") is None, "kart başka tasarımla yazılınca eski eş kullanılmıyor")
