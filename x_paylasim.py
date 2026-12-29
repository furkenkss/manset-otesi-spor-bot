"""Instagram'da yayınlanan gönderiyi X'e de atar (furkan 26.12.2026), Buffer ücretsiz plan. İki botta aynı dosya.

İlke (facebook_reels ile aynı): X tarafındaki HİÇBİR hata Instagram akışını etkilemez.
- Yayın başarılı olunca yalnız sıraya koyulur (`queue`); gönderim tur bitince, posted.json yazılmışken (`flush`).
- Story gitmez. Kart gönderisi görsel (en çok 4), gerçek Reels video olarak gider; yayıncı videolu Reels'in yalnız
  kapağı gider (telif).
- X sınırı 280: açıklama cümle ortasından kesilmeden kısaltılır; şart olan atıf (CC BY, Unsplash, Coverr) kalır.
- `createPost` yeniden denenmez (çift paylaşım olmaz). Yalnız `BUFFER_X_HANDLE` hesabına yayınlanır.
- Buffer ücretsiz kota dar (30 günde 3.000 istek, TikTok ile ortak): kanal kimliği posted.json'da saklanır, yayın
  durumu sorgulanmaz, günde en çok `DAILY_CAP` gönderi (güne yayılır).

Secret: BUFFER_API_KEY (yoksa modül kapalı). Değişkenler: BUFFER_X_HANDLE, X_PAYLASIM=0 kapatır.
Durum: posted.json > x_paylasim = {log, org, channel, handle, pause_until, pause_reason, token_fp, notified_at}
Kontrol (yayın yapmaz): python3 x_paylasim.py --kontrol
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import gemini_client
import kayit
import x_analiz

API = "https://api.buffer.com"
UPLOAD = "https://uploads.buffer.com/uploads"
STATE_KEY = "x_paylasim"
DAILY_CAP = 16                 # hesap başına; X'in doğrulanmamış sınırı 50, asıl sınır Buffer istek kotası
LIMIT = 280
MAX_IMAGES = 4
MAX_SENTENCES = 2              # başlığın altında en çok iki özet cümlesi (skor/fikstür satırları sayılmaz)
AUTH_PAUSE_H, LIMIT_PAUSE_H, NOTIFY_GAP_H = 24, 6, 24
POLL_WAITS = (5, 10, 20, 30, 45)   # video işlenirken; her sorgu kotadan yer
MAX_RUN_AGE_SEC = int(os.environ.get("X_MAX_RUN_MIN", "").strip() or 30) * 60
TR = timezone(timedelta(hours=3))

_queue: list[dict] = []
_started = time.monotonic()


class XError(Exception):
    """kind: auth | limit | other. sure_not_sent: gönderi kesinlikle oluşmadı."""

    def __init__(self, message: str, kind: str = "other", sure_not_sent: bool = True):
        super().__init__(message.replace(_key() or "\0", "***")[:300])
        self.kind, self.sure_not_sent = kind, sure_not_sent


def _key() -> str:
    return os.environ.get("BUFFER_API_KEY", "").strip()


def handle() -> str:
    default = "mansetotesispor" if "spor" in os.environ.get("GITHUB_REPOSITORY", "") else "mansetotesitr"
    return (os.environ.get("BUFFER_X_HANDLE", "").strip() or default).lstrip("@").lower()


def _dry() -> bool:
    return os.environ.get("DRY_RUN", "0").strip() == "1"


def enabled() -> bool:
    if os.environ.get("X_PAYLASIM", "").strip() == "0":
        return False
    return _dry() or bool(_key())


# ---------- metin ----------

_ATTRIBUTION_RE = re.compile(r"Wikimedia|Unsplash|Coverr|CC[ -]BY|CC0|OpenStreetMap|^(?:📷|🎵|🎥)|"
                             r"^(?:Fotoğraf|Görsel|Müzik|Video|Harita)\s*:", re.I)
# Instagram'a özgü çağrılar X'e gitmez (cümle bazında)
_CTA_RE = re.compile(r"takip (?:et|edin|etmeyi)\b|takipte kal|takibe al|\bkaydet(?:in|meyi)?\b|yorumlar(?:a|da)\b|"
                     r"yorum (?:yap|bırak)|yorumunu|profildeki|sayfamız|kaydır|@\w+|devamı (?:profil|bio)", re.I)
_PREFIX_RE = re.compile(r"^\[([^\]]+)\]\s*")


_DOMAIN_RE = re.compile(r"(?<![\w@.])(?:[\w-]+\.)+(?:com|co|org|net|tr|gov|io)\b(?:/[^\s)]*)?", re.IGNORECASE)


def weight(text: str) -> int:
    """X'in karakter sayımı: Latin/Türkçe harf 1, emoji ve diğerleri 2."""
    text = _DOMAIN_RE.sub("x" * 23, text)  # X her alan adını bağlantı sayar (28.12.2026: 280 aşıldı, gönderi reddedildi)
    return sum(1 if (c <= "\u10ff" or "\u2000" <= c <= "\u200d" or "\u2010" <= c <= "\u201f"
                     or "\u2032" <= c <= "\u2037") else 2 for c in text)


