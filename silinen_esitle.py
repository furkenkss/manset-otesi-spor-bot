"""Instagram'da elle silinen gönderinin diğer kopyalarını da siler (kullanıcı isteği 24.12.2026; iki repoda aynı dosya).

Acil tarama workflow'unun `silinen` işi 10 dakikada bir çalıştırır. Instagram'ın silme bildirimi yok; son gönderi listesi
bir önceki turla karşılaştırılır. Kopyalar: Facebook sayfası videosu, aynı turdaki ayna Story, maç sonu YouTube Shorts.

Silme GERİ ALINAMAZ; bu yüzden yalnız kesin doğrulanan silinme işlenir:
- gönderi listede yok (CONFIRM_WAIT_SEC arayla iki okuma), kendi kimliğiyle sorgulanınca Meta 100/33 "nesne yok" diyor
  VE hesabın kendisi okunabiliyor. Token/limit/erişim/inceleme hatalarında (hesap 100/33, 190, 4...) hiçbir şey silinmez.
- Hesap koruma soğuma/erişim kesintisi sırasında hiç çalışmaz.
- Sigorta: tek turda MAX_AT_ONCE'tan ya da 24 saatte MAX_PER_DAY'den fazla silinme görülürse hiçbiri silinmez, Telegram'a
  sorulur (SILINEN_ONAY=1 ile elle onay).
- Facebook'ta yalnız açıklaması Instagram'dakiyle birebir aynı ve saati yakın TEK video silinir.

Durum silinen.json'da (yalnız bu iş yazar; posted.json yalnız okunur). Yeniden paylaşım olmaz: botun link/konu kilitleri
silinmeyle kalkmaz. DRY_RUN=1: yalnız okur, rapor yazar; silmez, kaydetmez, Telegram'a yazmaz.

İzinler: Facebook silme sayfa token'ıyla çalışır. Story silmek IG token'ında `instagram_manage_contents`, YouTube silmek
`youtube.force-ssl` ister; yoksa Telegram'a "elle sil" diye yazılır.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import account_guard
import facebook_reels as fb
from graph_config import GRAPH_BASE

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "silinen.json"
POSTED_FILE = ROOT / "posted.json"
TR_TZ = timezone(timedelta(hours=3))

KEEP_KNOWN = 300              # izlenen en yeni gönderi sayısı
DEEP_PAGES = 3                # saatte bir: son 300 gönderi (diğer turlarda son 100)
MIN_AGE_SEC = 10 * 60         # çok yeni gönderi Meta listesinde gecikebilir
CONFIRM_WAIT_SEC = 60
MAX_AT_ONCE = 5
MAX_PER_DAY = 10
FB_WINDOW_SEC = 6 * 3600      # Facebook kopyası aynı turda yüklenir
STORY_LIFE_SEC = 24 * 3600
MAX_TRIES = 6                 # silinemeyen kopya için deneme sayısı
PAIR_KEEP_SEC = 48 * 3600
PAIR_KEY = "hikaye_ayna"      # posted.json: [[akış_id, story_id, ts]]

_published: list[tuple[str, str, float]] = []  # bu turda yayınlananlar (bot süreci)


# --- Bot tarafı: ayna Story eşini kaydet -------------------------------------------------------------------------
def note_publish(kind: str, media_id) -> None:
    if media_id:
        _published.append((kind, str(media_id), time.time()))


def add_pairs(data: dict) -> None:
    """save_posted çağırır. Turda TEK akış gönderisi varsa aynı turdaki Story'ler onun aynasıdır; birden çoksa
    eşleştirme yapılmaz (yanlış Story silinmesin)."""
    feeds = [p for p in _published if p[0] != "story"]
    stories = [p for p in _published if p[0] == "story"]
    now = time.time()
    pairs = [p for p in data.get(PAIR_KEY, []) if now - float(p[2]) < PAIR_KEEP_SEC]
    ours = {s[1] for s in stories}
    pairs = [p for p in pairs if p[1] not in ours]
    if len(feeds) == 1:
        pairs += [[feeds[0][1], s[1], round(s[2], 1)] for s in stories]
    if pairs or PAIR_KEY in data:
        data[PAIR_KEY] = pairs


def caption_key(text: str) -> str:
    """Platformlar arası açıklama karşılaştırması: yalnız harf ve rakamlar."""
    return re.sub(r"[\W_]+", "", (text or "").casefold())[:400]


# --- İzleyici -----------------------------------------------------------------------------------------------------
def _dry() -> bool:
    return os.environ.get("DRY_RUN", "0").strip() == "1"


def _ts(value: str) -> float:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (TypeError, ValueError):
        return 0.0


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def notify(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    print(text)
    if _dry() or not (token and chat):
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": text[:3900], "disable_web_page_preview": True}, timeout=15)
    except requests.RequestException as exc:
        print(f"Telegram bildirimi gitmedi: {type(exc).__name__}")


def list_media(ig_id: str, token: str, pages: int = 1) -> tuple[list, bool]:
    """(gönderiler, hepsi_mi). Hata FacebookError fırlatır: eksik liste hiçbir zaman kullanılmaz."""
    url = f"{GRAPH_BASE}/{ig_id}/media"
    params = {"fields": "id,caption,timestamp,permalink", "limit": 100, "access_token": token}
    out: list = []
    for _ in range(pages):
        body = fb._call("gönderi listesi", "GET", url, params=params)
        data = body.get("data")
        if not isinstance(data, list):
            raise fb.FacebookError("gönderi listesi", message="liste gelmedi")
        out += data
        url, params = (body.get("paging") or {}).get("next"), None
        if not url:
            return out, True
    return out, False


def missing(known: dict, items: list, complete: bool, now: float) -> list[str]:
    """Daha önce görülen, okunan pencerenin içinde olup artık listede olmayan gönderiler."""
    present = {str(m.get("id")) for m in items}
    times = [t for t in (_ts(m.get("timestamp")) for m in items) if t]
    if not present or not times:
        return []
    floor = 0 if complete else min(times)
    return [mid for mid, e in known.items()
            if mid not in present and e.get("t", 0) > floor and now - e.get("t", 0) >= MIN_AGE_SEC]


def is_gone(media_id: str, token: str) -> bool:
    """Meta nesnenin olmadığını açıkça söylüyor mu? Başka her hata ya da başarılı yanıt: silinmedi say."""
    try:
        fb._call("gönderi sorgusu", "GET", f"{GRAPH_BASE}/{media_id}", params={"fields": "id", "access_token": token})
    except fb.FacebookError as exc:
        if exc.code == 100 and exc.subcode == 33:
            return True
        print(f"Silinme doğrulanamadı ({exc.code}/{exc.subcode}); dokunulmuyor.")
    return False


def confirm(candidates: list[str], known: dict, ig_id: str, token: str, pages: int, now: float,
            sleep_fn=time.sleep) -> list[str]:
    sleep_fn(CONFIRM_WAIT_SEC)
    items, complete = list_media(ig_id, token, pages)
    still = [m for m in missing(known, items, complete, now) if m in candidates]
    gone = [m for m in still if is_gone(m, token)]
    if gone:  # hesap okunamıyorsa 100/33 silinme değil erişim kesintisidir
        acc = fb._call("hesap", "GET", f"{GRAPH_BASE}/{ig_id}", params={"fields": "id", "access_token": token})
        if str(acc.get("id")) != str(ig_id):
            return []
    return gone


def facebook_copy(entry: dict, videos: list, used: set) -> str:
    """Açıklaması birebir aynı ve saati en yakın video kimliği; yoksa ''."""
    if not entry.get("k"):
        return ""
    near = [(abs(_ts(v.get("created_time")) - entry["t"]), str(v.get("id"))) for v in videos
            if str(v.get("id")) not in used and caption_key(v.get("description")) == entry["k"]]
    near = [n for n in near if n[0] <= FB_WINDOW_SEC]
    return min(near)[1] if near else ""


def facebook_videos(page_token: str, ig_id: str) -> tuple[list, str]:
    """(sayfa videoları, sayfa token'ı)."""
    page_id, token = fb.resolve_page(page_token, ig_id)
    url = f"{GRAPH_BASE}/{page_id}/videos"
    params = {"type": "uploaded", "fields": "id,description,created_time", "limit": 100, "access_token": token}
    out: list = []
    for _ in range(DEEP_PAGES):
        body = fb._call("video listesi", "GET", url, params=params)
        out += body.get("data") or []
        url, params = (body.get("paging") or {}).get("next"), None
        if not url:
            break
    return out, token


def delete_youtube(video_id: str) -> str:
    """'' = silindi (ya da zaten yok); değilse neden. Kapsam istemeden yenilenir: token hangi izne sahipse o gelir."""
    ids = [os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")]
    if not all(ids):
        return "YouTube anahtarı yok"
    try:
        tok = requests.post("https://oauth2.googleapis.com/token", timeout=30,
                            data={"client_id": ids[0], "client_secret": ids[1], "refresh_token": ids[2],
                                  "grant_type": "refresh_token"}).json().get("access_token")
        if not tok:
            return "YouTube izni yenilenemedi"
        r = requests.delete("https://www.googleapis.com/youtube/v3/videos", params={"id": video_id},
                            headers={"Authorization": f"Bearer {tok}"}, timeout=30)
    except (requests.RequestException, ValueError) as exc:
        return type(exc).__name__
    if r.status_code in (204, 404):
        return ""
    return "YouTube silme izni yok" if r.status_code == 403 else f"HTTP {r.status_code}"


def copies_of(media_id: str, entry: dict, posted: dict, now: float) -> dict:
    """Facebook dışındaki bilinen kopyalar."""
    found = {}
    stories = [p[1] for p in posted.get(PAIR_KEY, []) if p[0] == media_id and now - float(p[2]) < STORY_LIFE_SEC]
    if stories:
        found["story"] = stories
    for up in ((posted.get("youtube_mac_sonu") or {}).get("uploaded") or {}).values():
        if len(up) > 2 and up[2] and up[2] == entry.get("k"):
            found["youtube"] = str(up[1]).rstrip("/").split("/")[-1].split("=")[-1]
    return found


def remove_copies(job: dict, ig_token: str, videos: list, page_token: str, used: set) -> list[str]:
    """job içindeki kopyaları siler; silinemeyenler job'da kalır. Dönen: Telegram satırları."""
    lines = []
    entry = job["entry"]
    if job.get("facebook") is None:  # None: henüz aranmadı
        if page_token:
            vid = facebook_copy(entry, videos, used)
            job["facebook"] = vid
            if not vid:
                lines.append("Facebook: eşleşen video yok")
    vid = job.get("facebook")
    if vid:
        used.add(vid)
        try:
            fb._call("silme", "DELETE", f"{GRAPH_BASE}/{vid}", params={"access_token": page_token})
            job["facebook"] = ""
            lines.append("Facebook videosu silindi")
        except fb.FacebookError as exc:
            lines.append(f"Facebook videosu silinemedi ({exc.code}/{exc.subcode})")
    left = []
    for sid in job.get("story") or []:
        try:
            fb._call("story silme", "DELETE", f"{GRAPH_BASE}/{sid}", params={"access_token": ig_token})
            lines.append("Story silindi")
        except fb.FacebookError as exc:
            if exc.code == 100 and exc.subcode == 33:
                continue  # zaten yok
            if exc.code in (10, 200):
                lines.append("Story silinemedi (izin yok), Instagram'dan elle sil")
            else:
                lines.append(f"Story silinemedi ({exc.code}/{exc.subcode})")
                left.append(sid)
    if "story" in job:
        job["story"] = left
    if job.get("youtube"):
        why = delete_youtube(job["youtube"])
        if not why:
            lines.append("YouTube videosu silindi")
            job["youtube"] = ""
        elif "izni yok" in why:
            lines.append(f"YouTube silinemedi (izin yok), elle sil: https://youtube.com/shorts/{job['youtube']}")
            job["youtube"] = ""
        else:
            lines.append(f"YouTube silinemedi ({why})")
    return lines


def _done(job: dict) -> bool:
    return job.get("facebook") == "" and not job.get("story") and not job.get("youtube")


def report(items: list, videos: list) -> None:
    """Deneme modu: eşleştirme gerçek veride çalışıyor mu? (hiçbir şey silmez)"""
    used: set = set()
    matched = 0
    for m in items[:40]:
        vid = facebook_copy({"k": caption_key(m.get("caption")), "t": _ts(m.get("timestamp"))}, videos, used)
        if vid:
            used.add(vid)
            matched += 1
    print(f"Deneme raporu: Instagram {len(items)} gönderi, Facebook {len(videos)} video, "
          f"son {len(items[:40])} gönderinin {matched} tanesinin Facebook kopyası eşleşti.")
    keys = {caption_key(m.get("caption")) for m in items}
    floor = min((t for t in (_ts(m.get("timestamp")) for m in items) if t), default=0)
    orphans = [v for v in videos if _ts(v.get("created_time")) > floor and caption_key(v.get("description")) not in keys]
    print(f"Instagram'da karşılığı olmayan Facebook videosu: {len(orphans)}")
    for v in orphans[:15]:
        print(f"  {v.get('id')} | {v.get('created_time')} | {(v.get('description') or '').splitlines()[:1]}")


def run(now: float | None = None, sleep_fn=time.sleep) -> int:
    now = time.time() if now is None else now
    ig_id = os.environ.get("IG_USER_ID", "").strip()
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    fb_secret = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not (ig_id and token):
        print("Instagram anahtarı yok; atlandı.")
        return 0
    posted = _load(POSTED_FILE)
    account_guard.bind({account_guard.STATE_KEY: dict(posted.get(account_guard.STATE_KEY) or {})}, None)
    if not account_guard.nonessential_api_allowed(now):
        print("Hesap koruma: soğuma/erişim kesintisi var; silinme kontrolü atlandı.")
        return 0
    state = _load(STATE_FILE)
    before = json.dumps(state, sort_keys=True)
    known = state.setdefault("bilinen", {})
    pages = DEEP_PAGES if datetime.fromtimestamp(now, TR_TZ).minute < 10 or not known else 1
    try:
        items, complete = list_media(ig_id, token, pages)
        if _dry():
            videos = facebook_videos(fb_secret, ig_id)[0] if fb_secret else []
            report(items, videos)
        candidates = missing(known, items, complete, now)
        gone = confirm(candidates, known, ig_id, token, pages, now, sleep_fn) if candidates else []
    except fb.FacebookError as exc:
        print(f"Silinme kontrolü atlandı: {exc}")
        return 0

    log = [t for t in state.get("gunluk", []) if now - t < 86400]
    approved = os.environ.get("SILINEN_ONAY", "").strip() == "1"
    if gone and not approved and (len(gone) > MAX_AT_ONCE or len(log) + len(gone) > MAX_PER_DAY):
        key = sorted(gone)
        if state.get("sigorta") != key:
            state["sigorta"] = key
            titles = "\n".join(f"• {known[m].get('b', m)}" for m in gone[:10])
            notify(f"⚠️ Instagram'da {len(gone)} gönderi birden silinmiş görünüyor; güvenlik için kopyalarına DOKUNMADIM.\n"
                   f"{titles}\nSen sildiysen: GitHub > Actions > acil tarama > Run workflow > 'silinen onayı' kutusu.")
        gone = []
    elif not gone:
        state.pop("sigorta", None)

    # Listeden kalkmış ama silindiği doğrulanamamış gönderi (Meta beklenmedik yanıt verdi): bir kez haber ver
    doubtful = [m for m in candidates if m not in gone and m in known and m not in state.get("suphe", [])]
    if doubtful and len(candidates) <= MAX_AT_ONCE:
        titles = "\n".join(f"• {known[m].get('b', m)}" for m in doubtful)
        notify(f"ℹ️ Şu gönderi Instagram listesinde yok ama silindiğini doğrulayamadım, kopyalarına dokunmadım:\n{titles}")
        state["suphe"] = (state.get("suphe", []) + doubtful)[-50:]

    queue = state.setdefault("bekleyen", [])
    for mid in gone:
        entry = known.pop(mid)
        log.append(round(now, 1))
        queue.append(dict({"id": mid, "entry": entry, "facebook": None if fb_secret else ""},
                          **copies_of(mid, entry, posted, now)))
    state["gunluk"] = log

    for m in items:
        t = _ts(m.get("timestamp"))
        if t:
            cap = m.get("caption") or ""
            known[str(m.get("id"))] = {"t": t, "k": caption_key(cap), "b": (cap.strip().splitlines() or [""])[0][:90],
                                       "l": m.get("permalink", "")}
    state["bilinen"] = dict(sorted(known.items(), key=lambda kv: kv[1]["t"], reverse=True)[:KEEP_KNOWN])

    if _dry():
        for job in queue:
            print(f"DENEME: silinmiş görünüyor, kopyaları silinecekti: {job['entry'].get('b')}")
        return 0

    if queue:
        videos, page_token = [], ""
        if fb_secret and any(j.get("facebook") != "" for j in queue):
            try:
                videos, page_token = facebook_videos(fb_secret, ig_id)
            except fb.FacebookError as exc:
                print(f"Facebook listesi okunamadı: {exc}")
        # Instagram'da duran gönderiyle aynı açıklamalı Facebook videosu o gönderiye de ait olabilir: dokunma
        alive = {e["k"] for e in state["bilinen"].values()}
        used: set = set()
        left = []
        for job in queue:
            if job["entry"].get("k") in alive and job.get("facebook") is None:
                job["facebook"] = ""
                notify(f"🗑 Instagram'dan silinmiş: {job['entry'].get('b')}\nAynı açıklamalı bir gönderi daha yayında "
                       "olduğu için Facebook kopyasına dokunmadım.")
            lines = remove_copies(job, token, videos, page_token, used)
            job["deneme"] = job.get("deneme", 0) + 1
            first = job["deneme"] == 1
            if _done(job) or job["deneme"] >= MAX_TRIES:
                if not _done(job):
                    lines.append("Kalan kopyalar silinemedi, elle sil.")
                if first or lines:
                    notify(f"🗑 Instagram'dan silinmiş: {job['entry'].get('b')}\n" + "\n".join(lines))
            else:
                left.append(job)
                if first:
                    notify(f"🗑 Instagram'dan silinmiş: {job['entry'].get('b')}\n" + "\n".join(lines) +
                           "\nKalanlar yeniden denenecek.")
        state["bekleyen"] = left

    if json.dumps(state, sort_keys=True) != before:
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    # Zamanlı tarama 5 dakikada bir tetiklenir; silinme kontrolü 10 dakikada bir yeter (Meta çağrısı az olsun)
    if os.environ.get("SILINEN_THROTTLE") == "1" and (datetime.now(TR_TZ).minute % 10) >= 5:
        sys.exit(0)
    sys.exit(run())
