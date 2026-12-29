# -*- coding: utf-8 -*-
"""Reels kapağı (kullanıcı isteği 24.12.2026; iki repoda aynı dosya): büyük başlıklı, logolu 1080x1920 JPEG.

Kapak videodan rastgele bir kare olmasın, profile gelen sayfanın ne paylaştığını bir bakışta görsün.
Fotoğraf net ve üstte, başlık küçük harfle altta (furkan 30.12.2026: büyük harfli, kararmış kapaklar ızgarada yazı duvarı
gibi duruyordu, profil ziyareti takibe dönmüyordu).
Instagram profil ızgarası ortadaki 1080x1440'ı, akış 1080x1350'yi gösterir: bütün yazı SAFE_TOP..SAFE_BOTTOM içindedir.
Başlık kesilmez; sığmazsa ya da herhangi bir hata olursa None döner ve Instagram eskisi gibi videodan kare kullanır.
Kapak, yayından önce videonun kareleriyle birlikte son denetimden geçer (son_denetim.gate(cover=...)).
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

import dikey_kart
import isimsiz
import kalite

W, H = 1080, 1920
SAFE_TOP, SAFE_BOTTOM = 300, 1620
MARGIN = 72
TITLE_SIZES = range(118, 57, -6)
BRANDS = {
    "news": ("MANŞET ÖTESİ", "@manset.otesi", (214, 31, 38)),
    "sport": ("MANŞET ÖTESİ SPOR", "@mansetotesispor", (16, 185, 129)),
}
WHITE = (248, 250, 252)
PHOTO_TOP = 240  # profil ızgarasının 3:4 kesimi 240. pikselden başlar; baş kesilmesin
DARK = (8, 12, 24)
YELLOW = (255, 214, 0)


def tr_upper(text: str) -> str:
    return str(text or "").replace("i", "İ").replace("ı", "I").upper()


def _font(size: int):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default(size)


def _video_frame(video: Path) -> Image.Image | None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.0", "-i", str(video), "-frames:v", "1", "-f", "image2pipe",
                        "-c:v", "mjpeg", "-q:v", "3", "-"], capture_output=True, timeout=60)
    return Image.open(io.BytesIO(r.stdout)).convert("RGB") if r.stdout else None


def _fit_title(draw, title: str, max_w: int, max_h: int):
    """(yazı tipi, satırlar, satır yüksekliği) ya da sığmıyorsa None."""
    for size in TITLE_SIZES:
        font = _font(size)
        lines, cur = [], ""
        for word in title.split():
            trial = f"{cur} {word}".strip()
            if cur and draw.textlength(trial, font=font) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        lines.append(cur)
        step = int(size * 1.16)
        if step * len(lines) <= max_h and all(draw.textlength(x, font=font) <= max_w for x in lines):
            return font, lines, step
    return None


def stamp(video, cover) -> None:
    """Kapağı videonun yalnız ilk karesine basar (furkan 27.12.2026): kapak yükleme vermeyen TikTok ve Facebook ilk kareyi
    gösterir. Süre ve ses değişmez; olmazsa video olduğu gibi kalır."""
    try:
        with tempfile.TemporaryDirectory(prefix="ilkkare_") as tmp:
            out = os.path.join(tmp, "out.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(cover), "-filter_complex",
                            "[1:v][0:v]scale2ref[c][v0];[v0][c]overlay=enable='eq(n,0)',format=yuv420p[v]", "-map", "[v]",
                            "-map", "0:a?", *kalite.VIDEO, "-c:a", "copy", "-movflags", "+faststart", out],
                           check=True, timeout=300, capture_output=True)
            shutil.move(out, str(video))
    except Exception as exc:
        print(f"Kapak ilk kareye basılamadı: {type(exc).__name__} {str(exc)[:100]}")


def build(video, out, title: str, profile: str = "news", chip: str = "", photo=None, logos=()) -> Path | None:
    try:
        title = " ".join(str(title or "").split())
        if not title or isimsiz.find(title, title):
            return None
        brand, _handle, accent = BRANDS[profile]
        pic = None
        if photo and Path(photo).exists():
            with Image.open(photo) as raw:
                pic = raw.convert("RGB")
        base = pic or _video_frame(Path(video))
        if base is None:
            return None
        if pic is not None and pic.width < pic.height:  # dikey tasarım/harita fotoğraf alanına konmaz (kesilir)
            pic = None
        title_top, brand_y = 620, SAFE_TOP
        if pic is not None:
            img = Image.new("RGB", (W, H), dikey_kart.BG)
            img.paste(dikey_kart.hero(Path(photo)), (0, PHOTO_TOP))
            ramp = Image.new("L", (1, H), 0)
            for y in range(H):
                top = max(0.0, 1 - (y - PHOTO_TOP) / 120)  # üst kenar zemine karışır
                low = (y - (PHOTO_TOP + dikey_kart.HERO - 290)) / 250  # alt kenar başlık zeminine
                ramp.putpixel((0, y), int(255 * min(1.0, max(0.0, top, low))))
            img.paste(Image.new("RGB", (W, H), dikey_kart.BG), (0, 0), ramp.resize((W, H)))
            title_top, brand_y = PHOTO_TOP + dikey_kart.HERO - 150, SAFE_BOTTOM - 60  # rozet yüzü kapatmasın
        else:
            # Zemin: aynı görselin çok bulanık ve koyu hâli (videodaki yazılar okunmaz, doku kalır)
            bg = ImageOps.fit(base, (W // 8, H // 8)).filter(ImageFilter.GaussianBlur(5)).resize((W, H), Image.Resampling.BICUBIC)
            img = ImageEnhance.Brightness(bg).enhance(0.45)
        d = ImageDraw.Draw(img)

        # Marka: rozet + sayfa adı
        font = _font(44 if len(brand) > 14 else 52)
        x = MARGIN if pic is None else int(W - 130 - d.textlength(brand, font=font)) // 2
        d.rounded_rectangle((x, brand_y, x + 104, brand_y + 104), radius=22, fill=accent)
        d.text((x + 52, brand_y + 52), "MÖ", font=_font(52), fill=WHITE, anchor="mm")
        d.text((x + 130, brand_y + 52), brand, font=font, fill=WHITE, anchor="lm")

        y = title_top
        logos = [x for x in (logos or []) if x is not None][:3]
        x = MARGIN
        if chip:
            text = tr_upper(chip)
            f = _font(40)
            cw = int(d.textlength(text, font=f)) + 48
            d.rounded_rectangle((x, y + 16, x + cw, y + 90), radius=14, fill=accent)
            d.text((x + cw / 2, y + 53), text, font=f, fill=WHITE, anchor="mm")
            x += cw + 28
        for logo in logos:
            mark = ImageOps.contain(logo.convert("RGBA"), (96, 96))
            d.ellipse((x, y, x + 112, y + 112), fill=WHITE)
            img.paste(mark, (x + 56 - mark.width // 2, y + 56 - mark.height // 2), mark)
            x += 130
        if chip or logos:
            y += 138

        bottom = SAFE_BOTTOM - 90
        fitted = _fit_title(d, title, W - 2 * MARGIN, bottom - y)
        if not fitted:
            # Fotoğraf paneliyle sığmadıysa başlık öne alınır: paneli atlayıp bulanık zeminle yeniden dene
            return build(video, out, title, profile, chip, None, logos) if pic is not None else None
        font, lines, step = fitted
        y += max(0, (bottom - y - step * len(lines)) // 2)
        keys = dikey_kart.keywords(title.split())
        for line in lines:
            x = (W - d.textlength(line, font=font)) / 2
            for word in line.split():
                d.text((x, y), word, font=font, fill=YELLOW if word in keys else WHITE, stroke_width=3, stroke_fill=DARK)
                x += d.textlength(word + " ", font=font)
            y += step
        if pic is None:
            d.rectangle((MARGIN, SAFE_BOTTOM - 70, MARGIN + 180, SAFE_BOTTOM - 58), fill=accent)
        img.save(out, "JPEG", **kalite.JPEG)
        return Path(out)
    except Exception as exc:
        print(f"Reels kapağı üretilemedi ({type(exc).__name__}: {str(exc)[:120]}); videodan kare kullanılacak.")
        return None
