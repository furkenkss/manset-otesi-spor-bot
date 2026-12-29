""""İlk 11'ini sen kur" Reels'i: dört büyüklerin maçından önce kadro, izleyici 11'ini yazar (furkan 30.12.2026).

Kadro ESPN'den: yalnız bu sezon forma giymiş, forma numaralı oyuncular. Kadro eksik okunursa video çıkmaz.
Sakat/cezalı bilgisi güvenilir olmadığı için "muhtemel 11" iddiası yoktur.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import requests

import tr_names

STATE_KEY = "ilk11"
HOURS = range(11, 19)
GAP_DAYS = 2
MAX_TRIES = 2
PER_SCENE = 5
BIG4 = {"Galatasaray": 432, "Fenerbahçe": 436, "Beşiktaş": 1895, "Trabzonspor": 997}
ROSTER_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/tur.1/teams/{}/roster"
GROUPS = (("G", "KALECİLER", 1), ("D", "DEFANS", 4), ("M", "ORTA SAHA", 3), ("F", "FORVET", 1))
CAPTION_LABELS = {"G": "Kaleciler", "D": "Defans", "M": "Orta saha", "F": "Forvet"}
MIN_SQUAD = 14
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    if now_tr.hour not in HOURS or (st.get("tries") or {}).get(now_tr.strftime("%Y-%m-%d"), 0) >= MAX_TRIES:
        return False
    last = st.get("last")
    return not last or (now_tr.date() - datetime.strptime(last, "%Y-%m-%d").date()).days >= GAP_DAYS


def note_try(data: dict, now_tr: datetime) -> None:
    st = data.setdefault(STATE_KEY, {})
    day = now_tr.strftime("%Y-%m-%d")
    st["tries"] = {day: (st.get("tries") or {}).get(day, 0) + 1}


def mark_done(data: dict, now_tr: datetime, match: dict) -> None:
    st = data.setdefault(STATE_KEY, {})
    st["last"] = now_tr.strftime("%Y-%m-%d")
    st["done"] = ((st.get("done") or []) + [match["key"]])[-30:]


def next_match(data: dict, now_tr: datetime, fetch_fixtures, ahead_hours: int = 36) -> dict | None:
    """Önümüzdeki 3-36 saat içinde başlayacak, daha önce yapılmamış ilk dört büyük maçı."""
    done = set((data.get(STATE_KEY) or {}).get("done") or [])
    found = []
    for i in range(ahead_hours // 24 + 2):
        for ev in fetch_fixtures((now_tr + timedelta(days=i)).strftime("%Y-%m-%d")) or []:
            team = next((t for t in BIG4 if t in (ev.get("home"), ev.get("away"))), None)
            if not team or ev.get("state") != "pre" or ev.get("substate"):
                continue
            start = datetime.strptime(f"{ev['tr_date']} {ev['tr_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=now_tr.tzinfo)
            key = f"{ev['tr_date']}|{ev['home']}|{ev['away']}"
            if timedelta(hours=3) <= start - now_tr <= timedelta(hours=ahead_hours) and key not in done:
                found.append({"key": key, "team": team, "home": ev["home"], "away": ev["away"], "start": start})
    return min(found, key=lambda m: m["start"]) if found else None


def squad(team: str, get=requests.get) -> dict | None:
    """{mevki: [(ad, numara)]}. Okunamaz ya da eksikse None."""
    try:
        r = get(ROSTER_URL.format(BIG4[team]), timeout=10)
        athletes = r.json().get("athletes", []) if r.status_code == 200 else []
    except Exception as exc:  # noqa: BLE001
        print(f"[İLK 11] Kadro okunamadı: {str(exc)[:80]}")
        return None
    out = {g: [] for g, _l, _m in GROUPS}
    for a in athletes:
        pos = (a.get("position") or {}).get("abbreviation")
        stats = {s.get("name"): s.get("value") for c in ((a.get("statistics") or {}).get("splits") or {}).get("categories", [])
                 for s in c.get("stats", [])}
        if pos not in out or not str(a.get("jersey") or "").isdigit() or not stats.get("appearances") or a.get("injuries"):
            continue
        out[pos].append((tr_names.fix_player_name(a.get("displayName") or a.get("fullName") or ""), int(a["jersey"])))
    if any(len(out[g]) < least for g, _l, least in GROUPS) or sum(map(len, out.values())) < MIN_SQUAD:
        return None
    return {g: sorted(v, key=lambda p: p[1]) for g, v in out.items()}


def content(match: dict, players: dict, logo=None) -> dict:
    start = match["start"]
    when = f"{start.day} {MONTHS[start.month - 1]}, {start:%H.%M}"
    fixture = f"{match['home']} - {match['away']}"
    scenes = [{"kicker": "İLK 11'İNİ SEN KUR", "big": "SEN KUR", "head": fixture, "rows": [("Maç", when)], "logo": logo}]
    lines = []
    for group, label, _least in GROUPS:
        people = players[group]
        pages = [people[i:i + PER_SCENE] for i in range(0, len(people), PER_SCENE)]
        for i, page in enumerate(pages):
            scenes.append({"kicker": match["team"].replace("i", "İ").upper(), "big": label,
                           "head": "Forma numarasını aklında tut" + (f" ({i + 1}/{len(pages)})" if len(pages) > 1 else ""),
                           "rows": [(name, str(no)) for name, no in page], "logo": logo})
        lines.append(f"{CAPTION_LABELS[group]}: " + ", ".join(f"{no} {name}" for name, no in people))
    scenes.append({"kicker": "SIRA SENDE", "big": "11", "head": "Senin 11'in ne? Numaralarla yaz", "rows": [], "logo": logo})
    caption = (f"İlk 11'ini sen kur: {fixture} ({when})\n\nSen teknik direktör olsan kimi oynatırdın? Numaralarla 11'ini yaz.\n\n"
               + "\n".join(lines) + "\n\nListede bu sezon forma giyen oyuncular var; sakat ve cezalılar ayrıca açıklanır.\n\n"
               f"@mansetotesispor\n#{match['team'].lower().replace('ş', 's').replace('ç', 'c')} #ilk11 #futbol")
    return {"scenes": scenes, "caption": caption, "outro": "Maç sonucu da burada olacak"}
