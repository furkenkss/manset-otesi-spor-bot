"""DRY_RUN=1 deneme modu.

Bot gerçek haberleri/skorları çeker, Gemini ajanlarını gerçekten çalıştırır, tüm görselleri ve videoları üretir;
ama Instagram Graph API, ImgBB, Telegram ve Discord çağrıları SAHTEDİR. Hiçbir şey yayınlanmaz, kimseye mesaj gitmez.

Üretilen her görsel ve her "yayınlanacak" açıklama `dryrun_out/` klasörüne yazılır:
  - 01_imgbb_post_image.jpg ...  (Instagram'a gidecek görseller, sırasıyla)
  - log.jsonl                    (her sahte API çağrısı: adım, açıklama, medya adresi)
Workflow, deneme bitince bu klasörü `media` dalına koyar; böylece çıktılar açılıp gözle kontrol edilebilir.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

OUT_DIR = Path("dryrun_out")
_FAKE_HOST = "https://dryrun.local/"
_counter = {"n": 0}


class _FakeResponse:
    def __init__(self, payload: dict | None = None, status: int = 200, content: bytes | None = None, ctype: str = "application/json"):
        self._payload = payload or {}
        self.status_code = status
        self.ok = status < 400
        self.text = json.dumps(self._payload, ensure_ascii=False) if content is None else ""
        self.content = content if content is not None else self.text.encode("utf-8")
        self.headers = {"Content-Type": ctype}

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size: int = 8192):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i:i + chunk_size]

    def close(self):
        return None


def _next(prefix: str) -> str:
    _counter["n"] += 1
    return f"{_counter['n']:02d}_{prefix}"


def _log(entry: dict) -> None:
    OUT_DIR.mkdir(exist_ok=True)
    entry["t"] = time.strftime("%H:%M:%S")
    with (OUT_DIR / "log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _save_upload(files, data) -> str:
    """ImgBB'ye gidecek dosyayı dryrun_out'a kopyalar, sahte ama tutarlı bir URL döner."""
    OUT_DIR.mkdir(exist_ok=True)
    src = None
    if files and "image" in files:
        fobj = files["image"]
        src = getattr(fobj, "name", None)
    name = _next("imgbb_" + (Path(src).name if src else "image.jpg"))
    dest = OUT_DIR / name
    if src and Path(src).exists():
        shutil.copyfile(src, dest)
    return _FAKE_HOST + name


def install(requests_mod) -> None:
    """requests.post/get'i URL'ye göre sahteye yönlendirir. Gemini, RSS, ESPN, GitHub gerçek kalır."""
    if getattr(requests_mod, "_dryrun_installed", False):
        return
    real_post, real_get = requests_mod.post, requests_mod.get
    OUT_DIR.mkdir(exist_ok=True)
    print("::notice::DRY_RUN açık: Instagram/ImgBB/Telegram/Discord çağrıları sahte, hiçbir şey yayınlanmayacak.")

    def post(url, *args, **kwargs):
        u = str(url)
        data = kwargs.get("data") or kwargs.get("params") or {}
        if "graph.facebook.com" in u or "graph.instagram.com" in u:
            step = u.rsplit("/", 1)[-1]
            entry = {"api": "instagram", "step": step}
            if isinstance(data, dict):
                for k in ("caption", "image_url", "video_url", "media_type", "children", "is_carousel_item", "message"):
                    if data.get(k):
                        entry[k] = data[k]
            _log(entry)
            if step == "media_publish":
                return _FakeResponse({"id": f"dry_pub_{_counter['n']}"})
            return _FakeResponse({"id": f"dry_{_next('obj')}"})
        if "api.imgbb.com" in u:
            fake_url = _save_upload(kwargs.get("files"), data)
            _log({"api": "imgbb", "url": fake_url})
            return _FakeResponse({"data": {"url": fake_url, "display_url": fake_url}})
        if "api.telegram.org" in u or "discord.com/api/webhooks" in u or "discordapp.com/api/webhooks" in u:
            msg = ""
            if isinstance(data, dict):
                msg = str(data.get("text") or data.get("content") or "")[:500]
            js = kwargs.get("json")
            if not msg and isinstance(js, dict):
                msg = str(js.get("text") or js.get("content") or "")[:500]
            _log({"api": "bildirim", "message": msg})
            return _FakeResponse({"ok": True, "result": {}})
        return real_post(url, *args, **kwargs)

    def get(url, *args, **kwargs):
        u = str(url)
        if "graph.facebook.com" in u or "graph.instagram.com" in u:
            params = kwargs.get("params") or {}
            fields = str(params.get("fields", "")) if isinstance(params, dict) else ""
            if "status_code" in fields:
                return _FakeResponse({"status_code": "FINISHED", "id": "dry"})
            if "expires_at" in u or "debug_token" in u:
                return _FakeResponse({"data": {"is_valid": True, "expires_at": int(time.time()) + 50 * 86400}})
            return _FakeResponse({"id": "dry", "permalink": _FAKE_HOST + "post", "media_type": "IMAGE",
                                  "media_product_type": "FEED", "data": [], "comments_count": 0, "like_count": 0})
        if u.startswith(_FAKE_HOST):
            p = OUT_DIR / u[len(_FAKE_HOST):]
            if p.exists():
                ctype = "video/mp4" if p.suffix == ".mp4" else "image/jpeg"
                return _FakeResponse(content=p.read_bytes(), ctype=ctype)
            return _FakeResponse(status=404)
        if "api.telegram.org" in u:
            return _FakeResponse({"ok": True, "result": []})
        return real_get(url, *args, **kwargs)

    requests_mod.post = post
    requests_mod.get = get
    requests_mod._dryrun_installed = True


# media dalı herkese açık: metin çıktısındaki anahtar/token biçimindeki her şey maskelenir. 22.12.2026'da bir teşhis
# denemesi yabancı sitenin ham HTML'ini (içinde o sitenin Google anahtarları) dala koydu, GitHub sızıntı uyarısı açtı.
_TEXT_SUFFIXES = {".html", ".htm", ".txt", ".json", ".jsonl", ".log", ".xml", ".js", ".csv", ".md"}
_SECRET_RE = re.compile(
    rb"AIza[0-9A-Za-z_\-]{30,}"  # Google
    rb"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"
    rb"|EAA[A-Za-z0-9]{40,}|IG(?:AA|Q)[A-Za-z0-9_\-]{40,}"  # Meta / Instagram
    rb"|\d{8,10}:AA[A-Za-z0-9_\-]{30,}"  # Telegram
    rb"|(?<=api/webhooks/)\d+/[A-Za-z0-9_\-]+"  # Discord
    rb"|GOCSPX-[A-Za-z0-9_\-]{10,}|ya29\.[A-Za-z0-9_\-]{30,}|1//0[A-Za-z0-9_\-]{30,}"  # Google OAuth
    rb"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    rb"|(?:(?<=access_token=)|(?<=client_secret=)|(?<=[?&]key=))[A-Za-z0-9_\-.]{16,}"
)


def _copy_redacted(src: Path, dest: Path) -> None:
    if src.suffix.lower() in _TEXT_SUFFIXES:
        dest.write_bytes(_SECRET_RE.sub(b"<gizli>", src.read_bytes()))
    else:
        shutil.copyfile(src, dest)


def publish_outputs(repo: str, prefix: str = "dryrun") -> list[str]:
    """dryrun_out/ içeriğini (ve üretilen son Reels/Post/Story dosyalarını) media dalına koyar; URL listesini döner."""
    from media_host import publish_media

    urls = []
    files = sorted(OUT_DIR.glob("*")) if OUT_DIR.exists() else []
    for extra in ("latest_post.jpg", "latest_story.jpg", "latest_reel.mp4", "latest_cover.jpg", "reel_framed_bg.png"):
        if Path(extra).exists():
            files.append(Path(extra))
    stamp = time.strftime("%H%M%S")
    staging = Path("dryrun_publish")
    staging.mkdir(exist_ok=True)
    for f in files:
        if not f.is_file():
            continue
        dest = staging / f"{prefix}-{stamp}-{f.name}"
        _copy_redacted(f, dest)
        try:
            urls.append(publish_media(dest, repo))
        except Exception as exc:  # deneme çıktısı yüklenemezse bot başarısız sayılmasın
            print(f"Deneme çıktısı yüklenemedi ({f.name}): {exc}")
    return urls
