"""
YouTube Shorts dikey video üreticisi (1080x1920, sıfır maliyet).

İçerik shorts_content.py'den gelir (gerçek haber havuzu, canlı ESPN puan durumu/fikstür, tarih arşivi, soru bankası);
burada yalnız çizim, seslendirme ve kurgu var. İçerik bulunamazsa sıradaki türe düşülür (CHAIN), en sonda quiz var.
Seslendirme: Gemini TTS, olmazsa videonun TAMAMI edge-tts (tek videoda iki farklı ses karışmaz).
--meta-out ile başlık/açıklama/etiket/içerik anahtarı JSON olarak yazılır; yt_uploader.py bunu okur ve anahtarı
yalnız yükleme başarılıysa .shorts_history.json'a ekler.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import datetime
import glob
import hashlib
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
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    import requests
except ImportError:
    requests = None  # type: ignore

import shorts_content
import shorts_denetim
import shorts_kanca
import shorts_logo
import shorts_oyun
import shorts_siralama
import shorts_oyun_ek
import shorts_tespit
import tema

try:
    from shorts_telegram import send_reel_for_shorts
except ImportError:
    send_reel_for_shorts = None  # type: ignore


WIDTH = 1080
HEIGHT = 1920
FPS = 24
SAFE_BOTTOM = 1560  # altı YouTube Shorts arayüzü (başlık, kanal adı) kapatır
COUNTDOWN_SECONDS = max(4, int(os.environ.get("SHORTS_QUIZ_SECONDS", "4")))
EDGE_VOICE = os.environ.get("SHORTS_TTS_VOICE", "tr-TR-AhmetNeural")
GEMINI_TTS_VOICE = os.environ.get("SHORTS_GEMINI_TTS_VOICE", "Orus")
# gemini-2.5-flash-preview-tts 17.11.2026'da kapandı
GEMINI_TTS_MODELS = [m.strip() for m in os.environ.get(
    "SHORTS_GEMINI_TTS_MODEL", "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts").split(",") if m.strip()]
TTS_STYLE = "enerjik, doğal ve akıcı bir Türk spor spikeri"
AI_VOICE_NOTE = "(Seslendirme yapay zekâ ile üretilmiştir.)"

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

_LOGO_CACHE: dict[str, Optional[Image.Image]] = {}


def _norm_key(name: str) -> str:
    s = (name or "").lower().strip()
    rep = {"ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "ı": "i", "İ": "i"}
    for a, b in rep.items():
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s)


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    return shorts_oyun._font(size, "ExtraBold" if bold else "SemiBold")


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


def _square(im: Image.Image, size: int) -> Image.Image:
    """Oranı bozmadan saydam kareye yerleştirir."""
    side = max(im.size)
    box = Image.new("RGBA", (side, side))
    box.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return box.resize((size, size), Image.Resampling.LANCZOS)


def _fetch_club_logo(club_name: str, size: int = 180) -> Image.Image:
    if shorts_oyun._NO_LOGOS and not shorts_logo.is_country(club_name):  # TikTok: arma yerine renkli baş harf rozeti
        return shorts_oyun_ek.badge(re.sub(r"\s+basket$", "", club_name), size)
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

    # Listede olmayan ya da inmeyen logo: ESPN, EuroLeague, ülke bayrağı (takımın logosu hep görünsün, kullanıcı isteği)
    im = shorts_logo.find(club_name)
    if im is not None:
        _LOGO_CACHE[key] = _square(im, 500)
        return _LOGO_CACHE[key].resize((size, size), Image.Resampling.LANCZOS)

    print(f"Logo bulunamadı, baş harf kullanıldı: {club_name}")
    _LOGO_CACHE[key] = _make_monogram_badge(key, 500)  # aynı karede tekrar tekrar indirmeyi deneme
    return _LOGO_CACHE[key].resize((size, size), Image.Resampling.LANCZOS)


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


def _find_bg_music(work_dir: str = "", duration: float = 0.0) -> Optional[str]:
    """Repo müziği > Freesound CC0. Lisansı belli parça yoksa müziksiz (uğultu/sentez eklenmez)."""
    if work_dir and os.environ.get("FREESOUND_API_KEY", "").strip():
        try:
            import video_reels
            picked = video_reels._music_from_freesound(Path(work_dir), "sport", set())
            if picked:
                print(f"Müzik: Freesound CC0 • {picked[1].get('title', '')}")
                return str(picked[0])
        except Exception as exc:
            print(f"Freesound müziği atlandı: {str(exc)[:80]}")
    for ext in ("*.mp3", "*.m4a", "*.wav"):
        files = sorted(glob.glob(os.path.join("music", ext)))
        if files:
            return random.choice(files)
    return None


_BG_PHOTO_CACHE: dict[str, Optional[Image.Image]] = {}

_CUSTOM_BG_URL: str = ""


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


def _fetch_stock_bg_photo(theme_name: str) -> Optional[Image.Image]:
    """Priority: 1) --bg-url  2) assets/bg_<theme>.*  3) stüdyo grafiği. Haber sitesi fotoğrafı kullanılmaz (YouTube telif)."""
    cache_key = f"{theme_name}|{_CUSTOM_BG_URL}"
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


def _wrap_px(text: str, font, max_w: int) -> List[str]:
    """Metni karakter sayısına göre değil gerçek piksel genişliğine göre böler."""
    lines: List[str] = []
    for word in text.split():
        if lines and font.getlength(f"{lines[-1]} {word}") <= max_w:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines or [""]


def _draw_cta(img: Image.Image, text: str, y: int, theme: dict, alpha_f: float = 1.0) -> Image.Image:
    """Yoruma çağrı kutusu; yükseklik metnin satır sayısına göre."""
    font = _load_font(44, bold=True)
    lines = _wrap_px(text, font, WIDTH - 230)
    line_h = 60
    h = len(lines) * line_h + 48
    y = min(y, SAFE_BOTTOM - h)
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    a = theme["accent"]
    od.rounded_rectangle([80, y, WIDTH - 80, y + h], radius=26, fill=(16, 24, 50, int(235 * alpha_f)),
                         outline=(*a, int(255 * alpha_f)), width=3)
    for i, line in enumerate(lines):
        od.text((WIDTH // 2, y + 24 + i * line_h + line_h // 2), line, font=font, fill=(*a, int(255 * alpha_f)), anchor="mm")
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _draw_tespit(draw: ImageDraw.ImageDraw, text: str, y: int, theme: dict) -> None:
    """Tespit cümlesi (en çok 2 satır); güvenli alana sığmıyorsa çizilmez, yalnız açıklamada kalır."""
    if not text:
        return
    for size in (36, 32, 28):
        font = _load_font(size, bold=True)
        lines = _wrap_px(text, font, WIDTH - 160)
        line_h = int(size * 1.35)
        if len(lines) <= 2 and y + len(lines) * line_h <= SAFE_BOTTOM:
            for i, line in enumerate(lines):
                draw.text((WIDTH // 2, y + i * line_h + line_h // 2), line, font=font, fill=theme["accent2"], anchor="mm")
            return


def _cta_bottom(text: str, y: int) -> int:
    """_draw_cta kutusunun alt kenarı."""
    h = len(_wrap_px(text, _load_font(44, bold=True), WIDTH - 230)) * 60 + 48
    return min(y, SAFE_BOTTOM - h) + h


def _synthesize_gemini_tts(text: str, out_wav: str) -> bool:
    """Gemini 3.8 TTS. Metin harfi harfine okunur; ton speech_metadata.style ile verilir, yanıt WAV'dır."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or requests is None:
        return False
    payload = {
        "contents": [{"role": "user", "parts": [{"text": text, "speech_metadata": {"style": TTS_STYLE}}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_TTS_VOICE}}},
        },
    }
    for model in list(GEMINI_TTS_MODELS):
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                json=payload, headers={"x-goog-api-key": api_key}, timeout=60)
            if resp.status_code != 200:
                print(f"Gemini TTS [{model}] HTTP {resp.status_code}: {resp.text[:160]!r}")
                if resp.status_code in (403, 404, 429):
                    GEMINI_TTS_MODELS.remove(model)  # bu turda bir daha deneme
                continue
            audio = base64.b64decode(resp.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            if audio[:4] == b"RIFF":
                with open(out_wav, "wb") as fh:
                    fh.write(audio)
            else:  # başlıksız PCM dönerse
                with wave.open(out_wav, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(audio)
            if _probe_duration(out_wav) > 0.6:
                return True
        except Exception as exc:
            print(f"Gemini TTS [{model}] atlandı: {str(exc).replace(api_key, '***')[:100]}")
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


ALLOW_EDGE = True  # TikTok'ta False: edge-tts sesi istenmiyor (furkan 22.12.2026), Gemini yoksa anlatımsız
last_voice = ""  # son videonun sesi: "gemini", "edge" ya da ""


def _voice_all(texts: Sequence[str], tmp_dir: str) -> List[Optional[str]]:
    """Sesleri üretir. SHORTS_VOICE_DIR verilmişse saklar ve aynı metinde yeniden kullanır: aynı içeriğin TikTok hâli
    ikinci kez TTS kotası harcamaz ve YouTube'dakiyle aynı sesi taşır."""
    global last_voice
    keep = os.environ.get("SHORTS_VOICE_DIR", "").strip()
    if not keep:
        return _make_voices(texts, tmp_dir)
    os.makedirs(keep, exist_ok=True)
    stem = hashlib.sha256(json.dumps(list(texts), ensure_ascii=False).encode()).hexdigest()[:16]
    saved = [sorted(glob.glob(os.path.join(keep, f"{stem}_{i}.*"))) for i in range(len(texts))]
    if texts and all(saved):
        last_voice = "gemini" if saved[0][0].endswith(".wav") else "edge"
        if last_voice == "edge" and not ALLOW_EDGE:
            last_voice = ""
            return [None] * len(texts)
        print("Seslendirme: YouTube videosunun sesi yeniden kullanılıyor")
        return [s[0] for s in saved]
    voices = _make_voices(texts, tmp_dir)
    for i, v in enumerate(voices):
        if v:
            shutil.copyfile(v, os.path.join(keep, f"{stem}_{i}{os.path.splitext(v)[1]}"))
    return voices


def _make_voices(texts: Sequence[str], tmp_dir: str) -> List[Optional[str]]:
    """Videonun bütün cümlelerini TEK sesle okur: Gemini biri için bile olmazsa hepsi edge-tts ile."""
    global last_voice
    last_voice = ""
    texts = [_phonetic_tr_sports(t) for t in texts]
    out: List[Optional[str]] = []
    for i, t in enumerate(texts):
        path = os.path.join(tmp_dir, f"g_{i}.wav")
        if not _synthesize_gemini_tts(t, path):
            break
        out.append(path)
    if len(out) == len(texts):
        print("Seslendirme: Gemini TTS")
        last_voice = "gemini"
        return out
    if not ALLOW_EDGE:
        print("Seslendirme yok: Gemini sesi alınamadı, edge-tts kapalı.")
        return [None] * len(texts)
    out = []
    try:
        for i, t in enumerate(texts):
            path = os.path.join(tmp_dir, f"e_{i}.mp3")
            if not asyncio.run(_edge_tts_async(t, path, EDGE_VOICE)):
                raise RuntimeError("boş ses")
            out.append(path)
        print("Seslendirme: edge-tts")
        last_voice = "edge"
        return out
    except Exception as exc:
        if os.environ.get("SHORTS_ALLOW_SILENT", "") != "1":
            raise RuntimeError(f"Seslendirme üretilemedi, sessiz video yayınlanmaz: {str(exc)[:120]}")
        print("Seslendirme yok (SHORTS_ALLOW_SILENT=1), sessiz devam.")
        return [None] * len(texts)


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


def _fit_audio(voice: Optional[str], seconds: float, out_wav: str) -> str:
    """Sesi slayt süresine sessizlikle tamamlar; yoksa slaytlar ilerledikçe ses görüntünün önüne geçer."""
    if not voice:
        return _make_silence_wav(out_wav, seconds)
    subprocess.run(["ffmpeg", "-y", "-i", voice, "-af", "apad", "-t", f"{seconds:.3f}", "-ar", "24000", "-ac", "1", out_wav],
                   capture_output=True, timeout=30)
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

        bg_music = _find_bg_music(tmp_dir, total_dur)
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
                    "-vf", f"fps={FPS},tpad=stop_mode=clone:stop_duration=1,format=yuv420p",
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
                    "-vf", f"fps={FPS},tpad=stop_mode=clone:stop_duration=1,format=yuv420p",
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
                "-vf", f"fps={FPS},tpad=stop_mode=clone:stop_duration=1,format=yuv420p",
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
    option_logos: Sequence[str] = (),
    tespit: str = "",
) -> Image.Image:
    theme = THEMES["quiz"]
    img = _make_background("quiz")
    draw = ImageDraw.Draw(img)

    y = _draw_badge(draw, "HIZLI SPOR QUİZ", 150, theme)

    # Optional club logos above the question
    if clubs:
        logo_y = y + 95
        shown = list(clubs[:2])
        if len(shown) == 1:
            _paste_logo_circle(img, _fetch_club_logo(shown[0], 130), WIDTH // 2, logo_y, 128)
        else:
            _paste_logo_circle(img, _fetch_club_logo(shown[0], 120), WIDTH // 2 - 115, logo_y, 118)
            _paste_logo_circle(img, _fetch_club_logo(shown[1], 120), WIDTH // 2 + 115, logo_y, 118)
        y = logo_y + 75
    else:
        y += 30

    size, chars = (68, 25) if len(textwrap.wrap(question, 25)) <= 3 else (56, 30)  # uzun soruda cevap ekranı da sığsın
    q_font = _load_font(size, bold=True)
    y = _draw_centered_wrapped(draw, question, y + 20, q_font, (255, 255, 255), max_chars=chars, line_gap=16)

    opt_y = max(y + 36, 620)
    opt_font = _load_font(52, bold=True)
    letters = ["A", "B", "C", "D"]
    for idx, opt in enumerate(options[:4]):
        is_correct = reveal and idx == correct_index
        bg = (0, 185, 110) if is_correct else (28, 40, 78)
        border = (0, 255, 155) if is_correct else (70, 92, 145)
        draw.rounded_rectangle([90, opt_y, WIDTH - 90, opt_y + 112], radius=26, fill=bg, outline=border, width=4)
        if option_logos:  # dört şıkkın da logosu varsa hepsinde; biri eksikse hiçbirinde (ipucu olmasın)
            draw.text((135, opt_y + 30), f"{letters[idx]})", font=opt_font, fill=(255, 255, 255))
            _paste_logo_circle(img, _fetch_club_logo(option_logos[idx], 160), 262, opt_y + 56, 74)
            draw.text((330, opt_y + 30), opt, font=opt_font, fill=(255, 255, 255))
        else:
            draw.text((135, opt_y + 30), f"{letters[idx]})  {opt}", font=opt_font, fill=(255, 255, 255))
        opt_y += 130

    if not reveal and countdown is not None:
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
        next_y = _draw_centered_wrapped(draw, fact, opt_y + 16, f_font, (220, 235, 255), max_chars=42, line_gap=14)
        cta_y, below = next_y + 24, _cta_bottom("Kaç saniyede bildin?", next_y + 24) + 14
        img = _draw_cta(img, "Kaç saniyede bildin?", cta_y, theme)
        draw = ImageDraw.Draw(img)
        if next_y + 24 + 108 <= SAFE_BOTTOM:  # kutu yukarı itilmediyse altında yer aranır
            _draw_tespit(draw, tespit, below, theme)

    return img


def build_quiz_short(
    question: str,
    options: Sequence[str],
    correct_index: int,
    fact: str,
    clubs: Sequence[str] = (),
    out_path: str = "shorts_quiz.mp4",
    option_logos: Sequence[str] = (),
    tespit: str = "",
) -> str:
    """Soru okunur, geri sayım, cevap. Şıklar okunmaz: ekranda yazıyor, 4-5 sn durağan bekletiyordu."""
    tmp_dir = tempfile.mkdtemp(prefix="shorts_quiz_")
    try:
        letters = ["A", "B", "C", "D"]
        q_audio, a_audio = _voice_all([
            question,
            f"Doğru cevap: {letters[correct_index]} şıkkı, {options[correct_index]}. {fact}",
        ], tmp_dir)

        q_dur = _probe_duration(q_audio) if q_audio else 3.5
        a_dur = max(4.2, (_probe_duration(a_audio) + 0.5) if a_audio else 4.5)

        slides: List[Tuple[str, float]] = []
        # Phase 1: hold while reading question
        p_read = os.path.join(tmp_dir, "read.png")
        _render_quiz_frame(question, options, correct_index, None, False, fact, clubs=clubs,
                           option_logos=option_logos).save(p_read)
        slides.append((p_read, q_dur))

        # Phase 2: full countdown (default 8 seconds)
        for sec in range(COUNTDOWN_SECONDS, 0, -1):
            p = os.path.join(tmp_dir, f"c_{sec}.png")
            _render_quiz_frame(question, options, correct_index, sec, False, fact, clubs=clubs,
                               option_logos=option_logos).save(p)
            slides.append((p, 1.0))

        # Phase 3: reveal
        p_rev = os.path.join(tmp_dir, "reveal.png")
        _render_quiz_frame(question, options, correct_index, None, True, fact, clubs=clubs,
                           option_logos=option_logos, tespit=tespit).save(p_rev)
        slides.append((p_rev, a_dur))

        audio_parts: List[str] = []
        audio_parts.append(_fit_audio(q_audio, q_dur, os.path.join(tmp_dir, "fit_q.wav")))
        tick_wav = _make_tick_wav(os.path.join(tmp_dir, "ticks.wav"), COUNTDOWN_SECONDS)
        audio_parts.append(tick_wav if tick_wav else _make_silence_wav(os.path.join(tmp_dir, "sil_c.wav"), float(COUNTDOWN_SECONDS)))
        audio_parts.append(a_audio if a_audio else _make_silence_wav(os.path.join(tmp_dir, "sil_a.wav"), a_dur))

        full_audio = _concat_audio(audio_parts, os.path.join(tmp_dir, "full_voice.wav"))
        return _encode_slides_to_mp4(slides, out_path, audio_path=full_audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _render_opening(badge: str, title: str, theme_name: str, clubs: Sequence[str] = ()) -> Image.Image:
    """Açılış: haberin kendisi ve logolar ekranı doldurur (eskiden üst yarıda küçük yazı, altı boştu)."""
    theme = THEMES.get(theme_name, THEMES["record"])
    img = _make_background(theme_name)
    draw = ImageDraw.Draw(img)
    for size in range(132, 60, -6):
        font = shorts_oyun._font(size)
        lines = _wrap_px(title, font, 940)
        if len(lines) * size * 1.12 <= (640 if clubs else 900) and max(font.getlength(x) for x in lines) <= 940:
            break
    line_h = int(size * 1.12)
    top = max(270, 900 - (len(lines) * line_h + (440 if clubs else 0) + 130) // 2)
    y = _draw_badge(draw, badge, top, theme) + 50
    shown = list(clubs[:2])
    for cx, name in zip((540,) if len(shown) == 1 else (300, 780), shown):
        _paste_logo_circle(img, _fetch_club_logo(name, 380), cx, y + 190, 360)
    y += 430 if shown else 0
    for i, line in enumerate(lines):
        draw.text((540, y + i * line_h + line_h // 2), line, font=font, fill=theme["accent"] if i % 2 else (255, 255, 255), anchor="mm")
    return img


def _render_hook_slide(
    badge: str,
    title: str,
    body: str = "",
    footer_hint: str = "",
    theme_name: str = "record",
    clubs: Sequence[str] = (),
    highlight: bool = False,
    visible_bullets: Sequence[str] = (),
    all_bullets: Sequence[str] = (),
    anim_progress: float = 1.0,
    tespit: str = "",
) -> Image.Image:
    """Renders cumulative stacked info cards (previous bullets stay visible, newest animates in below)."""
    theme = THEMES.get(theme_name, THEMES["record"])
    img = _make_background(theme_name)
    draw = ImageDraw.Draw(img)

    # Az maddeli videoda içerik üste yığılmasın, dikeyde ortalansın
    n_cards = len(all_bullets or visible_bullets) or 1
    y = _draw_badge(draw, badge, 150 + max(0, 3 - n_cards) * 120, theme)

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
            _paste_logo_circle(img, _fetch_club_logo(shown[0], 185), WIDTH // 2, logo_cy, 176)
        y = logo_cy + 115
    else:
        y += 50

    # Hook title always stays pinned at top so viewer never loses context
    t_font = _load_font(60, bold=True)  # boy sabit: slayt değişince başlık zıplamasın
    y = _draw_centered_wrapped(
        draw, title, y + 26, t_font, theme["accent"], max_chars=24, line_gap=14
    )

    # Support legacy single-body caller gracefully
    cards = list(visible_bullets)
    if not cards and body:
        cards = [body]

    # Cumulative stacked rounded cards (previous cards stay locked, newest slides up & fades in)
    # Yazı boyu, 3 madde + çağrı kutusu güvenli alana sığana kadar küçülür. Bütün maddelere göre
    # hesaplanır (all_bullets) ki slaytlar arasında boy değişmesin.
    card_y = y + 40
    room = SAFE_BOTTOM - 190 - card_y
    for size in (46, 42, 38, 34, 30):
        card_font = _load_font(size, bold=False)
        line_h = int(size * 1.32)
        heights = [max(104, len(_wrap_px(c, card_font, 840)) * line_h + 40) + 24 for c in (all_bullets or cards)[:3]]
        if sum(heights) <= room:
            break
    for idx, line in enumerate(cards[:3]):
        is_newest = (idx == len(cards[:3]) - 1) and not footer_hint
        alpha_f = anim_progress if is_newest else 1.0
        y_off = int((1.0 - alpha_f) * 52) if is_newest else 0
        wrapped = _wrap_px(line, card_font, 840)
        card_h = max(104, len(wrapped) * line_h + 40)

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
        card_y += card_h + 24

    if footer_hint:
        img = _draw_cta(img, footer_hint, card_y + 24, theme, anim_progress)
        draw = ImageDraw.Draw(img)
        if _cta_bottom(footer_hint, card_y + 24) >= card_y + 24 + 108:  # kutu kartların üstüne itilmediyse
            _draw_tespit(draw, tespit, _cta_bottom(footer_hint, card_y + 24) + 18, theme)

    return img


def build_hook_short(
    badge: str,
    hook: str,
    bullets: Sequence[str],
    cta: str = "Sence kim kazanır? Yorumlara yaz!",
    clubs: Sequence[str] = (),
    out_path: str = "shorts_hook.mp4",
    kind: str = "record",
    tespit: str = "",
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

        voices = _voice_all([st[3] for st in stages], tmp_dir)
        for idx, (vis_bullets, s_cta, is_hl, _speech) in enumerate(stages):
            seg_audio = voices[idx]
            full_dur = max(2.2, (_probe_duration(seg_audio) + 0.25) if seg_audio else 3.0)

            if idx > 0:
                for step in range(1, anim_steps):
                    prog = step / float(anim_steps)
                    pa = os.path.join(tmp_dir, f"s_{idx}_a{step}.png")
                    _render_hook_slide(
                        badge, hook, "", s_cta, theme_name,
                        clubs=clubs,
                        highlight=is_hl, visible_bullets=vis_bullets, all_bullets=shown_bullets, anim_progress=prog,
                        tespit=tespit,
                    ).save(pa)
                    slides.append((pa, anim_step_dur))
                hold_dur = max(0.8, full_dur - (anim_steps - 1) * anim_step_dur)
            else:
                hold_dur = full_dur

            pf = os.path.join(tmp_dir, f"s_{idx}_full.png")
            if idx == 0:
                opening = _render_opening(badge, hook, theme_name, clubs)
                opening.save(pf)
                for step in range(5):  # ilk karede yazı tam okunur, hafif küçülerek yerine oturur
                    m = 28 - 7 * step
                    pa = os.path.join(tmp_dir, f"s_0_a{step}.png")
                    opening.crop((m, m * 16 // 9, WIDTH - m, HEIGHT - m * 16 // 9)).resize((WIDTH, HEIGHT)).save(pa)
                    slides.append((pa, anim_step_dur))
                slides.append((pf, full_dur - 5 * anim_step_dur))
                audio_parts.append(_fit_audio(seg_audio, full_dur, os.path.join(tmp_dir, "fit_0.wav")))
                continue
            _render_hook_slide(
                badge, hook, "", s_cta, theme_name,
                clubs=clubs,
                highlight=is_hl, visible_bullets=vis_bullets, all_bullets=shown_bullets, anim_progress=1.0,
                tespit=tespit,
            ).save(pf)
            slides.append((pf, hold_dur))
            audio_parts.append(_fit_audio(seg_audio, full_dur, os.path.join(tmp_dir, f"fit_{idx}.wav")))

        full_audio = _concat_audio(audio_parts, os.path.join(tmp_dir, "full_voice.wav"))
        return _encode_slides_to_mp4(slides, out_path, audio_path=full_audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _render_comparison_frame(
    badge: str,
    heading: str,
    left_name: str,
    right_name: str,
    stats: Sequence[Tuple[str, float, float]],
    cta: str = "",
    clubs: Sequence[str] = (),
    progress: float = 1.0,
    visible: int = 4,
    tespit: str = "",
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
    for idx, (stat_label, lv, rv) in enumerate(stats[:4]):
        if idx >= visible:
            break
        p = progress if idx == visible - 1 else 1.0  # yalnız en yeni satır dolarak gelir
        total = max(0.01, float(lv) + float(rv))
        l_ratio = (float(lv) / total) * p
        r_ratio = (float(rv) / total) * p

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
        img = _draw_cta(img, cta, y + 24, theme)
        draw = ImageDraw.Draw(img)
        if _cta_bottom(cta, y + 24) >= y + 24 + 108:
            _draw_tespit(draw, tespit, _cta_bottom(cta, y + 24) + 14, theme)

    return img


def build_comparison_short(
    heading: str,
    left_name: str,
    right_name: str,
    stats: Sequence[Tuple[str, float, float]],
    cta: str = "Sence hangisi daha iyi?",
    clubs: Sequence[str] = (),
    out_path: str = "shorts_comparison.mp4",
    tespit: str = "",
) -> str:
    """Satır satır açılan istatistik karşılaştırması; her satır okunurken ekrana gelir."""
    tmp_dir = tempfile.mkdtemp(prefix="shorts_cmp_")
    try:
        stats = list(stats[:4])
        texts = [f"{lbl}: {left_name} {lv:g}, {right_name} {rv:g}." for lbl, lv, rv in stats]
        texts[0] = f"{left_name} mi, {right_name} mi? " + texts[0]
        texts.append(f"{cta} Yorumlara yaz!")
        voices = _voice_all(texts, tmp_dir)

        slides: List[Tuple[str, float]] = []
        audio_parts: List[str] = []
        steps, step_dur = 8, 0.06
        for idx, voice in enumerate(voices):
            last = idx == len(stats)
            visible = min(idx + 1, len(stats))
            dur = max(2.0, (_probe_duration(voice) + 0.25) if voice else 2.6)
            if not last:
                for st in range(1, steps):
                    p = os.path.join(tmp_dir, f"c_{idx}_{st}.png")
                    _render_comparison_frame("KARŞILAŞTIRMA", heading, left_name, right_name, stats, "",
                                             clubs=clubs, progress=st / steps, visible=visible).save(p)
                    slides.append((p, step_dur))
            p = os.path.join(tmp_dir, f"c_{idx}_full.png")
            _render_comparison_frame("KARŞILAŞTIRMA", heading, left_name, right_name, stats, cta if last else "",
                                     clubs=clubs, visible=visible, tespit=tespit).save(p)
            slides.append((p, dur if last else dur - (steps - 1) * step_dur))
            audio_parts.append(_fit_audio(voice, dur, os.path.join(tmp_dir, f"fit_{idx}.wav")))
        full_audio = _concat_audio(audio_parts, os.path.join(tmp_dir, "full_voice.wav"))
        return _encode_slides_to_mp4(slides, out_path, audio_path=full_audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# Her türün yedek sırası: içerik yoksa bir sonrakine düşer. match = sıradaki büyük maç (derbi dahil).
CHAIN = {
    "news": ("news", "match", "comparison", "quiz"),
    # 13:07 turu: büyük olay varsa haber, yoksa sıradaki oyun (logo bilmecesi / derbi simülasyonu / zirve yarışı)
    "donusum": ("big_news", "game", "comparison", "quiz"),
    "game": ("game", "quiz"),
    # 19:23 turu: en çok izlenen tür (furkan 23.12.2026: video sayısı artsın)
    "kariyer": ("career", "game", "quiz"),
    "comparison": ("comparison", "quiz"),
    "derby": ("match", "comparison", "quiz"),
    "record": ("history", "comparison", "quiz"),
    "quiz": ("quiz", "comparison"),
    # 17:37 turu: yalnız büyük maç varsa maç günü, yoksa oyun > tarihte bugün > quiz
    "gunun_ozel": ("match", "game", "history", "quiz"),
    # Kalıcı karışım (shorts_siralama.SLOT_PLAN)
    "zirve": ("big_news", "race", "ranking", "quiz"),
    "rules": ("rules", "game", "quiz"),
    "memory": ("memory", "game", "quiz"),
    "blind": ("blind", "game", "quiz"),
    "siralama": ("ranking", "game", "quiz"),
    "oyun_turu": ("game", "quiz"),
    "yildiz": ("big_news", "game", "quiz"),
}
# Bu turlar kariyer futbolcularını harcamaz; futbolcu tekrar çıkmadığı için hepsi 19:23 turuna kalır
NO_CAREER = ("donusum", "gunun_ozel", "siralama", "oyun_turu", "yildiz", "zirve", "rules", "memory", "blind")
# shorts_telegram.py'nin tanıdığı tür adları
_TELEGRAM_KIND = {"match": "derby", "news": "record", "history": "record", "comparison": "comparison", "quiz": "quiz",
                  "game": "quiz", "ranking": "standings"}


def _load_posted() -> dict:
    try:
        with open("posted.json", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        print(f"posted.json okunamadı: {str(exc)[:80]}")
        return {}


def pick_content(mode: str, history: list, now_tr: datetime.datetime) -> Tuple[str, dict]:
    """(tür, içerik) döner. Hiçbir kaynak içerik vermezse RuntimeError."""
    for kind in CHAIN[mode]:
        if kind in ("news", "big_news"):
            posted, tried = _load_posted(), list(history)
            item = None
            attempts = 0
            while attempts < 4:  # senaryosu doğrulamadan geçmeyen haberi atla, sıradakini dene
                news = shorts_content.pick_news(posted, tried, now_tr)
                if not news:
                    break
                if kind == "big_news" and not shorts_content.is_big_news(news):
                    tried.append(news["key"])
                    continue
                attempts += 1
                item = shorts_content.build_news_script(news)
                if item:
                    break
                tried.append(news["key"])
        elif kind == "ranking":
            item = shorts_siralama.pick(history, now_tr, _load_posted())
        elif kind == "game":
            kinds = [k for k in shorts_oyun.GAMES if k not in ("career", "rules")] if mode in NO_CAREER else None
            item = shorts_oyun.pick_game(history, now_tr, kinds=kinds)
        elif kind in ("rules", "memory", "blind", "race"):
            item = shorts_oyun.pick_game(history, now_tr, kinds=[kind])
        elif kind == "career":
            item = shorts_oyun.pick_career(history)
        elif kind == "match":
            item = shorts_content.next_big_match(now_tr, history)
        elif kind == "history":
            item = shorts_content.history_story(now_tr, history)
        elif kind == "comparison":
            item = shorts_content.live_comparison(history, now_tr)
        else:
            item = shorts_content.pick_quiz(history)
        if item:
            return {"big_news": "news", "career": "game", "rules": "game", "memory": "game", "race": "game",
                    "blind": "game"}.get(kind, kind), item
        print(f"Shorts: '{kind}' için uygun içerik yok, sıradaki türe geçiliyor.")
    raise RuntimeError("Hiçbir türde içerik bulunamadı.")


def quiz_option_logos(item: dict) -> list:
    """Şıkların dördü de takım/ülkeyse ve hepsinin logosu iniyorsa logo adları, yoksa boş liste."""
    names = [f"{o} basket" if item.get("basket") else o for o in item["options"]]
    if shorts_oyun._NO_LOGOS and not all(shorts_logo.is_country(n) for n in names):
        return []
    return names if shorts_logo.all_found(names) else []


def render(kind: str, item: dict, out_path: str) -> str:
    tespit = item.get("tespit", "")
    if kind == "game":
        return shorts_oyun.build(item, out_path)
    if kind == "ranking":
        return shorts_siralama.render(item, out_path)
    if kind == "quiz":
        return build_quiz_short(item["question"], item["options"], item["correct_index"], item["fact"],
                                clubs=item.get("clubs", ()), out_path=out_path, option_logos=quiz_option_logos(item),
                                tespit=tespit)
    if kind == "comparison":
        keys = [item["left"], item["right"]]
        return build_comparison_short(item["heading"], item["left"], item["right"], item["stats"],
                                      cta=item["cta"], clubs=keys, out_path=out_path, tespit=tespit)
    return build_hook_short(item["badge"], item["hook"], item["bullets"], cta=item["cta"],
                            clubs=item.get("teams") or item.get("clubs", ()),
                            out_path=out_path, kind="derby" if kind == "match" else "record", tespit=tespit)


def build_meta(kind: str, item: dict) -> dict:
    """YouTube başlığı/açıklaması: her video kendi içeriğini anlatır."""
    tespit = f"\n{item['tespit']}" if item.get("tespit") else ""
    if kind == "quiz":
        title, desc = item["question"], f"{item['question']}{tespit}\nCevabı kaç saniyede bildin? Yorumlara yaz!"
        tags = ["#SporQuiz", "#Spor"]
    else:
        title, desc, tags = item["title"], f"{item['description']}{tespit}\n{item['cta']}", list(item["hashtags"])
    note = "" if kind in ("game", "ranking") else f"\n{AI_VOICE_NOTE}"  # oyun ve sıralamada seslendirme yok
    if "#Shorts" not in tags:
        tags.append("#Shorts")
    desc = shorts_tespit.with_footer(f"{desc}{note}\n\n{' '.join(tags)}")
    return {"kind": kind, "title": title, "description": desc, "tags": [t.lstrip("#") for t in tags], "key": item["key"]}


MAX_TRIES = 3
SUBSCRIBE_SEC = 2.6


def add_subscribe_band(video: str) -> None:
    """Son saniyelerde üstte "ABONE OL" şeridi (furkan 24.12.2026: öncelik YouTube'u büyütmek). Ayrı kapanış karesi
    eklenmez: video uzamaz, baştan dönüşü bozulmaz. Yalnız YouTube videosunda (TikTok sahneyi yeniden çizer).
    Eklenemezse video olduğu gibi kalır."""
    try:
        dur = _probe_duration(video)
        if dur <= SUBSCRIBE_SEC * 2:
            return
        with tempfile.TemporaryDirectory(prefix="abone_") as tmp:
            band, out = os.path.join(tmp, "band.png"), os.path.join(tmp, "out.mp4")
            img = Image.new("RGBA", (WIDTH, 100), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            font, text = _load_font(46, bold=True), "ABONE OL  •  her gün yeni video"
            w = d.textlength(text, font=font)
            d.rounded_rectangle([(WIDTH - w) / 2 - 40, 4, (WIDTH + w) / 2 + 40, 96], radius=46, fill=(204, 0, 0, 255))
            d.text(((WIDTH - w) / 2, 50), text, font=font, fill=(255, 255, 255, 255), anchor="lm")
            img.save(band)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", band, "-filter_complex",
                            f"[0:v][1:v]overlay=0:32:enable='gte(t,{dur - SUBSCRIBE_SEC:.2f})',format=yuv420p[v]",
                            "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                            "-c:a", "copy", "-movflags", "+faststart", out], check=True, timeout=240, capture_output=True)
            shutil.move(out, video)
    except Exception as exc:
        print(f"Abone şeridi eklenemedi: {type(exc).__name__} {str(exc)[:100]}")


def make_checked(mode: str, history: list, now_tr: datetime.datetime, out_path: str) -> Tuple[str, dict, dict]:
    """Üretir ve denetler; denetimden geçmeyen video silinir, yerine başka içerikle yenisi yapılır."""
    published, skip, reasons = list(history), [], []
    for _ in range(MAX_TRIES):
        kind, item = pick_content(mode, published + skip, now_tr)
        item = {**item, "tespit": shorts_tespit.sentence(kind, item, now_tr)}
        meta = build_meta(kind, item)
        try:
            render(kind, item, out_path)
        except Exception as exc:  # çizilemeyen tür turu düşürmesin, başka içerik denenir
            reasons.append(f"{meta['title']}: üretilemedi, {type(exc).__name__} {str(exc)[:160]}")
            print(reasons[-1])
            skip.append(item["key"])
            mode = "quiz"  # çizim motoru bozuksa aynı türü yeniden denemek turu boşa harcar
            continue
        cover = os.path.splitext(out_path)[0] + "_kapak.jpg"
        meta["thumbnail"] = shorts_kanca.cover(cover, kind, item, meta["title"])
        shorts_kanca.add_hook(out_path, kind, item)
        add_subscribe_band(out_path)
        text = f"{meta['title']} {meta.get('description', '')}"
        tema.video(out_path, text)
        if meta["thumbnail"]:
            tema.image(meta["thumbnail"], text)
        meta["denetim"] = shorts_denetim.audit(out_path, meta, item, published)
        if meta["denetim"]["ok"]:
            return kind, item, meta
        reasons.append(f"{meta['title']}: {'; '.join(meta['denetim']['issues'])}")
        skip.append(item["key"])
        os.remove(out_path)
    raise RuntimeError("Denetimden geçen video üretilemedi.\n" + "\n".join(reasons))


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube Shorts dikey video üreticisi")
    parser.add_argument("--mode", choices=sorted(CHAIN), default="news")
    parser.add_argument("--send", action="store_true", help="Üretilen videoyu Telegram'a gönder")
    parser.add_argument("--out", default="shorts_out.mp4")
    parser.add_argument("--meta-out", default="", help="Başlık/açıklama/anahtar JSON dosyası")
    parser.add_argument("--bg-url", default="", help="Kendi arka plan görselinin adresi")
    args = parser.parse_args()

    global _CUSTOM_BG_URL
    _CUSTOM_BG_URL = (args.bg_url or "").strip()

    now_tr = datetime.datetime.now(shorts_content.TR_TZ)
    mode = shorts_siralama.slot_mode(args.mode, os.environ.get("SLOT_KEY", ""))
    if mode != args.mode:
        print(f"Karışım planı: '{args.mode}' turu '{mode}' olarak üretiliyor.")
    try:
        kind, item, meta = make_checked(mode, shorts_content.load_history(), now_tr, args.out)
    except RuntimeError as exc:
        shorts_denetim.notify(f"⚠️ YouTube Shorts bu tur çıkmadı ({mode}):\n{exc}")
        raise
    out = args.out
    print(f"Shorts üretildi: {out} ({os.path.getsize(out) / (1024 * 1024):.2f} MB, {_probe_duration(out):.1f} sn)")
    print(f"Tür: {kind} • Başlık: {meta['title']}")
    print(f"İçerik: {json.dumps({k: v for k, v in item.items() if k != 'teams'}, ensure_ascii=False)}")
    if args.meta_out:
        with open(args.meta_out, "w", encoding="utf-8") as fh:
            json.dump({**meta, "item": item}, fh, ensure_ascii=False, indent=2)  # item: TikTok hâli için
    if args.send and send_reel_for_shorts is not None:
        send_reel_for_shorts(out, meta["title"], _TELEGRAM_KIND[kind], description=meta["description"])


if __name__ == "__main__":
    main()
