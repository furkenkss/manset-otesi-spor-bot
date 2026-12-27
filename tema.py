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
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

import kalite
import kart_anim

TR = dt.timezone(dt.timedelta(hours=3))

# Çerçeve görselleri HyperFrames ile önceden üretilir (araclar/tema_uret.py)
ASSETS = Path(__file__).resolve().parent / "assets" / "tema"
THEMES = ("yilbasi", "ramazan", "bayram", "kandil", "milli", "isci", "anma")

# Her yıl aynı güne düşenler: (ay, gün) -> (tema, yazı)
FIXED = {
    (12, 31): ("yilbasi", "MUTLU YILLAR"),
    (1, 1): ("yilbasi", "MUTLU YILLAR"),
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


def layout(w: int, h: int) -> tuple:
    """İçeriğin çerçevedeki yeri: (x, y, genişlik, yükseklik); sahne.html ile aynı (1080'de kenarlar 90 px)."""
    cw = round(w * 900 / 1080) // 2 * 2
    ch = round(h * 900 / 1080) // 2 * 2
    top = round(h * (200 / 1920 if h / w > 1.5 else 110 / 1350))
    return (w - cw) // 2, top, cw, ch


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.translate(str.maketrans("ÇĞİÖŞÜçğıöşü", "CGIOSUcgiosu")).lower()).strip("-")


def _asset(found: tuple, w: int, h: int, ext: str) -> Path:
    return ASSETS / f"{slug(found[1])}{'_dikey' if ext == 'jpg' and h / w > 1.5 else ''}.{ext}"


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
        with Image.open(_asset(found, w, h, "jpg")) as back:
            out = back.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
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
        if h / w > 1.5:  # dikey video: hareketli sahne döner
            back = ["-stream_loop", "-1", "-i", str(_asset(found, w, h, "mp4"))]
        else:
            back = ["-loop", "1", "-framerate", "30", "-i", str(_asset(found, w, h, "jpg"))]
        gray = ",hue=s=0" if found[0] == "anma" else ""
        with tempfile.TemporaryDirectory(prefix="tema_") as tmp:
            out = os.path.join(tmp, "out.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), *back, "-filter_complex",
                            f"[0:v]scale={cw}:{ch}{gray},setsar=1[c];[1:v]scale={w}:{h},setsar=1[b];"
                            f"[b][c]overlay={x}:{y}:shortest=1,format=yuv420p[v]",
                            "-map", "[v]", "-map", "0:a?", *kalite.VIDEO, "-c:a", "copy", "-movflags", "+faststart", out],
                           check=True, timeout=600, capture_output=True)
            shutil.move(out, str(path))
        _done.add(_digest(path))
        return True
    except Exception as exc:
        print(f"Tema videoya eklenemedi: {type(exc).__name__} {str(exc)[:100]}")
        return False
