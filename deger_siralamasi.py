"""Animasyonlu "en değerli 20 takım" Reels'i (furkan'ın isteği 23.12.2026: Transfermarkt listesine benzer, animasyonlu).

Yalnız elle: workflow `mode=en_degerli` (canlı ya da dry_run). Takımlar kadro değeri yüksekliğinde kule olur, kamera
20. sıradan zirveye gider, sonunda kaydetmelik tam liste gelir. Veri `content_bank/takim_degerleri.json`: yeni liste
gelince değerlerle birlikte `key` de değişir (aynı `key` ikinci kez paylaşılmaz). Sayı uydurulmaz, dosyadaki yazılır.
Kule animasyonunun kendisi (`scene`) geneldir: haftalık gol krallığı ve puan durumu serisi de onu kullanır
(`haftalik_siralama.py`); her video bir `spec` sözlüğüyle anlatılır, bkz. `value_spec`.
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

GROUND, MAX_H = 1370, 800         # kulelerin tabanı ve en yüksek kule (sıfırdan başlar, oran doğru)
SLOT, TOWER, LOGO = 262, 222, 176
FOCUS_X = 640                      # sıradaki kulenin ekrandaki yeri
HOOK = 1.6
# Studio ölçümü (2.01.2027): izleyicinin yarıya yakını zirve belli olup liste gelince çıkıyor; kapanış kısa tutulur
PEAK_HOLD, TABLE_LEN = 1.7, 3.5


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
def clock(count: int = COUNT) -> tuple[list, float, float]:
    """Her kulenin (sondan 1.'ye) odağa geldiği an, listenin geldiği an, toplam süre. Zirveye yaklaştıkça yavaşlar."""
    times, t = [], HOOK + .45
    for k in range(count):
        times.append(t)
        rank = count - k
        t += .5 if rank > 11 else .72 if rank > 4 else 1.2
    table = times[-1] + PEAK_HOLD
    return times, table, table + TABLE_LEN


def _camera(times: list, dur: float):
    """Kule sırası olarak kamera konumu; duraksız kaysın diye yumuşatılır."""
    n = int(dur * so.FPS) + 2
    raw = np.interp(np.arange(n) / so.FPS, times, np.arange(len(times)))
    pad, win = 12, np.hanning(27)[1:-1]
    smooth = np.convolve(np.pad(raw, pad, mode="edge"), win / win.sum(), "valid")
    return lambda t: float(smooth[min(n - 1, int(round(t * so.FPS)))])


def _tower(it: dict, medal, scale: float, plinth: int, balls: bool) -> Image.Image:
    """Tam boy kule: üstte değerle orantılı, takım renginde gövde (balls: her birim bir blok ve bir top), altta varsa
    sıra numarasının kaidesi. Değişen yazılar her karede üstüne çizilir."""
    main, trim = it["renk"]
    body = max(14, round(it["deger"] * scale))
    k = np.linspace(1.0, .62, body)[:, None, None] * np.linspace(1.06, .86, TOWER)[None, :, None]
    img = Image.new("RGB", (TOWER, body + plinth), (30, 38, 78))
    img.paste(Image.fromarray(np.clip(np.array(main) * k, 0, 255).astype("uint8")), (0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 5, body], fill=so._mix(trim, main, .6))
    if balls:
        n = it["deger"]
        size = max(8, min(46, int(body / n) - 6))
        ball = _ball(size)
        for i in range(n):
            y = body - round((i + 1) * body / n)
            d.line([(0, y), (TOWER, y)], fill=so._mix((0, 0, 0), main, .28), width=2)
            img.paste(ball, (16, y + (round(body / n) - size) // 2 + 1), ball)
    d.rectangle([0, 0, TOWER, 13], fill=medal or trim)
    img.info["ink"] = so.DARK if .3 * main[0] + .59 * main[1] + .11 * main[2] > 150 else so.WHITE
    return img


def _ball(size: int) -> Image.Image:
    """Sade futbol topu."""
    n = size * 4
    b = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(b)
    d.ellipse([0, 0, n - 1, n - 1], fill=(250, 250, 252), outline=(20, 22, 34), width=max(2, n // 16))
    c = n / 2

    def pent(cx, cy, rad, turn):
        return [(cx + rad * np.sin(turn + i * 2 * np.pi / 5), cy - rad * np.cos(turn + i * 2 * np.pi / 5)) for i in range(5)]
    d.polygon(pent(c, c, n * .19, 0), fill=(20, 22, 34))
    for i in range(5):
        a = i * 2 * np.pi / 5
        d.line([(c + n * .19 * np.sin(a), c - n * .19 * np.cos(a)), (c + n * .36 * np.sin(a), c - n * .36 * np.cos(a))],
               fill=(20, 22, 34), width=max(2, n // 18))
        d.polygon(pent(c + n * .42 * np.sin(a), c - n * .42 * np.cos(a), n * .1, a + np.pi), fill=(20, 22, 34))
    m = Image.new("L", (n, n))
    ImageDraw.Draw(m).ellipse([0, 0, n - 1, n - 1], fill=255)
    b.putalpha(m)
    return b.resize((size, size), Image.Resampling.LANCZOS)


def _name_lines(name: str) -> list:
    """Uzun ad en çok iki satır: 'Borussia / Mönchengladbach', 'Baris Alper / Yılmaz'"""
    if len(name) <= 11 or " " not in name:
        return [name]
    words = name.split(" ")
    cut = min(range(1, len(words)), key=lambda i: max(len(" ".join(words[:i])), len(" ".join(words[i:]))))
    return [" ".join(words[:cut]), " ".join(words[cut:])]


def _rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def value_spec(d: dict) -> dict:
    """En değerli takımlar videosu. `items` 1. sıradan başlar; `parts(değer)` sayaçta gösterilecek (sayı, birim)."""
    items = [{"ad": t["ad"], "deger": t["deger"], "renk": tuple(map(_rgb, t["renk"])), "sag": " ".join(value_parts(t["deger"]))}
             for t in d["takimlar"]]
    return {"items": items, "parts": value_parts, "tavan": 1500, "baslik": "EN DEĞERLİ 20 TAKIM", "alt": "Kadro değerine göre",
            "bilgi": facts(d["takimlar"]), "kaynak": f"Veri: {d['kaynak']}", "cizgi": (1000, "1 MİLYAR €")}


def scene(spec: dict, logos: list) -> tuple:
    """spec -> (kare fonksiyonu, ses). İsteğe bağlı: `kaide` (sıra numarasının kaidesi, px), `top` (her birim bir blok ve
    top), `cizgi` (değer, yazı), maddelerde `sira` (eşitlikte ortak sıra), `ek` (listede adın yanında), `kirmizi` (düşme hattı)."""
    items = spec["items"]
    count = len(items)
    plinth, line_at = spec.get("kaide", 0), spec.get("cizgi")
    ranks = [it.get("sira", i) for i, it in enumerate(items, 1)]
    medals = [MEDALS[i] if i < 3 else None for i in range(count)]
    scale = (MAX_H - plinth) / (spec.get("tavan") or items[0]["deger"])
    order = list(range(count))[::-1]            # k. kule -> listedeki sıra
    times, table_t, dur = clock(count)
    cam = _camera(times, dur)
    towers = [_tower(items[i], medals[i], scale, plinth, spec.get("top", False)) for i in order]
    big = [takim_logo.crest(logos[i], LOGO) for i in order]

    glows = [(120, 420, 460, (40, 60, 170)), (980, 1250, 500, (16, 120, 110))]
    base = so._background((8, 12, 32), (16, 24, 58), glows)

    city = base.copy()                          # kule sahnesinin değişmeyen katmanı
    cd = ImageDraw.Draw(city)
    so._text(cd, 540, 190, spec["baslik"], 74, maxw=1000)
    so._text(cd, 540, 262, spec["alt"], 40, so.YELLOW, "Bold")
    cd.rectangle([0, GROUND, so.W, so.H], fill=(9, 13, 32))
    cd.rectangle([0, GROUND, so.W, GROUND + 4], fill=(70, 86, 150))
    so._text(cd, 540, 1545, spec["kaynak"], 32, so.MUTED, "SemiBold")

    # Kapanış listesi: sayfa düzeni sabit, satırlar kayarak gelir
    x0, x1 = 40, 925                            # sağ alttaki beğeni/yorum düğmeleri değerleri kapatmasın
    row_h = min(88, 1124 // count)
    y0 = 384 + min(60, (1124 - row_h * count) // 3)
    cell = row_h - 6
    fs = 34 if row_h < 66 else 40
    ls = cell - 2
    mini = [takim_logo.crest(lg, ls) for lg in logos]
    board = base.copy()
    bd = ImageDraw.Draw(board)
    so._text(bd, 540, 178, spec["baslik"], 74, maxw=1000)
    for cx, txt in ((272, spec["bilgi"][0]), (808, spec["bilgi"][1])):
        bd.rounded_rectangle([cx - 232, 250, cx + 232, 322], 24, fill=(28, 38, 84))
        so._text(bd, cx, 286, txt, 33, so.YELLOW, "Bold", maxw=430)
    so._text(bd, 540, 1545, spec.get("liste_kaynak", spec["kaynak"]), 32, so.MUTED, "SemiBold")
    rows = []
    for i, it in enumerate(items):
        r = Image.new("RGB", (x1 - x0, cell), (20, 28, 64) if i % 2 else (25, 34, 76))
        rd = ImageDraw.Draw(r)
        rd.rectangle([0, 0, int((x1 - x0) * it["deger"] / max(1, items[0]["deger"])), row_h], fill=(38, 54, 120))
        mid = cell // 2
        hue = medals[i] or so.WHITE
        rd.rectangle([0, 0, 7, row_h], fill=(235, 60, 70) if it.get("kirmizi") else medals[i] or (90, 108, 180))
        so._text(rd, 44, mid, str(ranks[i]), fs - 2, hue, "ExtraBold")
        r.paste(mini[i], (80, mid - ls // 2), mini[i])
        left = 80 + ls + 18
        right_w = so._font(fs, "ExtraBold").getlength(it["sag"])
        end = x1 - x0 - 22 - right_w
        so._text(rd, x1 - x0 - 22, mid, it["sag"], fs, hue, "ExtraBold", maxw=320, anchor="rm")
        if it.get("ek"):
            so._text(rd, end - 26, mid, it["ek"], fs - 8, (176, 190, 226), "Bold", maxw=260, anchor="rm")
            end -= 26 + so._font(fs - 8, "Bold").getlength(it["ek"])
        so._text(rd, left, mid, it["ad"], fs, hue, "Bold", maxw=end - left - 20, anchor="lm")
        rows.append(r)

    rng = random.Random(7)
    confetti = [(rng.uniform(0, so.W), rng.uniform(-900, -20), rng.uniform(420, 760), rng.uniform(0, 6.3), rng.choice(
        (*MEDALS, so.WHITE, (108, 171, 221)))) for _ in range(110)]

    # Açılış: 2. ve 3. belli, 1. kapalı. Studio (2.01.2027): izleyicinin %47,6'sı eski logo ızgarasında kaydırıp geçti
    podium = []
    for i, cx in ((1, 220), (2, 860), (0, 540)):
        it = items[i] if i else {**items[0], "renk": (MEDALS[0], so.WHITE)}
        podium.append((i, cx, _tower(it, medals[i], scale * .82, plinth, spec.get("top", False) and i > 0)))

    def hook(t: float) -> Image.Image:
        img = base.copy()
        dr = ImageDraw.Draw(img)
        out = so._ease((t - HOOK + .3) / .3)
        down = round(out * 1300)
        so._text(dr, 540, 210 - out * 400, spec["baslik"], 60, maxw=980)
        so._text(dr, 540, 320 - out * 500, spec.get("soru", "ZİRVEDE KİM VAR?"), 124, so.YELLOW, maxw=1000)
        for i, cx, tw in podium:
            y = GROUND - tw.height + down
            size = LOGO if i else int((LOGO + 24) * (1 + .09 * np.sin(9 * t)))
            ly = y - 16 - size
            ink = tw.info["ink"]
            img.paste(tw, (cx - TOWER // 2, y))
            if plinth:
                dr.rectangle([cx - TOWER // 2, GROUND - plinth + down, cx + TOWER // 2 - 1, GROUND + down], fill=(30, 38, 78))
            so._text(dr, cx, GROUND - 62 + down, str(ranks[i]), 88, so.WHITE if plinth else ink)
            dr.ellipse([cx - size // 2 - 9, ly - 9, cx + size // 2 + 9, ly + size + 9], fill=MEDALS[i])
            if i:
                img.paste(big[count - 1 - i], (cx - size // 2, ly), big[count - 1 - i])
                num, unit = spec["parts"](items[i]["deger"])
                tx, room = (cx + 24, TOWER - 84) if spec.get("top") else (cx, TOWER - 24)
                so._text(dr, tx, y + 62, num, 74, ink, maxw=room)
                so._text(dr, tx, y + 118, unit, 36, ink, "Bold", maxw=room)
                for j, ln in enumerate(_name_lines(items[i]["ad"])):
                    so._text(dr, cx, GROUND + 42 + j * 42 + down, ln, 38, so.WHITE, "ExtraBold", maxw=SLOT + 20)
            else:
                so._text(dr, cx, ly + size // 2, "?", size - 40, so.DARK)
                so._text(dr, cx, y + 90, "?", 130, ink)
        return img

    def skyline(t: float) -> Image.Image:
        img = city.copy()
        dr = ImageDraw.Draw(img)
        c = cam(t)
        if line_at:                             # eşik çizgisi kameraya göre akar, eşiği aşan ilk kulede yanar
            line = GROUND - plinth - round(line_at[0] * scale)
            first = count - 1 - sum(x["deger"] >= line_at[0] for x in items)
            glow = so._ease((c - first + 1.2) / 1.2)
            for x in range(-int(c * SLOT) % 44 - 44, so.W, 44):
                dr.rectangle([x, line - 2, x + 24, line + 2], fill=so._mix(so.YELLOW, (60, 72, 130), glow))
            so._text(dr, 1046, line - 28, line_at[1], 34, so._mix(so.YELLOW, (110, 124, 180), glow), "Bold", anchor="rm")
        champion = so._ease((t - times[-1] - .35) / .5)
        q = t - times[-1] - .3
        if q > 0:
            for x, y, v, ph, col in confetti:
                yy = y + v * q
                if 300 < yy < GROUND - 14:
                    xx, w = x + 26 * np.sin(ph + 3 * q), 4 + 7 * abs(np.cos(ph + 6 * q))
                    dr.rectangle([xx - w, yy - 6, xx + w, yy + 6], fill=col)
        for k in range(count):
            x = FOCUS_X + (k - c) * SLOT - TOWER / 2 - champion * (FOCUS_X - 540)
            if not -SLOT < x < so.W:
                continue
            g = (t - times[k] + .5) / (.55 if k < count - 3 else .95)
            if g <= 0:
                continue
            it, tw = items[order[k]], towers[k]
            grow = so._ease(g)
            h = max(1, round(tw.height * grow))
            x = round(x)
            y = GROUND - h
            img.paste(tw.crop((0, 0, TOWER, h)) if h < tw.height else tw, (x, y))
            cx = x + TOWER // 2
            if plinth and h > plinth:           # kaide kulenin altında sabit durur, gövde üstünde yükselir
                img.paste((30, 38, 78), (x, GROUND - plinth, x + TOWER, GROUND))
            if h > max(130, plinth):
                so._text(dr, cx, GROUND - 62, str(ranks[order[k]]), 88, so.WHITE if plinth else tw.info["ink"], maxw=TOWER - 30)
            z = so._back(g * 1.3)
            size = max(8, int(LOGO * z))
            ly = y - 16 - size
            num, unit = spec["parts"](it["deger"] * min(1, grow))
            if h - plinth > 150 and h > 240:    # değer gövdeye sığıyorsa içinde, kısa kulede logonun üstünde
                tx, room = (cx + 24, TOWER - 84) if spec.get("top") else (cx, TOWER - 24)
                so._text(dr, tx, y + 62, num, 74, tw.info["ink"], maxw=room)
                so._text(dr, tx, y + 118, unit, 36, tw.info["ink"], "Bold", maxw=room)
            elif tw.height - plinth <= 150 or tw.height <= 240:
                so._text(dr, cx, ly - 38, f"{num} {unit}", 50, so.WHITE, "ExtraBold", maxw=SLOT - 10)
            lg = big[k] if size == LOGO else big[k].resize((size, size), Image.Resampling.BILINEAR)
            if k >= count - 3:
                col = MEDALS[count - 1 - k]
                dr.ellipse([cx - size // 2 - 9, ly - 9, cx + size // 2 + 9, ly + size + 9], fill=col)
            img.paste(lg, (cx - size // 2, ly), lg)
            for j, ln in enumerate(_name_lines(it["ad"])):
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
        if k >= count - 3:
            a.whoosh(t - .5, .6)
            a.kick(t + .3, .6)
    a.fanfare(times[-1] + .4, .2)
    a.whoosh(table_t - .1, .6)
    return frame, a


def render(spec: dict, logos: list, out_path) -> str:
    frame, audio = scene(spec, logos)
    return so._encode(frame, audio, out_path)


def build(d: dict, out_path) -> str:
    logos = [takim_logo.get(t["ad"]) for t in d["takimlar"]]
    missing = [t["ad"] for t, lg in zip(d["takimlar"], logos) if lg is None]
    if missing:
        raise RuntimeError(f"Logosu inmeyen takım: {', '.join(missing)}")
    return render(value_spec(d), logos, out_path)
