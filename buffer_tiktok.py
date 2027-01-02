"""TikTok videosunu Buffer üzerinden kendiliğinden yayınlar (furkan 24.12.2026: "deneyelim"). Sıfır maliyet: ücretsiz plan.

`BUFFER_API_KEY` yoksa kapalıdır, video eskisi gibi Telegram'a gider. Aynı video iki yoldan paylaşılmasın diye sonuç üçe
ayrılır: "ok" (Buffer gönderiyi aldı), "failed" (kesin olarak yayınlanmadı, Telegram'a düşülebilir) ve "unknown"
(gönderi oluşmuş olabilir: elle yükleme istenmez, kontrol istenir). `createPost` bu yüzden asla yeniden denenmez.
Yalnız `BUFFER_TIKTOK_HANDLE` hesabına yayınlar (22.12'de YouTube'da kişisel kanala yükleme yaşandı).

Belgeler: developers.buffer.com (GraphQL `api.buffer.com`, dosya yükleme `uploads.buffer.com`).
Kontrol (yayın yapmaz): python3 buffer_tiktok.py --kontrol
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

API = "https://api.buffer.com"
UPLOAD = "https://uploads.buffer.com/uploads"
DEFAULT_HANDLE = "mansetotesispor"
POLL_SEC, ASSET_TRIES, POST_TRIES = 20, 9, 12  # dosya en çok 3 dk, yayın en çok 4 dk; seyrek sorgu (Buffer kotası X ile ortak)


class BufferError(Exception):
    """sure_not_sent: gönderi kesinlikle oluşmadı."""

    def __init__(self, message: str, sure_not_sent: bool = True):
        super().__init__(message)
        self.sure_not_sent = sure_not_sent


def key() -> str:
    return os.environ.get("BUFFER_API_KEY", "").strip()


def handle() -> str:
    return (os.environ.get("BUFFER_TIKTOK_HANDLE", "").strip() or DEFAULT_HANDLE).lstrip("@").lower()


def _clean(text) -> str:
    return str(text).replace(key() or "\0", "***")[:200]


def _http_error(what: str, r, sure: bool) -> BufferError:
    if r.status_code == 401:
        return BufferError("Buffer anahtarı geçersiz ya da süresi dolmuş (HTTP 401)")
    return BufferError(f"{what}: HTTP {r.status_code} {_clean(getattr(r, 'text', ''))}", sure)


def _graphql(query: str, variables: dict | None = None) -> dict:
    try:
        r = requests.post(API, json={"query": query, "variables": variables or {}},
                          headers={"Authorization": f"Bearer {key()}"}, timeout=60)
        if r.status_code != 200:
            raise _http_error("Buffer", r, r.status_code < 500)
        body = r.json()
    except BufferError:
        raise
    except Exception as exc:  # zaman aşımı/bozuk yanıt: istek sunucuya ulaşmış olabilir
        raise BufferError(f"Buffer yanıt vermedi ({type(exc).__name__})", sure_not_sent=False) from None
    if body.get("errors"):
        raise BufferError(f"Buffer: {_clean('; '.join(str(e.get('message')) for e in body['errors']))}",
                          sure_not_sent=not body.get("data"))
    return body.get("data") or {}


def find_channel() -> tuple:
    """(organizationId, channelId). Hesap adı tutmayan TikTok kanalına asla yayınlanmaz."""
    seen = []
    for org in _graphql("query { account { organizations { id } } }")["account"]["organizations"]:
        data = _graphql("query Channels($input: ChannelsInput!) { channels(input: $input) "
                        "{ id name displayName service isDisconnected isLocked } }", {"input": {"organizationId": org["id"]}})
        for ch in data.get("channels") or []:
            if str(ch.get("service", "")).lower() != "tiktok":
                continue
            names = [str(ch.get(k) or "").strip().lstrip("@").lower() for k in ("name", "displayName")]
            seen.append(names[0])
            if handle() in names:
                if ch.get("isDisconnected") or ch.get("isLocked"):
                    raise BufferError("Buffer'da TikTok bağlantısı kopmuş ya da kilitli, yeniden bağlanmalı")
                return org["id"], ch["id"]
    found = f" Bağlı TikTok hesabı: {', '.join(seen)}." if seen else ""
    raise BufferError(f"Buffer'da @{handle()} TikTok hesabı bulunamadı.{found}")


def upload(video, org_id: str) -> str:
    """Dosyayı Buffer'a yükler (herkese açık adres gerekmez), hazır olan dosyanın kimliğini döner."""
    data = Path(video).read_bytes()
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}"
                    for k, v in (("filename", "tiktok.mp4"), ("organizationId", org_id)))
    try:
        r = requests.post(UPLOAD, data=data, timeout=300, headers={
            "Authorization": f"Bearer {key()}", "Tus-Resumable": "1.0.0", "Upload-Length": str(len(data)),
            "Upload-Metadata": meta, "Content-Type": "application/offset+octet-stream"})
        if r.status_code not in (200, 201):
            raise _http_error("Buffer'a video yüklenemedi", r, True)
        asset = r.json()
        asset_id, state = asset["id"], str(asset.get("status") or "").lower()
    except BufferError:
        raise
    except Exception as exc:
        raise BufferError(f"Buffer'a video yüklenemedi ({type(exc).__name__})") from None
    for _ in range(ASSET_TRIES):
        if state == "ready":
            return asset_id
        time.sleep(POLL_SEC)
        try:
            edges = _graphql("query GetAssets($input: AssetsInput!) { assets(input: $input) { edges { node { id status } } } }",
                             {"input": {"organizationId": org_id, "ids": [asset_id]}})["assets"]["edges"]
            state = str(edges[0]["node"]["status"]).lower() if edges else state
        except BufferError as exc:
            raise BufferError(str(exc)) from None  # henüz gönderi yok
        if state in ("failed", "error"):
            break
    raise BufferError(f"Buffer videoyu işleyemedi (durum: {state or 'yok'})")


