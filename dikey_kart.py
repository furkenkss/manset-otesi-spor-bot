# -*- coding: utf-8 -*-
"""Haberin dikey (1080x1920) kartı: Story ve karttan üretilen Reels için tek tasarım (iki repoda aynı dosya).

24.12.2026 denetimi: 4:5 kart Reels'te ortada küçücük kalıyor, Story'de fotoğraf dar bir şerit ve altı boş görünüyordu.
Fotoğraf üstte ekranın yarısını kaplar; rozet üstten 260 px, yazılar Reels açıklamasının üstünde kalır; "TAKİP ET"
düğmesi yoktur (tıklanmıyor). Sayfa adı yazılmaz: Reels/Story'de uygulama kendi profil adını
üstüne bindiriyor (27.12.2026). Metin kesilmez: sığmazsa yazı küçülür, yine sığmazsa özet bloğu hiç çizilmez.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from datetime import datetime, timedelta, timezone
import hf_kart

W, H = 1080, 1920
HERO = 980              # fotoğraf alanı (ekranın %51'i)
BADGE_Y = 260
CAT_Y = 926
TEXT_Y = 1008
BOTTOM = 1545           # bunun altını Reels açıklaması kapatır
LEFT, TEXT_W = 70, 880  # sağda Reels düğmeleri için pay
BG = (15, 23, 42)
PANEL = (20, 28, 46)
WHITE = (248, 250, 252)
MUTED = (190, 202, 220)
MIN_KEEP = 0.56         # yatay fotoğrafın en az bu kadarı görünür; daha azı kalacaksa kırpılmaz
SIZES = ((76, 40), (72, 39), (68, 37), (64, 35), (60, 34), (56, 32), (52, 31), (48, 29), (44, 28))


def _font(size: int, bold: bool = False):
    for p in (f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf",
              f"/usr/share/fonts/truetype/liberation/LiberationSans-{'Bold' if bold else 'Regular'}.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def wrap(draw, text: str, font, max_w: int) -> list[str]:
    """Piksel genişliğine göre satırlar; tek başına sığmayan uzun sözcük harften bölünür (kesilmez)."""
    lines, cur = [], ""
    for word in str(text or "").split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        while draw.textlength(word, font=font) > max_w and len(word) > 1:
            n = len(word) - 1
            while n > 1 and draw.textlength(word[:n], font=font) > max_w:
                n -= 1
            lines.append(word[:n])
            word = word[n:]
        cur = word
    if cur:
        lines.append(cur)
    return lines


def faces(im: Image.Image) -> list:
    """Fotoğraftaki yüzler (x0, y0, x1, y1; 0-1 oranı). OpenCV ya da model yoksa boş liste."""
    try:
        import cv2
        import numpy as np
        model = Path(__file__).resolve().parent / "assets" / "face_detection_yunet_2023mar.onnx"
        if not model.exists():
            return []
        small = im.copy()
        small.thumbnail((1280, 1280))
        arr = np.asarray(small)[:, :, ::-1].copy()
        det = cv2.FaceDetectorYN.create(str(model), "", small.size, 0.75, 0.3, 50)
        _, found = det.detect(arr)
        if found is None or not len(found):
            return []
        big = max(f[2] for f in found)  # tribündeki küçük yüzler kadrajı belirlemesin
        return [(f[0] / small.width, f[1] / small.height, (f[0] + f[2]) / small.width, (f[1] + f[3]) / small.height)
                for f in found if f[2] >= big * 0.5]
    except Exception:
        return []


def hero(path: Path) -> Image.Image:
    """1080x980 fotoğraf alanı. Kırpma yüzlere göre ortalanır; yüzler sığmıyorsa (ya da fotoğraf çok yatıksa)
    fotoğraf kırpılmadan, kendi bulanık zemininin üstünde tam genişlikte durur."""
    with Image.open(path) as raw:
        im = ImageOps.exif_transpose(raw).convert("RGB")
    ratio, target = im.width / im.height, W / HERO
    found = faces(im)
    cx, cy = 0.5, 0.3
    if found:
        x0, x1 = min(f[0] for f in found), max(f[2] for f in found)
        cx, cy = (x0 + x1) / 2, sum((f[1] + f[3]) / 2 for f in found) / len(found)
    if ratio > target:
        keep = target / ratio
        if keep < MIN_KEEP or (found and x1 - x0 > keep):
            back = ImageOps.fit(im, (W // 4, HERO // 4), method=Image.Resampling.BILINEAR)
            back = back.filter(ImageFilter.GaussianBlur(9)).resize((W, HERO), Image.Resampling.BICUBIC)
            back = ImageEnhance.Brightness(back).enhance(0.5)
            photo = im.resize((W, round(W / ratio)), Image.Resampling.LANCZOS)
            back.paste(photo, (0, max(0, (HERO - photo.height) // 2)))
            return back
        x = min(max(cx - keep / 2, 0.0), 1.0 - keep)
        box = (round(x * im.width), 0, round((x + keep) * im.width), im.height)
    else:
        keep = ratio / target
        y = min(max(cy - keep * 0.4, 0.0), 1.0 - keep)
        box = (0, round(y * im.height), im.width, round((y + keep) * im.height))
    return im.crop(box).resize((W, HERO), Image.Resampling.LANCZOS)


def keywords(words: list) -> list:
    """Sarı vurgulanacak sözcükler: sayılar, yoksa ilk iki sözcük (kanca ve Reels kapağı ortak)."""
    start = 0
    while start < len(words) - 2 and words[start].lower().rstrip(":") in ("i̇ddia", "ve", "son", "dakika"):
        start += 1  # "İddia: Ve ..." etiket ve bağlaç vurgulanmaz
    return [w for w in words if any(c.isdigit() for c in w)] or words[start:start + 2]


def intro(title: str) -> Image.Image:
    """Videonun ilk 2 saniyesi (kanca; furkan 29.12.2026: izleyenlerin üçte ikisi ilk 3 saniyede geçiyor): başlık ekranı
    dolduran punto ile, sayılar (yoksa ilk iki sözcük) sarı. Üstü saydam: fotoğraf ve rozet görünür."""
    img = Image.new("RGBA", (W, H), BG + (0,))
    ramp = Image.new("L", (1, H), 255)
    for y in range(900):
        ramp.putpixel((0, y), 0 if y < 640 else int(255 * (y - 640) / 260))
    img.putalpha(ramp.resize((W, H)))
    draw = ImageDraw.Draw(img)
    words = str(title or "").split()
    keys = keywords(words)
    for size in range(132, 40, -4):
        font, step = _font(size, True), int(size * 1.18)
        lines = wrap(draw, title, font, 940)
        if len(lines) * step <= 660 and all(w in " ".join(lines).split() for w in words):
            break
    y = 1190 - len(lines) * step // 2
    for line in lines:
        x = (W - draw.textlength(line, font=font)) / 2
        for word in line.split():
            draw.text((x, y), word, font=font, fill=(255, 214, 0) if word in keys else WHITE)
            x += draw.textlength(word + " ", font=font)
        y += step
    return img


def kanca_acik() -> bool:
    """Açılış karşılaştırması (1.01.2027): büyük başlık kancası yalnız çift TSİ saatlerinde. 29.12'de eklenen kanca
    "ilk 3 sn'de geçen" oranını düşürmedi; yayın saati Instagram ölçümünde göründüğü için ayrı kayıt gerekmez.
    kestirme: ~8.01'de iki grubu karşılaştır, kazananı kalıcı yap ve bu işlevi sil."""
    return datetime.now(timezone(timedelta(hours=3))).hour % 2 == 0


