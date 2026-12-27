"""Instagram'da yayınlanan Reels'i, hesabın bağlı olduğu Facebook sayfasına da yükler (Reels Publishing API).

İlke: Facebook tarafındaki HİÇBİR hata Instagram akışını etkilemez.
- publish_reel yalnızca videoyu sıraya koyar (`queue_reel`); yükleme tur bittikten sonra, posted.json yazılmışken
  yapılır (`flush`, bot.py en altı). Süre dolar ya da Facebook hata verirse Instagram paylaşımı ve durumu zaten kayıtlıdır.
- İstekler `requests.request` ile gider: account_guard sayacı yalnız get/post'u sarar, Facebook limiti Instagram korumasını tetiklemez.
- Sayfa kilidi: yalnız `instagram_business_account` değeri IG_USER_ID olan sayfaya yüklenir; başka sayfaya asla.
- Kesin olmayan yayın (finish adımında zaman aşımı) tekrar denenmez: çift paylaşım olmaz.

Secret: FB_PAGE_TOKEN (sayfa token'ı; uzun ömürlü kullanıcı token'ı da olur). Yoksa modül sessizce kapalıdır.
Repo değişkenleri: FACEBOOK_REELS=0 kapatır; FACEBOOK_PUBLISHER_VIDEO=1 yayıncı videolu Reels'i de yükler.
Durum: posted.json > facebook_reels = {log, pause_until, pause_reason, token_fp, notified_at}
Belge: https://developers.facebook.com/docs/video-api/guides/reels-publishing (sayfa başına 24 saatte 30 Reels)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from graph_config import GRAPH_API_VERSION, GRAPH_BASE

STATE_KEY = "facebook_reels"
# 1 haftalık deneme (furkan 27.12.2026): yalnız haber Reels'i, Meta gününde (11:00 TSİ'de başlar) en çok 6.
# Sonraki videolar 0-10 izlenmede kalıyordu. TRIAL_END (3.01.2027 11:00 TSİ) sonrası eski davranış kendiliğinden döner.
TRIAL_END = datetime(2027, 1, 3, 8, tzinfo=timezone.utc).timestamp()
TRIAL_CAP = 6
DAILY_CAP = 25                 # Meta sınırı kayan 24 saatte 30
AUTH_PAUSE_H = 24              # token/izin hatası: token değişirse hemen kalkar
LIMIT_PAUSE_H = 12             # istek limiti / eylem engeli
NOTIFY_GAP_H = 24
# Tur bu kadar sürdüyse Facebook adımı atlanır (workflow süresi dolmasın). Spor iş akışı 20 dk; haberde FACEBOOK_MAX_RUN_MIN=35
MAX_RUN_AGE_SEC = int(os.environ.get("FACEBOOK_MAX_RUN_MIN", "").strip() or 14) * 60
RETRY_CODES = {6000}           # Meta videoyu açıkça reddetti ("problem uploading your video file"): yayın yok, bir kez yeniden denenir
RETRY_WAIT_SEC = 30
STATUS_POLLS = (10, 15, 20)    # yayından sonra işleme hatası var mı (sn)

AUTH_CODES = {10, 190, 200, 102, 100033}
LIMIT_CODES = {4, 17, 32, 368, 613, 80001}

# Instagram'a özgü takip/kaydet çağrıları Facebook'ta anlamsız kalır; yalnız Facebook kopyasında değiştirilir
FB_FOLLOW_LINE = "Daha fazlası için sayfayı takip et."
_OWN_HANDLE_RE = re.compile(r"@manset(?:\.otesi|otesispor)", re.I)
_SAVE_RE = re.compile(r"gönderiyi kaydet|[Kk]aydetmeyi unutma(?:yın)?\b|^Kaydet[,.]|[;,] kaydet\.|için kaydet\b")
# "@hesap" (tek başına) ve "Spor tarafı için: @hesap" (kardeş sayfa) satırları tümüyle silinir
_HANDLE_ONLY_RE = re.compile(r"(?:^|.*:\s*)@manset(?:\.otesi|otesispor)\W*$", re.I)
_TAGS_RE = re.compile(r"(?:(?:^|\s+)#\w+)+\s*$")

_queue: list[dict] = []
_started = time.monotonic()


class FacebookError(Exception):
    def __init__(self, step: str, code: int = 0, subcode: int = 0, message: str = ""):
        self.step, self.code, self.subcode = step, code, subcode
        # Meta hata metninde token'ı yankılayabilir: loga/Telegram'a gitmeden silinir
        message = re.sub(r"EAA\w+", "***", message)
        if _token():
            message = message.replace(_token(), "***")
        super().__init__(f"{step}: code {code}/{subcode} {message}"[:300])

    @property
    def kind(self) -> str:
        if self.code in LIMIT_CODES or self.subcode == 5258005:
            return "limit"
        if self.code in AUTH_CODES or (self.code == 100 and self.subcode == 33):
            return "auth"
        return "other"


def _token() -> str:
    return os.environ.get("FB_PAGE_TOKEN", "").strip()


def _dry() -> bool:
    return os.environ.get("DRY_RUN", "0").strip() == "1"


def enabled() -> bool:
    if os.environ.get("FACEBOOK_REELS", "").strip() == "0":
        return False
    return _dry() or bool(_token())


def facebook_caption(caption: str) -> str:
    """Instagram açıklamasının Facebook kopyası: takip/kaydet çağrısı tek bir sade cümle olur, kendi @hesap
    satırları silinir. Haber cümleleri, atıflar ve hashtagler aynen kalır."""
    out, added = [], False
    for line in (caption or "").split("\n"):
        tags = _TAGS_RE.search(line)
        body, tail = (line[:tags.start()], line[tags.start():].strip()) if tags else (line, "")
        parts = re.split(r"(?<=[.!?…])\s+", body.strip())
        if not any(_OWN_HANDLE_RE.search(x) or _SAVE_RE.search(x) for x in parts):
            out.append(line)
            continue
        kept = []
        for part in parts:
            if _HANDLE_ONLY_RE.match(part):
                continue
            if _OWN_HANDLE_RE.search(part) or _SAVE_RE.search(part):
                if not added:
                    kept.append(FB_FOLLOW_LINE)
                    added = True
                continue
            kept.append(part)
        new = " ".join(x for x in (" ".join(kept), tail) if x)
        if new:
            out.append(new)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def queue_reel(video_path, caption: str, publisher_video: bool = False, news: bool = False) -> bool:
    """Instagram yayını başarılı olunca çağrılır; ağ isteği yapmaz. Dosya tur içinde değişebileceği için kopyalanır."""
    try:
        if not enabled():
            return False
        if publisher_video and os.environ.get("FACEBOOK_PUBLISHER_VIDEO", "").strip() != "1":
            print("Facebook Reels: yayıncı videosu telif riski nedeniyle Facebook'a yüklenmiyor.")
            return False
        if time.time() < TRIAL_END and not news:
            print("Facebook Reels (deneme haftası): yalnız haber videoları gidiyor, bu video atlandı.")
            return False
        copy = Path(tempfile.mkdtemp(prefix="fbreel_")) / "reel.mp4"
        shutil.copyfile(video_path, copy)
        _queue.append({"path": copy, "caption": facebook_caption(caption)})
        return True
    except Exception as exc:
        print(f"::warning::Facebook Reels sıraya alınamadı: {type(exc).__name__}")
        return False


def _call(step: str, method: str, url: str, **kwargs) -> dict:
    kwargs.setdefault("timeout", 30)
    try:
        resp = requests.request(method, url, **kwargs)
    except requests.RequestException as exc:
        # İstisna metni URL içinde token taşıyabilir: yalnız türü yazılır
        raise FacebookError(step, message=type(exc).__name__) from None
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    err = body.get("error")
    if err or resp.status_code >= 400:
        err = err if isinstance(err, dict) else {}
        raise FacebookError(step, int(err.get("code") or 0), int(err.get("error_subcode") or 0),
                            str(err.get("message") or f"HTTP {resp.status_code}"))
    return body


def resolve_page(token: str, ig_user_id: str) -> tuple[str, str]:
    """(sayfa_id, sayfa_token). Token sayfa token'ıysa /me sayfanın kendisidir; kullanıcı token'ıysa sayfa /me/accounts'tan
    bulunur. Bağlı Instagram hesabı IG_USER_ID değilse hata."""
    fields = "id,name,instagram_business_account"
    try:
        me = _call("sayfa", "GET", f"{GRAPH_BASE}/me", params={"fields": fields, "access_token": token})
        pages = [dict(me, access_token=token)]
    except FacebookError as exc:
        if exc.code != 100 or exc.subcode == 33:
            raise
        # Kullanıcı nesnesinde instagram_business_account alanı yok (code 100): sayfa listesine bak
        pages = _call("sayfa listesi", "GET", f"{GRAPH_BASE}/me/accounts",
                      params={"fields": fields + ",access_token", "limit": 100, "access_token": token}).get("data") or []
    for page in pages:
        linked = str((page.get("instagram_business_account") or {}).get("id") or "")
        if ig_user_id and linked == str(ig_user_id) and page.get("access_token"):
            return str(page["id"]), page["access_token"]
    raise FacebookError("sayfa", 200, message="token bu Instagram hesabına bağlı Facebook sayfasını göstermiyor (yanlış sayfa ya da eksik izin)")


def upload_reel(video_path: Path, caption: str, page_id: str, page_token: str, sleep_fn=time.sleep) -> str:
    """Reels'i yükleyip yayınlar, video kimliğini döner."""
    reels_url = f"{GRAPH_BASE}/{page_id}/video_reels"
    start = _call("başlat", "POST", reels_url, data={"upload_phase": "start", "access_token": page_token})
    video_id = str(start.get("video_id") or "")
    if not video_id:
        raise FacebookError("başlat", message="video_id gelmedi")
    with open(video_path, "rb") as fh:
        done = _call("yükle", "POST", f"https://rupload.facebook.com/video-upload/{GRAPH_API_VERSION}/{video_id}",
                     headers={"Authorization": f"OAuth {page_token}", "offset": "0",
                              "file_size": str(os.path.getsize(video_path)),
                              "Content-Type": "application/octet-stream"},
                     data=fh, timeout=120)
    if not done.get("success"):
        raise FacebookError("yükle", message="yükleme onaylanmadı")
    fin = _call("yayınla", "POST", reels_url, timeout=60,
                data={"upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
                      "description": caption, "access_token": page_token})
    if not fin.get("success"):
        raise FacebookError("yayınla", message="yayın onaylanmadı")
    # Video Meta'da arka planda işlenir; burada yalnız kesin hatayı yakalarız
    for wait in STATUS_POLLS:
        sleep_fn(wait)
        try:
            st = _call("durum", "GET", f"{GRAPH_BASE}/{video_id}",
                       params={"fields": "status", "access_token": page_token}).get("status") or {}
        except FacebookError as exc:
            print(f"Facebook Reels durumu okunamadı ({exc}); yayın isteği kabul edilmişti.")
            break
        phases = [st.get(k) or {} for k in ("uploading_phase", "processing_phase", "publishing_phase")]
        if st.get("video_status") == "error" or any(p.get("status") == "error" for p in phases):
            raise FacebookError("işleme", message=json.dumps(st, ensure_ascii=False))
        if st.get("video_status") == "ready" or phases[2].get("status") == "complete":
            break
    return video_id


