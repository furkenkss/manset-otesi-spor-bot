"""Özel gün temaları (tema.py): tarih seçimi, hassas haber, görsel/video boyutu ve animasyon kutuları."""
import datetime as dt
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("TEMA", None)

from PIL import Image  # noqa: E402

import kart_anim  # noqa: E402
import tema  # noqa: E402

D = dt.date
assert tema.current(today=D(2026, 12, 30)) is None
assert tema.current(today=D(2026, 12, 31))[0] == "yilbasi" == tema.current(today=D(2027, 1, 1))[0]
assert tema.current(today=D(2027, 2, 14))[0] == "ramazan"  # Sevgililer teması yok
assert tema.current(today=D(2027, 3, 10))[0] == "bayram"
assert tema.current(today=D(2027, 3, 5))[0] == "ramazan" and tema.current(today=D(2027, 1, 4)) is None  # kandil teması yok
assert tema.current(today=D(2027, 5, 19))[0] == "milli"  # Kurban Bayramı'nın 4. günü
assert tema.current(today=D(2027, 3, 12)) is None
# hassas haberde kutlama yok, anma günü her zaman
assert tema.current("Kazada 3 kişi hayatını kaybetti", D(2027, 1, 1)) is None
assert tema.current("ÖLÜM haberi", D(2027, 1, 1)) is None
assert tema.current("Kazada 3 kişi hayatını kaybetti", D(2027, 11, 10))[0] == "anma"
for name, text in [*tema.FIXED.values(), *tema.RELIGIOUS.values()]:
    assert name in tema.THEMES and text
    for suffix, size in ((".jpg", (1080, 1350)), ("_dikey.jpg", (1080, 1920))):  # hazır çerçeve (araclar/tema_uret.py)
        with Image.open(tema.ASSETS / f"{tema.slug(text)}{suffix}") as im:
            assert im.size == size
    assert (tema.ASSETS / f"{tema.slug(text)}.mp4").exists()

with tempfile.TemporaryDirectory() as tmp:
    card = Path(tmp) / "k.jpg"
    Image.new("RGB", (1080, 1350), (20, 30, 50)).save(card, "JPEG", comment=kart_anim.comment([(70, 400, 1010, 480)]))
    before = card.read_bytes()
    os.environ["TEMA"] = "0"
    assert not tema.image(card) and card.read_bytes() == before
    os.environ["TEMA"] = "yilbasi"
    assert tema.image(card) and tema.done(card)
    assert not tema.image(card)  # ikinci kez çerçevelenmez
    with Image.open(card) as im:
        assert im.size == (1080, 1350)
    x, y, cw, ch = tema.layout(1080, 1350)
    (bx0, by0, bx1, by1), = kart_anim.boxes(card)
    assert x < bx0 < bx1 < x + cw and y < by0 < by1 < y + ch

    mp4 = Path(tmp) / "v.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=1080x1920:d=1", "-f", "lavfi",
                    "-i", "sine=d=1", "-shortest", "-pix_fmt", "yuv420p", str(mp4)], check=True)
    assert tema.video(mp4) and not tema.video(mp4)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0",
                          str(mp4)], capture_output=True, text=True, check=True).stdout
    assert "1080,1920" in out and "audio" in out

print("OK")
