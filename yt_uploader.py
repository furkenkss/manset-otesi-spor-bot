"""
Zero-cost YouTube Shorts auto-uploader using the official YouTube Data API v3.

Required GitHub Secrets / env vars:
  - YT_CLIENT_ID
  - YT_CLIENT_SECRET
  - YT_REFRESH_TOKEN
  - YT_CHANNEL_HANDLE: videoların yükleneceği kanal (@ad). İzin başka kanala aitse yükleme yapılmaz.

Optional env vars:
  - YT_PRIVACY: "public" (default), "unlisted", or "private"
  - YT_CATEGORY_ID: "17" (Sports, default)
  - TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID: optional notification with published link
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Optional

try:
    import requests
except ImportError:
    requests = None  # type: ignore

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

import kayit
import shorts_tespit

# readonly: yüklemeden ÖNCE iznin hangi kanala ait olduğunu görmek için
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
# Kullanıcının kişisel kanalı: buraya hiçbir koşulda yükleme yapılmaz (kullanıcı isteği 22.12.2026)
BLOCKED_HANDLES = {"furkenkss"}
TOKEN_URI = "https://oauth2.googleapis.com/token"
TITLE_MAX = 100
DESC_MAX = 5000
# Son başarısız yüklemenin nedeni (anahtarlar silinmiş): youtube_mac_sonu kota/izin hatasında duraklamak için okur
last_error = ""


def _ensure_shorts_tag(text: str, max_len: int) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if "#shorts" not in clean.lower() and len(clean) + 8 <= max_len:
        clean = f"{clean} #Shorts"
    if len(clean) > max_len:
        clean = clean[: max_len - 1].rstrip() + "…"
    return clean


def _note(message: str) -> None:
    kayit.yaz(message, "youtube")


def _handle(value: str) -> str:
    return (value or "").strip().lstrip("@").lower()


def key_format_report(client_id: str, client_secret: str, refresh_token: str) -> str:
    """İzin hatasında hangi anahtarın yanlış yapıştırıldığını biçiminden söyler; anahtarın içeriğini yazmaz."""
    notes = []
    if not re.fullmatch(r"\d+-[a-z0-9]+\.apps\.googleusercontent\.com", client_id):
        notes.append("YT_CLIENT_ID biçimi hatalı")
    if client_secret.startswith("1//") or client_secret.startswith("ya29."):
        notes.append("YT_CLIENT_SECRET alanına token yapıştırılmış")
    elif "googleusercontent" in client_secret:
        notes.append("YT_CLIENT_SECRET alanına Client ID yapıştırılmış")
    elif "*" in client_secret or "•" in client_secret or "…" in client_secret:
        notes.append("YT_CLIENT_SECRET gizlenmiş haliyle kopyalanmış")
    elif not re.fullmatch(r"GOCSPX-[A-Za-z0-9_-]{28}", client_secret):
        notes.append(f"YT_CLIENT_SECRET biçimi beklenenden farklı ({'GOCSPX- ile başlıyor' if client_secret.startswith('GOCSPX-') else 'GOCSPX- ile başlamıyor'}, "
                     f"{len(client_secret)} karakter, beklenen 35)")
    if not refresh_token.startswith("1//"):
        notes.append("YT_REFRESH_TOKEN 1// ile başlamıyor")
    return "; ".join(notes) or "üç anahtarın da biçimi doğru görünüyor"


def check_channel(youtube) -> str:
    """İzin beklenen kanala ait değilse açıklama döner (yükleme yapılmaz); her şey tamamsa boş metin."""
    want = _handle(os.environ.get("YT_CHANNEL_HANDLE", ""))
    if not want:
        return "YT_CHANNEL_HANDLE ayarlı değil, hangi kanala yükleneceği belli değil."
    items = (youtube.channels().list(part="snippet", mine=True).execute() or {}).get("items") or []
    bad = f"YouTube izni beklenen kanala (@{want}) ait değil"
    if not items:
        return f"{bad}: izin verilen Google hesabında YouTube kanalı yok."
    got = [_handle((i.get("snippet") or {}).get("customUrl", "")) for i in items]
    if want in BLOCKED_HANDLES or BLOCKED_HANDLES & set(got):
        return f"{bad}: kişisel kanal seçilmiş."
    if len(got) != 1:
        return f"{bad}: birden çok kanal döndü."
    if got[0] == want:
        return ""
    # Yeni kanalda customUrl boş ya da eski olabilir: kullanıcı adının gerçek sahibini kanal kimliğiyle karşılaştır
    owner = (youtube.channels().list(part="id", forHandle=want).execute() or {}).get("items") or []
    if len(owner) == 1 and owner[0].get("id") and owner[0]["id"] == items[0].get("id"):
        return ""
    # Kanalın adı herkese açık loga yazılmaz, yalnız nedenin türü
    why = "kanalın kullanıcı adı yok" if not got[0] else "başka bir kanal seçilmiş"
    return f"{bad}: {why}" + ("." if owner else f"; @{want} adında bir kanal da bulunamadı.")


THUMB_WAIT_SEC, THUMB_STEP_SEC = 240, 10


def set_thumbnail(youtube, video_id: str, path: str, sleep=time.sleep) -> Optional[bool]:
    """Shorts'a özel kapak (API 3.11.2026'dan beri destekliyor). YouTube videoyu işlemeyi bitirmeden konan kapak
    tutmadığı için beklenir. Kanal telefonla doğrulanmamışsa 403 döner. Hata yüklemeyi başarısız saymaz.
    None: YouTube'un kapak sınırı (429) doldu, arıza değil; False: başka hata."""
    try:
        for _ in range(THUMB_WAIT_SEC // THUMB_STEP_SEC):
            items = (youtube.videos().list(part="processingDetails", id=video_id).execute() or {}).get("items") or []
            if items and (items[0].get("processingDetails") or {}).get("processingStatus") == "succeeded":
                break
            sleep(THUMB_STEP_SEC)
        youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(path, mimetype="image/jpeg")).execute()
        print(f"Kapak eklendi: {video_id}")
        return True
    except Exception as exc:
        print(f"::warning::Kapak eklenemedi ({video_id}): {str(exc)[:240]}")
        _note(f"⚠️ YouTube kapağı eklenemedi ({video_id}): {str(exc)[:200]}")
        return None if "HttpError 429" in str(exc) else False


