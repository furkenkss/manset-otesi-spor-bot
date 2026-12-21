"""
Zero-cost YouTube Shorts & Instagram Reels vertical video generator (1080x1920).
Supports:
  - quiz:   Hızlı spor quiz (geri sayım çubuğu + cevap açılışı + yorum çağrısı)
  - record: Rekor / sürpriz haber kancalı kısa hikâye
  - derby:  Derbi / büyük maç öncesi-sonrası yüksek tempolu kart

Dependencies (already standard on GitHub Actions / bot env):
  - Pillow (PIL)
  - ffmpeg (system binary)
  - edge-tts (optional, free Turkish neural voiceover; falls back cleanly to silent audio)
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import os
import random
import shutil
import subprocess
import tempfile
import textwrap
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    from shorts_telegram import send_reel_for_shorts
except ImportError:
    send_reel_for_shorts = None  # type: ignore


WIDTH = 1080
HEIGHT = 1920
FPS = 24
DEFAULT_VOICE = os.environ.get("SHORTS_TTS_VOICE", "tr-TR-AhmetNeural")

# Palette presets (high-contrast sports broadcast look)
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

# Yerleşik yedek quiz havuzu (Gemini anahtarı/erişim yoksa bile çalışır)
FALLBACK_QUIZZES = [
    {
        "question": "Süper Lig tarihinde bir sezonda en fazla gol atan yabancı futbolcu kimdir?",
        "options": ["Alex de Souza", "Mbaye Diagne", "Bafétimbi Gomis", "Mauro Icardi"],
        "correct_index": 1,
        "fact": "Mbaye Diagne, 2018-19 sezonunda 30 gol atarak rekor kırdı.",
    },
    {
        "question": "EuroLeague tarihinde en çok şampiyon olan Türk takımı hangisidir?",
        "options": ["Fenerbahçe", "Anadolu Efes", "Galatasaray", "Beşiktaş"],
        "correct_index": 1,
        "fact": "Anadolu Efes, 2021 ve 2022 yıllarında üst üste 2 kez EuroLeague şampiyonu oldu.",
    },
    {
        "question": "Türk Milli Takımı'nın 2002 Dünya Kupası'nda bronz madalya maçında yendiği ülke hangisidir?",
        "options": ["Almanya", "İspanya", "Güney Kore", "Brezilya"],
        "correct_index": 2,
        "fact": "Türkiye, ev sahibi Güney Kore'yi 3-2 mağlup ederek dünya üçüncüsü oldu.",
    },
]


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


def _make_background(theme_name: str) -> Image.Image:
    t = THEMES.get(theme_name, THEMES["record"])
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

    # Top accent bar + subtle diagonal sport lines
    draw.rectangle([0, 0, WIDTH, 18], fill=t["accent"])
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for offset in range(-HEIGHT, WIDTH + HEIGHT, 160):
        od.line([(offset, 0), (offset - 480, HEIGHT)], fill=(255, 255, 255, 10), width=4)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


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


def _render_brand_footer(draw: ImageDraw.ImageDraw, theme: dict) -> None:
    font = _load_font(34, bold=True)
    label = "@mansetotesispor"
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((WIDTH - tw) // 2, HEIGHT - 150), label, font=font, fill=(180, 195, 220))
    draw.rectangle([WIDTH // 2 - 90, HEIGHT - 180, WIDTH // 2 + 90, HEIGHT - 174], fill=theme["accent"])


async def _tts_async(text: str, out_mp3: str, voice: str) -> bool:
    import edge_tts  # type: ignore

    comm = edge_tts.Communicate(text=text, voice=voice, rate="+8%")
    await comm.save(out_mp3)
    return os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 0


def _synthesize_tts(text: str, out_mp3: str, voice: str = DEFAULT_VOICE) -> bool:
    try:
        return bool(asyncio.run(_tts_async(text, out_mp3, voice)))
    except Exception as exc:
        print(f"Shorts TTS atlandı (sessiz moda geçiliyor): {str(exc)[:100]}")
        return False


def _probe_duration(media_path: str) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                media_path,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return max(1.0, float((res.stdout or "0").strip()))
    except Exception:
        return 0.0


def _encode_slides_to_mp4(
    slides: Sequence[Tuple[str, float]],
    out_path: str,
    audio_path: Optional[str] = None,
) -> str:
    """Combines (png_path, duration_sec) pairs into an Instagram/Shorts-ready H.264/AAC MP4."""
    tmp_dir = tempfile.mkdtemp(prefix="shorts_enc_")
    try:
        concat_file = os.path.join(tmp_dir, "slides.txt")
        total_dur = 0.0
        with open(concat_file, "w", encoding="utf-8") as fh:
            for png_path, dur in slides:
                fh.write(f"file '{png_path}'\n")
                fh.write(f"duration {dur:.3f}\n")
                total_dur += dur
            # ffmpeg concat demuxer needs the last frame repeated
            fh.write(f"file '{slides[-1][0]}'\n")

        if audio_path and os.path.exists(audio_path):
            audio_dur = _probe_duration(audio_path)
            target_dur = max(total_dur, audio_dur + 0.4)
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                concat_file,
                "-i",
                audio_path,
                "-filter_complex",
                "[1:a]apad[aout]",
                "-map",
                "0:v",
                "-map",
                "[aout]",
                "-t",
                f"{target_dur:.2f}",
                "-vf",
                f"fps={FPS},format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                out_path,
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                concat_file,
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-shortest",
                "-vf",
                f"fps={FPS},format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-movflags",
                "+faststart",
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
) -> Image.Image:
    theme = THEMES["quiz"]
    img = _make_background("quiz")
    draw = ImageDraw.Draw(img)

    y = _draw_badge(draw, "⚡ HIZLI SPOR QUİZ", 170, theme)
    q_font = _load_font(56, bold=True)
    y = _draw_centered_wrapped(draw, question, y + 60, q_font, (255, 255, 255), max_chars=23, line_gap=18)

    # Options A-D
    opt_y = max(y + 70, 720)
    opt_font = _load_font(44, bold=True)
    letters = ["A", "B", "C", "D"]
    for idx, opt in enumerate(options[:4]):
        is_correct = reveal and idx == correct_index
        bg = (0, 185, 110) if is_correct else (28, 40, 78)
        border = (0, 255, 155) if is_correct else (70, 92, 145)
        text_col = (255, 255, 255)
        draw.rounded_rectangle([90, opt_y, WIDTH - 90, opt_y + 128], radius=26, fill=bg, outline=border, width=4)
        label = f"{letters[idx]})  {opt}"
        draw.text((135, opt_y + 38), label, font=opt_font, fill=text_col)
        opt_y += 156

    if not reveal and countdown is not None:
        # Countdown progress bar
        bar_y = opt_y + 50
        bar_w = WIDTH - 200
        frac = max(0.0, min(1.0, countdown / 5.0))
        draw.rounded_rectangle([100, bar_y, 100 + bar_w, bar_y + 30], radius=15, fill=(38, 52, 92))
        draw.rounded_rectangle([100, bar_y, 100 + int(bar_w * frac), bar_y + 30], radius=15, fill=theme["accent"])
        c_font = _load_font(64, bold=True)
        c_text = f"⏱ {countdown}"
        bbox = draw.textbbox((0, 0), c_text, font=c_font)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) // 2, bar_y + 58), c_text, font=c_font, fill=theme["accent"])
    elif reveal:
        f_font = _load_font(38, bold=False)
        next_y = _draw_centered_wrapped(draw, fact, opt_y + 30, f_font, (220, 235, 255), max_chars=34, line_gap=14)
        cta_font = _load_font(40, bold=True)
        _draw_centered_wrapped(
            draw,
            "Kaç saniyede bildin? Yorumlara yaz! 👇",
            next_y + 40,
            cta_font,
            theme["accent"],
            max_chars=28,
        )

    _render_brand_footer(draw, theme)
    return img


def build_quiz_short(
    question: str,
    options: Sequence[str],
    correct_index: int,
    fact: str,
    out_path: str = "shorts_quiz.mp4",
) -> str:
    """5-second countdown sports quiz vertical video (1080x1920)."""
    tmp_dir = tempfile.mkdtemp(prefix="shorts_quiz_")
    try:
        slides: List[Tuple[str, float]] = []
        for sec in range(5, 0, -1):
            p = os.path.join(tmp_dir, f"c_{sec}.png")
            _render_quiz_frame(question, options, correct_index, countdown=sec, reveal=False, fact=fact).save(p)
            slides.append((p, 1.0))

        reveal_p = os.path.join(tmp_dir, "reveal.png")
        _render_quiz_frame(question, options, correct_index, countdown=None, reveal=True, fact=fact).save(reveal_p)
        slides.append((reveal_p, 4.5))

        letters = ["A", "B", "C", "D"]
        answer_text = f"{letters[correct_index]} şıkkı, {options[correct_index]}."
        narration = f"{question} 5 saniyen var! Doğru cevap: {answer_text} {fact} Kaç saniyede bildin, yorumlara yaz!"
        mp3_path = os.path.join(tmp_dir, "voice.mp3")
        audio = mp3_path if _synthesize_tts(narration, mp3_path) else None

        return _encode_slides_to_mp4(slides, out_path, audio_path=audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _render_hook_slide(badge: str, title: str, body: str, footer_hint: str, theme_name: str, highlight: bool = False) -> Image.Image:
    theme = THEMES.get(theme_name, THEMES["record"])
    img = _make_background(theme_name)
    draw = ImageDraw.Draw(img)

    y = _draw_badge(draw, badge, 230, theme)
    t_font = _load_font(68 if highlight else 58, bold=True)
    y = _draw_centered_wrapped(draw, title, y + 90, t_font, theme["accent"] if highlight else (255, 255, 255), max_chars=20, line_gap=20)

    if body:
        b_font = _load_font(46, bold=False)
        y = _draw_centered_wrapped(draw, body, y + 70, b_font, (235, 240, 250), max_chars=28, line_gap=18)

    if footer_hint:
        h_font = _load_font(42, bold=True)
        _draw_centered_wrapped(draw, footer_hint, max(y + 90, 1450), h_font, theme["accent"], max_chars=26)

    _render_brand_footer(draw, theme)
    return img


def build_hook_short(
    badge: str,
    hook: str,
    bullets: Sequence[str],
    cta: str = "Sence kim kazanır? Yorumlara yaz! 👇",
    out_path: str = "shorts_hook.mp4",
    kind: str = "record",
) -> str:
    """Fast-paced hook + bullet reveal + CTA vertical video (1080x1920)."""
    theme_name = kind if kind in ("derby", "record") else "record"
    tmp_dir = tempfile.mkdtemp(prefix="shorts_hook_")
    try:
        slides: List[Tuple[str, float]] = []
        p0 = os.path.join(tmp_dir, "s0.png")
        _render_hook_slide(badge, hook, "", "", theme_name, highlight=True).save(p0)
        slides.append((p0, 2.8))

        for i, line in enumerate(bullets[:3], start=1):
            pi = os.path.join(tmp_dir, f"s{i}.png")
            _render_hook_slide(badge, f"{i} / {min(3, len(bullets))}", line, "", theme_name, highlight=False).save(pi)
            slides.append((pi, 3.0))

        p_end = os.path.join(tmp_dir, "end.png")
        _render_hook_slide(badge, hook, "", cta, theme_name, highlight=False).save(p_end)
        slides.append((p_end, 3.2))

        narration = " ".join([hook] + list(bullets[:3]) + [cta])
        mp3_path = os.path.join(tmp_dir, "voice.mp3")
        audio = mp3_path if _synthesize_tts(narration, mp3_path) else None

        return _encode_slides_to_mp4(slides, out_path, audio_path=audio)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _generate_quiz_with_gemini() -> Optional[dict]:
    """Optional: fetches a fresh Turkish sports quiz via GEMINI_API_KEY."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        import requests

        prompt = (
            "Türk spor severler için 1 adet ilginç ve doğrulanmış bilgi sorusu üret. "
            "Sadece JSON döndür: "
            '{"question":"...","options":["...","...","...","..."],"correct_index":0,"fact":"..."}'
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        resp = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        if isinstance(data.get("options"), list) and len(data["options"]) == 4 and isinstance(data.get("correct_index"), int):
            return data
    except Exception:
        return None
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube Shorts / Reels vertical video generator")
    parser.add_argument("--mode", choices=["quiz", "derby", "record"], default="quiz")
    parser.add_argument("--send", action="store_true", help="Üretilen videoyu shorts_telegram ile Telegram'a gönder")
    parser.add_argument("--out", default="shorts_out.mp4")
    args = parser.parse_args()

    if args.mode == "quiz":
        q = _generate_quiz_with_gemini() or random.choice(FALLBACK_QUIZZES)
        out = build_quiz_short(q["question"], q["options"], q["correct_index"], q["fact"], out_path=args.out)
        title = f"Spor Quiz: {q['question']}"
        kind = "quiz"
    elif args.mode == "derby":
        today = datetime.date.today().strftime("%d.%m.%Y")
        out = build_hook_short(
            badge="🔥 DERBİ",
            hook="13 Sezon Sonra EuroLeague'de Derbi!",
            bullets=[
                "Beşiktaş Fuzul ve Fenerbahçe Tarfin karşı karşıya.",
                "22 Aralık Salı 20:00 — Turkcell Basketbol Gelişim Merkezi.",
                "Canlı yayın: S Sport ve S Sport Plus.",
            ],
            cta="Sence derbiyi kim kazanır? Yorumlara yaz! 👇",
            out_path=args.out,
            kind="derby",
        )
        title = f"13 Sezon Sonra EuroLeague'de Derbi! | Beşiktaş - Fenerbahçe ({today})"
        kind = "derby"
    else:
        out = build_hook_short(
            badge="📈 REKOR",
            hook="38 Yıl Sonra Gelen Tarihi Seri!",
            bullets=[
                "Beşiktaş formasıyla 7 maç üst üste gol atan ikinci isim.",
                "1987-88 sezonundaki Ali Gültiken rekorunun ardından ilk kez.",
                "Sence bu seri kaç maç daha sürer?",
            ],
            cta="Tahminini yorumlara bırak! 👇",
            out_path=args.out,
            kind="record",
        )
        title = "38 Yıl Sonra Gelen Tarihi Seri!"
        kind = "record"

    print(f"Shorts videosu üretildi: {out} ({os.path.getsize(out) / (1024 * 1024):.2f} MB)")
    if args.send and send_reel_for_shorts is not None:
        send_reel_for_shorts(out, title, kind)


if __name__ == "__main__":
    main()