def _sentences(paragraph: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?…])(?<!Prof\.)(?<!Dr\.)(?<!Doç\.)\s+(?=[\"'“(A-ZÇĞİÖŞÜ0-9•▪🔹📊])", paragraph.strip()) if s]


def x_text(caption: str) -> str:
    """Instagram açıklamasından X metni: başlık, sığdığı kadar tam cümle/satır, atıf ve en çok 2 etiket."""
    tags, credits, blocks = [], [], []
    for para in re.split(r"\n\s*\n", (caption or "").strip()):
        lines = []
        for line in para.split("\n"):
            line = line.strip()
            tags += re.findall(r"#\w+", line)
            line = re.sub(r"(?:^|\s)#\w+|https?://\S+|www\.\S+", "", line).strip()
            if not line:
                continue
            if _ATTRIBUTION_RE.search(line):
                credits.append(re.sub(r"\s*[•|]\s*@\w+", "", line))
                continue
            if line.startswith("Kaynak:"):
                line = re.sub(r"\s*[•|]\s*@\w+", "", line)
                lines.append(line)
                continue
            kept = [s for s in _sentences(line) if not _CTA_RE.search(s)]
            if kept:
                lines.append(" ".join(kept))
        if lines:
            blocks.append(lines)
    if not blocks:
        return ""

    title = blocks[0][0]
    m = _PREFIX_RE.match(title)
    if m:
        title = title[m.end():]
        if m.group(1).upper().startswith("SON DAKİKA"):
            title = "SON DAKİKA: " + title
    blocks[0] = blocks[0][1:]
    tail = "\n".join(dict.fromkeys(credits))
    budget = LIMIT - (weight(tail) + 2 if tail else 0)
    text = title
    if weight(text) > budget:
        while text and weight(text + "…") > budget:
            text = text.rsplit(" ", 1)[0] if " " in text else text[:-1]
        text = text.rstrip(" ,;:-") + "…"
    else:
        full, prose = False, 0
        for i, lines in enumerate(blocks):
            for j, line in enumerate(lines):
                bits = _sentences(line)
                for k, sentence in enumerate(bits):
                    if i and sentence.endswith("?"):   # kapanış sorusu
                        continue
                    is_prose = sentence.endswith((".", "!", "…"))
                    if is_prose and prose >= MAX_SENTENCES:
                        full = True
                        break
                    sep = " " if k else ("\n" if j else "\n\n")
                    if weight(text + sep + sentence) > budget:
                        full = True
                        break
                    text += sep + sentence
                    prose += is_prose
                if full:
                    break
            if full:
                break
    if tail:
        text += "\n\n" + tail
    added = ""
    for tag in list(dict.fromkeys(tags))[:2]:
        piece = (" " if added else "\n\n") + tag
        if weight(text + added + piece) <= LIMIT:
            added += piece
    return text + added


_ITEM_RE = re.compile(r"^(\d{1,2})\.\s+(\S.*)$")


_SCORE_RE = re.compile(r"(?<![\d.])\d{1,3}\s?-\s?\d{1,3}(?![\d.])|(?<!\d)\d{2}:\d{2}(?!\d)")