def upload_short(
    video_path: str,
    title: str,
    description: str = "",
    tags: Optional[list[str]] = None,
    privacy: Optional[str] = None,
    thumbnail: str = "",
) -> Optional[str]:
    """Uploads an MP4 to YouTube Shorts and returns the Shorts URL on success."""
    global last_error
    last_error = ""
    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_REFRESH_TOKEN", "").strip()

    if not (client_id and client_secret and refresh_token):
        last_error = "YT_CLIENT_ID, YT_CLIENT_SECRET veya YT_REFRESH_TOKEN secret'ı eksik."
        print(f"HATA: {last_error}")
        return None

    if not video_path or not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
        print(f"HATA: Video dosyası bulunamadı veya boş: {video_path}")
        return None

    yt_privacy = (privacy or os.environ.get("YT_PRIVACY", "public")).strip().lower()
    if yt_privacy not in ("public", "unlisted", "private"):
        yt_privacy = "public"

    category_id = os.environ.get("YT_CATEGORY_ID", "17").strip() or "17"
    final_title = _ensure_shorts_tag(title, TITLE_MAX)

    raw_desc = (description or "").strip()
    if "#shorts" not in raw_desc.lower():
        raw_desc = (raw_desc + "\n\n#Shorts #Spor").strip()
    final_desc = shorts_tespit.with_footer(raw_desc, DESC_MAX)

    final_tags = list(dict.fromkeys((tags or []) + ["Shorts", "Spor"]))[:15]

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )

    try:
        youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
        problem = check_channel(youtube)
        if problem:
            last_error = problem
            print(f"HATA: {problem} Yükleme yapılmadı.")
            _note(f"⚠️ YouTube Shorts yüklenmedi: {problem}")
            return None
        print(f"Kanal doğrulandı: @{_handle(os.environ['YT_CHANNEL_HANDLE'])}")
        body = {
            "snippet": {
                "title": final_title,
                "description": final_desc,
                "tags": final_tags,
                "categoryId": category_id,
                "defaultLanguage": "tr",
                "defaultAudioLanguage": "tr",
            },
            "status": {
                "privacyStatus": yt_privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=5 * 1024 * 1024, resumable=True)
        req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

        response = None
        while response is None:
            _, response = req.next_chunk()

        vid_id = (response or {}).get("id", "")
        if not vid_id:
            print("HATA: YouTube API video kimliği döndürmedi.")
            return None

        url = f"https://youtube.com/shorts/{vid_id}"
        print(f"YOUTUBE YÜKLENDİ ({yt_privacy}): {url}")
        if thumbnail:
            set_thumbnail(youtube, vid_id, thumbnail)
        return url
    except HttpError as exc:
        msg = str(exc)
        for s in (client_id, client_secret, refresh_token):
            if s:
                msg = msg.replace(s, "***")
        last_error = msg[:500]
        print(f"YouTube API hatası: {msg[:240]}")
        _note(f"⚠️ YouTube Shorts yüklenemedi:\n{msg[:200]}")
        return None
    except Exception as exc:
        msg = str(exc)
        for s in (client_id, client_secret, refresh_token):
            if s:
                msg = msg.replace(s, "***")
        last_error = msg[:500]
        print(f"YouTube yükleme hatası: {msg[:240]}")
        if "invalid_client" in msg or "unauthorized_client" in msg or "invalid_grant" in msg:
            print(f"Anahtar biçimi: {key_format_report(client_id, client_secret, refresh_token)}")
        _note(f"⚠️ YouTube Shorts yüklenemedi:\n{msg[:200]}")
        return None


def client():
    creds = Credentials(token=None, refresh_token=os.environ.get("YT_REFRESH_TOKEN", "").strip(), token_uri=TOKEN_URI,
                        client_id=os.environ.get("YT_CLIENT_ID", "").strip(),
                        client_secret=os.environ.get("YT_CLIENT_SECRET", "").strip(), scopes=SCOPES)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def check_videos(ids: list[str]) -> int:
    """Videoların YouTube'daki gerçek görünürlüğünü yazar (yalnız okur). Hepsi herkese açıksa 0 döner."""
    youtube = client()
    items = (youtube.videos().list(part="status", id=",".join(ids)).execute() or {}).get("items") or []
    found = {i.get("id"): i.get("status") or {} for i in items}
    for vid in ids:
        st = found.get(vid)
        extra = " ".join(str(st[k]) for k in ("failureReason", "rejectionReason") if st.get(k)) if st else ""
        print(f"{vid}: " + (f"{st.get('privacyStatus')} / {st.get('uploadStatus')} {extra}".strip() if st else "bulunamadı"))
    return 0 if all((found.get(v) or {}).get("privacyStatus") == "public" for v in ids) else 1


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="MP4 dosyasını YouTube Shorts'a yükler")
    parser.add_argument("--check", default="", help="Yükleme yapma; virgüllü video kimliklerinin görünürlüğünü yaz")
    parser.add_argument("--video", default="")
    parser.add_argument("--meta", default="", help="shorts_generator.py --meta-out dosyası (başlık, açıklama, anahtar)")
    parser.add_argument("--title", default="")
    parser.add_argument("--description", default="")
    parser.add_argument("--privacy", choices=["public", "unlisted", "private"], default=None)
    parser.add_argument("--slot-key", default="", help="Zamanlı turun kilit anahtarı; yükleme başarılıysa kaydedilir")
    args = parser.parse_args()
    if args.check:
        ids = [v.strip() for v in args.check.split(",") if v.strip()]
        try:
            return check_videos(ids)
        except Exception as exc:
            print(f"HATA: görünürlük okunamadı ({type(exc).__name__}).")
            return 1

    meta = {}
    if args.meta:
        with open(args.meta, encoding="utf-8") as fh:
            meta = json.load(fh)
    title = args.title or meta.get("title", "")
    if not title:
        print("HATA: başlık yok (--title ya da --meta gerekli).")
        return 1
    import shorts_denetim
    if not shorts_denetim.approved(args.video, meta):
        print("HATA: video yayın öncesi denetimden geçmemiş ya da sonradan değişmiş, yüklenmedi.")
        _note("⚠️ YouTube Shorts yüklenmedi: video denetim onayı taşımıyor.")
        return 1
    url = upload_short(args.video, title, args.description or meta.get("description", ""), tags=meta.get("tags"),
                       privacy=args.privacy,
                       **({"thumbnail": meta["thumbnail"]} if meta.get("thumbnail") else {}))
    if not url:
        return 1
    # İçerik yalnız gerçekten yayınlandıysa 'kullanıldı' sayılır
    import shorts_content
    shorts_content.mark_used(meta.get("key", ""), args.slot_key)
    return 0


if __name__ == "__main__":
    sys.exit(main())