def _load(posted_path: Path) -> dict:
    return json.loads(posted_path.read_text(encoding="utf-8")) if posted_path.exists() else {}


def _save_state(posted_path: Path, state: dict) -> None:
    disk = _load(posted_path)
    disk[STATE_KEY] = state
    posted_path.write_text(json.dumps(disk, ensure_ascii=False, indent=2), encoding="utf-8")


def _note_error(state: dict, exc: FacebookError, now: float, notify) -> None:
    hours = {"auth": AUTH_PAUSE_H, "limit": LIMIT_PAUSE_H}.get(exc.kind, 0)
    if hours:
        state["pause_until"] = round(now + hours * 3600, 1)
        state["pause_reason"] = exc.kind
    if notify and now - float(state.get("notified_at", 0) or 0) >= NOTIFY_GAP_H * 3600:
        state["notified_at"] = round(now, 1)
        hint = {"auth": f"FB_PAGE_TOKEN geçersiz ya da izni eksik. Yeni token girilince hemen, yoksa {hours} saat sonra yeniden denenir.",
                "limit": f"Facebook limiti/kısıtı. {hours} saat Facebook'a yükleme yapılmayacak."}.get(
                    exc.kind, "Sonraki Reels'te yeniden denenecek.")
        notify("Facebook Reels yüklenemedi", f"{exc}\n{hint}\nInstagram paylaşımları etkilenmedi.", level="warn")