def _score_thread(caption: str) -> list[str]:
    """Uzun skor/fikstür listesi: 280'de kesilmesin, satırlar dizi hâlinde hepsi gitsin. Kısaysa ya da liste değilse []."""
    lines = []
    for line in (caption or "").split("\n"):
        line = line.strip()
        if line.startswith(("#", "@")) or _CTA_RE.search(line) or line.endswith("?"):
            continue
        lines.append(_PREFIX_RE.sub(lambda p: p.group(1) + " ", line))
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if weight(text) <= LIMIT or sum(bool(_SCORE_RE.search(l)) for l in lines) < 6:
        return []
    parts, current = [], ""
    for block in text.split("\n\n"):               # lig başlığı maçlarından ayrılmasın
        joined = f"{current}\n\n{block}" if current else block
        if weight(joined) <= LIMIT:
            current = joined
            continue
        if current:
            parts.append(current)
        current = ""
        for line in block.split("\n"):
            joined = f"{current}\n{line}" if current else line
            if weight(joined) <= LIMIT:
                current = joined
            else:
                parts.append(current)
                current = line
    parts.append(current)
    return [p for p in parts if p and weight(p) <= LIMIT][:12]


def x_thread(caption: str) -> list[str]:
    """Toplu manşet açıklaması (1. başlık + bilgi satırı) 280'e sığmaz: her madde dizide ayrı gönderi olur
    (furkan 27.12.2026: "bu tip haberlerde de içeriği ekle"). Liste değilse []."""
    items, current, head = [], None, ""
    for line in (caption or "").split("\n"):
        line = line.strip()
        m = _ITEM_RE.match(line)
        if m and int(m.group(1)) == len(items) + 1:
            current = [m.group(2)]
            items.append(current)
        elif not line or line.startswith(("#", "@")):
            current = None
        elif current is not None:
            current.append(line)
        elif not items and not head:
            head = _PREFIX_RE.sub(lambda p: p.group(1) + " ", line).strip()
    if len(items) < 3:
        return _score_thread(caption)
    parts = []
    for n, item in enumerate(items, 1):
        title, info = item[0], " ".join(item[1:])
        options = [f"{n}. {title}\n{info}".strip(), f"{n}. {info or title}", f"{n}. {title}"]
        text = next((o for o in options if weight(o) <= LIMIT), "")
        if not text:
            text = options[-1]
            while weight(text + "…") > LIMIT:
                text = text.rsplit(" ", 1)[0]
            text += "…"
        parts.append(text)
    if head and weight(f"{head}\n\n{parts[0]}") <= LIMIT:
        parts[0] = f"{head}\n\n{parts[0]}"
    for tag in list(dict.fromkeys(re.findall(r"#\w+", caption)))[:2]:
        if weight(f"{parts[-1]} {tag}") <= LIMIT:
            parts[-1] += f" {tag}"
    return parts


# ---------- X'e özgü yazım (furkan 26.12.2026: "X'te asıl ilgi çeken metindir") ----------

X_MODELS = ("gemini-3.1-flash-lite",)   # son denetimin kullandığı ilk modelin kotasını yemesin
_PROMPT = """Aşağıdaki onaylanmış Instagram açıklamasından X (Twitter) için Türkçe bir gönderi metni yaz.
- İlk satır tek cümlelik güçlü bir giriş: haberin en çarpıcı gerçeğiyle başla (kim, ne oldu, varsa rakam/skor). Merak uyandırsın ama bilgiyi SAKLAMASIN; soru sorma.
- Boş satır. Sonra ilk satırı TEKRAR ETMEYEN 1-2 kısa cümle: neden, ayrıntı, maçta golcüler. Ek bilgi yoksa yalnız ilk satırı yaz.
- Okurun bir yakınına göndermek isteyeceği somut bilgiyi (kimi etkiliyor, ne zaman, kaç; maçta saat/kanal) açıklamada
  varsa ilk satıra al. (X'in yayımladığı sıralama kodunda en ağır olumlu tepkiler gönderiyi paylaşmak, alıntılamak ve
  yanıtlamak; 'ilgilenmiyorum' ve sessize alma ise ağır ceza: abartılı ya da boş cümle yazma.)
- YALNIZ açıklamada yazan bilgileri kullan. İddia olanı kesin gibi yazma, yeni isim, rakam, yorum, tahmin ekleme.
- En fazla {limit} karakter. Etiket, bağlantı, emoji, @hesap, takip/kaydet çağrısı, "işte", "flaş", "bomba", "şok", üç nokta YOK.
Yalnız gönderi metnini döndür.

{notes}AÇIKLAMA:
{caption}"""
_BANNED_RE = re.compile(r"https?:|www\.|[@#…]|\.\.\.|takip et|kaydet|profil|yorum yap|\b(?:işte|flaş|bomba|şok|inanılmaz)\b", re.I)
_CLAIM_STEMS = ("resmen", "resmi", "kesinleş", "imzala", "açıkla", "duyur", "doğrula", "onayla", "hayatını kaybet", "istifa")
_NUMBER_RE = re.compile(r"\d+(?:[.,:]\d+)*")


