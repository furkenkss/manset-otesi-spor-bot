"""Reels kapanış karesi: tüm Reels'lerin sonuna ~1,8 sn'lik ortak "takip et" kapanışı ekler.

Amaç: Reels keşfette yabancılara gidiyor ama takibe dönmüyor; izleyiciye videonun sonunda takip nedeni gösterilir.
Güvenlik: herhangi bir hata, süre aşımı (90 sn) ya da bozuk dosyada orijinal video aynen kalır (Reels asla düşmez).
Harici bağımlılık yok: yalnızca Pillow + ffmpeg/ffprobe.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from contrast import text_on

OUTRO_SEC = 1.8
MAX_TOTAL_SEC = 90.0
W, H = 1080, 1920

PROFILES = {
    "sport": {
        "handle": "@mansetotesispor",
        "reason": "Her gün maç sonuçları • transferler • puan durumu",
        "accent": (16, 185, 129),
        "badge": "MÖ",
    },
    "news": {
        "handle": "@manset.otesi",
        "reason": "Gündem • ekonomi • teknoloji, her gün 1 dakikada",
        "accent": (214, 31, 38),
        "badge": "MÖ",
    },
}
BG_TOP = (15, 23, 42)
BG_BOTTOM = (7, 11, 22)
WHITE = (248, 250, 252)
MUTED = (180, 192, 210)


def _font(size: int, bold: bool = False):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _fit_font(draw, text: str, max_w: int, start: int, bold: bool):
    size = start
    while size > 28:
        f = _font(size, bold)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return _font(28, bold)


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


_next_reason = ""


def set_next_reason(text: str) -> None:
    """Yalnız sıradaki Reels'in kapanışında gösterilecek takip nedeni (günlük seri: "Her akşam ...")."""
    global _next_reason
    _next_reason = str(text or "").strip()


