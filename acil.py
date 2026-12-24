"""Acil paylaşım hızlı yolu: iki şeritli kuyruk (iki repoda aynı dosya; furkan 22.12.2026: "her acil haberde böyle bekleyecek miyiz").

Eskiden bütün turlar tek kuyruktaydı: acil paylaşım, içinde 2-9 dk "doğal gecikme" bekleyen normal turun bitmesini
bekliyordu. Artık iki `concurrency` grubu var:
  - normal şerit: zamanlanmış turlar (GitHub cron ve cron-job.org, `slot` dolu)
  - acil şerit: elle ya da tarayıcıyla başlatılan canlı turlar (`slot` boş); hemen başlar, normal turu beklemez.
İki şerit aynı anda çalışabildiği için çift paylaşımı ve yığılmayı bu modül önler:
  - Normal tur her yayından önce (`before_publish`) acil tur var mı bakar: varsa bitmesini bekler, onun kaydettiği
    posted.json'u kendi verisine katar, son yayından bu yana GAP_AFTER_URGENT_MIN dolmadan paylaşmaz.
  - Acil tur beklemez. Normal turun az önce yayınladığı ama henüz commit edilmemiş paylaşımı Instagram'daki son
    açıklamalardan görür.
  - Aynı içerik zaten çıktıysa `before_publish` False döner; çağıran paylaşımı atlar, haber turu sıradaki haberle sürer.
Acil turun adı "ACİL" ile başlar (workflow `run-name`); normal tur onu GitHub çalıştırma listesinden bu adla tanır.
GitHub'a ulaşılamazsa hiçbir şey durmaz, eskisi gibi yayınlanır.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import re
import time
from datetime import datetime

import requests

TITLE_PREFIX = "ACİL"
MAX_WAIT_SEC = 12 * 60          # normal tur acil turu en çok bu kadar bekler (toplam)
POLL_SEC = 15
GAP_AFTER_URGENT_MIN = 8        # account_guard.MIN_ANY_GAP_MIN ile aynı: iki turun yayınları arası
CAPTION_WINDOW_SEC = 45 * 60    # Instagram'daki son açıklamalarda bakılan süre
START_MARGIN_SEC = 10 * 60      # posted.json kurulumdan önce indirilir: bot başlamadan az önce biten acil tur da sayılır
URGENT_GAP_SEC = 75             # acil tur, normal turun saniyeler önceki yayınıyla üst üste binmesin (spam sinyali)
_API = "https://api.github.com"

_data: dict = {}
_base: dict = {}
_remote: dict = {}
_started = time.time()
_merged_at = 0.0
_waited = 0.0
_duplicate = False
_own: list = []  # bu turun kendi yayınladığı açıklamalar (kendi kendinin tekrarı sayılmasın)
_claim: tuple | None = None  # (posted.json listesi, anahtar, normalleştirici): yayınlanmak üzere olan kayıt


def is_urgent() -> bool:
    return os.environ.get("ACIL", "0").strip() == "1"


def bind(data: dict) -> None:
    """main() posted.json'u yükleyince çağrılır. `_base`: tur başındaki hâl (hangi değeri kimin değiştirdiğini ayırmak için)."""
    global _data, _base, _remote, _started, _merged_at, _waited, _duplicate, _claim
    _claim = None
    _data, _base, _remote = data, copy.deepcopy(data), {}
    _started, _merged_at, _waited, _duplicate = time.time(), 0.0, 0.0, False
    _own.clear()


def bound() -> dict:
    return _data


def waited_sec() -> float:
    return _waited


def duplicate() -> bool:
    """Son `before_publish` çağrısı aynı içerik zaten yayında diye mi durdurdu?"""
    return _duplicate


