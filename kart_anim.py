# -*- coding: utf-8 -*-
"""Liste kartlarının animasyonu (iki repoda aynı dosya; furkan 23.12.2026: "içerikleri animasyonlu getir").

Kartı çizen kod satırların kutularını JPEG'in yorum alanına yazar (comment); post_reels.py bu kutuları okuyup satırları
sırayla kaydırarak getirir. Kutusu olmayan kart (haber fotoğrafı vb.) eskisi gibi yavaş yakınlaştırmayla çıkar.
Yorum alanı dosyayla birlikte taşınır (kopyalansa da kaybolmaz); görsel yeniden kaydedilirse animasyon sessizce düşer.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

MARK = b"kartanim:"

T0 = 0.5            # ilk satırın gelişi
STAG = 0.28         # satırlar arası
STAG_TOTAL = 2.4    # kalabalık kartta bütün satırlar en geç bu kadar sürede başlar
SLIDE_IN = 0.45
MIN_SINGLE = 10.0   # tek sayfalık videonun en kısa süresi
MAX_TOTAL = 85.0    # Reels + takip kapanışı 90 sn'yi aşmasın


def comment(boxes: list) -> bytes:
    """img.save(..., comment=...) için: boxes = [(x0, y0, x1, y1)] kart pikseli, geliş sırasıyla."""
    return MARK + json.dumps([[int(v) for v in b] for b in boxes]).encode()


def boxes(path) -> list:
    try:
        with Image.open(path) as im:
            raw = im.info.get("comment") or b""
            w, h = im.size
        if not raw.startswith(MARK):
            return []
        out = [tuple(b) for b in json.loads(raw[len(MARK):])]
        return [b for b in out if 0 <= b[0] < b[2] <= w and 0 <= b[1] < b[3] <= h]
    except Exception:
        return []


def erase(card: Image.Image, rects: list) -> Image.Image:
    """Satırları siler: her satır iki yanındaki zemin pikselleri arasında yatay geçişle doldurulur."""
    out = card.copy()
    ramp = Image.linear_gradient("L").rotate(90)   # soldan sağa 0 -> 255
    for x0, y0, x1, y1 in rects:
        size = (x1 - x0, y1 - y0)
        left, right = (card.crop((x, y0, x + 1, y1)).resize(size, Image.Resampling.NEAREST)
                       for x in (max(0, x0 - 4), min(card.width - 1, x1 + 3)))
        out.paste(Image.composite(right, left, ramp.resize(size)), (x0, y0))
    return out


def _timing(n: int, pages: int) -> tuple[float, float]:
    """(satırlar arası süre, sayfanın toplam süresi)."""
    stag = min(STAG, STAG_TOTAL / max(1, n - 1))
    built = T0 + max(0, n - 1) * stag + SLIDE_IN if n else 0.0
    hold = min(6.0, max(3.5 if pages == 1 else 3.0, 0.4 * n)) if n else 5.0
    total = built + hold
    return stag, max(total, MIN_SINGLE) if pages == 1 else total


def plan(counts: list, fade: float, max_total: float = MAX_TOTAL) -> tuple[list, list, float]:
    """counts: sayfa başına satır sayısı. Dönen: (sayfa başlangıçları, satır aralıkları, toplam süre)."""
    timing = [_timing(n, len(counts)) for n in counts]
    secs = [s for _st, s in timing]
    if sum(secs) + fade > max_total:
        k = (max_total - fade) / sum(secs)
        secs = [s * k for s in secs]
    starts = [sum(secs[:i]) for i in range(len(secs))]
    return starts, [st for st, _s in timing], sum(secs) + (fade if len(secs) > 1 else 0.0)


def _ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def frames(pages: list, fps: int, fade: float, max_total: float = MAX_TOTAL):
    """pages: [(tam kare, satırsız kare, [kare pikselinde kutular])]. Dönen: (toplam süre, RGB kare üreteci)."""
    starts, stags, total = plan([len(p[2]) for p in pages], fade, max_total)

    def page_frame(i: int, t: float) -> Image.Image:
        full, empty, rects = pages[i]
        if not rects or t >= T0 + (len(rects) - 1) * stags[i] + SLIDE_IN:
            return full
        im = empty.copy()
        for j, (x0, y0, x1, y1) in enumerate(rects):
            a = (t - T0 - j * stags[i]) / SLIDE_IN
            if a <= 0:
                continue
            e = _ease(a)
            row = full.crop((x0, y0, x1, y1))
            im.paste(row, (x0 + int((1 - e) * 220), y0), Image.new("L", row.size, int(255 * e)))
        return im

    def gen():
        for k in range(int(round(total * fps))):
            t = k / fps
            i = max(n for n, s in enumerate(starts) if s <= t + 1e-9)
            im = page_frame(i, t - starts[i])
            if i and t - starts[i] < fade:  # önceki sayfadan yumuşak geçiş
                im = Image.blend(pages[i - 1][0], im, (t - starts[i]) / fade)
            yield im

    return total, gen()
