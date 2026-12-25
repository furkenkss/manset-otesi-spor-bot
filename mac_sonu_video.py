# -*- coding: utf-8 -*-
"""Animasyonlu maç sonu videosu (furkan 25.12.2026: "dümdüz paylaşım, logo yok animasyon yok, sayfayı ucuz gösteriyor").

Dört büyüklerin maç sonucu (gönderi = Reels ve Story) bu sahneyle çıkar: takım renklerinde zemin, iki taraftan gelen
büyük kulüp logoları, her gole ayrı animasyonlu sahne (gol_sahnesi.py), sonda skor, golcü listesi, kazanan yazısı ve
konfeti, veri varsa maç istatistikleri. Yalnız kendi çizimimiz; ağ çağrısı yok (logolar çağırandan gelir).
Skor, golcü ve dakikalar verilen veriden yazılır, hiçbiri uydurulmaz. Gol listesi yoksa skor doğrudan sayılır.
"""
from __future__ import annotations

import colorsys
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import data_reels as dr
import gol_sahnesi
import kalite
import takim_logo
import tr_names

W, H, FPS = dr.W, dr.H, dr.FPS
GOLD = (250, 204, 21)
INK = (7, 11, 22)

INTRO = 1.8            # logoların geldiği açılış
GOAL_SEC = 3.3         # gol sahnesi (çok gollü maçta kısalır)
GOAL_MIN = 2.3
GOAL_SPAN = 26.0       # gol sahnelerinin toplamı bu süreyi aşınca kısalır
WIPE = 0.22            # sahne geçişi
HOLD = 4.0             # maç sonu ekranı
STATS_HOLD = 3.6       # istatistik ekranı

LOGO_D = 340           # logo diski
LOGO_Y = 560
SCORE_Y = 935
PANEL_Y = 1190
PANEL_END = 1478       # Reels arayüzü altı kapatır


