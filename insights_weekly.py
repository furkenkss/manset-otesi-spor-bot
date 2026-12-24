"""Haftalık etkileşim raporu (G1) ve yayın kanalı hazır metni (G3).

Gemini harcamaz. Graph API'ye haftada EN FAZLA 3 çağrı yapar (uygulama istek limiti için), normalde 2:
  1) GET /{IG_USER_ID}/media?fields=...,insights.metric(reach,saved,shares,views,ig_reels_avg_watch_time,reels_skip_rate)&limit=50
  2) GET /{IG_USER_ID}?fields=followers_count,media_count
  Geri düşme yalnız hata halinde: hata iletisi yeni ölçümlerden birini anıyorsa o ölçüm çıkarılıp, anmıyorsa insights'sız
  yeniden istenir. Medya çağrıları üç hakkı da kullanırsa o hafta takipçi yazılmaz.
Rate limit hatasında (4/17/32/613) yeniden denenmez; hafta kilidi konmaz, sonraki turda tekrar dener.
Metrikler (Instagram Graph API media insights): reach, saved, shares (beğeni/yorum like_count, comments_count alanlarından).
'impressions' 2 Temmuz 2024 sonrası medyalarda kaldırıldı, bu yüzden kullanılmaz. Albüm (carousel) medyalarında insights
dönmeyebilir; bu durumda o gönderi erişim/kaydetme ortalamasına katılmaz.
'ig_reels_avg_watch_time' (milisaniye; kayıtta saniye) ve 'reels_skip_rate' (ilk 3 sn'de geçme yüzdesi, Meta'ya göre
tahmini ve geliştirme aşamasında) yalnız Reels'e aittir. Meta karışık medya listesinde bunları reddederse bütün istek
düşmesin diye çıkarılıp yeniden istenir; o hafta Reels izlenme süresi boş kalır ve rapora not düşülür.
Hata hiçbir koşulda botu çökertmez.
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime, timedelta, timezone

import caption_label

TR_TZ = timezone(timedelta(hours=3))
HANDLE = "@mansetotesispor"
# Yayın günü sınırı: gece yarısından sonraki turlar önceki güne ait sayılır
DAY_SHIFT_HOURS = 4
# Yayın kanalı özeti bu saat aralığında (TSİ) çalışır: önceki günün özeti
SUMMARY_HOURS = (0, 1, 2, 3)
KEEP_WEEKS = 12
RATE_LIMIT_CODES = {4, 17, 32, 613}
FULL_METRICS = ("reach", "saved", "shares", "views", "ig_reels_avg_watch_time", "reels_skip_rate")
REEL_METRICS = ("ig_reels_avg_watch_time", "reels_skip_rate")
GENERIC_TAGS = {"#sondakika", "#haber", "#haberler", "#gündem", "#günözeti", "#türkiye", "#spor", "#sporhaberleri",
                "#manşetötesi", "#mansetotesi", "#keşfet", "#instagram"}
TYPE_LABELS = {"REELS": "Reels", "FEED": "Tekli post", "CAROUSEL_ALBUM": "Carousel"}


def _log(msg: str) -> None:
    print(f"[insights_weekly] {msg}")


def day_key(now_tr: datetime) -> str:
    """Yayın günü anahtarı (YYYY-MM-DD)."""
    return (now_tr - timedelta(hours=DAY_SHIFT_HOURS)).strftime("%Y-%m-%d")


def stamp_items(data: dict, now_tr: datetime) -> None:
    """today_items kayıtlarına gün damgası ('d') ekler (save_posted içinden çağrılır; damgalıları değiştirmez)."""
    try:
        k = day_key(now_tr)
        for it in data.get("today_items", []):
            if isinstance(it, dict) and "d" not in it:
                it["d"] = k
    except Exception:
        pass


# ---------------------------------------------------------------------------
# G1: haftalık etkileşim
# ---------------------------------------------------------------------------

def _week_key(now_tr: datetime) -> str:
    y, w, _ = now_tr.isocalendar()
    return f"{y}-W{w:02d}"


def _cooling(data: dict, now: float) -> bool:
    try:
        st = data.get("account_guard") or {}
        return bool((st.get("access_lost") or {}).get("active")) or float(st.get("cooldown_until", 0) or 0) > now
    except Exception:
        return False


def _err_code(resp) -> int | None:
    try:
        return int(((resp.json() or {}).get("error") or {}).get("code"))
    except Exception:
        return None


def _get(req, url: str, params: dict):
    try:
        return req.get(url, params=params, timeout=30)
    except Exception as exc:
        _log(f"istek hatası: {exc}")
        return None


def _fewer_metrics(metrics: tuple, message: str) -> tuple:
    """Hatadan sonra denenecek ölçümler. İletide yeni ölçümlerden biri yoksa boş (insights'sız istek)."""
    drop = {m for m in ("views",) + REEL_METRICS if re.search(rf"\b{m}\b", message)}
    if "ig_reels_avg_watch_time" in drop:  # medya türü reddi: öteki Reels ölçümü de aynı nedenle düşer
        drop.update(REEL_METRICS)
    return tuple(m for m in metrics if m not in drop) if drop & set(metrics) else ()


def fetch_media(req, graph_base: str, ig_user_id: str, token: str, budget: list) -> list | None:
    """Son 50 medya (en fazla 3 çağrı, normalde 1). budget=[kalan_çağrı]. Başarısızsa None."""
    base_fields = "id,media_type,media_product_type,timestamp,caption,like_count,comments_count"
    metrics = FULL_METRICS
    while budget[0] > 0:
        fields = base_fields + (f",insights.metric({','.join(metrics)})" if metrics else "")
        budget[0] -= 1
        r = _get(req, f"{graph_base}/{ig_user_id}/media", {"fields": fields, "limit": 50, "access_token": token})
        if r is None:
            return None
        if getattr(r, "status_code", 0) == 200:
            try:
                return (r.json() or {}).get("data") or []
            except Exception:
                return None
        code = _err_code(r)
        try:
            message = str(((r.json() or {}).get("error") or {}).get("message") or "")
        except Exception:
            message = ""
        _log(f"media çağrısı hata (HTTP {getattr(r, 'status_code', '?')}, kod {code})")
        if code in RATE_LIMIT_CODES or not metrics:
            return None
        metrics = _fewer_metrics(metrics, message)
    return None


def _insight_val(m: dict, name: str):
    try:
        for it in (m.get("insights") or {}).get("data", []):
            if it.get("name") == name:
                vals = it.get("values") or []
                if vals:
                    return float(vals[0].get("value", 0))
                tv = it.get("total_value") or {}
                if "value" in tv:
                    return float(tv["value"])
    except Exception:
        pass
    return None


def _kind(m: dict) -> str:
    if m.get("media_product_type") == "REELS":
        return "REELS"
    if m.get("media_type") == "CAROUSEL_ALBUM":
        return "CAROUSEL_ALBUM"
    return "FEED"


def _first_line(caption: str) -> str:
    for ln in (caption or "").splitlines():
        ln = ln.strip()
        ln = re.sub(r"^\[[^\]\n]{2,40}\]\s*", "", ln)
        if ln:
            return ln[:80]
    return ""


def caption_category(caption: str) -> str:
    """Caption'dan kategori: baştaki eski [ETİKET] ya da sondaki hashtag satırının ilk etiketi; yoksa ilk anlamlı hashtag."""
    cap = (caption or "").strip()
    # Eski '[GÜNDEM]' ve yeni sondaki '#gündem' aynı anahtara düşer (caption_label)
    key = caption_label.caption_category_key(cap)
    if key:
        return key
    for tag in re.findall(r"#[\wçğıöşüÇĞİÖŞÜ]+", cap):
        if tag.lower() not in GENERIC_TAGS:
            return tag.lower()
    return ""


def _avg(xs: list) -> float:
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else 0.0


def summarize(media: list, now_utc: datetime) -> dict:
    """Son 7 günün medyalarını özetler (ham liste saklanmaz)."""
    cutoff = now_utc - timedelta(days=7)
    rows = []
    for m in media:
        try:
            ts = datetime.fromisoformat(str(m.get("timestamp", "")).replace("Z", "+00:00").replace("+0000", "+00:00"))
        except Exception:
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if ts < cutoff:
            continue
        rows.append({
            "kind": _kind(m),
            "hour": ts.astimezone(TR_TZ).hour,
            "reach": _insight_val(m, "reach"),
            "saved": _insight_val(m, "saved"),
            "shares": _insight_val(m, "shares"),
            "views": _insight_val(m, "views"),
            "watch_ms": _insight_val(m, "ig_reels_avg_watch_time"),
            "skip_rate": _insight_val(m, "reels_skip_rate"),
            "likes": m.get("like_count"),
            "comments": m.get("comments_count"),
            "caption": m.get("caption") or "",
        })
    by_type = {}
    for kind in ("REELS", "FEED", "CAROUSEL_ALBUM"):
        rs = [r for r in rows if r["kind"] == kind]
        if rs:
            by_type[kind] = {
                "count": len(rs),
                "reach": _avg([r["reach"] for r in rs]),
                "saved": _avg([r["saved"] for r in rs]),
                "shares": _avg([r["shares"] for r in rs]),
                "likes": _avg([r["likes"] for r in rs]),
                "comments": _avg([r["comments"] for r in rs]),
            }
            # Veri gelmeyen ölçüm 0 diye yazılmaz: anahtar hiç eklenmez
            for key, field, scale in (("views", "views", 1), ("avg_watch_sec", "watch_ms", 1000),
                                      ("skip_rate", "skip_rate", 1)):
                vals = [r[field] / scale for r in rs if r[field] is not None]
                if vals:
                    by_type[kind][key] = _avg(vals)
    by_slot = {}
    for r in rows:
        if r["reach"] is None:
            continue
        s = (r["hour"] // 3) * 3
        by_slot.setdefault(f"{s:02d}-{s + 3:02d}", []).append(r["reach"])
    slot_avg = {k: {"count": len(v), "reach": _avg(v)} for k, v in sorted(by_slot.items())}
    ranked = sorted([r for r in rows if r["saved"] is not None],
                    key=lambda r: (r["saved"], r["reach"] or 0), reverse=True)[:5]
    top = [{"line": _first_line(r["caption"]), "category": caption_category(r["caption"]), "kind": r["kind"],
            "saved": int(r["saved"]), "reach": int(r["reach"] or 0)} for r in ranked]
    cats = {}
    for r in rows:
        c = caption_category(r["caption"])
        if c and r["reach"] is not None:
            cats.setdefault(c, []).append(r["reach"])
    top_cats = sorted(({"category": c, "count": len(v), "reach": _avg(v)} for c, v in cats.items()),
                      key=lambda x: x["reach"], reverse=True)[:5]
    return {"media_count_7d": len(rows), "by_type": by_type, "by_slot": slot_avg, "top_saved": top,
            "top_categories": top_cats}


def format_report(week: str, rec: dict) -> str:
    L = [f"Hafta {week} ({HANDLE})"]
    fc = rec.get("followers")
    if fc is not None:
        d = rec.get("followers_delta")
        L.append(f"Takipçi: {fc}" + (f" ({d:+d} geçen haftaya göre)" if d is not None else ""))
    L.append(f"Son 7 gün: {rec.get('media_count_7d', 0)} gönderi")
    for kind, v in (rec.get("by_type") or {}).items():
        L.append(f"- {TYPE_LABELS.get(kind, kind)}: {v['count']} adet • erişim {v['reach']:g} • kayıt {v['saved']:g} • "
                 f"paylaşım {v['shares']:g} • beğeni {v['likes']:g} • yorum {v['comments']:g}"
                 + "".join(f" • {label.format(v[key])}" for key, label in
                           (("views", "izlenme {:g}"), ("avg_watch_sec", "ort. izleme {:g} sn"),
                            ("skip_rate", "ilk 3 sn'de geçen %{:g}")) if key in v))
    slots = rec.get("by_slot") or {}
    if slots:
        best = max(slots.items(), key=lambda kv: kv[1]["reach"])
        L.append("Saat dilimi (TSİ) ort. erişim: " + ", ".join(f"{k}: {v['reach']:g}" for k, v in slots.items()))
        L.append(f"En iyi dilim: {best[0]}")
    if rec.get("top_saved"):
        L.append("Kaydetmeye göre en iyi 5:")
        for i, t in enumerate(rec["top_saved"], 1):
            cat = f" [{t['category']}]" if t.get("category") else ""
            L.append(f"{i}. {t['line']}{cat} — kayıt {t['saved']} / erişim {t['reach']}")
    if rec.get("top_categories"):
        L.append("Kategori ort. erişim: " + ", ".join(f"{c['category']} {c['reach']:g} ({c['count']})" for c in rec["top_categories"]))
    if rec.get("note"):
        L.append(rec["note"])
    return "\n".join(L)


def maybe_run_weekly(data: dict, now_tr: datetime, req, ig_user_id: str, token: str, graph_base: str,
                     notify_fn=None, dry_run: bool = False) -> bool:
    """Pazartesi ilk uygun turda bir kez çalışır. posted.json değiştiyse True (çağıran save_posted yapar)."""
    try:
        if dry_run or os.environ.get("DRY_RUN", "0").strip() == "1":
            return False
        if now_tr.weekday() != 0 or not ig_user_id or not token:
            return False
        week = _week_key(now_tr)
        store = data.setdefault("insights_weekly", {})
        if week in store:
            return False
        if _cooling(data, time.time()):
            _log("hesap soğumada; sonraki tura bırakıldı")
            return False
        budget = [3]
        followers = media_count = None
        # Önce medya: geri düşme gerekirse kalan hakları o kullanır, takipçi bilgisi artan hakla alınır
        media = fetch_media(req, graph_base, ig_user_id, token, budget)
        if media is None:
            _log("medya verisi alınamadı; sonraki tura bırakıldı")
            return False
        if budget[0] > 0:
            budget[0] -= 1
            r = _get(req, f"{graph_base}/{ig_user_id}", {"fields": "followers_count,media_count", "access_token": token})
            if r is not None and getattr(r, "status_code", 0) == 200:
                try:
                    j = r.json() or {}
                    followers, media_count = j.get("followers_count"), j.get("media_count")
                except Exception:
                    pass
            elif r is not None and _err_code(r) in RATE_LIMIT_CODES:
                _log("uygulama limiti; sonraki tura bırakıldı")
                return False
        rec = summarize(media, datetime.now(timezone.utc))
        rec["followers"], rec["media_count"] = followers, media_count
        prev = [store[k] for k in sorted(store) if k < week and isinstance(store[k], dict)]
        if prev and followers is not None and prev[-1].get("followers") is not None:
            rec["followers_delta"] = int(followers) - int(prev[-1]["followers"])
        if not any(v for v in (rec["by_type"] or {}).values() if v["reach"]):
            rec["note"] = "Not: erişim/kayıt verisi alınamadı (insights desteklenmedi ya da gecikmeli); yalnız beğeni/yorum var."
        reels = rec["by_type"].get("REELS") or {}
        if reels.get("reach") and "avg_watch_sec" not in reels:
            rec["note"] = "Not: Reels izlenme süresi alınamadı (Meta ölçümü vermedi ya da karışık listede reddetti)."
        store[week] = rec
        for k in sorted(store)[:-KEEP_WEEKS]:
            store.pop(k, None)
        if notify_fn:
            try:
                notify_fn(f"{HANDLE} Haftalık Etkileşim Raporu", format_report(week, rec), level="info")
            except Exception as exc:
                _log(f"Telegram gönderilemedi: {exc}")
        return True
    except Exception as exc:
        _log(f"haftalık rapor atlandı: {exc}")
        return False


# ---------------------------------------------------------------------------
# G3: yayın kanalı hazır metni
# ---------------------------------------------------------------------------

def _norm(t: str) -> str:
    return re.sub(r"\W+", " ", (t or "").lower()).strip()


def build_channel_text(items: list, clean_fn=None, max_items: int = 5, sports: bool = False) -> str:
    """Günün paylaşılan başlıklarından 3-5 maddelik kopyalanabilir metin. Yetersizse ''."""
    seen, lines, cats = set(), [], []
    for it in reversed(items or []):
        if not isinstance(it, dict):
            continue
        t = str(it.get("title", "")).strip()
        if clean_fn:
            try:
                t = clean_fn(t)
            except Exception:
                pass
        t = re.sub(r"\s+", " ", t).strip(" -–—•")
        if len(t) < 15 or len(t) > 140 or _norm(t) in seen:
            continue
        if re.search(r"\b(inanılmaz|şok|şok edici|herkes bunu konuşuyor)\b|[!?]{2,}", t, re.I):
            continue
        seen.add(_norm(t))
        lines.append(t)
        cats.append(str(it.get("category", "")).upper())
        if len(lines) >= max_items:
            break
    if len(lines) < 3:
        return ""
    lines.reverse()
    cats.reverse()
    top = max(set(cats), key=cats.count) if cats else ""
    questions = {
        "EKONOMİ": "Sizce bu gelişmeler cebinize nasıl yansır?",
        "TEKNOLOJİ": "Bu gelişme gündelik hayatınızı değiştirir mi?",
        "DÜNYA": "Sizce bu gelişme Türkiye'yi nasıl etkiler?",
    }
    if sports:
        q = "Günün en çok konuşulan maçı sizce hangisiydi? Yorumlara yazın."
        head = "Günün spor özeti"
    else:
        q = questions.get(top, "Günün en önemli haberi sizce hangisi? Yorumlara yazın.")
        head = "Günün özeti"
    body = "\n".join(f"• {t}" for t in lines)
    return f"{head}\n\n{body}\n\n{q}\n\nKaydetmeyi unutma, yarın yine buradayız. {HANDLE}"


def maybe_send_channel_summary(data: dict, now_tr: datetime, notify_fn, clean_fn=None, sports: bool = False,
                               dry_run: bool = False) -> bool:
    """Gün sonu turunda (00-02 TSİ) önceki günün özetini Telegram'a yollar; günde bir kez. True ise posted.json değişti."""
    try:
        if dry_run or os.environ.get("DRY_RUN", "0").strip() == "1":
            return False
        if now_tr.hour not in SUMMARY_HOURS or notify_fn is None:
            return False
        k = day_key(now_tr)
        if data.get("channel_summary_sent") == k:
            return False
        items = [it for it in data.get("today_items", []) if isinstance(it, dict) and it.get("d") == k]
        if len(items) < 3:  # damgasız eski kayıtlar: son 5 kaydı kullan
            items = [it for it in data.get("today_items", []) if isinstance(it, dict) and it.get("d") in (None, k)][-8:]
        text = build_channel_text(items, clean_fn, sports=sports)
        data["channel_summary_sent"] = k
        if not text:
            _log("yayın kanalı özeti için yeterli haber yok")
            return True
        notify_fn("📣 Yayın kanalı için hazır metin", text, level="info")
        return True
    except Exception as exc:
        _log(f"yayın kanalı özeti atlandı: {exc}")
        return False