def layout(draw, title: str, summary: str) -> tuple:
    """(başlık yazısı, başlık satırları, özet yazısı, özet satırları): BOTTOM'a sığan en büyük boy."""
    room = BOTTOM - TEXT_Y
    for ts, ss in SIZES:
        tf, sf = _font(ts, True), _font(ss)
        tl = wrap(draw, title, tf, TEXT_W)
        sl = wrap(draw, summary, sf, TEXT_W - 64) if summary else []
        need = len(tl) * int(ts * 1.22) + (26 + len(sl) * int(ss * 1.38) + 48 if sl else 0)
        if need <= room:
            return tf, tl, sf, sl
    size = SIZES[-1][0]
    while True:  # özet sığmıyor: çizilmez; başlık sığana kadar küçülür
        tf = _font(size, True)
        tl = wrap(draw, title, tf, TEXT_W)
        if len(tl) * int(size * 1.22) <= room or size <= 24:
            return tf, tl, _font(SIZES[-1][1]), []
        size -= 2


def _layers(img: Image.Image, base: Image.Image, cuts: list) -> list:
    """Zeminden farklı pikseller, yatay dilim dilim: [(RGBA, x, y)]."""
    r, g, b = ImageChops.difference(img, base).split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v else 0)
    full = img.convert("RGBA")
    full.putalpha(mask)
    out = []
    for y0, y1 in zip(cuts, cuts[1:]):
        band = full.crop((0, y0, W, y1))
        box = band.getchannel("A").getbbox()
        if box:
            out.append((band.crop(box), box[0], y0 + box[1]))
    return out


