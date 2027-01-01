"""Detaylı "MAÇ GÜNÜ" kartı: saat/stat, sezon puan grafiği, son 5 maç formu, karşılaştırma ve aralarındaki son maçlar.

Kaynak: ESPN'in ücretsiz, anahtarsız JSON uçları (takım maç listesi + puan durumu). Tüm sayılar tek yarışmadan (maçın
oynandığı lig/kupa) hesaplanır; ESPN'de olmayan yarışmalar (Türkiye Kupası) formu yanıltmasın diye başlıklarda "ligde" yazar.
Veri yoksa ilgili bölüm hiç çizilmez, uydurma yapılmaz; form ve puan durumu birlikte yoksa bot.py eski sade karta döner.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import kart_anim
import sports_cards as sc
import tr_names
from contrast import readable_on_dark, text_on
import kalite

TR_TZ = timezone(timedelta(hours=3))
API = "https://site.api.espn.com/apis"
W = 1080
X0, X1 = 64, W - 64
H2H_SEASONS = 3   # bu sezon + önceki 3 sezon taranır
AMBER = (250, 204, 21)
DRAW_GREY = (100, 116, 139)

# Takım çizgi/şerit renkleri: (ana, ikinci). Koyu zeminde okunur tonlar; iki takım benzerse deplasman ikinci rengi alır.
TEAM_COLORS = {
    "galatasaray": ((253, 185, 19), (220, 38, 38)), "fenerbahce": ((250, 204, 21), (59, 130, 246)),
    "besiktas": ((226, 232, 240), (148, 163, 184)), "trabzonspor": ((56, 189, 248), (236, 72, 112)),
    "basaksehir": ((249, 115, 22), (59, 130, 246)), "kocaelispor": ((34, 197, 94), (226, 232, 240)),
    "samsunspor": ((239, 68, 68), (226, 232, 240)), "goztepe": ((250, 204, 21), (239, 68, 68)),
    "kasimpasa": ((59, 130, 246), (226, 232, 240)), "rizespor": ((34, 197, 94), (56, 189, 248)),
    "genclerbirligi": ((239, 68, 68), (226, 232, 240)), "konyaspor": ((34, 197, 94), (226, 232, 240)),
    "corum": ((239, 68, 68), (226, 232, 240)), "erzurum": ((59, 130, 246), (226, 232, 240)),
    "alanyaspor": ((249, 115, 22), (34, 197, 94)), "gaziantep": ((239, 68, 68), (226, 232, 240)),
    "eyupspor": ((167, 139, 250), (250, 204, 21)), "amed": ((34, 197, 94), (239, 68, 68)),
}
# İlk 3 harfi yanıltan adlar için kısaltma
SHORT_CODES = {"rizespor": "RİZ", "karagumruk": "KGM", "erokspor": "ERK", "keciorengucu": "KEÇ", "demirspor": "ADS"}
CLUB_PREFIXES = {"FC", "FK", "SC", "SK", "AC", "AS", "CF", "CD", "RC", "KAA", "NK", "HNK", "GNK", "SS", "SL", "1"}
# ESPN stat adlarındaki ASCII/yabancı yazımlar
VENUE_FIXES = (("Estadio Caykur Didi", "Çaykur Didi Stadyumu"), ("Erzurum Kazim Karabekir", "Kazım Karabekir Stadyumu"),
               ("Yildiz Entegre", "Yıldız Entegre"), ("Kirbiyik", "Kırbıyık"), ("Kadioglu", "Kadıoğlu"), ("Sehir", "Şehir"),
               ("Stadium", "Stadyumu"))


# ------------------------------------------------------------------ veri
def _get(url: str, params: dict | None = None):
    r = requests.get(url, params=params or {}, timeout=12)
    return r.json() if r.status_code == 200 else {}


def team_name(raw: str) -> str:
    name = tr_names.fix_team_name((raw or "").strip())
    return "Erzurumspor" if tr_names.norm_key(name) in ("erzurumbb", "erzurumsporbb", "bberzurumspor") else name


def venue_name(raw: str) -> str:
    out = (raw or "").strip()
    for src, dst in VENUE_FIXES:
        out = out.replace(src, dst)
    return re.sub(r"\bStadi$", "Stadı", out)


def team_code(name: str) -> str:
    key = tr_names.norm_key(name)
    for k, v in SHORT_CODES.items():
        if k in key:
            return v
    words = [w for w in name.split() if w.strip(".").upper().replace(".", "") not in CLUB_PREFIXES] or name.split()
    return tr_names.tr_upper("".join(words))[:3]


def parse_schedule(payload: dict, team_id: str, before_ts: float) -> list:
    """Takımın before_ts'ten önce TAMAMLANMIŞ maçları (eskiden yeniye). Ertelenen/iptal maç 'completed' olmadığı için girmez."""
    out = []
    for ev in (payload or {}).get("events", []) or []:
        try:
            comp = ev["competitions"][0]
            if not ((comp.get("status") or {}).get("type") or {}).get("completed"):
                continue
            ts = datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).timestamp()
            if ts >= before_ts:
                continue
            sides = {c["homeAway"]: c for c in comp["competitors"]}
            home_side = str(sides["home"]["team"]["id"]) == str(team_id)
            me, opp = (sides["home"], sides["away"]) if home_side else (sides["away"], sides["home"])
            if str(me["team"]["id"]) != str(team_id):
                continue
            gf, ga = int(float(me["score"]["value"])), int(float(opp["score"]["value"]))
            out.append({"ts": ts, "home": home_side, "gf": gf, "ga": ga, "opp_id": str(opp["team"]["id"]),
                        "opp": team_name(opp["team"].get("displayName", "")),
                        "opp_logo": ((opp["team"].get("logos") or [{}])[0] or {}).get("href", "") or opp["team"].get("logo", ""),
                        "res": "G" if gf > ga else ("M" if gf < ga else "B")})
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda m: m["ts"])


