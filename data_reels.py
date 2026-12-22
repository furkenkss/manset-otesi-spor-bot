# -*- coding: utf-8 -*-
"""Dikey (1080x1920, 30 fps, H.264) Instagram Reels veri animasyonları.

Pillow ile kareler çizilir, ffmpeg'e ham RGB olarak borulanır. Dışarıya ağ
çağrısı yapmaz; yalnızca verilen veriyi çizer. numpy gerektirmez.

Genel fonksiyonlar (hepsi `brand: dict, duration, audio_path` ile biter ve
çıktı yolunu (Path) döndürür):

    render_line_chart_reel   : çizgi grafik (1-2 seri)
    render_ranking_reel      : geri sayım tarzı sıralama
    render_quake_map_reel    : Türkiye deprem haritası
    render_match_flow_reel    : maç akışı (skor + zaman çizelgesi)
    render_standings_reel    : puan durumu tablosu

brand = {"handle": "@manset.otesi", "label": "MANŞET ÖTESİ", "accent": (214, 31, 38)}
"""
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import takim_logo
from contrast import readable_on_dark

# ----------------------------------------------------------------------------
# Sabitler
# ----------------------------------------------------------------------------
W, H = 1080, 1920
FPS = 30
SAFE_X = 70                  # sol/sağ güvenli kenar boşluğu
CONTENT_W = W - 2 * SAFE_X   # 940
TITLE_Y = 322                # başlığın üst çizgisi (marka hapının altı)
CONTENT_BOTTOM = 1480        # önemli içerik bu çizgiyi geçmez
NOTE_Y = 1516                # kaynak notu
HANDLE_Y = 1560              # kullanıcı adı

BG_TOP = (7, 11, 22)
BG_BOT = (15, 23, 42)
WHITE = (255, 255, 255)
GREY = (148, 163, 184)
DIM = (100, 116, 139)
GREEN = (34, 197, 94)
RED = (239, 68, 68)
CARD = (20, 30, 52)
CARD_ALT = (16, 25, 44)
LINE = (30, 41, 59)
YELLOW = (250, 204, 21)
ORANGE = (249, 115, 22)
BLUE = (59, 130, 246)

_MODULE_DIR = Path(__file__).resolve().parent

# ----------------------------------------------------------------------------
# Küçük yardımcılar
# ----------------------------------------------------------------------------


def _clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def _ease(x):
    """ease-out-cubic"""
    x = _clamp01(x)
    return 1 - (1 - x) ** 3


def _bounce(x):
    """Hafif aşan (ease-out-back) büyüme; pop efektleri için."""
    x = _clamp01(x)
    c1 = 1.4
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _seg(t, start, dur):
    if dur <= 0:
        return 1.0 if t >= start else 0.0
    return _clamp01((t - start) / dur)


def _mix(c1, c2, a):
    """c1'den c2'ye a oranında karışım."""
    return (int(round(c1[0] + (c2[0] - c1[0]) * a)),
            int(round(c1[1] + (c2[1] - c1[1]) * a)),
            int(round(c1[2] + (c2[2] - c1[2]) * a)))


def _bg_at(y):
    return _mix(BG_TOP, BG_BOT, _clamp01(y / H))


def _lum(c):
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255.0


def _on_color(c):
    """Verilen zemin rengi üzerinde okunur metin rengi."""
    return _text_on(c)


def _tr_lower(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def _tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def _fmt_tr(x, dec=2, sign=False):
    """Türkçe sayı biçimi: ondalık virgül, binlik nokta (2.950,10)."""
    r = round(float(x), dec)
    neg = r < 0
    s = f"{abs(r):,.{dec}f}"
    s = s.replace(",", "\0").replace(".", ",").replace("\0", ".")
    if neg:
        return "-" + s
    if sign and r > 0:
        return "+" + s
    return s


def _to_float(v, what):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} sayı olmalı: {v!r}")
    if not math.isfinite(f):
        raise ValueError(f"{what} geçerli bir sayı değil: {v!r}")
    return f


def _rgb(c, fallback):
    try:
        t = tuple(int(max(0, min(255, v))) for v in c)
        if len(t) == 3:
            return t
    except (TypeError, ValueError):
        pass
    return fallback


def _check_duration(duration, minimum=4.0):
    try:
        ok = float(duration) >= minimum
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise ValueError(f"Süre en az {minimum:g} saniye olmalı.")
    return float(duration)


def _check_brand(brand):
    if not isinstance(brand, dict):
        raise ValueError("brand bir sözlük olmalı (handle, label, accent).")
    return {
        "handle": str(brand.get("handle", "") or ""),
        "label": str(brand.get("label", "") or ""),
        "accent": _rgb(brand.get("accent"), (214, 31, 38)),
    }


# ----------------------------------------------------------------------------
# Yazı tipleri ve metin sığdırma
# ----------------------------------------------------------------------------
_FONT_PATHS = {
    True: ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    False: ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
}
_FONT_CACHE = {}


def _font(size, bold=True):
    size = int(max(8, round(size)))
    key = (size, bool(bold))
    f = _FONT_CACHE.get(key)
    if f is None:
        for p in _FONT_PATHS[bool(bold)]:
            if os.path.exists(p):
                try:
                    f = ImageFont.truetype(p, size)
                    break
                except OSError:
                    f = None
        if f is None:
            try:
                f = ImageFont.load_default(size)
            except TypeError:
                f = ImageFont.load_default()
        _FONT_CACHE[key] = f
    return f


def _tw(font, s):
    return font.getlength(s)


def _ellipsize(s, font, max_w):
    """Sığmıyorsa sondan keser ve "…" ekler (son çare)."""
    if _tw(font, s) <= max_w:
        return s
    s = s.rstrip()
    while s and _tw(font, s + "…") > max_w:
        s = s[:-1]
    return (s.rstrip() + "…") if s else "…"


def _wrap(text, font, max_w):
    """Kelime bazlı satır kaydırma; tek kelime sığmazsa karakterden böler."""
    lines, cur = [], ""
    for w in text.split():
        while _tw(font, w) > max_w and len(w) > 1:
            k = len(w)
            while k > 1 and _tw(font, w[:k]) > max_w:
                k -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:k])
            w = w[k:]
        t = (cur + " " + w) if cur else w
        if _tw(font, t) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def _fit_text(text, max_w, size, min_size, bold=True, max_lines=1, step=2):
    """Metni önce küçülterek, sonra kaydırarak sığdırır.

    Dönüş: (font, satırlar, boyut). Son çare olarak son satırı "…" ile keser.
    """
    text = " ".join(str(text if text is not None else "").split())
    words = text.split()
    s = int(size)
    while s >= min_size:
        f = _font(s, bold)
        if all(_tw(f, w) <= max_w for w in words):
            lines = _wrap(text, f, max_w)
            if len(lines) <= max_lines:
                return f, lines, s
        s -= step
    f = _font(min_size, bold)
    lines = _wrap(text, f, max_w)
    if len(lines) > max_lines:
        rest = " ".join(lines[max_lines - 1:])
        lines = lines[:max_lines - 1] + [_force_ellipsis(rest, f, max_w)]
    return f, lines, min_size


def _force_ellipsis(s, font, max_w):
    """Metin zaten sığmıyor kabul edilir; mutlaka "…" ile biter."""
    s = s.rstrip()
    while s and _tw(font, s + "…") > max_w:
        s = s[:-1]
    return s.rstrip() + "…"


def _text(d, xy, s, font, fill, a=1.0, anchor="la"):
    """Metin çizer; a<1 ise zemine doğru solar."""
    if a <= 0.01 or not s:
        return
    if a < 1:
        fill = _mix(_bg_at(xy[1]), fill, a)
    d.text(xy, s, font=font, fill=fill, anchor=anchor)


# ----------------------------------------------------------------------------
# Kenar yumuşatmalı şekil maskeleri (önbellekli)
# ----------------------------------------------------------------------------
_MASKS = {}


def _cache_put(key, m):
    if len(_MASKS) > 3000:
        _MASKS.clear()
    _MASKS[key] = m
    return m