# ---------------------------------------------------------------- GitHub
def _gh_get(path: str, params: dict | None = None):
    r = requests.get(f"{_API}/repos/{os.environ['GITHUB_REPOSITORY']}/{path}", params=params, timeout=15,
                     headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    return r.json()


def _ts(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def urgent_runs() -> tuple[bool, float]:
    """(şu an bekleyen/çalışan acil tur var mı, bu tur başladıktan sonra biten son acil turun bitiş zamanı ya da 0)."""
    if not os.environ.get("GITHUB_TOKEN") or not os.environ.get("GITHUB_REPOSITORY"):
        return False, 0.0
    wf = os.environ.get("GITHUB_WORKFLOW_REF", "").split("@")[0].rsplit("/", 1)[-1]
    try:
        runs = _gh_get(f"actions/workflows/{wf}/runs", {"per_page": 30}).get("workflow_runs", [])
    except Exception as exc:  # noqa: BLE001
        print(f"Acil tur kontrolü yapılamadı, yayın sürüyor: {str(exc)[:120]}")
        return False, 0.0
    active, ended = False, 0.0
    for r in runs:
        if not str(r.get("display_title", "")).startswith(TITLE_PREFIX) or str(r.get("id")) == os.environ.get("GITHUB_RUN_ID"):
            continue
        if r.get("status") != "completed":
            active = True
        else:
            t = _ts(r["updated_at"])
            if t > _started - START_MARGIN_SEC:
                ended = max(ended, t)
    return active, ended


def fetch_remote() -> dict:
    """main dalındaki güncel posted.json ({}: alınamadı). Dosya 1 MB'ı geçerse içerik blob'dan okunur."""
    meta = _gh_get("contents/posted.json", {"ref": "main"})
    raw = meta.get("content") or _gh_get(f"git/blobs/{meta['sha']}").get("content", "")
    return json.loads(base64.b64decode(raw).decode("utf-8"))


# ---------------------------------------------------------------- birleştirme
_MISSING = object()


def merge_into(mine: dict, theirs: dict, base: dict) -> None:
    """Uzaktaki yenilikleri `mine` içine yerinde katar (başka yerde tutulan liste/sözlük başvuruları bozulmaz).
    Listede yalnız tur başından beri eklenenler alınır; tek değerde bizim değiştirmediğimiz uzaktakine uyar, ikimiz de
    değiştirdiysek sayının ve zamanın büyüğü kalır."""
    for k, v in theirs.items():
        b = base.get(k, _MISSING) if isinstance(base, dict) else _MISSING
        if k not in mine:
            if b is _MISSING:  # bizim bu turda sildiğimiz anahtar geri gelmesin
                mine[k] = copy.deepcopy(v)
        elif isinstance(mine[k], dict) and isinstance(v, dict):
            merge_into(mine[k], v, b if isinstance(b, dict) else {})
        elif isinstance(mine[k], list) and isinstance(v, list):
            old = b if isinstance(b, list) else []
            mine[k].extend(copy.deepcopy(x) for x in v if x not in old and x not in mine[k])
        elif v != b and v != mine[k]:
            if mine[k] == b:
                mine[k] = v
            elif isinstance(v, (int, float)) and isinstance(mine[k], (int, float)) and not isinstance(v, bool):
                mine[k] = max(mine[k], v)
            elif isinstance(v, str) and isinstance(mine[k], str) and re.match(r"\d{4}-\d\d-\d\d", v) and re.match(r"\d{4}-\d\d-\d\d", mine[k]):
                mine[k] = max(mine[k], v)


def refresh(ended: float) -> None:
    """Acil tur bittiyse onun kaydını veriye katar. Uzak sürüm önbellekte tutulur; geri alma (son_denetim._restore)
    katılanı silmiş olabileceği için her yayından önce yeniden uygulanır."""
    global _remote, _merged_at
    if ended > _merged_at:
        try:
            _remote, _merged_at = fetch_remote(), ended
            print("Acil turun kaydı alındı.")
        except Exception as exc:  # noqa: BLE001
            print(f"::warning::Acil turun kaydı okunamadı: {str(exc)[:120]}")
    if _remote:
        merge_into(_data, _remote, _base)
        log = (_data.get("account_guard") or {}).get("log")
        if log:
            log.sort(key=lambda e: float(e[0]))


# ---------------------------------------------------------------- tekrar
def _words(text: str) -> set:
    t = (text or "").replace("İ", "i").replace("I", "ı").lower()
    return set(re.findall(r"\w+", t))


def same_first_line(a: str, b: str) -> bool:
    """İki açıklamanın ilk satırı (başlık) aynı içeriği mi anlatıyor? Sayılar (skor, tutar) tutmalı."""
    x, y = (_words(re.sub(r"#\w+", "", (t or "").strip().split("\n")[0])) for t in (a, b))
    if min(len(x), len(y)) < 3 or {w for w in x if w.isdigit()} != {w for w in y if w.isdigit()}:
        return False
    return len(x & y) / len(x | y) >= 0.8


def recent_captions(captions_fn) -> list[tuple[float, str]]:
    """Diğer şeridin son dakikalardaki yayınları: (zaman, açıklama). captions_fn: [{caption, timestamp}]."""
    out = []
    for m in captions_fn() or []:
        try:
            ts = _ts(re.sub(r"\+0000$", "+00:00", m.get("timestamp", "")))
        except ValueError:
            continue
        text = m.get("caption") or ""
        if time.time() - ts < CAPTION_WINDOW_SEC and not any(same_first_line(text, o) for o in _own):
            out.append((ts, text))
    return out


def _is_duplicate(caption: str, article: dict | None, captions: list[str], same_event) -> bool:
    if caption and any(same_first_line(caption, c) for c in captions):
        return True
    if not article or not same_event:
        return False
    new = [t for t in _remote.get("today_items", []) if t not in _base.get("today_items", [])]
    new += [{"title": c.strip().split("\n")[0], "sum": " ".join(c.strip().split("\n")[1:])[:240]} for c in captions if c.strip()]
    return bool(new) and same_event(article.get("title_orig") or article.get("title", ""), article.get("summary", ""), new)


def claim(field: str | None = None, key: str = "", norm=str) -> None:
    """Sıradaki yayın posted.json[field] içine `key` olarak yazılacak. Diğer şerit bu tur sürerken aynı kaydı
    yazmışsa `before_publish` durdurur: Story'nin açıklaması yoktur, açıklama karşılaştırması onu göremez.
    Yayından sonra claim() ile bırakılır."""
    global _claim
    _claim = (field, key, norm) if field else None


def _claimed() -> bool:
    if not _claim:
        return False
    field, key, norm = _claim
    before = {norm(x) for x in _base.get(field, [])}
    return norm(key) not in before and norm(key) in {norm(x) for x in _remote.get(field, [])}


# ---------------------------------------------------------------- yayın öncesi kapı
def before_publish(caption: str = "", article: dict | None = None, captions_fn=None, same_event=None, sleep=time.sleep) -> bool:
    """Her canlı yayından hemen önce. True: yayınla. False: aynı içerik diğer şeritten az önce çıktı, yayınlama."""
    global _waited, _duplicate
    _duplicate = False
    recent = []
    if is_urgent():
        recent = recent_captions(captions_fn) if captions_fn else []
    else:
        active, ended = urgent_runs()
        if active:
            print("Acil paylaşım sürüyor; normal tur yol veriyor.")
        while active and _waited < MAX_WAIT_SEC:
            sleep(POLL_SEC)
            _waited += POLL_SEC
            active, ended = urgent_runs()
        refresh(ended)
        if not _remote:
            return True
        recent = recent_captions(captions_fn) if captions_fn and (caption or article) else []
    captions = [c for _t, c in recent]
    if _claimed() or _is_duplicate(caption, article, captions, same_event):
        _duplicate = True
        print("::warning::Aynı içerik diğer şeritten az önce yayınlandı; bu paylaşım atlandı (çift paylaşım önlemi).")
        return False
    if is_urgent():
        wait = max((t for t, _c in recent), default=0.0) + URGENT_GAP_SEC - time.time()
        if wait > 0:
            print(f"Normal turun yayını yeni çıktı; {wait:.0f} sn bekleniyor.")
            sleep(wait)
    else:
        theirs = [float(e[0]) for e in (_remote.get("account_guard") or {}).get("log", [])]
        wait = min(max(theirs, default=0.0) + GAP_AFTER_URGENT_MIN * 60 - time.time(), MAX_WAIT_SEC + 300 - _waited)
        if wait > 0:
            print(f"Acil paylaşımla art arda gelmesin diye {wait:.0f} sn bekleniyor.")
            sleep(wait)
            _waited += wait
    return True


def note_published(caption: str) -> None:
    if caption:
        _own.append(caption)
