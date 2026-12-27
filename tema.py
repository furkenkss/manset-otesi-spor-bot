# -*- coding: utf-8 -*-
"""Özel gün temaları (iki repoda aynı dosya; furkan 27.12.2026: yılbaşı, Ramazan, Sevgililer, resmi/milli/dini günler).

Tema günü her kart ve video, o güne özel renkli bir çerçevenin İÇİNE küçültülerek yerleştirilir: süs ve kutlama yazısı
yalnız çerçevede durur, içeriğin üstüne hiçbir şey binmez. Tarihler Türkiye saatine göredir; gün geçince kendiliğinden
kapanır. 10 Kasım'da görüntü siyah beyazdır. Ölüm/afet gibi hassas haberde kutlama çerçevesi konmaz.
Deneme: TEMA=yilbasi (ya da THEMES'teki başka ad); TEMA=0 bütün temaları kapatır.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

import kalite
import kart_anim

TR = dt.timezone(dt.timedelta(hours=3))
GOLD, WHITE = (245, 196, 80), (255, 255, 255)

# ad: (çerçevenin üst rengi, alt rengi, vurgu, süs)
THEMES = {
    "yilbasi": ((132, 16, 30), (12, 62, 44), GOLD, "kar"),
    "sevgililer": ((190, 24, 76), (96, 10, 48), (255, 190, 210), "kalp"),
    "ramazan": ((24, 28, 78), (10, 14, 44), GOLD, "hilal"),
    "bayram": ((8, 92, 80), (4, 46, 44), GOLD, "hilal"),
    "kandil": ((30, 20, 70), (10, 8, 34), GOLD, "hilal"),
    "milli": ((208, 12, 28), (150, 6, 18), WHITE, "bayrak"),
    "isci": ((190, 30, 40), (110, 14, 22), WHITE, "yildiz"),
    "anma": ((18, 18, 18), (0, 0, 0), (200, 200, 200), "kurdele"),
}

# Her yıl aynı güne düşenler: (ay, gün) -> (tema, yazı)
FIXED = {
    (12, 31): ("yilbasi", "MUTLU YILLAR"),
    (1, 1): ("yilbasi", "MUTLU YILLAR"),
    (2, 14): ("sevgililer", "14 ŞUBAT SEVGİLİLER GÜNÜ"),
    (3, 18): ("milli", "18 MART ÇANAKKALE ZAFERİ"),
    (4, 23): ("milli", "23 NİSAN KUTLU OLSUN"),
    (5, 1): ("isci", "1 MAYIS KUTLU OLSUN"),
    (5, 19): ("milli", "19 MAYIS KUTLU OLSUN"),
    (7, 15): ("milli", "15 TEMMUZ DEMOKRASİ GÜNÜ"),
    (8, 30): ("milli", "30 AĞUSTOS ZAFER BAYRAMI"),
    (10, 29): ("milli", "29 EKİM KUTLU OLSUN"),
    (11, 10): ("anma", "10 KASIM • SAYGIYLA ANIYORUZ"),
}


def _days(first: dt.date, last: dt.date, theme: str, text: str) -> dict:
    return {first + dt.timedelta(n): (theme, text) for n in range((last - first).days + 1)}


# Diyanet 2027 dini günler takvimi (27.12.2026'da kontrol edildi). kestirme: yalnız 2027; Aralık 2027'de 2028 eklenmeli.
RELIGIOUS = {
    **_days(dt.date(2027, 2, 8), dt.date(2027, 3, 8), "ramazan", "HAYIRLI RAMAZANLAR"),
    **_days(dt.date(2027, 3, 9), dt.date(2027, 3, 11), "bayram", "RAMAZAN BAYRAMI MÜBAREK OLSUN"),
    **_days(dt.date(2027, 5, 16), dt.date(2027, 5, 19), "bayram", "KURBAN BAYRAMI MÜBAREK OLSUN"),
    dt.date(2027, 1, 4): ("kandil", "MİRAÇ KANDİLİ MÜBAREK OLSUN"),
    dt.date(2027, 1, 22): ("kandil", "BERAT KANDİLİ MÜBAREK OLSUN"),
    dt.date(2027, 3, 5): ("kandil", "KADİR GECESİ MÜBAREK OLSUN"),
    dt.date(2027, 8, 13): ("kandil", "MEVLİD KANDİLİ MÜBAREK OLSUN"),
    dt.date(2027, 12, 2): ("kandil", "REGAİP KANDİLİ MÜBAREK OLSUN"),
    dt.date(2027, 12, 24): ("kandil", "MİRAÇ KANDİLİ MÜBAREK OLSUN"),
}

SENSITIVE = re.compile(
    r"(?<!\w)(?:vefat|hayatını kaybet|yaşamını yitir|başsağlığı|taziye|cenaze|şehit|ölüm|öldü|ölü |deprem|felaket|facia|"
    r"yas ilan|milli yas|katliam|intihar|yaralı|yaralandı|saldırı|patlama|cinayet|yangın|sel )", re.IGNORECASE)

_done: set = set()  # bu turda temalanmış dosyaların özeti (aynı görsel iki kez çerçevelenmesin)


def current(text: str = "", today: dt.date | None = None) -> tuple | None:
    """(tema adı, yazı) ya da None. Öncelik: sabit gün > dini gün."""
    forced = os.environ.get("TEMA", "").strip().lower()
    day = today or dt.datetime.now(TR).date()
    if forced == "0":
        return None
    if forced in THEMES:
        found = (forced, next((t for k, t in [*FIXED.values(), *RELIGIOUS.values()] if k == forced), ""))
    else:
        found = FIXED.get((day.month, day.day)) or RELIGIOUS.get(day)
    if found and found[0] != "anma" and SENSITIVE.search(str(text or "").replace("İ", "i")):
        return None
    return found


def _font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def layout(w: int, h: int) -> tuple:
    """İçeriğin çerçevedeki yeri: (x, y, genişlik, yükseklik). Dikeyde üst boşluk daha büyük (uygulama başlığı)."""
    top, bottom = (196, 34) if h / w > 1.5 else (96, 22)
    k = (h - top - bottom) / h
    cw, ch = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    return (w - cw) // 2, top, cw, ch


def _star(d, cx, cy, r, fill, rot=-math.pi / 2):
    d.polygon([(cx + (r if i % 2 == 0 else r * 0.42) * math.cos(rot + i * math.pi / 5),
                cy + (r if i % 2 == 0 else r * 0.42) * math.sin(rot + i * math.pi / 5)) for i in range(10)], fill=fill)


def _ornament(d, kind: str, cx: float, cy: float, r: float, accent: tuple, ground: tuple):
    if kind == "kar" and r > 10 and int(cx + cy) % 3 == 0:  # yılbaşı topu
        d.line([cx, cy - r * 1.5, cx, cy - r], fill=accent, width=2)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent)
        d.ellipse([cx - r * 0.55, cy - r * 0.6, cx - r * 0.1, cy - r * 0.15], fill=WHITE)
    elif kind == "kar":
        for i in range(3):
            a = i * math.pi / 3
            d.line([cx - r * math.cos(a), cy - r * math.sin(a), cx + r * math.cos(a), cy + r * math.sin(a)],
                   fill=WHITE, width=max(2, int(r / 5)))
    elif kind == "kalp":
        d.ellipse([cx - r, cy - r * 0.8, cx + r * 0.04, cy + r * 0.2], fill=accent)
        d.ellipse([cx - r * 0.04, cy - r * 0.8, cx + r, cy + r * 0.2], fill=accent)
        d.polygon([(cx - r * 0.97, cy - r * 0.12), (cx + r * 0.97, cy - r * 0.12), (cx, cy + r)], fill=accent)
    elif kind in ("hilal", "bayrak"):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent)
        d.ellipse([cx - r * 0.45, cy - r * 0.8, cx + r * 1.15, cy + r * 0.8], fill=ground)
        _star(d, cx + r * 0.75, cy, r * 0.45, accent, rot=math.pi)
    elif kind == "yildiz":
        _star(d, cx, cy, r, accent)
    elif kind == "kurdele":
        d.polygon([(cx - r * 0.5, cy - r), (cx - r * 0.1, cy - r), (cx + r * 0.7, cy + r), (cx + r * 0.25, cy + r)], fill=accent)
        d.polygon([(cx + r * 0.5, cy - r), (cx + r * 0.1, cy - r), (cx - r * 0.7, cy + r), (cx - r * 0.25, cy + r)], fill=accent)


def frame(w: int, h: int, theme: str, text: str) -> Image.Image:
    """w x h çerçeve (ortası içerikle örtülecek)."""
    top_c, bottom_c, accent, kind = THEMES[theme]
    img = Image.linear_gradient("L").resize((w, h))
    img = Image.composite(Image.new("RGB", (w, h), bottom_c), Image.new("RGB", (w, h), top_c), img)
    d = ImageDraw.Draw(img)
    x, y, cw, ch = layout(w, h)
    rng = random.Random(theme)  # süs yerleri her karede aynı

    def ground(at_y):
        return img.getpixel((2, min(h - 1, max(0, int(at_y)))))

    # yanlar: ince kenar boşluğuna süs
    r = min(x * 0.34, 17)
    for i, sy in enumerate(range(y + 40, y + ch - 20, 118)):
        for side, sx in enumerate((x / 2, w - x / 2)):
            yy = sy + (i + side) % 2 * 36
            _ornament(d, kind, sx, yy, r * rng.uniform(0.7, 1.0), accent, ground(yy))
    # üst şerit: ortada yazı, iki yanında büyük süs
    mid = y - 48
    size = 50
    while size > 24 and d.textlength(text, font=_font(size)) > w - 260:
        size -= 2
    font = _font(size)
    half = d.textlength(text, font=font) / 2
    d.text((w / 2, mid), text, font=font, fill=WHITE, anchor="mm")
    for sign in (-1, 1):
        cx = w / 2 + sign * (half + 54)
        if 40 < cx < w - 40:
            _ornament(d, kind, cx, mid, 27, accent, ground(mid))
    if y > 120:  # dikey: yazının üstü de dolsun
        for sx in range(60, w, 96):
            sy = 40 + rng.randint(-14, 30)
            _ornament(d, kind, sx, sy, rng.uniform(9, 15), accent, ground(sy))
    d.rectangle([x - 4, y - 4, x + cw + 3, y + ch + 3], outline=accent, width=4)
    return img


def _digest(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def done(path) -> bool:
    """Dosya bu turda temalandı mı?"""
    try:
        return _digest(Path(path)) in _done
    except OSError:
        return False


def image(path, text: str = "") -> bool:
    """Görseli yerinde temalar. Tema yoksa, zaten temalıysa ya da hata olursa False (dosya değişmez)."""
    found = current(text)
    try:
        path = Path(path)
        if not found or _digest(path) in _done:
            return False
        boxes = kart_anim.boxes(path)
        with Image.open(path) as raw:
            src = ImageOps.exif_transpose(raw).convert("RGB")
        if found[0] == "anma":
            src = ImageOps.grayscale(src).convert("RGB")
        w, h = src.size
        x, y, cw, ch = layout(w, h)
        out = frame(w, h, *found)
        out.paste(src.resize((cw, ch), Image.Resampling.LANCZOS), (x, y))
        extra = {"comment": kart_anim.comment([(x + a * cw / w, y + b * ch / h, x + c * cw / w, y + e * ch / h)
                                               for a, b, c, e in boxes])} if boxes else {}
        out.save(path, "PNG" if path.suffix.lower() == ".png" else "JPEG", **kalite.JPEG, **extra)
        _done.add(_digest(path))
        return True
    except Exception as exc:  # tema yayını asla düşürmez
        print(f"Tema görsele eklenemedi: {type(exc).__name__} {str(exc)[:100]}")
        return False


def video(path, text: str = "") -> bool:
    """Videoyu yerinde temalar (ses aynen kalır). Tema yoksa, zaten temalıysa ya da hata olursa False."""
    found = current(text)
    try:
        path = Path(path)
        if not found or _digest(path) in _done:
            return False
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                "-of", "csv=p=0:s=x", str(path)], capture_output=True, text=True, timeout=60, check=True)
        w, h = (int(v) for v in probe.stdout.strip().split("x")[:2])
        x, y, cw, ch = layout(w, h)
        with tempfile.TemporaryDirectory(prefix="tema_") as tmp:
            png, out = os.path.join(tmp, "f.png"), os.path.join(tmp, "out.mp4")
            frame(w, h, *found).save(png)
            gray = ",hue=s=0" if found[0] == "anma" else ""
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-i", png, "-filter_complex",
                            f"[0:v]scale={cw}:{ch}{gray},setsar=1[c];[1:v][c]overlay={x}:{y},format=yuv420p[v]",
                            "-map", "[v]", "-map", "0:a?", *kalite.VIDEO, "-c:a", "copy", "-movflags", "+faststart", out],
                           check=True, timeout=600, capture_output=True)
            shutil.move(out, str(path))
        _done.add(_digest(path))
        return True
    except Exception as exc:
        print(f"Tema videoya eklenemedi: {type(exc).__name__} {str(exc)[:100]}")
        return False
