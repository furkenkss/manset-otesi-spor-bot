"""Kendi çizdiğimiz bilgi Reels'i: sahne başına üst etiket, büyük veri, başlık ve satırlar (iki repoda aynı dosya).

Sığmayan metin ValueError verir: kesik kart yayınlanmaz. `logo` (PIL, saydam disk) verilirse etiketin sağına konur.
"""
from __future__ import annotations

from pathlib import Path

from PIL import ImageChops, ImageDraw

import data_reels as dr
import hf_kart

SCENE_SEC = 4.5
ROW_GAP = 16


def duration_of(content: dict, scene_sec: float = SCENE_SEC) -> float:
    return len(content["scenes"]) * scene_sec


def _paste(im, logo, x, y, a=1.0):
    mask = logo.getchannel("A") if logo.mode == "RGBA" else None
    if mask is not None and a < 1:
        mask = mask.point(lambda v: int(v * a))
    im.paste(logo, (int(x), int(y)), mask)


def _row(fit, row, row_h):
    """(etiket, değer[, (sol_logo, sağ_logo)]) satırı: değerin genişliği etikete ve logolara göre kalan yerdir."""
    lab, _sep, sub = row[0].partition("\n")  # ikinci satır (ör. yayın kanalı) etiketin altında küçük yazılır
    val = row[1]
    crests = tuple(row[2]) if len(row) > 2 and row[2] else (None, None)
    lf = fit(lab, 430, 42, 28, False, 1)
    used = sum(c.width + 14 for c in crests if c is not None)
    sf = fit(sub, 230, 28, 20, False, 1) if sub else None
    lab_w = max(dr._tw(lf[0], lf[1][0]), dr._tw(sf[0], sf[1][0]) if sf else 0)
    room = dr.CONTENT_W - 44 - 36 - 28 - int(lab_w) - used
    return lf, fit(val, room, 48, 24, True, 1), crests, sf


def _film(out_path, duration, count, base, scene, scene_sec, bright, audio_path) -> bool:
    """Aynı yerleşimi HyperFrames ile oynatır (yazı yeniden dizilmez). False: çizilemedi, Pillow sahnesi sürer."""
    try:
        images, pages = {}, []
        gap = 14
        width = (dr.CONTENT_W - gap * (count - 1)) / count
        for i in range(count):
            full, empty, rects = base.copy(), base.copy(), []
            scene(full, ImageDraw.Draw(full), i, 1.2, rects=rects)
            scene(empty, ImageDraw.Draw(empty), i, 1.2, rows=False, text=False)
            x = dr.SAFE_X + i * (width + gap)
            empty.paste(base.crop((int(x), 322, int(x + width) + 1, 333)), (int(x), 322))  # çubuk videoda dolar
            dr._rr(empty, x, 322, x + width, 332, 5, (51, 65, 85))
            images[f"b{i}.png"] = empty
            layers = []
            for j, (x0, y0, x1, y1, kind) in enumerate(rects):
                part = full.crop((x0, y0, x1, y1))
                if kind != "row":  # yazı zeminsiz hareket eder, yoksa büyürken kutunun kenarı görünür
                    diff = ImageChops.difference(part, empty.crop((x0, y0, x1, y1))).convert("L")
                    part = part.convert("RGBA")
                    part.putalpha(diff.point(lambda v: min(255, v * 6)))
                images[f"l{i}_{j}.png"] = part
                layers.append([f"l{i}_{j}.png", x0, y0, kind])
            pages.append({"bg": f"b{i}.png", "layers": layers, "bar": [x, width]})
        data = {"duration": round(duration, 2), "sec": scene_sec, "color": "rgb(%d,%d,%d)" % bright, "pages": pages}
        out = Path(out_path)
        silent = out.with_name("sahne_sessiz.mp4") if audio_path else out
        hf_kart.film("sahne.html", data, images, silent)
        if audio_path:
            hf_kart._mux(silent, audio_path, out, duration)
        print(f"Sahne videosu HyperFrames ile çizildi ({count} sahne).")
        return True
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, eski sahne videosu kullanılıyor: {exc}")
        return False