def _rr_mask(w, h, r):
    w, h = max(1, int(w)), max(1, int(h))
    r = max(0, min(int(r), w // 2, h // 2))
    key = ("rr", w, h, r)
    m = _MASKS.get(key)
    if m is None:
        s = 3
        big = Image.new("L", (w * s, h * s), 0)
        ImageDraw.Draw(big).rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=r * s, fill=255)
        m = _cache_put(key, big.resize((w, h), Image.LANCZOS))
    return m


def _rr_outline_mask(w, h, r, ow):
    w, h = max(2, int(w)), max(2, int(h))
    r = max(0, min(int(r), w // 2, h // 2))
    key = ("rro", w, h, r, ow)
    m = _MASKS.get(key)
    if m is None:
        s = 3
        big = Image.new("L", (w * s, h * s), 0)
        bd = ImageDraw.Draw(big)
        bd.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=r * s, fill=255)
        bd.rounded_rectangle([ow * s, ow * s, (w - ow) * s - 1, (h - ow) * s - 1],
                             radius=max(0, r - ow) * s, fill=0)
        m = _cache_put(key, big.resize((w, h), Image.LANCZOS))
    return m


def _disc_mask(r):
    rq = max(1, int(round(r * 2))) / 2.0
    key = ("disc", rq)
    m = _MASKS.get(key)
    if m is None:
        R = int(math.ceil(rq)) + 1
        size, s = 2 * R, 4
        big = Image.new("L", (size * s, size * s), 0)
        ImageDraw.Draw(big).ellipse([(R - rq) * s, (R - rq) * s, (R + rq) * s - 1, (R + rq) * s - 1], fill=255)
        m = _cache_put(key, big.resize((size, size), Image.LANCZOS))
    return m


def _ring_mask(r, width, alpha=1.0):
    rq = max(2, int(round(r)))
    key = ("ring", rq, width, int(alpha * 20))
    m = _MASKS.get(key)
    if m is None:
        R = rq + width + 2
        size, s = 2 * R, 4
        big = Image.new("L", (size * s, size * s), 0)
        bd = ImageDraw.Draw(big)
        bd.ellipse([(R - rq) * s, (R - rq) * s, (R + rq) * s - 1, (R + rq) * s - 1], fill=255)
        ri = max(0, rq - width)
        bd.ellipse([(R - ri) * s, (R - ri) * s, (R + ri) * s - 1, (R + ri) * s - 1], fill=0)
        m = big.resize((size, size), Image.LANCZOS)
        if alpha < 1:
            m = m.point([int(i * alpha) for i in range(256)])
        m = _cache_put(key, m)
    return m


def _glow_mask(r):
    """Yumuşak dairesel ışıma (r = yaklaşık yarıçap)."""
    rq = max(8, int(round(r / 2.0)) * 2)
    key = ("glow", rq)
    m = _MASKS.get(key)
    if m is None:
        size = rq * 2
        im = Image.new("L", (size, size), 0)
        inset = size * 0.30
        ImageDraw.Draw(im).ellipse([inset, inset, size - inset, size - inset], fill=255)
        m = _cache_put(key, im.filter(ImageFilter.GaussianBlur(size * 0.13)))
    return m


def _glow_rect_mask(w, h, blur):
    """Dikdörtgen çevresinde yumuşak ışıma; çeyrek çözünürlükte bulanıklaştırılır."""
    key = ("glowr", int(w), int(h), blur)
    m = _MASKS.get(key)
    if m is None:
        pad = blur * 3
        cw, ch = int(w + 2 * pad), int(h + 2 * pad)
        q = 4
        small = Image.new("L", (max(1, cw // q), max(1, ch // q)), 0)
        ImageDraw.Draw(small).rounded_rectangle(
            [pad // q, pad // q, (pad + w) // q, (pad + h) // q], radius=16 // q + 2, fill=255)
        small = small.filter(ImageFilter.GaussianBlur(blur / q))
        m = _cache_put(key, small.resize((cw, ch), Image.BICUBIC))
    return m


def _paste(im, color, mask, x, y, a=1.0):
    if a <= 0.005:
        return
    if a < 1:
        mask = mask.point([int(i * a) for i in range(256)])
    x, y = int(round(x)), int(round(y))
    im.paste(color, (x, y, x + mask.width, y + mask.height), mask)


def _paste_c(im, color, mask, cx, cy, a=1.0):
    _paste(im, color, mask, cx - mask.width / 2.0, cy - mask.height / 2.0, a)


def _rr(im, x0, y0, x1, y1, r, color, a=1.0):
    w, h = int(round(x1 - x0)), int(round(y1 - y0))
    if w < 2 or h < 2:
        return
    _paste(im, color, _rr_mask(w, h, r), x0, y0, a)


def _rr_outline(im, x0, y0, x1, y1, r, color, ow=3, a=1.0):
    w, h = int(round(x1 - x0)), int(round(y1 - y0))
    if w < 2 * ow + 2 or h < 2 * ow + 2:
        return
    _paste(im, color, _rr_outline_mask(w, h, r, ow), x0, y0, a)


def _disc(im, cx, cy, r, color, a=1.0):
    _paste_c(im, color, _disc_mask(r), cx, cy, a)


# ----------------------------------------------------------------------------
# Arka plan ve ortak çerçeve
# ----------------------------------------------------------------------------


def _make_base(brand, source_note, glows):
    """Gradyan arka plan + bulanık vurgu ışıması (çeyrek çözünürlükte, bir kez)
    + marka hapı, kullanıcı adı ve kaynak notu."""
    accent = brand["accent"]
    col = Image.new("RGB", (1, H))
    for y in range(H):
        col.putpixel((0, y), _bg_at(y))
    bg = col.resize((W, H), Image.NEAREST)

    glow = Image.new("RGB", (W // 4, H // 4), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for fx, fy, rad, strength in glows:
        c = tuple(int(v * strength * 0.7) for v in accent)
        cx, cy, r = fx * W / 4, fy * H / 4, rad / 4
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    glow = glow.filter(ImageFilter.GaussianBlur(26)).resize((W, H), Image.BICUBIC)
    bg = ImageChops.add(bg, glow)

    d = ImageDraw.Draw(bg)
    # Marka hapı
    label = brand["label"]
    if label:
        f = _font(28, True)
        pw = int(_tw(f, label) + 52)
        _rr(bg, SAFE_X, 240, SAFE_X + pw, 294, 27, accent)
        d.text((SAFE_X + 26, 267), label, font=f, fill=_on_color(accent), anchor="lm")
    # Kullanıcı adı
    if brand["handle"]:
        _disc(bg, SAFE_X + 9, HANDLE_Y, 8, accent)
        hf = _font(34, True)
        d.text((SAFE_X + 30, HANDLE_Y), _ellipsize(brand["handle"], hf, CONTENT_W - 30),
               font=hf, fill=(226, 232, 240), anchor="lm")
    # Kaynak notu
    if source_note:
        nf, nl, _ = _fit_text(source_note, CONTENT_W, 24, 16, False, 1)
        d.text((SAFE_X, NOTE_Y), nl[0], font=nf, fill=GREY, anchor="lm")
    return bg


# ----------------------------------------------------------------------------
# ffmpeg
# ----------------------------------------------------------------------------


def _encode(frames_iter, out_path, fps, duration, audio_path=None):
    """Pillow karelerini ffmpeg'e borular; hata olursa RuntimeError (stderr ile)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    if audio_path:
        cmd += ["-i", str(audio_path), "-map", "0:v", "-map", "1:a",
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-t", f"{duration:.3f}"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out_path)]
    errf = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errf)
    except FileNotFoundError:
        errf.close()
        raise RuntimeError("ffmpeg bulunamadı; sistemde kurulu olmalı.")
    broken = False
    try:
        for im in frames_iter:
            if im.size != (W, H) or im.mode != "RGB":
                raise RuntimeError("Kare 1080x1920 RGB olmalı.")
            try:
                proc.stdin.write(im.tobytes())
            except (BrokenPipeError, OSError):
                broken = True
                break
    except BaseException:
        proc.kill()
        proc.wait()
        errf.close()
        raise
    try:
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    rc = proc.wait()
    errf.seek(0)
    err = errf.read().decode("utf-8", "replace").strip()
    errf.close()
    if rc != 0 or broken:
        raise RuntimeError(f"ffmpeg başarısız (kod {rc}): {err[-1500:]}")
    return out_path


def _run(out_path, duration, base, intro, intro_end, dyn, final_t, brand, audio_path):
    """Sahne çalıştırıcı.

    intro(im, d, t): t < intro_end iken her karede çizilir; sonra önceden
    çizilmiş "yerleşmiş" görüntü kullanılır. dyn(im, d, t): her karede.
    final_t verilirse o andan sonra tüm kare önceden hesaplanmış son görüntüdür.
    """
    accent = brand["accent"]
    settled = base.copy()
    if intro is not None:
        intro(settled, ImageDraw.Draw(settled), 1e9)
    final_img = None
    if final_t is not None:
        final_img = settled.copy()
        dyn(final_img, ImageDraw.Draw(final_img), 1e9)
    n = int(round(duration * FPS))

    def gen():
        for i in range(n):
            t = i / FPS
            if final_img is not None and t >= final_t:
                im = final_img.copy()
                d = ImageDraw.Draw(im)
            else:
                if intro is not None and t < intro_end:
                    im = base.copy()
                    d = ImageDraw.Draw(im)
                    intro(im, d, t)
                else:
                    im = settled.copy()
                    d = ImageDraw.Draw(im)
                dyn(im, d, t)
            wbar = int(W * min(1.0, (t + 1.0 / FPS) / duration))
            if wbar > 0:
                d.rectangle([0, 1910, wbar - 1, 1919], fill=accent)
            yield im

    return _encode(gen(), out_path, FPS, duration, audio_path)


def _draw_title(im, d, t, title_lines, tfont, tsize, subtitle_lines, sfont, ssize, y0=TITLE_Y):
    """Başlık + alt başlık (yukarı kayarak belirir). Alt başlık bitiş y'sini döndürür."""
    lh = int(tsize * 1.2)
    a = _ease(_seg(t, 0.05, 0.6))
    off = (1 - a) * 26
    y = y0
    for ln in title_lines:
        _text(d, (SAFE_X, y + off), ln, tfont, WHITE, a)
        y += lh
    ys = y + 6
    a2 = _ease(_seg(t, 0.2, 0.6))
    off2 = (1 - a2) * 20
    slh = int(ssize * 1.25)
    for ln in subtitle_lines:
        _text(d, (SAFE_X, ys + off2), ln, sfont, GREY, a2)
        ys += slh
    return ys


def _title_metrics(title, subtitle, tsize=66, tmin=44, tlines=2, ssize=34, smin=24, slines=2, y0=TITLE_Y):
    tf, tl, ts = _fit_text(title, CONTENT_W, tsize, tmin, True, tlines)
    if subtitle:
        sf, sl, ss = _fit_text(subtitle, CONTENT_W, ssize, smin, False, slines)
    else:
        sf, sl, ss = _font(ssize, False), [], ssize
    end = y0 + int(ts * 1.2) * len(tl) + 6 + int(ss * 1.25) * len(sl)
    return tf, tl, ts, sf, sl, ss, end


# ----------------------------------------------------------------------------
# 1) Çizgi grafik
# ----------------------------------------------------------------------------


def _nice_ticks(lo, hi, target=4):
    span = hi - lo
    if span <= 0:
        span = abs(hi) * 0.02 or 1.0
        lo, hi = lo - span / 2, hi + span / 2
    lo -= span * 0.06
    hi += span * 0.06
    raw = (hi - lo) / target
    mag = 10 ** math.floor(math.log10(raw))
    step = mag * 10
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw * 0.999:
            step = m * mag
            break
    t0 = math.floor(lo / step + 1e-9) * step
    t1 = math.ceil(hi / step - 1e-9) * step
    n = int(round((t1 - t0) / step))
    return [t0 + i * step for i in range(n + 1)], step


def _step_decimals(step):
    for dec in range(0, 6):
        if abs(step * 10 ** dec - round(step * 10 ** dec)) < 1e-6:
            return dec
    return 4


def _prep_series(series, accent):
    if not isinstance(series, (list, tuple)) or not (1 <= len(series) <= 2):
        raise ValueError("Grafik için 1 veya 2 seri gerekli.")
    out = []
    defaults = [accent, (56, 189, 248)]
    for i, s in enumerate(series):
        if not isinstance(s, dict):
            raise ValueError("Seri bir sözlük olmalı (label, points, color).")
        pts = s.get("points")
        if not isinstance(pts, (list, tuple)) or len(pts) < 2:
            raise ValueError("Grafik için seride en az 2 veri noktası gerekli.")
        clean = []
        for p in pts:
            try:
                lab, val = p[0], p[1]
            except (TypeError, IndexError, KeyError):
                raise ValueError("Her nokta (etiket, değer) çifti olmalı.")
            clean.append((str(lab), _to_float(val, "Grafik değeri")))
        out.append({"label": str(s.get("label", "") or f"Seri {i + 1}"),
                    "points": clean,
                    "color": _rgb(s.get("color"), defaults[i])})
    return out


def render_line_chart_reel(out_path, title, subtitle, series, source_note, brand,
                           value_fmt=None, duration=12.0, audio_path=None):
    """Çizgi grafik: çizgi soldan sağa çizilir, canlı sayaç ve değişim rozeti."""
    brand = _check_brand(brand)
    duration = _check_duration(duration)
    ser = _prep_series(series, brand["accent"])
    two = len(ser) == 2
    accent = brand["accent"]

    base = _make_base(brand, source_note, [(0.85, 0.16, 330, 0.55), (0.08, 0.82, 280, 0.2)])
    tf, tl, ts, sf, sl, ss, tend = _title_metrics(title, subtitle)

    vals = [v for s in ser for _, v in s["points"]]
    lo, hi = min(vals), max(vals)
    ticks, step = _nice_ticks(lo, hi)
    tdec = _step_decimals(step)
    if len(ticks) > 7:  # çok sık ise seyrelt
        ticks = ticks[::2]
    t0, t1 = ticks[0], ticks[-1]

    big_only = max(abs(v) for v in vals) >= 100000

    def fmt(v):
        if value_fmt is not None:
            try:
                return str(value_fmt(v))
            except Exception:
                pass
        return _fmt_tr(v, 0 if big_only else 2)

    def tick_fmt(v):
        if value_fmt is not None:
            try:
                return str(value_fmt(v))
            except Exception:
                pass
        return _fmt_tr(v, tdec)

    lab_f = _font(24, False)
    lw = max(_tw(lab_f, tick_fmt(v)) for v in ticks)
    px0 = int(min(SAFE_X + lw + 22, 330))
    px1 = W - SAFE_X
    py0, py1 = 830, 1330
    m = 20
    ox, oy = px0 - m, py0 - m
    LW, LH = px1 - px0 + 2 * m, py1 - py0 + 2 * m

    def ymap(v):
        return py1 - (v - t0) / (t1 - t0) * (py1 - py0)

    # Seri katmanları (bir kez): kenar yumuşatmalı çizgi + degrade alan maskesi
    grad = Image.linear_gradient("L").transpose(Image.FLIP_TOP_BOTTOM).resize((LW, LH)).point(
        lambda v: int(v * 0.42))
    layers = []
    for s in ser:
        n = len(s["points"])
        xs = [px0 + i / (n - 1) * (px1 - px0) - ox for i in range(n)]
        ys = [ymap(v) - oy for _, v in s["points"]]
        big = Image.new("L", (LW * 3, LH * 3), 0)
        bd = ImageDraw.Draw(big)
        pts3 = [(x * 3, y * 3) for x, y in zip(xs, ys)]
        bd.line(pts3, fill=255, width=21, joint="curve")
        for (x, y) in (pts3[0], pts3[-1]):
            bd.ellipse([x - 10, y - 10, x + 10, y + 10], fill=255)
        line_mask = big.resize((LW, LH), Image.LANCZOS)
        poly = Image.new("L", (LW, LH), 0)
        ImageDraw.Draw(poly).polygon(list(zip(xs, ys)) + [(xs[-1], py1 - oy), (xs[0], py1 - oy)], fill=255)
        area = ImageChops.multiply(poly, grad)
        layers.append({"xs": xs, "ys": ys, "line": line_mask, "area": area, "n": n})

    # Rozet / değişim
    changes = []
    for s in ser:
        first, last = s["points"][0][1], s["points"][-1][1]
        if first == 0:
            changes.append(None)
            continue
        pct = (last - first) / abs(first) * 100.0
        up = pct >= 0
        changes.append((("▲ " if up else "▼ ") + "%" + _fmt_tr(abs(pct), 2), GREEN if up else RED, first))
    bf = _font(34, True)

    # Sayaç yerleşimi
    cy0 = max(tend + 18, 584)
    cols = []
    if not two:
        badge_w = (_tw(bf, changes[0][0]) + 40) if changes[0] else 0
        avail = CONTENT_W - badge_w - 24
        cols.append((SAFE_X, avail, 112, 52))
    else:
        cols.append((SAFE_X, 450, 76, 40))
        cols.append((SAFE_X + 490, 450, 76, 40))
    counter_fonts = []
    for si, (cx, cw, csz, cmin) in enumerate(cols):
        sample = [fmt(v) for _, v in ser[si]["points"]]
        sz = csz
        while sz > cmin and max(_tw(_font(sz, True), s_) for s_ in sample) > cw:
            sz -= 2
        counter_fonts.append((_font(sz, True), sz))

    t_start = 0.7
    t_len = 0.65 * duration
    t_end = t_start + t_len
    t_badge = t_end + 0.15
    final_t = t_badge + 0.6

    def intro(im, d, t):
        _draw_title(im, d, t, tl, tf, ts, sl, sf, ss)
        # Izgara + y ekseni etiketleri
        ga = _ease(_seg(t, 0.3, 0.6))
        gcol = _mix(_bg_at(1000), LINE, ga)
        for tv in ticks:
            y = int(round(ymap(tv)))
            d.line([(px0, y), (px1, y)], fill=gcol, width=1)
            _text(d, (px0 - 14, y), tick_fmt(tv), lab_f, GREY, ga, anchor="rm")
        # x etiketleri: ilk, orta, son
        pl = ser[0]["points"]
        n = len(pl)
        xl = _font(24, False)
        _text(d, (px0, py1 + 18), pl[0][0], xl, GREY, ga, anchor="la")
        _text(d, (px1, py1 + 18), pl[-1][0], xl, GREY, ga, anchor="ra")
        if n >= 3:
            _text(d, ((px0 + px1) // 2, py1 + 18), pl[n // 2][0], xl, GREY, ga, anchor="ma")
        # Seri etiketleri (lejant)
        for si, s in enumerate(ser):
            cx = cols[si][0]
            _disc(im, cx + 9, cy0 + 16, 9, s["color"], ga)
            lf, ll, _ = _fit_text(s["label"], cols[si][1] - 30, 32, 20, True, 1)
            _text(d, (cx + 28, cy0 + 16), ll[0], lf, WHITE, ga, anchor="lm")

    def dyn(im, d, t):
        p_lin = _seg(t, t_start, t_len)
        p = 0.35 * _ease(p_lin) + 0.65 * p_lin
        for si, s in enumerate(ser):
            L = layers[si]
            n = L["n"]
            f = p * (n - 1)
            i = min(int(f), n - 2)
            fr = f - i
            vs = s["points"]
            v = vs[i][1] + (vs[i + 1][1] - vs[i][1]) * fr
            hx = L["xs"][i] + (L["xs"][i + 1] - L["xs"][i]) * fr
            hy = L["ys"][i] + (L["ys"][i + 1] - L["ys"][i]) * fr
            if p > 0.002:
                cw = max(1, min(LW, int(hx) + 1))
                im.paste(s["color"], (ox, oy, ox + cw, oy + LH), L["area"].crop((0, 0, cw, LH)))
                im.paste(s["color"], (ox, oy, ox + cw, oy + LH), L["line"].crop((0, 0, cw, LH)))
                _paste_c(im, s["color"], _glow_mask(56), hx + ox, hy + oy, 0.75)
                _disc(im, hx + ox, hy + oy, 13, s["color"])
                _disc(im, hx + ox, hy + oy, 6.5, WHITE)
            # Sayaç
            cx, cw_, _, _ = cols[si]
            cf, csz = counter_fonts[si]
            base_y = cy0 + 40 + int(csz * 0.78)
            d.text((cx, base_y), fmt(v if p > 0 else vs[0][1]), font=cf, fill=WHITE, anchor="ls")
            # Değişim rozeti
            ch = changes[si]
            ba = _ease(_seg(t, t_badge, 0.5))
            if ch and ba > 0:
                txt, col, first = ch
                bw = int(_tw(bf, txt) + 40)
                bh = 56
                if not two:
                    bx1 = W - SAFE_X
                    by = base_y - int(csz * 0.40) - bh // 2 + (1 - ba) * 14
                    bx0 = bx1 - bw
                else:
                    bx0 = cx
                    by = base_y + 16 + (1 - ba) * 14
                _rr(im, bx0, by, bx0 + bw, by + bh, 14, col, ba)
                _text(d, (bx0 + bw / 2, by + bh / 2 + 1), txt, bf, _on_color(col), ba, anchor="mm")
                if not two:
                    _text(d, (cx, base_y + 16 + (1 - ba) * 10), "Başlangıç: " + fmt(first),
                          _font(28, False), GREY, ba, anchor="la")

    return _run(out_path, duration, base, intro, 1.3, dyn, final_t, brand, audio_path)


# ----------------------------------------------------------------------------
# 2) Sıralama (geri sayım)
# ----------------------------------------------------------------------------
_NUM_RE = re.compile(r"\d[\d.,]*")


def _parse_tr_number(tok):
    tok = tok.rstrip(".,")
    if "," in tok:
        dec = len(tok.rsplit(",", 1)[1])
        return float(tok.replace(".", "").replace(",", ".")), dec
    if "." in tok:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", tok):
            return float(tok.replace(".", "")), 0
        return float(tok), len(tok.rsplit(".", 1)[1])
    return float(tok), 0


def _tick_text(value_text, p):
    """value_text içindeki ilk sayıyı 0'dan hedefe doğru saydırır."""
    if p >= 1:
        return value_text
    mt = _NUM_RE.search(value_text)
    if not mt:
        return value_text if p > 0.6 else ""
    tok = mt.group(0)
    try:
        v, dec = _parse_tr_number(tok)
    except ValueError:
        return value_text if p > 0.6 else ""
    return value_text[:mt.start()] + _fmt_tr(v * p, dec) + value_text[mt.start() + len(tok.rstrip(".,")):]


def render_ranking_reel(out_path, title, subtitle, items, source_note, brand,
                        duration=13.0, audio_path=None):
    """Geri sayım sıralaması: son sıradan #1'e doğru satırlar kayarak gelir."""
    brand = _check_brand(brand)
    duration = _check_duration(duration, 6.0)
    if not isinstance(items, (list, tuple)) or not (3 <= len(items) <= 10):
        raise ValueError("Sıralama için 3 ile 10 arasında öğe gerekli.")
    accent = brand["accent"]
    rows = []
    for it in items:
        if not isinstance(it, dict) or not str(it.get("label", "")).strip():
            raise ValueError("Her öğede 'label' bulunmalı.")
        val = _to_float(it.get("value"), "Sıralama değeri")
        if val < 0:
            raise ValueError("Sıralama değeri negatif olamaz.")
        vt = it.get("value_text")
        if vt is None or str(vt).strip() == "":
            vt = _fmt_tr(val, 0 if abs(val - round(val)) < 1e-9 else 2)
        rows.append({"label": str(it["label"]).strip(), "value": val, "vt": str(vt),
                     "note": str(it.get("note") or "").strip(),
                     "color": _rgb(it.get("color"), None) if it.get("color") else None})
    n = len(rows)
    maxv = max(r["value"] for r in rows) or 1.0

    base = _make_base(brand, source_note, [(0.9, 0.2, 340, 0.5), (0.05, 0.75, 300, 0.25)])
    tf, tl, ts, sf, sl, ss, tend = _title_metrics(title, subtitle, 64, 44)

    top = tend + 26
    avail = CONTENT_BOTTOM - top
    row_h = int(min(avail / n, 132))
    top += int(min((avail - n * row_h) * 0.4, 80))
    gap = 10 if row_h > 80 else 8
    ch = row_h - gap                              # kart yüksekliği
    D = int(min(ch - 18, 72))                      # rank dairesi
    text_x = SAFE_X + 14 + D + 20
    text_w = W - SAFE_X - 16 - text_x
    lsz = int(min(36, ch * 0.37))
    vsz = int(min(34, ch * 0.34))
    vf = _font(vsz, True)
    vt_w = max(_tw(vf, r["vt"]) for r in rows)
    bar_max = int(text_w - vt_w - 20)
    bar_h = int(max(14, min(30, ch * 0.26)))
    label_h = int(lsz * 1.2)
    content_h = label_h + 8 + bar_h
    cy_off = (ch - content_h) // 2

    # Zaman çizelgesi: geri sayım
    T0 = 0.9
    step = min(1.3, (duration - 5.6) / max(1, n - 1))
    starts = {}
    for k in range(n):               # k=0: son sıra
        idx = n - 1 - k
        starts[idx] = T0 + k * step + (0.4 if idx == 0 else 0.0)
    grow = {i: (1.6 if i == 0 else 1.0) for i in range(n)}
    final_t = max(starts[i] + grow[i] + 0.3 for i in range(n)) + 0.1

    # Satır ön hesapları
    prepared = []
    for i, r in enumerate(rows):
        lf, ll, _ = _fit_text(r["label"], text_w, lsz, 18, True, 1)
        label = ll[0]
        nf = None
        note = ""
        if r["note"]:
            room = text_w - _tw(lf, label) - 16
            for s_ in range(int(lsz * 0.72), 17, -2):
                f_ = _font(s_, False)
                if _tw(f_, r["note"]) <= room:
                    nf, note = f_, r["note"]
                    break
            if nf is None and room >= 110:
                nf = _font(18, False)
                note = _force_ellipsis(r["note"], nf, room)
        prepared.append((lf, label, nf, note))

    def row_color(i, r):
        if r["color"]:
            return r["color"]
        return accent if i == 0 else _mix(LINE, accent, 0.8)

    def intro(im, d, t):
        _draw_title(im, d, t, tl, tf, ts, sl, sf, ss)

    num_f = _font(int(D * 0.5), True)

    def dyn(im, d, t):
        for i in range(n):
            y = top + i * row_h
            st = starts[i]
            if t < st:  # yer tutucu
                _rr_outline(im, SAFE_X + 14, y + (ch - D) // 2, SAFE_X + 14 + D, y + (ch - D) // 2 + D,
                            D // 2, LINE, 3)
                d.text((SAFE_X + 14 + D / 2, y + ch / 2), str(i + 1), font=num_f, fill=(51, 65, 85), anchor="mm")
        for i in range(n - 1, -1, -1):
            st = starts[i]
            if t < st:
                continue
            r = rows[i]
            lf, label, nf, note = prepared[i]
            e = _ease(_seg(t, st, 0.5))
            dx = -(1 - e) * 360
            y = top + i * row_h
            x0, x1 = SAFE_X + dx, W - SAFE_X + dx
            first = i == 0
            col = row_color(i, r)
            if first:
                gm = _glow_rect_mask(x1 - x0, ch, 22)
                _paste(im, accent, gm, x0 - 66, y - 66, 0.5 * e)
                _rr(im, x0, y, x1, y + ch, 22, _mix(CARD, accent, 0.24), e)
                _rr_outline(im, x0, y, x1, y + ch, 22, accent, 3, e)
            else:
                _rr(im, x0, y, x1, y + ch, 20, CARD, e)
            # rank dairesi
            ccx, ccy = x0 + 14 + D / 2, y + ch / 2
            _disc(im, ccx, ccy, D / 2, accent if first else (51, 65, 85), e)
            _text(d, (ccx, ccy + 1), str(i + 1), num_f, WHITE, e, anchor="mm")
            # etiket + not
            tx = x0 + 14 + D + 20
            ly = y + cy_off
            _text(d, (tx, ly), label, lf, WHITE, e, anchor="la")
            if note:
                _text(d, (tx + _tw(lf, label) + 16, ly + int(lsz * 0.18)), note, nf, GREY, e, anchor="la")
            # çubuk
            by = ly + label_h + 8
            _rr(im, tx, by, tx + bar_max, by + bar_h, bar_h // 2, LINE, e)
            gp = _ease(_seg(t, st + 0.2, grow[i]))
            frac = r["value"] / maxv
            bw = bar_max * frac * gp
            if gp > 0.01 and frac > 0:
                bw = max(bar_h, bw)
                _rr(im, tx, by, tx + bw, by + bar_h, bar_h // 2, col, e)
                if first:
                    _rr(im, tx, by, tx + bw, by + max(2, bar_h // 3), bar_h // 3,
                        _mix(col, WHITE, 0.35), 0.5 * e)
            vtxt = _tick_text(r["vt"], gp)
            vx = tx + (max(bar_h, bar_max * frac * gp) if gp > 0.01 else 0) + 14
            _text(d, (vx, by + bar_h / 2 + 1), vtxt, vf, WHITE, e, anchor="lm")

    return _run(out_path, duration, base, intro, 1.0, dyn, final_t, brand, audio_path)


# ----------------------------------------------------------------------------
# 3) Deprem haritası
# ----------------------------------------------------------------------------
_CITIES = [("İstanbul", 41.01, 28.98, "r"), ("Ankara", 39.93, 32.86, "r"), ("İzmir", 38.42, 27.14, "r"),
           ("Antalya", 36.89, 30.71, "r"), ("Adana", 37.00, 35.32, "l"), ("Erzurum", 39.90, 41.27, "r"),
           ("Van", 38.50, 43.38, "r"), ("Samsun", 41.29, 36.33, "r"), ("Diyarbakır", 37.91, 40.22, "r"),
           ("Kahramanmaraş", 37.58, 36.94, "l")]
_MAP_CACHE = {}


def _load_map(map_json):
    p = Path(map_json)
    cands = [p] if p.is_absolute() else [Path.cwd() / p, _MODULE_DIR / p]
    for c in cands:
        if c.exists():
            key = str(c)
            if key not in _MAP_CACHE:
                with open(c, "r", encoding="utf-8") as fh:
                    _MAP_CACHE[key] = json.load(fh)
            return _MAP_CACHE[key]
    return None


def _quake_color(m):
    return YELLOW if m < 4 else ORANGE if m < 5 else RED


def _time_key(s):
    mt = re.search(r"(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})", str(s or ""))
    if not mt:
        return None
    day, mon, hh, mm = (int(x) for x in mt.groups())
    return [mon, day, hh, mm]


def _prep_quakes(quakes):
    if not isinstance(quakes, (list, tuple)) or len(quakes) == 0:
        raise ValueError("Deprem haritası için en az bir deprem verisi gerekli.")
    out = []
    for q in quakes:
        if not isinstance(q, dict):
            raise ValueError("Her deprem bir sözlük olmalı.")
        lat = _to_float(q.get("lat"), "Enlem")
        lon = _to_float(q.get("lon"), "Boylam")
        mag = _to_float(q.get("mag"), "Büyüklük")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Enlem/boylam aralık dışında.")
        depth = q.get("depth_km")
        try:
            depth = float(depth) if depth is not None and math.isfinite(float(depth)) else None
        except (TypeError, ValueError):
            depth = None
        out.append({"lat": lat, "lon": lon, "mag": mag, "depth": depth,
                    "place": " ".join(str(q.get("place") or "").split()),
                    "time": str(q.get("time_tr") or "").strip()})
    if len(out) > 15:  # en büyük 15'i kullan
        keep = sorted(range(len(out)), key=lambda i: -out[i]["mag"])[:15]
        out = [out[i] for i in sorted(keep)]
    # zamana göre eskiden yeniye sırala (zaman okunabiliyorsa)
    keys = [_time_key(q["time"]) for q in out]
    if all(k is not None for k in keys):
        months = [k[0] for k in keys]
        if max(months) - min(months) > 6:
            for k in keys:
                if k[0] <= 6:
                    k[0] += 12
        order = sorted(range(len(out)), key=lambda i: keys[i])
        out = [out[i] for i in order]
    return out


def _first_place(qs, mi):
    return qs[mi]["place"] or "Konum bilgisi yok"


def render_quake_map_reel(out_path, quakes, title, subtitle, source_note, brand,
                          map_json="assets/turkey_region.json", duration=12.0, audio_path=None):
    """Türkiye haritasında depremler sırayla belirir; en büyük deprem için bilgi kartı."""
    brand = _check_brand(brand)
    duration = _check_duration(duration, 6.0)
    qs = _prep_quakes(quakes)
    accent = brand["accent"]
    mi = max(range(len(qs)), key=lambda i: qs[i]["mag"])
    main = qs[mi]
    others = [q for i, q in enumerate(qs) if i != mi]

    base = _make_base(brand, source_note, [(0.5, 0.2, 420, 0.3), (0.9, 0.8, 240, 0.15)])
    tf, tl, ts, sf, sl, ss, tend = _title_metrics(title, subtitle, 60, 40, 2, 30, 22, 1)

    # --- Harita yerleşimi
    data = _load_map(map_json)
    bbox = (data or {}).get("bbox") or [24.5, 34.0, 46.0, 43.5]
    k = math.cos(math.radians(39.0))
    ux = (bbox[2] - bbox[0]) * k
    uy = bbox[3] - bbox[1]
    map_top = int(min(max(tend + 14, 440), 560))
    pf, pl_, psz = _fit_text(_first_place(qs, mi), CONTENT_W - 250, 36, 22, True, 2)
    card_h = 54 + int(psz * 1.2) * len(pl_) + 4 + 34 + 16
    max_h = 1183 - card_h - map_top
    sc = 960.0 / ux
    if uy * sc > max_h:
        sc = max_h / uy
    MW, MH = int(round(ux * sc)), int(round(uy * sc))
    mx = (W - MW) // 2
    my = map_top

    def proj(lon, lat):
        return (lon - bbox[0]) * k * sc, (bbox[3] - lat) * sc

    # Harita katmanı (bir kez, 2x çizilip küçültülür)
    layer = Image.new("RGBA", (MW * 2, MH * 2), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    tur_fill = (24, 38, 68)
    tur_line = _mix(tur_fill, accent, 0.7)
    if data:
        countries = sorted(data.get("countries", []), key=lambda c: c.get("iso") == "TUR")
        for c in countries:
            is_tur = c.get("iso") == "TUR"
            for ring in c.get("rings", []):
                pts = [(proj(lo, la)[0] * 2, proj(lo, la)[1] * 2) for lo, la in ring]
                if len(pts) < 3:
                    continue
                ld.polygon(pts, fill=tur_fill if is_tur else (17, 27, 48) + (255,))
                ld.line(pts + [pts[0]], fill=(tur_line if is_tur else (36, 50, 76)) + (255,),
                        width=5 if is_tur else 2, joint="curve")
    else:  # harita yoksa sade bir ızgara
        for i in range(0, MW * 2, 120):
            ld.line([(i, 0), (i, MH * 2)], fill=LINE + (255,), width=1)
        for j in range(0, MH * 2, 120):
            ld.line([(0, j), (MW * 2, j)], fill=LINE + (255,), width=1)
    layer = layer.resize((MW, MH), Image.LANCZOS)
    # Harita kutusunun kenarlarını yumuşat (komşu ülkeler sert kesilmesin)
    fade = Image.new("L", (MW, MH), 0)
    ImageDraw.Draw(fade).rectangle([26, 26, MW - 27, MH - 27], fill=255)
    fade = fade.filter(ImageFilter.GaussianBlur(14))
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), fade))
    base.paste(layer, (mx, my), layer)
    bd = ImageDraw.Draw(base)
    cf = _font(20, False)
    for name, lat, lon, side in _CITIES:
        if not (bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]):
            continue
        x, y = proj(lon, lat)
        x, y = x + mx, y + my
        _disc(base, x, y, 4, (130, 145, 168))
        if side == "r":
            bd.text((x + 10, y), name, font=cf, fill=(125, 140, 163), anchor="lm")
        else:
            bd.text((x - 10, y), name, font=cf, fill=(125, 140, 163), anchor="rm")
    # Renk açıklaması (harita sağ alt)
    lf = _font(22, False)
    items_ = [("< 4", YELLOW), ("4 – 5", ORANGE), ("≥ 5", RED)]
    lx = W - SAFE_X
    ly = my + MH - 22
    for txt, col in reversed(items_):
        wtx = _tw(lf, txt)
        bd.text((lx, ly), txt, font=lf, fill=GREY, anchor="rm")
        _disc(base, lx - wtx - 14, ly, 7, col)
        lx -= wtx + 14 + 7 + 22
    bd.text((lx, ly), "Büyüklük:", font=lf, fill=DIM, anchor="rm")

    def qxy(q):
        x, y = proj(q["lon"], q["lat"])
        return (min(max(x, 8), MW - 8) + mx, min(max(y, 8), MH - 8) + my)

    # --- Zamanlama
    t_main = 0.9
    t_first = 1.8
    nstep = min(0.5, (duration - t_first - 3.0) / max(1, len(others)))
    nstep = max(nstep, 0.12)
    t_other = [t_first + j * nstep for j in range(len(others))]
    # liste: en büyük 5 diğer deprem, sırayla
    list_idx = sorted(sorted(range(len(others)), key=lambda i: -others[i]["mag"])[:5])

    # --- Bilgi kartı yerleşimi
    card_top = my + MH + 18
    list_top = card_top + card_h + 16
    mag_col = _quake_color(main["mag"])
    mag_str = _fmt_tr(main["mag"], 1)
    mag_font = _font(104, True)
    meta = main["time"]
    if main["depth"] is not None:
        dep = "Derinlik: " + _fmt_tr(main["depth"], 1) + " km"
        meta = (meta + "   •   " + dep) if meta else dep
    mf, ml, _ = _fit_text(meta, CONTENT_W - 250, 28, 18, False, 1)

    def intro(im, d, t):
        _draw_title(im, d, t, tl, tf, ts, sl, sf, ss)

    rowf_h = 46

    def draw_ring(im, cx, cy, r, big_r, rt, col):
        if not (0 <= rt < 1):
            return
        stp = int(rt * 28)
        rr_ = r + (big_r - r) * _ease(stp / 28.0)
        al = (1 - stp / 28.0) ** 1.5 * 0.9
        _paste_c(im, col, _ring_mask(rr_, 3, al), cx, cy)

    def dyn(im, d, t):
        # Harita üstü: halo, halkalar ve noktalar
        events = [(main, t_main, True)] + [(q, t_other[j], False) for j, q in enumerate(others)]
        drawn = []
        for q, ta, is_main in events:
            if t < ta:
                continue
            col = _quake_color(q["mag"])
            r = max(7.0, min(30.0, 4 + q["mag"] * 2.6))
            cx, cy = qxy(q)
            big_r = 34 + q["mag"] * 9
            if is_main:
                _paste_c(im, col, _glow_mask(r * 4.2), cx, cy, 0.55 * _ease(_seg(t, ta, 0.6)))
                for kk in range(3):
                    rt = ((t - ta - kk * 0.55) % 1.65) / 1.65 if t - ta - kk * 0.55 >= 0 else -1
                    draw_ring(im, cx, cy, r, big_r * 1.3, rt, col)
            else:
                for kk in range(2):
                    draw_ring(im, cx, cy, r, big_r, (t - ta - kk * 0.4) / 1.4, col)
            drawn.append((r * _ease(_seg(t, ta, 0.45)), cx, cy, col))
        for r, cx, cy, col in sorted(drawn, key=lambda x: -x[0]):
            if r > 1:
                _disc(im, cx, cy, r + 1.5, WHITE, 0.85)
                _disc(im, cx, cy, r, col)

        # Ana deprem kartı
        ca = _ease(_seg(t, 0.7, 0.55))
        if ca > 0:
            oy_ = (1 - ca) * 30
            y0 = card_top + oy_
            _rr(im, SAFE_X, y0, W - SAFE_X, y0 + card_h, 22, CARD, ca)
            _rr(im, SAFE_X, y0 + 18, SAFE_X + 8, y0 + card_h - 18, 4, mag_col, ca)
            pg = _ease(_seg(t, 0.9, 1.0))
            cur = _fmt_tr(main["mag"] * pg, 1)
            _text(d, (SAFE_X + 40, y0 + card_h / 2 + 4), cur, mag_font, mag_col, ca, anchor="lm")
            tx = SAFE_X + 250
            _text(d, (tx, y0 + 24), "EN BÜYÜK DEPREM", _font(22, True), GREY, ca, anchor="la")
            yy = y0 + 54
            for ln in pl_:
                _text(d, (tx, yy), ln, pf, WHITE, ca, anchor="la")
                yy += int(psz * 1.2)
            _text(d, (tx, yy + 4), ml[0], mf, GREY, ca, anchor="la")

        # Diğer depremler listesi
        if list_idx and t > 1.6:
            _text(d, (SAFE_X, list_top + 4), "DİĞER DEPREMLER", _font(22, True), DIM,
                  _ease(_seg(t, 1.6, 0.5)), anchor="la")
        for slot, oi in enumerate(list_idx):
            q = others[oi]
            ta = t_other[oi] + 0.1
            a = _ease(_seg(t, ta, 0.4))
            if a <= 0:
                continue
            y = list_top + 38 + slot * rowf_h + (1 - a) * 16
            col = _quake_color(q["mag"])
            _rr(im, SAFE_X, y, SAFE_X + 92, y + 36, 10, col, a)
            _text(d, (SAFE_X + 46, y + 19), _fmt_tr(q["mag"], 1), _font(26, True), _on_color(col), a, anchor="mm")
            tfm = _font(24, False)
            tw_ = _tw(tfm, q["time"]) if q["time"] else 0
            room = CONTENT_W - 92 - 20 - (tw_ + 20 if tw_ else 0)
            pf2, pl2, _ = _fit_text(q["place"] or "-", room, 28, 18, True, 1)
            _text(d, (SAFE_X + 112, y + 19), pl2[0], pf2, WHITE, a, anchor="lm")
            if q["time"]:
                _text(d, (W - SAFE_X, y + 19), q["time"], tfm, GREY, a, anchor="rm")

    return _run(out_path, duration, base, intro, 1.0, dyn, None, brand, audio_path)


# ----------------------------------------------------------------------------
# 4) Maç akışı
# ----------------------------------------------------------------------------


def _parse_color(c, fallback):
    if c is None:
        return fallback
    if isinstance(c, (tuple, list)) and len(c) == 3:
        return _rgb(c, fallback)
    s = str(c).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def _lighten(c, min_lum=0.34):
    """Koyu zeminde okunsun diye çok koyu renkleri açar."""
    f = 0.0
    while _lum(_mix(c, WHITE, f)) < min_lum and f < 0.85:
        f += 0.05
    return _mix(c, WHITE, f)


def _parse_minute(txt):
    nums = [int(x) for x in re.findall(r"\d+", str(txt))]
    if not nums:
        return None
    m = nums[0]
    if m >= 90:
        extra = nums[1] if len(nums) > 1 and nums[0] == 90 else (m - 90)
        return 90.0 + min(extra, 5)
    extra = nums[1] if len(nums) > 1 else 0
    return m + min(extra, 5) * 0.02


def _team_initials(name):
    """Rozet harfleri: tek kelimede ilk 3 harf (GAL, BAŞ), çok kelimede ilk iki kelimenin baş harfi."""
    words = []
    for w in re.split(r"[\s\-_/]+", str(name or "")):
        w = "".join(ch for ch in w if ch.isalpha())
        if w:
            words.append(w)
    if not words:
        return "?"
    if len(words) == 1:
        return _tr_upper(words[0][:3])
    return _tr_upper(words[0][0] + words[1][0])


def _contrast(c1, c2):
    a, b = _lum(c1) + 0.05, _lum(c2) + 0.05
    return max(a, b) / min(a, b)


def _text_on(c):
    """Zemin rengi üzerinde en yüksek kontrastlı metin rengi (koyu lacivert ya da beyaz)."""
    dark = (7, 11, 22)
    return dark if _contrast(c, dark) > _contrast(c, WHITE) else WHITE


def _cdist(a, b):
    return math.sqrt(2 * (a[0] - b[0]) ** 2 + 4 * (a[1] - b[1]) ** 2 + 3 * (a[2] - b[2]) ** 2)


def _stat_num(v):
    """İstatistik değeri -> (sayı, görünen metin); okunamıyorsa (None, "")."""
    if isinstance(v, bool):
        return None, ""
    if isinstance(v, (int, float)):
        f = float(v)
        if not math.isfinite(f):
            return None, ""
        return f, (str(int(f)) if f == int(f) else _fmt_tr(f, 1))
    s = " ".join(str(v if v is not None else "").split())
    core = s.replace("%", "").strip()
    if not core:
        return None, ""
    if "," in core and "." in core:
        core = core.replace(".", "")
    core = core.replace(",", ".")
    try:
        f = float(core)
    except ValueError:
        return None, ""
    if not math.isfinite(f):
        return None, ""
    return f, s


def _prep_stats(stats, max_rows=5):
    rows = []
    for it in (stats or []):
        if not isinstance(it, (tuple, list)) or len(it) < 3:
            continue
        label = " ".join(str(it[0] if it[0] is not None else "").split())
        hv, ht = _stat_num(it[1])
        av, at = _stat_num(it[2])
        if not label or hv is None or av is None or hv < 0 or av < 0:
            continue
        tot = hv + av
        rows.append({"label": label, "ht": ht, "at": at, "hv": hv, "av": av,
                     "ratio": 0.5 if tot <= 0 else hv / tot})
        if len(rows) >= max_rows:
            break
    return rows


_PITCH_CACHE = {}


def _draw_pitch(im, alpha=0.06):
    """Çok silik saha çizgileri (orta çember, orta çizgi, ceza sahaları); bir kez çizilir."""
    s = 2
    key = (alpha,)
    m = _PITCH_CACHE.get(key)
    if m is None:
        big = Image.new("L", (W * s, H * s), 0)
        bd = ImageDraw.Draw(big)
        lw = 4 * s
        x0, x1, y0, y1 = 70 * s, (W - 70) * s, 400 * s, 1480 * s
        ym = (y0 + y1) // 2
        cx = W * s // 2
        bd.rectangle([x0, y0, x1, y1], outline=255, width=lw)
        bd.line([(x0, ym), (x1, ym)], fill=255, width=lw)
        r = 150 * s
        bd.ellipse([cx - r, ym - r, cx + r, ym + r], outline=255, width=lw)
        bd.ellipse([cx - 9 * s, ym - 9 * s, cx + 9 * s, ym + 9 * s], fill=255)
        for sgn, yy in ((1, y0), (-1, y1)):
            bw, bh = 560 * s, 210 * s          # ceza sahası
            sw_, sh_ = 250 * s, 75 * s         # altıpas
            ya, yb = sorted((yy, yy + sgn * bh))
            bd.rectangle([cx - bw // 2, ya, cx + bw // 2, yb], outline=255, width=lw)
            ya, yb = sorted((yy, yy + sgn * sh_))
            bd.rectangle([cx - sw_ // 2, ya, cx + sw_ // 2, yb], outline=255, width=lw)
            pr = 110 * s                        # ceza yayı
            py = yy + sgn * 150 * s
            if sgn == 1:
                bd.arc([cx - pr, py - pr, cx + pr, py + pr], 35, 145, fill=255, width=lw)
            else:
                bd.arc([cx - pr, py - pr, cx + pr, py + pr], 215, 325, fill=255, width=lw)
        m = big.resize((W, H), Image.LANCZOS).point([int(i * alpha) for i in range(256)])
        _PITCH_CACHE.clear()
        _PITCH_CACHE[key] = m
    im.paste((203, 213, 225), (0, 0), m)


def render_match_flow_reel(out_path, home, away, home_score, away_score, competition, goals, brand,
                           home_color=None, away_color=None, date_str="", source_note="Veri: ESPN",
                           duration=14.0, audio_path=None, stats=None, logos=None):
    """Maç akışı: skor 0-0'dan başlar, zaman çizelgesi imleci gole ulaştıkça artar.

    stats: [(etiket, ev_değer, deplasman_değer), ...] (en çok 5 satır, okunamayan satır atlanır);
    logos: (ev, deplasman) kulüp logoları (PIL); ikisi de varsa baş harfli rozetin yerine geçer.
    verilirse çizelge imleci 90'a varınca "MAÇ İSTATİSTİKLERİ" çubukları açılır, verilmezse
    aynı alanda gol listesi gösterilir.
    """
    brand = _check_brand(brand)
    duration = _check_duration(duration, 8.0)
    home, away = str(home or "").strip(), str(away or "").strip()
    if not home or not away:
        raise ValueError("Maç için iki takım adı gerekli.")
    try:
        hs, as_ = int(home_score), int(away_score)
    except (TypeError, ValueError):
        raise ValueError("Skorlar tam sayı olmalı.")
    if hs < 0 or as_ < 0:
        raise ValueError("Skor negatif olamaz.")
    accent = brand["accent"]
    hc = _lighten(_parse_color(home_color, accent), 0.45)
    ac = _lighten(_parse_color(away_color, WHITE), 0.45)
    if _cdist(hc, ac) < 90:   # iki takım rengi birbirine çok yakınsa deplasmanı ayır
        ac = (96, 165, 250) if _lum(hc) > 0.6 else WHITE
    hct, act = _lighten(hc, 0.6), _lighten(ac, 0.6)

    gl = []
    last_pos = 0.0
    for g in (goals or []):
        if not isinstance(g, dict):
            raise ValueError("Her gol bir sözlük olmalı.")
        side = g.get("side")
        if side not in ("home", "away"):
            continue
        pos = _parse_minute(g.get("minute", ""))
        if pos is None:
            pos = last_pos
        last_pos = pos
        mt = str(g.get("minute", "")).strip()
        if mt and "'" not in mt:
            mt += "'"
        gl.append({"pos": pos, "minute": mt, "player": str(g.get("player", "") or "").strip(),
                   "tag": str(g.get("tag", "") or ""), "side": side})
    gl.sort(key=lambda g: g["pos"])
    M = 95.0 if any(g["pos"] > 90 for g in gl) else 90.0

    base = _make_base(brand, source_note, [(0.5, 0.36, 480, 0.4), (0.1, 0.8, 260, 0.18)])
    _draw_pitch(base)
    comp_txt = " · ".join(x for x in (str(competition or "").strip(), str(date_str or "").strip()) if x)
    cmp_f, cmp_l, _ = _fit_text(comp_txt, CONTENT_W, 32, 20, True, 1)

    # Takım blokları: rozet + isim
    BR = 46
    NY = 486
    name_w = W // 2 - SAFE_X - 2 * BR - 30
    hf, hl, hsz = _fit_text(home, name_w, 44, 24, True, 2)
    af, al_, asz = _fit_text(away, name_w, 44, 24, True, 2)
    h_ini, a_ini = _team_initials(home), _team_initials(away)
    h_bf = _fit_text(h_ini, 2 * BR - 22, 34, 18, True, 1)[0]
    a_bf = _fit_text(a_ini, 2 * BR - 22, 34, 18, True, 1)[0]
    h_bt, a_bt = _text_on(hc), _text_on(ac)
    crests = {}
    if logos and logos[0] is not None and logos[1] is not None:
        crests = {"home": takim_logo.ready(logos[0], 2 * BR + 8), "away": takim_logo.ready(logos[1], 2 * BR + 8)}

    # Zaman çizelgesi geometrisi
    LX0, LX1 = 100, 980

    def mx_(m):
        return LX0 + (LX1 - LX0) * m / M

    stat_rows = _prep_stats(stats)
    lab_f = _font(26, True)
    lab_r = _font(26, False)

    def layout_labels(full):
        """Gol etiketlerini satırlara yerleştirir; (üst satır sayısı, alt satır sayısı) döner."""
        sides = {"home": [], "away": []}
        for gi, g in enumerate(gl):
            mw = _tw(lab_f, g["minute"])
            txt2 = (" " + g["player"] + g["tag"]).rstrip() if full else ""
            if txt2.strip():
                f2, pl2, _ = _fit_text(txt2.strip(), 440 - mw - 28, 26, 17, False, 1)
            else:
                f2, pl2 = lab_r, [""]
            pw = _tw(f2, (" " + pl2[0]) if pl2[0] else "")
            total = mw + pw + 24
            cx = mx_(g["pos"])
            x0 = min(max(cx - total / 2, SAFE_X + 4), W - SAFE_X - 4 - total)
            g.update({"cx": cx, "lx0": x0, "lw": total, "f2": f2, "ptxt": pl2[0], "mw": mw, "gi": gi})
            sides[g["side"]].append(g)
        cnt = {}
        for sd, lst in sides.items():
            placed = []  # (satır, x0, x1)
            nrow = 1
            for g in lst:
                row = 0
                while row < 4:
                    ok = True
                    for (r_, a0, a1) in placed:
                        if r_ == row and not (g["lx0"] + g["lw"] + 10 < a0 or g["lx0"] - 10 > a1):
                            ok = False
                            break
                        if r_ < row and a0 - 6 <= g["cx"] <= a1 + 6:  # sap başka etiketin içinden geçmesin
                            ok = False
                            break
                    if ok:
                        break
                    row += 1
                g["row"] = row
                placed.append((row, g["lx0"], g["lx0"] + g["lw"]))
                nrow = max(nrow, row + 1)
            cnt[sd] = nrow
        return cnt["home"], cnt["away"]

    full_labels = bool(stat_rows)
    rh, ra = layout_labels(full_labels)
    if full_labels and max(rh, ra) > 2:      # alan daralıyor: yalnız dakika rozetleri
        full_labels = False
        rh, ra = layout_labels(False)
    sp = 44
    SLOT_Y = 850
    LY = 992 + (rh - 1) * sp
    for g in gl:
        g["ly"] = LY - 70 - g["row"] * sp if g["side"] == "home" else LY + 100 + g["row"] * sp
    zone_top = LY + 100 + (ra - 1) * sp + 22 + 38      # alt bölümün üst çizgisi
    z_rows_y = zone_top + 52                            # satırların başladığı çizgi
    z_avail = CONTENT_BOTTOM - 14 - z_rows_y

    # Alt bölüm: istatistik ya da gol listesi
    mode = "goals"
    if stat_rows:
        n = len(stat_rows)
        while n > 0 and z_avail / n < 56:
            n -= 1
        if n > 0:
            stat_rows = stat_rows[:n]
            mode = "stats"
    stat_pitch = min(78, z_avail / max(1, len(stat_rows)))

    list_items = {"home": [], "away": []}
    more_note = {}
    if mode == "goals" and gl:
        col_w = 440
        per = {"home": [g for g in gl if g["side"] == "home"], "away": [g for g in gl if g["side"] == "away"]}
        cap = max(1, int(z_avail // 40))
        for sd, lst in per.items():
            show = lst if len(lst) <= cap else lst[:cap - 1]
            if len(lst) > cap:
                more_note[sd] = (len(lst) - len(show), lst[len(show)]["t"] if "t" in lst[len(show)] else 0)
            list_items[sd] = show
        rows_n = max(len(list_items["home"]) + (1 if "home" in more_note else 0),
                     len(list_items["away"]) + (1 if "away" in more_note else 0), 1)
        list_pitch = min(54, z_avail / rows_n)
        for sd, lst in list_items.items():
            for g in lst:
                mw = _tw(_font(28, True), g["minute"])
                txt = (g["player"] + g["tag"]).strip()
                f2 = _font(28, False)
                pl = [""]
                if txt:
                    f2, pl, _ = _fit_text(txt, col_w - 30 - mw - 14, 28, 18, False, 1)
                g["lf"], g["lpl"], g["lmw"] = f2, pl[0], mw

    # Zamanlama
    T0 = 1.0
    rate = 90.0 / (0.7 * duration)          # dakika/sn
    t_run_end = T0 + M / rate
    for g in gl:
        g["t"] = T0 + g["pos"] / rate
    for sd in more_note:
        n_more, _t = more_note[sd]
        lst = [g for g in gl if g["side"] == sd]
        more_note[sd] = (n_more, lst[len(list_items[sd])]["t"])
    t_final = t_run_end + 0.25
    final_t = t_final + 1.0
    t_stats = min(t_run_end, 0.62 * duration)

    digits_big = max(hs, as_, len(gl)) >= 10
    dsize = 150 if digits_big else 210
    SB_Y = 680
    SC_DX = 190 if digits_big else 175

    bd = ImageDraw.Draw(base)
    _rr(base, LX0 - 4, LY - 4, LX1 + 4, LY + 4, 4, LINE)
    tickf = _font(22, False)
    for mm_ in range(0, int(M) + 1, 15):
        x = mx_(mm_)
        ht = mm_ == 45
        bd.line([(x, LY - (20 if ht else 11)), (x, LY + (20 if ht else 11))],
                fill=(100, 116, 139) if ht else (71, 85, 105), width=3 if ht else 2)
        if mm_ in (0, 45, 90):
            lab = f"{mm_}'" + ("  İY" if mm_ == 45 else "")
            bd.text((x, LY + 34), lab, font=tickf, fill=GREY, anchor="ma")

    def badge(im, d, cx, cy, col, ini, bf, tcol, a, side):
        if crests:
            _disc(im, cx, cy, BR + 9, col, a)   # takım renginde halka
            takim_logo.paste(im, crests[side], cx, cy, 2 * BR + 8, a)
            return
        _disc(im, cx, cy, BR + 4, WHITE, 0.9 * a)
        _disc(im, cx, cy, BR, col, a)
        _text(d, (cx, cy + 1), ini, bf, tcol, a, anchor="mm")

    def section_header(im, d, text, a):
        hf_ = _font(26, True)
        tw_ = _tw(hf_, text)
        y = zone_top + 10
        _text(d, (W / 2, y), text, hf_, GREY, a, anchor="mm")
        for x0_, x1_ in ((SAFE_X, W / 2 - tw_ / 2 - 24), (W / 2 + tw_ / 2 + 24, W - SAFE_X)):
            if x1_ - x0_ > 6:
                _rr(im, x0_, y - 1, x1_, y + 2, 1, LINE, a)

    def intro(im, d, t):
        a = _ease(_seg(t, 0.05, 0.6))
        _text(d, (W // 2, 352 + (1 - a) * 14), cmp_l[0], cmp_f, GREY, a, anchor="mm")
        a2 = _ease(_seg(t, 0.25, 0.7))
        off = (1 - a2) * 40
        _text(d, (SAFE_X, 414), "EV SAHİBİ", _font(20, True), DIM, a2, anchor="la")
        _text(d, (W - SAFE_X, 414), "DEPLASMAN", _font(20, True), DIM, a2, anchor="ra")
        # sol takım
        bcx = SAFE_X + BR
        badge(im, d, bcx, NY + 8, hc, h_ini, h_bf, h_bt, a2, "home")
        lh = int(hsz * 1.2)
        yy = NY + 8 - lh * len(hl) / 2 + lh / 2
        for ln in hl:
            _text(d, (bcx + BR + 22 - off, yy), ln, hf, WHITE, a2, anchor="lm")
            yy += lh
        # sağ takım
        bcx = W - SAFE_X - BR
        badge(im, d, bcx, NY + 8, ac, a_ini, a_bf, a_bt, a2, "away")
        lh = int(asz * 1.2)
        yy = NY + 8 - lh * len(al_) / 2 + lh / 2
        for ln in al_:
            _text(d, (bcx - BR - 22 + off, yy), ln, af, WHITE, a2, anchor="rm")
            yy += lh
        _rr(im, W // 2 - 24, SB_Y - 5, W // 2 + 24, SB_Y + 5, 5, (71, 85, 105), a2)

    def draw_stats(im, d, t):
        ha = 0.55 + 0.45 * _ease(_seg(t, t_stats, 0.5))
        section_header(im, d, "MAÇ İSTATİSTİKLERİ", _ease(_seg(t, 0.9, 0.6)) * ha)
        L = (W - 2 * SAFE_X) - 8
        bh = 10
        for i, r in enumerate(stat_rows):
            top = z_rows_y + i * stat_pitch
            sk = _ease(_seg(t, 1.2 + 0.12 * i, 0.6))          # iskelet (soluk)
            rv = _ease(_seg(t, t_stats + 0.14 * i, 0.8))      # değerler ve çubuk
            ya = top + 22
            by = top + 44
            la = sk * (0.5 + 0.5 * rv)
            if la <= 0.01:
                continue
            lf, ll, _ = _fit_text(r["label"], W - 2 * SAFE_X - 2 * 190, 26, 17, False, 1)
            _text(d, (W / 2, ya), ll[0], lf, (203, 213, 225), la, anchor="mm")
            _rr(im, SAFE_X, by, W - SAFE_X, by + bh, bh // 2, LINE, sk)
            if rv > 0.01:
                hw_, aw_ = L * r["ratio"] * rv, L * (1 - r["ratio"]) * rv
                if hw_ >= 2:
                    _rr(im, SAFE_X, by, SAFE_X + hw_, by + bh, bh // 2, hc)
                if aw_ >= 2:
                    _rr(im, W - SAFE_X - aw_, by, W - SAFE_X, by + bh, bh // 2, ac)
                win_h = r["hv"] > r["av"]
                win_a = r["av"] > r["hv"]
                vf = _fit_text(max(r["ht"], r["at"], key=len), 170, 36, 22, True, 1)[0]
                _text(d, (SAFE_X, ya), r["ht"], vf, hct if win_h else WHITE, rv, anchor="lm")
                _text(d, (W - SAFE_X, ya), r["at"], vf, act if win_a else WHITE, rv, anchor="rm")

    def draw_goal_list(im, d, t):
        section_header(im, d, "GOLLER", _ease(_seg(t, 0.9, 0.6)))
        if not gl:
            a = _ease(_seg(t, T0 + 0.6, 0.6))
            ch = 110
            cy = z_rows_y + min(z_avail, 200) / 2 - 10
            _rr(im, SAFE_X, cy - ch / 2, W - SAFE_X, cy + ch / 2, 26, CARD, a)
            _text(d, (W / 2, cy + 1), "Karşılaşmada gol çıkmadı", _font(34, True), GREY, a, anchor="mm")
            return
        mf = _font(28, True)
        _rr(im, W // 2 - 1, z_rows_y - 6, W // 2 + 1, z_rows_y + list_pitch * rows_n - 14, 1, LINE,
            _ease(_seg(t, 1.0, 0.5)))
        for sd, x0_ in (("home", SAFE_X), ("away", W // 2 + 34)):
            col, colt = (hc, hct) if sd == "home" else (ac, act)
            for i, g in enumerate(list_items[sd]):
                a = _ease(_seg(t, g["t"] + 0.15, 0.45))
                if a <= 0.01:
                    continue
                cy = z_rows_y + i * list_pitch + 20 + (1 - a) * 10
                _disc(im, x0_ + 8, cy, 8, col, a)
                _text(d, (x0_ + 28, cy), g["minute"], mf, colt, a, anchor="lm")
                if g["lpl"]:
                    _text(d, (x0_ + 28 + g["lmw"] + 12, cy), g["lpl"], g["lf"], WHITE, a, anchor="lm")
            if sd in more_note:
                n_more, tm = more_note[sd]
                a = _ease(_seg(t, tm + 0.15, 0.45))
                cy = z_rows_y + len(list_items[sd]) * list_pitch + 20
                _text(d, (x0_ + 28, cy), f"+{n_more} gol daha", _font(26, False), GREY, a, anchor="lm")

    def dyn(im, d, t):
        cur_min = min(M, max(0.0, (t - T0) * rate))
        ended = t >= t_final
        # Skor
        sh = sa = 0
        flash_h = flash_a = None
        cap_h, cap_a = hs, as_
        for g in gl:
            if t >= g["t"] and not ended:
                if g["side"] == "home" and sh < cap_h:
                    sh += 1
                    flash_h = g["t"]
                elif g["side"] == "away" and sa < cap_a:
                    sa += 1
                    flash_a = g["t"]
        if ended:
            sh, sa = hs, as_
        em = _ease(_seg(t, t_final, 0.7))   # son vurgu

        # Gol anı ışıması: önce arkada yumuşak ışık ve genişleyen halka (düşük alfa), sonra rakamlar
        for side_i, (col, ft) in enumerate(((hc, flash_h), (ac, flash_a))):
            if ft is None:
                continue
            pr = _seg(t, ft, 0.6)
            if pr >= 1:
                continue
            gx = W // 2 + (-1 if side_i == 0 else 1) * SC_DX
            fa = _ease(_seg(t, ft, 0.08)) * (1 - _ease(pr))
            _paste_c(im, col, _glow_mask(360), gx, SB_Y, 0.34 * fa)
            rr_ = 90 + int(_ease(pr) * 28) * 4 + 0
            _paste_c(im, col, _ring_mask(rr_, 5), gx, SB_Y, 0.5 * (1 - pr) ** 2)

        for side_i, (val, col, ft) in enumerate(((sh, hc, flash_h), (sa, ac, flash_a))):
            size = dsize * (1 + 0.12 * em)
            c = WHITE
            if ft is not None:
                pr = _seg(t, ft, 0.6)
                if pr < 1:
                    size *= 1 + 0.30 * math.sin(math.pi * min(1.0, pr * 1.15))
                c = _mix(col, WHITE, _ease(pr))
            if ended:
                c = WHITE
            cx = W // 2 + (-1 if side_i == 0 else 1) * SC_DX
            d.text((cx, SB_Y), str(val), font=_font(size, True), fill=c, anchor="mm")
        if em > 0:
            _paste_c(im, accent, _glow_mask(300), W // 2, SB_Y, 0.22 * em)

        # Alt şerit: sayaç / GOL! / MAÇ SONU
        shown_goal = None
        for g in gl:
            if g["t"] <= t < g["t"] + 1.8 and not ended:
                shown_goal = g
        if ended:
            ba = _ease(_seg(t, t_final, 0.5))
            bf = _font(34, True)
            bw = int(_tw(bf, "MAÇ SONU") + 56)
            sc_ = 0.85 + 0.15 * ba
            w_, h_ = int(bw * sc_), int(58 * sc_)
            _rr(im, W / 2 - w_ / 2, SLOT_Y - h_ / 2, W / 2 + w_ / 2, SLOT_Y + h_ / 2, h_ // 2, accent, ba)
            _text(d, (W / 2, SLOT_Y + 1), "MAÇ SONU", bf, _on_color(accent), ba, anchor="mm")
        elif shown_goal is not None:
            g = shown_goal
            col = hc if g["side"] == "home" else ac
            pa = _seg(t, g["t"], 0.3)
            ga = _clamp01(pa * 3) * (1 - _seg(t, g["t"] + 1.45, 0.35))
            gtxt = f"GOL!  {g['minute']} {g['player']}{g['tag']}".strip()
            gf, gl_, _ = _fit_text(gtxt, CONTENT_W - 80, 36, 22, True, 1)
            pw_ = int(_tw(gf, gl_[0]) + 64) * (0.8 + 0.2 * _bounce(pa))
            ph_ = 64 * (0.8 + 0.2 * _bounce(pa))
            _rr(im, W / 2 - pw_ / 2, SLOT_Y - ph_ / 2, W / 2 + pw_ / 2, SLOT_Y + ph_ / 2, int(ph_ // 2), col, ga)
            _text(d, (W / 2, SLOT_Y + 1), gl_[0], gf, _text_on(col), ga, anchor="mm")
        else:
            _text(d, (W / 2, SLOT_Y), f"{int(cur_min) if cur_min < 90 else 90}'", _font(38, True), GREY,
                  1.0 if t > T0 - 0.2 else 0, anchor="mm")

        # Zaman çizelgesi: ilerleme dolgusu ve imleç
        cx = mx_(cur_min)
        if cx > LX0 + 2:
            _rr(im, LX0 - 4, LY - 4, cx, LY + 4, 4, _mix(LINE, accent, 0.75))
        if t >= 0.4:
            ca = _ease(_seg(t, 0.4, 0.4)) * (1 - 0.5 * em)
            _paste_c(im, accent, _glow_mask(40), cx, LY, 0.8 * ca)
            _disc(im, cx, LY, 9, WHITE, ca)

        # Gol işaretleri ve etiketleri (önce saplar, sonra etiketler)
        for g in gl:
            if t < g["t"]:
                continue
            la0 = _ease(_seg(t, g["t"] + 0.1, 0.4))
            sgn0 = -1 if g["side"] == "home" else 1
            ly0 = g["ly"] + sgn0 * (1 - la0) * 12
            col0 = hc if g["side"] == "home" else ac
            d.line([(g["cx"], LY + sgn0 * 16), (g["cx"], ly0 - sgn0 * 20)],
                   fill=_mix(_bg_at(ly0), col0, 0.55 * la0), width=2)
        for g in gl:
            if t < g["t"]:
                continue
            col = hc if g["side"] == "home" else ac
            colt = hct if g["side"] == "home" else act
            pr = _seg(t, g["t"], 0.55)
            rad = 11 * _bounce(pr)
            la = _ease(_seg(t, g["t"] + 0.1, 0.4))
            sgn = -1 if g["side"] == "home" else 1
            ly = g["ly"] + sgn * (1 - la) * 12
            _rr(im, g["lx0"], ly - 20, g["lx0"] + g["lw"], ly + 20, 14, CARD, la)
            tx = g["lx0"] + 12
            _text(d, (tx, ly + 1), g["minute"], lab_f, colt, la, anchor="lm")
            if g["ptxt"]:
                _text(d, (tx + g["mw"], ly + 1), " " + g["ptxt"], g["f2"], WHITE, la, anchor="lm")
            _disc(im, g["cx"], LY, rad + 2.5, WHITE)
            _disc(im, g["cx"], LY, rad, col)

        # Alt bölüm
        if mode == "stats":
            draw_stats(im, d, t)
        else:
            draw_goal_list(im, d, t)

    return _run(out_path, duration, base, intro, 1.0, dyn, final_t, brand, audio_path)


# ----------------------------------------------------------------------------
# 5) Puan durumu
# ----------------------------------------------------------------------------


def render_standings_reel(out_path, rows, title, subtitle, source_note, brand, highlight=(),
                          duration=14.0, audio_path=None, logo_fn=None):
    """Puan durumu: satırlar yukarıdan aşağı kayarak gelir, puanlar sayaçla artar. logo_fn(takım adı) -> logo ya da None."""
    brand = _check_brand(brand)
    duration = _check_duration(duration, 6.0)
    if not isinstance(rows, (list, tuple)) or len(rows) == 0:
        raise ValueError("Puan durumu için en az bir satır gerekli.")
    accent = brand["accent"]
    rs = []
    for r in list(rows)[:20]:
        if not isinstance(r, dict) or not str(r.get("team", "")).strip():
            raise ValueError("Her satırda 'team' bulunmalı.")
        g = lambda k: str(r.get(k, "-") if r.get(k) not in (None, "") else "-")
        rs.append({"pos": g("pos"), "team": " ".join(str(r["team"]).split()), "p": g("p"), "w": g("w"),
                   "d": g("d"), "l": g("l"), "gd": g("gd"), "pts": g("pts")})
    n = len(rs)
    hl = [_tr_lower(str(h)).strip() for h in (highlight or ()) if str(h).strip()]

    base = _make_base(brand, source_note, [(0.88, 0.17, 320, 0.5), (0.05, 0.85, 260, 0.2)])
    # Başlık: tercihen tek satır
    tf, tl, ts = _fit_text(title, CONTENT_W, 58, 44, True, 1)
    if tl[0].endswith("…") and _tw(tf, tl[0]) > 0 and tl[0] != " ".join(str(title).split()):
        tf, tl, ts = _fit_text(title, CONTENT_W, 46, 34, True, 2)
    if subtitle:
        sf, sl, ss = _fit_text(subtitle, CONTENT_W, 32, 22, False, 1)
    else:
        sf, sl, ss = _font(32, False), [], 32
    tend = TITLE_Y + int(ts * 1.2) * len(tl) + 6 + int(ss * 1.25) * len(sl)
    hdr_y = tend + 12
    rows_top = hdr_y + 46
    row_h = int(min(76, (CONTENT_BOTTOM + 5 - rows_top) / n))
    ch = row_h - 4
    fs = int(min(34, max(18, ch * 0.56)))
    num_f = _font(fs, False)
    num_b = _font(fs, True)

    # Sütunlar (merkez x)
    C_POS = SAFE_X + 38
    X_TEAM = SAFE_X + 82
    LS = max(20, ch - 8)
    crests = [takim_logo.ready(logo_fn(r["team"]), LS) if logo_fn else None for r in rs]
    X_LOGO = X_TEAM + LS / 2 - 8
    if any(c is not None for c in crests):
        X_TEAM += LS + 6
    C = {"p": 600, "w": 664, "d": 728, "l": 792, "gd": 878, "pts": 962}
    team_w = (C["p"] - 34) - X_TEAM

    def zone(i):
        if i == 0:
            return accent
        if 1 <= i <= 3:
            return BLUE
        if n >= 10 and i >= n - 3:
            return RED
        return None

    T0 = 0.8
    stag = min(0.11, (duration - 5.0) / n)
    starts = [T0 + i * stag for i in range(n)]
    final_t = starts[-1] + 1.4

    team_fonts = []
    for r in rs:
        f_, l_, _ = _fit_text(r["team"], team_w, fs, 16, True, 1)
        team_fonts.append((f_, l_[0]))

    hdrf = _font(max(18, int(fs * 0.7)), True)

    def intro(im, d, t):
        _draw_title(im, d, t, tl, tf, ts, sl, sf, ss)
        a = _ease(_seg(t, 0.3, 0.5))
        _text(d, (C_POS, hdr_y + 20), "#", hdrf, DIM, a, anchor="mm")
        _text(d, (X_TEAM, hdr_y + 20), "Takım", hdrf, DIM, a, anchor="lm")
        for key, lab in (("p", "O"), ("w", "G"), ("d", "B"), ("l", "M"), ("gd", "AV"), ("pts", "P")):
            _text(d, (C[key], hdr_y + 20), lab, hdrf, DIM, a, anchor="mm")

    def dyn(im, d, t):
        for i, r in enumerate(rs):
            st = starts[i]
            if t < st:
                continue
            e = _ease(_seg(t, st, 0.45))
            dx = -(1 - e) * 220
            y = rows_top + i * row_h
            zc = zone(i)
            bgc = CARD_ALT if i % 2 else CARD
            if zc is not None:
                bgc = _mix(bgc, zc, 0.22 if i == 0 else 0.10)
            _rr(im, SAFE_X + dx, y, W - SAFE_X + dx, y + ch, 10, bgc, e)
            if zc is not None:
                _rr(im, SAFE_X + dx, y + 3, SAFE_X + dx + 7, y + ch - 3, 3, zc, e)
            name_l = _tr_lower(r["team"])
            is_hl = any(h in name_l for h in hl)
            if is_hl:
                _rr_outline(im, SAFE_X + dx, y, W - SAFE_X + dx, y + ch, 10, accent, 3, e)
            cy = y + ch / 2 + 1
            _text(d, (C_POS + dx, cy), r["pos"], num_b, WHITE if i < 4 else GREY, e, anchor="mm")
            tfnt, tname = team_fonts[i]
            takim_logo.paste(im, crests[i], X_LOGO + dx, y + ch / 2, LS, e)
            _text(d, (X_TEAM + dx, cy), tname, tfnt, WHITE, e, anchor="lm")
            for key in ("p", "w", "d", "l"):
                _text(d, (C[key] + dx, cy), r[key], num_f, (203, 213, 225), e, anchor="mm")
            gdc = GREEN if r["gd"].startswith("+") else RED if r["gd"].startswith("-") else (203, 213, 225)
            _text(d, (C["gd"] + dx, cy), r["gd"], num_f, _mix((203, 213, 225), gdc, 0.55), e, anchor="mm")
            pts = r["pts"]
            if pts.isdigit():
                pg = _ease(_seg(t, st + 0.1, 0.9))
                pts = str(int(round(int(pts) * pg)))
            _text(d, (C["pts"] + dx, cy), pts, num_b, WHITE, e, anchor="mm")

    return _run(out_path, duration, base, intro, 1.0, dyn, final_t, brand, audio_path)


# ----------------------------------------------------------------------------
# Günün fikstürü (animasyonlu maç listesi)
# ----------------------------------------------------------------------------


def render_fixture_reel(out_path, rows, title, subtitle, date_str, source_note, brand,
                        duration=14.0, audio_path=None,
                        highlight=("galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor", "başakşehir"), crest_fn=None):
    """Günün fikstürü: maç satırları sırayla sağdan kayarak gelir, büyük takımlar parlar.

    rows: en çok 8 sözlük {"time", "home", "away", "league", "tv"(ops.), "group"(ops.)}; verilen sırayla.
    "group" (ör. "TÜRKİYE") değişince satırın üstüne ülke başlığı çizilir.
    crest_fn(ev, deplasman, boy) -> iki hazır logo diski ya da None (takim_logo.match_crests).
    """
    brand = _check_brand(brand)
    duration = _check_duration(duration, 8.0)
    if not isinstance(rows, (list, tuple)) or len(rows) == 0:
        raise ValueError("Fikstür için en az bir maç satırı gerekli.")
    rs = []
    for r in list(rows)[:8]:
        if not isinstance(r, dict) or not str(r.get("home", "")).strip() or not str(r.get("away", "")).strip():
            raise ValueError("Her satırda 'home' ve 'away' bulunmalı.")
        cl = lambda k: " ".join(str(r.get(k) or "").split())
        rs.append({"time": cl("time") or "--:--", "home": cl("home"), "away": cl("away"),
                   "league": cl("league"), "tv": cl("tv"), "group": cl("group")})
    n = len(rs)
    heads = [r["group"] if r["group"] and (i == 0 or r["group"] != rs[i - 1]["group"]) else "" for i, r in enumerate(rs)]
    accent = brand["accent"]
    hl = [_tr_lower(str(h)).strip() for h in (highlight or ()) if str(h).strip()]

    base = _make_base(brand, source_note, [(0.88, 0.17, 320, 0.5), (0.05, 0.85, 260, 0.2)])
    tf, tl, ts = _fit_text(title or "GÜNÜN FİKSTÜRÜ", CONTENT_W, 64, 40, True, 1)
    sub = " • ".join(x for x in (" ".join(str(subtitle or "").split()), str(date_str or "").strip()) if x)
    sf, sl, ss = _fit_text(sub, CONTENT_W, 32, 22, False, 1) if sub else (_font(32, False), [], 32)
    tend = TITLE_Y + int(ts * 1.2) * len(tl) + 6 + int(ss * 1.25) * len(sl)

    close_h = 84
    close_y = CONTENT_BOTTOM - close_h
    rows_top = tend + 26
    HEAD_H = 46
    row_h = int(min(128, (close_y - 18 - rows_top - HEAD_H * sum(map(bool, heads))) / n))
    ch = row_h - 10
    row_ys = [rows_top + i * row_h + HEAD_H * sum(map(bool, heads[:i + 1])) for i in range(n)]
    head_f = _font(28, True)

    TIME_W = 164
    X_MID0 = SAFE_X + TIME_W + 24          # orta alanın sol kenarı
    X_MID1 = W - SAFE_X - 22
    CX = (X_MID0 + X_MID1) // 2
    side_w = (X_MID1 - X_MID0) // 2 - 34

    # Satır başına yazı tipleri (bir kez hesaplanır)
    big = int(min(40, max(24, ch * 0.36)))
    small = int(min(26, max(17, ch * 0.22)))
    prep = []
    LS = int(min(72, ch * 0.62))
    crests = [crest_fn(r["home"], r["away"], LS) if crest_fn else None for r in rs]
    info_w = X_MID1 - X_MID0
    if any(crests):
        side_w -= LS + 4
        info_w -= 2 * (LS + 12)
    for r in rs:
        fh, lh_, sh = _fit_text(r["home"], side_w, big, 18, True, 1)
        fa, la_, sa = _fit_text(r["away"], side_w, big, 18, True, 1)
        s_ = min(sh, sa)
        f = _font(s_, True)
        home_t, away_t = _ellipsize(r["home"], f, side_w), _ellipsize(r["away"], f, side_w)
        info = r["tv"] or r["league"]  # yalnız yayın kanalı (kullanıcı isteği 22.12.2026); kanal yoksa lig
        inf, il, _ = _fit_text(info, info_w, small, 14, False, 1) if info else (_font(small, False), [""], small)
        name_l = _tr_lower(r["home"] + " " + r["away"])
        prep.append((f, home_t, away_t, inf, il[0], any(h in name_l for h in hl)))

    tmf = _font(int(min(46, max(26, ch * 0.42))), True)
    dash_f = _font(big, False)

    T0 = 0.9
    stag = min(0.35, (duration - 6.0) / n)
    starts = [T0 + i * stag for i in range(n)]
    close_t = starts[-1] + 1.4

    def intro(im, d, t):
        _draw_title(im, d, t, tl, tf, ts, sl, sf, ss)

    def dyn(im, d, t):
        pulse = 0.5 + 0.5 * math.sin(t * 4.2)
        for i, r in enumerate(rs):
            st = starts[i]
            if t < st:
                continue
            e = _ease(_seg(t, st, 0.45))
            dx = (1 - e) * 260
            y = row_ys[i]
            if heads[i]:
                _text(d, (SAFE_X + 6 + dx, y - HEAD_H / 2 - 2), heads[i], head_f, readable_on_dark(accent), e, anchor="lm")
            f, ht, at, inf, itxt, is_hl = prep[i]
            bgc = CARD_ALT if i % 2 else CARD
            if is_hl:
                bgc = _mix(bgc, accent, 0.16 + 0.07 * pulse)
            _rr(im, SAFE_X + dx, y, W - SAFE_X + dx, y + ch, 14, bgc, e)
            if is_hl:
                _rr_outline(im, SAFE_X + dx, y, W - SAFE_X + dx, y + ch, 14, accent, 3, e * (0.55 + 0.45 * pulse))
            # Saat rozeti
            bx0, bx1 = SAFE_X + 12 + dx, SAFE_X + 12 + TIME_W + dx
            bc = accent if is_hl else _mix(CARD, WHITE, 0.14)
            _rr(im, bx0, y + 12, bx1, y + ch - 12, 12, bc, e)
            tc = _on_color(accent) if is_hl else WHITE
            _text(d, ((bx0 + bx1) / 2, y + ch / 2 + 1), r["time"], tmf, tc, e, anchor="mm")
            # Takımlar
            top = y + (ch * 0.38 if itxt else ch * 0.5)
            if crests[i]:
                takim_logo.paste(im, crests[i][0], X_MID0 + LS / 2 - 4 + dx, y + ch / 2, LS, e)
                takim_logo.paste(im, crests[i][1], X_MID1 - LS / 2 + 8 + dx, y + ch / 2, LS, e)
            _text(d, (CX - 24 + dx, top), ht, f, WHITE, e, anchor="rm")
            _text(d, (CX + dx, top), "-", dash_f, GREY, e, anchor="mm")
            _text(d, (CX + 24 + dx, top), at, f, WHITE, e, anchor="lm")
            if itxt:
                _text(d, (CX + dx, y + ch * 0.77), itxt, inf, readable_on_dark(accent) if is_hl else GREY, e, anchor="mm")
        # Kapanış şeridi
        c = _ease(_seg(t, close_t, 0.6))
        if c > 0:
            off = (1 - c) * 30
            _rr(im, SAFE_X, close_y + off, W - SAFE_X, close_y + close_h + off, 20, accent, c)
            cf, cl, _ = _fit_text("Maç sonu skor tahminini yorumlara yaz!", CONTENT_W - 40, 36, 22, True, 1)
            _text(d, (W / 2, close_y + close_h / 2 + off + 1), cl[0], cf, _on_color(accent), c, anchor="mm")

    return _run(out_path, duration, base, intro, 1.0, dyn, None, brand, audio_path)


# ----------------------------------------------------------------------------
# Demo
# ----------------------------------------------------------------------------


def _demo_series(start, end, n=30, wob=0.6, seed=7):
    import random
    rnd = random.Random(seed)
    out, v = [], start
    for i in range(n):
        base = start + (end - start) * (i / (n - 1))
        v = base + rnd.uniform(-wob, wob)
        day = 19 + i
        mon = 11
        if day > 30:
            day -= 30
            mon = 12
        out.append((f"{day:02d}.{mon:02d}", round(v, 2)))
    return out


if __name__ == "__main__":
    import time
    out_dir = _MODULE_DIR / "demo_out"
    out_dir.mkdir(exist_ok=True)
    brand_news = {"handle": "@manset.otesi", "label": "MANŞET ÖTESİ", "accent": (214, 31, 38)}
    brand_sport = {"handle": "@mansetotesispor", "label": "MANŞET ÖTESİ SPOR", "accent": (245, 158, 11)}
    jobs = []

    jobs.append(("line.mp4", lambda p: render_line_chart_reel(
        p, "Dolar ve Euro son 30 günde nasıl değişti?", "Türk lirası karşısında günlük kur (TL)",
        [{"label": "Dolar/TL", "points": _demo_series(41.2, 43.0, wob=0.12), "color": (34, 197, 94)},
         {"label": "Euro/TL", "points": _demo_series(47.4, 48.4, wob=0.2, seed=3), "color": (56, 189, 248)}],
        "Veri: Avrupa Merkez Bankası (Frankfurter)", brand_news)))
    jobs.append(("line1.mp4", lambda p: render_line_chart_reel(
        p, "Gram altın bir ayda yükseldi", "Gram altın, TL",
        [{"label": "Gram altın", "points": _demo_series(2650, 2950.1, wob=25), "color": (250, 204, 21)}],
        "Veri: Piyasa verileri", brand_news)))
    jobs.append(("ranking.mp4", lambda p: render_ranking_reel(
        p, "Haftanın en çok gol atanları", "Süper Lig, sezon başından bu yana",
        [{"label": "Mauro Icardi", "value": 14, "value_text": "14 gol", "note": "Galatasaray"},
         {"label": "Edin Dzeko", "value": 12, "value_text": "12 gol", "note": "Fenerbahçe"},
         {"label": "Cenk Tosun", "value": 10, "value_text": "10 gol", "note": "Beşiktaş"},
         {"label": "Abdülkadir Ömür", "value": 8, "value_text": "8 gol", "note": "Trabzonspor"},
         {"label": "Muhammed Kerem Aktürkoğlu", "value": 7, "value_text": "7 gol", "note": "Galatasaray"}],
        "Veri: ESPN", brand_sport)))
    jobs.append(("quake.mp4", lambda p: render_quake_map_reel(
        p,
        [{"lat": 38.35, "lon": 38.31, "mag": 4.8, "depth_km": 7.0, "place": "Battalgazi (Malatya)", "time_tr": "19.12 03:41"},
         {"lat": 37.60, "lon": 36.90, "mag": 3.6, "depth_km": 5.1, "place": "Onikişubat (Kahramanmaraş)", "time_tr": "19.12 02:10"},
         {"lat": 38.20, "lon": 38.00, "mag": 3.1, "depth_km": 6.0, "place": "Yeşilyurt (Malatya)", "time_tr": "19.12 01:30"},
         {"lat": 36.9, "lon": 27.6, "mag": 4.2, "depth_km": 10.2, "place": "Ege Denizi - Datça Açıkları", "time_tr": "18.12 23:05"},
         {"lat": 39.8, "lon": 43.9, "mag": 2.9, "depth_km": 8.0, "place": "Doğubayazıt (Ağrı)", "time_tr": "18.12 21:44"},
         {"lat": 37.1, "lon": 37.4, "mag": 3.3, "depth_km": 9.0, "place": "Nurdağı (Gaziantep)", "time_tr": "18.12 19:02"},
         {"lat": 40.2, "lon": 29.0, "mag": 2.5, "depth_km": 12.0, "place": "Gemlik Körfezi (Bursa)", "time_tr": "18.12 17:20"},
         {"lat": 38.6, "lon": 27.4, "mag": 3.8, "depth_km": 4.2, "place": "Akhisar (Manisa)", "time_tr": "18.12 15:12"}],
        "Son 24 saatte Türkiye'de 8 deprem", "Büyüklüğü 2,5 ve üzeri depremler",
        "Veri: AFAD", brand_news)))
    jobs.append(("match.mp4", lambda p: render_match_flow_reel(
        p, "Galatasaray", "Fenerbahçe", 2, 1, "Trendyol Süper Lig", [
            {"minute": "23'", "player": "Icardi", "side": "home", "tag": " (pen.)"},
            {"minute": "45'+2'", "player": "Dzeko", "side": "away", "tag": ""},
            {"minute": "67'", "player": "Mertens", "side": "home", "tag": ""}],
        brand_sport, home_color="f4a300", away_color="#0b1f5c", date_str="19 Aralık 2026")))
    jobs.append(("match_late.mp4", lambda p: render_match_flow_reel(
        p, "Beşiktaş", "Trabzonspor", 3, 3, "Trendyol Süper Lig", [
            {"minute": "5'", "player": "Muçi", "side": "away", "tag": ""},
            {"minute": "12'", "player": "Cenk Tosun", "side": "home", "tag": ""},
            {"minute": "14'", "player": "Rafa Silva", "side": "home", "tag": " (pen.)"},
            {"minute": "16'", "player": "Abdülkadir Ömür", "side": "away", "tag": ""},
            {"minute": "88'", "player": "Muhammed Kerem Aktürkoğlu", "side": "home", "tag": ""},
            {"minute": "90+3", "player": "Bakasetas", "side": "away", "tag": " (k.k.)"}],
        brand_sport, home_color="111111", away_color=None, date_str="19.12.2026")))
    jobs.append(("match_00.mp4", lambda p: render_match_flow_reel(
        p, "Kasımpaşa", "Konyaspor", 0, 0, "Trendyol Süper Lig", [], brand_sport)))
    teams = [("Galatasaray", 15, 11, 3, 1, 25, 36), ("Fenerbahçe", 15, 10, 4, 1, 22, 34),
             ("Beşiktaş", 15, 9, 3, 3, 12, 30), ("Trabzonspor", 15, 8, 4, 3, 8, 28),
             ("Başakşehir", 15, 7, 5, 3, 6, 26), ("Samsunspor", 15, 7, 3, 5, 4, 24),
             ("Eyüpspor", 15, 6, 5, 4, 3, 23), ("Göztepe", 15, 6, 4, 5, 2, 22),
             ("Kasımpaşa", 15, 5, 6, 4, 1, 21), ("Konyaspor", 15, 5, 5, 5, 0, 20),
             ("Alanyaspor", 15, 5, 4, 6, -2, 19), ("Antalyaspor", 15, 4, 6, 5, -3, 18),
             ("Gaziantep FK", 15, 4, 5, 6, -4, 17), ("Rizespor", 15, 4, 4, 7, -6, 16),
             ("Sivasspor", 15, 3, 6, 6, -8, 15), ("Kayserispor", 15, 3, 4, 8, -11, 13),
             ("Fatih Karagümrük", 15, 2, 5, 8, -14, 11), ("Yukatel Adana Demirspor", 15, 1, 4, 10, -20, 7)]
    st_rows = [{"pos": str(i + 1), "team": t[0], "p": str(t[1]), "w": str(t[2]), "d": str(t[3]),
                "l": str(t[4]), "gd": ("+" if t[5] > 0 else "") + str(t[5]), "pts": str(t[6])}
               for i, t in enumerate(teams)]
    # Not: demo verisinde O/G/B/M sütunları basit; W-D-L sırası (t[2], t[3], t[4])
    for r_, t in zip(st_rows, teams):
        r_["w"], r_["d"], r_["l"] = str(t[2]), str(t[3]), str(t[4])
    jobs.append(("standings.mp4", lambda p: render_standings_reel(
        p, st_rows, "Süper Lig puan durumu", "15. hafta sonrası",
        "Veri: ESPN", brand_sport, highlight=("galatasaray", "Trabzon"))))

    for name, fn in jobs:
        t0 = time.time()
        fn(out_dir / name)
        print(f"{name}: {time.time() - t0:.1f} sn")
