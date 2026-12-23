"""Animasyonlu "en değerli 20 takım" Reels'i (furkan'ın isteği 23.12.2026: Transfermarkt listesine benzer, animasyonlu).

Yalnız elle: workflow `mode=en_degerli` (canlı ya da dry_run). Takımlar kadro değeri yüksekliğinde kule olur, kamera
20. sıradan zirveye gider, sonunda kaydetmelik tam liste gelir. Veri `content_bank/takim_degerleri.json`: yeni liste
gelince değerlerle birlikte `key` de değişir (aynı `key` ikinci kez paylaşılmaz). Sayı uydurulmaz, dosyadaki yazılır.
Fotoğraf ve Transfermarkt tasarımı kullanılmaz; kaynak adı videoda ve açıklamada yazar. Logosu inmeyen takım varsa video çıkmaz.
"""
from __future__ import annotations

import json
import random
from collections import Counter
from datetime import datetime

import numpy as np
from PIL import Image, ImageDraw

import shorts_oyun as so
import takim_logo

DATA_PATH = so.ROOT / "content_bank" / "takim_degerleri.json"
STATE_KEY = "deger_siralamasi"
OUTRO = "Transferler, değerler ve maç sonuçları her gün burada"
COUNT = 20
MEDALS = ((255, 205, 70), (205, 214, 228), (222, 150, 92))

GROUND, SCALE = 1370, 800 / 1500   # kulelerin tabanı; 1 milyon € kaç piksel (sıfırdan başlar, oran doğru)
SLOT, TOWER, LOGO = 262, 222, 176
FOCUS_X = 640                      # sıradaki kulenin ekrandaki yeri
HOOK = 2.0
TABLE_LEN = 7.0


def load(path=DATA_PATH) -> dict:
    """Listeyi okur; eksik, tekrarlı ya da sırası bozuk veriyle video yapılmaz (ValueError)."""
    d = json.loads(path.read_text(encoding="utf-8"))
    teams = d["takimlar"]
    vals = [t["deger"] for t in teams]
    if len(teams) != COUNT or len({t["ad"] for t in teams}) != COUNT:
        raise ValueError(f"Listede {COUNT} farklı takım olmalı")
    if any(type(v) is not int or not 0 < v <= 1500 for v in vals) or vals != sorted(vals, reverse=True):
        raise ValueError("Değerler büyükten küçüğe, milyon € cinsinden tam sayı (en çok 1500) olmalı")
    if not d.get("key") or not d.get("kaynak"):
        raise ValueError("key ve kaynak boş olamaz")
    return d


def value_parts(mn: float) -> tuple[str, str]:
    """1490 -> ('1,49', 'milyar €'); 842 -> ('842', 'milyon €')"""
    if round(mn) >= 1000:
        return f"{mn / 1000:.2f}".replace(".", ","), "milyar €"
    return str(round(mn)), "milyon €"


def facts(teams: list) -> tuple[str, str]:
    league, n = Counter(t["lig"] for t in teams).most_common(1)[0]
    return f"{league}: {n} takım", f"1 milyar € üstü: {sum(t['deger'] >= 1000 for t in teams)} takım"


def posted(data: dict, key: str) -> bool:
    return key in ((data.get(STATE_KEY) or {}).get("done") or [])


def mark_done(data: dict, now_tr: datetime, key: str) -> None:
    """Yalnız yayın başarılıysa."""
    st = data.setdefault(STATE_KEY, {})
    st["done"] = ((st.get("done") or []) + [key])[-50:]
    st["last"] = now_tr.strftime("%Y-%m-%d")


