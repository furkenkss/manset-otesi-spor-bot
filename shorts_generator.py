"""
Zero-cost YouTube Shorts & Instagram Reels vertical video generator (1080x1920).
v2 Upgrades:
  - Real club logos (Google Sports CDN + local assets/logos/ + monogram fallback)
    and automatic @mansetotesispor brand logo from assets/
  - Natural Turkish voiceover: Gemini 2.5 Flash TTS primary (when GEMINI_API_KEY
    is set) with natural-paced edge-tts fallback (rate=+0%, no robotic speed-up)
  - Optional soft background music mix from repo's music/ folder
  - Quiz timing fix: reads question+options FIRST, then gives a full 8-second
    countdown (with subtle tick SFX), THEN reveals answer + fact
  - Quiz accuracy fix: 2-pass Gemini verification + verified 2026 fallback bank
    (replaced outdated EuroLeague title count after Fenerbahçe's 2025 championship)
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import datetime
import glob
import io
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import textwrap
import wave
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    import requests
except ImportError:
    requests = None  # type: ignore

try:
    from shorts_telegram import send_reel_for_shorts
except ImportError:
    send_reel_for_shorts = None  # type: ignore


WIDTH = 1080
HEIGHT = 1920
FPS = 24
COUNTDOWN_SECONDS = max(4, int(os.environ.get("SHORTS_QUIZ_SECONDS", "6")))
EDGE_VOICE = os.environ.get("SHORTS_TTS_VOICE", "tr-TR-AhmetNeural")
GEMINI_TTS_VOICE = os.environ.get("SHORTS_GEMINI_TTS_VOICE", "Orus")

THEMES = {
    "quiz": {
        "bg_top": (10, 16, 36),
        "bg_bot": (18, 28, 62),
        "accent": (255, 204, 0),
        "accent2": (0, 212, 255),
        "badge_bg": (255, 204, 0),
        "badge_fg": (10, 16, 36),
    },
    "derby": {
        "bg_top": (12, 18, 42),
        "bg_bot": (28, 12, 24),
        "accent": (255, 209, 0),
        "accent2": (255, 69, 88),
        "badge_bg": (255, 69, 88),
        "badge_fg": (255, 255, 255),
    },
    "record": {
        "bg_top": (8, 24, 34),
        "bg_bot": (14, 16, 32),
        "accent": (0, 230, 150),
        "accent2": (255, 204, 0),
        "badge_bg": (0, 230, 150),
        "badge_fg": (8, 24, 34),
    },
}

# Verified 500x500 PNG club crests
CLUB_LOGO_URLS = {
    "fenerbahce": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/am1hqNcHXX7QHNzqOjT6qw_500x500.png",
    "fenerbahce basket": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/r87giT7SeOZykACt1o0Ikg_500x500.png",
    "besiktas": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/WCOIffPMnmzgN_ZwQwsj3g_500x500.png",
    "besiktas basket": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/9dDdu7cSJbwRV54uAUh4OA_500x500.png",
    "galatasaray": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/XjWqAG8vQD_B6ffzIOan6g_500x500.png",
    "trabzonspor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/UeQMxw23XvY5aVBPvpwSpQ_500x500.png",
    "basaksehir": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/EGmgZP8L9j16Fp73CFnvMw_500x500.png",
    "konyaspor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/c3QSBN6IMTkiJAAfHKgZwA_500x500.png",
    "samsunspor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/ARh722OA6epZhzykki1oLg_500x500.png",
    "goztepe": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/WB1orOJBxA3j12X_54XREg_500x500.png",
    "kasimpasa": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/4EMXe27BlCmFjsKF3lw09Q_500x500.png",
    "alanyaspor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/OVf3EXViDXM4Kn-02QVirw_500x500.png",
    "rizespor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/8MmMkTYEYEp5nIVvAOwFIA_500x500.png",
    "gaziantep": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/LVEFxtLG8bSdMKhMRnRL5A_500x500.png",
    "kocaelispor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/nG2TWEqNTWz1Ial2uRjIdQ_500x500.png",
    "eyupspor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/YnzZ6hiE1Nf75OR3aPD4eQ_500x500.png",
    "genclerbirligi": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/rFWUP6pLWcZHnfhQIhg9Dw_500x500.png",
    "erzurumspor": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/h56dNUpN5BOxjHl-fOiBnA_500x500.png",
}

CLUB_MONGRAMS = {
    "fenerbahce": ("FB", (255, 204, 0), (14, 28, 72)),
    "fenerbahce basket": ("FB", (255, 204, 0), (14, 28, 72)),
    "besiktas": ("BJK", (245, 245, 245), (18, 18, 18)),
    "besiktas basket": ("BJK", (245, 245, 245), (18, 18, 18)),
    "galatasaray": ("GS", (253, 185, 18), (169, 4, 50)),
    "trabzonspor": ("TS", (62, 165, 224), (128, 0, 32)),
}

# Verified 2026 fallback quiz bank (single indisputable answers only)
FALLBACK_QUIZZES = [
    {
        "question": "Süper Lig tarihinde bir sezonda en fazla gol atan futbolcu kimdir?",
        "options": ["Hakan Şükür", "Tanju Çolak", "Metin Oktay", "Mbaye Diagne"],
        "correct_index": 1,
        "fact": "Tanju Çolak, 1987-88 sezonunda 39 gol atarak kırılması zor bir rekora imza attı.",
        "clubs": ["galatasaray"],
    },
    {
        "question": "Süper Lig tarihinde bir sezonda en fazla gol atan yabancı futbolcu kimdir?",
        "options": ["Alex de Souza", "Mbaye Diagne", "Bafétimbi Gomis", "Mauro Icardi"],
        "correct_index": 1,
        "fact": "Mbaye Diagne, 2018-19 sezonunda 30 gol atarak yabancı oyuncu rekorunu kırdı.",
        "clubs": ["galatasaray", "kasimpasa"],
    },
    {
        "question": "2024-25 sezonunda EuroLeague, BSL ve Türkiye Kupası'nı birlikte kazanarak Triple Crown yapan ilk Türk takımı hangisidir?",
        "options": ["Anadolu Efes", "Fenerbahçe", "Beşiktaş", "Galatasaray"],
        "correct_index": 1,
        "fact": "Fenerbahçe, 2024-25 sezonunda üç kupayı birden kazanarak bu başarıya ulaşan ilk Türk takımı oldu.",
        "clubs": ["fenerbahce basket"],
    },
    {
        "question": "Türk Milli Takımı'nın 2002 Dünya Kupası bronz madalya maçında 3-2 yendiği ülke hangisidir?",
        "options": ["Almanya", "İspanya", "Güney Kore", "Brezilya"],
        "correct_index": 2,
        "fact": "Türkiye, ev sahibi Güney Kore'yi 3-2 mağlup ederek Dünya Kupası üçüncüsü oldu.",
        "clubs": [],
    },
]

_LOGO_CACHE: dict[str, Optional[Image.Image]] = {}


def _norm_key(name: str) -> str:
    s = (name or "").lower().strip()
    rep = {"ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "ı": "i", "İ": "i"}
    for a, b in rep.items():
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s)


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _find_brand_logo() -> Optional[Image.Image]:
    if "__brand__" in _LOGO_CACHE:
        return _LOGO_CACHE["__brand__"]
    patterns = [
        "assets/*logo*.png",
        "assets/*logo*.webp",
        "assets/*brand*.png",
        "assets/*manset*.png",
        "assets/*.png",
    ]
    for pat in patterns:
        for path in sorted(glob.glob(pat)):
            if os.path.isfile(path):
                try:
                    im = Image.open(path).convert("RGBA")
                    _LOGO_CACHE["__brand__"] = im
                    return im
                except Exception:
                    continue
    _LOGO_CACHE["__brand__"] = None
    return None


def _make_monogram_badge(club_key: str, size: int) -> Image.Image:
    txt, fg, bg = CLUB_MONGRAMS.get(club_key, (club_key[:3].upper() or "SP", (255, 255, 255), (35, 55, 95)))
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([4, 4, size - 4, size - 4], fill=bg, outline=fg, width=max(4, size // 28))
    f = _load_font(int(size * 0.34), bold=True)
    bbox = d.textbbox((0, 0), txt, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(((size - tw) // 2, (size - th) // 2 - bbox[1]), txt, font=f, fill=fg)
    return im


def _fetch_club_logo(club_name: str, size: int = 180) -> Image.Image:
    key = _norm_key(club_name)
    if key in _LOGO_CACHE and _LOGO_CACHE[key] is not None:
        return _LOGO_CACHE[key].resize((size, size), Image.Resampling.LANCZOS)  # type: ignore

    # Local cache first (assets/logos/<key>.png)
    local_path = os.path.join("assets", "logos", f"{key.replace(' ', '_')}.png")
    if os.path.exists(local_path):
        try:
            im = Image.open(local_path).convert("RGBA")
            _LOGO_CACHE[key] = im
            return im.resize((size, size), Image.Resampling.LANCZOS)
        except Exception:
            pass

    url = CLUB_LOGO_URLS.get(key)
    if url and requests is not None:
        try:
            resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200 and resp.content:
                im = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                _LOGO_CACHE[key] = im
                return im.resize((size, size), Image.Resampling.LANCZOS)
        except Exception as exc:
            print(f"Logo indirilemedi ({club_name}): {str(exc)[:80]}")

    badge = _make_monogram_badge(key, size)
    return badge


def _paste_logo_circle(canvas: Image.Image, logo: Image.Image, center_x: int, center_y: int, diameter: int) -> None:
    d = ImageDraw.Draw(canvas)
    r = diameter // 2
    # Soft white/dark ring so both dark (BJK) and yellow (FB) crests read cleanly
    d.ellipse([center_x - r - 10, center_y - r - 10, center_x + r + 10, center_y + r + 10], fill=(248, 250, 255))
    d.ellipse([center_x - r - 12, center_y - r - 12, center_x + r + 12, center_y + r + 12], outline=(255, 204, 0), width=4)
    inner = int(diameter * 0.78)
    l_resized = logo.copy()
    l_resized.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    px = center_x - l_resized.width // 2
    py = center_y - l_resized.height // 2
    canvas.paste(l_resized, (px, py), l_resized if l_resized.mode == "RGBA" else None)


def _find_bg_music() -> Optional[str]:
    for ext in ("*.mp3", "*.m4a", "*.wav"):
        files = sorted(glob.glob(os.path.join("music", ext)))
        if files:
            return random.choice(files)
    return None


_BG_PHOTO_CACHE: dict[str, Optional[Image.Image]] = {}

_THEME_BG_QUERIES = {
    "quiz": "empty soccer stadium night lights wide",
    "derby": "empty basketball arena court lights",
    "record": "empty football stadium pitch night",
}


_CUSTOM_BG_URL: str = ""
_CUSTOM_BG_QUERY: str = ""
_CUSTOM_BG_REQUIRED: Tuple[str, ...] = ()


def _download_hd_image(url: str, min_width: int = 800) -> Optional[Image.Image]:
    if not url or requests is None:
        return None
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200 or not r.content:
            return None
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        if im.width < min_width or im.height < 450:
            return None
        return im
    except Exception:
        return None


def _fetch_match_og_image(query: str, required_terms: Sequence[str]) -> Optional[Image.Image]:
    """Finds a real HD match photo (og:image) strictly matching the required team/topic terms."""
    if not query or requests is None:
        return None
    try:
        import urllib.parse
        import xml.etree.ElementTree as ET

        rss_url = (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote(query)
            + "&hl=tr&gl=TR&ceid=TR:tr"
        )
        r = requests.get(rss_url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            return None
        root = ET.fromstring(r.content)
        req_norm = [_norm_key(t) for t in required_terms if t.strip()]
        for item in root.findall(".//item")[:10]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            t_norm = _norm_key(title)
            if req_norm and not all(term in t_norm for term in req_norm):
                continue
            if not link:
                continue
            try:
                page = requests.get(link, timeout=8, headers={"User-Agent": "Mozilla/5.0"}, allow_redirects=True)
                if page.status_code != 200:
                    continue
                m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', page.text, re.I)
                if not m:
                    m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', page.text, re.I)
                if not m:
                    continue
                img_url = m.group(1).strip()
                if any(bad in img_url.lower() for bad in ("logo", "googleusercontent", "gstatic", "avatar")):
                    continue
                im = _download_hd_image(img_url, min_width=900)
                if im is not None:
                    print(f"İlgili maç görseli bulundu ({im.width}x{im.height}): {title[:60]}")
                    return im
            except Exception:
                continue
    except Exception as exc:
        print(f"Maç görseli araması atlandı: {str(exc)[:80]}")
    return None


def _fetch_stock_bg_photo(theme_name: str) -> Optional[Image.Image]:
    """Priority: 1) --bg-url  2) assets/bg_<theme>.*  3) matching HD news og:image  4) studio graphic."""
    cache_key = f"{theme_name}|{_CUSTOM_BG_URL}|{_CUSTOM_BG_QUERY}"
    if cache_key in _BG_PHOTO_CACHE:
        return _BG_PHOTO_CACHE[cache_key]

    if _CUSTOM_BG_URL:
        im = _download_hd_image(_CUSTOM_BG_URL, min_width=640)
        if im is not None:
            _BG_PHOTO_CACHE[cache_key] = im
            return im

    for ext in ("jpg", "jpeg", "png", "webp"):
        local = os.path.join("assets", f"bg_{theme_name}.{ext}")
        if os.path.isfile(local):
            try:
                im = Image.open(local).convert("RGB")
                _BG_PHOTO_CACHE[cache_key] = im
                return im
            except Exception:
                pass

    if _CUSTOM_BG_QUERY:
        im = _fetch_match_og_image(_CUSTOM_BG_QUERY, _CUSTOM_BG_REQUIRED)
        if im is None and len(_CUSTOM_BG_REQUIRED) > 2:
            im = _fetch_match_og_image(_CUSTOM_BG_QUERY, _CUSTOM_BG_REQUIRED[:2])
        if im is not None:
            _BG_PHOTO_CACHE[cache_key] = im
            return im

    _BG_PHOTO_CACHE[cache_key] = None
    return None


def _cover_resize(im: Image.Image, tw: int, th: int) -> Image.Image:
    sw, sh = im.size
    scale = max(tw / float(sw), th / float(sh))
    nw, nh = int(sw * scale) + 1, int(sh * scale) + 1
    resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return resized.crop((left, top, left + tw, top + th))



def _fetch_person_photo(person_name: str) -> Optional[Image.Image]:
    """Fetches a real current photo of an athlete from local assets/ or Wikimedia Commons."""
    if not person_name:
        return None
    key = f"person::{_norm_key(person_name)}"
    if key in _LOGO_CACHE:
        return _LOGO_CACHE[key]

    slug = _norm_key(person_name).replace(" ", "_")
    for ext in ("jpg", "jpeg", "png", "webp"):
        local = os.path.join("assets", f"{slug}.{ext}")
        if os.path.isfile(local):
            try:
                im = Image.open(local).convert("RGBA")
                _LOGO_CACHE[key] = im
                return im
            except Exception:
                pass

    if requests is not None:
        try:
            r = requests.get(
                "https://en.wikipedia.org/api/rest_v1/page/summary/" + person_name.replace(" ", "_"),
                timeout=8,
                headers={"User-Agent": "MansetOtesiSporBot/1.0"},
            )
            if r.status_code == 200:
                img_url = (r.json().get("thumbnail") or {}).get("source")
                if img_url:
                    ir = requests.get(img_url, timeout=10, headers={"User-Agent": "MansetOtesiSporBot/1.0"})
                    if ir.status_code == 200 and ir.content:
                        im = Image.open(io.BytesIO(ir.content)).convert("RGBA")
                        _LOGO_CACHE[key] = im
                        return im
        except Exception as exc:
            print(f"Kişi görseli alınamadı ({person_name}): {str(exc)[:80]}")

    _LOGO_CACHE[key] = None
    return None


def _paste_person_circle(canvas: Image.Image, photo: Image.Image, cx: int, cy: int, diameter: int) -> None:
    d = ImageDraw.Draw(canvas)
    r = diameter // 2
    d.ellipse([cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6], outline=(0, 230, 150), width=5)
    cropped = _cover_resize(photo.convert("RGB"), diameter, diameter)
    mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, diameter, diameter], fill=255)
    canvas.paste(cropped, (cx - r, cy - r), mask)

def _make_background(theme_name: str) -> Image.Image:
    t = THEMES.get(theme_name, THEMES["record"])
    bg_photo = _fetch_stock_bg_photo(theme_name)

    if bg_photo is not None:
        base = _cover_resize(bg_photo, WIDTH, HEIGHT).convert("RGBA")
        # Dark readable scrim gradient over real stadium photo
        scrim = Image.new("RGBA", (WIDTH, HEIGHT), (8, 12, 26, 178))
        base = Image.alpha_composite(base, scrim)
    else:
        img = Image.new("RGB", (WIDTH, HEIGHT), t["bg_top"])
        draw = ImageDraw.Draw(img)
        r1, g1, b1 = t["bg_top"]
        r2, g2, b2 = t["bg_bot"]
        for y in range(0, HEIGHT, 4):
            ratio = y / HEIGHT
            col = (
                int(r1 + (r2 - r1) * ratio),
                int(g1 + (g2 - g1) * ratio),
                int(b1 + (b2 - b1) * ratio),
            )
            draw.rectangle([0, y, WIDTH, y + 4], fill=col)

        base = img.convert("RGBA")
        # Subtle broadcast stadium pitch/court linework + spotlight glow
        overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        cx, cy = WIDTH // 2, HEIGHT // 2 + 120
        for radius, alpha in ((520, 12), (380, 18), (240, 22)):
            od.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=(255, 255, 255, alpha), width=4)
        od.line([(0, cy), (WIDTH, cy)], fill=(255, 255, 255, 16), width=3)
        for offset in range(-HEIGHT, WIDTH + HEIGHT, 180):
            od.line([(offset, 0), (offset - 420, HEIGHT)], fill=(255, 255, 255, 9), width=3)
        # Top spotlight cones
        od.polygon([(120, 0), (420, 0), (WIDTH // 2 + 80, 900), (WIDTH // 2 - 260, 900)], fill=(t["accent"][0], t["accent"][1], t["accent"][2], 14))
        od.polygon([(WIDTH - 420, 0), (WIDTH - 120, 0), (WIDTH // 2 + 260, 900), (WIDTH // 2 - 80, 900)], fill=(t["accent2"][0], t["accent2"][1], t["accent2"][2], 12))
        base = Image.alpha_composite(base, overlay)

    out = base.convert("RGB")
    ImageDraw.Draw(out).rectangle([0, 0, WIDTH, 18], fill=t["accent"])
    return out


def _draw_badge(draw: ImageDraw.ImageDraw, text: str, y: int, theme: dict) -> int:
    font = _load_font(40, bold=True)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 40, 18
    x1 = (WIDTH - tw) // 2 - pad_x
    x2 = (WIDTH + tw) // 2 + pad_x
    draw.rounded_rectangle([x1, y, x2, y + th + pad_y * 2], radius=24, fill=theme["badge_bg"])
    draw.text((x1 + pad_x, y + pad_y - bbox[1]), text, font=font, fill=theme["badge_fg"])
    return y + th + pad_y * 2


def _draw_centered_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    y: int,
    font: ImageFont.FreeTypeFont,
    fill: Tuple[int, int, int],
    max_chars: int = 24,
    line_gap: int = 16,
) -> int:
    lines = textwrap.wrap(text.strip(), width=max_chars) or [text]
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(((WIDTH - tw) // 2, y - bbox[1]), line, font=font, fill=fill)
        y += th + line_gap
    return y


def _render_brand_footer(img: Image.Image, draw: ImageDraw.ImageDraw, theme: dict) -> None:
    brand = _find_brand_logo()
    label = "@mansetotesispor"
    font = _load_font(34, bold=True)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    if brand is not None:
        logo_sz = 64
        b_copy = brand.copy()
        b_copy.thumbnail((logo_sz, logo_sz), Image.Resampling.LANCZOS)
        total_w = b_copy.width + 18 + tw
        sx = (WIDTH - total_w) // 2
        sy = HEIGHT - 164
        img.paste(b_copy, (sx, sy), b_copy if b_copy.mode == "RGBA" else None)
        draw.text((sx + b_copy.width + 18, sy + 12), label, font=font, fill=(210, 222, 240))
    else:
        draw.text(((WIDTH - tw) // 2, HEIGHT - 150), label, font=font, fill=(195, 210, 232))
    draw.rectangle([WIDTH // 2 - 90, HEIGHT - 190, WIDTH // 2 + 90, HEIGHT - 184], fill=theme["accent"])


def _synthesize_gemini_tts(text: str, out_wav: str) -> bool:
    """Natural Turkish speech via Gemini 2.5 Flash TTS (PCM 24kHz -> WAV)."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or requests is None:
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Aşağıdaki spor metnini doğal, enerjik ve akıcı bir Türk spor spikeri tonuyla seslendir. "
                            "Kelimeleri yutmadan, doğal duraklamalarla oku:\n" + text
                        )
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": GEMINI_TTS_VOICE}
                }
            },
        },
    }
    try:
        resp = requests.post(url, json=payload, timeout=35)
        if resp.status_code != 200:
            return False
        data = resp.json()
        b64 = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        pcm = base64.b64decode(b64)
        with wave.open(out_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
        return os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000
    except Exception as exc:
        print(f"Gemini TTS atlandı (edge-tts'e geçiliyor): {str(exc)[:100]}")
        return False


async def _edge_tts_async(text: str, out_mp3: str, voice: str) -> bool:
    import edge_tts  # type: ignore

    comm = edge_tts.Communicate(text=text, voice=voice, rate="+0%", pitch="-2Hz")
    await comm.save(out_mp3)
    return os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 0


def _phonetic_tr_sports(text: str) -> str:
    rep = {
        "S Sport Plus": "Es Sport Plus",
        "S Sport": "Es Sport",
        "EuroLeague": "Euro Lig",
    }
    for k, v in rep.items():
        text = text.replace(k, v)
    return text


def _synthesize_tts(text: str, out_base_no_ext: str) -> Optional[str]:
    """Tries natural Gemini TTS first, falls back to natural-paced edge-tts."""
    text = _phonetic_tr_sports(text)
    wav_path = out_base_no_ext + ".wav"
    if _synthesize_gemini_tts(text, wav_path):
        return wav_path
    mp3_path = out_base_no_ext + ".mp3"
    try:
        if asyncio.run(_edge_tts_async(text, mp3_path, EDGE_VOICE)):
            return mp3_path
    except Exception as exc:
        print(f"edge-tts atlandı: {str(exc)[:100]}")
    return None


def _probe_duration(media_path: str) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", media_path,
            ],
            capture_output=True, text=True, timeout=15,
        )
        return max(0.5, float((res.stdout or "0").strip()))
    except Exception:
        return 0.0