def _timing(n_goals: int) -> tuple[float, float]:
    """(gol sahnesi süresi, maç sonu ekranının başladığı an)."""
    gap = max(GOAL_MIN, min(GOAL_SEC, GOAL_SPAN / max(1, n_goals)))
    return gap, INTRO + gap * n_goals if n_goals else 2.4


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
        g["t"] = INTRO + i * gap      # sahnenin başı
        g["rt"] = t_final + 0.12 * i  # maç sonu ekranındaki golcü satırı
        g["name"] = str(g.get("player", "") or "").strip()
    # İstatistik golcülerin yerine sonradan açılır; ilk yarı/penaltı golcü varsa sonuç yazısının altında tek satır
    detail_line = "   •   ".join(f"{tr_names.tr_upper(k)} {v}" for k, v in details) if gl else ""
    panel_y = PANEL_Y + (44 if detail_line else 0)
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
    halo = {s: dr._glow_mask(300) for s in crests}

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

    # golcü satırları: her takımda oyuncu başına bir satır, dakikalar geldikçe eklenir
    rows: dict = {"home": [], "away": []}
    for g in gl:
        name = g["name"] or "Gol"
        row = next((r for r in rows[g["side"]] if r["name"] == name), None)
        if row is None:
            row = {"name": name, "goals": []}
            rows[g["side"]].append(row)
        row["goals"].append(g)
    n_rows = max(len(rows["home"]), len(rows["away"]), 1)
    row_h = min(92.0, (PANEL_END - panel_y - 24) / n_rows)
    name_sz = min(34, int(row_h * 0.42))

    rnd = random.Random(f"{home}{away}{hs}{as_}")
    winner = "home" if hs > as_ else ("away" if as_ > hs else "")
    if not winner and verdict.endswith("PENALTILARLA KAZANDI"):
        winner = "home" if verdict.startswith(tr_names.tr_upper(home)) else "away"
    conf_cols = [colors[winner], (255, 255, 255), GOLD] if winner else []
    confetti = [(rnd.uniform(0, W), rnd.uniform(-900, -20), rnd.uniform(420, 820), rnd.uniform(8, 20),
                 rnd.uniform(0, 6.28), rnd.choice(conf_cols)) for _ in range(130)] if conf_cols else []

    def logo_layer(im, t):
        for side in ("home", "away"):
            start = 0.05 if side == "home" else 0.2
            a = dr._ease(dr._seg(t, start, 0.55))
            if a <= 0:
                continue
            off = (1 - dr._bounce(dr._seg(t, start, 0.7))) * 560
            cx = xs[side] + (-off if side == "home" else off)
            scale = 1.0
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
            y = 778 - (len(lines) - 1) * size * 0.55
            for ln in lines:
                dr._text(d, (xs[side], y + (1 - a) * 24), ln, f, (255, 255, 255), a, anchor="mm")
                y += size * 1.12

    def score_layer(im, d, t):
        a = dr._ease(dr._seg(t, 0.55, 0.45))
        if a <= 0:
            return
        for side, final in (("home", hs), ("away", as_)):
            if gl:
                val = final if t >= t_final else 0
                last = t_final if final else None
            else:
                val = int(round(final * dr._ease(dr._seg(t, 1.1, 0.8))))
                last = 1.9 if final and t >= 1.9 else None
            pop = 1.0
            if last is not None and 0 <= t - last < 0.45:
                pop = 1 + 0.35 * (1 - (t - last) / 0.45)
            col = (255, 255, 255)
            if t >= t_final and winner and side != winner:
                col = (148, 163, 184)
            x = W // 2 + (-170 if side == "home" else 170)
            f = dr._font(int(240 * pop), True)
            d.text((x + 6, SCORE_Y + 8), str(val), font=f, fill=INK, anchor="mm")
            d.text((x, SCORE_Y), str(val), font=f, fill=col, anchor="mm")
        dr._rr(im, W // 2 - 34, SCORE_Y - 9, W // 2 + 34, SCORE_Y + 9, 9, (148, 163, 184), a)

    def status_layer(im, d, t):
        if t < t_final:
            f = dr._font(40, True)
            a = dr._ease(dr._seg(t, 0.8, 0.4))
            dr._text(d, (W // 2, 1128), "GOLLER GELİYOR" if gl else "", f, GOLD, a, anchor="mm")
            return
        if t >= t_final:
            p = dr._bounce(dr._seg(t, t_final, 0.45))
            f = dr._font(int(38 * max(0.3, p)), True)
            head = "MAÇ SONU"
            half = d.textlength(head, font=f) / 2 + 34
            dr._rr(im, W / 2 - half, 1060, W / 2 + half, 1122, 31, accent)
            d.text((W // 2, 1091), head, font=f, fill=dr._text_on(accent), anchor="mm")
            if verdict:
                a = dr._ease(dr._seg(t, t_final + 0.25, 0.4))
                vf, vl, _ = dr._fit_text(verdict, W - 160, 46, 28, True, 1)
                dr._text(d, (W // 2, 1155 + (1 - a) * 20), vl[0], vf, GOLD, a, anchor="mm")
            if detail_line:
                lf, ll, _ = dr._fit_text(detail_line, W - 160, 30, 20, True, 1)
                dr._text(d, (W // 2, 1208), ll[0], lf, (226, 232, 240), dr._ease(dr._seg(t, t_final + 0.4, 0.4)),
                         anchor="mm")

    def goals_panel(im, d, t, alpha):
        for side in ("home", "away"):
            x0, x1 = (60, W // 2 - 14) if side == "home" else (W // 2 + 14, W - 60)
            if not rows["away" if side == "home" else "home"]:  # tek takım attıysa liste ortada ve geniş
                x0, x1 = 190, W - 190
            y = panel_y + 12
            for r in rows[side]:
                seen = [g for g in r["goals"] if t >= g["rt"]]
                if not seen:
                    continue
                a = dr._ease(dr._seg(t, seen[0]["rt"], 0.35)) * alpha
                off = (1 - dr._ease(dr._seg(t, seen[0]["rt"], 0.35))) * (-80 if side == "home" else 80)
                h = row_h - 8
                dr._rr(im, x0 + off, y, x1 + off, y + h, 16, (15, 23, 42), 0.86 * a)
                dr._rr(im, x0 + off if side == "home" else x1 + off - 10, y,
                       x0 + off + 10 if side == "home" else x1 + off, y + h, 5, colors[side], a)
                mins = ", ".join(str(g.get("minute", "")) + (" P" if "pen" in str(g.get("tag", "")) else "")
                                 + (" KK" if "k.k" in str(g.get("tag", "")) else "") for g in seen)
                nf, nl, _ = dr._fit_text(r["name"], x1 - x0 - 44, name_sz, 18, True, 1)
                mf, ml, _ = dr._fit_text(("HAT-TRICK • " if len(seen) >= 3 else "") + mins, x1 - x0 - 44,
                                         int(name_sz * 0.82), 15, True, 1)
                tx = x0 + off + 28
                dr._text(d, (tx, y + h * 0.32), nl[0], nf, (255, 255, 255), a, anchor="lm")
                dr._text(d, (tx, y + h * 0.72), ml[0], mf, GOLD if len(seen) >= 3 else (148, 163, 184), a, anchor="lm")
                y += row_h

    def extra_panel(im, d, t):
        a0 = dr._ease(dr._seg(t, t_extra, 0.5))
        dr._rr(im, 60, PANEL_Y, W - 60, PANEL_END, 24, (15, 23, 42), 0.9 * a0)
        items = stat_rows or details
        pitch = (PANEL_END - PANEL_Y - 16) / len(items)
        for i, item in enumerate(items):
            a = dr._ease(dr._seg(t, t_extra + 0.15 * i, 0.45))
            if a <= 0:
                continue
            cy = PANEL_Y + 8 + pitch * i + pitch / 2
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

    scenes = []
    tally, counts = {"home": 0, "away": 0}, {}
    for i, g in enumerate(gl):
        tally[g["side"]] += 1
        key = (g["side"], g["name"])
        counts[key] = counts.get(key, 0) + 1
        scenes.append(gol_sahnesi.Scene(g, (tally["home"], tally["away"]), home, away, colors[g["side"]], crests,
                                        counts[key], i + 1, len(gl), gap, brand["handle"], str(competition or "")))

    def screen(t: float) -> Image.Image:
        if scenes and INTRO <= t < t_final:
            i = min(len(scenes) - 1, int((t - INTRO) / gap))
            return scenes[i].frame(t - gl[i]["t"])
        return board(t)

    def frame(t: float) -> Image.Image:
        im = screen(t)
        # sahne geçişi: gol atacak (ya da son golü atan) takımın renginde eğik perde
        if scenes:
            for k, edge in enumerate([g["t"] for g in gl] + [t_final]):
                u = (t - edge) / WIPE
                if -1 < u < 1:
                    col = colors[gl[min(k, len(gl) - 1)]["side"]]
                    x = -W - 400 + (u + 1) / 2 * (2 * W + 800)
                    d = ImageDraw.Draw(im)
                    d.polygon([(x, 0), (x + W + 400, 0), (x + W, H), (x - 400, H)], fill=col)
                    break
        ImageDraw.Draw(im).rectangle([0, H - 10, int(W * min(1.0, (t + 1 / FPS) / duration)), H - 1], fill=accent)
        return im

    def board(t: float) -> Image.Image:
        """Açılış ve maç sonu ekranı."""
        im = base.copy()
        d = ImageDraw.Draw(im)
        logo_layer(im, t)
        name_layer(d, t)
        score_layer(im, d, t)
        status_layer(im, d, t)
        if t_extra is not None and t >= t_extra:
            extra_panel(im, d, t)
        else:
            goals_panel(im, d, t, 1.0)
        return im

    n = int(round(duration * FPS))
    dr._encode((frame(i / FPS) for i in range(n)), out_path, FPS, duration)
    if final_frame:
        frame(duration - 1 / FPS).save(final_frame, "JPEG", **kalite.JPEG)
    return Path(out_path)