def parse_table(payload: dict) -> dict:
    """takım id -> {pos, pts, played, gf, ga}. Birden çok grup varsa sıra yanıltıcı olur: boş döner."""
    children = (payload or {}).get("children") or []
    if len(children) != 1:
        return {}
    out = {}
    for ent in (children[0].get("standings") or {}).get("entries", []) or []:
        st = {s.get("name"): s.get("value", s.get("displayValue")) for s in ent.get("stats", []) or []}
        try:
            out[str(ent["team"]["id"])] = {"pos": int(float(st["rank"])), "pts": int(float(st["points"])),
                                           "played": int(float(st["gamesPlayed"])), "gf": int(float(st["pointsFor"])),
                                           "ga": int(float(st["pointsAgainst"]))}
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _side(matches: list, row: dict | None, is_home: bool) -> dict:
    pts, total = [], 0
    for m in matches:
        total += {"G": 3, "B": 1, "M": 0}[m["res"]]
        pts.append(total)
    venue = [m for m in matches if m["home"] == is_home]
    # Grafik ancak puan durumuyla birebir tutuyorsa çizilir (puan silme, eksik maç, gecikmiş tablo)
    chart_ok = bool(row and pts and row["played"] == len(pts) and row["pts"] == total)
    return {"form": matches[-5:], "points": pts if chart_ok else [], "row": row if row and row["played"] else None,
            "venue": tuple(sum(m["res"] == r for m in venue) for r in "GBM") if venue else None}


def fetch_stats(ev: dict, league: str, get=_get) -> dict:
    """Maçın istatistikleri. Hiçbir şey fırlatmaz; yeterli veri yoksa {}."""
    try:
        hid, aid = str(ev.get("home_id") or ""), str(ev.get("away_id") or "")
        before = float(ev.get("start_ts") or 0)
        if not (hid and aid and before):
            return {}

        def sched(tid, season=None):
            try:
                return parse_schedule(get(f"{API}/site/v2/sports/soccer/{league}/teams/{tid}/schedule",
                                          {"season": season} if season else None), tid, before)
            except Exception as exc:
                print(f"Maç günü kartı: maç listesi alınamadı ({tid}, {season or 'güncel'}): {exc}")
                return []

        home, away = sched(hid), sched(aid)
        try:
            table = parse_table(get(f"{API}/v2/sports/soccer/{league}/standings"))
        except Exception as exc:
            print(f"Maç günü kartı: puan durumu alınamadı: {exc}")
            table = {}
        dt = datetime.fromtimestamp(before, TR_TZ)
        season = dt.year if dt.month >= 7 else dt.year - 1
        h2h = [m for m in home if m["opp_id"] == aid]
        for back in range(1, H2H_SEASONS + 1):
            if len(h2h) >= 5:
                break
            h2h = [m for m in sched(hid, season - back) if m["opp_id"] == aid] + h2h
        uniq = {m["ts"]: m for m in h2h}
        out = {"home": _side(home, table.get(hid), True), "away": _side(away, table.get(aid), False),
               "h2h": [uniq[t] for t in sorted(uniq)][-5:], "domestic": not league.startswith("uefa.")}
        both_form = out["home"]["form"] and out["away"]["form"]
        both_rows = out["home"]["row"] and out["away"]["row"]
        return out if (both_form or both_rows) else {}
    except Exception as exc:
        print(f"Maç günü kartı istatistikleri atlandı: {exc}")
        return {}