def render_reel(out_path, content, brand, duration, audio_path=None):
    brand = dr._check_brand(brand)
    accent = brand["accent"]
    bright = dr._lighten(accent, 0.42)
    base = dr._make_base(brand, content.get("note", ""), [(0.88, 0.17, 340, 0.55), (0.05, 0.85, 280, 0.25)])

    def fit(text, w, size, mn, bold, lines):
        f, ls, s = dr._fit_text(text, w, size, mn, bold, lines)
        if ls and ls[-1].endswith("…"):
            raise ValueError(f"Metin karta sığmadı: {text[:60]}")
        return f, ls, s

    count = len(content["scenes"])
    scene_sec = duration / count
    scenes = []
    for s in content["scenes"]:
        rows = s.get("rows") or []
        row_h = 116 if len(rows) <= 3 else 100 if len(rows) == 4 else 90
        logo = s.get("logo")
        scenes.append({
            "kicker": fit(s["kicker"], dr.CONTENT_W - (200 if logo is not None else 0), 52, 34, True, 1),
            "big": fit(s["big"], dr.CONTENT_W, 180 if len(rows) <= 3 else 140, 80, True, 1),
            "head": fit(s["head"], dr.CONTENT_W, 72 if len(rows) <= 3 else 60, 44, True, 3),
            "rows": [_row(fit, r, row_h) for r in rows],
            "row_h": row_h, "logo": logo})

    def progress(im, idx, frac):
        gap = 14
        w = (dr.CONTENT_W - gap * (count - 1)) / count
        for i in range(count):
            x = dr.SAFE_X + i * (w + gap)
            dr._rr(im, x, 322, x + w, 332, 5, (51, 65, 85))
            f = 1.0 if i < idx else frac if i == idx else 0.0
            if f > 0.02:
                dr._rr(im, x, 322, x + w * f, 332, 5, bright)

    def scene(im, d, idx, t, rects=None, rows=True, text=True):
        """rects verilirse her parçanın kutusu eklenir; text/rows=False o parçaları çizmeden yerleri hesaplar."""
        s = scenes[idx]
        progress(im, idx, min(1.0, t / scene_sec))
        kf, kl, ks = s["kicker"]
        bf, bl, bs = s["big"]
        hf, hl, hs = s["head"]
        row_h = s["row_h"]
        logo = s["logo"]
        top_h = max(ks * 1.9, logo.height if logo is not None else 0)
        rows_h = len(s["rows"]) * (row_h + ROW_GAP)
        total = top_h + 34 + bs * 1.2 + 24 + len(hl) * hs * 1.2 + 44 + rows_h
        if total > dr.CONTENT_BOTTOM - 370:
            raise ValueError(f"Sahne {idx + 1} karta sığmadı")
        y = 370 + (dr.CONTENT_BOTTOM - 370 - total) * 0.42
        ky = y + (top_h - ks * 1.9) / 2
        dr._rr(im, dr.SAFE_X, ky, dr.SAFE_X + dr._tw(kf, kl[0]) + 56, ky + ks * 1.9, 18, accent)
        d.text((dr.SAFE_X + 28, ky + ks * 0.95), kl[0], font=kf, fill=dr.WHITE if accent[1] < 90 else dr._on_color(accent),
               anchor="lm")
        if logo is not None:
            _paste(im, logo, dr.SAFE_X + dr.CONTENT_W - logo.width, y)
        y += top_h + 34
        left_x, right_x = dr.SAFE_X - 8, dr.SAFE_X + dr.CONTENT_W + 8
        a = dr._ease(dr._seg(t, 0.0, 0.3))
        if text:
            dr._text(d, (dr.SAFE_X, y + (1 - a) * 50), bl[0], bf, bright, a)
        if rects is not None:
            rects.append((left_x, int(y) - 8, right_x, int(y + bs * 1.2) + 12, "big"))
        y += bs * 1.2 + 24
        a = dr._ease(dr._seg(t, 0.08, 0.3))
        head_top = int(y) - 8
        for ln in hl:
            if text:
                dr._text(d, (dr.SAFE_X, y + (1 - a) * 40), ln, hf, dr.WHITE, a)
            y += hs * 1.2
        if rects is not None:
            rects.append((left_x, head_top, right_x, int(y) + 14, "head"))
        y += 44
        for i, (lab, val, crests, sub) in enumerate(s["rows"]):
            a = dr._ease(dr._seg(t, 0.15 + i * 0.08, 0.3))
            if rects is not None:
                top = int(y + i * (row_h + ROW_GAP))
                rects.append((dr.SAFE_X, top, dr.SAFE_X + dr.CONTENT_W, top + row_h + 1, "row"))
            if rows and a > 0.01:
                x0, y0 = dr.SAFE_X + (1 - a) * 80, y + i * (row_h + ROW_GAP)
                dr._rr(im, x0, y0, x0 + dr.CONTENT_W, y0 + row_h, 22, dr.CARD, a)
                dr._rr(im, x0, y0, x0 + 12, y0 + row_h, 6, accent, a)
                ly = y0 + row_h / 2 - (17 if sub else 0)
                d.text((x0 + 44, ly), lab[1][0], font=lab[0], fill=dr._mix(dr.CARD, dr.GREY, a), anchor="lm")
                if sub:
                    d.text((x0 + 44, y0 + row_h / 2 + 24), sub[1][0], font=sub[0], fill=dr._mix(dr.CARD, bright, a), anchor="lm")
                left, right = crests
                xr = x0 + dr.CONTENT_W - 30
                if right is not None:
                    _paste(im, right, xr - right.width, y0 + (row_h - right.height) / 2, a)
                    xr -= right.width + 14
                d.text((xr, y0 + row_h / 2), val[1][0], font=val[0], fill=dr._mix(dr.CARD, dr.WHITE, a), anchor="rm")
                if left is not None:
                    xr -= dr._tw(val[0], val[1][0]) + 14
                    _paste(im, left, xr - left.width, y0 + (row_h - left.height) / 2, a)

    settled = {}

    def frame(t):
        idx = min(count - 1, int(t / scene_sec))
        local = t - idx * scene_sec
        if local > 1.2:  # hareket bitti: sahne bir kez çizilir, yalnız ilerleme çubuğu akar
            if idx not in settled:
                im = base.copy()
                scene(im, ImageDraw.Draw(im), idx, 1.2)
                settled[idx] = im
            im = settled[idx].copy()
            progress(im, idx, min(1.0, local / scene_sec))
            return im
        im = base.copy()
        scene(im, ImageDraw.Draw(im), idx, local)
        return im

    if _film(out_path, duration, count, base, scene, scene_sec, bright, audio_path):
        return Path(out_path)
    n = int(round(duration * dr.FPS))
    return dr._encode((frame(i / dr.FPS) for i in range(n)), out_path, dr.FPS, duration, audio_path)