def caption(d: dict) -> str:
    teams = d["takimlar"]
    a, b = teams[0], teams[1]
    league, n = Counter(t["lig"] for t in teams).most_common(1)[0]
    rows = "\n".join(f"{i}. {t['ad']}: {' '.join(value_parts(t['deger']))}" for i, t in enumerate(teams, 1))
    return (f"Dünyanın en değerli kadrosu {a['ad']}: {' '.join(value_parts(a['deger']))}.\n\n"
            f"{b['ad']} yaklaşık {a['deger'] - b['deger']} milyon € farkla ikinci sırada. "
            f"İlk {COUNT}'de {league} {n} takımla başı çekiyor.\n\n{rows}\n\nVeri: {d['kaynak']}\n\n"
            "#TransferHaberleri #PremierLig #LaLiga #Futbol #ManşetÖtesiSpor")


# ---------------------------------------------------------------- zaman çizelgesi
def clock() -> tuple[list, float, float]:
    """Her kulenin (20. -> 1.) odağa geldiği an, listenin geldiği an, toplam süre. Zirveye yaklaştıkça yavaşlar."""
    times, t = [], HOOK + .45
    for k in range(COUNT):
        times.append(t)
        rank = COUNT - k
        t += .5 if rank > 11 else .72 if rank > 4 else 1.2
    table = times[-1] + 2.9
    return times, table, table + TABLE_LEN


def _camera(times: list, dur: float):
    """Kule sırası olarak kamera konumu; duraksız kaysın diye yumuşatılır."""
    n = int(dur * so.FPS) + 2
    raw = np.interp(np.arange(n) / so.FPS, times, np.arange(COUNT))
    pad, win = 12, np.hanning(27)[1:-1]
    smooth = np.convolve(np.pad(raw, pad, mode="edge"), win / win.sum(), "valid")
    return lambda t: float(smooth[min(n - 1, int(round(t * so.FPS)))])


def _tower(team: dict, rank: int) -> Image.Image:
    """Tam boy kule. Kendi renginde, üstte ikinci renk şapka; yazılar her karede üstüne çizilir."""
    main, trim = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in team["renk"])
    h = round(team["deger"] * SCALE)
    k = np.linspace(1.0, .62, h)[:, None, None] * np.linspace(1.06, .86, TOWER)[None, :, None]
    img = Image.fromarray(np.clip(np.array(main) * k, 0, 255).astype("uint8"))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, TOWER, 13], fill=MEDALS[rank - 1] if rank <= 3 else trim)
    d.rectangle([0, 0, 5, h], fill=so._mix(trim, main, .6))
    ink = so.DARK if .3 * main[0] + .59 * main[1] + .11 * main[2] > 150 else so.WHITE
    img.info["ink"] = ink
    return img


def _name_lines(name: str) -> list:
    return name.split(" ") if len(name) > 11 and " " in name else [name]


