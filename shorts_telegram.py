# -*- coding: utf-8 -*-
"""YouTube Shorts denemesi için: yayınlanan uygun Reels'in temiz dosyasını Telegram'a gönderir.

Kullanıcı Shorts'u şimdilik elle yüklüyor (21.12.2026 kararı, 2 haftalık deneme). Instagram'dan indirilen
videoya filigran eklenebildiği ve `media` dalı dosyaları yalnız ~2 saat tuttuğu için, Instagram'a giden aynı
mp4 Telegram'a da gönderilir; altında önerilen YouTube başlığı olur.

- Yalnız tamamen kendi grafiğimiz olan Reels türleri: günün fikstürü, maç sonu (çizim ya da maç akışı),
  maç akışı özel videosu, puan durumu. Haber sitesi videosu, haber fotoğrafı kurgusu, stok klipli listeler
  GÖNDERİLMEZ (YouTube'da telif riski).
- Hiçbir hata turu düşürmez; yalnız log yazar. `SHORTS_TELEGRAM=0` tamamen kapatır.
- DRY_RUN'da `requests.post` sahte olduğu için hiçbir şey gitmez (dry_run.py Telegram'ı yakalar).
"""
import os
from pathlib import Path

import requests

# Telegram Bot API sendVideo sınırı 50 MB; payı bırak
MAX_BYTES = 48 * 1024 * 1024
TITLE_MAX = 100  # YouTube başlık sınırı

ELIGIBLE_KINDS = {"fixture", "match_end", "match_flow", "standings"}


def youtube_title(text: str) -> str:
    """Tek satır, en çok 100 karakter."""
    t = " ".join(str(text or "").split())
    if len(t) > TITLE_MAX:
        t = t[: TITLE_MAX - 1].rstrip() + "…"
    return t


def send_reel_for_shorts(video_path, title: str, kind: str) -> bool:
    """Uygun türdeki Reels'i Telegram'a video olarak yollar. Gönderildiyse True."""
    token = ""
    try:
        if os.getenv("SHORTS_TELEGRAM", "1").strip() == "0":
            return False
        if kind not in ELIGIBLE_KINDS:
            return False
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
        if not token or not chat:
            return False
        p = Path(video_path)
        if not p.exists() or p.stat().st_size == 0:
            print("Shorts Telegram: video dosyası yok, atlandı.")
            return False
        if p.stat().st_size > MAX_BYTES:
            print(f"Shorts Telegram: video çok büyük ({p.stat().st_size // (1024 * 1024)} MB), atlandı.")
            return False
        yt = youtube_title(title)
        caption = f"🎬 YouTube Shorts için\n\nBaşlık:\n{yt}"
        with p.open("rb") as fh:
            r = requests.post(
                f"https://api.telegram.org/bot{token}/sendVideo",
                data={"chat_id": chat, "caption": caption[:1024], "supports_streaming": "true"},
                files={"video": (f"shorts_{kind}.mp4", fh, "video/mp4")},
                timeout=90,
            )
        ok = getattr(r, "status_code", 0) == 200
        print(f"Shorts Telegram: {'gönderildi' if ok else 'gönderilemedi (HTTP ' + str(getattr(r, 'status_code', '?')) + ')'} ({kind}).")
        return ok
    except Exception as exc:  # tur asla düşmesin
        msg = str(exc).replace(token, "***") if token else str(exc)  # token URL'de; loga sızmasın
        print(f"Shorts Telegram: gönderilemedi ({msg[:120]}).")
        return False