def _lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower().replace("’", "'")


def faithful(body: str, caption: str) -> bool:
    """Yazılan metin açıklamada olmayan sayı, ad ya da kesinlik iddiası eklemiyor mu?"""
    source = _lower(caption)
    if not body or _BANNED_RE.search(body) or body.rstrip()[-1] not in ".!\"”'’0123456789" or "?" in body.split("\n")[0]:
        return False
    if not set(_NUMBER_RE.findall(body)) <= set(_NUMBER_RE.findall(caption)):
        return False
    low = _lower(body)
    if any(stem in low and stem not in source for stem in _CLAIM_STEMS):
        return False
    for sentence in re.split(r"(?<=[.!?:])\s+|\n+", body):
        words = [w.strip("\"“”'‘’(),.!;:-") for w in sentence.split()]
        for i, word in enumerate(words):
            if not word[:1].isupper():
                continue
            # cümle başı sıradan bir sözcük olabilir; ek almışsa ya da ardından büyük harf geliyorsa addır
            if i == 0 and not ("'" in word or "’" in word or (len(words) > 1 and words[1][:1].isupper())):
                continue
            stem = _lower(word).split("'")[0]
            if stem not in source and not (len(stem) > 5 and stem[:5] in source):
                return False
    return True


def compose(caption: str, generate=None, notes: str = "") -> str:
    """X'e özgü metin; yazılamaz ya da açıklamaya sadık değilse kural tabanlı kısaltma."""
    fallback = x_text(caption)
    tags = list(dict.fromkeys(re.findall(r"#\w+", caption or "")))[:2]
    credits = "\n".join(dict.fromkeys(line.strip() for line in (caption or "").split("\n")
                                      if _ATTRIBUTION_RE.search(line.strip())))
    credits = re.sub(r"(?:\s*[•|]\s*@\w+)|\s*https?://\S+|\s*#\w+", "", credits).strip()
    limit = LIMIT - (weight(credits) + 2 if credits else 0)
    payload = {"contents": [{"parts": [{"text": _PROMPT.format(limit=limit - 30, caption=caption, notes=(
                   "BUGÜNKÜ YAZIM NOTU (yalnız üslup; buradan bilgi, ad ya da rakam ALMA):\n" + notes + "\n\n") if notes else "")}]}],
               "generationConfig": {"temperature": 0.4}}
    try:
        response, _ = (generate or gemini_client.generate_content)(payload, models=X_MODELS)
        if response is None or response.status_code != 200:
            return fallback
        body = response.json()["candidates"][0]["content"]["parts"][0]["text"].strip().strip("`").strip()
    except Exception as exc:
        print(f"X metni yazılamadı ({type(exc).__name__}); kural metni kullanılıyor.")
        return fallback
    if weight(body) > limit or not faithful(body, caption):
        print(f"X metni açıklamaya sadık değil ya da uzun; kural metni kullanılıyor: {body[:120]}")
        return fallback
    text = body + (f"\n\n{credits}" if credits else "")
    added = ""
    for tag in tags:
        piece = (" " if added else "\n\n") + tag
        if weight(text + added + piece) <= LIMIT:
            added += piece
    return text + added


# ---------- sıra ----------

