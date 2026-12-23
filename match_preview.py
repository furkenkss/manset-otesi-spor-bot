"""Maç önü "Kim kazanır?" Story kartı (1080x1920).

Önümüzdeki 1-4 saat içinde başlayacak BÜYÜK kulüp maçını bulur, kulüp renkleriyle çizilmiş sade bir Story üretir.
Instagram Graph API Story'lerde anket çıkartmasını desteklemez; bu yüzden tahmin DM'den istenir.
Fotoğraf kullanılmaz; kulüp logoları bot.py'den verilir (logo_fn, takim_logo.py). Veri yoksa ilgili satır hiç basılmaz, uydurma yapılmaz.
Hata durumunda hiçbir şey fırlatmaz; bot normal Story akışına döner.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw

import sports_cards as sc
import takim_logo
import tr_names
import kalite

TR_TZ = timezone(timedelta(hours=3))
W, H = 1080, 1920
MIN_AHEAD_MIN = 60
MAX_AHEAD_MIN = 240
KEEP_DAYS = 3
STATE_KEY = "match_previews"

# (sport, lig kodu, etiket, yalnız Türk kulüpleri mi aranır)
LEAGUES = (
    ("soccer", "tur.1", "SÜPER LİG"),
    ("soccer", "uefa.champions", "ŞAMPİYONLAR LİGİ"),
    ("soccer", "uefa.europa", "AVRUPA LİGİ"),
    ("soccer", "uefa.europa.conf", "KONFERANS LİGİ"),
)
DOMESTIC_BIG = ("galatasaray", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas", "trabzonspor")

# bot.py'deki 2026-27 yayın eşlemesi (etiket küçük harfle)
TV_CHANNELS = {
    "süper lig": "beIN Sports", "1. lig": "beIN Sports", "premier lig": "beIN Sports",
    "ligue 1": "beIN Sports", "bsl": "beIN Sports",
    "la liga": "S Sport", "bundesliga": "S Sport", "serie a": "S Sport", "euroleague": "S Sport", "nba": "S Sport",
    "şampiyonlar ligi": "TRT / tabii", "avrupa ligi": "TRT / tabii", "konferans ligi": "TRT / tabii",
}


def tv_channel(league_label: str) -> str:
    key = (league_label or "").strip().replace("İ", "i").replace("I", "ı").lower()
    return TV_CHANNELS.get(key, "")


def _is_big(name: str, league_code: str, big_clubs: tuple) -> bool:
    n = (name or "").lower()
    pool = DOMESTIC_BIG if league_code == "tur.1" else big_clubs
    return any(b in n for b in pool)


def _form(comp: dict) -> str:
    """ESPN 'form' alanı ('WWDLW', YENİDEN ESKİYE; 22.12.2026'da maç listesiyle doğrulandı) -> eskiden yeniye 'G M B G G'. Yoksa boş."""
    raw = re.sub(r"[^WDLwdl]", "", str(comp.get("form") or "")).upper()
    if not raw:
        return ""
    tr = {"W": "G", "D": "B", "L": "M"}
    return " ".join(tr[c] for c in raw[:5][::-1])


def parse_events(payload: dict, league_code: str, label: str) -> list:
    """ESPN scoreboard JSON'unu (bot.fetch_espn_scoreboard ile aynı yapı) maç önü kayıtlarına çevirir."""
    out = []
    for ev in (payload or {}).get("events", []) or []:
        try:
            comp = (ev.get("competitions") or [{}])[0]
            cs = comp.get("competitors", [])
            if len(cs) < 2:
                continue
            home = next((c for c in cs if c.get("homeAway") == "home"), cs[0])
            away = next((c for c in cs if c.get("homeAway") == "away"), cs[1])
            state = comp.get("status", {}).get("type", {}).get("state", "pre")
            start = datetime.fromisoformat(str(ev.get("date", "")).replace("Z", "+00:00")).astimezone(TR_TZ)

            def nm(c):
                t = c.get("team", {})
                return tr_names.pick_team_name(t)

            out.append({
                "id": str(ev.get("id", "")), "state": state, "start": start,
                "home": nm(home), "away": nm(away),
                "home_color": home.get("team", {}).get("color", ""),
                "away_color": away.get("team", {}).get("color", ""),
                "home_form": _form(home), "away_form": _form(away),
                "venue": (comp.get("venue") or {}).get("fullName", ""),
                "league_code": league_code, "league": label,
            })
        except Exception:
            continue
    return out


def _fetch(sport: str, league: str, dates: str) -> dict:
    try:
        r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard",
                         params={"dates": dates}, timeout=12)
        return r.json() if r.status_code == 200 else {}
    except Exception:
        return {}


