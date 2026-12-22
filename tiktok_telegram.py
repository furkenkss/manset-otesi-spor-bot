"""TikTok için günlük video: haber dışı oyun videosunu üretir, TikTok ekranına sığdırır, Telegram'a yollar.

TikTok'a yüklemeyi furkan elle yapar (denetimsiz uygulamaların API yüklemesi herkese açık olmuyor); bu yüzden TikTok
şifresi/anahtarı YOK. İki mesaj gider: video ve kopyalanmaya hazır açıklama. İçerik `shorts_oyun.pick_game`'den gelir,
tekrar kilidi Shorts'tan ayrıdır (`.tiktok_history.json`). Kullanım: python3 tiktok_telegram.py [--slot HHMM] [--dry-run DİZİN]
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import shorts_content
import shorts_oyun

HISTORY_PATH = Path(__file__).with_name(".tiktok_history.json")
TR = timezone(timedelta(hours=3))
W, H = 1080, 1920
# TikTok arayüzünün kapattığı kenarlar: üst 108, alt 320, sol 60, sağ 120 px. Kaynak videoda içerik x 60-1020,
# y 80-1560 arasındadır; %93 küçültüp sola yaslayınca hepsi güvenli alana girer.
SCALE_W, SCALE_H, OFF_X, OFF_Y = 1004, 1784, 6, 46
MAX_BYTES = 48 * 1024 * 1024  # Telegram Bot API sınırı 50 MB
MAX_TAGS = 5  # TikTok gönderi başına en çok 5 etiket kabul ediyor


def fit_for_tiktok(src, dst) -> str:
    """Videoyu küçültüp güvenli alana taşır; boşalan kenara en dıştaki piksel uzatılır, zemin geçişi kesintisiz görünür."""
    right, bottom = W - SCALE_W - OFF_X, H - SCALE_H - OFF_Y
    chain = (f"scale={SCALE_W}:{SCALE_H}:flags=lanczos,pad={W}:{H}:{OFF_X}:{OFF_Y},"
             f"fillborders=left={OFF_X}:right={right}:top={OFF_Y}:bottom={bottom}:mode=smear")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", chain, "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(dst)],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg hatası: {r.stderr[-300:]}")
    return str(dst)


def build_caption(item: dict) -> str:
    """TikTok'a olduğu gibi yapıştırılacak açıklama."""
    tags = []
    for tag in list(item.get("hashtags") or []) + ["#mansetotesispor"]:
        tag = "#" + re.sub(r"\W", "", tag)
        if len(tag) > 1 and tag.lower() not in [t.lower() for t in tags]:
            tags.append(tag)
    return f"{item['title']}\n\n{item['description']}\n{item['cta']} Yoruma yaz 👇\n\n{' '.join(tags[:MAX_TAGS])}"


def _telegram(method: str, token: str, **kw) -> bool:
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", timeout=120, **kw)
        if r.status_code == 200:
            return True
        print(f"TikTok Telegram: {method} HTTP {r.status_code}")
    except Exception as exc:
        print(f"TikTok Telegram: {method} hatası ({str(exc).replace(token, '***')[:120]})")
    return False


def send(video, caption: str) -> bool:
    """Video gittiyse True. Açıklama ayrı mesajdır: telefonda basılı tutup kopyalamak yeter."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("TikTok Telegram: bot anahtarı ya da sohbet kimliği yok.")
        return False
    if Path(video).stat().st_size > MAX_BYTES:
        print("TikTok Telegram: video 48 MB'tan büyük.")
        return False
    with open(video, "rb") as fh:
        ok = _telegram("sendVideo", token, files={"video": ("tiktok.mp4", fh, "video/mp4")},
                       data={"chat_id": chat, "supports_streaming": "true", "width": W, "height": H,
                             "caption": "🎵 Bugünün TikTok videosu hazır. Açıklaması bir sonraki mesajda."})
    if ok and not (_telegram("sendMessage", token, data={"chat_id": chat, "text": caption})
                   or _telegram("sendMessage", token, data={"chat_id": chat, "text": caption})):
        print("::warning::TikTok açıklaması gönderilemedi, video gitti.")
    return ok


def slot_key(slot: str, now_utc: datetime) -> str:
    """Gece yarısını aşan gecikme önceki günün slotudur."""
    day = now_utc.date()
    if now_utc.strftime("%H%M") < slot:
        day -= timedelta(days=1)
    return f"slot:{day}:{slot}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    ap.add_argument("--dry-run", default="", help="Göndermez; video ve açıklamayı bu dizine yazar")
    args = ap.parse_args(argv)
    if args.slot and not re.fullmatch(r"([01]\d|2[0-3])[0-5]\d", args.slot):
        print(f"::error::Geçersiz slot: {args.slot}")
        return 2
    now = datetime.now(timezone.utc)
    history = shorts_content.load_history(HISTORY_PATH)
    key = slot_key(args.slot, now) if args.slot else ""
    if key and key in history and not args.dry_run:
        print(f"Bu slot zaten gönderildi ({key}), atlanıyor.")
        return 0
    item = shorts_oyun.pick_game(history, now.astimezone(TR))
    if not item:
        print("::warning::TikTok için tekrar olmayan içerik kalmadı, bugün gönderilmedi.")
        return 0
    caption = build_caption(item)
    print(f"TikTok videosu: {item['key']}")
    with tempfile.TemporaryDirectory(prefix="tiktok_") as tmp:
        raw = shorts_oyun.build(item, Path(tmp) / "ham.mp4")
        out = Path(args.dry_run or tmp)
        out.mkdir(parents=True, exist_ok=True)
        video = fit_for_tiktok(raw, out / "tiktok.mp4")
        if args.dry_run:
            (out / "tiktok_aciklama.txt").write_text(caption + "\n", encoding="utf-8")
            print(caption)
            return 0
        if not send(video, caption):
            return 1
    shorts_content.mark_used(item["key"], key, path=HISTORY_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
