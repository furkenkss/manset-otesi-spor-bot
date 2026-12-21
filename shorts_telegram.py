import os
import re
import requests

MAX_BYTES = 48 * 1024 * 1024  # Telegram Bot API 50 MB limiti için güvenli pay
TITLE_MAX = 100

# Düşük izlenmeli fixture / standings çıkarıldı.
ELIGIBLE_KINDS = {
    "match_end",
    "match_flow",
    "derby",
    "record",
    "comparison",
    "quiz",
}

# Her zaman yüksek potansiyelli kabul edilen Shorts-native türler
ALWAYS_WORTHY_KINDS = {"derby", "record", "comparison", "quiz"}

# Maç sonu / maç akışı için kanca (hook) anahtar kelimeleri
HOOK_RE = re.compile(
    r"(derbi|rekor|ilk kez|tarih[iî]|sürpriz|mucize|son dakika|90\+|uzatma|"
    r"kırmızı kart|penaltı|fark|hezi[m]?et|geri dönüş|şok|yıllar sonra|sezon sonra|"
    r"galatasaray|fenerbahçe|beşiktaş|trabzonspor|milli takım|arda güler|"
    r"euroleague|şampiyonlar ligi|uefa|kupa|final|yarı final)",
    re.IGNORECASE,
)


def _clean_title(title: str) -> str:
    text = re.sub(r"\s+", " ", (title or "").strip())
    if len(text) > TITLE_MAX:
        text = text[: TITLE_MAX - 1].rstrip() + "…"
    return text


def is_shorts_worthy(title: str, kind: str) -> bool:
    """Shorts'ta izlenmeye değer yüksek potansiyelli içerikleri süzer."""
    k = (kind or "").strip().lower()
    if k not in ELIGIBLE_KINDS:
        return False

    if os.environ.get("SHORTS_STRICT", "1").strip() == "0":
        return True

    if k in ALWAYS_WORTHY_KINDS:
        return True

    return bool(HOOK_RE.search(title or ""))


def send_reel_for_shorts(video_path: str, title: str, kind: str) -> bool:
    """Uygun ve ilgi çekici Reels'i önerilen YouTube başlığıyla Telegram'a yollar."""
    if os.environ.get("SHORTS_TELEGRAM", "1").strip() == "0":
        return False

    if not is_shorts_worthy(title, kind):
        print(f"Shorts Telegram: düşük Shorts potansiyeli, atlandı ({kind}).")
        return False

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False

    if not video_path or not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
        print("Shorts Telegram: video dosyası yok, atlandı.")
        return False

    size = os.path.getsize(video_path)
    if size > MAX_BYTES:
        print(f"Shorts Telegram: video çok büyük ({size / (1024 * 1024):.1f} MB), atlandı.")
        return False

    yt_title = _clean_title(title)
    caption = (
        f"🎬 YouTube Shorts Adayı ({kind})\n\n"
        f"Başlık:\n{yt_title}\n\n"
        "💡 İpucu: İlk 1,5 saniye kancalı ve sesli yükle."
    )[:1024]

    url = f"https://api.telegram.org/bot{token}/sendVideo"
    try:
        with open(video_path, "rb") as fh:
            resp = requests.post(
                url,
                data={
                    "chat_id": chat_id,
                    "caption": caption,
                    "supports_streaming": "true",
                },
                files={"video": (f"shorts_{kind}.mp4", fh, "video/mp4")},
                timeout=90,
            )
        if resp.status_code == 200:
            print(f"Shorts Telegram: gönderildi ({kind}).")
            return True
        print(f"Shorts Telegram: gönderilemedi (HTTP {resp.status_code}).")
        return False
    except Exception as exc:
        msg = str(exc).replace(token, "***")
        print(f"Shorts Telegram: gönderilemedi ({msg[:120]}).")
        return False
