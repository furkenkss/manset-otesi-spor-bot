"""Spor veri kartları: NBA gece sonuçları ve tam Süper Lig puan durumu (1080x1350 Instagram post).

Tasarım dili bot.py'deki kartlarla aynı (koyu lacivert zemin, üst renk şeridi, rozet + tarih, @mansetotesispor altlığı).
Fonksiyonlar dış ağ çağrısı yapmaz; veriyi bot.py hazırlar.
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import kart_anim
import takim_logo
import tr_names
from contrast import readable_on_dark, text_on
import kalite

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
    d.text((64 + bw // 2, 80), badge, font=fb, fill=text_on(accent), anchor="mm")
    d.text((64 + bw + 22, 80), date_str, font=_font(25), fill=MUTED, anchor="lm")

    t_txt, t_font = _fit(d, title, 52, W - 128)
    d.text((64, 140), t_txt, font=t_font, fill=WHITE)
    d.text((64, 210), subtitle, font=_font(28, True), fill=readable_on_dark(accent))
    d.line([(64, 262), (W - 64, 262)], fill=LINE, width=2)
    d.line([(64, 262), (200, 262)], fill=accent, width=4)
    return img, d, 286


def _footer(d: ImageDraw.ImageDraw, accent: tuple, source: str) -> None:
    d.line([(64, H - 112), (W - 64, H - 112)], fill=LINE, width=2)
    d.rounded_rectangle([(64, H - 86), (114, H - 36)], radius=10, fill=accent)
    d.text((89, H - 61), "MÖ", font=_font(22, True), fill=text_on(accent), anchor="mm")
    d.text((130, H - 61), HANDLE, font=_font(28, True), fill=WHITE, anchor="lm")
    d.text((W - 64, H - 61), source, font=_font(24), fill=MUTED, anchor="rm")


def _logo_pair(logo_fn, g: dict) -> tuple | None:
    """NBA satırının (deplasman, ev sahibi) logoları; biri bile yoksa None (kısaltmalı eski görünüm)."""
    if not logo_fn:
        return None
    a, h = (logo_fn(g.get(f"{s}_full") or g.get(f"{s}_name") or g.get(s, "")) for s in ("away", "home"))
    return (a, h) if a is not None and h is not None else None


def _highlight_box(d, highlight: dict, top: int) -> None:
    hc = _hex_to_rgb(highlight.get("color", ""), GOLD)
    d.rounded_rectangle([(64, top), (W - 64, top + 150)], radius=20, fill=(30, 27, 20), outline=GOLD, width=3)
    d.text((96, top + 26), "★ " + highlight.get("label", "TÜRK OYUNCU"), font=_font(22, True), fill=GOLD)
    nm, nf = _fit(d, highlight.get("name", ""), 40, 520)
    d.text((96, top + 62), nm, font=nf, fill=WHITE)
    d.text((96, top + 112), highlight.get("team", ""), font=_font(22), fill=MUTED)
    d.text((W - 96, top + 90), highlight.get("line", ""), font=_font(34, True), fill=hc, anchor="rm")


def build_nba_results_card(games: list[dict], out_path: Path, date_str: str, subtitle: str,
                           highlight: dict | None = None, page: str = "", logo_fn=None) -> Path:
    """games: [{away_abbr, away_name, away_score, away_color, home_abbr, home_name, home_score, home_color}]
    En fazla 6 maç sığar (vurgu kutusu varsa 5). Kazanan skor beyaz-kalın, kaybeden soluk."""
    img, d, y = _base(NBA_BLUE, "NBA", date_str, "GECENİN SONUÇLARI", subtitle + (f"  •  {page}" if page else ""))
    if len(games) == 1:
        boxes = _single_result(img, y + 10, H - 130 - (180 if highlight else 0), games[0], logo_fn)
        d = ImageDraw.Draw(img)
        if highlight:
            _highlight_box(d, highlight, H - 130 - 160)
        _footer(d, NBA_BLUE, "")
        img.save(out_path, format="JPEG", comment=kart_anim.comment(boxes), **kalite.JPEG)
        return out_path
    d.text((64, y + 6), "DEPLASMAN", font=_font(20, True), fill=DIM)
    d.text((W - 64, y + 6), "EV SAHİBİ", font=_font(20, True), fill=DIM, anchor="ra")
    y += 44
    row_h, gap = 118, 14
    rows_boxes = []
    for i, g in enumerate(games):
        top = y + i * (row_h + gap)
        rows_boxes.append((64, top, W - 63, top + row_h + 1))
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
        logos = _logo_pair(logo_fn, g)
        if logos:  # kısaltma yerine takım logosu (kullanıcı kuralı 22.12.2026)
            takim_logo.paste(img, logos[0], 146, cy, 88)
            takim_logo.paste(img, logos[1], W - 146, cy, 88)
            an, af = _fit(d, g.get("away_name", ""), 32, 186)
            d.text((206, cy), an, font=af, fill=WHITE if away_win else MUTED, anchor="lm")
            hn, hf = _fit(d, g.get("home_name", ""), 32, 186)
            d.text((W - 206, cy), hn, font=hf, fill=WHITE if home_win else MUTED, anchor="rm")
        else:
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
        rows_boxes.append((64, top, W - 63, top + 151))
        _highlight_box(d, highlight, top)
    _footer(d, NBA_BLUE, "")
    img.save(out_path, format="JPEG", comment=kart_anim.comment(rows_boxes), **kalite.JPEG)
    return out_path


def _single_result(img, top: int, bottom: int, g: dict, logo_fn) -> list:
    """Tek NBA maçı: dev logolar ve büyük skor."""
    import tek_mac   # tek_mac bu modülü kullanır
    logos = tuple(logo_fn(g.get(f"{s}_full") or g.get(f"{s}_name") or g.get(s, "")) if logo_fn else None
                  for s in ("away", "home"))
    return tek_mac.draw(img, top, bottom, g.get("away_name") or g.get("away_abbr", ""),
                        g.get("home_name") or g.get("home_abbr", ""),
                        f"{g.get('away_score', '')} - {g.get('home_score', '')}", g.get("note") or "Maç sonucu",
                        lines=(["Deplasman"], ["Ev sahibi"]), logos=logos,
                        colors=(_hex_to_rgb(g.get("away_color", "")), _hex_to_rgb(g.get("home_color", ""))))


def build_nba_results_story(games: list[dict], out_path: Path, date_str: str, subtitle: str,
                            highlight: dict | None = None, logo_fn=None) -> Path:
    """NBA gecesinin BÜTÜN maçları tek 1080x1920 Story'de (bir gecede en çok 15). Gönderiye yönlendirmez, kendi başına
    yeter. Satır yüksekliği maç sayısına göre ayarlanır; games ve highlight biçimi build_nba_results_card ile aynı."""
    Hh, accent = 1920, NBA_BLUE
    img = Image.new("RGB", (W, Hh), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(Hh):
        t = y / Hh
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3)))
    d.rectangle([(0, 0), (W, 10)], fill=accent)
    hy = 200   # üstte Instagram'ın hesap satırı, altta (son 300 px) yanıt kutusu var
    fb = _font(28, True)
    bw = int(d.textlength("NBA", font=fb)) + 64
    d.rounded_rectangle([(64, hy), (64 + bw, hy + 56)], radius=28, fill=accent)
    d.text((64 + bw // 2, hy + 28), "NBA", font=fb, fill=text_on(accent), anchor="mm")
    d.text((64 + bw + 22, hy + 28), date_str, font=_font(25), fill=MUTED, anchor="lm")
    d.text((64, hy + 84), "GECENİN SONUÇLARI", font=_font(56, True), fill=WHITE)
    d.text((64, hy + 160), subtitle, font=_font(28, True), fill=readable_on_dark(accent))
    d.line([(64, hy + 208), (W - 64, hy + 208)], fill=LINE, width=2)
    d.line([(64, hy + 208), (200, hy + 208)], fill=accent, width=4)

    footer_top = Hh - 300
    hl_h = 150 if highlight else 0
    area_top, area_bot = hy + 232, footer_top - 24 - (hl_h + 20 if highlight else 0)
    n = max(1, len(games))
    gap = 12 if n <= 10 else 8
    row_h = int(min(150, (area_bot - area_top - 36 - gap * (n - 1)) / n))
    y0 = area_top + max(0, (area_bot - area_top - 36 - n * row_h - gap * (n - 1)) // 2)
    if len(games) == 1:
        _single_result(img, area_top, area_bot, games[0], logo_fn)
        d, games = ImageDraw.Draw(img), []
    else:
        d.text((64, y0), "DEPLASMAN", font=_font(20, True), fill=DIM)
        d.text((W - 64, y0), "EV SAHİBİ", font=_font(20, True), fill=DIM, anchor="ra")
    y0 += 36
    name_sz, score_sz = int(min(40, max(28, row_h * 0.36))), int(min(58, max(36, row_h * 0.52)))
    sf_w, sf_l = _font(score_sz, True), _font(score_sz, False)
    for i, g in enumerate(games):
        top = y0 + i * (row_h + gap)
        d.rounded_rectangle([(64, top), (W - 64, top + row_h)], radius=16, fill=CARD if i % 2 == 0 else CARD_ALT)
        d.rounded_rectangle([(64, top), (76, top + row_h)], radius=6, fill=_hex_to_rgb(g.get("away_color", "")))
        d.rounded_rectangle([(W - 76, top), (W - 64, top + row_h)], radius=6, fill=_hex_to_rgb(g.get("home_color", "")))
        try:
            a_s, h_s = int(g.get("away_score") or 0), int(g.get("home_score") or 0)
        except ValueError:
            a_s, h_s = 0, 0
        away_win, home_win = a_s > h_s, h_s > a_s
        cy = top + row_h // 2
        logos, ls = _logo_pair(logo_fn, g), int(min(92, row_h * 0.8))
        shift = ls + 4 if logos else 0
        if logos:
            takim_logo.paste(img, logos[0], 90 + ls / 2, cy, ls)
            takim_logo.paste(img, logos[1], W - 90 - ls / 2, cy, ls)
        name_w = 270 - max(0, shift - 3)
        an, af = _fit(d, g.get("away_name") or g.get("away_abbr", ""), name_sz, name_w)
        d.text((100 + shift, cy), an, font=af, fill=WHITE if away_win else MUTED, anchor="lm")
        hn, hf = _fit(d, g.get("home_name") or g.get("home_abbr", ""), name_sz, name_w)
        d.text((W - 100 - shift, cy), hn, font=hf, fill=WHITE if home_win else MUTED, anchor="rm")
        d.text((W // 2 - 26, cy), str(a_s), font=sf_w if away_win else sf_l, fill=WHITE if away_win else MUTED, anchor="rm")
        slim_note = bool(g.get("note")) and row_h < 90   # dar satırda uzatma notu skorun altına sığmaz: çizginin yerine
        d.text((W // 2, cy), "UZ" if slim_note else "–", font=_font(20 if slim_note else score_sz - 10, True),
               fill=GOLD if slim_note else DIM, anchor="mm")
        d.text((W // 2 + 26, cy), str(h_s), font=sf_w if home_win else sf_l, fill=WHITE if home_win else MUTED, anchor="lm")
        if g.get("note") and not slim_note:
            d.text((W // 2, top + row_h - 1), g["note"], font=_font(15, True), fill=GOLD, anchor="mb")

    if highlight:
        top = footer_top - 24 - hl_h
        hc = _hex_to_rgb(highlight.get("color", ""), GOLD)
        d.rounded_rectangle([(64, top), (W - 64, top + hl_h)], radius=20, fill=(30, 27, 20), outline=GOLD, width=3)
        d.text((96, top + 24), "★ " + highlight.get("label", "TÜRK OYUNCU"), font=_font(22, True), fill=GOLD)
        ln, lf = _fit(d, highlight.get("line", ""), 34, 470)
        d.text((W - 96, top + 82), ln, font=lf, fill=readable_on_dark(hc), anchor="rm")
        nm, nf = _fit(d, highlight.get("name", ""), 40, int(W - 192 - 24 - d.textlength(ln, font=lf)))
        d.text((96, top + 58), nm, font=nf, fill=WHITE)
        d.text((96, top + 110), highlight.get("team", ""), font=_font(22), fill=MUTED)

    img.save(out_path, format="JPEG", **kalite.JPEG)
    return out_path


def build_standings_card(rows: list[dict], out_path: Path, date_str: str, subtitle: str,
                         prev_positions: dict | None = None, highlight_teams: tuple = (), logo_fn=None) -> Path:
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
    logos = [logo_fn(str(r.get("team", ""))) if logo_fn else None for r in rows]
    ls = row_h - 10 if any(lg is not None for lg in logos) else 0
    tx = 176 + (ls + 12 if ls else 0)
    rows_boxes = []
    for i, r in enumerate(rows):
        top = y + i * row_h
        rows_boxes.append((64, top, W - 63, top + row_h - 3))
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
        takim_logo.paste(img, logos[i], 176 + ls / 2, cy, ls)
        tn, tf = _fit(d, team, fs, 556 - tx)
        d.text((tx, cy), tn, font=tf, fill=GOLD if is_hl else WHITE, anchor="lm")
        vals = {"O": r.get("p"), "G": r.get("w"), "B": r.get("d"), "M": r.get("l"), "AV": r.get("gd"), "P": r.get("pts")}
        for k, x in cols.items():
            d.text((x, cy), str(vals[k] if vals[k] is not None else ""), font=f_b if k == "P" else f_reg,
                   fill=WHITE if k == "P" else MUTED, anchor="rm")
    _footer(d, SUPERLIG_RED, "")
    img.save(out_path, format="JPEG", comment=kart_anim.comment(rows_boxes), **kalite.JPEG)
    return out_path


def result_verdict(home: str, away: str, hs: int, as_: int, pen: dict | None = None) -> str:
    """Kart altındaki sonuç satırı. Normal sürede berabere biten Kupa maçında penaltıyı kazanan yazılır
    ('BERABERE' yanlış olur: tur atlayan belli)."""
    if hs != as_:
        return f"{tr_names.tr_upper(home if hs > as_ else away)} KAZANDI"
    ph, pa = str((pen or {}).get("home", "")), str((pen or {}).get("away", ""))
    if ph.isdigit() and pa.isdigit() and int(ph) != int(pa):
        return f"{tr_names.tr_upper(home if int(ph) > int(pa) else away)} PENALTILARLA KAZANDI"
    return "BERABERE"


def build_match_result_card(home: str, away: str, home_score, away_score, league: str, date_str: str,
                            out_path: Path, goals: list[dict] | None = None, stats: list[tuple] | None = None,
                            accent: tuple = SUPERLIG_RED, story: bool = False, logos: tuple | None = None,
                            pen: dict | None = None, details: list[tuple] | None = None) -> Path:
    """Maç sonu kartı: büyük skor, iki tarafa ayrılmış gol dakikaları, istatistik çubukları.
    goals: [{minute, player, side: 'home'|'away', tag}]  stats: [(etiket, ev_değer, dep_değer)]
    pen: {'home': 4, 'away': 3} penaltı atışları (Kupa); beraberlikte kazananı yazar.
    details: [(etiket, değer)] gol/istatistik verisi olmayan maçta (Kupa, Maçkolik) skorun altında "MAÇ AYRINTILARI"
    paneli: ilk yarı, maç sonu, penaltılar. Yalnız gönderi kartında (story=False) çizilir.
    story=True: 1080x1920 Story. İçerik (goller + istatistik) boş alanı dolduracak şekilde büyütülür ve dikey ortalanır;
    Instagram arayüzü için üst/alt ~190 px güvenli bırakılır."""
    home, away = tr_names.fix_team_name(home), tr_names.fix_team_name(away)  # son savunma: kesik/ASCII ad kalmasın
    Hh = 1920 if story else H
    img = Image.new("RGB", (W, Hh), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(Hh):
        t = y / Hh
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3)))
    d.rectangle([(0, 0), (W, 10)], fill=accent)
    hy = 200 if story else 52  # rozet üst kenarı
    fb = _font(28, True)
    badge = "MAÇ SONUCU"
    bw = int(d.textlength(badge, font=fb)) + 64
    d.rounded_rectangle([(64, hy), (64 + bw, hy + 56)], radius=28, fill=accent)
    d.text((64 + bw // 2, hy + 28), badge, font=fb, fill=text_on(accent), anchor="mm")
    d.text((64 + bw + 22, hy + 28), date_str, font=_font(25), fill=MUTED, anchor="lm")
    d.text((W // 2, hy + 116), league, font=_font(34 if story else 30, True), fill=readable_on_dark(accent), anchor="mm")

    # Skor bloğu (gol ve istatistik verisi olmayan gönderide blok büyür ve ortalanır, kartın altı boş kalmaz)
    bare = not story and not any(g.get("player") for g in goals or []) and not stats
    details = [(str(k), str(v)) for k, v in (details or []) if str(k).strip() and str(v).strip()][:4] if not story else []
    if details and not bare:  # goller çizildiyse maç sonu zaten büyük skorda: panelde yalnız ek bilgi
        details = [(k, v) for k, v in details if k != "Maç sonu"]
    top = (hy + 170 if details else 380) if bare else hy + 160
    blk = 420 if story else ((470 if details else 560) if bare else 300)
    d.rounded_rectangle([(64, top), (W - 64, top + blk)], radius=28, fill=CARD)
    try:
        hs, as_ = int(home_score), int(away_score)
    except (TypeError, ValueError):
        hs, as_ = 0, 0
    sz = 210 if story or bare else 150
    sf = _font(sz, True)
    cy = top + (blk // 2 - 20 if story or bare else 150)
    d.text((W // 2 - 50, cy), str(hs), font=sf, fill=WHITE if hs >= as_ else MUTED, anchor="rm")
    d.text((W // 2, cy - 5), "-", font=_font(sz - 40, True), fill=DIM, anchor="mm")
    d.text((W // 2 + 50, cy), str(as_), font=sf, fill=WHITE if as_ >= hs else MUTED, anchor="lm")
    name_w = 250 if story else 270
    hn, hf = _fit(d, home, 36, name_w)
    an, af = _fit(d, away, 36, name_w)
    ny = top + (60 if story else 70)
    d.text((90, ny), hn, font=hf, fill=WHITE, anchor="lm")
    d.text((90, ny + 42), "EV SAHİBİ", font=_font(18, True), fill=DIM, anchor="lm")
    d.text((W - 90, ny), an, font=af, fill=WHITE, anchor="rm")
    d.text((W - 90, ny + 42), "DEPLASMAN", font=_font(18, True), fill=DIM, anchor="rm")
    if logos and logos[0] is not None and logos[1] is not None:
        ls = 170 if story or bare else 112
        ly = ny + 42 + (18 if story or bare else 12) + ls // 2
        takim_logo.paste(img, logos[0], 90 + ls / 2, ly, ls)
        takim_logo.paste(img, logos[1], W - 90 - ls / 2, ly, ls)
    result = result_verdict(home, away, hs, as_, pen)
    rt, rf = _fit(d, result, 28 if story else 24, W - 260)
    d.text((W // 2, top + blk - (40 if story else 38)), rt, font=rf, fill=GOLD, anchor="mm")

    # --- Alt içerik: goller + istatistikler (story'de büyütülür ve boşlukta ortalanır)
    goals = [g for g in (goals or []) if g.get("player")]
    stats = [s for s in (stats or []) if s and s[1] not in ("", "-") and s[2] not in ("", "-")][:5]
    k = (1.75 if not stats else 1.3) if story else 1.0  # istatistik yoksa goller büyür, boşluk kalmaz
    max_g = 6 if story else 5
    hg_all = [g for g in goals if g.get("side") == "home"]
    ag_all = [g for g in goals if g.get("side") == "away"]
    hg, ag = hg_all[:max_g], ag_all[:max_g]
    g_rows = max(len(hg), len(ag))
    g_row_h = int(46 * k)
    g_h = (40 + g_rows * g_row_h + (30 if (len(hg_all) > max_g or len(ag_all) > max_g) else 0) + 30) if g_rows else 0
    st_row_h = int(74 * (1.25 if story else 1.0))
    st_h = (44 + len(stats) * st_row_h) if stats else 0
    area_top = top + blk + (50 if story else 40)
    area_bot = Hh - (230 if story else 190)
    content_h = g_h + st_h
    y = area_top
    if story and content_h and content_h < area_bot - area_top:
        y = area_top + (area_bot - area_top - content_h) // 2
    if goals and g_rows:
        if story and not stats:
            d.rounded_rectangle([(64, y - 30), (W - 64, y + g_h - 10)], radius=28, fill=CARD)
            y += 10
        d.text((64 + (26 if story and not stats else 0), y), "GOLLER", font=_font(24 if story else 22, True), fill=DIM)
        y += 40
        gs = int(28 * k)
        pad_x = 26 if story and not stats else 0
        for i in range(g_rows):
            if i < len(hg):
                g = hg[i]
                txt, f = _fit(d, f"{g.get('minute', '')} {g.get('player', '')}{(' ' + str(g.get('tag', '')).strip()) if g.get('tag') else ''}", gs, 440 - pad_x)
                d.text((64 + pad_x, y + i * g_row_h), txt, font=f, fill=WHITE)
            if i < len(ag):
                g = ag[i]
                txt, f = _fit(d, f"{g.get('player', '')}{(' ' + str(g.get('tag', '')).strip()) if g.get('tag') else ''} {g.get('minute', '')}", gs, 440 - pad_x)
                d.text((W - 64 - pad_x, y + i * g_row_h), txt, font=f, fill=WHITE, anchor="ra")
        y += g_rows * g_row_h
        extra_h, extra_a = len(hg_all) - len(hg), len(ag_all) - len(ag)
        if extra_h > 0:
            d.text((64, y + 4), f"+{extra_h} gol daha", font=_font(22), fill=MUTED)
        if extra_a > 0:
            d.text((W - 64, y + 4), f"+{extra_a} gol daha", font=_font(22), fill=MUTED, anchor="ra")
        y += 60 if (extra_h > 0 or extra_a > 0) else 30
    if stats:
        d.text((64, y), "İSTATİSTİKLER", font=_font(24 if story else 22, True), fill=DIM)
        y += 44
        for label, hv, av in stats:
            if y > area_bot + 20:
                break
            try:
                hnum = float(str(hv).strip("%")); anum = float(str(av).strip("%"))
            except ValueError:
                hnum = anum = 1.0
            tot = (hnum + anum) or 1.0
            d.text((64, y), str(hv), font=_font(30 if story else 26, True), fill=WHITE)
            d.text((W // 2, y), label, font=_font(24 if story else 22, True), fill=MUTED, anchor="ma")
            d.text((W - 64, y), str(av), font=_font(30 if story else 26, True), fill=WHITE, anchor="ra")
            bar_y = y + (46 if story else 40)
            d.rounded_rectangle([(64, bar_y), (W - 64, bar_y + 12)], radius=6, fill=LINE)
            split = 64 + int((W - 128) * hnum / tot)
            d.rounded_rectangle([(64, bar_y), (max(70, split), bar_y + 12)], radius=6, fill=accent)
            y += st_row_h
    if details:
        # Kupa: istatistik yok, skorun (ve varsa gollerin) altında gerçek skor ayrıntıları (ilk yarı, penaltılar)
        row_h, head_h = (84, 74) if bare else (64, 60)
        panel_h = head_h + len(details) * row_h + 16
        lo, hi = (top + blk + 36 if bare else y + 10), H - 112 - 36
        py = lo + max(0, (hi - lo - panel_h) // 2)
        d.rounded_rectangle([(64, py), (W - 64, py + panel_h)], radius=28, fill=CARD)
        d.text((W // 2, py + 40), "MAÇ AYRINTILARI", font=_font(24, True), fill=DIM, anchor="mm")
        for i, (label, val) in enumerate(details):
            ry = py + head_h + i * row_h + row_h // 2
            if i:
                d.line([(100, ry - row_h // 2), (W - 100, ry - row_h // 2)], fill=LINE, width=2)
            d.text((100, ry), tr_names.tr_upper(label), font=_font(28, True),
                   fill=MUTED, anchor="lm")
            d.text((W - 100, ry), val, font=_font(42, True), fill=GOLD if label.startswith("Penaltı") else WHITE,
                   anchor="rm")
    if story and not goals and not stats:
        # Veri yoksa boşluk kalmasın: alanın ortasında tek, sakin bir kapanış bloğu
        cy2 = (area_top + area_bot) // 2
        d.rounded_rectangle([(64, cy2 - 90), (W - 64, cy2 + 90)], radius=28, fill=CARD)
        d.text((W // 2, cy2), "MAÇ SONA ERDİ", font=_font(52, True), fill=WHITE, anchor="mm")
    fy = Hh - (230 if story else 0)
    base = Hh if not story else fy + 118
    if not story:
        d.line([(64, base - 112), (W - 64, base - 112)], fill=LINE, width=2)
        d.rounded_rectangle([(64, base - 86), (114, base - 36)], radius=10, fill=accent)
        d.text((89, base - 61), "MÖ", font=_font(22, True), fill=text_on(accent), anchor="mm")
        d.text((130, base - 61), HANDLE, font=_font(28, True), fill=WHITE, anchor="lm")
    img.save(out_path, format="JPEG", **kalite.JPEG)
    return out_path


def _merge_scorers(goals: list[dict], side: str) -> str:
    """Aynı oyuncunun dakikalarını birleştirir: "Icardi 23', 67' (pen.) • Mertens 81'"."""
    order: list[str] = []
    mins: dict[str, list[str]] = {}
    for g in goals or []:
        if g.get("side") != side or not g.get("player"):
            continue
        name = str(g["player"]) + (" (k.k.)" if "k.k" in str(g.get("tag", "")) else "")
        m = str(g.get("minute", "")).strip()
        pen = " (pen.)" if "pen" in str(g.get("tag", "")) else ""
        if name not in mins:
            mins[name] = []
            order.append(name)
        if m:
            mins[name].append(m + pen)
        elif pen:
            mins[name].append(pen.strip())
    parts = []
    for n in order:
        parts.append(f"{n} {', '.join(mins[n])}".strip())
    return " • ".join(parts)


def _wrap_px(d: ImageDraw.ImageDraw, text: str, font, max_w: int, max_lines: int) -> list[str]:
    """Kelime/ayraç sınırlarından satırlara böler; sığmazsa son satırı '…' ile kapatır (asla taşmaz)."""
    if not text:
        return []
    tokens = text.split(" • ")
    lines: list[str] = []
    cur = ""
    for i, tk in enumerate(tokens):
        piece = tk + (" •" if i < len(tokens) - 1 else "")
        trial = (cur + " " + piece).strip() if cur else piece
        if d.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = piece
            if d.textlength(cur, font=font) > max_w:
                while len(cur) > 1 and d.textlength(cur + " …", font=font) > max_w:
                    cur = cur[:-1]
                cur = cur.rstrip() + " …"
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1].rstrip(" •")
        while last and d.textlength(last + " …", font=font) > max_w:
            last = last[:-1]
        lines[-1] = last.rstrip() + " …"
    return lines


def build_nba_fixture_card(games: list[dict], out_path: Path, date_str: str, subtitle: str,
                           story: bool = False, max_games: int = 8,
                           highlight_terms: tuple = ("houston", "rockets"), logo_fn=None, page: str = "") -> Path:
    """Gece NBA fikstürü: deplasman @ ev sahibi, TSİ saat, yayıncı şeridi.
    games: [{tr_time, away, away_abbr, away_full, away_color, home, home_abbr, home_full, home_color}]
    Satır yüksekliği maç sayısına göre büyür; az maçta kart boş kalmaz, blok dikeyde ortalanır.
    highlight_terms geçen maç (Alperen Şengün'ün takımı) altın çerçeveyle vurgulanır."""
    Hh = 1920 if story else H
    img = Image.new("RGB", (W, Hh), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(Hh):
        t = y / Hh
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3)))
    accent = NBA_BLUE
    d.rectangle([(0, 0), (W, 10)], fill=accent)

    hy = 200 if story else 52
    fb = _font(28, True)
    badge = "NBA GECE FİKSTÜRÜ"
    bw = int(d.textlength(badge, font=fb)) + 64
    d.rounded_rectangle([(64, hy), (64 + bw, hy + 56)], radius=28, fill=accent)
    d.text((64 + bw // 2, hy + 28), badge, font=fb, fill=text_on(accent), anchor="mm")
    d.text((64 + bw + 22, hy + 28), date_str, font=_font(25), fill=MUTED, anchor="lm")
    t_txt, t_font = _fit(d, "BU GECE PARKEDE KİMLER VAR?", 50, W - 128)
    d.text((64, hy + 88), t_txt, font=t_font, fill=WHITE)
    d.text((64, hy + 156), subtitle + (f"  •  {page}" if page else ""), font=_font(28, True), fill=(96, 165, 250))
    d.line([(64, hy + 208), (W - 64, hy + 208)], fill=LINE, width=2)
    d.line([(64, hy + 208), (200, hy + 208)], fill=accent, width=4)

    shown = list(games[:max_games])
    footer_top = Hh - (300 if story else 112)
    strip_h = 70
    area_top = hy + 236
    area_bot = footer_top - strip_h - 28
    n = max(1, len(shown))
    gap = 16 if n <= 10 else 8   # Story'de bütün gece (15 maça kadar) tek karta sığar
    row_h = int(min(420 if story else 360, max(56, (area_bot - area_top - 40 - gap * (n - 1)) / n)))
    block_h = 40 + n * row_h + gap * (n - 1)
    y0 = area_top + max(0, (area_bot - area_top - block_h) // 2)

    if len(shown) > 1:
        d.text((64, y0), "DEPLASMAN", font=_font(20, True), fill=DIM)
        d.text((W - 64, y0), "EV SAHİBİ", font=_font(20, True), fill=DIM, anchor="ra")
    y = area_top if len(shown) == 1 else y0 + 40
    k = row_h / 120.0  # yazı ölçeği
    rows_boxes = []
    if len(shown) == 1:   # tek maç: satır yerine büyük görünüm
        import tek_mac
        g = shown[0]
        logos = tuple(logo_fn(g.get(f"{s}_full") or g.get(s, "")) if logo_fn else None for s in ("away", "home"))
        rows_boxes = tek_mac.draw(img, y, area_bot, g.get("away_full") or g.get("away", ""),
                                  g.get("home_full") or g.get("home", ""), g.get("tr_time", ""), "Türkiye saati",
                                  lines=(["Deplasman"], ["Ev sahibi"]), logos=logos,
                                  colors=(_hex_to_rgb(g.get("away_color", "")), _hex_to_rgb(g.get("home_color", ""))))
        d = ImageDraw.Draw(img)
        shown_rows = []
    else:
        shown_rows = shown
    for i, g in enumerate(shown_rows):
        top = y + i * (row_h + gap)
        rows_boxes.append((64, top, W - 63, top + row_h + 1))
        hl = any(term in f"{g.get('home_full', '')} {g.get('away_full', '')} {g.get('home', '')} {g.get('away', '')}".lower()
                 for term in highlight_terms)
        d.rounded_rectangle([(64, top), (W - 64, top + row_h)], radius=18,
                            fill=(30, 27, 20) if hl else (CARD if i % 2 == 0 else CARD_ALT),
                            outline=GOLD if hl else None, width=3 if hl else 1)
        ac, hc = _hex_to_rgb(g.get("away_color", "")), _hex_to_rgb(g.get("home_color", ""))
        d.rounded_rectangle([(64, top), (76, top + row_h)], radius=6, fill=ac)
        d.rounded_rectangle([(W - 76, top), (W - 64, top + row_h)], radius=6, fill=hc)
        cy = top + row_h // 2
        ab_sz = int(min(96, max(30, 38 * k)))
        nm_sz = int(min(38, max(20, 21 * k)))
        two_line = row_h >= 110
        a_abbr = (g.get("away_abbr") or g.get("away", ""))[:4].upper()
        h_abbr = (g.get("home_abbr") or g.get("home", ""))[:4].upper()
        lab_f = _font(min(24, max(16, nm_sz - 6)), True)
        lab = "★ ALPEREN ŞENGÜN"
        name_w = 300 if not hl else int(W // 2 - 100 - d.textlength(lab, font=lab_f) / 2 - 18)
        logos = _logo_pair(logo_fn, g)
        if two_line and logos:  # kısaltma yerine takım logosu
            ls = int(row_h * 0.58)
            for lg, cx, name, x, anc in ((logos[0], 100 + ls / 2, g.get("away_full") or g.get("away", ""), 100, "lm"),
                                         (logos[1], W - 100 - ls / 2, g.get("home_full") or g.get("home", ""), W - 100, "rm")):
                takim_logo.paste(img, lg, cx, cy - int(row_h * 0.13), ls)
                nm, nf = _fit(d, name, nm_sz, name_w, bold=True)
                d.text((x, cy + int(row_h * 0.33)), nm, font=nf, fill=WHITE, anchor=anc)
        elif two_line:
            d.text((100, cy - int(row_h * 0.14)), a_abbr, font=_font(ab_sz, True), fill=WHITE, anchor="lm")
            an, af = _fit(d, g.get("away_full") or g.get("away", ""), nm_sz, name_w, bold=False)
            d.text((100, cy + int(row_h * 0.22)), an, font=af, fill=MUTED, anchor="lm")
            d.text((W - 100, cy - int(row_h * 0.14)), h_abbr, font=_font(ab_sz, True), fill=WHITE, anchor="rm")
            hn, hf = _fit(d, g.get("home_full") or g.get("home", ""), nm_sz, name_w, bold=False)
            d.text((W - 100, cy + int(row_h * 0.22)), hn, font=hf, fill=MUTED, anchor="rm")
        else:
            ls = int(row_h * 0.78) if logos else 0
            if logos:
                takim_logo.paste(img, logos[0], 92 + ls / 2, cy, ls)
                takim_logo.paste(img, logos[1], W - 92 - ls / 2, cy, ls)
            an, af = _fit(d, g.get("away") or a_abbr, 32, 300 - ls)
            d.text((100 + ls + (4 if ls else 0), cy), an, font=af, fill=WHITE, anchor="lm")
            hn, hf = _fit(d, g.get("home") or h_abbr, 32, 300 - ls)
            d.text((W - 100 - ls - (4 if ls else 0), cy), hn, font=hf, fill=WHITE, anchor="rm")
        # Orta: TSİ saat hapı ve @
        tf = _font(int(min(60, max(26, 30 * k))), True)
        tt = str(g.get("tr_time", "")) or "--:--"
        tw = int(d.textlength(tt, font=tf)) + 40
        th = int(tf.size * 1.5)
        ty = cy - (th // 2 if not two_line else int(row_h * 0.16) + th // 2)
        d.rounded_rectangle([(W // 2 - tw // 2, ty), (W // 2 + tw // 2, ty + th)], radius=th // 2, fill=accent)
        d.text((W // 2, ty + th // 2), tt, font=tf, fill=text_on(accent), anchor="mm")
        if two_line and hl:
            # Vurgulu maçta "@" yerine Türk oyuncu etiketi
            d.text((W // 2, cy + int(row_h * 0.22)), lab, font=lab_f, fill=GOLD, anchor="mm")
        elif two_line:
            d.text((W // 2, cy + int(row_h * 0.22)), "@", font=_font(nm_sz + 4, True), fill=DIM, anchor="mm")

    # Yayıncı şeridi (2026-27: NBA = S Sport)
    sy = footer_top - strip_h - 8
    d.rounded_rectangle([(64, sy), (W - 64, sy + strip_h)], radius=20, fill=CARD_ALT)
    info = "Yayın: S Sport  •  Tüm saatler TSİ"
    d.text((W // 2, sy + strip_h // 2), info, font=_font(26, True), fill=MUTED, anchor="mm")

    # Altlık
    fy = Hh - (300 if story else 112)
    d.line([(64, fy), (W - 64, fy)], fill=LINE, width=2)
    if not story:
        d.rounded_rectangle([(64, fy + 26), (114, fy + 76)], radius=10, fill=accent)
        d.text((89, fy + 51), "MÖ", font=_font(22, True), fill=text_on(accent), anchor="mm")
        d.text((130, fy + 51), HANDLE, font=_font(28, True), fill=WHITE, anchor="lm")
    d.text((W - 64, fy + 51), "Veri: ESPN", font=_font(24), fill=MUTED, anchor="rm")
    img.save(out_path, format="JPEG", comment=kart_anim.comment(rows_boxes), **kalite.JPEG)
    return out_path
