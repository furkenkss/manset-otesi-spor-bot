# -*- coding: utf-8 -*-
"""Animasyonlu maç sonu videosu (furkan 25.12.2026: "dümdüz paylaşım, logo yok animasyon yok, sayfayı ucuz gösteriyor").

Dört büyüklerin maç sonucu (gönderi = Reels ve Story) bu sahneyle çıkar: takım renklerinde zemin, iki taraftan gelen
büyük kulüp logoları, gol satırları beklemeden birer birer kayarak gelir ve skor onlarla artar (furkan 25.12), sonda kazanan yazısı ve konfeti,
veri varsa maç istatistikleri. Yalnız kendi çizimimiz; ağ çağrısı yok (logolar çağırandan gelir).
Skor, golcü ve dakikalar verilen veriden yazılır, hiçbiri uydurulmaz. Gol listesi yoksa skor doğrudan sayılır.
"""
from __future__ import annotations

import colorsys
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import data_reels as dr
import kalite
import takim_logo
import tr_names

W, H, FPS = dr.W, dr.H, dr.FPS
GOLD = (250, 204, 21)
INK = (7, 11, 22)

T_GOALS = 1.1          # ilk gol satırının geldiği an
STAG = 0.3             # goller beklemeden, seri halde gelir (kart_anim.py'deki liste gibi)
STAG_TOTAL = 2.7       # çok gollü maçta da hepsi en geç bu sürede başlar
SLIDE = 0.45
HOLD = 5.5             # maç sonu ekranı
STATS_HOLD = 3.6       # istatistik ekranı

LOGO_D = 270           # logo diski
LOGO_Y = 505
SCORE_Y = 830
PANEL_Y = 1085
PANEL_END = 1484       # Reels arayüzü altı kapatır


def _timing(n_goals: int) -> tuple[float, float]:
    """(goller arası süre, maç sonu anı)."""
    stag = min(STAG, STAG_TOTAL / max(1, n_goals - 1))
    return stag, T_GOALS + (stag * (n_goals - 1) if n_goals else 0.5) + SLIDE + 0.15


def duration_for(goals: list, stats: list | None = None, details: list | None = None) -> float:
    n = len([g for g in goals or [] if g.get("side") in ("home", "away")])
    extra = STATS_HOLD if (_stat_rows(stats) or (details and not n)) else 0.0
    return round(_timing(n)[1] + HOLD + extra, 1)


def _stat_rows(stats) -> list:
    rows = []
    for s in stats or []:
        try:
            label, h, a = s[0], str(s[1]).strip(), str(s[2]).strip()
        except (IndexError, TypeError):
            continue
        if h not in ("", "-") and a not in ("", "-"):
            rows.append((str(label), h, a))
    return rows[:4]