def queue(caption: str, images=(), video=None) -> bool:
    """Instagram yayını başarılı olunca çağrılır; ağ isteği yapmaz. Dosyalar tur içinde değişebildiği için kopyalanır."""
    try:
        if not enabled():
            return False
        text = x_text(caption)
        sources = [Path(p) for p in list(images or [])[:MAX_IMAGES] if p] or ([Path(video)] if video else [])
        if not text or not sources or not all(p.exists() for p in sources):
            return False
        folder = Path(tempfile.mkdtemp(prefix="xpost_"))
        files = []
        for i, src in enumerate(sources):
            is_video = src.suffix.lower() == ".mp4"
            copy = folder / f"medya{i}{'.mp4' if is_video else '.jpg'}"
            shutil.copyfile(src, copy)
            files.append(copy)
        _queue.append({"caption": caption, "text": text, "files": files, "folder": folder})
        return True
    except Exception as exc:
        print(f"::warning::X paylaşımı sıraya alınamadı: {type(exc).__name__}")
        return False


# ---------- Buffer ----------

def _http_error(what: str, r) -> XError:
    kind = "auth" if r.status_code in (401, 403) else "limit" if r.status_code == 429 else "other"
    return XError(f"{what}: HTTP {r.status_code} {str(getattr(r, 'text', ''))[:160]}", kind, r.status_code < 500)


def _graphql(query: str, variables: dict | None = None) -> dict:
    try:
        r = requests.request("POST", API, json={"query": query, "variables": variables or {}},
                             headers={"Authorization": f"Bearer {_key()}"}, timeout=60)
        if r.status_code != 200:
            raise _http_error("Buffer", r)
        body = r.json()
    except XError:
        raise
    except Exception as exc:  # zaman aşımı/bozuk yanıt: istek sunucuya ulaşmış olabilir
        raise XError(f"Buffer yanıt vermedi ({type(exc).__name__})", sure_not_sent=False) from None
    if body.get("errors"):
        message = "; ".join(str(e.get("message")) for e in body["errors"])
        kind = "limit" if re.search(r"rate limit|too many", message, re.I) else "other"
        raise XError(f"Buffer: {message}", kind, not body.get("data"))
    return body.get("data") or {}


def list_channels() -> list[dict]:
    """Buffer'a bağlı bütün kanallar: {org, id, service, name, ok}."""
    found = []
    for org in _graphql("query { account { organizations { id } } }")["account"]["organizations"]:
        data = _graphql("query Channels($input: ChannelsInput!) { channels(input: $input) "
                        "{ id name displayName service isDisconnected isLocked } }", {"input": {"organizationId": org["id"]}})
        for ch in data.get("channels") or []:
            names = [str(ch.get(k) or "").strip().lstrip("@").lower() for k in ("name", "displayName")]
            found.append({"org": org["id"], "id": ch["id"], "service": str(ch.get("service", "")).lower(),
                          "names": names, "ok": not (ch.get("isDisconnected") or ch.get("isLocked"))})
    return found


def find_channel() -> tuple:
    """(organizationId, channelId). Hesap adı tutmayan X kanalına asla yayınlanmaz."""
    seen = []
    for ch in list_channels():
        if ch["service"] not in ("twitter", "x"):
            continue
        seen.append(ch["names"][0])
        if handle() in ch["names"]:
            if not ch["ok"]:
                raise XError("Buffer'da X bağlantısı kopmuş ya da kilitli, yeniden bağlanmalı", "auth")
            return ch["org"], ch["id"]
    also = f" Bağlı X hesabı: {', '.join(seen)}." if seen else ""
    raise XError(f"Buffer'da @{handle()} X hesabı bulunamadı.{also}", "auth")


def upload(path: Path, org_id: str, sleep_fn=time.sleep) -> str:
    """Dosyayı Buffer'a yükler, hazır olan dosyanın kimliğini döner."""
    data = path.read_bytes()
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}"
                    for k, v in (("filename", path.name), ("organizationId", org_id)))
    try:
        r = requests.request("POST", UPLOAD, data=data, timeout=180, headers={
            "Authorization": f"Bearer {_key()}", "Tus-Resumable": "1.0.0", "Upload-Length": str(len(data)),
            "Upload-Metadata": meta, "Content-Type": "application/offset+octet-stream"})
        if r.status_code not in (200, 201):
            raise _http_error("Buffer'a dosya yüklenemedi", r)
        asset = r.json()
        asset_id, state = asset["id"], str(asset.get("status") or "").lower()
    except XError:
        raise
    except Exception as exc:
        raise XError(f"Buffer'a dosya yüklenemedi ({type(exc).__name__})") from None
    for wait in POLL_WAITS:
        if state == "ready" or state in ("failed", "error"):
            break
        sleep_fn(wait)
        try:
            edges = _graphql("query GetAssets($input: AssetsInput!) { assets(input: $input) { edges { node { id status } } } }",
                             {"input": {"organizationId": org_id, "ids": [asset_id]}})["assets"]["edges"]
        except XError as exc:
            raise XError(str(exc), exc.kind) from None  # henüz gönderi yok
        state = str(edges[0]["node"]["status"]).lower() if edges else state
    if state != "ready":
        raise XError(f"Buffer dosyayı işleyemedi (durum: {state or 'yok'})")
    return asset_id


