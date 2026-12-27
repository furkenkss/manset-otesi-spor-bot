"""Instagram'da yayınlanan maç sonu Reels'ini YouTube Shorts'a da yükler (kullanıcı isteği 22.12.2026).

Kapsam: büyük kulüp maç sonu Reels'i (çizim ya da maç akışı videosu, Türkiye Kupası dahil), ayrı "maçın akışı"
videosu ve karışım denemesi haftasında (25-31.12.2026) oyuncak maket gol videosu. Bunlar kendi çizdiğimiz grafik/çizimdir; yayıncı videosu, foto kurgu, stok klip YouTube'a gitmez.

İlke (facebook_reels.py gibi): YouTube tarafındaki HİÇBİR hata Instagram akışını etkilemez.
- `queue` yalnızca videoyu sıraya koyar (ağ isteği yok); yükleme tur bittikten sonra yapılır (`flush`, bot.py en altı).
- Aynı maç ikinci kez yüklenmez: anahtar (`tarih|lig|ev|dep`) `posted.json > youtube_mac_sonu.uploaded` içinde.
- Yükleme başarısız olursa otomatik yeniden denenmez (yanıt kaybolmuş ama video yüklenmiş olabilir: çift yükleme
  riski). Onun yerine video eski elle deneme yoluyla (shorts_telegram) Telegram'a gider, istenirse elle yüklenir.
- Günlük sınır YouTube kota günüyle (gece yarısı Pasifik saati = 11:00 TSİ) sayılır: `YT_MATCH_END_DAILY_MAX`
  (varsayılan 4). Kanalın günlük yükleme sınırı (uploadLimitExceeded) ya da kota hatasında sonraki kota gününe,
  izin/kanal hatasında 24 saat duraklar; o sürede maç sonu videoları Telegram'a gider.
- Zamanlı Shorts botu (youtube_shorts_bot.yml, günde 5) ayrı çalışır ve `.shorts_history.json`'a yazar; bu modül
  ona dokunmaz.

Secret: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (Shorts botuyla aynı), YT_CHANNEL_HANDLE (yt_uploader yalnız
o kanala yükler). Repo değişkenleri: YT_MATCH_END=0 kapatır; YT_MATCH_END_DAILY_MAX; YT_MATCH_END_PRIVACY
(public/unlisted/private, varsayılan public).
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import kayit
import silinen_esitle

STATE_KEY = "youtube_mac_sonu"
KINDS = {"match_end", "match_flow", "goal_model"}  # goal_model: yalnız karışım denemesi haftasında sıraya girer
DEFAULT_DAILY_MAX = 4
AUTH_PAUSE_H = 24
MAX_RUN_AGE_SEC = 14 * 60      # spor_bot.yml süresi dolmadan bitsin
HOOK_CENTER = 1420             # maç videosunda kanca skoru ve logoları örtmesin
KEEP_DAYS = 30                 # yüklenen maç anahtarları bu kadar tutulur
LIMIT_MARKERS = ("uploadLimitExceeded", "quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded")
AUTH_MARKERS = ("invalid_grant", "invalid_client", "unauthorized_client", "beklenen kanala", "secret'ı eksik",
                "YT_CHANNEL_HANDLE", "forbidden", "insufficientPermissions")

_queue: list[dict] = []
_started = time.monotonic()

try:
    from zoneinfo import ZoneInfo
    _PT = ZoneInfo("America/Los_Angeles")
except Exception:  # tz verisi yoksa kış saati (UTC-8)
    _PT = timezone(timedelta(hours=-8))


def _dry() -> bool:
    return os.environ.get("DRY_RUN", "0").strip() == "1"


def enabled() -> bool:
    if os.environ.get("YT_MATCH_END", "").strip() == "0":
        return False
    if _dry():
        return True
    return all(os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def daily_max() -> int:
    try:
        return max(0, int(os.environ.get("YT_MATCH_END_DAILY_MAX", "") or DEFAULT_DAILY_MAX))
    except ValueError:
        return DEFAULT_DAILY_MAX


def quota_day(ts: float) -> str:
    """YouTube kotası gece yarısı Pasifik saatinde sıfırlanır; sayaç o güne göre tutulur."""
    return datetime.fromtimestamp(ts, _PT).strftime("%Y-%m-%d")


def next_quota_reset(ts: float) -> float:
    now = datetime.fromtimestamp(ts, _PT)
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return nxt.timestamp()


def _clean(text: str) -> str:
    # YouTube başlık/açıklamada < ve > kabul etmiyor (invalidTitle / invalidDescription)
    return (text or "").replace("<", "‹").replace(">", "›").strip()


def queue(video_path, title: str, description: str, key: str, kind: str, tags: list | None = None) -> bool:
    """Instagram yayını başarılı olunca çağrılır. True: video YouTube sırasında (Telegram'a ayrıca gönderme).
    Dosya tur içinde değişeceği için kopyalanır."""
    try:
        if kind not in KINDS or not key or not enabled():
            return False
        if any(q["key"] == key for q in _queue):
            return True
        copy = Path(tempfile.mkdtemp(prefix="ytmacsonu_")) / "reel.mp4"
        shutil.copyfile(video_path, copy)
        _queue.append({"path": copy, "title": _clean(title), "description": _clean(description), "key": key,
                       "kind": kind, "tags": [t for t in (tags or []) if t][:10]})
        return True
    except Exception as exc:
        print(f"::warning::Maç sonu Shorts sıraya alınamadı: {type(exc).__name__}")
        return False


def _load(posted_path: Path) -> dict:
    return json.loads(posted_path.read_text(encoding="utf-8")) if posted_path.exists() else {}


def _save_state(posted_path: Path, state: dict) -> None:
    disk = _load(posted_path)
    disk[STATE_KEY] = state
    posted_path.write_text(json.dumps(disk, ensure_ascii=False, indent=2), encoding="utf-8")


def _fallback(item: dict, why: str, telegram_fn) -> None:
    """Yüklenemeyen videoyu eski elle deneme yoluyla Telegram'a yollar (istenirse elle yüklenir)."""
    print(f"Maç sonu Shorts YouTube'a yüklenmedi ({why}).")
    kayit.yaz(f"Maç sonu videosu YouTube'a yüklenmedi ({why}): {item['title']}", "youtube")
    if telegram_fn is None:
        return
    try:
        telegram_fn(item["path"], item["title"], item["kind"])
    except Exception as exc:
        print(f"::warning::Maç sonu Shorts Telegram'a da gönderilemedi: {type(exc).__name__}")


def _dress(item: dict) -> dict:
    """YouTube kopyasına kapak ve kanca (shorts_kanca). Olmazsa video olduğu gibi yüklenir."""
    try:
        import shorts_kanca
        data = {"teams": item["tags"]}
        cover = shorts_kanca.cover(item["path"].with_name("kapak.jpg"), item["kind"], data, item["title"].split("|")[0].strip())
        shorts_kanca.add_hook(item["path"], item["kind"], data, center=HOOK_CENTER)
        return {"thumbnail": cover} if cover else {}
    except Exception as exc:
        print(f"::warning::Maç sonu Shorts kapağı/kancası eklenemedi: {type(exc).__name__}")
        return {}


def _error_kind(err: str) -> str:
    if any(m in err for m in LIMIT_MARKERS):
        return "limit"
    if any(m in err for m in AUTH_MARKERS):
        return "auth"
    return "other"


def _process(posted_path: Path, telegram_fn, uploader) -> None:
    if _dry():
        import dry_run
        for item in _queue:
            dry_run._log({"api": "youtube", "step": "maç sonu shorts", "title": item["title"], "key": item["key"],
                          "description": item["description"], "bytes": os.path.getsize(item["path"])})
        print(f"Maç sonu Shorts (deneme modu): {len(_queue)} video YouTube'a yüklenecekti.")
        return
    pending = list(_queue)
    if time.monotonic() - _started > MAX_RUN_AGE_SEC:
        print("::warning::Maç sonu Shorts atlandı: tur uzun sürdü, iş akışı süresi dolabilir.")
        for item in pending:
            _fallback(item, "tur uzun sürdü", telegram_fn)
        return
    now = time.time()
    state = _load(posted_path).get(STATE_KEY) or {}
    uploaded = {k: v for k, v in (state.get("uploaded") or {}).items()
                if now - float((v or [0])[0]) < KEEP_DAYS * 86400}
    state["uploaded"] = uploaded
    state["log"] = [e for e in state.get("log", []) if now - float(e[0]) < 2 * 86400]
    try:
        if float(state.get("pause_until", 0) or 0) > now:
            for item in pending:
                _fallback(item, f"duraklatılmış: {state.get('pause_reason')}", telegram_fn)
            return
        if uploader is None:
            try:
                import yt_uploader as uploader  # google kütüphanesi yoksa ImportError
            except Exception as exc:
                for item in pending:
                    _fallback(item, f"YouTube kütüphanesi yüklenemedi ({type(exc).__name__})", telegram_fn)
                return
        privacy = (os.environ.get("YT_MATCH_END_PRIVACY", "") or "public").strip().lower()
        while pending:
            item = pending.pop(0)
            if item["key"] in uploaded:
                print(f"Maç sonu Shorts: bu maç YouTube'a zaten yüklendi, atlandı ({item['title']}).")
                continue
            day = quota_day(time.time())
            used = sum(1 for e in state["log"] if e[1] == day)
            if used >= daily_max():
                _fallback(item, f"günlük sınır doldu ({used}/{daily_max()})", telegram_fn)
                continue
            extra = _dress(item)
            try:
                uploader.last_error = ""
                url = uploader.upload_short(str(item["path"]), item["title"], item["description"],
                                            tags=["Maç Sonu", "Futbol"] + item["tags"], privacy=privacy, **extra)
            except Exception as exc:  # yükleyici hata yutmazsa da tur düşmez, video Telegram'a gider
                uploader.last_error, url = type(exc).__name__, None
            if url:
                ts = round(time.time(), 1)
                uploaded[item["key"]] = [ts, url, silinen_esitle.caption_key(item["description"])]
                state["log"].append([ts, day, item["key"]])
                print(f"Maç sonu Shorts YouTube'da: {url}")
                continue
            err = str(getattr(uploader, "last_error", "") or "")
            kind = _error_kind(err)
            if kind == "limit":
                state["pause_until"] = round(next_quota_reset(time.time()), 1)
                state["pause_reason"] = "YouTube günlük yükleme/kota sınırı"
            elif kind == "auth":
                state["pause_until"] = round(time.time() + AUTH_PAUSE_H * 3600, 1)
                state["pause_reason"] = "YouTube izni/kanalı"
            _fallback(item, err[:120] or "yükleme başarısız", telegram_fn)
            if kind != "other":
                for rest in pending:
                    _fallback(rest, f"duraklatıldı: {state['pause_reason']}", telegram_fn)
                pending = []
    finally:
        _save_state(posted_path, state)


def flush(posted_path, telegram_fn=None, uploader=None) -> None:
    """Tur bitince sıradaki maç sonu videolarını YouTube'a yükler. Asla istisna fırlatmaz."""
    if not _queue:
        return
    try:
        _process(Path(posted_path), telegram_fn, uploader)
    except Exception as exc:
        print(f"::warning::Maç sonu Shorts adımı atlandı: {type(exc).__name__}")
    finally:
        for item in _queue:
            shutil.rmtree(item["path"].parent, ignore_errors=True)
        _queue.clear()


def report_line(data: dict, now_tr: datetime) -> str:
    """Günlük rapor satırı (son 24 saat). Hiç kullanılmadıysa boş."""
    state = data.get(STATE_KEY)
    if not state:
        return ""
    now = now_tr.timestamp()
    line = f"Maç sonu YouTube Shorts (son 24 saat): {sum(1 for e in state.get('log', []) if now - float(e[0]) < 86400)}"
    until = float(state.get("pause_until", 0) or 0)
    if until > now:
        line += (f" • duraklatıldı ({state.get('pause_reason', '')}), "
                 f"{datetime.fromtimestamp(until, timezone(timedelta(hours=3))):%d.%m %H:%M} TSİ'ye kadar")
    return line