def _logo_color(logo: Image.Image | None, fallback: tuple) -> tuple:
    """Logodaki en baskın canlı renk; yoksa (siyah beyaz arma) fallback."""
    if logo is None:
        return fallback
    im = logo.convert("RGBA").resize((48, 48))
    score: dict = {}
    for r, g, b, a in im.getdata():
        if a < 200:
            continue
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if s < 0.45 or not 0.2 < l < 0.75:
            continue
        key = int(h * 18) % 18
        n, rs, gs, bs = score.get(key, (0, 0, 0, 0))
        score[key] = (n + 1, rs + r, gs + g, bs + b)
    if not score:
        return fallback
    n, rs, gs, bs = max(score.values())
    return (rs // n, gs // n, bs // n) if n >= 30 else fallback


def _colors(logos, home_color, away_color, accent) -> tuple[tuple, tuple]:
    silver = (203, 213, 225)
    hl, al = logos or (None, None)
    hc = dr._parse_color(home_color, None) if home_color else None
    ac = dr._parse_color(away_color, None) if away_color else None
    hc = dr._lighten(hc or _logo_color(hl, accent), 0.3)
    ac = dr._lighten(ac or _logo_color(al, silver), 0.3)
    if dr._cdist(hc, ac) < 110:  # iki takım aynı renkse deplasman ayrışsın
        ac = silver if dr._cdist(hc, silver) >= 110 else (96, 165, 250)
    return hc, ac


def _background(hc: tuple, ac: tuple, handle: str, note: str, accent: tuple) -> Image.Image:
    base = Image.new("RGB", (W, H), INK)
    q = 4
    glow = Image.new("RGB", (W // q, H // q), INK)
    d = ImageDraw.Draw(glow)
    w, h = W // q, H // q
    d.polygon([(0, 0), (int(w * 0.66), 0), (int(w * 0.34), h), (0, h)], fill=dr._mix(INK, hc, 0.42))
    d.polygon([(int(w * 0.66), 0), (w, 0), (w, h), (int(w * 0.34), h)], fill=dr._mix(INK, ac, 0.34))
    base.paste(glow.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BICUBIC))
    # üstte ve altta koyulaşma (yazılar okunsun)
    shade = Image.new("L", (1, H))
    for y in range(H):
        edge = max(0.0, 1 - y / 520, (y - 900) / 620)
        shade.putpixel((0, y), int(215 * min(1.0, edge)))
    base.paste(INK, (0, 0, W, H), shade.resize((W, H)))
    lines = Image.new("L", (W, H), 0)
    ld = ImageDraw.Draw(lines)
    ld.line([(int(W * 0.66), 0), (int(W * 0.34), H)], fill=60, width=5)
    ld.ellipse([W // 2 - 420, SCORE_Y - 420, W // 2 + 420, SCORE_Y + 420], outline=22, width=3)
    ld.ellipse([W // 2 - 600, SCORE_Y - 600, W // 2 + 600, SCORE_Y + 600], outline=14, width=3)
    base.paste((255, 255, 255), (0, 0, W, H), lines)
    d = ImageDraw.Draw(base)
    if note:
        d.text((W // 2, 1512), note, font=dr._font(22, False), fill=dr.GREY, anchor="mm")
    if handle:
        f = dr._font(34, True)
        tw = d.textlength(handle, font=f)
        x = (W - tw - 30) / 2
        dr._disc(base, x + 8, 1560, 8, accent)
        d.text((x + 30, 1560), handle, font=f, fill=(226, 232, 240), anchor="lm")
    return base


def _minute_key(g: dict) -> float:
    m = dr._parse_minute(g.get("minute", ""))
    return m if m is not None else 0.0


def render(out_path, home, away, home_score, away_score, competition, goals, brand, home_color=None,
           away_color=None, date_str="", source_note="Veri: ESPN", duration=None, stats=None, logos=None,
           details=None, verdict="", final_frame=None) -> Path:
    """Sessiz 1080x1920 video. details: [(etiket, değer)] istatistiği olmayan maçta (Kupa) ilk yarı/penaltı.
    verdict: sonuç yazısı (penaltı dahil, sports_cards.result_verdict). final_frame: son karenin yazılacağı yol."""
    brand = dr._check_brand(brand)
    accent = brand["accent"]
    home, away = str(home).strip(), str(away).strip()
    hs, as_ = int(home_score), int(away_score)
    gl = sorted((dict(g) for g in goals or [] if g.get("side") in ("home", "away")), key=_minute_key)
    if sum(g["side"] == "home" for g in gl) != hs or sum(g["side"] == "away" for g in gl) != as_:
        gl = []  # skoru tutmayan gol listesi gösterilmez
    stat_rows = _stat_rows(stats)
    details = [] if stat_rows else [(k, v) for k, v in details or [] if k != "Maç sonu"][:3]
    duration = float(duration or duration_for(gl, stats, details))
    gap, t_final = _timing(len(gl))
    for i, g in enumerate(gl):
        g["t"] = T_GOALS + i * gap
        g["name"] = str(g.get("player", "") or "").strip()
    # İstatistik golcülerin yerine sonradan açılır; ilk yarı/penaltı golcü varsa sonuç yazısının altında tek satır
    detail_line = "   •   ".join(f"{tr_names.tr_upper(k)} {v}" for k, v in details) if gl else ""
    panel_y = PANEL_Y + (10 if detail_line else 0)
    t_extra = t_final + HOLD if (stat_rows or (details and not gl)) else None

    hc, ac = _colors(logos, home_color, away_color, accent)
    colors = {"home": hc, "away": ac}
    base = _background(hc, ac, brand["handle"], source_note, accent)
    hx, ax = 270, W - 270
    xs = {"home": hx, "away": ax}
    crests = {}
    for side, team, i in (("home", home, 0), ("away", away, 1)):
        logo = logos[i] if logos and logos[i] is not None else takim_logo.initials_logo(team)
        crests[side] = takim_logo.crest(logo, LOGO_D)
    halo = {s: dr._glow_mask(240) for s in crests}

    # sabit üst yazılar
    d0 = ImageDraw.Draw(base)
    comp = tr_names.tr_upper(str(competition or ""))
    cf, cl, _ = dr._fit_text(comp, W - 220, 36, 24, True, 1)
    cw = int(d0.textlength(cl[0], font=cf)) + 72
    dr._rr(base, (W - cw) / 2, 232, (W + cw) / 2, 304, 36, (255, 255, 255))
    d0.text((W // 2, 268), cl[0], font=cf, fill=INK, anchor="mm")
    if date_str:
        d0.text((W // 2, 340), str(date_str), font=dr._font(28, False), fill=(203, 213, 225), anchor="mm")

    names = {}
    for side, team in (("home", home), ("away", away)):
        f, lines, size = dr._fit_text(tr_names.tr_upper(team), 440, 52, 30, True, 2)
        names[side] = (f, lines, size)

    # her gol ayrı satır: dakika, arma, golcü, o anki skor
    tally, counts = {"home": 0, "away": 0}, {}
    for g in gl:
        tally[g["side"]] += 1
        key = (g["side"], g["name"])
        counts[key] = counts.get(key, 0) + 1
        g["score"], g["nth"] = (tally["home"], tally["away"]), counts[key]
    row_h = min(100.0, (PANEL_END - panel_y) / max(1, len(gl)))
    minis = {s: c.resize((int(row_h * 0.72),) * 2, Image.Resampling.LANCZOS) for s, c in crests.items()}

    rnd = random.Random(f"{home}{away}{hs}{as_}")
    winner = "home" if hs > as_ else ("away" if as_ > hs else "")
    if not winner and verdict.endswith("PENALTILARLA KAZANDI"):
        winner = "home" if verdict.startswith(tr_names.tr_upper(home)) else "away"
    conf_cols = [colors[winner], (255, 255, 255), GOLD] if winner else []
    confetti = [(rnd.uniform(0, W), rnd.uniform(-900, -20), rnd.uniform(420, 820), rnd.uniform(8, 20),
                 rnd.uniform(0, 6.28), rnd.choice(conf_cols)) for _ in range(130)] if conf_cols else []

    def logo_layer(im, t):
        for side in ("home", "away"):
            a = dr._ease(dr._seg(t, 0.05 if side == "home" else 0.2, 0.55))
            if a <= 0:
                continue
            off = (1 - dr._bounce(dr._seg(t, 0.05 if side == "home" else 0.2, 0.7))) * 560
            cx = xs[side] + (-off if side == "home" else off)
            scale = 1.0
            for g in gl:  # gol atan takımın arması büyür
                if g["side"] == side and 0 <= t - g["t"] < 0.3:
                    scale = 1 + 0.08 * math.sin(math.pi * (t - g["t"]) / 0.3)
            if side == winner and t >= t_final:
                scale = 1.06 + 0.035 * math.sin((t - t_final) * 4)
            strength = 0.75 if (side == winner and t >= t_final) else 0.4
            dr._paste_c(im, colors[side], halo[side], cx, LOGO_Y, strength * a)
            size = int(LOGO_D * scale)
            c = crests[side] if size == LOGO_D else crests[side].resize((size, size), Image.Resampling.BILINEAR)
            dr._disc(im, cx, LOGO_Y, size / 2 + 9, colors[side], a)
            im.paste(c, (int(cx - size / 2), int(LOGO_Y - size / 2)), c)

    def name_layer(d, t):
        a = dr._ease(dr._seg(t, 0.45, 0.5))
        for side in ("home", "away"):
            f, lines, size = names[side]
            y = 692 - (len(lines) - 1) * size * 0.55
            for ln in lines:
                dr._text(d, (xs[side], y + (1 - a) * 24), ln, f, (255, 255, 255), a, anchor="mm")
                y += size * 1.12

    def score_layer(im, d, t):
        a = dr._ease(dr._seg(t, 0.55, 0.45))
        if a <= 0:
            return
        for side, final in (("home", hs), ("away", as_)):
            if gl:
                done = [g for g in gl if g["side"] == side and t >= g["t"]]
                val, last = len(done), (done[-1]["t"] if done else None)
            else:
                val = int(round(final * dr._ease(dr._seg(t, T_GOALS - 0.4, 0.8))))
                last = T_GOALS + 0.4 if final and t >= T_GOALS + 0.4 else None
            pop = 1.0
            if last is not None and 0 <= t - last < 0.45:
                pop = 1 + 0.35 * (1 - (t - last) / 0.45)
            col = (255, 255, 255)
            if t >= t_final and winner and side != winner:
                col = (148, 163, 184)
            x = W // 2 + (-170 if side == "home" else 170)
            f = dr._font(int(190 * pop), True)
            d.text((x + 6, SCORE_Y + 8), str(val), font=f, fill=INK, anchor="mm")
            d.text((x, SCORE_Y), str(val), font=f, fill=col, anchor="mm")
        dr._rr(im, W // 2 - 34, SCORE_Y - 9, W // 2 + 34, SCORE_Y + 9, 9, (148, 163, 184), a)

    def status_layer(im, d, t):
        if t < t_final:
            return
        p = dr._bounce(dr._seg(t, t_final, 0.45))
        f = dr._font(int(32 * max(0.3, p)), True)
        head = "MAÇ SONU"
        half = d.textlength(head, font=f) / 2 + 30
        dr._rr(im, W / 2 - half, 927, W / 2 + half, 977, 25, accent)
        d.text((W // 2, 952), head, font=f, fill=dr._text_on(accent), anchor="mm")
        if verdict:
            a = dr._ease(dr._seg(t, t_final + 0.2, 0.4))
            vf, vl, _ = dr._fit_text(verdict, W - 160, 44, 28, True, 1)
            dr._text(d, (W // 2, 1014 + (1 - a) * 20), vl[0], vf, GOLD, a, anchor="mm")
        if detail_line:
            lf, ll, _ = dr._fit_text(detail_line, W - 160, 28, 20, True, 1)
            dr._text(d, (W // 2, 1060), ll[0], lf, (226, 232, 240), dr._ease(dr._seg(t, t_final + 0.35, 0.4)),
                     anchor="mm")

    def goals_panel(im, d, t):
        h = int(row_h - 8)
        for i, g in enumerate(gl):
            e = dr._ease(dr._seg(t, g["t"], SLIDE))
            if t < g["t"]:
                continue
            x0, y = 60 + int((1 - e) * 220), int(panel_y + i * row_h)  # sağdan kayarak
            x1 = x0 + W - 120
            side = g["side"]
            dr._rr(im, x0, y, x1, y + h, 18, (20, 30, 52), e)
            dr._rr(im, x0, y, x0 + 10, y + h, 5, colors[side], e)
            cy = y + h / 2
            dr._text(d, (x0 + 122, cy), str(g.get("minute", "")), dr._font(min(36, int(h * 0.46)), True), GOLD, e,
                     anchor="rm")
            c = minis[side]
            im.paste(c, (x0 + 142, int(cy - c.height / 2)), c.getchannel("A").point(lambda v: int(v * e)))
            tag = str(g.get("tag", "") or "")
            name = (g["name"] or "Gol") + (" (P)" if "pen" in tag else "") + (" (KK)" if "k.k" in tag else "")
            sub = []
            if g.get("assist") and g["assist"] != g["name"] and "k.k" not in tag:
                sub.append(f"Asist: {g['assist']}")
            if g["nth"] >= 3 and "k.k" not in tag:
                sub.insert(0, "HAT-TRICK" if g["nth"] == 3 else f"{g['nth']}. GOLÜ")
            tx = x0 + 160 + c.width
            width = x1 - 180 - tx
            nf, nl, _ = dr._fit_text(name, width, min(38, int(h * 0.48)), 18, True, 1)
            two = bool(sub) and h >= 58
            dr._text(d, (tx, y + h * (0.34 if two else 0.5)), nl[0], nf, (255, 255, 255), e, anchor="lm")
            if two:
                sf, sl, _ = dr._fit_text("  •  ".join(sub), width, min(24, int(h * 0.28)), 15, True, 1)
                dr._text(d, (tx, y + h * 0.74), sl[0], sf, GOLD if g["nth"] >= 3 else (148, 163, 184), e,
                         anchor="lm")
            sf2 = dr._font(min(46, int(h * 0.56)), True)
            for k, sx, anchor in ((0, x1 - 100, "rm"), (1, x1 - 60, "lm")):
                mine = (side == "home") == (k == 0)
                dr._text(d, (sx, cy), str(g["score"][k]), sf2, (255, 255, 255) if mine else (100, 116, 139), e,
                         anchor=anchor)
            dr._text(d, (x1 - 80, cy), "-", sf2, (100, 116, 139), e, anchor="mm")

    def extra_panel(im, d, t):
        a0 = dr._ease(dr._seg(t, t_extra, 0.5))
        dr._rr(im, 60, panel_y, W - 60, PANEL_END, 24, (15, 23, 42), 0.9 * a0)
        items = stat_rows or details
        pitch = (PANEL_END - panel_y - 16) / len(items)
        for i, item in enumerate(items):
            a = dr._ease(dr._seg(t, t_extra + 0.15 * i, 0.45))
            if a <= 0:
                continue
            cy = panel_y + 8 + pitch * i + pitch / 2
            vf = dr._font(34, True)
            lf = dr._font(24, True)
            if stat_rows:
                label, hv, av = item
                try:
                    hn, an = float(hv.strip("%").replace(",", ".")), float(av.strip("%").replace(",", "."))
                except ValueError:
                    hn = an = 1.0
                share = hn / ((hn + an) or 1.0)
                dr._text(d, (96, cy - 8), hv, vf, (255, 255, 255), a, anchor="lm")
                dr._text(d, (W - 96, cy - 8), av, vf, (255, 255, 255), a, anchor="rm")
                dr._text(d, (W // 2, cy - 10), tr_names.tr_upper(label), lf, (203, 213, 225), a, anchor="mm")
                x0, x1, by = 96, W - 96, min(cy + 18, cy + pitch / 2 - 8)
                mid = x0 + (x1 - x0) * (0.5 + (share - 0.5) * a)
                dr._rr(im, x0, by, mid - 4, by + 10, 5, colors["home"], a)
                dr._rr(im, mid + 4, by, x1, by + 10, 5, colors["away"], a)
            else:
                label, val = item
                dr._text(d, (100, cy), tr_names.tr_upper(label), dr._font(32, True), (203, 213, 225), a, anchor="lm")
                dr._text(d, (W - 100, cy), str(val), dr._font(46, True), (255, 255, 255), a, anchor="rm")

    def frame(t: float) -> Image.Image:
        im = base.copy()
        d = ImageDraw.Draw(im)
        for g in gl:  # gol anında takım renginde kısa parlama
            if 0 <= t - g["t"] < 0.2:
                im = Image.blend(im, Image.new("RGB", (W, H), colors[g["side"]]), 0.12 * (1 - (t - g["t"]) / 0.2))
                d = ImageDraw.Draw(im)
        if confetti and t >= t_final:
            el = t - t_final
            for x, y, v, s, ph, col in confetti:
                py = y + v * el
                if -20 < py < H and not 190 < py < 360:  # üstteki turnuva adı kapanmasın
                    px = x + 34 * math.sin(ph + el * 3)
                    sw = s * abs(math.cos(ph + el * 6)) + 3
                    d.rectangle([px, py, px + sw, py + s * 1.5], fill=col)
        logo_layer(im, t)
        name_layer(d, t)
        score_layer(im, d, t)
        status_layer(im, d, t)
        if t_extra is not None and t >= t_extra:
            extra_panel(im, d, t)
        else:
            goals_panel(im, d, t)
        d.rectangle([0, H - 10, int(W * min(1.0, (t + 1 / FPS) / duration)), H - 1], fill=accent)
        return im

    n = int(round(duration * FPS))
    dr._encode((frame(i / FPS) for i in range(n)), out_path, FPS, duration)
    if final_frame:
        frame(duration - 1 / FPS).save(final_frame, "JPEG", **kalite.JPEG)
    return Path(out_path)