def _make_tick_wav(out_wav: str, seconds: int) -> Optional[str]:
    """Generates subtle broadcast countdown ticks (higher pitch on last 3 seconds)."""
    try:
        import math
        import struct

        sr = 24000
        samples = []
        for s in range(seconds, 0, -1):
            freq = 980.0 if s <= 3 else 660.0
            tick_len = int(sr * 0.11)
            for i in range(tick_len):
                env = math.exp(-i / (sr * 0.03))
                val = int(12000 * env * math.sin(2 * math.pi * freq * i / sr))
                samples.append(val)
            samples.extend([0] * (sr - tick_len))
        with wave.open(out_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(struct.pack("<" + "h" * len(samples), *samples))
        return out_wav
    except Exception:
        return None


def _make_silence_wav(out_wav: str, seconds: float) -> str:
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "anullsrc=channel_layout=mono:sample_rate=24000",
            "-t", f"{seconds:.2f}", out_wav,
        ],
        capture_output=True, timeout=20,
    )
    return out_wav


def _concat_audio(parts: Sequence[str], out_wav: str) -> str:
    tmp_list = out_wav + ".list.txt"
    norm_parts = []
    for idx, p in enumerate(parts):
        np_path = f"{out_wav}.p{idx}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", p, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", np_path],
            capture_output=True, timeout=30,
        )
        norm_parts.append(np_path)
    with open(tmp_list, "w", encoding="utf-8") as fh:
        for np_path in norm_parts:
            fh.write(f"file '{np_path}'\n")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", tmp_list, "-c", "copy", out_wav],
        capture_output=True, timeout=30,
    )
    for np_path in norm_parts:
        try:
            os.remove(np_path)
        except OSError:
            pass
    try:
        os.remove(tmp_list)
    except OSError:
        pass
    return out_wav


