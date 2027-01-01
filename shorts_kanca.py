"""YouTube/TikTok kancası ve kapağı (furkan 27.12.2026: "kapak ekle, kancaya önem ver", izlenme 1000'i geçmiyor).

Kanca: videonun ilk karesinden başlayan, 1,4 sn duran büyük meydan okuma bandı (video uzamaz, ses değişmez). İlk kare
olduğu için TikTok profilinde ve YouTube'un özel kapak kabul etmediği durumda kapak yerine de görünür.
Kapak: türüne göre renkli, büyük yazılı 1080x1920 JPEG; YouTube'a yt_uploader yüklemeden sonra ayrıca gönderir.
Metinler kalıptır: cevabı ele vermez, uydurma oran ("kimse bilemiyor") yazmaz.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import kalite
import kapak
import shorts_oyun as o

HOOK_SEC, SLIDE_SEC = 1.4, .25


def texts(kind: str, item: dict) -> tuple:
    """(büyük kanca cümlesi, üstündeki küçük etiket)."""
    if kind == "game":
        t = item.get("type")
        if t == "career":
            return "KAÇINCI TAKIMDA BİLİRSİN?", "KİM BU FUTBOLCU?"
        if t == "common":
            return "3 FUTBOLCU, 1 ORTAK KULÜP!", "BULABİLİR MİSİN?"
        if t == "value":
            return "HANGİSİ DAHA PAHALI?", "5'TE KAÇ YAPARSIN?"
        if t == "logoquiz":
            return "4'TE 4 YAPABİLİR MİSİN?", "LOGODAN TAKIMI BİL"
        if t == "rules":
            return item["hook"], item.get("series", "")
        if t == "blind":
            return "KÖR SIRALAMA", "SIRADAKİNİ GÖRMEDEN SEÇ"
        if t == "memory":
            return "HANGİSİ KAYBOLDU?", "HAFIZA TESTİ"
        if t == "sim":
            return f"{item['home']} - {item['away']}: TARAFINI SEÇ!", "TOP SİMÜLASYONU"
        return "TAKIMIN KAÇINCI SIRADA?", f"{kapak.tr_upper(item.get('league', ''))} ZİRVE YARIŞI"
    if kind == "quiz":
        return "4 SANİYEN VAR!", "SPOR QUİZİ"
    if kind == "ranking":
        return {"puan": "TAKIMIN KAÇINCI SIRADA?", "gol": "GOL KRALI KİM?"}.get(item.get("board"), "ZİRVEDE KİM VAR?"), "SIRALAMA"
    return {"match": ("SENCE KİM KAZANIR?", "BÜYÜK MAÇ"), "history": ("BUNU HATIRLIYOR MUSUN?", "TARİHTE BUGÜN"),
            "comparison": ("HANGİSİ DAHA İYİ?", "KARŞILAŞTIRMA"), "match_end": ("BU MAÇTA NELER OLDU?", "MAÇ SONU"),
            "match_flow": ("MAÇ NASIL KOPTU?", "MAÇIN AKIŞI"), "goal_model": ("BU GOL NASIL OLDU?", "3 BOYUTLU MAKET")
            }.get(kind, ("BUNU DUYDUN MU?", "SON GELİŞME"))


def _wrap(text: str, size: int, width: int = 940) -> list:
    font, lines = o._font(size), []
    for word in text.split():
        if lines and font.getlength(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def _chip(d, y: int, text: str) -> None:
    width = min(900, o._font(46, "ExtraBold").getlength(text)) + 70
    d.rounded_rectangle([540 - width / 2, y - 44, 540 + width / 2, y + 44], 44, fill=(255, 214, 0, 255))
    o._text(d, 540, y, text, 46, (20, 14, 30), "ExtraBold", maxw=900)


def _banner(headline: str, chip: str) -> Image.Image:
    lines = _wrap(headline, 104, 900)
    height = 190 + 124 * len(lines)
    img = Image.new("RGBA", (1080, height))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([30, 46, 1050, height - 4], 48, fill=(206, 17, 38, 250), outline=(255, 255, 255, 255), width=8)
    _chip(d, 48, chip)
    for i, line in enumerate(lines):
        o._text(d, 540, 172 + 124 * i, line, 104, maxw=950)
    return img


def add_hook(video, kind: str, item: dict, center: int = 0) -> None:
    """Videonun başına kanca bandını bindirir; olmazsa video olduğu gibi kalır."""
    # Oyun ve quizde bant aşağıda durur: ilk karede görünen kulüp, isim ve şıkları örtmesin
    center = center or {"game": 1300, "quiz": 1440}.get(kind, 960)
    if kind == "game" and item.get("type") in ("rules", "blind", "memory"):
        return  # bu sahnelerin kendi kanca kutusu var
    if kind in ("ranking", "news", "match", "history"):
        return  # açılışları kendi sorusunu/haberini tam ekran verir; bant örterdi
    try:
        with tempfile.TemporaryDirectory(prefix="kanca_") as tmp:
            png, out = os.path.join(tmp, "k.png"), os.path.join(tmp, "out.mp4")
            banner = _banner(*texts(kind, item))
            banner.save(png)
            y = center - banner.height // 2
            # HOOK_SEC sonunda yukarı kayarak çıkar
            expr = f"{y}-max(0\\,t-{HOOK_SEC - SLIDE_SEC})*{(y + banner.height) / SLIDE_SEC:.0f}"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", png, "-filter_complex",
                            f"[0:v][1:v]overlay=0:'{expr}':enable='lt(t,{HOOK_SEC})',format=yuv420p[v]", "-map", "[v]",
                            "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "copy",
                            "-movflags", "+faststart", out], check=True, timeout=300, capture_output=True)
            shutil.move(out, str(video))
    except Exception as exc:
        print(f"Kanca eklenemedi: {type(exc).__name__} {str(exc)[:100]}")


def _cover_logos(kind: str, item: dict) -> list:
    """Kapaktaki logolar; cevabı ele verecek türde (logo bilmecesi, ortak kulüp, quiz) logo yok."""
    if "logos" in item:
        return item["logos"]
    if kind == "game":
        kind = item.get("type")
    names = {"career": [s[1] for s in item.get("stops", [])][:3], "sim": [item.get("home"), item.get("away")],
             "comparison": [item.get("left"), item.get("right")], "match": item.get("teams"), "history": item.get("teams"),
             "news": item.get("teams") or item.get("clubs"),
             "match_end": item.get("teams"), "match_flow": item.get("teams"), "goal_model": item.get("teams")}.get(kind) or []
    out = []
    for name in names:
        try:
            import takim_logo
            logo = takim_logo.get(name) if name else None
        except Exception:
            logo = None
        if logo is not None:
            out.append(logo)
    return out


# Kapak zemini (üst, alt): profilde yan yana duran videolar tür tür ayrışsın
_COVERS = {"career": ((126, 34, 206), (30, 10, 80)), "common": ((0, 150, 136), (5, 40, 60)),
           "value": ((214, 40, 40), (60, 8, 30)), "logoquiz": ((230, 110, 0), (90, 20, 20)),
           "sim": ((20, 140, 90), (6, 40, 50)), "race": ((30, 90, 220), (10, 14, 60)), "quiz": ((210, 40, 110), (50, 10, 70)),
           "ranking": ((30, 90, 220), (10, 14, 60)), "rules": ((18, 122, 67), (6, 40, 24)),
           "blind": ((28, 30, 46), (10, 10, 20)), "memory": ((124, 58, 237), (24, 6, 56))}


_HIDDEN_ANSWER = ("career", "common", "value", "logoquiz", "quiz", "blind", "memory")


def _draw_cover(headline: str, chip: str, key: str, logos: list) -> Image.Image | None:
    top, bottom = _COVERS.get(key, ((200, 24, 50), (40, 8, 30)))
    img = o._background(top, bottom, [(540, 760, 520, tuple(min(255, c + 60) for c in top))])
    d = ImageDraw.Draw(img)
    logos = logos[:3]
    # Büyük "?" yalnız cevabı saklanan türde; haber/maç kapağı bilmece gibi görünmesin (29.12.2026, TikTok profili)
    plain = not logos and key not in _HIDDEN_ANSWER
    if chip and not plain:
        _chip(d, 440, chip)
    if logos:
        size = 330 if len(logos) < 3 else 290
        for i, logo in enumerate(logos):
            x = 540 + (i - (len(logos) - 1) / 2) * (size + 36)
            d.ellipse([x - size / 2, 720 - size / 2, x + size / 2, 720 + size / 2], fill=(255, 255, 255))
            mark = logo.convert("RGBA")
            mark.thumbnail((int(size * .7),) * 2, Image.Resampling.LANCZOS)
            img.paste(mark, (int(x - mark.width / 2), 720 - mark.height // 2), mark)
    elif not plain:
        d.ellipse([330, 510, 750, 930], fill=(255, 214, 0))
        o._text(d, 540, 724, "?", 300, bottom)
    for size in (156, 136, 118, 100, 86, 74, 64):
        lines = _wrap(headline, size)
        if len(lines) * size * 1.16 <= (800 if plain else 580) and all(o._font(size).getlength(x) <= 960 for x in lines):
            break
    else:
        return None
    top_y = (960 if plain else 1270) - len(lines) * size * 1.16 / 2
    if chip and plain:
        _chip(d, int(top_y - 100), chip)
    y = top_y + size * .58
    for line in lines:
        o._text(d, 540, y, line, size, maxw=960, stroke_width=6, stroke_fill=(15, 8, 25))
        y += size * 1.16
    return img


def cover(out, kind: str, item: dict, title: str = "") -> str:
    """Kapak JPEG'i (yol) ya da "" (üretilemezse). Oyunda kanca cümlesi, quizde soru, haber ve maçta gerçek başlık."""
    try:
        headline, chip = texts(kind, item)
        key = item.get("type") if kind == "game" else kind
        if key == "career":
            main, chip = "KİM BU FUTBOLCU?", "KARİYERDEN TAHMİN"
        elif kind == "game":
            main = headline
        else:
            main = kapak.tr_upper(item.get("question") if kind == "quiz" else title) or headline
        img = _draw_cover(main, chip, key, _cover_logos(kind, item)) or _draw_cover(headline, chip, key, [])
        img.save(out, "JPEG", **kalite.JPEG)
        return str(out)
    except Exception as exc:
        print(f"Shorts kapağı üretilemedi: {type(exc).__name__} {str(exc)[:100]}")
        return ""
