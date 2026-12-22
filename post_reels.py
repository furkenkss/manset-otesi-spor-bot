# -*- coding: utf-8 -*-
"""Kart -> Reels (iki repoda aynı dosya).

Tek görselli akış gönderilerinin erişimi Reels'in çok altında; bu yüzden her tek Post, kartı yavaşça yakınlaştıran
kısa bir Reels olarak yayınlanır. Akış duraklatılmışken (code 4 + 2207051) carousel'lar da slayt gösterisi Reels'i olur.
Kart hiçbir zaman kırpılmaz: bulanık dikey zeminin ortasına yerleştirilir, yakınlaştırma payı kenar boşluğundan küçüktür.
Burada yalnız video üretilir; yayın, son denetim ve sayaçlar bot.py tarafındadır. Müzik: video_reels.prepare_music.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

import account_guard
import video_reels

W, H = 1080, 1920
FPS = 30
CARD_SEC = 7.0          # tek kart
SLIDE_SEC = 2.8         # slayt başına
FADE_SEC = 0.4          # slaytlar arası yumuşak geçiş
ZOOM = 0.065            # toplam yakınlaşma: kenardan en çok ~33 px (yan) / ~59 px (üst-alt) gider
MARGIN_X, MARGIN_Y = 40, 72


def slayt_modu() -> bool:
    """Carousel'lar şu an slayt gösterisi Reels'i olarak mı çıkacak (akış duraklatması sürüyor mu)?"""
    return os.environ.get("DRY_RUN", "0").strip() != "1" and account_guard.feed_paused()


def kaydir(normal: str, video: str) -> str:
    """"Kaydır" diyen kart/açıklama metni, carousel video olarak çıkacaksa video karşılığıyla yazılır."""
    return video if slayt_modu() else normal


def compose_frame(card_path: Path, out_png: Path) -> Path:
    """Kartı kırpmadan, aynı kartın bulanık ve koyu hâlinden yapılan 1080x1920 zeminin ortasına yerleştirir."""
    with Image.open(card_path) as raw:
        card = raw.convert("RGB")
    bg = ImageOps.fit(card, (W // 4, H // 4), method=Image.Resampling.BILINEAR)
    bg = bg.filter(ImageFilter.GaussianBlur(8)).resize((W, H), Image.Resampling.BICUBIC)
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    fg = ImageOps.contain(card, (W - 2 * MARGIN_X, H - 2 * MARGIN_Y), method=Image.Resampling.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    bg.save(out_png, "PNG")
    return out_png


def duration_for(n: int) -> float:
    return CARD_SEC if n == 1 else n * SLIDE_SEC + FADE_SEC


def render(cards: list, out_mp4: Path, data: dict | None = None, profile: str = "news", synth_wav_fn=None) -> dict | None:
    """cards: yerel görseller (1 = yavaş yakınlaştırma, 2+ = slayt gösterisi). Dönen: müziğin lisans kaydı
    (sentez müzikte None). Video üretilemez ya da doğrulanamazsa istisna fırlatır."""
    if not cards:
        raise ValueError("kart yok")
    work = video_reels.WORK_DIR
    work.mkdir(exist_ok=True)
    frames = [compose_frame(Path(c), work / f"kart_{i}.png") for i, c in enumerate(cards)]
    total = duration_for(len(frames))
    music = work / "kart_muzik.m4a"
    rec = video_reels.prepare_music(music, total, synth_wav_fn=synth_wav_fn, data=data, profile=profile)

    cmd = ["ffmpeg", "-y", "-v", "error"]
    if len(frames) == 1:
        n = int(CARD_SEC * FPS)
        cmd += ["-i", str(frames[0])]
        # 2 kat ölçekte zoompan: yazıların titremesini önler
        fc = [f"[0:v]scale={W * 2}:{H * 2},zoompan=z='1+{ZOOM}*on/{n - 1}':d={n}:x='iw/2-(iw/zoom/2)':"
              f"y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v]"]
    else:
        for f in frames:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{SLIDE_SEC + FADE_SEC:.2f}", "-i", str(f)]
        fc = [f"[{i}:v]setsar=1,format=yuv420p,settb=AVTB[s{i}]" for i in range(len(frames))]
        last = "s0"
        for i in range(1, len(frames)):
            fc.append(f"[{last}][s{i}]xfade=transition=fade:duration={FADE_SEC}:offset={i * SLIDE_SEC:.2f}[x{i}]")
            last = f"x{i}"
        fc.append(f"[{last}]format=yuv420p[v]")
    cmd += ["-i", str(music), "-filter_complex", ";".join(fc), "-map", "[v]", "-map", f"{len(frames)}:a",
            "-t", f"{total:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_mp4)]
    subprocess.run(cmd, check=True, timeout=300, capture_output=True)
    ok, why = video_reels.verify_reel(Path(out_mp4), total)
    if not ok:
        raise RuntimeError(f"kart videosu doğrulanamadı: {why}")
    print(f"Kart Reels hazır: {len(frames)} görsel, {why}")
    return rec