def scene(d: dict, logos: list) -> tuple:
    teams = d["takimlar"]
    order = list(range(COUNT))[::-1]            # k. kule -> listedeki sıra
    times, table_t, dur = clock()
    cam = _camera(times, dur)
    towers = [_tower(teams[i], i + 1) for i in order]
    big = [takim_logo.crest(logos[i], LOGO) for i in order]
    grid = [takim_logo.crest(lg, 148) for lg in logos]
    mini = [takim_logo.crest(lg, 48) for lg in logos]
    fact = facts(teams)

    glows = [(120, 420, 460, (40, 60, 170)), (980, 1250, 500, (16, 120, 110))]
    base = so._background((8, 12, 32), (16, 24, 58), glows)
    source = f"Veri: {d['kaynak']}"

    city = base.copy()                          # kule sahnesinin değişmeyen katmanı
    cd = ImageDraw.Draw(city)
    so._text(cd, 540, 190, "EN DEĞERLİ 20 TAKIM", 74)
    so._text(cd, 540, 262, "Kadro değerine göre", 40, so.YELLOW, "Bold")
    cd.rectangle([0, GROUND, so.W, so.H], fill=(9, 13, 32))
    cd.rectangle([0, GROUND, so.W, GROUND + 4], fill=(70, 86, 150))
    so._text(cd, 540, 1545, source, 32, so.MUTED, "SemiBold")

    # Kapanış listesi: sayfa düzeni sabit, satırlar kayarak gelir
    y0, row_h, x0, x1 = 384, 56, 40, 925  # sağ alttaki beğeni/yorum düğmeleri değerleri kapatmasın
    board = base.copy()
    bd = ImageDraw.Draw(board)
    so._text(bd, 540, 178, "EN DEĞERLİ 20 TAKIM", 74)
    for cx, txt in ((272, fact[0]), (808, fact[1])):
        bd.rounded_rectangle([cx - 232, 250, cx + 232, 322], 24, fill=(28, 38, 84))
        so._text(bd, cx, 286, txt, 33, so.YELLOW, "Bold", maxw=430)
    so._text(bd, 540, 1545, source, 32, so.MUTED, "SemiBold")
    rows = []
    for i, team in enumerate(teams):
        r = Image.new("RGB", (x1 - x0, row_h - 6), (20, 28, 64) if i % 2 else (25, 34, 76))
        rd = ImageDraw.Draw(r)
        rd.rectangle([0, 0, int((x1 - x0) * team["deger"] / teams[0]["deger"]), row_h], fill=(38, 54, 120))
        mid = (row_h - 6) // 2
        hue = MEDALS[i] if i < 3 else so.WHITE
        rd.rectangle([0, 0, 7, row_h], fill=MEDALS[i] if i < 3 else (90, 108, 180))
        so._text(rd, 44, mid, str(i + 1), 32, hue, "ExtraBold")
        r.paste(mini[i], (80, mid - 24), mini[i])
        so._text(rd, 146, mid, team["ad"], 34, hue, "Bold", maxw=480, anchor="lm")
        so._text(rd, x1 - x0 - 22, mid, " ".join(value_parts(team["deger"])), 34, hue, "ExtraBold", maxw=300, anchor="rm")
        rows.append(r)

    rng = random.Random(7)
    confetti = [(rng.uniform(0, so.W), rng.uniform(-900, -20), rng.uniform(420, 760), rng.uniform(0, 6.3), rng.choice(
        (*MEDALS, so.WHITE, (108, 171, 221)))) for _ in range(110)]

    def hook(t: float) -> Image.Image:
        img = base.copy()
        dr = ImageDraw.Draw(img)
        out = so._ease((t - HOOK + .35) / .35)
        for j, (txt, size, fill) in enumerate((("DÜNYANIN EN DEĞERLİ", 88, so.WHITE), ("20 TAKIMI", 168, so.YELLOW))):
            so._text(dr, 540 - out * 1100 * (1 if j else -1), (330, 470)[j], txt, size, fill, maxw=940)
        so._text(dr, 540, 600 - out * 900, "Kadro değerine göre sıralama", 42, so.MUTED, "Bold")
        for i, g in enumerate(grid):
            z = so._back((t + .25 - i * .016) / .38) * (1 + .035 * np.sin(5 * t + i))
            size = int(148 * z)
            if size < 8:
                continue
            g2 = g.resize((size, size), Image.Resampling.BILINEAR)
            cx, cy = 540 + (i % 4 - 1.5) * 206, 750 + (i // 4) * 172
            cy += so._ease((t - HOOK + .5 - (i % 4) * .03) / .5) * 1300
            img.paste(g2, (int(cx - size / 2), int(cy - size / 2)), g2)
        return img

    def skyline(t: float) -> Image.Image:
        img = city.copy()
        dr = ImageDraw.Draw(img)
        c = cam(t)
        line = GROUND - round(1000 * SCALE)
        first = COUNT - 1 - sum(x["deger"] >= 1000 for x in teams)  # barajın altındaki son kule
        glow = so._ease((c - first + 1.2) / 1.2)
        for x in range(-int(c * SLOT) % 44 - 44, so.W, 44):  # 1 milyar € çizgisi kameraya göre akar
            dr.rectangle([x, line - 2, x + 24, line + 2], fill=so._mix(so.YELLOW, (60, 72, 130), glow))
        so._text(dr, 1046, line - 28, "1 MİLYAR €", 34, so._mix(so.YELLOW, (110, 124, 180), glow), "Bold", anchor="rm")
        champion = so._ease((t - times[-1] - .35) / .5)
        q = t - times[-1] - .3
        if q > 0:
            for x, y, v, ph, col in confetti:
                yy = y + v * q
                if 300 < yy < GROUND - 14:
                    xx, w = x + 26 * np.sin(ph + 3 * q), 4 + 7 * abs(np.cos(ph + 6 * q))
                    dr.rectangle([xx - w, yy - 6, xx + w, yy + 6], fill=col)
        for k in range(COUNT):
            x = FOCUS_X + (k - c) * SLOT - TOWER / 2 - champion * (FOCUS_X - 540)
            if not -SLOT < x < so.W:
                continue
            g = (t - times[k] + .5) / (.55 if k < COUNT - 3 else .95)
            if g <= 0:
                continue
            team, tw = teams[order[k]], towers[k]
            grow = so._ease(g)
            h = max(1, round(tw.height * grow))
            x = round(x)
            y = GROUND - h
            img.paste(tw.crop((0, 0, TOWER, h)) if h < tw.height else tw, (x, y))
            cx = x + TOWER // 2
            if h > 130:
                so._text(dr, cx, GROUND - 62, str(COUNT - k), 88, tw.info["ink"], maxw=TOWER - 30)
            if h > 240:
                num, unit = value_parts(team["deger"] * min(1, grow))
                so._text(dr, cx, y + 62, num, 74, tw.info["ink"], maxw=TOWER - 24)
                so._text(dr, cx, y + 118, unit, 36, tw.info["ink"], "Bold")
            z = so._back(g * 1.3)
            size = max(8, int(LOGO * z))
            lg = big[k] if size == LOGO else big[k].resize((size, size), Image.Resampling.BILINEAR)
            ly = y - 16 - size
            if k >= COUNT - 3:
                col = MEDALS[COUNT - 1 - k]
                dr.ellipse([cx - size // 2 - 9, ly - 9, cx + size // 2 + 9, ly + size + 9], fill=col)
            img.paste(lg, (cx - size // 2, ly), lg)
            for j, ln in enumerate(_name_lines(team["ad"])):
                so._text(dr, cx, GROUND + 42 + j * 42, ln, 38, so.WHITE, "ExtraBold", maxw=SLOT - 14)
        return img

    def listing(t: float) -> Image.Image:
        img = board.copy()
        for i, r in enumerate(rows):
            e = so._back((t - table_t - .15 - i * .045) / .4)
            if e > 0:
                img.paste(r, (int(x0 + (1 - e) * so.W * (1 if i % 2 else -1)), y0 + i * row_h))
        return img

    def frame(t: float) -> Image.Image:
        if t < HOOK:
            return hook(t)
        if t < table_t:
            return skyline(t)
        img = listing(t)
        cut = so._ease((t - table_t) / .3)
        if cut < 1:                              # liste alttan yukarı sürülür
            old, y = skyline(t), int(so.H * (1 - cut))
            old.paste(img.crop((0, 0, so.W, so.H - y)), (0, y))
            return old
        return img

    a = so._Audio(dur)
    a.beat(0, dur - 1.0, 118)
    a.whoosh(HOOK - .4, .6)
    for k, t in enumerate(times):
        a.tone(t - .1, 330 * 2 ** (k / 12), .3, .13, 9)
        if k >= COUNT - 3:
            a.whoosh(t - .5, .6)
            a.kick(t + .3, .6)
    a.fanfare(times[-1] + .4, .2)
    a.whoosh(table_t - .1, .6)
    return frame, a


def build(d: dict, out_path) -> str:
    logos = [takim_logo.get(t["ad"]) for t in d["takimlar"]]
    missing = [t["ad"] for t, lg in zip(d["takimlar"], logos) if lg is None]
    if missing:
        raise RuntimeError(f"Logosu inmeyen takım: {', '.join(missing)}")
    frame, audio = scene(d, logos)
    return so._encode(frame, audio, out_path)