def render_outro_frame(profile: str = "sport", pulse: float = 1.0, reason: str = "") -> Image.Image:
    """1080x1920 kapanış karesi. pulse: buton ölçeği (1.0 normal, ~1.06 nabız)."""
    cfg = PROFILES.get(profile, PROFILES["sport"])
    accent = cfg["accent"]
    img = Image.new("RGB", (W, H), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)))
    # vurgu renginde yumuşak ışık
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([(W // 2 - 520, 560), (W // 2 + 520, 1360)], fill=(*accent, 46))
    from PIL import ImageFilter
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img = Image.alpha_composite(img.convert("RGBA"), glow)
    d = ImageDraw.Draw(img)

    cx = W // 2
    # Marka rozeti
    r = 96
    cy = 640
    d.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=(*accent, 255))
    fg = text_on(accent)
    d.text((cx, cy), cfg["badge"], font=_font(72, True), fill=fg, anchor="mm")

    # Hesap adı
    hf = _fit_font(d, cfg["handle"], W - 160, 92, True)
    d.text((cx, 850), cfg["handle"], font=hf, fill=WHITE, anchor="mm")

    # Takip nedeni
    rf = _font(44, False)
    y = 960
    for line in _wrap(d, reason or cfg["reason"], rf, W - 200):
        d.text((cx, y), line, font=rf, fill=MUTED, anchor="mm")
        y += 62

    # TAKİP ET butonu (nabız ölçeği)
    bw, bh = int(640 * pulse), int(150 * pulse)
    by = 1250
    d.rounded_rectangle([(cx - bw // 2, by - bh // 2), (cx + bw // 2, by + bh // 2)], radius=bh // 2, fill=(*accent, 255))
    bfg = text_on(accent)
    d.text((cx, by), "+ TAKİP ET", font=_font(int(66 * pulse), True), fill=bfg, anchor="mm")
    return img.convert("RGB")


def _probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,sample_rate,channels:format=duration",
         "-of", "json", str(path)], capture_output=True, text=True, timeout=60, check=True).stdout
    j = json.loads(out)
    info = {"duration": float(j["format"]["duration"]), "audio": False, "fps": 30.0, "w": 1080, "h": 1920, "sr": 44100}
    for s in j.get("streams", []):
        if s.get("codec_type") == "video" and "w_set" not in info:
            info["w"], info["h"] = int(s["width"]), int(s["height"])
            num, _, den = str(s.get("r_frame_rate", "30/1")).partition("/")
            fps = float(num) / float(den or 1) if float(den or 1) else 30.0
            info["fps"] = fps if 5 <= fps <= 60 else 30.0
            info["w_set"] = True
        elif s.get("codec_type") == "audio":
            info["audio"] = True
            info["sr"] = int(s.get("sample_rate") or 44100)
    return info


def append_follow_outro(mp4_path, profile: str = "sport") -> bool:
    """mp4'in sonuna takip kapanışı ekler (yerinde). Başarılıysa True; her hatada orijinal dokunulmadan kalır, False."""
    reason = _next_reason
    set_next_reason("")  # sonraki Reels'e taşmasın
    src = Path(mp4_path)
    try:
        if not src.exists() or src.stat().st_size < 1000:
            return False
        info = _probe(src)
        dur = info["duration"]
        if dur < 1.0 or dur + OUTRO_SEC > MAX_TOTAL_SEC:
            print(f"Takip kapanışı atlandı (süre {dur:.1f} sn).")
            return False
        fps, sr = info["fps"], info["sr"]
        with tempfile.TemporaryDirectory(prefix="outro_") as tmp:
            tmpd = Path(tmp)
            # nabız: 6 kare x 0,3 sn (1.0 / 1.06 dönüşümlü)
            lines = []
            for i in range(6):
                p = tmpd / f"f{i}.png"
                render_outro_frame(profile, 1.06 if i % 2 else 1.0, reason).save(p)
                lines.append(f"file '{p}'\nduration {OUTRO_SEC / 6:.4f}")
            lines.append(f"file '{tmpd / 'f5.png'}'")
            lst = tmpd / "frames.txt"
            lst.write_text("\n".join(lines), encoding="utf-8")
            out = tmpd / "out.mp4"
            vf_main = f"[0:v]fps={fps:.3f},scale={info['w']}:{info['h']},setsar=1,format=yuv420p[mv]"
            vf_out = f"[1:v]fps={fps:.3f},scale={info['w']}:{info['h']},setsar=1,format=yuv420p,trim=duration={OUTRO_SEC},setpts=PTS-STARTPTS[ov]"
            cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-f", "concat", "-safe", "0", "-i", str(lst)]
            if info["audio"]:
                # müzik kapanışta kısılarak devam eder (son parçanın sönümlü tekrarı)
                af = (f"[0:a]aresample={sr},aformat=channel_layouts=stereo,asplit[a1][a2];"
                      f"[a2]atrim=start={max(dur - OUTRO_SEC, 0):.3f},asetpts=PTS-STARTPTS,volume=0.35,"
                      f"afade=t=out:st=0:d={OUTRO_SEC},apad,atrim=duration={OUTRO_SEC}[at]")
                fc = f"{vf_main};{vf_out};{af};[mv][a1][ov][at]concat=n=2:v=1:a=1[v][a]"
                maps = ["-map", "[v]", "-map", "[a]"]
            else:
                cmd += ["-f", "lavfi", "-t", f"{dur + OUTRO_SEC:.3f}", "-i", f"anullsrc=r={sr}:cl=stereo"]
                fc = f"{vf_main};{vf_out};[mv][ov]concat=n=2:v=1:a=0[v]"
                maps = ["-map", "[v]", "-map", "2:a"]
            cmd += ["-filter_complex", fc, *maps,
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", f"{fps:.3f}",
                    "-c:a", "aac", "-ar", str(sr), "-shortest", "-movflags", "+faststart", str(out)]
            subprocess.run(cmd, check=True, timeout=240, capture_output=True)
            new = _probe(out)
            if not new["audio"] or abs(new["duration"] - (dur + OUTRO_SEC)) > 1.0 or new["duration"] > MAX_TOTAL_SEC:
                print(f"Takip kapanışı doğrulanamadı (süre {new['duration']:.1f} sn); orijinal kullanılıyor.")
                return False
            os.replace(out, src)
        print(f"Takip kapanışı eklendi ({dur:.1f} -> {new['duration']:.1f} sn).")
        return True
    except Exception as exc:  # Reels'i asla düşürme
        print(f"Takip kapanışı eklenemedi, orijinal video kullanılıyor: {str(exc)[:200]}")
        return False