def draw_card(out: Path, *, photo: Path | None, badge: str, badge_fill: tuple, badge_text: tuple, label_color: tuple,
              category: str, title: str, summary: str, date_str: str, date_pill, credit: str = "", note: str = "",
              logos=None, save_opts: dict | None = None) -> Path:
    """date_pill: bot.draw_date_pill; logos: kategori satırının sağına logo çizen fonksiyon (img, sağ, orta y, boy)."""
    img = Image.new("RGB", (W, H), BG)
    has_photo = bool(photo and Path(photo).exists())
    top = None
    if has_photo:
        try:
            top = hero(Path(photo))
            img.paste(top, (0, 0))
        except Exception as exc:
            print(f"Dikey kart fotoğrafı atlandı: {exc}")
            has_photo = False
    shade = Image.new("L", (1, H), 0)
    for y in range(H):
        a = 0
        if y < 420:
            a = int(160 * (1 - y / 420))
        elif y >= HERO - 220:
            a = int(255 * min(1.0, (y - (HERO - 220)) / 210) ** 1.3)
        shade.putpixel((0, y), a)
    shade = shade.resize((W, H))
    img.paste(Image.new("RGB", (W, H), BG), (0, 0), shade)
    base = img.copy()  # yazısız zemin: videoda katmanlar bunun üstüne gelir (hf_kart.py)
    draw = ImageDraw.Draw(img)
    draw.rectangle([(0, 0), (W, 10)], fill=badge_fill)

    bf = _font(36, True)
    bw = int(draw.textlength(badge, font=bf)) + 64
    draw.rounded_rectangle([(LEFT, BADGE_Y), (LEFT + bw, BADGE_Y + 76)], radius=10, fill=badge_fill)
    draw.text((LEFT + bw // 2, BADGE_Y + 38), badge, font=bf, fill=badge_text, anchor="mm")
    date_pill(img, (LEFT + bw + 34, BADGE_Y + 38), date_str, _font(28))
    draw = ImageDraw.Draw(img)

    cf = _font(36, True)
    right = LEFT + 30 + int(draw.textlength(category, font=cf))
    draw.rounded_rectangle([(LEFT, CAT_Y - 8), (right + 18, CAT_Y + 56)], radius=10, fill=(7, 11, 20))
    draw.rectangle([(LEFT, CAT_Y), (LEFT + 12, CAT_Y + 48)], fill=badge_fill)
    draw.text((LEFT + 30, CAT_Y + 4), category, font=cf, fill=label_color)
    if logos:
        logos(img, W - 80, CAT_Y + 14, 100)
        draw = ImageDraw.Draw(img)
    if credit and has_photo:
        draw.text((W - 40, CAT_Y - 40), credit, font=_font(20), fill=(203, 213, 225), anchor="rs")

    tf, title_lines, sf, sum_lines = layout(draw, title, summary)
    cuts = [0, CAT_Y - 76, TEXT_Y - 8]  # video katmanlarının yatay sınırları
    y = TEXT_Y
    for line in title_lines:
        draw.text((LEFT, y), line, font=tf, fill=WHITE)
        y += int(tf.size * 1.22)
        cuts.append(y + 4)
    late = cuts[-1] - 2  # bundan aşağısı (özet, kaynak) başlıktan sonra gelir
    if sum_lines:
        lh = int(sf.size * 1.38)
        y += 26
        draw.rounded_rectangle([(LEFT, y), (LEFT + TEXT_W, y + len(sum_lines) * lh + 48)], radius=16, fill=PANEL)
        y += 24
        for line in sum_lines:
            draw.text((LEFT + 32, y), line, font=sf, fill=MUTED)
            y += lh
        cuts.append(y + 34)

    if note:  # yalnız kaynak satırı (SHOW_SOURCE_CREDIT)
        draw.text((LEFT, 1590), note, font=_font(24), fill=MUTED, anchor="lm")
    img.save(out, format="JPEG", **(save_opts or {"quality": 96, "subsampling": 0}))
    shadow = Image.new("RGBA", (W, H), BG + (0,))
    shadow.putalpha(shade)
    hf_kart.register(out, {"photo": top if has_photo else None, "shade": shadow, "accent": badge_fill[:3], "late": late, "intro": intro(title) if kanca_acik() else None,
                           "layers": _layers(img, base, cuts + [H])})
    return Path(out)
