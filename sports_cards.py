"""Spor veri kartları: NBA gece sonuçları ve tam Süper Lig puan durumu (1080x1350 Instagram post).

Tasarım dili bot.py'deki kartlarla aynı (koyu lacivert zemin, üst renk şeridi, rozet + tarih, @mansetotesispor altlığı).
Fonksiyonlar dış ağ çağrısı yapmaz; veriyi bot.py hazırlar.
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG_TOP = (11, 17, 32)
BG_BOTTOM = (6, 10, 20)
CARD = (20, 28, 46)
CARD_ALT = (16, 23, 39)
LINE = (44, 56, 80)
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
DIM = (100, 116, 139)
GOLD = (245, 158, 11)
GREEN = (34, 197, 94)
RED = (239, 68, 68)
NBA_BLUE = (29, 78, 216)
SUPERLIG_RED = (225, 29, 72)
HANDLE = "@mansetotesispor"


def _font(size: int, bold: bool = False):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _hex_to_rgb(value: str, default=(100, 116, 139)) -> tuple:
    v = (value or "").strip().lstrip("#")
    if len(v) != 6:
        return default
    try:
        rgb = tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default
    # Çok koyu takım renkleri lacivert zeminde kaybolmasın
    if sum(rgb) < 120:
        return (148, 163, 184)
    return rgb


def _fit(draw: ImageDraw.ImageDraw, text: str, size: int, max_w: int, bold: bool = True):
    """Metni max_w genişliğe sığdırmak için yazı boyutunu küçültür; gerekirse '…' ile kısaltır (asla yarım harf)."""
    s = size
    while s > 18:
        f = _font(s, bold)
        if draw.textlength(text, font=f) <= max_w:
            return text, f
        s -= 2
    f = _font(s, bold)
    t = text
    while t and draw.textlength(t + "…", font=f) > max_w:
        t = t[:-1]
    return (t.rstrip() + "…") if t != text else t, f


def _base(accent: tuple, badge: str, date_str: str, title: str, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    img = Image.new("RGB", (W, H), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3)))
    # Köşede hafif vurgu rengi ışıması
    glow = Image.new("RGB", (W, H), accent)
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    for r in range(520, 0, -8):
        md.ellipse([(W - r, -r), (W + r, r)], fill=int(34 * (1 - r / 520)))
    img = Image.composite(glow, img, mask)
    d = ImageDraw.Draw(img)
    d.rectangle([(0, 0), (W, 10)], fill=accent)

    fb = _font(28, True)
    bw = int(d.textlength(badge, font=fb)) + 64
    d.rounded_rectangle([(64, 52), (64 + bw, 108)], radius=28, fill=accent)
    d.text((64 + bw // 2, 80), badge, font=fb, fill=WHITE, anchor="mm")
    d.text((64 + bw + 22, 80), date_str, font=_font(25), fill=MUTED, anchor="lm")

    t_txt, t_font = _fit(d, title, 52, W - 128)
    d.text((64, 140), t_txt, font=t_font, fill=WHITE)
    d.text((64, 210), subtitle, font=_font(28, True), fill=accent)
    d.line([(64, 262), (W - 64, 262)], fill=LINE, width=2)
    d.line([(64, 262), (200, 262)], fill=accent, width=4)
    return img, d, 286


def _footer(d: ImageDraw.ImageDraw, accent: tuple, source: str) -> None:
    d.line([(64, H - 112), (W - 64, H - 112)], fill=LINE, width=2)
    d.rounded_rectangle([(64, H - 86), (114, H - 36)], radius=10, fill=accent)
    d.text((89, H - 61), "MÖ", font=_font(22, True), fill=WHITE, anchor="mm")
    d.text((130, H - 61), HANDLE, font=_font(28, True), fill=WHITE, anchor="lm")
    d.text((W - 64, H - 61), source, font=_font(24), fill=MUTED, anchor="rm")


def build_nba_results_card(games: list[dict], out_path: Path, date_str: str, subtitle: str,
                           highlight: dict | None = None, page: str = "") -> Path:
    """games: [{away_abbr, away_name, away_score, away_color, home_abbr, home_name, home_score, home_color}]
    En fazla 6 maç sığar (vurgu kutusu varsa 5). Kazanan skor beyaz-kalın, kaybeden soluk."""
    img, d, y = _base(NBA_BLUE, "NBA", date_str, "GECENİN SONUÇLARI", subtitle + (f"  •  {page}" if page else ""))
    d.text((64, y + 6), "DEPLASMAN", font=_font(20, True), fill=DIM)
    d.text((W - 64, y + 6), "EV SAHİBİ", font=_font(20, True), fill=DIM, anchor="ra")
    y += 44
    row_h, gap = 118, 14
    for i, g in enumerate(games):
        top = y + i * (row_h + gap)
        d.rounded_rectangle([(64, top), (W - 64, top + row_h)], radius=18, fill=CARD if i % 2 == 0 else CARD_ALT)
        try:
            a_s, h_s = int(g.get("away_score") or 0), int(g.get("home_score") or 0)
        except ValueError:
            a_s, h_s = 0, 0
        away_win, home_win = a_s > h_s, h_s > a_s
        ac, hc = _hex_to_rgb(g.get("away_color", "")), _hex_to_rgb(g.get("home_color", ""))
        # Takım renk şeritleri
        d.rounded_rectangle([(64, top), (76, top + row_h)], radius=6, fill=ac)
        d.rounded_rectangle([(W - 76, top), (W - 64, top + row_h)], radius=6, fill=hc)
        cy = top + row_h // 2
        # Deplasman (sol)
        d.text((100, cy - 18), g.get("away_abbr", "")[:4], font=_font(38, True), fill=WHITE if away_win else MUTED, anchor="lm")
        an, af = _fit(d, g.get("away_name", ""), 22, 250, bold=False)
        d.text((100, cy + 24), an, font=af, fill=MUTED, anchor="lm")
        # Ev sahibi (sağ)
        d.text((W - 100, cy - 18), g.get("home_abbr", "")[:4], font=_font(38, True), fill=WHITE if home_win else MUTED, anchor="rm")
        hn, hf = _fit(d, g.get("home_name", ""), 22, 250, bold=False)
        d.text((W - 100, cy + 24), hn, font=hf, fill=MUTED, anchor="rm")
        # Skor (orta)
        sf_w, sf_l = _font(54, True), _font(54, False)
        d.text((W // 2 - 34, cy), str(a_s), font=sf_w if away_win else sf_l, fill=WHITE if away_win else DIM, anchor="rm")
        d.text((W // 2, cy), "–", font=_font(44, True), fill=DIM, anchor="mm")
        d.text((W // 2 + 34, cy), str(h_s), font=sf_w if home_win else sf_l, fill=WHITE if home_win else DIM, anchor="lm")
        if g.get("note"):
            d.text((W // 2, top + row_h - 14), g["note"], font=_font(18, True), fill=GOLD, anchor="mb")

    if highlight:
        top = y + len(games) * (row_h + gap) + 8
        hc = _hex_to_rgb(highlight.get("color", ""), GOLD)
        d.rounded_rectangle([(64, top), (W - 64, top + 150)], radius=20, fill=(30, 27, 20), outline=GOLD, width=3)
        d.text((96, top + 26), "★ " + highlight.get("label", "TÜRK OYUNCU"), font=_font(22, True), fill=GOLD)
        nm, nf = _fit(d, highlight.get("name", ""), 40, 520)
        d.text((96, top + 62), nm, font=nf, fill=WHITE)
        d.text((96, top + 112), highlight.get("team", ""), font=_font(22), fill=MUTED)
        d.text((W - 96, top + 90), highlight.get("line", ""), font=_font(34, True), fill=hc, anchor="rm")
    _footer(d, NBA_BLUE, "Veri: ESPN")
    img.save(out_path, format="JPEG", quality=93)
    return out_path


def build_standings_card(rows: list[dict], out_path: Path, date_str: str, subtitle: str,
                         prev_positions: dict | None = None, highlight_teams: tuple = ()) -> Path:
    """rows: [{pos, team, p, w, d, l, gd, pts}] (tüm lig, 18-20 takım). Sıra değişimi ▲▼ prev_positions'tan."""
    prev_positions = prev_positions or {}
    img, d, y = _base(SUPERLIG_RED, "SÜPER LİG", date_str, "PUAN DURUMU", subtitle)
    n = max(1, len(rows))
    avail = H - 130 - (y + 48)
    row_h = max(42, min(58, avail // n))
    fs = 26 if row_h >= 50 else 23
    cols = {"O": 640, "G": 700, "B": 760, "M": 820, "AV": 900, "P": W - 84}
    hf = _font(19, True)
    d.text((84, y + 10), "#", font=hf, fill=DIM)
    d.text((176, y + 10), "TAKIM", font=hf, fill=DIM)
    for k, x in cols.items():
        d.text((x, y + 10), k, font=hf, fill=DIM, anchor="ra")
    y += 44
    hl = tuple(h.lower() for h in highlight_teams)
    for i, r in enumerate(rows):
        top = y + i * row_h
        team = str(r.get("team", ""))
        is_hl = any(h in team.lower() for h in hl)
        fill = (38, 30, 22) if is_hl else (CARD if i % 2 == 0 else CARD_ALT)
        d.rectangle([(64, top), (W - 64, top + row_h - 4)], fill=fill)
        if i == 0:
            d.rectangle([(64, top), (70, top + row_h - 4)], fill=GOLD)
        cy = top + (row_h - 4) // 2
        pos = int(r.get("pos", i + 1))
        old = prev_positions.get(team)
        if old is None or old == pos:
            arrow, ac = "•", DIM
        elif pos < old:
            arrow, ac = "▲", GREEN
        else:
            arrow, ac = "▼", RED
        f_reg, f_b = _font(fs), _font(fs, True)
        d.text((100, cy), str(pos), font=f_b, fill=WHITE, anchor="mm")
        d.text((142, cy), arrow, font=_font(fs - 6, True), fill=ac, anchor="mm")
        tn, tf = _fit(d, team, fs, 380)
        d.text((176, cy), tn, font=tf, fill=GOLD if is_hl else WHITE, anchor="lm")
        vals = {"O": r.get("p"), "G": r.get("w"), "B": r.get("d"), "M": r.get("l"), "AV": r.get("gd"), "P": r.get("pts")}
        for k, x in cols.items():
            d.text((x, cy), str(vals[k] if vals[k] is not None else ""), font=f_b if k == "P" else f_reg,
                   fill=WHITE if k == "P" else MUTED, anchor="rm")
    _footer(d, SUPERLIG_RED, "Veri: ESPN")
    img.save(out_path, format="JPEG", quality=93)
    return out_path


def build_match_result_card(home: str, away: str, home_score, away_score, league: str, date_str: str,
                            out_path: Path, goals: list[dict] | None = None, stats: list[tuple] | None = None,
                            accent: tuple = SUPERLIG_RED) -> Path:
    """Maç sonu kartı: büyük skor, iki tarafa ayrılmış gol dakikaları, istatistik çubukları.
    goals: [{minute, player, side: 'home'|'away', tag}]  stats: [(etiket, ev_değer, dep_değer)]"""
    img = Image.new("RGB", (W, H), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3)))
    d.rectangle([(0, 0), (W, 10)], fill=accent)
    fb = _font(28, True)
    badge = "MAÇ SONUCU"
    bw = int(d.textlength(badge, font=fb)) + 64
    d.rounded_rectangle([(64, 52), (64 + bw, 108)], radius=28, fill=accent)
    d.text((64 + bw // 2, 80), badge, font=fb, fill=WHITE, anchor="mm")
    d.text((64 + bw + 22, 80), date_str, font=_font(25), fill=MUTED, anchor="lm")
    d.text((W // 2, 168), league, font=_font(30, True), fill=accent, anchor="mm")

    # Skor bloğu
    top = 210
    d.rounded_rectangle([(64, top), (W - 64, top + 300)], radius=28, fill=CARD)
    try:
        hs, as_ = int(home_score), int(away_score)
    except (TypeError, ValueError):
        hs, as_ = 0, 0
    sf = _font(150, True)
    d.text((W // 2 - 40, top + 150), str(hs), font=sf, fill=WHITE if hs >= as_ else MUTED, anchor="rm")
    d.text((W // 2, top + 145), "-", font=_font(110, True), fill=DIM, anchor="mm")
    d.text((W // 2 + 40, top + 150), str(as_), font=sf, fill=WHITE if as_ >= hs else MUTED, anchor="lm")
    hn, hf = _fit(d, home, 36, 270)
    an, af = _fit(d, away, 36, 270)
    d.text((96, top + 70), hn, font=hf, fill=WHITE, anchor="lm")
    d.text((96, top + 112), "EV SAHİBİ", font=_font(18, True), fill=DIM, anchor="lm")
    d.text((W - 96, top + 70), an, font=af, fill=WHITE, anchor="rm")
    d.text((W - 96, top + 112), "DEPLASMAN", font=_font(18, True), fill=DIM, anchor="rm")
    result = "BERABERE" if hs == as_ else (f"{home.upper()} KAZANDI" if hs > as_ else f"{away.upper()} KAZANDI")
    rt, rf = _fit(d, result, 24, W - 260)
    d.text((W // 2, top + 262), rt, font=rf, fill=GOLD, anchor="mm")

    y = top + 340
    goals = goals or []
    if goals:
        d.text((64, y), "GOLLER", font=_font(22, True), fill=DIM)
        y += 40
        hg = [g for g in goals if g.get("side") == "home"][:5]
        ag = [g for g in goals if g.get("side") == "away"][:5]
        gf = _font(28, True)
        for i in range(max(len(hg), len(ag))):
            if i < len(hg):
                g = hg[i]
                txt, f = _fit(d, f"{g.get('minute', '')} {g.get('player', '')}{g.get('tag', '')}", 28, 440)
                d.text((64, y + i * 46), txt, font=f, fill=WHITE)
            if i < len(ag):
                g = ag[i]
                txt, f = _fit(d, f"{g.get('player', '')}{g.get('tag', '')} {g.get('minute', '')}", 28, 440)
                d.text((W - 64, y + i * 46), txt, font=f, fill=WHITE, anchor="ra")
        y += max(len(hg), len(ag)) * 46 + 30

    stats = [s for s in (stats or []) if s and s[1] not in ("", "-") and s[2] not in ("", "-")][:5]
    if stats and y < H - 260:
        d.text((64, y), "İSTATİSTİKLER", font=_font(22, True), fill=DIM)
        y += 44
        for label, hv, av in stats:
            if y > H - 200:
                break
            try:
                hnum = float(str(hv).strip("%")); anum = float(str(av).strip("%"))
            except ValueError:
                hnum = anum = 1.0
            tot = (hnum + anum) or 1.0
            d.text((64, y), str(hv), font=_font(26, True), fill=WHITE)
            d.text((W // 2, y), label, font=_font(22, True), fill=MUTED, anchor="ma")
            d.text((W - 64, y), str(av), font=_font(26, True), fill=WHITE, anchor="ra")
            bar_y = y + 40
            d.rounded_rectangle([(64, bar_y), (W - 64, bar_y + 10)], radius=5, fill=LINE)
            split = 64 + int((W - 128) * hnum / tot)
            d.rounded_rectangle([(64, bar_y), (max(70, split), bar_y + 10)], radius=5, fill=accent)
            y += 74
    _footer(d, accent, "Veri: ESPN")
    img.save(out_path, format="JPEG", quality=93)
    return out_path