def match_key(ev: dict) -> str:
    return f"{ev['id']}|{ev['start'].strftime('%Y-%m-%d')}|{ev['home']}|{ev['away']}".lower()


def prune_state(data: dict, now_ts: float | None = None) -> dict:
    now_ts = now_ts or time.time()
    st = data.get(STATE_KEY)
    if not isinstance(st, dict):
        st = {}
    st = {k: v for k, v in st.items() if isinstance(v, (int, float)) and now_ts - v < KEEP_DAYS * 86400}
    data[STATE_KEY] = st
    return st


def pick_event(events: list, now_tr: datetime, done: dict, big_clubs: tuple) -> dict | None:
    """1-4 saat içinde başlayacak, büyük kulüplü, daha önce işlenmemiş en yakın maç."""
    best = None
    done_norm = {tr_names.norm_key(k) for k in done}
    for ev in events:
        if ev["state"] != "pre":
            continue
        mins = (ev["start"] - now_tr).total_seconds() / 60
        if not (MIN_AHEAD_MIN <= mins <= MAX_AHEAD_MIN):
            continue
        if not (_is_big(ev["home"], ev["league_code"], big_clubs) or _is_big(ev["away"], ev["league_code"], big_clubs)):
            continue
        if match_key(ev) in done or tr_names.norm_key(match_key(ev)) in done_norm:
            continue
        if best is None or ev["start"] < best["start"]:
            best = ev
    return best


def find_upcoming(now_tr: datetime, data: dict, big_clubs: tuple, fetch=_fetch) -> dict | None:
    done = prune_state(data)
    events = []
    days = {now_tr.strftime("%Y%m%d"), (now_tr + timedelta(hours=5)).strftime("%Y%m%d")}
    for sport, lg, label in LEAGUES:
        for d in sorted(days):
            events += parse_events(fetch(sport, lg, d), lg, label)
    return pick_event(events, now_tr, done, big_clubs)


def _grad_bg(c1: tuple, c2: tuple) -> Image.Image:
    img = Image.new("RGB", (W, H), sc.BG_TOP)
    px = img.load()
    for y in range(H):
        t = y / H
        base = tuple(int(sc.BG_TOP[i] * (1 - t) + sc.BG_BOTTOM[i] * t) for i in range(3))
        for x in range(0, W):
            u = x / W
            # sol üst köşe ev sahibi, sağ alt köşe deplasman renginde yumuşak ışıma
            a = max(0.0, 1 - (u * 1.1 + t * 0.55)) ** 2 * 0.55
            b = max(0.0, (u * 1.1 + t * 0.55) - 0.75) ** 1.3 * 0.55
            px[x, y] = tuple(min(255, int(base[i] * (1 - a - b) + c1[i] * a + c2[i] * b)) for i in range(3))
    return img


