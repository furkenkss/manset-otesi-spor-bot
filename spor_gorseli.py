# -*- coding: utf-8 -*-
"""Fotoğrafı olmayan spor haberi için kendi çizimimiz: branşın sahası + haberdeki kulüplerin logoları.

26.12.2026: fotoğrafı inmeyen basketbol haberinin Story'sinde kartın üst yarısı bomboş çıktı. Haber kartı hiçbir zaman
görselsiz kalmaz; uydurma ya da başka habere ait fotoğraf yerine haberle uyumlu çizim konur (ağ yalnız logo için).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import kalite
import takim_logo

GRASS = (22, 101, 72)
WOOD = (150, 98, 52)
TARAFLEX = (30, 92, 138)
ASPHALT = (42, 52, 70)
BASE = (15, 23, 42)


def _court(sport: str, w: int, h: int) -> Image.Image:
    """Sahanın kuşbakışı çizimi (w x h)."""
    fill = {"basketball": WOOD, "volleyball": TARAFLEX, "football": GRASS}.get(sport, ASPHALT)
    im = Image.new("RGB", (w, h), fill)
    d = ImageDraw.Draw(im)
    line = tuple(min(255, c + 110) for c in fill)
    m, cx, cy, t = w // 16, w // 2, h // 2, max(4, w // 180)
    if sport == "football":  # biçilmiş çim şeritleri
        for i in range(0, w, w // 8):
            d.rectangle([(i, 0), (i + w // 16, h)], fill=tuple(c + 8 for c in fill))
    d.rectangle([(m, m), (w - m, h - m)], outline=line, width=t)
    d.line([(cx, m), (cx, h - m)], fill=line, width=t)
    r = h // 5
    if sport != "volleyball":
        d.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=line, width=t)
    for side, edge in ((1, m), (-1, w - m)):
        def box(depth, half):
            x0, x1 = sorted((edge, edge + side * depth))
            d.rectangle([(x0, cy - half), (x1, cy + half)], outline=line, width=t)
        if sport == "football":
            box(w // 7, h // 3)
            box(w // 18, h // 6)
        elif sport == "basketball":
            box(w // 5, h // 8)
            fx = edge + side * (w // 5)
            d.arc([(fx - h // 8, cy - h // 8), (fx + h // 8, cy + h // 8)], -90 if side > 0 else 90,
                  90 if side > 0 else 270, fill=line, width=t)
            d.arc([(edge - w // 3, m + h // 24), (edge + w // 3, h - m - h // 24)], -90 if side > 0 else 90,
                  90 if side > 0 else 270, fill=line, width=t)
        elif sport == "volleyball":
            d.line([(cx - side * (w // 6), m), (cx - side * (w // 6), h - m)], fill=line, width=t)
    return im


def draw(out: Path, sport: str, logos: list, accent: tuple, size: tuple, cy: int, max_box: int = 340) -> Path:
    """size boyutunda görsel; logolar (yoksa top simgesi) yatayda ortada, dikeyde cy'de. Kenarlar kırpılabilir olduğu
    için önemli öğeler ortadaki %70'te kalır."""
    W, H = size
    img = _court(sport, W, H)
    shade = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shade).ellipse([(-W // 5, cy - H // 2), (W + W // 5, cy + H // 2)], fill=255)
    shade = shade.filter(ImageFilter.GaussianBlur(W // 8))
    img = Image.composite(img, Image.new("RGB", (W, H), BASE), shade)
    d = ImageDraw.Draw(img)
    logos = logos[:3]
    if logos:
        box = min(max_box, {1: 340, 2: 270, 3: 200}[len(logos)])
        gap = 50
        x = W / 2 - (len(logos) * box + (len(logos) - 1) * gap) / 2 + box / 2
        for lg in logos:
            r = box // 2 + max(8, box // 24)
            d.ellipse([(x - r, cy - r), (x + r, cy + r)], fill=(241, 245, 249), outline=accent, width=10)
            takim_logo.paste(img, lg, x, cy, int(box * 0.82))
            d = ImageDraw.Draw(img)
            x += box + gap
    else:
        r = min(150, max_box // 2)
        ball = {"basketball": (214, 108, 40), "volleyball": (250, 204, 21)}.get(sport, (241, 245, 249))
        d.ellipse([(W // 2 - r, cy - r), (W // 2 + r, cy + r)], fill=ball, outline=BASE, width=10)
        if sport == "basketball":
            d.line([(W // 2 - r, cy), (W // 2 + r, cy)], fill=BASE, width=8)
            d.line([(W // 2, cy - r), (W // 2, cy + r)], fill=BASE, width=8)
            d.arc([(W // 2 - 2 * r - 30, cy - r), (W // 2 - 30, cy + r)], -55, 55, fill=BASE, width=8)
            d.arc([(W // 2 + 30, cy - r), (W // 2 + 2 * r + 30, cy + r)], 125, 235, fill=BASE, width=8)
        elif sport == "volleyball":
            for start in (20, 140, 260):
                d.arc([(W // 2 - r, cy - 2 * r), (W // 2 + r, cy)], start // 2 + 20, start // 2 + 90, fill=BASE, width=8)
                d.line([(W // 2, cy), (W // 2 + (r if start == 20 else -r if start == 140 else 0),
                                      cy + (r // 2 if start != 260 else -r))], fill=BASE, width=8)
        else:  # futbol topu / genel
            import math
            pts = [(W // 2 + 55 * math.cos(math.radians(a)), cy + 55 * math.sin(math.radians(a))) for a in range(-90, 270, 72)]
            d.polygon(pts, fill=BASE)
            for px, py in pts:
                d.line([(px, py), (W // 2 + (px - W // 2) * 2.7, cy + (py - cy) * 2.7)], fill=BASE, width=8)
    img.save(out, format="JPEG", **kalite.JPEG)
    return Path(out)