def _process(posted_path: Path, ig_user_id: str, notify) -> None:
    if _dry():
        import dry_run
        for item in _queue:
            dry_run._log({"api": "facebook", "step": "video_reels", "caption": item["caption"],
                          "bytes": os.path.getsize(item["path"])})
        print(f"Facebook Reels (deneme modu): {len(_queue)} video yüklenecekti.")
        return
    if time.monotonic() - _started > MAX_RUN_AGE_SEC:
        print("::warning::Facebook Reels atlandı: tur uzun sürdü, iş akışı süresi dolabilir.")
        return
    now = time.time()
    token = _token()
    state = _load(posted_path).get(STATE_KEY) or {}
    fp = hashlib.sha256(token.encode()).hexdigest()[:12]
    if state.get("token_fp") != fp:
        state["token_fp"] = fp
        if state.get("pause_reason") == "auth":
            state["pause_until"] = 0
        state["notified_at"] = 0
    state["log"] = [e for e in state.get("log", []) if now - float(e[0]) < 86400]
    try:
        if float(state.get("pause_until", 0) or 0) > now:
            print(f"Facebook Reels duraklatılmış ({state.get('pause_reason')}); atlandı.")
            return
        if len(state["log"]) >= DAILY_CAP:
            print(f"Facebook Reels: son 24 saatte {len(state['log'])} yükleme, sınır doldu.")
            return
        page_id, page_token = resolve_page(token, ig_user_id)
        for item in _queue:
            if now < TRIAL_END:
                day_start = (now - 8 * 3600) // 86400 * 86400 + 8 * 3600  # Pasifik gece yarısı (kışın UTC-8)
                if sum(1 for e in state["log"] if float(e[0]) >= day_start) >= TRIAL_CAP:
                    print(f"Facebook Reels (deneme haftası): bugünkü {TRIAL_CAP} video hakkı doldu; atlandı.")
                    break
            try:
                video_id = upload_reel(item["path"], item["caption"], page_id, page_token)
            except FacebookError as exc:
                if exc.code not in RETRY_CODES:
                    raise
                print(f"Facebook Reels ilk denemede reddedildi ({exc}); {RETRY_WAIT_SEC} sn sonra bir kez daha deneniyor.")
                time.sleep(RETRY_WAIT_SEC)
                video_id = upload_reel(item["path"], item["caption"], page_id, page_token)
            state["log"].append([round(time.time(), 1), video_id])
            print(f"Facebook Reels yayınlandı (video {video_id}).")
    except FacebookError as exc:
        print(f"::warning::Facebook Reels yüklenemedi: {exc}")
        _note_error(state, exc, now, notify)
    finally:
        _save_state(posted_path, state)


def flush(posted_path, ig_user_id: str, notify=None) -> None:
    """Tur bitince sıradaki Reels'leri Facebook'a yükler. Asla istisna fırlatmaz."""
    if not _queue:
        return
    try:
        _process(Path(posted_path), ig_user_id, notify)
    except Exception as exc:
        print(f"::warning::Facebook Reels adımı atlandı: {type(exc).__name__}")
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
    line = f"Facebook Reels (son 24 saat): {sum(1 for e in state.get('log', []) if now - float(e[0]) < 86400)}"
    until = float(state.get("pause_until", 0) or 0)
    if until > now:
        line += f" • duraklatıldı, {datetime.fromtimestamp(until, timezone(timedelta(hours=3))):%d.%m %H:%M} TSİ'ye kadar"
    return line