def build_preview_story(ev: dict, out_path: Path, date_str: str, pos: dict | None = None,
                        color_fn=None, logo_fn=None) -> Path:
    """pos: {'home': 'N. sıra' ya da None, 'away': ...}. Verisi olmayan satır çizilmez."""
    pos = pos or {}
    c1 = (color_fn(ev["home"]) if color_fn else None) or sc._hex_to_rgb(ev.get("home_color"), (30, 58, 138))
    c2 = (color_fn(ev["away"]) if color_fn else None) or sc._hex_to_rgb(ev.get("away_color"), (127, 29, 29))
    img = _grad_bg(tuple(c1), tuple(c2))
    d = ImageDraw.Draw(img)
    accent = sc.GOLD
    d.rectangle([(0, 0), (W, 10)], fill=accent)

    # Güvenli alan: üst ~250 px ve alt ~300 px arayüze ayrılır
    badge = "MAÇ ÖNÜ"
    fb = sc._font(30, True)
    bw = int(d.textlength(badge, font=fb)) + 70
    d.rounded_rectangle([(W // 2 - bw // 2, 260), (W // 2 + bw // 2, 318)], radius=29, fill=accent)
    d.text((W // 2, 289), badge, font=fb, fill=(20, 20, 20), anchor="mm")
    d.text((W // 2, 360), f"{ev['league']} • {date_str}", font=sc._font(30), fill=sc.MUTED, anchor="mm")

    logos = (logo_fn(ev["home"]), logo_fn(ev["away"])) if logo_fn else (None, None)
    has_logo = all(lg is not None for lg in logos)
    tx = W // 2 + (100 if has_logo else 10)   # logo solda, yazılar kalan alana ortalanır

    def team_block(y: int, name: str, form: str, rank: str, color: tuple, logo=None):
        d.rounded_rectangle([(70, y), (W - 70, y + 250)], radius=30, fill=(14, 20, 36))
        d.rounded_rectangle([(70, y), (88, y + 250)], radius=9, fill=tuple(color))
        txt, f = sc._fit(d, name.replace("i", "İ").replace("ı", "I").upper(), 78, W - (450 if has_logo else 260))
        has_extra = bool(form or rank)
        if has_logo:
            takim_logo.paste(img, logo, 210, y + 125, 180)
        d.text((tx, y + (92 if has_extra else 125)), txt, font=f, fill=sc.WHITE, anchor="mm")
        if rank:
            d.text((tx, y + 160), rank, font=sc._font(30, True), fill=sc.MUTED, anchor="mm")
        if form:
            letters = form.split()
            x0 = tx - (len(letters) * 64) // 2 + 32
            fy = y + (205 if rank else 175)
            for i, ch in enumerate(letters):
                col = {"G": sc.GREEN, "B": sc.GOLD, "M": sc.RED}.get(ch, sc.DIM)
                cx = x0 + i * 64
                d.ellipse([(cx - 25, fy - 25), (cx + 25, fy + 25)], fill=col)
                d.text((cx, fy), ch, font=sc._font(26, True), fill=(10, 10, 10), anchor="mm")

    team_block(430, ev["home"], ev.get("home_form", ""), pos.get("home", ""), c1, logos[0])
    d.text((W // 2, 735), "VS", font=sc._font(56, True), fill=accent, anchor="mm")
    team_block(800, ev["away"], ev.get("away_form", ""), pos.get("away", ""), c2, logos[1])

    # Maç bilgileri
    rows = [("BAŞLANGIÇ", f"{ev['start'].strftime('%H:%M')} TSİ")]
    if ev.get("venue"):
        rows.append(("STAT", ev["venue"]))
    ch = tv_channel(ev["league"])
    if ch:
        rows.append(("YAYIN", ch))
    y = 1110
    for k, v in rows:
        d.text((110, y), k, font=sc._font(26, True), fill=sc.MUTED, anchor="lm")
        vt, vf = sc._fit(d, v, 36, W - 400)
        d.text((W - 110, y), vt, font=vf, fill=sc.WHITE, anchor="rm")
        d.line([(110, y + 36), (W - 110, y + 36)], fill=sc.LINE, width=2)
        y += 80

    # Çağrı
    cy = 1400
    d.rounded_rectangle([(70, cy), (W - 70, cy + 190)], radius=30, fill=accent)
    d.text((W // 2, cy + 62), "KİM KAZANIR?", font=sc._font(66, True), fill=(20, 20, 20), anchor="mm")
    d.text((W // 2, cy + 134), "Tahminini DM'den yaz: 1 • X • 2", font=sc._font(34, True), fill=(30, 30, 30), anchor="mm")

    d.text((W // 2, 1660), sc.HANDLE, font=sc._font(30, True), fill=sc.WHITE, anchor="mm")
    img.save(out_path, format="JPEG", **kalite.JPEG)
    return out_path


def _norm(s: str) -> str:
    return re.sub(r"\W+", "", (s or "").lower())


def rank_text(ev: dict, standings: list) -> dict:
    """Yalnız Süper Lig maçında ve puan durumunda takım bulunursa '3. SIRA' yazar."""
    if ev["league_code"] != "tur.1" or not standings:
        return {}
    out = {}
    for side in ("home", "away"):
        n = _norm(ev[side])
        for r in standings:
            t = _norm(r.get("team", ""))
            if t and (t == n or t in n or n in t):
                out[side] = f"{r['pos']}. SIRA • {r['pts']} PUAN"
                break
    return out


def try_publish(now_tr: datetime, data: dict, date_str: str, out_path: Path, *, big_clubs: tuple,
                upload, publish, standings_fn=None, color_fn=None, fetch=_fetch, logo_fn=None) -> bool:
    """Uygun maç varsa maç önü Story'sini yayınlar; yayınlanırsa True. Her hata False (normal Story'ye dönülür)."""
    try:
        ev = find_upcoming(now_tr, data, big_clubs, fetch=fetch)
        if not ev:
            return False
        pos = {}
        if standings_fn and ev["league_code"] == "tur.1":
            try:
                pos = rank_text(ev, standings_fn(None))
            except Exception:
                pos = {}
        build_preview_story(ev, out_path, date_str, pos, color_fn, logo_fn)
        url = upload(out_path)
        if not url or not publish(url):
            return False
        data.setdefault(STATE_KEY, {})[match_key(ev)] = time.time()
        return True
    except Exception as exc:
        print(f"Maç önü Story atlandı: {exc}")
        return False
