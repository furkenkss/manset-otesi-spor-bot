"""Üç ek oyun videosu: misket yarışı (marble), logodan takım bil (logoquiz), penaltı düellosu (penalty).

Sözleşme shorts_oyun ile aynı: pick_X(history, now_tr) -> sözlük ya da None; X_scene(item) -> (frame(t), ses).
Armalar o.crest(ad, boyut) ile gelir; yoksa marble ve penalty iki renkli top + baş harf çizer, logoquiz yapılamaz.
Maç görüntüsü, fotoğraf, oyuncu adı, hazır müzik ve bahis dili yoktur; sesleri kod üretir.
"""
from __future__ import annotations

import math
import random
from datetime import datetime
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import shorts_oyun as o

W, H, FPS = o.W, o.H, o.FPS
WHITE, YELLOW, DARK = o.WHITE, o.YELLOW, o.DARK
NOTICE = "Bu bir simülasyondur, gerçek sonuç değildir"
MARBLE_DAYS, LOGO_DAYS, PENALTY_DAYS = 21, 30, 40
_SHORT = {"Manchester United": "Man. United", "Manchester City": "Man. City", "Atlético Madrid": "Atlético"}  # dar kutular için


# ---------------------------------------------------------------- ortak
def _colors(name: str) -> tuple:
    return o.CLUBS.get(name) or o._RACE_COLORS.get(name) or ((70, 110, 200), WHITE)


def _crest(name: str, size: int):
    try:
        img = o.crest(name, size)
    except Exception as exc:  # logo alınamaması videoyu düşürmesin
        print(f"Arma alınamadı ({name}): {type(exc).__name__}")
        return None
    if img is None:
        return None
    img = img.convert("RGBA")
    img.thumbnail((size, size), Image.Resampling.LANCZOS)
    return img


def _initials(name: str) -> str:
    words = name.split()
    # str.upper İ üretmez: yabancı adlar bozulmaz
    return ("".join(w[0] for w in words[:3]) if len(words) > 1 else name[:2]).upper()


