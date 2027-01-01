""""Yarın ne var?" Reels'i, spor sayfası (kullanıcı isteği 24.12.2026). Akşam bir Reels turunun yerine geçer.

Yarının maçları Maçkolik programından, saat ve kanalla. Dört büyüklerden maç yoksa ve 3'ten az maç varsa video çıkmaz.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

STATE_KEY = "yarin"
HOURS = (20, 21, 22, 23)
MIN_MATCHES = 3
PER_SCENE, MAX_SCENES = 6, 2
MAX_TRIES = 2
BIG4 = ("galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor")
ORDER = ("Süper Lig", "TFF Süper Kupa", "Türkiye Kupası", "Şamp. Ligi", "Avrupa Ligi", "Konf. Ligi", "PL", "La Liga",
         "Serie A", "Bundesliga", "Ligue 1", "1. Lig")
SKIP = ("postponed", "cancelled", "canceled", "abandoned")
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def due(data: dict, now_tr: datetime) -> bool:
    # 1.01.2027: ilk 3 sn'de geçen %88-91, en çok 120 izlenme; sıra habere kalır
    if os.environ.get("YARIN_REELS") != "1":
        return False
    st = data.get(STATE_KEY) or {}
    day = now_tr.strftime("%Y-%m-%d")
    return now_tr.hour in HOURS and st.get("last") != day and int((st.get("tries") or {}).get(day, 0)) < MAX_TRIES


def note_try(data: dict, now_tr: datetime) -> None:
    st = data.setdefault(STATE_KEY, {})
    day = now_tr.strftime("%Y-%m-%d")
    st["tries"] = {day: int((st.get("tries") or {}).get(day, 0)) + 1}


def mark_done(data: dict, now_tr: datetime) -> None:
    data.setdefault(STATE_KEY, {})["last"] = now_tr.strftime("%Y-%m-%d")


def tomorrow(now_tr: datetime) -> str:
    return (now_tr + timedelta(days=1)).strftime("%Y-%m-%d")


def _big(ev: dict) -> bool:
    return any(c in f"{ev['home']} {ev['away']}".replace("I", "ı").replace("İ", "i").lower() for c in BIG4)


def pick(events: list, day: str) -> list:
    """Yarının oynanacak maçları: önce dört büyükler, sonra lig önem sırası; seçilenler saat sırasında."""
    live = [e for e in events or [] if e.get("tr_date") == day and e.get("label") in ORDER
            and e.get("substate") not in SKIP and e.get("state") not in ("post", "postponed", "cancelled")]
    if len(live) < MIN_MATCHES and not any(_big(e) for e in live):
        return []
    live.sort(key=lambda e: (not _big(e), ORDER.index(e["label"]), e["tr_time"]))
    return sorted(live[:PER_SCENE * MAX_SCENES], key=lambda e: (e["tr_time"], ORDER.index(e["label"])))


def content(now_tr: datetime, events: list, channel_fn, crest_fn) -> dict | None:
    """channel_fn(maç) -> kanal adı ya da ''; crest_fn(ev_sahibi, deplasman) -> (disk, disk) ya da None."""
    matches = pick(events, tomorrow(now_tr))
    if not matches:
        return None
    day = now_tr + timedelta(days=1)
    date_s = f"{day.day} {MONTHS[day.month - 1]}"
    rows, lines = [], []
    for m in matches:
        ch = channel_fn(m)
        rows.append((m["tr_time"] + (f"\n{ch}" if ch else ""), f"{m['home']} - {m['away']}", crest_fn(m["home"], m["away"])))
        lines.append(f"• {m['tr_time']} {m['home']} - {m['away']} ({m['label']}{', ' + ch if ch else ''})")
    n = -(-len(rows) // PER_SCENE)  # sayfa sayısı; maçlar sayfalara dengeli bölünür (7 maç: 4 + 3)
    size = -(-len(rows) // n)
    pages = [rows[i:i + size] for i in range(0, len(rows), size)]
    scenes = []
    for i, page in enumerate(pages):
        scenes.append({"kicker": "YARIN NE VAR?", "big": date_s.replace("i", "İ").upper(),
                       "head": f"{DAYS[day.weekday()]}: {len(matches)} maç" + (f" ({i + 1}/{len(pages)})" if len(pages) > 1 else ""),
                       "rows": page})
    caption = (f"Yarın ne var? {date_s} {DAYS[day.weekday()]} maç programı\n\n" + "\n".join(lines) +
               "\n\nSaatler TSİ.\n\n@mansetotesispor\n#yarın #maçprogramı #futbol")
    return {"scenes": scenes, "caption": caption, "outro": "Yarının maçları her akşam burada"}