def _avg(goals: int, played: int) -> str:
    return f"{goals / played:.1f}".replace(".", ",")


def compare_rows(stats: dict, with_points: bool = True) -> list:
    """with_points=False: puan grafiği çizildiğinde PUAN satırı atlanır (grafiğin ucunda zaten yazıyor).
    [(etiket, ev metni, dep metni, ev sayı, dep sayı, küçük olan mı iyi)]"""
    h, a, rows = stats["home"], stats["away"], []
    hr, ar = h["row"], a["row"]
    if hr and ar:
        rows.append(("SIRALAMA", f"{hr['pos']}.", f"{ar['pos']}.", hr["pos"], ar["pos"], True))
        if with_points:
            rows.append(("PUAN", str(hr["pts"]), str(ar["pts"]), hr["pts"], ar["pts"], False))
        rows.append(("MAÇ BAŞI GOL", _avg(hr["gf"], hr["played"]), _avg(ar["gf"], ar["played"]),
                     hr["gf"] / hr["played"], ar["gf"] / ar["played"], False))
        rows.append(("MAÇ BAŞI YENEN GOL", _avg(hr["ga"], hr["played"]), _avg(ar["ga"], ar["played"]),
                     hr["ga"] / hr["played"], ar["ga"] / ar["played"], True))
    if h["venue"] and a["venue"]:
        def ppg(v):
            return (3 * v[0] + v[1]) / sum(v)
        rows.append(("İÇ SAHA / DEPLASMAN", "{}G {}B {}M".format(*h["venue"]), "{}G {}B {}M".format(*a["venue"]),
                     ppg(h["venue"]), ppg(a["venue"]), False))
    return rows


def h2h_summary(stats: dict) -> tuple:
    """(ev sahibi galibiyeti, beraberlik, deplasman galibiyeti)"""
    r = [m["res"] for m in stats.get("h2h") or []]
    return r.count("G"), r.count("B"), r.count("M")


def caption_lines(stats: dict, home: str, away: str) -> str:
    """Açıklamaya eklenecek istatistik satırları (veri yoksa boş)."""
    if not stats:
        return ""
    home, away = team_name(home), team_name(away)
    scope = "lig" if stats["domestic"] else "turnuva"
    out, h, a = [], stats["home"], stats["away"]
    if h["row"] and a["row"]:
        out.append(f"• Sıralama: {home} {h['row']['pos']}. ({h['row']['pts']} puan), {away} {a['row']['pos']}. ({a['row']['pts']} puan)")
    if h["form"] and a["form"]:
        out.append(("• Ligde" if stats["domestic"] else "• Turnuvada") + " son maçlar (en yenisi sonda): " + ", ".join(
            f"{n} {'-'.join(m['res'] for m in s['form'])}" for n, s in ((home, h), (away, a))))
    if stats["h2h"]:
        g, b, m = h2h_summary(stats)
        out.append(f"• Aralarındaki son {len(stats['h2h'])} {scope} maçı: {home} {g} galibiyet, {b} beraberlik, {away} {m} galibiyet")
    return "\n".join(out)


# ------------------------------------------------------------------ çizim
def _scope(stats) -> str:
    return "LİGDE" if stats["domestic"] else "TURNUVADA"


def _has_chart(stats) -> bool:
    return len(stats["home"]["points"]) >= 3 and len(stats["away"]["points"]) >= 3


def _far(c1, c2) -> bool:
    return sum((x - y) ** 2 for x, y in zip(c1, c2)) ** 0.5 >= 110


def pick_colors(home: str, away: str, home_hex: str = "", away_hex: str = "") -> tuple:
    def options(name, hx, default):
        key = tr_names.norm_key(name)
        for k, v in TEAM_COLORS.items():
            if k in key:
                return list(v)
        c = sc._hex_to_rgb(hx, default)
        return [readable_on_dark(default if c == (148, 163, 184) else c, min_ratio=4.0)]
    hc = options(home, home_hex, (56, 189, 248))[0]
    for c in options(away, away_hex, (249, 115, 22)) + [(226, 232, 240), (56, 189, 248)]:
        if _far(hc, c):
            return hc, c
    return hc, (226, 232, 240)