def create_post(channel_id: str, asset_id: str, caption: str, ai: bool) -> dict:
    inp = {"channelId": channel_id, "text": caption, "schedulingType": "automatic", "mode": "shareNow",
           "assets": [{"video": {"id": asset_id}}], "metadata": {"tiktok": {"isAiGenerated": bool(ai)}}}
    res = _graphql("mutation Post($input: CreatePostInput!) { createPost(input: $input) { __typename "
                   "... on PostActionSuccess { post { id status externalLink } } ... on MutationError { message } } }",
                   {"input": inp}).get("createPost") or {}
    if res.get("post"):
        return res["post"]
    if res.get("message"):
        raise BufferError(f"Buffer gönderiyi kabul etmedi: {_clean(res['message'])}")
    raise BufferError("Buffer'dan anlaşılmayan yanıt", sure_not_sent=False)


def wait_post(post: dict) -> tuple:
    """(durum, bağlantı, hata). Süre dolarsa son görülen durum döner; Buffer yayını kendisi sürdürür."""
    state, link, error = str(post.get("status") or "").lower(), post.get("externalLink") or "", ""
    for _ in range(POST_TRIES):
        if state in ("sent", "error"):
            break
        time.sleep(POLL_SEC)
        try:
            now = _graphql("query Post($input: PostInput!) { post(input: $input) { status externalLink error { message } } }",
                           {"input": {"id": post["id"]}})["post"]
        except (BufferError, KeyError, TypeError):
            continue
        state, link = str(now.get("status") or state).lower(), now.get("externalLink") or link
        error = (now.get("error") or {}).get("message") or ""
    return state, link, error


def publish(video, caption: str, ai: bool = False) -> tuple:
    """("ok" | "failed" | "unknown", kullanıcıya söylenecek kısa not)."""
    try:
        org_id, channel_id = find_channel()
        asset_id = upload(video, org_id)
    except BufferError as exc:  # gönderi oluşturma aşamasına gelinmedi
        return "failed", str(exc)
    except Exception as exc:
        return "failed", f"Buffer hatası ({type(exc).__name__})"
    try:
        post = create_post(channel_id, asset_id, caption, ai)
    except BufferError as exc:
        return ("failed" if exc.sure_not_sent else "unknown"), str(exc)
    except Exception as exc:
        return "unknown", f"Buffer hatası ({type(exc).__name__})"
    state, link, error = wait_post(post)
    if state == "sent":
        return "ok", f"✅ TikTok'ta yayınlandı.{' ' + link if link else ''}"
    if state == "error":
        return "failed", f"TikTok yayını reddetti: {_clean(error) or 'neden belirtilmedi'}"
    return "ok", "⏳ TikTok videosu Buffer kuyruğunda, birazdan yayınlanır. Elle yükleme."


def check() -> int:
    """Yayın yapmadan: anahtar, hesap ve video yükleme izni. Kısa bir deneme klibi Buffer'ın dosyalarına yüklenir."""
    if not key():
        print("::error::BUFFER_API_KEY tanımlı değil (repo secret'ı).")
        return 1
    try:
        org_id, _ = find_channel()
        print(f"Anahtar geçerli, @{handle()} TikTok hesabı bağlı.")
        with tempfile.TemporaryDirectory(prefix="buffer_") as tmp:
            clip = Path(tmp) / "deneme.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=4:r=30",
                            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)], check=True, timeout=120)
            upload(clip, org_id)
        print("Video yükleme çalışıyor. Hiçbir şey yayınlanmadı.")
        return 0
    except Exception as exc:
        print(f"::error::{_clean(exc)}")
        return 1


_POSTS = ("query Posts($input: PostsInput!) { posts(input: $input, first: 100) "
          "{ edges { node { text dueAt metrics { type value } } } } }")


def measure(history: list) -> int:
    """Yalnız okur: TikTok gönderilerinin ölçümü, logo denemesinin iki koluyla (`tiktok_telegram.logo_mark`)."""
    marks = [p for p in (str(k).split(":", 4) for k in history) if p[0] == "logo" and len(p) == 5]
    org, channel = find_channel()
    data = _graphql(_POSTS, {"input": {"organizationId": org, "filter": {"channelIds": [channel], "status": ["sent"]}}})
    views = {}
    for edge in (data.get("posts") or {}).get("edges") or []:
        node = edge.get("node") or {}
        title = str(node.get("text") or "").split("\n", 1)[0].strip()
        m = {str(x.get("type")): x.get("value") for x in node.get("metrics") or []}
        day = str(node.get("dueAt"))[:10]  # başlık günden güne aynı olabilir (hafıza oyunu)
        arm = next((p[2] for p in marks if p[1] == day and title.startswith(p[4].strip())), "-")
        print("TTM " + json.dumps({"gun": str(node.get("dueAt"))[:16], "logo": arm, "baslik": title[:70], "olcum": m}, ensure_ascii=False))
        if m.get("views") is not None:
            views.setdefault(arm, []).append(float(m["views"]))
    for arm, v in sorted(views.items()):
        print(f"ÖZET logo={arm}: {len(v)} video, ortalama {sum(v) / len(v):.0f}, ortanca {sorted(v)[len(v) // 2]:.0f}")
    return 0


if __name__ == "__main__":
    if "--olcum" in sys.argv:
        sys.exit(measure(json.loads(Path(".tiktok_history.json").read_text(encoding="utf-8"))))
    sys.exit(check() if "--kontrol" in sys.argv else 2)
