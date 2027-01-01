"""Listede TEK maç varsa kartın boş kalmaması için büyük maç görünümü (furkan 1.01.2027: "sayfayı doldur").

Fikstür (ortada saat) ve sonuç (ortada skor) kartları aynı çizimi kullanır: dev logolar, takım renginde ışıma,
büyük saat/skor paneli ve lig/kanal rozetleri. Dönen kutular kart_anim ile sırayla canlandırılır.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

import match_day_card
import sports_cards as sc
import takim_logo

W = 1080


def draw(img: Image.Image, top: int, bottom: int, home: str, away: str, center: str, sub: str = "", chips: tuple = (),
         lines: tuple = ((), ()), logos: tuple = (None, None), colors: tuple | None = None) -> list:
    """img'nin top..bottom alanını tek maçla doldurur. center: saat ya da skor; lines: (sol, sağ) takım altı satırları."""
    h = bottom - top
    cols = colors or match_day_card.pick_colors(home, away)
    size = int(min(390, h * 0.34))
    xs, cy = (282, W - 282), top + int(h * 0.20)

    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for x, col in zip(xs, cols):
        r = int(size * 0.72)
        gd.ellipse([x - r, cy - r, x + r, cy + r], fill=(*col, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    img.paste(glow, (0, 0), glow)

    d = ImageDraw.Draw(img)
    name_y = cy + size // 2 + 62
    for x, col, name, logo in zip(xs, cols, (home, away), logos):
        logo = logo if logo is not None else takim_logo.get(name)
        d.ellipse([x - size // 2 - 12, cy - size // 2 - 12, x + size // 2 + 12, cy + size // 2 + 12], outline=col, width=7)
        takim_logo.paste(img, logo if logo is not None else takim_logo.initials_logo(name), x, cy, size)
        d = ImageDraw.Draw(img)
        t, f = sc._fit(d, name, 54, 470)
        d.text((x, name_y), t, font=f, fill=sc.WHITE, anchor="mm")

    y = name_y + 44
    n_lines = min(6, max(len(lines[0]), len(lines[1])))
    for x, side in zip(xs, lines):
        for i, text in enumerate(side[:n_lines]):
            t, f = sc._fit(d, text, 30, 470, bold=False)
            d.text((x, y + 18 + i * 40), t, font=f, fill=sc.MUTED, anchor="mm")
    y += n_lines * 40 + 24
    boxes = [(40, max(0, cy - size // 2 - 20), W - 40, y)]

    panel_h = int(min(380, (bottom - y) * 0.66))
    d.rounded_rectangle([64, y, W - 64, y + panel_h], radius=40, fill=(17, 26, 46), outline=(255, 255, 255), width=2)
    for x0, col in ((64, cols[0]), (W - 80, cols[1])):
        d.rounded_rectangle([x0, y + 40, x0 + 16, y + panel_h - 40], radius=8, fill=col)
    t, f = sc._fit(d, center, int(min(230, panel_h * 0.64)), W - 220)
    d.text((W // 2, y + int(panel_h * (0.43 if sub else 0.5))), t, font=f, fill=sc.GOLD, anchor="mm")
    if sub:
        d.text((W // 2, y + panel_h - int(panel_h * 0.14)), sub, font=sc._font(36, True), fill=sc.WHITE, anchor="mm")
    boxes.append((64, y, W - 63, y + panel_h + 1))
    y += panel_h

    chips = [c for c in chips if c]
    if chips:
        f = sc._font(38, True)
        widths = [d.textlength(c, font=f) + 72 for c in chips]
        if sum(widths) + 20 * (len(chips) - 1) > W - 128:
            f = sc._font(28, True)
            widths = [d.textlength(c, font=f) + 48 for c in chips]
        x = (W - sum(widths) - 20 * (len(chips) - 1)) / 2
        cy2 = y + (bottom - y) // 2
        for i, (chip, w) in enumerate(zip(chips, widths)):
            bg = sc.GOLD if i else (241, 245, 249)
            d.rounded_rectangle([x, cy2 - 40, x + w, cy2 + 40], radius=40, fill=bg)
            d.text((x + w / 2, cy2), chip, font=f, fill=(10, 14, 26), anchor="mm")
            x += w + 20
        boxes.append((40, cy2 - 42, W - 40, cy2 + 42))
    return boxes