def _background(H: int, c1: tuple, c2: tuple) -> Image.Image:
    top, bot = (7, 11, 22), (15, 23, 42)
    img = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / H
        img.putpixel((0, y), tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)))
    img = img.resize((W, H))
    # Köşelerde takım renginde yumuşak ışıma (küçük boyda bulanıklaştırılıp büyütülür)
    q = Image.new("RGB", (W // 8, H // 8), (0, 0, 0))
    d = ImageDraw.Draw(q)
    for cx, col in ((8, c1), (W // 8 - 8, c2)):
        d.ellipse([cx - 58, -34, cx + 58, 44], fill=tuple(int(v * 0.36) for v in col))
    return ImageChops.add(img, q.filter(ImageFilter.GaussianBlur(20)).resize((W, H), Image.BICUBIC))


def _crest(img, logo, cx: float, cy: float, size: float, fallback: str, font_size: int, color=None) -> None:
    """Küçük kulüp logosu: açık renk daire üstünde (koyu logolar lacivert zeminde kaybolmasın). Logo yoksa kısaltma yazar."""
    if logo is None:
        ImageDraw.Draw(img).text((cx, cy), fallback, font=sc._font(font_size, True), fill=color or sc.MUTED, anchor="mm")
        return
    S, n = 4, int(size)
    disc = Image.new("L", (n * S, n * S), 0)
    ImageDraw.Draw(disc).ellipse([0, 0, n * S - 1, n * S - 1], fill=255)
    x, y = int(cx - n / 2), int(cy - n / 2)
    img.paste((241, 245, 249), (x, y), disc.resize((n, n), Image.LANCZOS))
    lg = logo.convert("RGBA")
    box = lg.getbbox()
    lg = lg.crop(box) if box else lg
    # Logonun köşegeni daireye sığsın (kare logoların köşesi taşmasın)
    f = n * 0.94 / (lg.width ** 2 + lg.height ** 2) ** 0.5
    lg = lg.resize((max(1, int(lg.width * f)), max(1, int(lg.height * f))), Image.LANCZOS)
    img.paste(lg, (int(cx - lg.width / 2), int(cy - lg.height / 2)), lg)


def _panel(img, y: float, h: float, title: str, k: float, right: str = "") -> ImageDraw.ImageDraw:
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([X0, y, X1, y + h], radius=22, fill=(17, 26, 46), outline=(38, 51, 78), width=2)
    d.text((X0 + 26, y + 30 * k), title, font=sc._font(int(24 * k), True), fill=(203, 213, 225), anchor="lm")
    if right:
        d.text((X1 - 26, y + 30 * k), right, font=sc._font(int(22 * k)), fill=sc.MUTED, anchor="rm")
    return d


def _draw_chart(img, y, h, k, stats, names, cols, crests):
    hp, ap = stats["home"]["points"], stats["away"]["points"]
    _panel(img, y, h, "SEZON PUAN GRAFİĞİ", k, "Maç maç toplanan puan")
    n = max(len(hp), len(ap))
    top = max(max(hp), max(ap), 1)
    step = next(s for s in (1, 2, 5, 10, 15, 20, 30, 50) if top / s <= 4)
    ymax = max(top * 1.06, step)
    px0, px1, py0, py1 = X0 + 84, X1 - 120, y + 68 * k, y + h - 48 * k
    d = ImageDraw.Draw(img)
    f = sc._font(int(21 * k))

    def pt(i, v):
        return px0 + (px1 - px0) * i / n, py1 - (py1 - py0) * v / ymax
    for v in range(0, int(ymax) + 1, step):
        gy = pt(0, v)[1]
        d.line([px0, gy, px1, gy], fill=(38, 51, 78), width=2)
        d.text((px0 - 16, gy), str(v), font=f, fill=sc.MUTED, anchor="rm")
    xs = sorted({1, n} | ({(n + 1) // 2} if n >= 6 else set()))
    for i in xs:
        d.text((pt(i, 0)[0], py1 + 24 * k), f"{i}. maç", font=f, fill=sc.MUTED, anchor="mm")
    S = 3
    grad = Image.linear_gradient("L").transpose(Image.FLIP_TOP_BOTTOM).resize((W, int(py1 - py0) + 1)).point(lambda v: v * 70 // 255)
    gmask = Image.new("L", img.size, 0)
    gmask.paste(grad, (0, int(py0)))
    ends = []
    for pts, col in ((ap, cols[1]), (hp, cols[0])):
        xy = [pt(0, 0)] + [pt(i, v) for i, v in enumerate(pts, 1)]
        area = Image.new("L", img.size, 0)
        ImageDraw.Draw(area).polygon(xy + [(xy[-1][0], py1), (px0, py1)], fill=255)
        img.paste(col, (0, 0), ImageChops.multiply(area, gmask))
        box = (X0, int(y), X1, int(y + h))
        big = Image.new("L", ((box[2] - box[0]) * S, (box[3] - box[1]) * S), 0)
        bd = ImageDraw.Draw(big)
        s_xy = [((a - box[0]) * S, (b - box[1]) * S) for a, b in xy]
        bd.line(s_xy, fill=255, width=int(6 * k * S), joint="curve")
        ex, ey = s_xy[-1]
        r = 11 * k * S
        bd.ellipse([ex - r, ey - r, ex + r, ey + r], fill=255)
        mask = big.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
        img.paste(col, box, mask)
        ends.append([xy[-1][0], xy[-1][1], pts[-1], col])
    d = ImageDraw.Draw(img)
    # Uç değerler üst üste binmesin
    ends.sort(key=lambda e: e[1])
    gap = 38 * k
    ly = [ends[0][1], ends[1][1]]
    if ly[1] - ly[0] < gap:
        mid = sum(ly) / 2
        ly = [mid - gap / 2, mid + gap / 2]
    for (ex, _ey, v, col), yy in zip(ends, ly):
        d.text((px1 + 26, yy), str(v), font=sc._font(int(34 * k), True), fill=col, anchor="lm")


def _draw_form(img, y, h, k, stats, names, cols, crests):
    forms = (stats["home"]["form"], stats["away"]["form"])
    n = max(len(f) for f in forms)
    d = _panel(img, y, h, f"{_scope(stats)} SON {n} MAÇ" if n > 1 else f"{_scope(stats)} SON MAÇ", k, "En yeni maç sağda")
    colw = (X1 - X0 - 52 - 40) / 2
    for si, form in enumerate(forms):
        x = X0 + 26 + si * (colw + 40)
        cell = (colw - 4 * 10) / 5
        for i, m in enumerate(form):
            cx = x + i * (cell + 10)
            bg = {"G": sc.GREEN, "B": DRAW_GREY, "M": sc.RED}[m["res"]]
            by = y + 60 * k
            bh = 50 * k
            d.rounded_rectangle([cx, by, cx + cell, by + bh], radius=12, fill=bg)
            d.text((cx + cell / 2, by + bh / 2), m["res"], font=sc._font(int(30 * k), True), fill=text_on(bg), anchor="mm")
            d.text((cx + cell / 2, by + bh + 22 * k), f"{m['gf']}-{m['ga']}", font=sc._font(int(26 * k), True), fill=sc.WHITE, anchor="mm")
            _crest(img, crests(m.get("opp_logo", "")), cx + cell / 2, by + bh + 66 * k, 52 * k, team_code(m["opp"]), int(21 * k))
        d.rounded_rectangle([x, y + h - 14 * k, x + colw, y + h - 14 * k + 5], radius=2, fill=cols[si])


def _draw_compare(img, y, h, k, stats, names, cols, crests):
    rows = compare_rows(stats, not _has_chart(stats))
    d = _panel(img, y, h, "KARŞILAŞTIRMA", k)
    rh = (h - 54 * k - 10) / len(rows)
    for i, (label, ht, at, hv, av, low) in enumerate(rows):
        cy = y + 54 * k + rh * (i + 0.5)
        if i:
            d.line([X0 + 26, cy - rh / 2, X1 - 26, cy - rh / 2], fill=(30, 41, 64), width=2)
        hb, ab = (hv < av, av < hv) if low else (hv > av, av > hv)
        if ht == at:  # kartta aynı görünen değerde üstünlük gösterilmez
            hb = ab = False
        f = sc._font(int(30 * k), True)
        d.text((X0 + 26, cy), ht, font=f, fill=cols[0] if hb else sc.WHITE, anchor="lm")
        d.text((X1 - 26, cy), at, font=f, fill=cols[1] if ab else sc.WHITE, anchor="rm")
        d.text((W / 2, cy), label, font=sc._font(int(23 * k), True), fill=sc.MUTED, anchor="mm")
        # Üstün taraf ok ile de gösterilir (yalnız renge bağlı kalmasın)
        half = d.textlength(label, font=sc._font(int(23 * k), True)) / 2 + 26
        s = 9 * k
        if hb:
            d.polygon([(W / 2 - half - s, cy), (W / 2 - half + s, cy - s), (W / 2 - half + s, cy + s)], fill=cols[0])
        if ab:
            d.polygon([(W / 2 + half + s, cy), (W / 2 + half - s, cy - s), (W / 2 + half - s, cy + s)], fill=cols[1])


def _h2h_shown(stats, story):
    return (stats.get("h2h") or [])[-(4 if story else 2):][::-1]


def _draw_h2h(img, y, h, k, stats, names, cols, crests, story=False):
    shown = _h2h_shown(stats, story)
    g, b, m = h2h_summary(stats)
    total = g + b + m
    d = _panel(img, y, h, f"{_scope(stats)} SON RANDEVU" if total == 1 else f"{_scope(stats)} SON {total} RANDEVU", k)
    if total > 1:
        # [ev logosu] 2   BERABERE 1   [deplasman logosu] 1
        x, f, cy = X1 - 26, sc._font(int(25 * k), True), y + 32 * k
        for side, count in ((1, m), (None, b), (0, g)):
            txt = str(count) if side is not None else f"BERABERE {count}"
            d.text((x, cy), txt, font=f, fill=sc.MUTED if side is None else cols[side], anchor="rm")
            x -= d.textlength(txt, font=f) + 10
            if side is not None:
                logo = crests(side)
                w = 40 * k if logo is not None else d.textlength(team_code(names[side]), font=f)
                _crest(img, logo, x - w / 2, cy, 40 * k, team_code(names[side]), int(25 * k), cols[side])
                x -= w
            x -= 18
    rh = (h - 54 * k - 10) / len(shown)
    for i, mt in enumerate(shown):
        cy = y + 54 * k + rh * (i + 0.5)
        left, right = (names[0], names[1]) if mt["home"] else (names[1], names[0])
        ls, rs = (mt["gf"], mt["ga"]) if mt["home"] else (mt["ga"], mt["gf"])
        d.text((X0 + 26, cy), datetime.fromtimestamp(mt["ts"], TR_TZ).strftime("%d.%m.%Y"), font=sc._font(int(23 * k)), fill=sc.MUTED, anchor="lm")
        cx = W / 2 + 90
        d.text((cx, cy), f"{ls} - {rs}", font=sc._font(int(30 * k), True), fill=AMBER, anchor="mm")
        for name, anchor, x, win, room in ((left, "rm", cx - 66 * k, ls > rs, cx - 66 * k - X0 - 26 - 170 * k),
                                           (right, "lm", cx + 66 * k, rs > ls, X1 - 26 - cx - 66 * k)):
            t, f = sc._fit(d, name, int(27 * k), int(room), bold=win)
            d.text((x, cy), t, font=f, fill=sc.WHITE if win else (203, 213, 225), anchor=anchor)


def build_card(ev: dict, home: str, away: str, league_label: str, venue: str, date_str: str, stats: dict, out_path: Path,
               *, home_logo=None, away_logo=None, logo_fn=None, tv: str = "", is_story: bool = False) -> bool:
    """Detaylı kartı çizer. stats yetersizse çizmeden False döner (çağıran eski sade kartı kullanır).
    logo_fn(url) -> RGBA görsel | None: rakip logolarını indirir (bot.py önbellekli verir)."""
    if not stats:
        return False
    H = 1920 if is_story else 1350
    k = 1.14 if is_story else 1.0
    home, away = team_name(home), team_name(away)
    venue = venue_name(venue)
    names, cols = (home, away), pick_colors(home, away, ev.get("home_color", ""), ev.get("away_color", ""))

    def crests(ref):  # 0/1: maçın takımları, metin: rakibin logo adresi
        if ref in (0, 1):
            return (home_logo, away_logo)[ref]
        return logo_fn(ref) if (logo_fn and ref) else None

    img = _background(H, *cols)
    d = ImageDraw.Draw(img)

    # Üst rozetler
    y = 170 if is_story else 40
    fb = sc._font(27, True)
    x = X0
    for txt, bg in (("MAÇ GÜNÜ", (255, 255, 255)), (league_label, AMBER)):
        w = d.textlength(txt, font=fb) + 48
        d.rounded_rectangle([x, y, x + w, y + 54], radius=27, fill=bg)
        d.text((x + w / 2, y + 27), txt, font=fb, fill=(10, 14, 26), anchor="mm")
        x += w + 14
    d.text((X1, y + 27), date_str.split("•")[0].strip(), font=sc._font(26), fill=(203, 213, 225), anchor="rm")

    # Takımlar + saat
    y += 74
    head_top = y
    r = int(74 * k)
    cy = y + r
    for cx, logo, col, name in ((X0 + 150, home_logo, cols[0], home), (X1 - 150, away_logo, cols[1], away)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(17, 26, 46), outline=col, width=5)
        if logo:
            lg = logo.copy()
            lg.thumbnail((int(r * 1.4), int(r * 1.4)), Image.LANCZOS)
            img.paste(lg, (int(cx - lg.width / 2), int(cy - lg.height / 2)), lg)
        else:
            d.text((cx, cy), team_code(name), font=sc._font(int(44 * k), True), fill=sc.WHITE, anchor="mm")
        t, f = sc._fit(d, name, int(36 * k), 290)
        d.text((cx, cy + r + 32 * k), t, font=f, fill=sc.WHITE, anchor="mm")
    d.text((W / 2, cy - 14 * k), ev.get("tr_time", ""), font=sc._font(int(82 * k), True), fill=AMBER, anchor="mm")
    d.text((W / 2, cy + 48 * k), "Türkiye saati", font=sc._font(int(23 * k)), fill=(203, 213, 225), anchor="mm")
    y = cy + r + 62 * k
    info = " • ".join(p for p in (venue, tv) if p)
    if info:
        t, f = sc._fit(d, info, int(26 * k), X1 - X0, bold=False)
        d.text((W / 2, y + 18 * k), t, font=f, fill=(226, 232, 240), anchor="mm")
        y += 42 * k

    # Bölümler: yalnız verisi olanlar; artan boşluk bölümlere paylaştırılır
    secs = []
    if _has_chart(stats):
        secs.append((_draw_chart, 262 * k, 3.0))
    if stats["home"]["form"] and stats["away"]["form"]:
        secs.append((_draw_form, 224 * k, 0.0))
    n_cmp = len(compare_rows(stats, not _has_chart(stats)))
    if n_cmp:
        secs.append((_draw_compare, 64 * k + n_cmp * 40 * k, 1.5))
    shown = _h2h_shown(stats, is_story)
    if shown:
        secs.append((lambda *a: _draw_h2h(*a, story=is_story), 64 * k + len(shown) * 42 * k, 0.8))
    bottom = 1700 if is_story else 1272
    gap = 14
    free = bottom - y - 8 - gap * (len(secs) - 1) - sum(s[1] for s in secs)
    flex = sum(s[2] for s in secs) or 1
    scale = min(0.0, free) / sum(s[1] for s in secs)
    heights = [b * (1 + scale) + min(max(0.0, free) * w / flex, b * 0.8) for _, b, w in secs]
    # Bölümler büyüdükten sonra hâlâ boşluk varsa aralara eşit dağıt (altta kocaman boş alan kalmasın)
    extra = max(0.0, bottom - y - 8 - gap * (len(secs) - 1) - sum(heights)) / (len(secs) + 1)
    y += 8 + extra
    gap += extra
    boxes = [(40, head_top - 6, W - 40, int(y - gap / 2))]  # kart_anim: başlık, sonra bölümler sırayla gelir
    for (fn, _b, _w), h in zip(secs, heights):
        fn(img, y, h, k, stats, names, cols, crests)
        boxes.append((X0 - 2, int(y), X1 + 2, int(y + h) + 2))
        y += h + gap

    d = ImageDraw.Draw(img)
    fy = 1735 if is_story else 1312
    d.text((X0, fy), "Senin skor tahminin ne?", font=sc._font(27, True), fill=AMBER, anchor="lm")
    if not is_story:
        d.text((X1, fy), sc.HANDLE, font=sc._font(27, True), fill=sc.WHITE, anchor="rm")
    img.save(out_path, format="JPEG", comment=kart_anim.comment(boxes), **kalite.JPEG)
    return True
