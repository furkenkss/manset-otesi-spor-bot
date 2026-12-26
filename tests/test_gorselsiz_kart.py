"""Fotoğrafsız haber kartı boş kalmaz, başlık artığı temizlenir. Çalıştır: python3 tests/test_gorselsiz_kart.py"""
import importlib, os, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DRY_RUN"] = "1"
TMP = Path(tempfile.mkdtemp())
os.chdir(TMP)
from PIL import Image, ImageStat  # noqa: E402
import bot, spor_gorseli  # noqa: E402
from site_artigi import clean_title  # noqa: E402


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


check(clean_title("Beşiktaş Fuzul-Körfez Basket:101-87 (MAÇ SONUCU)") == "Beşiktaş Fuzul-Körfez Basket: 101-87", "etiket ve boşluk")
for t in ("Maç saat 21:00'de, TRT 1:2 yayını", "Galatasaray maçı (CANLI)", "Özet: transferde son durum yok"):
    check(clean_title(t) in (t, "transferde son durum yok"), f"gereksiz değişiklik yok: {t}")

art = {"category": "BASKETBOL", "source": "Fotospor", "title": "Beşiktaş Fuzul-Körfez Basket: 101-87",
       "summary": "Beşiktaş Fuzul, Körfez Basket'i 101-87 yendi."}
empty = lambda path, box: sum(ImageStat.Stat(Image.open(path).convert("RGB").crop(box)).stddev) < 12
bot.build_single_story_image(art, "26.12.2026 • 21:27 TSİ", bg_image=None)
check(not empty(bot.STORY_IMAGE, (0, 380, 1080, 800)), "Story'nin üst yarısı dolu")
shutil.copy(bot.STORY_IMAGE, TMP / "story.jpg")
bot.build_feed_post_image(art["category"], art["title"], art["summary"], art["source"], "26.12.2026", bg_image=None)
check(not empty(bot.POST_IMAGE, (0, 180, 1080, 400)), "Post'un üst kısmı dolu")
for sport in ("football", "basketball", "volleyball", "other"):
    check(spor_gorseli.draw(TMP / f"{sport}.jpg", sport, [], (16, 185, 129), (1080, 980), 580).exists(), f"logosuz çizim: {sport}")
print(TMP)