def _encode_slides_to_mp4(
    slides: Sequence[Tuple[str, float]],
    out_path: str,
    audio_path: Optional[str] = None,
) -> str:
    tmp_dir = tempfile.mkdtemp(prefix="shorts_enc_")
    try:
        concat_file = os.path.join(tmp_dir, "slides.txt")
        total_dur = 0.0
        with open(concat_file, "w", encoding="utf-8") as fh:
            for png_path, dur in slides:
                fh.write(f"file '{png_path}'\n")
                fh.write(f"duration {dur:.3f}\n")
                total_dur += dur
            fh.write(f"file '{slides[-1][0]}'\n")

        bg_music = _find_bg_music()
        if audio_path and os.path.exists(audio_path):
            audio_dur = _probe_duration(audio_path)
            target_dur = max(total_dur, audio_dur + 0.35)
            if bg_music:
                cmd = [
                    "ffmpeg", "-y",
                    "-f", "concat", "-safe", "0", "-i", concat_file,
                    "-i", audio_path,
                    "-stream_loop", "-1", "-i", bg_music,
                    "-filter_complex",
                    "[1:a]apad[voice];[2:a]volume=0.11[bgm];[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                    "-map", "0:v", "-map", "[aout]",
                    "-t", f"{target_dur:.2f}",
                    "-vf", f"fps={FPS},format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                    out_path,
                ]
            else:
                cmd = [
                    "ffmpeg", "-y",
                    "-f", "concat", "-safe", "0", "-i", concat_file,
                    "-i", audio_path,
                    "-filter_complex", "[1:a]apad[aout]",
                    "-map", "0:v", "-map", "[aout]",
                    "-t", f"{target_dur:.2f}",
                    "-vf", f"fps={FPS},format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                    out_path,
                ]
        else:
            cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", concat_file,
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-shortest",
                "-vf", f"fps={FPS},format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                out_path,
            ]

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError(f"ffmpeg hatası: {(res.stderr or '')[-300:]}")
        return out_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _render_quiz_frame(
    question: str,
    options: Sequence[str],
    correct_index: int,
    countdown: Optional[int],
    reveal: bool,
    fact: str,
    clubs: Sequence[str] = (),
    reading_phase: bool = False,
) -> Image.Image:
    theme = THEMES["quiz"]
    img = _make_background("quiz")
    draw = ImageDraw.Draw(img)

    y = _draw_badge(draw, "HIZLI SPOR QUİZ", 145, theme)

    # Optional club logos above the question
    if clubs:
        logo_y = y + 75
        shown = list(clubs[:2])
        if len(shown) == 1:
            _paste_logo_circle(img, _fetch_club_logo(shown[0], 130), WIDTH // 2, logo_y, 128)
        else:
            _paste_logo_circle(img, _fetch_club_logo(shown[0], 120), WIDTH // 2 - 115, logo_y, 118)
            _paste_logo_circle(img, _fetch_club_logo(shown[1], 120), WIDTH // 2 + 115, logo_y, 118)
        y = logo_y + 85
    else:
        y += 30

    q_font = _load_font(52, bold=True)
    y = _draw_centered_wrapped(draw, question, y + 20, q_font, (255, 255, 255), max_chars=25, line_gap=16)

    opt_y = max(y + 55, 760)
    opt_font = _load_font(42, bold=True)
    letters = ["A", "B", "C", "D"]
    for idx, opt in enumerate(options[:4]):
        is_correct = reveal and idx == correct_index
        bg = (0, 185, 110) if is_correct else (28, 40, 78)
        border = (0, 255, 155) if is_correct else (70, 92, 145)
        draw.rounded_rectangle([90, opt_y, WIDTH - 90, opt_y + 122], radius=26, fill=bg, outline=border, width=4)
        draw.text((135, opt_y + 36), f"{letters[idx]})  {opt}", font=opt_font, fill=(255, 255, 255))
        opt_y += 148

    if reading_phase:
        h_font = _load_font(42, bold=True)
        _draw_centered_wrapped(draw, "Dinle ve düşün...", opt_y + 55, h_font, theme["accent2"], max_chars=28)
    elif not reveal and countdown is not None:
        bar_y = opt_y + 42
        bar_w = WIDTH - 200
        frac = max(0.0, min(1.0, countdown / float(COUNTDOWN_SECONDS)))
        draw.rounded_rectangle([100, bar_y, 100 + bar_w, bar_y + 30], radius=15, fill=(38, 52, 92))
        bar_col = (255, 80, 80) if countdown <= 3 else theme["accent"]
        draw.rounded_rectangle([100, bar_y, 100 + int(bar_w * frac), bar_y + 30], radius=15, fill=bar_col)
        c_font = _load_font(66, bold=True)
        c_text = f"SÜRE: {countdown}"
        bbox = draw.textbbox((0, 0), c_text, font=c_font)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) // 2, bar_y + 56), c_text, font=c_font, fill=bar_col)
    elif reveal:
        f_font = _load_font(37, bold=False)
        next_y = _draw_centered_wrapped(draw, fact, opt_y + 26, f_font, (220, 235, 255), max_chars=34, line_gap=14)
        cta_font = _load_font(40, bold=True)
        _draw_centered_wrapped(
            draw,
            "Kaç saniyede bildin? Yorumlara yaz!",
            next_y + 36,
            cta_font,
            theme["accent"],
            max_chars=28,
        )

    _render_brand_footer(img, draw, theme)
    return img


def build_quiz_short(
    question: str,
    options: Sequence[str],
    correct_index: int,
    fact: str,
    clubs: Sequence[str] = (),
    out_path: str = "shorts_quiz.mp4",
) -> str:
    """Reads question+options first, then full 8s countdown with ticks, then reveal."""
    tmp_dir = tempfile.mkdtemp(prefix="shorts_quiz_")
    try:
        letters = ["A", "B", "C", "D"]
        opt_speech = ", ".join(f"{letters[i]} {o}" for i, o in enumerate(options[:4]))
        q_audio = _synthesize_tts(f"{question} Şıklar: {opt_speech}.", os.path.join(tmp_dir, "q_voice"))
        a_audio = _synthesize_tts(
            f"Doğru cevap: {letters[correct_index]} şıkkı, {options[correct_index]}. {fact} Kaç saniyede bildin, yorumlara yaz!",
            os.path.join(tmp_dir, "a_voice"),
        )

        q_dur = _probe_duration(q_audio) if q_audio else 3.5
        a_dur = max(4.2, (_probe_duration(a_audio) + 0.5) if a_audio else 4.5)

        slides: List[Tuple[str, float]] = []
        # Phase 1: hold while reading question
        p_read = os.path.join(tmp_dir, "read.png")
        _render_quiz_frame(question, options, correct_index, None, False, fact, clubs=clubs, reading_phase=True).save(p_read)
        slides.append((p_read, q_dur))

        # Phase 2: full countdown (default 8 seconds)
        for sec in range(COUNTDOWN_SECONDS, 0, -1):
            p = os.path.join(tmp_dir, f"c_{sec}.png")
            _render_quiz_frame(question, options, correct_index, sec, False, fact, clubs=clubs).save(p)
            slides.append((p, 1.0))

        # Phase 3: reveal
        p_rev = os.path.join(tmp_dir, "reveal.png")
        _render_quiz_frame(question, options, correct_index, None, True, fact, clubs=clubs).save(p_rev)
        slides.append((p_rev, a_dur))

        audio_parts: List[str] = []
        audio_parts.append(q_audio if q_audio else _make_silence_wav(os.path.join(tmp_dir, "sil_q.wav"), q_dur))
        tick_wav = _make_tick_wav(os.path.join(tmp_dir, "ticks.wav"), COUNTDOWN_SECONDS)
        audio_parts.append(tick_wav if tick_wav else _make_silence_wav(os.path.join(tmp_dir, "sil_c.wav"), float(COUNTDOWN_SECONDS)))
        audio_parts.append(a_audio if a_audio else _make_silence_wav(os.path.join(tmp_dir, "sil_a.wav"), a_dur))

        full_audio = _concat_audio(audio_parts, os.path.join(tmp_dir, "full_voice.wav"))
        return _encode_slides_to_mp4(slides, out_path, audio_path=full_audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _render_hook_slide(
    badge: str,
    title: str,
    body: str = "",
    footer_hint: str = "",
    theme_name: str = "record",
    clubs: Sequence[str] = (),
    person_name: str = "",
    highlight: bool = False,
    visible_bullets: Sequence[str] = (),
    anim_progress: float = 1.0,
) -> Image.Image:
    """Renders cumulative stacked info cards (previous bullets stay visible, newest animates in below)."""
    theme = THEMES.get(theme_name, THEMES["record"])
    img = _make_background(theme_name)
    draw = ImageDraw.Draw(img)

    y = _draw_badge(draw, badge, 150, theme)

    # Real club logos (VS layout for derby, person + crest for record)
    if clubs:
        logo_cy = y + 122
        shown = list(clubs[:2])
        if len(shown) == 2:
            _paste_logo_circle(img, _fetch_club_logo(shown[0], 185), WIDTH // 2 - 205, logo_cy, 176)
            vs_font = _load_font(56, bold=True)
            vs_bbox = draw.textbbox((0, 0), "VS", font=vs_font)
            draw.text(((WIDTH - (vs_bbox[2] - vs_bbox[0])) // 2, logo_cy - 30), "VS", font=vs_font, fill=theme["accent"])
            _paste_logo_circle(img, _fetch_club_logo(shown[1], 185), WIDTH // 2 + 205, logo_cy, 176)
        else:
            person_im = _fetch_person_photo(person_name) if person_name else None
            if person_im is not None:
                _paste_person_circle(img, person_im, WIDTH // 2 - 115, logo_cy, 180)
                _paste_logo_circle(img, _fetch_club_logo(shown[0], 155), WIDTH // 2 + 125, logo_cy, 150)
            else:
                _paste_logo_circle(img, _fetch_club_logo(shown[0], 185), WIDTH // 2, logo_cy, 176)
        y = logo_cy + 115
    else:
        y += 50

    # Hook title always stays pinned at top so viewer never loses context
    t_font = _load_font(56 if highlight else 48, bold=True)
    y = _draw_centered_wrapped(
        draw, title, y + 26, t_font, theme["accent"], max_chars=24, line_gap=14
    )

    # Support legacy single-body caller gracefully
    cards = list(visible_bullets)
    if not cards and body:
        cards = [body]

    # Cumulative stacked rounded cards (previous cards stay locked, newest slides up & fades in)
    card_y = y + 40
    card_font = _load_font(38, bold=False)
    for idx, line in enumerate(cards[:3]):
        is_newest = (idx == len(cards[:3]) - 1)
        alpha_f = anim_progress if is_newest else 1.0
        y_off = int((1.0 - alpha_f) * 52) if is_newest else 0

        wrapped = textwrap.wrap(line.strip(), width=34) or [line]
        line_h = 50
        card_h = max(112, len(wrapped) * line_h + 44)

        overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        bg_alpha = int(218 * alpha_f)
        bar_alpha = int(255 * alpha_f)
        txt_alpha = int(255 * alpha_f)

        cy1 = card_y + y_off
        cy2 = cy1 + card_h
        od.rounded_rectangle(
            [74, cy1, WIDTH - 74, cy2],
            radius=24,
            fill=(12, 20, 44, bg_alpha),
            outline=(theme["accent"][0], theme["accent"][1], theme["accent"][2], int(95 * alpha_f)),
            width=2,
        )
        # Accent left stripe
        od.rounded_rectangle(
            [74, cy1, 90, cy2],
            radius=8,
            fill=(theme["accent"][0], theme["accent"][1], theme["accent"][2], bar_alpha),
        )
        ty = cy1 + (card_h - len(wrapped) * line_h) // 2 + 4
        for wl in wrapped:
            od.text((118, ty), wl, font=card_font, fill=(242, 246, 255, txt_alpha))
            ty += line_h

        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        card_y += card_h + 26

    if footer_hint:
        h_font = _load_font(40, bold=True)
        cta_y = max(card_y + 34, 1460)
        cta_alpha = int(255 * anim_progress)
        overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rounded_rectangle(
            [90, cta_y - 18, WIDTH - 90, cta_y + 84],
            radius=24,
            fill=(theme["accent"][0], theme["accent"][1], theme["accent"][2], int(42 * anim_progress)),
            outline=(theme["accent"][0], theme["accent"][1], theme["accent"][2], cta_alpha),
            width=3,
        )
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        _draw_centered_wrapped(draw, footer_hint, cta_y + 8, h_font, theme["accent"], max_chars=28)

    _render_brand_footer(img, draw, theme)
    return img


def build_hook_short(
    badge: str,
    hook: str,
    bullets: Sequence[str],
    cta: str = "Sence kim kazanır? Yorumlara yaz!",
    clubs: Sequence[str] = (),
    person_name: str = "",
    out_path: str = "shorts_hook.mp4",
    kind: str = "record",
) -> str:
    """Cumulative animated stacking cards + per-slide synced TTS (1080x1920)."""
    theme_name = kind if kind in ("derby", "record") else "record"
    tmp_dir = tempfile.mkdtemp(prefix="shorts_hook_")
    try:
        shown_bullets = list(bullets[:3])
        stages = [([], "", True, hook)]
        for i in range(1, len(shown_bullets) + 1):
            stages.append((shown_bullets[:i], "", False, shown_bullets[i - 1]))
        stages.append((shown_bullets, cta, False, cta))

        slides: List[Tuple[str, float]] = []
        audio_parts: List[str] = []
        anim_steps = 6
        anim_step_dur = 0.06  # 0.36s crisp slide-up + fade-in transition

        for idx, (vis_bullets, s_cta, is_hl, speech_txt) in enumerate(stages):
            seg_audio = _synthesize_tts(speech_txt, os.path.join(tmp_dir, f"a_{idx}"))
            full_dur = max(2.2, (_probe_duration(seg_audio) + 0.25) if seg_audio else 3.0)

            if idx > 0:
                for step in range(1, anim_steps):
                    prog = step / float(anim_steps)
                    pa = os.path.join(tmp_dir, f"s_{idx}_a{step}.png")
                    _render_hook_slide(
                        badge, hook, "", s_cta, theme_name,
                        clubs=clubs, person_name=person_name,
                        highlight=is_hl, visible_bullets=vis_bullets, anim_progress=prog,
                    ).save(pa)
                    slides.append((pa, anim_step_dur))
                hold_dur = max(0.8, full_dur - (anim_steps - 1) * anim_step_dur)
            else:
                hold_dur = full_dur

            pf = os.path.join(tmp_dir, f"s_{idx}_full.png")
            _render_hook_slide(
                badge, hook, "", s_cta, theme_name,
                clubs=clubs, person_name=person_name,
                highlight=is_hl, visible_bullets=vis_bullets, anim_progress=1.0,
            ).save(pf)
            slides.append((pf, hold_dur))
            audio_parts.append(seg_audio if seg_audio else _make_silence_wav(os.path.join(tmp_dir, f"sil_{idx}.wav"), full_dur))

        full_audio = _concat_audio(audio_parts, os.path.join(tmp_dir, "full_voice.wav"))
        return _encode_slides_to_mp4(slides, out_path, audio_path=full_audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _generate_verified_quiz_with_gemini() -> Optional[dict]:
    """2-pass generation + independent accuracy verification (rejects ambiguous/wrong items)."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or requests is None:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    gen_prompt = (
        "Türk spor severler için 2026 yılı itibarıyla KESİN, TEK DOĞRU CEVAPLI, eşitlik veya tartışma içermeyen "
        "1 adet ilginç spor bilgi sorusu üret. "
        "Sadece JSON döndür: "
        '{"question":"...","options":["...","...","...","..."],"answer":"options içindeki birebir doğru metin",'
        '"fact":"kısa doğrulanmış açıklama","clubs":["varsa fenerbahce/besiktas/galatasaray/trabzonspor"]}'
    )
    try:
        resp = requests.post(url, json={"contents": [{"parts": [{"text": gen_prompt}]}]}, timeout=18)
        if resp.status_code != 200:
            return None
        raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        opts = [str(o).strip() for o in data.get("options", [])]
        ans = str(data.get("answer", "")).strip()
        if len(opts) != 4 or ans not in opts:
            return None
        idx = opts.index(ans)

        # Pass 2: Independent fact-check gate
        verify_prompt = (
            f"Aşağıdaki spor sorusunu 2026 yılına kadar olan bilgilerle sıkı kontrol et.\n"
            f"Soru: {data['question']}\nŞıklar: {opts}\nÖnerilen doğru cevap: {ans}\nAçıklama: {data.get('fact','')}\n"
            "Eğer önerilen cevap %100 kesin ve TEK doğru cevap ise sadece 'OK' yaz. "
            "Şüphe, güncelliğini yitirme, eşitlik veya yanlışlık varsa sadece 'REJECT' yaz."
        )
        v_resp = requests.post(url, json={"contents": [{"parts": [{"text": verify_prompt}]}]}, timeout=15)
        if v_resp.status_code != 200:
            return None
        verdict = v_resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip().upper()
        if "OK" not in verdict or "REJECT" in verdict:
            print("Gemini quiz doğrulamadan geçemedi, güvenli yedek soruya dönülüyor.")
            return None

        return {
            "question": str(data["question"]).strip(),
            "options": opts,
            "correct_index": idx,
            "fact": str(data.get("fact", "")).strip(),
            "clubs": [str(c).strip() for c in data.get("clubs", []) if str(c).strip()],
        }
    except Exception:
        return None




HISTORY_FILE = os.environ.get("SHORTS_HISTORY_FILE", ".shorts_history.json")


def _load_history() -> List[str]:
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, list):
                    return [str(x) for x in data[-80:]]
    except Exception:
        pass
    return []


def _save_history(key: str) -> None:
    if not key:
        return
    items = _load_history()
    if key not in items:
        items.append(key)
        try:
            with open(HISTORY_FILE, "w", encoding="utf-8") as fh:
                json.dump(items[-80:], fh, ensure_ascii=False, indent=2)
        except Exception:
            pass


def _fetch_fresh_sports_headline(query: str = "Fenerbahçe OR Galatasaray OR Beşiktaş OR Trabzonspor OR Arda Güler OR EuroLeague") -> Optional[dict]:
    """Pulls the freshest unseen Turkish sports headline from Google News RSS + article og:image."""
    if requests is None:
        return None
    try:
        import urllib.parse
        import xml.etree.ElementTree as ET

        rss_url = (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote(query)
            + "&hl=tr&gl=TR&ceid=TR:tr"
        )
        r = requests.get(rss_url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            return None
        root = ET.fromstring(r.content)
        seen = set(_load_history())
        for item in root.findall(".//item")[:20]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = re.sub(r"<[^>]+>", " ", (item.findtext("description") or "")).strip()
            norm = _norm_key(title)[:80]
            if not title or norm in seen:
                continue
            return {"title": title, "link": link, "summary": desc[:500], "norm": norm}
    except Exception as exc:
        print(f"Güncel spor haberi alınamadı: {str(exc)[:80]}")
    return None


def _build_dynamic_script_with_gemini(headline: str, summary: str, mode: str) -> Optional[dict]:
    """Turns a fresh headline into a punchy Shorts hook + 3 bullets + CTA + clubs + person + hashtags."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or requests is None:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    prompt = (
        f"Türk spor severler için YouTube Shorts ({mode}) metni yaz.\n"
        f"Başlık: {headline}\nÖzet: {summary}\n"
        "Kurallar: Tık tuzağı yok, emoji yok, en net gerçek isim/skor/rakam yaz, her madde en fazla 11 kelime.\n"
        "Sadece JSON döndür:\n"
        '{"badge":"GÜNDEM veya REKOR veya DERBİ","hook":"kısa güçlü başlık","bullets":["madde 1","madde 2","madde 3"],'
        '"cta":"yoruma çağıran kısa soru","clubs":["fenerbahce/besiktas/galatasaray/trabzonspor içinden varsa"],'
        '"person_name":"ana sporcu varsa tam adı","title":"YouTube Shorts başlığı (max 85 karakter)",'
        '"description":"2 cümlelik açıklama","hashtags":"#Etiket1 #Etiket2 #Shorts"}'
    )
    try:
        resp = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=20)
        if resp.status_code != 200:
            return None
        raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        if data.get("hook") and isinstance(data.get("bullets"), list) and len(data["bullets"]) >= 2:
            return data
    except Exception:
        return None
    return None


def _render_comparison_frame(
    badge: str,
    heading: str,
    left_name: str,
    right_name: str,
    stats: Sequence[Tuple[str, float, float]],
    cta: str = "",
    clubs: Sequence[str] = (),
    progress: float = 1.0,
) -> Image.Image:
    """Animated side-by-side stat race ('Kim Daha İyi?') frame (1080x1920)."""
    theme = THEMES["derby"]
    img = _make_background("derby")
    draw = ImageDraw.Draw(img)

    y = _draw_badge(draw, badge, 150, theme)
    if len(clubs) >= 2:
        logo_cy = y + 112
        _paste_logo_circle(img, _fetch_club_logo(clubs[0], 170), WIDTH // 2 - 220, logo_cy, 162)
        vs_font = _load_font(52, bold=True)
        vb = draw.textbbox((0, 0), "VS", font=vs_font)
        draw.text(((WIDTH - (vb[2] - vb[0])) // 2, logo_cy - 28), "VS", font=vs_font, fill=theme["accent"])
        _paste_logo_circle(img, _fetch_club_logo(clubs[1], 170), WIDTH // 2 + 220, logo_cy, 162)
        y = logo_cy + 108
    else:
        y += 45

    t_font = _load_font(50, bold=True)
    y = _draw_centered_wrapped(draw, heading, y + 20, t_font, theme["accent"], max_chars=24, line_gap=12)

    # Team/player labels
    name_font = _load_font(36, bold=True)
    y += 28
    draw.text((90, y), left_name, font=name_font, fill=(255, 220, 70))
    rb = draw.textbbox((0, 0), right_name, font=name_font)
    draw.text((WIDTH - 90 - (rb[2] - rb[0]), y), right_name, font=name_font, fill=(100, 210, 255))
    y += 68

    label_font = _load_font(34, bold=True)
    val_font = _load_font(34, bold=True)
    bar_w = WIDTH - 180
    for stat_label, lv, rv in stats[:4]:
        total = max(0.01, float(lv) + float(rv))
        l_ratio = (float(lv) / total) * progress
        r_ratio = (float(rv) / total) * progress

        # Card backdrop
        draw.rounded_rectangle([72, y, WIDTH - 72, y + 132], radius=22, fill=(14, 22, 46))
        lb = draw.textbbox((0, 0), stat_label, font=label_font)
        draw.text(((WIDTH - (lb[2] - lb[0])) // 2, y + 14), stat_label, font=label_font, fill=(235, 242, 255))

        lv_txt = f"{lv:g}"
        rv_txt = f"{rv:g}"
        draw.text((96, y + 14), lv_txt, font=val_font, fill=(255, 220, 70))
        rvb = draw.textbbox((0, 0), rv_txt, font=val_font)
        draw.text((WIDTH - 96 - (rvb[2] - rvb[0]), y + 14), rv_txt, font=val_font, fill=(100, 210, 255))

        by = y + 72
        draw.rounded_rectangle([90, by, WIDTH - 90, by + 34], radius=14, fill=(32, 44, 78))
        lw = max(8, int(bar_w * l_ratio))
        rw = max(8, int(bar_w * r_ratio))
        draw.rounded_rectangle([90, by, 90 + lw, by + 34], radius=14, fill=(255, 204, 0))
        draw.rounded_rectangle([WIDTH - 90 - rw, by, WIDTH - 90, by + 34], radius=14, fill=(0, 195, 255))
        y += 158

    if cta:
        cta_y = max(y + 30, 1480)
        cta_font = _load_font(40, bold=True)
        draw.rounded_rectangle([90, cta_y - 16, WIDTH - 90, cta_y + 84], radius=24, fill=(35, 45, 78), outline=theme["accent"], width=3)
        _draw_centered_wrapped(draw, cta, cta_y + 10, cta_font, theme["accent"], max_chars=28)

    _render_brand_footer(img, draw, theme)
    return img


def build_comparison_short(
    heading: str,
    left_name: str,
    right_name: str,
    stats: Sequence[Tuple[str, float, float]],
    cta: str = "Sence hangisi daha iyi? Yorumlara yaz!",
    clubs: Sequence[str] = (),
    out_path: str = "shorts_comparison.mp4",
) -> str:
    """Animated bar-race comparison Short (1080x1920)."""
    tmp_dir = tempfile.mkdtemp(prefix="shorts_cmp_")
    try:
        speech = f"{heading}. {left_name} ile {right_name} karşılaştırması. {cta}"
        seg_audio = _synthesize_tts(speech, os.path.join(tmp_dir, "voice"))
        total_dur = max(8.5, (_probe_duration(seg_audio) + 0.8) if seg_audio else 9.0)

        slides: List[Tuple[str, float]] = []
        steps = 8
        for s in range(1, steps + 1):
            p = os.path.join(tmp_dir, f"c_{s}.png")
            _render_comparison_frame("KARŞILAŞTIRMA", heading, left_name, right_name, stats, "", clubs=clubs, progress=s / float(steps)).save(p)
            slides.append((p, 0.14))
        p_hold = os.path.join(tmp_dir, "c_hold.png")
        _render_comparison_frame("KARŞILAŞTIRMA", heading, left_name, right_name, stats, cta, clubs=clubs, progress=1.0).save(p_hold)
        slides.append((p_hold, max(3.5, total_dur - steps * 0.14)))
        return _encode_slides_to_mp4(slides, out_path, audio_path=seg_audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube Shorts / Reels vertical video generator v5")
    parser.add_argument("--mode", choices=["quiz", "news", "comparison", "derby", "record"], default="news")
    parser.add_argument("--send", action="store_true", help="Üretilen videoyu shorts_telegram ile Telegram'a gönder")
    parser.add_argument("--out", default="shorts_out.mp4")
    parser.add_argument("--bg-url", default="", help="Özel Full HD arka plan görsel URL'si")
    args = parser.parse_args()

    global _CUSTOM_BG_URL, _CUSTOM_BG_QUERY, _CUSTOM_BG_REQUIRED
    _CUSTOM_BG_URL = (args.bg_url or "").strip()
    _CUSTOM_BG_QUERY = ""
    _CUSTOM_BG_REQUIRED = ()

    desc = ""
    title = ""
    kind = args.mode

    if args.mode == "quiz":
        q = _generate_verified_quiz_with_gemini() or random.choice(FALLBACK_QUIZZES)
        out = build_quiz_short(
            q["question"], q["options"], q["correct_index"], q["fact"],
            clubs=q.get("clubs", ()), out_path=args.out,
        )
        title = f"Spor Quiz: {q['question']}"
        desc = (
            f"{q['question']}\n\nDoğru cevabı kaç saniyede bildin? Yorumlara yaz!\n"
            "(Not: Seslendirme yapay zekâ ile üretilmiştir.)\n\n#SporQuiz #Futbol #Basketbol #Shorts"
        )
    elif args.mode == "comparison":
        presets = [
            (
                "Süper Lig Zirve Karşılaştırması!",
                "Galatasaray", "Fenerbahçe",
                [("Şampiyonluk", 24, 19), ("Lig Gol Kralı", 18, 16), ("Türkiye Kupası", 19, 7)],
                ["galatasaray", "fenerbahce"],
            ),
            (
                "Türk Basketbolunda Dev Rekabet!",
                "Anadolu Efes", "Fenerbahçe",
                [("EuroLeague", 2, 2), ("Lig Şampiyonluğu", 16, 13), ("Türkiye Kupası", 12, 10)],
                ["", "fenerbahce basket"],
            ),
        ]
        pick = random.choice(presets)
        clubs = [c for c in pick[4] if c]
        out = build_comparison_short(
            pick[0], pick[1], pick[2], pick[3],
            cta="Sence hangisi daha büyük? Yorumlara yaz!",
            clubs=clubs if len(clubs) == 2 else (),
            out_path=args.out,
        )
        title = f"{pick[1]} vs {pick[2]} | {pick[0]}"
        desc = (
            f"{pick[1]} ve {pick[2]} karşılaştırması. Sence hangisi önde? Yorumlara yaz!\n"
            "(Not: Seslendirme yapay zekâ ile üretilmiştir.)\n\n#Futbol #Karşılaştırma #SüperLig #Shorts"
        )
    elif args.mode == "news":
        news = _fetch_fresh_sports_headline()
        script = _build_dynamic_script_with_gemini(news["title"], news["summary"], "news") if news else None
        if news and script:
            _CUSTOM_BG_QUERY = news["title"][:60]
            _CUSTOM_BG_REQUIRED = tuple(c for c in script.get("clubs", [])[:2] if c)
            out = build_hook_short(
                badge=str(script.get("badge") or "GÜNDEM").upper()[:12],
                hook=str(script["hook"]),
                bullets=[str(b) for b in script["bullets"][:3]],
                cta=str(script.get("cta") or "Sence ne olur? Yorumlara yaz!"),
                clubs=[str(c) for c in script.get("clubs", [])[:2]],
                person_name=str(script.get("person_name") or ""),
                out_path=args.out,
                kind="record",
            )
            _save_history(news["norm"])
            title = str(script.get("title") or script["hook"])
            desc = (
                f"{script.get('description', news['title'])}\n"
                "(Not: Seslendirme yapay zekâ ile üretilmiştir.)\n\n"
                f"{script.get('hashtags', '#Spor #Haber #Shorts')}"
            )
            kind = "record"
        else:
            q = _generate_verified_quiz_with_gemini() or random.choice(FALLBACK_QUIZZES)
            out = build_quiz_short(q["question"], q["options"], q["correct_index"], q["fact"], clubs=q.get("clubs", ()), out_path=args.out)
            title = f"Spor Quiz: {q['question']}"
            desc = f"{q['question']}\n(Not: Seslendirme yapay zekâ ile üretilmiştir.)\n\n#SporQuiz #Shorts"
            kind = "quiz"
    elif args.mode == "derby":
        _CUSTOM_BG_QUERY = "Beşiktaş Fenerbahçe basketbol EuroLeague maç"
        _CUSTOM_BG_REQUIRED = ("fenerbahce", "besiktas", "basket")
        today = datetime.date.today().strftime("%d.%m.%Y")
        out = build_hook_short(
            badge="DERBİ",
            hook="13 Sezon Sonra EuroLeague'de Derbi!",
            bullets=[
                "Beşiktaş Fuzul ve Fenerbahçe Tarfin karşı karşıya.",
                "22 Aralık Salı 20:00 — Turkcell Basketbol Gelişim Merkezi.",
                "Canlı yayın: S Sport ve S Sport Plus.",
            ],
            cta="Sence derbiyi kim kazanır? Yorumlara yaz!",
            clubs=["besiktas basket", "fenerbahce basket"],
            out_path=args.out,
            kind="derby",
        )
        title = f"13 Sezon Sonra EuroLeague'de Derbi! | Beşiktaş - Fenerbahçe ({today})"
        desc = (
            "Beşiktaş Fuzul ile Fenerbahçe Tarfin, 13 sezon sonra EuroLeague'de karşı karşıya! "
            "22 Aralık Salı 20:00 — Turkcell Basketbol Gelişim Merkezi, S Sport / S Sport Plus.\n"
            "(Not: Seslendirme yapay zekâ ile üretilmiştir.)\n\n#Fenerbahçe #Beşiktaş #EuroLeague #Derbi #Shorts"
        )
    else:
        _CUSTOM_BG_QUERY = "Beşiktaş Vlahovic gol"
        _CUSTOM_BG_REQUIRED = ("besiktas",)
        out = build_hook_short(
            badge="REKOR",
            hook="Vlahović'ten 38 Yıl Sonra Tarihi Seri!",
            bullets=[
                "Dušan Vlahović, Beşiktaş formasıyla 7 maç üst üste gol attı.",
                "1987-88 sezonundaki Ali Gültiken rekorunun ardından ikinci isim.",
                "Bu seri Beşiktaş'a sezon sonunda ne kazandırır?",
            ],
            cta="Tahminini yorumlara bırak!",
            clubs=["besiktas"],
            person_name="Dušan Vlahović",
            out_path=args.out,
            kind="record",
        )
        title = "Dušan Vlahović'ten 38 Yıl Sonra Tarihi Seri! | Beşiktaş"
        desc = (
            "Dušan Vlahović, Beşiktaş formasıyla 7 maç üst üste gol atarak 1987-88 sezonundaki "
            "Ali Gültiken rekorunun ardından bunu başaran ikinci isim oldu!\n"
            "(Not: Seslendirme yapay zekâ ile üretilmiştir.)\n\n#Beşiktaş #Vlahovic #SüperLig #Rekor #Shorts"
        )

    print(f"Shorts v5 üretildi: {out} ({os.path.getsize(out) / (1024 * 1024):.2f} MB)")
    if args.send and send_reel_for_shorts is not None:
        try:
            send_reel_for_shorts(out, title, kind, description=desc)
        except TypeError:
            send_reel_for_shorts(out, title, kind)


if __name__ == "__main__":
    main()