def create_post(channel_id: str, assets: list, text: str, thread: list | None = None) -> str:
    inp = {"channelId": channel_id, "text": text, "schedulingType": "automatic", "mode": "shareNow", "assets": assets}
    if thread:   # dizi listesi yayının kaynağıdır: kök gönderi de içinde
        inp["metadata"] = {"twitter": {"thread": [{"text": t, "assets": [] if i else assets} for i, t in enumerate(thread)]}}
    res = _graphql("mutation Post($input: CreatePostInput!) { createPost(input: $input) { __typename "
                   "... on PostActionSuccess { post { id status } } ... on MutationError { message } } }",
                   {"input": inp}).get("createPost") or {}
    if res.get("post"):
        return res["post"]["id"]
    if res.get("message"):
        kind = "limit" if re.search(r"limit", res["message"], re.I) else "other"
        raise XError(f"Buffer gönderiyi kabul etmedi: {res['message']}", kind)
    raise XError("Buffer'dan anlaşılmayan yanıt", sure_not_sent=False)


# ---------- tur sonu ----------

def _publish(state: dict, assets: list, caption: str) -> None:
    parts = x_thread(caption)
    if parts:
        try:
            create_post(state["channel"], assets, parts[0], thread=parts)
            return
        except XError as exc:
            if not exc.sure_not_sent or exc.kind != "other":
                raise
            print(f"::warning::X dizisi kabul edilmedi, tek gönderi atılıyor: {exc}")
    create_post(state["channel"], assets, compose(caption, notes=_daily_notes(state)))


def _daily_notes(state: dict) -> str:
    """Günde bir kez ilgi analizi (x_analiz); yeni not bildirim kaydına da yazılır (sabah denetimi okur)."""
    now_tr = datetime.now(TR)
    fresh = (state.get("analiz") or {}).get("date") != now_tr.strftime("%Y-%m-%d")
    text = x_analiz.notes(state, now_tr, _graphql if _key() else None, state.get("org", ""), state.get("channel", ""))
    if fresh and text and not _dry():
        kayit.yaz(f"X günlük ilgi analizi (@{handle()}, ölçülen gönderi: {state['analiz'].get('measured', 0)}):\n{text}", "x")
    return text

def allowed_now(log: list, now_tr: datetime) -> bool:
    """Günlük sınır güne yayılır: sabah paylaşımları akşamın (maç, son dakika) hakkını yemesin."""
    today = sum(1 for e in log if datetime.fromtimestamp(float(e[0]), TR).date() == now_tr.date())
    elapsed = min(1.0, max(0.0, (now_tr.hour + now_tr.minute / 60 - 7) / 17))
    return today < min(DAILY_CAP, 4 + int(DAILY_CAP * elapsed))


def _load(posted_path: Path) -> dict:
    return json.loads(posted_path.read_text(encoding="utf-8")) if posted_path.exists() else {}


def _save_state(posted_path: Path, state: dict) -> None:
    disk = _load(posted_path)
    disk[STATE_KEY] = state
    posted_path.write_text(json.dumps(disk, ensure_ascii=False, indent=2), encoding="utf-8")


def _note_error(state: dict, exc: XError, now: float, notify) -> None:
    hours = {"auth": AUTH_PAUSE_H, "limit": LIMIT_PAUSE_H}.get(exc.kind, 0)
    if hours:
        state["pause_until"] = round(now + hours * 3600, 1)
        state["pause_reason"] = exc.kind
    if exc.kind == "auth":
        state.pop("channel", None)
    if notify and now - float(state.get("notified_at", 0) or 0) >= NOTIFY_GAP_H * 3600:
        state["notified_at"] = round(now, 1)
        notify("X paylaşımı yapılamadı", f"{exc}\nInstagram paylaşımları etkilenmedi.", level="warn")