@lru_cache(maxsize=256)
def badge(name: str, size: int) -> Image.Image:
    """Beyaz disk + takım renginde halka; içinde arma, yoksa iki renkli top ve baş harfler."""
    a, b = _colors(name)
    s = size * 3
    img = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(img)
    ring = max(3, s // 10)
    d.ellipse([0, 0, s - 1, s - 1], fill=a)
    d.ellipse([ring, ring, s - 1 - ring, s - 1 - ring], fill=WHITE)
    d.ellipse([0, 0, s - 1, s - 1], outline=b, width=max(2, s // 40))
    logo = _crest(name, int(s * .62))
    if logo:
        img.paste(logo, ((s - logo.width) // 2, (s - logo.height) // 2), logo)
    else:
        inner = [ring * 2, ring * 2, s - 1 - ring * 2, s - 1 - ring * 2]
        d.pieslice(inner, 90, 270, fill=a)
        d.pieslice(inner, 270, 450, fill=b)
        d.text((s / 2, s / 2), _initials(name), font=o._font(int(s * .3)), fill=WHITE, anchor="mm",
               stroke_width=max(2, s // 40), stroke_fill=(20, 20, 30))
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _paste(img, sprite, x, y) -> None:
    img.paste(sprite, (int(x - sprite.width / 2), int(y - sprite.height / 2)), sprite)


def _noise(a, t, length, vol, smooth, seed=1, swell=True) -> None:
    n = int(length * o.SR)
    x = np.convolve(np.random.default_rng(seed).normal(size=n), np.ones(smooth) / smooth, "same") * math.sqrt(smooth)
    env = np.sin(np.pi * np.arange(n) / n) if swell else np.exp(-6 * np.arange(n) / n)
    a._add(max(0, t), x * env * vol)


def _oldest(history, kind: str, ids: list, days: int, now_tr: datetime):
    """En uzun süredir yapılmayan kimliğin sırası; hepsi yeniyse None."""
    age, neg = max((o._days_since(history, kind, i, now_tr), -n) for n, i in enumerate(ids))
    return -neg if age >= days else None


# ---------------------------------------------------------------- misket yarışı: içerik
GROUPS = (  # kimlik, ekran başlığı, ad, 8 kulüp, tema rengi
    ("superlig", "SÜPER LİG", "Süper Lig", ("Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor", "Başakşehir", "Samsunspor",
                                          "Göztepe", "Konyaspor"), (230, 60, 70)),
    ("avrupa", "AVRUPA DEVLERİ", "Avrupa devleri", ("Real Madrid", "Barcelona", "Bayern Münih", "PSG", "Juventus", "Liverpool",
                                                    "Manchester City", "Milan"), (60, 130, 255)),
    ("ada", "ADA FUTBOLU", "Ada futbolu", ("Liverpool", "Manchester United", "Manchester City", "Arsenal", "Tottenham", "Everton",
                                           "Celtic", "Rangers"), (170, 90, 255)),
    ("dunya", "DÜNYA KARMASI", "Dünya karması", ("Boca Juniors", "River Plate", "Ajax", "Benfica", "Celtic", "Dortmund",
                                                 "Galatasaray", "Inter"), (30, 200, 150)),
    ("rakipler", "ŞEHİR RAKİPLERİ", "Şehir rakipleri", ("Milan", "Inter", "Roma", "Lazio", "Real Madrid", "Atlético Madrid",
                                                        "Arsenal", "Tottenham"), (255, 140, 40)),
    ("kopru", "TÜRKİYE - AVRUPA", "Türkiye - Avrupa", ("Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor", "Ajax", "Porto",
                                                      "Marsilya", "Feyenoord"), (240, 80, 170)),
)
_HOOKS = ("Sence hangi top önce iner?", "Senin takımın kaçıncı olur?", "Zirveden dibe: ilk kim varır?",
          "Gözünü liderden ayırma!")


def pick_marble(history, now_tr: datetime) -> dict | None:
    i = _oldest(history, "marble", [g[0] for g in GROUPS], MARBLE_DAYS, now_tr)
    if i is None:
        return None
    gid, label, name, teams, _ = GROUPS[i]
    key = f"marble:{now_tr:%Y-%m-%d}:{gid}"
    return {"type": "marble", "group": gid, "teams": list(teams), "seed": key, "key": key,
            "title": f"{name} misket yarışı: İlk kim iner?",
            "description": f"{name} takımlarının topları engelli parkurda yarışıyor.\n{NOTICE}.",
            "cta": "Sıradaki yarışta hangi takımlar olsun?",
            "hashtags": ["#MisketYarışı", "#Futbol", "#Simülasyon"]}


# ---------------------------------------------------------------- misket yarışı: fizik
BR, XL, XR = 40, 66, 1014  # top yarıçapı, duvarlar
_G, _DRAG, _SUB, _MAXSEC, HOOK = 1150, 1.15, 8, 30, 1.6
_HEIGHTS = {"pegs": 600, "ramps": 620, "spin": 480, "funnel": 500, "bumpers": 560, "roof": 440}


def build_track(seed) -> dict:
    """Seed'e göre farklı dizilen parkur: çiviler/tamponlar (daire), raylar (doğru parçası), dönen çubuklar."""
    rng = random.Random(f"parkur:{seed}")
    order = list(_HEIGHTS) + rng.sample(["pegs", "spin", "bumpers"], 1)
    while True:
        rng.shuffle(order)
        if all(x != y for x, y in zip(order, order[1:])) and order[0] != "funnel":
            break
    circles, segs, spins, y = [], [], [], 360
    for kind in order:
        if kind == "pegs":
            for row in range(5):
                for k in range(6 - row % 2):
                    circles.append((170 + 148 * k + 74 * (row % 2) + rng.uniform(-9, 9), y + 40 + row * 118, 13, .55))
        elif kind == "ramps":
            flip = rng.random() < .5
            for n in range(2):
                left = (n == 0) != flip
                end = rng.uniform(640, 790)
                p = (XL, y + 40 + n * 290), (end, y + 40 + n * 290 + rng.uniform(150, 195))
                if not left:
                    p = tuple((XL + XR - x, py) for x, py in p)
                segs.append((*p[0], *p[1], .3))
        elif kind == "spin":
            if rng.random() < .5:
                for x in (300, 780):
                    spins.append((x, y + 240, 138, rng.choice((-1, 1)) * rng.uniform(2.0, 3.2), rng.uniform(0, 6.28)))
            else:
                spins.append((540, y + 240, 230, rng.choice((-1, 1)) * rng.uniform(1.4, 2.0), rng.uniform(0, 6.28)))
        elif kind == "funnel":
            gap, mid = rng.uniform(205, 235), rng.uniform(440, 640)
            segs += [(XL, y + 50, mid - gap / 2, y + 290, .25), (XR, y + 50, mid + gap / 2, y + 290, .25)]
            circles.append((mid + rng.uniform(-30, 30), y + 420, 20, .7))
        elif kind == "bumpers":
            for x, dy in ((300, 120), (780, 120), (540, 290), (230, 440), (850, 440)):
                circles.append((x + rng.uniform(-28, 28), y + dy + rng.uniform(-22, 22), rng.uniform(40, 54), 1.05))
        else:
            x = rng.uniform(440, 640)
            segs += [(x, y + 70, x - 230, y + 250, .4), (x, y + 70, x + 230, y + 250, .4)]
            circles += [(XL + 10, y + 380, 26, .6), (XR - 10, y + 380, 26, .6)]  # duvar tümseği: top üstünde duramaz
        y += _HEIGHTS[kind]
    return {"order": order, "circles": circles, "segs": segs, "spins": spins, "finish": y + 60, "height": y + 560}


def _hit(p, cx, cy, reach, e, vox=0.0, voy=0.0) -> float:
    """Top (x, y, vx, vy) bir noktaya çarptıysa ittirir; çarpma hızını döner."""
    dx, dy = p[0] - cx, p[1] - cy
    d2 = dx * dx + dy * dy
    if d2 >= reach * reach or d2 == 0:
        return 0.0
    d = math.sqrt(d2)
    nx, ny = dx / d, dy / d
    p[0], p[1] = cx + nx * reach, cy + ny * reach
    v = (p[2] - vox) * nx + (p[3] - voy) * ny
    if v >= 0:
        return 0.0
    p[2] -= (1 + e) * v * nx
    p[3] -= (1 + e) * v * ny
    return -v


def _closest(px, py, x1, y1, x2, y2) -> tuple:
    dx, dy = x2 - x1, y2 - y1
    k = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return x1 + k * dx, y1 + k * dy


def simulate_marbles(seed, n: int = 8) -> dict:
    """Kazanan seçilmez; topların başlangıç sırası da seed'le karışır. Süreler start anından (kapak açılışı) sayılır."""
    rng = random.Random(f"yaris:{seed}")
    track = build_track(seed)
    slots = rng.sample(range(n), n)
    balls = [[134 + 116 * s + rng.uniform(-3, 3), 190.0, rng.uniform(-25, 25), 0.0] for s in slots]
    dt = 1 / FPS / _SUB
    finish, fy = [], track["finish"]
    frames, events, leaders = [], [], []
    best, since, stuck, done_at, lead = [190.0] * n, [0.0] * n, 0.0, None, None
    for k in range(_MAXSEC * FPS):
        for s in range(_SUB):
            t = (k + s / _SUB) / FPS
            for i, p in enumerate(balls):
                if i in finish:
                    continue
                p[3] += _G * dt
                p[2] -= p[2] * _DRAG * dt
                p[3] -= p[3] * _DRAG * dt
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                hard = 0.0
                for cx, cy, r, e in track["circles"]:
                    if -90 < p[1] - cy < 90:
                        v = _hit(p, cx, cy, r + BR, e)
                        if v:
                            p[2] += rng.uniform(-40, 40)
                            if e > 1 and v > 60:  # tampon iter
                                p[2] *= 1.12
                            hard = max(hard, v)
                for x1, y1, x2, y2, e in track["segs"]:
                    if y1 - 50 < p[1] < y2 + 50:
                        hard = max(hard, _hit(p, *_closest(p[0], p[1], x1, y1, x2, y2), BR + 9, e))
                for cx, cy, half, w, a0 in track["spins"]:
                    if abs(p[1] - cy) < half + 50:
                        a = a0 + w * t
                        ux, uy = math.cos(a) * half, math.sin(a) * half
                        qx, qy = _closest(p[0], p[1], cx - ux, cy - uy, cx + ux, cy + uy)
                        hard = max(hard, _hit(p, qx, qy, BR + 11, .45, -w * (qy - cy), w * (qx - cx)))
                if p[0] < XL + BR:
                    p[0], p[2] = XL + BR, abs(p[2]) * .5
                elif p[0] > XR - BR:
                    p[0], p[2] = XR - BR, -abs(p[2]) * .5
                if hard > 170 and (not events or t - events[-1][0] > .07):
                    events.append((t, "tik", i))
                if p[1] >= fy:
                    finish.append(i)
                    events.append((t, "bitis", len(finish)))
            for i in range(n):
                for j in range(i + 1, n):
                    p, q = balls[i], balls[j]
                    dx, dy = q[0] - p[0], q[1] - p[1]
                    if abs(dy) >= 2 * BR or abs(dx) >= 2 * BR or i in finish or j in finish:
                        continue
                    d = math.hypot(dx, dy)
                    if not 0 < d < 2 * BR:
                        continue
                    nx, ny, push = dx / d, dy / d, (2 * BR - d) / 2
                    p[0], p[1], q[0], q[1] = p[0] - nx * push, p[1] - ny * push, q[0] + nx * push, q[1] + ny * push
                    v = (q[2] - p[2]) * nx + (q[3] - p[3]) * ny
                    if v < 0:
                        v *= .9
                        p[2], p[3], q[2], q[3] = p[2] + v * nx, p[3] + v * ny, q[2] - v * nx, q[3] - v * ny
        t = (k + 1) / FPS
        for i, p in enumerate(balls):
            if i in finish:  # çizgiyi geçen top aşağıdaki sıraya yerleşir
                tx, ty = 134 + 116 * finish.index(i), fy + 200
                p[0], p[1] = p[0] + (tx - p[0]) * .18, p[1] + (ty - p[1]) * .18
                continue
            if p[1] > best[i] + 45:
                best[i], since[i] = p[1], t
            elif t - since[i] > 1.4:  # takılan topa küçük dürtme
                p[2] += rng.choice((-1, 1)) * rng.uniform(150, 320)
                p[3] -= rng.uniform(120, 260)
                stuck = max(stuck, t - since[i])
                since[i] = t - .7
        pos = [(p[0], p[1]) for p in balls]
        rest = sorted((i for i in range(n) if i not in finish), key=lambda i: -pos[i][1])
        order = finish + rest
        if not finish and (lead is None or (order[0] != lead and pos[order[0]][1] - pos[lead][1] > 26)):
            if lead is not None:
                leaders.append(t)
            lead = order[0]
        elif finish and lead != finish[0]:
            leaders.append(t)
            lead = finish[0]
        frames.append((pos, tuple(order), lead, len(finish)))
        if len(finish) >= 3 and done_at is None:
            done_at = t
        if done_at and t >= done_at + .7:
            break
    return {"track": track, "frames": frames, "events": events, "changes": leaders, "finish": list(finish),
            "done": done_at, "stuck": stuck}


@lru_cache(maxsize=4)
def good_race(seed: str) -> dict:
    """Yalnız izlenirlik süzülür (süre, liderlik değişimi, takılma); kimin kazandığına bakılmaz."""
    for n in range(80):
        r = simulate_marbles(f"{seed}#{n}")
        if r["done"] and 13 <= r["done"] <= 21 and len(r["changes"]) >= 3 and r["stuck"] < 2.0:
            return r
    raise RuntimeError("Uygun misket yarışı bulunamadı")


# ---------------------------------------------------------------- misket yarışı: sahne
VIEW_Y, VIEW_H = 420, 1060


def _track_image(track, theme) -> Image.Image:
    th = track["height"]
    img = Image.new("RGB", (W, th), o._mix(theme, (10, 12, 18), .10))
    d = ImageDraw.Draw(img)
    for y in range(0, th, 90):
        d.line([XL, y, XR, y + 45], fill=o._mix(theme, (10, 12, 18), .17), width=22)
    for x in (XL - 14, XR + 2):
        d.rectangle([x, 0, x + 12, th], fill=theme)
    light = o._mix(theme, WHITE, .45)
    for cx, cy, r, e in track["circles"]:
        d.ellipse([cx - r, cy - r + 7, cx + r, cy + r + 7], fill=(5, 6, 10))
        if e > 1:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=theme, outline=WHITE, width=7)
            d.ellipse([cx - r * .4, cy - r * .4, cx + r * .4, cy + r * .4], fill=YELLOW)
        else:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=light)
    for x1, y1, x2, y2, _ in track["segs"]:
        for dy, color, width in ((8, (5, 6, 10), 18), (0, light, 18), (-4, WHITE, 4)):
            d.line([x1, y1 + dy, x2, y2 + dy], fill=color, width=width)
        for x, y in ((x1, y1), (x2, y2)):
            d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=light)
    fy = track["finish"]
    for k in range(int((XR - XL) / 40)):
        for row in range(2):
            d.rectangle([XL + k * 40, fy + row * 30, XL + k * 40 + 39, fy + row * 30 + 29],
                        fill=WHITE if (k + row) % 2 else (20, 20, 24))
    for n in range(8):
        d.text((134 + 116 * n, fy + 290), str(n + 1), font=o._font(40), fill=light, anchor="mm")
    return img


def marble_scene(item: dict) -> tuple:
    teams = item["teams"]
    group = next(g for g in GROUPS if g[0] == item["group"])
    theme = group[4]
    race = good_race(item["seed"])
    track, frames = race["track"], race["frames"]
    world = _track_image(track, theme)
    sprites = [badge(n, 2 * BR) for n in teams]
    hook = random.Random("h:" + item["seed"]).choice(_HOOKS)
    base = o._background(o._mix(theme, (6, 8, 14), .35), (6, 8, 14))
    d = ImageDraw.Draw(base)
    o._text(d, 540, 178, group[1] + " YARIŞI", 68)
    o._text(d, 540, 254, hook, 44, YELLOW, "Bold")
    o._text(d, 540, 1520, NOTICE, 32, (190, 196, 210), "SemiBold")
    cams, cam = [], 0.0
    for pos, order, _, nfin in frames:
        live = [pos[i][1] for i in order[nfin:]]
        aim = track["finish"] - 640 if nfin or not live else max(live) - .62 * VIEW_H
        cam += (min(max(aim, 0), track["height"] - VIEW_H) - cam) * .14
        cams.append(int(cam))
    end = HOOK + len(frames) / FPS
    gate_y = 190 + BR + 10

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        k = max(0, min(len(frames) - 1, int((t - HOOK) * FPS)))
        pos, order, _, nfin = frames[k]
        cam = cams[k]
        view = world.crop((0, cam, W, cam + VIEW_H))
        v = ImageDraw.Draw(view)
        rt = max(0.0, min(t - HOOK, len(frames) / FPS))
        for cx, cy, half, w, a0 in track["spins"]:
            if -half < cy - cam < VIEW_H + half:
                a = a0 + w * rt
                ux, uy = math.cos(a) * half, math.sin(a) * half
                v.line([cx - ux, cy - uy - cam, cx + ux, cy + uy - cam], fill=YELLOW, width=22)
                v.ellipse([cx - 20, cy - cam - 20, cx + 20, cy - cam + 20], fill=WHITE, outline=theme, width=6)
        if t < HOOK:
            v.rectangle([XL, gate_y - cam, XR, gate_y - cam + 16], fill=YELLOW)
        for i in reversed(order):
            x, y = pos[i][0], pos[i][1] - cam
            if -BR < y < VIEW_H + BR:
                _paste(view, sprites[i], x, y)
                if i == order[0] and t >= HOOK and not nfin:
                    v.polygon([(x - 18, y - BR - 32), (x + 18, y - BR - 32), (x, y - BR - 6)], fill=YELLOW)
        if t < HOOK:  # kim hangi top: başlangıç listesi
            v.rounded_rectangle([72, 326, 1008, 854], 40, fill=(14, 16, 26), outline=theme, width=4)
            for n, name in enumerate(teams):
                x, y = 90 + 460 * (n % 2), 350 + 122 * (n // 2)
                v.rounded_rectangle([x, y, x + 440, y + 104], 52, fill=_colors(name)[0], outline=WHITE, width=3)
                _paste(view, badge(name, 88), x + 54, y + 52)
                o._text(v, x + 112, y + 52, name, 40, weight="ExtraBold", maxw=305, anchor="lm",
                        stroke_width=3, stroke_fill=(10, 10, 16))
        img.paste(view, (0, VIEW_Y))
        for n in range(3):  # canlı ilk üç
            x = 60 + 325 * n
            lead = n == 0 and t >= HOOK
            d.rounded_rectangle([x, 300, x + 310, 398], 24, fill=YELLOW if lead else (30, 34, 50))
            o._text(d, x + 28, 349, str(n + 1), 44, DARK if lead else YELLOW)
            if t >= HOOK:
                _paste(img, badge(teams[order[n]], 62), x + 80, 349)
                short = _SHORT.get(teams[order[n]], teams[order[n]])
                o._text(d, x + 118, 349, short, 32, DARK if lead else WHITE, "ExtraBold", maxw=180, anchor="lm")
            else:
                o._text(d, x + 180, 349, "?", 50, WHITE)
        if t > end:
            z = o._back((t - end) / .4)
            top = 540 + int(900 * (1 - z))
            if top < 560:
                d.rounded_rectangle([60, top, 1020, top + 900], 44, fill=(20, 22, 38), outline=YELLOW, width=6)
                o._text(d, 540, top + 85, "PODYUM", 72, YELLOW)
                for place, x, h, color in ((1, 540, 270, YELLOW), (2, 240, 190, (200, 208, 220)), (3, 840, 140, (214, 140, 80))):
                    name, floor = teams[race["finish"][place - 1]], top + 690
                    d.rounded_rectangle([x - 135, floor - h, x + 135, floor], 18, fill=color)
                    o._text(d, x, floor - h / 2, str(place), 90, DARK)
                    size = 210 if place == 1 else 170
                    _paste(img, badge(name, size), x, floor - h - size / 2 - 14)
                    o._text(d, x, floor + 48, name, 40, weight="ExtraBold", maxw=270)
                if item.get("comment_cta", True):
                    o._text(d, 540, top + 805, item["cta"], 42, maxw=880)
                    o._text(d, 540, top + 860, "Yoruma yaz", 34, YELLOW, "Bold")
        return img

    a = o._Audio(end + 4.3)
    for i, f in enumerate((392, 392, 392, 784)):  # start sesi
        a.tone(HOOK - 1.2 + i * .4, f, .3, .2, 9)
    wood = (392, 440, 523, 587, 659, 784)
    for n, (t, kind, i) in enumerate(race["events"]):
        if kind == "tik":
            a.tone(HOOK + t, wood[(i + n) % 6], .12, .15, 38, .6)
        else:
            a.fanfare(HOOK + t, .12 if i > 1 else .22)
    for t in race["changes"]:
        a.whoosh(HOOK + t - .15, .3, .09)
        a.tone(HOOK + t, 988, .25, .12, 9)
    t, i, bass = HOOK, 0, (82, 82, 98, 82, 110, 98, 73, 73)
    while t < end:
        a.tone(t, bass[i % 8] * 2, .2, .13, 9, .8)
        _noise(a, t + .1, .06, .03, 2, 7, False)
        t, i = t + .22, i + 1
    a.fanfare(end + .35, .2)
    return frame, a


# ---------------------------------------------------------------- logo bilmece: içerik
LOGO_TIERS = (  # kolaydan zora
    ("Galatasaray", "Fenerbahçe", "Beşiktaş", "Real Madrid", "Barcelona", "Trabzonspor"),
    ("Liverpool", "Manchester United", "Juventus", "Bayern Münih", "Milan", "Inter", "PSG", "Arsenal", "Manchester City"),
    ("Dortmund", "Tottenham", "Atlético Madrid", "Roma", "Ajax", "Boca Juniors", "River Plate", "Porto", "Benfica", "Başakşehir"),
    ("Lazio", "Marsilya", "Feyenoord", "Celtic", "Rangers", "Everton", "Samsunspor", "Göztepe", "Konyaspor", "Kasımpaşa",
     "Kocaelispor", "Çaykur Rizespor", "Gençlerbirliği", "Alanyaspor", "Gaziantep FK", "Eyüpspor"),
)
_QUIZ_TITLES = ("Logodan takımı bil: 4'te kaç yaparsın?", "Bulanık armadan takımı tanır mısın?",
                "Mozaik armalar: Son soruyu bilen az!", "Armayı netleşmeden bilebilir misin?")


def pick_logoquiz(history, now_tr: datetime) -> dict | None:
    recent = set()
    for key in history or ():
        p = str(key).split(":")
        if len(p) >= 3 and p[0] == "logoquiz" and o._days_since([key], "logoquiz", p[2], now_tr) < LOGO_DAYS:
            recent.update(p[2].split("+"))
    rng = random.Random(f"logo:{now_tr:%Y-%m-%d}:{len(history or ())}")
    pools = [rng.sample([n for n in tier if o._slug(n) not in recent], sum(o._slug(n) not in recent for n in tier))
             for tier in LOGO_TIERS]
    if sum(map(len, pools)) < 4:
        return None  # 30 gündür sorulmamış dört kulüp kalmadı
    teams = []  # (zorluk, kulüp); bir zorluk tükenirse en yakın zorluktan tamamlanır
    for level in range(4):
        for tier in sorted(range(4), key=lambda x: (abs(x - level), -x)):
            found = None
            while pools[tier] and not found:
                name = pools[tier].pop()
                found = name if _crest(name, 600) is not None else None
            if found:
                teams.append((tier, found))
                break
    if len(teams) < 4:
        raise RuntimeError("Logo bilmecesi için 4 arma alınamadı")
    teams = [n for _, n in sorted(teams, key=lambda x: x[0])]
    key = f"logoquiz:{now_tr:%Y-%m-%d}:" + "+".join(sorted(o._slug(n) for n in teams))
    return {"type": "logoquiz", "teams": teams, "seed": key, "key": key, "title": rng.choice(_QUIZ_TITLES),
            "description": "Dört arma, her biri adım adım netleşiyor ve giderek zorlaşıyor. Cevaplar videoda.",
            "cta": "Kaç tanesini bildin?", "hashtags": ["#LogoQuiz", "#Futbol", "#FutbolBilmece"]}


# ---------------------------------------------------------------- logo bilmece: sahne
CREAM, INK = (246, 240, 226), (28, 30, 46)
_LEVELS = (("KOLAY", (34, 160, 90)), ("ORTA", (235, 160, 20)), ("ZOR", (232, 98, 36)), ("EFSANE", (196, 38, 70)))
_INTRO, _ASK, _SHOW, _OUTRO, CARD = .5, 5.0, 1.7, 3.0, 720


def _veils(logo, level: int) -> list:
    """Beyaz kart üstünde armanın 5 adımlık netleşmesi; her zorlukta farklı perde."""
    card = Image.new("RGB", (CARD, CARD), WHITE)
    card.paste(logo, ((CARD - logo.width) // 2, (CARD - logo.height) // 2), logo)
    out = []
    for step in range(5):
        if level == 0:
            out.append(card.filter(ImageFilter.GaussianBlur((70, 50, 36, 25, 17)[step])))
            continue
        src = card
        if level == 2 and step < 3:
            src = card.convert("L").convert("RGB")
        if level == 3:  # yakın plandan uzaklaşır
            z = (.42, .52, .66, .82, 1)[step]
            m = int(CARD * (1 - z) / 2)
            src = card.crop((m, m, CARD - m, CARD - m))
        cells = ((7, 10, 13, 18, 25), (6, 8, 11, 15, 22), (6, 8, 10, 13, 18))[level - 1][step]
        out.append(src.resize((cells, cells), Image.Resampling.BOX).resize((CARD, CARD), Image.Resampling.NEAREST))
    return out


def logoquiz_scene(item: dict) -> tuple:
    teams = item["teams"]
    logos = [_crest(n, 560) for n in teams]
    if len(teams) != 4 or any(x is None for x in logos):
        raise RuntimeError("Logo bilmecesi için 4 arma alınamadı")
    veils = [_veils(x, i) for i, x in enumerate(logos)]
    clear = []
    for logo in logos:
        card = Image.new("RGB", (CARD, CARD), WHITE)
        card.paste(logo, ((CARD - logo.width) // 2, (CARD - logo.height) // 2), logo)
        clear.append(card)
    base = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(base)
    for y in range(40, H, 70):  # noktalı kâğıt
        for x in range(40 + 35 * (y // 70 % 2), W, 70):
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(231, 222, 204))
    o._text(d, 540, 96, "@mansetotesispor", 34, (110, 104, 92), "SemiBold")
    o._text(d, 540, 182, "LOGODAN TAKIMI BİL", 76, INK)
    round_len = _ASK + _SHOW
    end = _INTRO + 4 * round_len
    top, left = 420, (W - CARD) // 2
    small = [badge(n, 116) for n in teams]
    hook = ("Dördünü de bilebilir misin?", "Sonuncuyu bilen çok az!", "Netleşmeden bilene helal olsun!",
            "Kaçıncı adımda tanıyacaksın?")[sum(map(ord, item["seed"])) % 4]

    def slots(img, d, shown):
        for n in range(4):
            x = 210 + 220 * n
            if n < shown:
                _paste(img, small[n], x, 1440)
            else:
                d.ellipse([x - 58, 1382, x + 58, 1498], outline=(180, 168, 140), width=6)
                o._text(d, x, 1440, str(n + 1), 48, (160, 148, 122))

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        if t >= end:
            o._text(d, 540, 290, "4'te kaç yaptın?", 72, _LEVELS[3][1])
            for n, name in enumerate(teams):
                x, y = 300 + 480 * (n % 2), 560 + 450 * (n // 2)
                z = max(.05, o._back((t - end - n * .1) / .35))
                d.rounded_rectangle([x - 210, y - 175, x + 210, y + 215], 36, fill=WHITE, outline=_LEVELS[n][1], width=8)
                if z > .9:
                    _paste(img, badge(name, 280), x, y - 16)
                    o._text(d, x, y + 172, name, 42, INK, "ExtraBold", maxw=380)
            if item.get("comment_cta", True):
                o._text(d, 540, 1350, item["cta"], 60, INK)
                o._text(d, 540, 1430, "Skorunu yoruma yaz", 46, _LEVELS[2][1], "Bold")
            return img
        r = max(0, min(3, int((t - _INTRO) / round_len)))
        u = max(0.0, t - _INTRO - r * round_len)
        label, color = _LEVELS[r]
        answer = u >= _ASK
        o._text(d, 540, 262, hook if r == 0 and not answer else f"Soru {r + 1} / 4", 44, color, "Bold")
        for n, (lab, col) in enumerate(_LEVELS):
            x = 60 + 243 * n
            d.rounded_rectangle([x, 310, x + 231, 376], 33, fill=col if n == r else (228, 218, 198))
            o._text(d, x + 115, 343, lab, 34, WHITE if n == r else (150, 138, 112), "ExtraBold", maxw=200)
        d.rounded_rectangle([left - 22, top - 6, left + CARD + 22, top + CARD + 38], 52, fill=(214, 202, 178))
        d.rounded_rectangle([left - 22, top - 22, left + CARD + 22, top + CARD + 22], 52, fill=WHITE, outline=color, width=12)
        if answer:
            z = max(.6, min(1.06, o._back((u - _ASK) / .35)))
            pic = clear[r] if abs(z - 1) < .01 else clear[r].resize((int(CARD * min(z, 1)),) * 2, Image.Resampling.BILINEAR)
            img.paste(pic, ((W - pic.width) // 2, top + (CARD - pic.height) // 2))
            d.rounded_rectangle([60, 1200, 1020, 1330], 40, fill=color)
            o._text(d, 540, 1265, teams[r], 84, maxw=880)
        else:
            step = min(4, int(u))
            img.paste(veils[r][step], (left, top))
            if u >= _ASK - 3:
                left_s = _ASK - u
                d.ellipse([475, 1200, 605, 1330], fill=color)
                o._text(d, 540, 1265, str(min(3, int(left_s) + 1)), int(74 + 22 * (left_s % 1)))
            else:
                for n in range(5):
                    d.rounded_rectangle([262 + 114 * n, 1250, 362 + 114 * n, 1278], 14,
                                        fill=color if n <= step else (222, 212, 190))
        slots(img, d, r + answer)
        return img

    a = o._Audio(end + _OUTRO)
    a.tone(0, 659, .3, .2, 8)
    a.tone(.15, 988, .5, .2, 7)
    for r in range(4):
        t0 = _INTRO + r * round_len
        root = (262, 294, 330, 349)[r]
        for n in range(5):  # her netleşme adımı bir nota yükselir
            a.tone(t0 + n, root * 2 ** (n * 2 / 12), .4, .2, 9, .15)
        for n in range(int(_ASK * 2)):  # saat tıkırtısı
            _noise(a, t0 + n * .5, .035, .12 if n % 2 else .08, 2 if n % 2 else 5, 11, False)
        for n in range(3):
            a.tone(t0 + _ASK - 3 + n, 1319, .12, .2, 22, 0)
        for n, semi in enumerate((0, 4, 7, 12)):
            a.tone(t0 + _ASK + n * .06, root * 2 * 2 ** (semi / 12), .9, .13, 4.5)
    a.fanfare(end + .1, .2)
    return frame, a


# ---------------------------------------------------------------- penaltı: içerik
def pick_penalty(history, now_tr: datetime) -> dict | None:
    ids = [o._slug(a) + "-" + o._slug(b) for a, b in o.PAIRS]
    pairs = {d: p for d, p in zip(ids, o.PAIRS) if o.pair_free(history, "penalty", d, now_tr)}
    ids = list(pairs)
    i = _oldest(history, "penalty", ids, PENALTY_DAYS, now_tr)
    if i is None:
        return None
    a, b = pairs[ids[i]]
    key = f"penalty:{now_tr:%Y-%m-%d}:{ids[i]}"
    return {"type": "penalty", "home": a, "away": b, "seed": key, "key": key,
            "title": f"{a} - {b}: Penaltılarda kim kazanır?",
            "description": f"{a} ile {b} penaltı düellosunda.\n{NOTICE}.",
            "cta": "Sıradaki düello hangisi olsun?",
            "hashtags": ["#Penaltı", "#Derbi", "#Simülasyon"]}


def shootout(seed) -> tuple:
    """(atışlar, skor). Her atış iki takım için aynı olasılıkla; kurallar gerçek seri penaltı gibi."""
    rng = random.Random(f"penalti:{seed}")
    shots, score, taken = [], [0, 0], [0, 0]
    while True:
        for i in (0, 1):
            x = rng.random()
            result = "gol" if x < .72 else "kurtaris" if x < .91 else "direk"
            side, high = rng.choice((-1, 1)), rng.random()
            shots.append({"team": i, "result": result, "side": side, "high": high,
                          "wrong": rng.random() < .75, "power": rng.random()})
            taken[i] += 1
            score[i] += result == "gol"
            if max(taken) <= 5 and any(score[k] > score[1 - k] + 5 - taken[1 - k] for k in (0, 1)):
                return shots, score
        if taken[0] >= 5 and score[0] != score[1]:
            return shots, score


def good_shootout(seed: str) -> tuple:
    """Yalnız uzunluk süzülür (8-12 atış); kazanana bakılmaz."""
    for n in range(200):
        shots, score = shootout(f"{seed}#{n}")
        if 8 <= len(shots) <= 12:
            return shots, score
    raise RuntimeError("Uygun penaltı serisi bulunamadı")


# ---------------------------------------------------------------- penaltı: sahne
GL, GR, GT, GB = 110, 970, 700, 1130  # kale
SPOT = (540, 1370)
_PH, _AIM, _FLY, _SHOT, _END = 1.4, .75, .42, 2.0, 4.4


def _stadium(tint) -> Image.Image:
    base = o._background((4, 6, 20), (16, 24, 48), [(80, 560, 330, (120, 130, 170)), (1000, 560, 330, (120, 130, 170))])
    d = ImageDraw.Draw(base)
    rng = random.Random(str(tint))
    d.rectangle([0, 660, W, 1040], fill=(14, 16, 34))
    for row in range(16):  # tribün: renkli noktalar
        for x in range(8 + 11 * (row % 2), W, 22):
            c = o._mix(rng.choice((tint[0], tint[1], (90, 90, 120), (60, 60, 90))), (14, 16, 34), .55)
            d.ellipse([x - 7, 672 + row * 23 - 7, x + 7, 672 + row * 23 + 7], fill=c)
    d.rectangle([0, 1040, W, 1090], fill=(30, 36, 70))
    for k, y in enumerate(range(1090, H, 70)):
        d.rectangle([0, y, W, y + 70], fill=(28, 122, 62) if k % 2 else (24, 106, 54))
    d.line([0, GB, W, GB], fill=(230, 240, 232), width=8)
    d.line([GL - 60, GB, 0, 1480], fill=(230, 240, 232), width=6)
    d.line([GR + 60, GB, W, 1480], fill=(230, 240, 232), width=6)
    d.ellipse([SPOT[0] - 34, SPOT[1] + 30, SPOT[0] + 34, SPOT[1] + 46], fill=(235, 242, 236))
    inset = (GL + 70, GT + 55, GR - 70, GB - 45)
    net = (110, 118, 140)
    for k in range(21):
        x, bx = GL + (GR - GL) * k / 20, inset[0] + (inset[2] - inset[0]) * k / 20
        d.line([x, GT, bx, inset[1], bx, inset[3], x, GB], fill=net, width=2)
    for k in range(11):
        y, by = GT + (GB - GT) * k / 10, inset[1] + (inset[3] - inset[1]) * k / 10
        d.line([GL, y, inset[0], by, inset[2], by, GR, y], fill=net, width=2)
    d.line([GL, GB, GL, GT, GR, GT, GR, GB], fill=WHITE, width=20, joint="curve")
    return base


def _keeper(colors) -> Image.Image:
    """Yüzsüz, formalı kaleci silueti; merkezi gövdedir (döndürme için)."""
    a, b = colors
    if sum(a) < 120:
        a, b = b, a
    img = Image.new("RGBA", (340, 400))
    d = ImageDraw.Draw(img)
    skin, edge = (226, 184, 150), (10, 10, 18)

    def limb(p, q, color, width):
        for c, w in ((edge, width + 8), (color, width)):
            d.line([p, q], fill=c, width=w)
            for x, y in (p, q):
                d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=c)
    for s in (-1, 1):
        limb((170 + s * 30, 240), (170 + s * 58, 362), (24, 26, 40), 40)
        limb((170 + s * 48, 150), (170 + s * 128, 74), a, 34)
        d.ellipse([170 + s * 138 - 27, 38, 170 + s * 138 + 27, 92], fill=YELLOW, outline=edge, width=5)
    d.rounded_rectangle([112, 126, 228, 262], 30, fill=a, outline=edge, width=5)
    d.rectangle([150, 130, 190, 258], fill=b)
    d.ellipse([135, 48, 205, 122], fill=skin, outline=edge, width=5)
    return img


def _ball(r: int) -> Image.Image:
    s = r * 6
    img = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, s - 1, s - 1], fill=WHITE, outline=(20, 20, 30), width=s // 22)

    def pent(cx, cy, z, turn):
        d.polygon([(cx + z * math.cos(turn + k * 1.2566), cy + z * math.sin(turn + k * 1.2566)) for k in range(5)],
                  fill=(25, 25, 36))
    pent(s / 2, s / 2, s * .17, -1.57)
    for k in range(5):
        a = -1.57 + k * 1.2566 + .628
        pent(s / 2 + s * .38 * math.cos(a), s / 2 + s * .38 * math.sin(a), s * .09, a)
    return img.resize((2 * r, 2 * r), Image.Resampling.LANCZOS)


def _plan(shot) -> dict:
    """Atışın geometrisi: topun hedefi, sekme noktası ve kalecinin uçtuğu yer."""
    side, high = shot["side"], shot["high"]
    x, y = 540 + side * (250 + 120 * shot["power"]), GB - 70 - high * 290
    dive_side = side
    bounce = None
    if shot["result"] == "gol":
        dive_side = -side if shot["wrong"] else side
    elif shot["result"] == "direk":
        if high > .6:
            x, y, bounce = 540 + side * 250 * shot["power"], GT, (540 + side * 330, 640)
        else:
            x, bounce = (GR if side > 0 else GL), (540 + side * 190, 1260)
        dive_side = -side
    else:
        x, y = 540 + side * (210 + 110 * shot["power"]), GB - 90 - high * 250
        bounce = (x + side * 90, 1300)
    kx = 540 + dive_side * 250
    ky = 1010 - high * 190
    if shot["result"] == "kurtaris":
        kx, ky = x - side * 85, y + 75  # eldiven topa yetişir
    elif shot["result"] == "gol" and not shot["wrong"]:
        kx, ky = 540 + side * 130, 1040  # doğru köşe, yetişemedi
    return {"target": (x, y), "bounce": bounce, "keeper": (kx, ky), "angle": -dive_side * (42 + 40 * (1 - high))}


def penalty_scene(item: dict) -> tuple:
    names = (item["home"], item["away"])
    shots, score = good_shootout(item["seed"])
    plans = [_plan(s) for s in shots]
    pair = [_colors(n) for n in names]
    base = _stadium((pair[0][0], pair[1][0]))
    d = ImageDraw.Draw(base)
    hook = ("Son gülen kim olacak?", "Sinirler kimde daha sağlam?", "Kaleciler sahnede!",
            "Hangi taraf titremez?")[sum(map(ord, "".join(sorted(names)))) % 4]
    o._text(d, 540, 175, "PENALTI DÜELLOSU", 72)
    o._text(d, 540, 248, hook, 44, YELLOW, "Bold")
    for i, y in enumerate((355, 475)):
        d.rounded_rectangle([60, y - 54, 1020, y + 54], 30, fill=(20, 26, 52), outline=o._mix(pair[i][0], WHITE, .7), width=4)
        _paste(base, badge(names[i], 88), 120, y)
        o._text(d, 180, y, names[i], 44, weight="ExtraBold", maxw=330, anchor="lm")
    o._text(d, 540, 1520, NOTICE, 32, (225, 240, 228), "SemiBold")
    keepers = [_keeper(c) for c in pair]
    balls = {r: _ball(r) for r in range(30, 67, 2)}
    end = _PH + len(shots) * _SHOT
    words = {"gol": ("GOL!", YELLOW), "kurtaris": ("KURTARDI!", (110, 215, 255)), "direk": ("DİREK!", (255, 110, 90))}

    def board(img, d, t):
        done = [[], []]
        for n, s in enumerate(shots):
            if t >= _PH + n * _SHOT + _AIM + _FLY:
                done[s["team"]].append(s["result"] == "gol")
        current = max(0, int((t - _PH) / _SHOT))
        slots = max(5, (min(current, len(shots) - 1) // 2) + 1)
        step = min(64, 320 / slots)
        for i, y in enumerate((355, 475)):
            for k in range(slots):
                x, r = 540 + step * k + step / 2, step * .34
                if k < len(done[i]):
                    d.ellipse([x - r, y - r, x + r, y + r], fill=(52, 205, 105) if done[i][k] else (232, 62, 62))
                    if done[i][k]:
                        d.line([x - r * .5, y, x - r * .1, y + r * .45, x + r * .55, y - r * .4], fill=WHITE, width=5)
                    else:
                        for q in (-1, 1):
                            d.line([x - r * .4, y - q * r * .4, x + r * .4, y + q * r * .4], fill=WHITE, width=5)
                else:
                    d.ellipse([x - r, y - r, x + r, y + r], outline=(110, 120, 165), width=4)
            o._text(d, 950, y, str(sum(done[i])), 76, YELLOW)

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        board(img, d, t)
        if t >= end:
            _paste(img, keepers[1], 540, 970)
            z = max(.05, o._back((t - end) / .4))
            win = int(score[1] > score[0])
            top = 580 + int(700 * (1 - z))
            if top < 600:
                d.rounded_rectangle([90, top, 990, top + 800], 48, fill=(16, 20, 44), outline=YELLOW, width=8)
                o._text(d, 540, top + 75, "KAZANAN", 56, YELLOW)
                _paste(img, badge(names[win], 300), 540, top + 300)
                o._text(d, 540, top + 510, names[win], 76, maxw=800)
                o._text(d, 540, top + 610, f"{score[0]} - {score[1]}", 100, YELLOW)
                if item.get("comment_cta", True):
                    o._text(d, 540, top + 700, item["cta"], 42, maxw=820)
                    o._text(d, 540, top + 752, "Yoruma yaz", 34, YELLOW, "Bold")
            return img
        if t < _PH:
            _paste(img, keepers[1], 540 + 26 * math.sin(t * 7), 970)
            _paste(img, balls[64], *SPOT)
            d.rounded_rectangle([150, 565, 930, 665], 50, fill=YELLOW)
            o._text(d, 540, 615, "Sence kim kazanır?", 56, DARK, maxw=720)
            return img
        n = min(len(shots) - 1, int((t - _PH) / _SHOT))
        u = t - _PH - n * _SHOT
        shot, plan = shots[n], plans[n]
        i = shot["team"]
        fly = max(0.0, min(1.0, (u - _AIM) / _FLY))
        dive = o._ease((u - _AIM - .06) / (_FLY - .04))
        kx, ky = plan["keeper"]
        x0 = 540 + (26 * math.sin(u * 11) if u < _AIM else 0)
        keeper = keepers[1 - i]
        if dive > 0:
            keeper = keeper.rotate(plan["angle"] * dive, resample=Image.Resampling.BICUBIC, expand=True)
        keeper_at = (x0 + (kx - x0) * dive, 970 + (ky - 970) * dive)
        tx, ty = plan["target"]
        bx, by = SPOT[0] + (tx - SPOT[0]) * fly, SPOT[1] + (ty - SPOT[1]) * fly - 70 * math.sin(math.pi * fly)
        r = 64 - 30 * fly
        after = u - _AIM - _FLY
        if after > 0:
            k = o._ease(after / .45)
            if plan["bounce"]:
                bx, by = tx + (plan["bounce"][0] - tx) * k, ty + (plan["bounce"][1] - ty) * k
                r = 34 + (14 * k if plan["bounce"][1] > 900 else 0)
            else:  # filede aşağı süzülür
                by = ty + (GB - 80 - ty) * k * .6
        ball = balls[int(r / 2) * 2]
        saved = shot["result"] == "kurtaris"
        if not saved:
            _paste(img, ball, bx, by)
        _paste(img, keeper, *keeper_at)
        if saved:
            _paste(img, ball, bx, by)
        if after <= 0:
            d.rounded_rectangle([150, 565, 930, 665], 50, fill=(18, 22, 46), outline=WHITE, width=3)
            sudden = "SERİ: " if n >= 10 else ""
            o._text(d, 540, 615, f"{sudden}Atışta: {names[i]}", 48, maxw=720)
        else:
            text, color = words[shot["result"]]
            o._text(d, 540, 615, text, max(13, int(120 * o._back(after / .25))), color, maxw=900,
                    stroke_width=8, stroke_fill=(10, 12, 26))
        return img

    a = o._Audio(end + _END)
    _noise(a, 0, a.dur, .035, 40, 21, False)
    a.tone(.1, 2100, .55, .10, 2, .5)
    a.whoosh(.6, .8, .08)
    for n, s in enumerate(shots):
        t = _PH + n * _SHOT
        for k, v in ((0, .5), (.17, .3), (.46, .5), (.63, .3)):  # kalp atışı
            a.kick(t + k, v)
        a.tone(t + _AIM - .03, 150, .12, .5, 30, .9)
        _noise(a, t + _AIM - .03, .08, .3, 3, n, False)
        hit = t + _AIM + _FLY
        if s["result"] == "gol":
            _noise(a, hit, .95, .26, 14, 30 + n)
            a.tone(hit, 784, .45, .12, 5)
            a.tone(hit + .09, 1175, .55, .12, 5)
        elif s["result"] == "kurtaris":
            a.kick(hit, .6)
            _noise(a, hit + .05, .7, .13, 70, 30 + n)
        else:
            for f in (1420, 2130, 3010):
                a.tone(hit, f, .8, .09, 6, 0)
            _noise(a, hit + .1, .7, .11, 50, 30 + n)
    a.tone(end, 2100, .3, .12, 3, .5)
    a.tone(end + .35, 2100, .8, .12, 3, .5)
    _noise(a, end + .3, 3.2, .2, 12, 99)
    a.fanfare(end + .8, .2)
    return frame, a


PICKERS = {"marble": pick_marble, "logoquiz": pick_logoquiz, "penalty": pick_penalty}
SCENES = {"marble": marble_scene, "logoquiz": logoquiz_scene, "penalty": penalty_scene}
