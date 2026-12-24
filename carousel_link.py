"""Carousel yayınlanınca gönderi linkini Telegram'a yollar (kullanıcı isteği 24.12.2026; iki repoda aynı dosya).

Instagram API Story'ye gönderi bağlantısı eklemeye izin vermiyor; kullanıcı linke dokunup gönderiyi elle Story'sine ekler.
Yayın bittikten sonra çalışır, hata turu düşürmez. Hata metni yazılmaz: istek adresinde token olabilir.
Elle örnek (yalnız okur, Instagram'a bir şey yayınlamaz): python3 carousel_link.py --ara "deprem çantası" --handle @manset.otesi"""
import argparse
import os
import sys

import requests

import account_guard
from graph_config import GRAPH_BASE


def message(handle: str, caption: str, link: str) -> str:
    title = next((line.strip() for line in (caption or "").splitlines() if line.strip()), "")[:120]
    lines = [f"📤 Yeni carousel yayında ({handle})", title, link or f"https://www.instagram.com/{handle.lstrip('@')}/",
             "", "Story'ne eklemek için: linke dokun → kağıt uçak → Hikayene ekle"]
    return "\n".join(lines)


def _telegram(text: str) -> bool:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": text}, timeout=15)
        return r.status_code < 400
    except Exception as exc:  # noqa: BLE001
        print(f"Carousel linki Telegram'a gönderilemedi: {type(exc).__name__}")
        return False


def _permalink(media_id: str, access_token: str) -> str:
    try:
        r = requests.get(f"{GRAPH_BASE}/{media_id}",
                         params={"fields": "permalink", "access_token": access_token}, timeout=20)
        return (r.json() or {}).get("permalink", "") if r.status_code < 400 else ""
    except Exception as exc:  # noqa: BLE001
        print(f"Gönderi linki okunamadı: {type(exc).__name__}")
        return ""


def send(media_id: str, access_token: str, caption: str, handle: str) -> bool:
    """Yayınlanan carousel'in linkini yollar. Link okunamazsa profil linki gider."""
    try:
        link = _permalink(media_id, access_token) if media_id and account_guard.nonessential_api_allowed() else ""
        ok = _telegram(message(handle, caption, link))
        if ok:
            print("Carousel linki Telegram'a gönderildi.")
        return ok
    except Exception as exc:  # noqa: BLE001
        print(f"Carousel linki atlandı: {type(exc).__name__}")
        return False


def _tr_lower(text: str) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").lower()


def pick(items: list, search: str = "") -> dict | None:
    """Son gönderilerden: açıklamasında `search` geçen ilk gönderi; boşsa ilk carousel. (Akış duraklatılmışken
    carousel Reels olarak çıktığı için aramada gönderi türüne bakılmaz.)"""
    for item in items:
        if search:
            if _tr_lower(search) in _tr_lower(item.get("caption", "")):
                return item
        elif item.get("media_type") == "CAROUSEL_ALBUM":
            return item
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ara", default="", help="açıklamada aranacak sözcük (boş: son carousel)")
    parser.add_argument("--handle", default="@manset.otesi")
    args = parser.parse_args()
    user, token = os.getenv("IG_USER_ID", "").strip(), os.getenv("IG_ACCESS_TOKEN", "").strip()
    try:
        r = requests.get(f"{GRAPH_BASE}/{user}/media", timeout=20,
                         params={"fields": "caption,permalink,media_type", "limit": 50, "access_token": token})
    except Exception as exc:  # noqa: BLE001
        print(f"Gönderiler okunamadı: {type(exc).__name__}")
        return 1
    if r.status_code >= 400:
        print(f"Gönderiler okunamadı: HTTP {r.status_code}")
        return 1
    item = pick((r.json() or {}).get("data", []), args.ara.strip())
    if not item:
        print("Aranan gönderi son 50 gönderide bulunamadı.")
        return 1
    print(f"Bulunan gönderi: {item.get('media_type')} {item.get('permalink')}")
    if not _telegram(message(args.handle, item.get("caption", ""), item.get("permalink", ""))):
        print("Telegram mesajı gönderilemedi (secret eksik ya da hata).")
        return 1
    print("Telegram mesajı gönderildi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