def _process(posted_path: Path, notify) -> None:
    if _dry():
        import dry_run
        notes = _daily_notes({})
        if notes:
            dry_run._log({"api": "x", "step": "analiz", "notes": notes})
        for item in _queue:
            parts = x_thread(item["caption"])
            text = parts[0] if parts else compose(item["caption"], notes=notes)
            dry_run._log({"api": "x", "step": "createPost", "handle": handle(), "text": text, "thread": parts,
                          "rule_text": item["text"], "weight": weight(text), "media": [f.suffix for f in item["files"]]})
        print(f"X (deneme modu): {len(_queue)} gönderi atılacaktı.")
        return
    if time.monotonic() - _started > MAX_RUN_AGE_SEC:
        print("::warning::X paylaşımı atlandı: tur uzun sürdü, iş akışı süresi dolabilir.")
        return
    now = time.time()
    state = _load(posted_path).get(STATE_KEY) or {}
    fp = hashlib.sha256(_key().encode()).hexdigest()[:12]
    if state.get("token_fp") != fp:
        state.update(token_fp=fp, pause_until=0, notified_at=0)
        state.pop("channel", None)
    state["log"] = [e for e in state.get("log", []) if now - float(e[0]) < 172800]
    try:
        if float(state.get("pause_until", 0) or 0) > now:
            print(f"X paylaşımı duraklatılmış ({state.get('pause_reason')}); atlandı.")
            return
        for item in _queue:
            if not allowed_now(state["log"], datetime.now(TR)):
                print("X: günlük sınır (güne yayılmış) dolu, bu gönderi atlandı.")
                break
            if not state.get("channel") or state.get("handle") != handle():
                state["org"], state["channel"] = find_channel()
                state["handle"] = handle()
            assets = []
            for f in item["files"]:
                kind = "video" if f.suffix == ".mp4" else "image"
                assets.append({kind: {"id": upload(f, state["org"])}})
            try:
                _publish(state, assets, item["caption"])
            except XError as exc:
                if not exc.sure_not_sent:   # atılmış olabilir: sayılır, yeniden denenmez
                    state["log"].append([round(time.time(), 1), "?"])
                raise
            state["log"].append([round(time.time(), 1), "ok"])
            print(f"X'e gönderildi (@{handle()}).")
    except XError as exc:
        print(f"::warning::X paylaşımı yapılamadı: {exc}")
        _note_error(state, exc, now, notify)
    finally:
        _save_state(posted_path, state)


def flush(posted_path, notify=None) -> None:
    """Tur bitince sıradakileri X'e atar. Asla istisna fırlatmaz."""
    if not _queue:
        return
    try:
        _process(Path(posted_path), notify)
    except Exception as exc:
        print(f"::warning::X adımı atlandı: {type(exc).__name__}")
    finally:
        for item in _queue:
            shutil.rmtree(item["folder"], ignore_errors=True)
        _queue.clear()


def check() -> int:
    """Yayın yapmadan: anahtar ve bağlı kanallar."""
    if not _key():
        print("::error::BUFFER_API_KEY tanımlı değil (repo secret'ı).")
        return 1
    try:
        for ch in list_channels():
            print(f"Kanal: {ch['service']} @{ch['names'][0]} {'(bağlı)' if ch['ok'] else '(KOPUK/KİLİTLİ)'}")
        org, channel = find_channel()
        print(f"@{handle()} X hesabı bağlı. Hiçbir şey yayınlanmadı.")
        try:
            posts = x_analiz.own_posts(_graphql, org, channel)
            print(f"Ölçümü olan X gönderisi: {len(posts)}")
        except Exception as exc:
            print(f"::warning::X gönderi ölçümleri okunamadı: {str(exc)[:250]}")
        trends = x_analiz.fetch_trends()
        print(f"Google Trendler: {len(trends)} başlık: {', '.join(trends[:8])}")
        print("Günlük yazım notu:\n" + (x_analiz.notes({}, datetime.now(TR), _graphql, org, channel) or "(üretilemedi)"))
        return 0
    except Exception as exc:
        print(f"::error::{str(exc).replace(_key(), '***')[:300]}")
        return 1


if __name__ == "__main__":
    sys.exit(check() if "--kontrol" in sys.argv else 2)
