"""Gol maketinin sahnesi: denetlenmiş gol adımlarından (gol_maket_veri.validate) oyuncu ve top hareketi.

Saha metre cinsinden: hücum hep yukarı, kale çizgisi y=0, kale ortası x=34; sol kanat x küçük. Topa dokunanlar ve
sıraları maç yazısından gelir; yazıda yeri geçmeyen oyuncuların konumu temsilidir. Sonuç 60 Hz örneklenir.
"""
from __future__ import annotations

import math
import random

import numpy as np

HZ = 60
CX = 34.0
AFTER = 5.5          # golden sonra oynanan sahne süresi (sn)
SET_PIECES = ("korner", "serbest_vurus", "penalti", "tac")
PASS_SPEED = {"orta": 14.5, "pas": 13.0, "ara_pas": 14.5, "indirme": 10.5, "korner": 16.0, "serbest_vurus": 16.0,
              "tac": 11.0, "savunmadan_seken": 14.0, "kurtarilan_sut": 21.0}
ARC = {"orta": 2.7, "korner": 3.4, "serbest_vurus": 3.0, "tac": 2.2, "indirme": 0.35}
ZONES = {
    "sol_kanat": (8.5, 14.5), "sag_kanat": (59.5, 14.5), "sol_cizgi": (14.5, 3.0), "sag_cizgi": (53.5, 3.0),
    "sol_capraz": (24.0, 9.5), "sag_capraz": (44.0, 9.5), "sol_capraz_disi": (22.5, 20.0), "sag_capraz_disi": (45.5, 20.0),
    "ceza_yayi": (34.5, 18.6), "ceza_disi": (35.5, 22.5), "ceza_sahasi": (35.0, 11.5), "penalti_noktasi": (34.0, 11.0),
    "altipas": (34.6, 5.0), "altipas_gerisi": (36.6, 7.2), "kale_onu": (34.8, 4.8), "orta_alan": (33.0, 40.0),
    "savunma_arkasi": (33.0, 17.0), "sol_korner": (0.4, 0.4), "sag_korner": (67.6, 0.4),
}


def spline(keys, t):
    """Zaman anahtarlı Hermite eğrisi (eğim sınırlı: hedefi aşıp geri dönmez). t dizi olabilir."""
    k = np.asarray([(a[0], a[1], a[2]) for a in keys], float)
    t = np.asarray(t, float)
    if len(k) == 1:
        return np.broadcast_to(k[0, 1:], t.shape + (2,)).copy()
    h = np.diff(k[:, 0])[:, None]
    s = np.diff(k[:, 1:], axis=0) / h
    m = np.zeros((len(k), 2))
    m[0] = s[0]
    prod = s[:-1] * s[1:]
    total = s[:-1] + s[1:]
    m[1:-1] = np.where(prod > 0, 2 * prod / np.where(prod > 0, total, 1), 0)
    q = np.clip(t, k[0, 0], k[-1, 0])
    i = np.clip(np.searchsorted(k[:, 0], q, side="right") - 1, 0, len(k) - 2)
    hh = h[i]
    u = ((q - k[i, 0]) / hh[..., 0])[..., None]
    return ((2*u**3 - 3*u*u + 1) * k[i, 1:] + (u**3 - 2*u*u + u) * m[i] * hh
            + (-2*u**3 + 3*u*u) * k[i + 1, 1:] + (u**3 - u*u) * m[i + 1] * hh)


def _side(steps: list) -> int:
    """Atağın geldiği taraf: -1 sol, 1 sağ (yazıda yoksa sol)."""
    for s in steps:
        if s["bolge"].startswith("sol"):
            return -1
        if s["bolge"].startswith("sag"):
            return 1
    return -1


def _spots(steps: list, rnd: random.Random) -> list:
    """Her dokunuşun topla buluştuğu nokta."""
    side = _side(steps)
    out: list = []
    n = len(steps)
    for i, s in enumerate(steps):
        zone, tip, last = s["bolge"], s["tip"], i == n - 1
        prev = steps[i - 1]["tip"] if i else ""
        if tip == "penalti":
            p = (CX, 11.0)
        elif tip == "korner":
            p = ZONES["sol_korner" if side < 0 else "sag_korner"]
        elif tip == "tac":
            p = (0.3 if side < 0 else 67.7, 20.0)
        elif zone == "on_direk":
            p = (CX + side * 3.4, 4.2)
        elif zone == "arka_direk":
            p = (CX - side * 4.2, 4.6)
        elif zone in ZONES:
            p = ZONES[zone]
        elif i and steps[i - 1]["oyuncu"] == s["oyuncu"] != "bilinmiyor" and prev != "kurtarilan_sut":
            q = out[-1]                           # aynı oyuncu sürüyor: kaleye doğru birkaç metre
            d = math.dist(q, (CX, 3.0)) or 1
            p = (q[0] + (CX - q[0]) / d * 5, max(3.0, q[1] + (3.0 - q[1]) / d * 5))
        elif last:
            p = (CX - side * 2.0, 6.5) if prev in ("orta", "korner", "indirme", "kurtarilan_sut") else (CX - side * 3.0, 12.0)
        elif tip == "kurtarilan_sut":
            p = (CX - side * 4.0, 9.5)
        elif tip in ("orta", "serbest_vurus"):
            p = (CX + side * 24, 16.0)
        elif i and prev in ("korner", "orta"):
            p = (CX + side * 2.5, 6.0)
        else:                                     # yeri yazılmayan ara pas/çalım: atak kaleye doğru ilerler
            rest = n - 1 - i
            p = (CX + side * (5 + 3 * (i % 2)), min(36.0, 17.0 + 7.0 * rest))
        p = (p[0] + rnd.uniform(-.5, .5), p[1] + (0 if tip in SET_PIECES else rnd.uniform(-.4, .4)))
        if out:
            q, same = out[-1], steps[i - 1]["oyuncu"] == s["oyuncu"] != "bilinmiyor"
            d = math.dist(p, q)
            low = 2.6 if same else 4.2
            if d < low:                           # iki dokunuş üst üste binmesin
                if same:
                    p = (p[0], max(3.0, q[1] - low)) if q[1] - low > 3 else (p[0] - side * low, p[1])
                elif zone == "bilinmiyor" or last:
                    p = (q[0] - side * low, p[1])
                else:
                    p = (q[0] - side * low, p[1] + .8)
        out.append(p)
    return out


def _target(step: dict, shot: tuple, side: int) -> float:
    """Topun kale çizgisini geçtiği x. Kaleci sahaya bakar: solu, hücumcunun sağıdır."""
    k = step.get("kose", "")
    s = 1 if shot[0] > CX + .6 else -1 if shot[0] < CX - .6 else -side
    if k == "kaleci_sol":
        return CX + 2.5
    if k == "kaleci_sag":
        return CX - 2.5
    if k == "yakin":
        return CX + s * 2.6
    if k == "uzak":
        return CX - s * 2.6
    return CX - s * 2.5 if shot[1] > 8 else CX + s * 2.4


def timeline(steps: list, rnd: random.Random) -> dict:
    """Topun parçaları ve dokunuş anları. Parça: (t0, t1, a, b, z0, z1, yay, tür, taşıyan)."""
    spots, side = _spots(steps, rnd), _side(steps)
    seg, touches, t = [], [], 0.0
    first, p = steps[0], spots[0]
    if first["tip"] in SET_PIECES:
        t = 1.5
        seg.append(dict(t0=0, t1=t, a=p, b=p, k="dur"))
    else:                                          # ilk oyuncu topla gelir
        t = 1.4
        gx, gy = (-side * .15, -1.0) if abs(p[0] - CX) > 14 else ((CX - p[0]) * .03, -1.0)
        ln = math.hypot(gx, gy)
        a = (p[0] - gx / ln * 6.2, p[1] - gy / ln * 6.2)
        if first["tip"] == "top_kapma":
            a = (p[0] + side * 1.5, p[1] - 5.0)    # top rakipteyken ters yöne geliyor
        seg.append(dict(t0=0, t1=t, a=a, b=p, k="sur", who=0 if first["tip"] != "top_kapma" else "rakip"))
    touches.append(dict(i=0, t=t, p=p))
    z = 0.0
    saves = []
    for i, s in enumerate(steps[:-1]):
        q, nxt = spots[i + 1], steps[i + 1]
        zq = 1.95 if nxt["tip"] == "kafa" or (nxt["tip"] == "indirme" and s["tip"] in ("orta", "korner")) else .15
        if s["oyuncu"] == nxt["oyuncu"] != "bilinmiyor" and s["tip"] not in ("kurtarilan_sut", "savunmadan_seken"):
            d = max(.45, math.dist(p, q) / 5.6)
            seg.append(dict(t0=t, t1=t + d, a=p, b=q, k="sur", who=i))
            t, zq = t + d, 0.0
        elif s["tip"] == "kurtarilan_sut":
            m = (CX + (1.3 if q[0] > CX else -1.3), 1.5)
            d = max(.4, math.dist(p, m) / PASS_SPEED["kurtarilan_sut"])
            seg.append(dict(t0=t, t1=t + d, a=p, b=m, z0=z, z1=.6, h=.1, k="pas", tip=s["tip"]))
            saves.append((t + d, m))
            d2 = max(.55, math.dist(m, q) / 9)
            seg.append(dict(t0=t + d, t1=t + d + d2, a=m, b=q, z0=.6, z1=.15, h=.3, k="pas", tip="sekme"))
            t += d + d2
            zq = .15
        elif s["tip"] == "savunmadan_seken":
            u = math.dist(p, q) or 1
            m = (q[0] + (p[0] - q[0]) / u * 2.6 - side * .3, max(2.5, q[1] - 1.9))
            d = max(.5, math.dist(p, m) / PASS_SPEED["orta"])
            seg.append(dict(t0=t, t1=t + d, a=p, b=m, z0=z, z1=1.0, h=1.6 if u > 14 else .2, k="pas", tip=s["tip"]))
            seg.append(dict(t0=t + d, t1=t + d + .5, a=m, b=q, z0=1.0, z1=.15, h=.4, k="pas", tip="sekme", defl=True))
            t += d + .5
            zq = .15
        else:
            tip = s["tip"] if s["tip"] in PASS_SPEED else "pas"
            dist = math.dist(p, q)
            d = max(.5, dist / PASS_SPEED[tip])
            h = ARC.get(tip, 0) * min(1, dist / 16)
            seg.append(dict(t0=t, t1=t + d, a=p, b=q, z0=z, z1=zq, h=h, k="pas", tip=tip))
            t += d
            # Topu alıp kaleye dönen golcü: tek vuruş yazmıyorsa ve uzaktaysa kısa bir kontrol
            if nxt is steps[-1] and nxt["tip"] == "sut" and q[1] > 8.5 and tip in ("pas", "ara_pas"):
                ang = math.atan2(0 - q[1], CX - q[0])
                r = 3.0 if tip == "ara_pas" else 1.8
                q2 = (q[0] + math.cos(ang) * r, q[1] + math.sin(ang) * r)
                touches.append(dict(i=i + 1, t=t, p=q, al=True))
                seg.append(dict(t0=t, t1=t + r / 4.6, a=q, b=q2, k="sur", who=i + 1))
                t, q, zq = t + r / 4.6, q2, 0.0
        p, z = q, zq
        touches.append(dict(i=i + 1, t=t, p=p))
    last = steps[-1]
    gx = _target(last, p, side)
    d = max(.3, math.dist(p, (gx, 0)) / (17 if last["tip"] == "kafa" else 23))
    zg = .5 if last["tip"] == "kafa" else 1.5 if last["tip"] == "serbest_vurus" else .7
    h = 1.9 if last["tip"] == "serbest_vurus" else .1
    goal = t + d
    ex = gx + (gx - p[0]) / max(3, p[1]) * 1.6
    ex = min(CX + 3.2, max(CX - 3.2, ex))
    seg.append(dict(t0=t, t1=goal, a=p, b=(gx, 0.0), z0=z, z1=zg, h=h, k="sut"))
    seg.append(dict(t0=goal, t1=goal + .1, a=(gx, 0.0), b=(ex, -1.7), z0=zg, z1=zg * .85, k="ag"))
    seg.append(dict(t0=goal + .1, t1=goal + .9, a=(ex, -1.7), b=(ex - .2, -1.1), z0=zg * .85, k="dus"))
    return dict(seg=seg, touch=touches, goal=goal, shot=t, side=side, saves=saves, gx=gx)


def _ball(seg: list, t: np.ndarray) -> np.ndarray:
    out = np.zeros((len(t), 3))
    for n, s in enumerate(seg):
        m = (t >= s["t0"]) if n == len(seg) - 1 else (t >= s["t0"]) & (t < s["t1"])
        u = np.clip((t[m] - s["t0"]) / (s["t1"] - s["t0"]), 0, 1)
        a, b = np.array(s["a"], float), np.array(s["b"], float)
        e = u
        if s["k"] == "sur":                        # ayakta küçük açılmalar
            e = u - np.sin(u * 2 * np.pi * max(1, round((s["t1"] - s["t0"]) * 2.1))) * .018
        elif s["k"] == "pas" and not s.get("h"):
            e = 1.14 * u - .14 * u * u
        out[m, :2] = a + (b - a) * e[:, None]
        z0, z1 = s.get("z0", 0), s.get("z1", 0)
        z = z0 + (z1 - z0) * u + 4 * s.get("h", 0) * u * (1 - u)
        if s["k"] == "dus":
            z = z0 * np.abs(np.cos(u * np.pi * 1.5)) * (1 - u) ** 1.5
        out[m, 2] = z
    return out


def _actor_keys(idx: list, tl: dict, steps: list, scorer: bool, rnd: random.Random) -> list:
    """Topa dokunan oyuncunun yolu: topun arkasında, dokunuş anında top ayağında."""
    side, goal = tl["side"], tl["goal"]
    keys = []
    ts = [x for x in tl["touch"] if x["i"] in idx]
    carr = [s for s in tl["seg"] if s["k"] == "sur" and s["who"] in idx]
    pts = {round(x["t"], 3): x["p"] for x in ts}
    for s in carr:
        pts[round(s["t0"], 3)], pts[round(s["t1"], 3)] = s["a"], s["b"]
    head = steps[idx[-1]]["tip"] == "kafa"
    for t, p in sorted(pts.items()):
        d = np.array([CX, -2.0]) - p
        d /= np.hypot(*d)
        off = .12 if head else .55
        keys.append((t, p[0] - d[0] * off, p[1] - d[1] * off))
    t0, x0, y0 = keys[0]
    if t0 > .3:
        tip0 = steps[idx[0]]["tip"]
        if t0 <= 1.6 and tip0 in SET_PIECES:       # duran top: kısa koşu
            back = 3.2
            dx, dy = (side * .8, .5) if tip0 in ("korner", "tac") else (side * .25, 1.0)
            ln = math.hypot(dx, dy)
            keys.insert(0, (.55, x0 + dx / ln * back, y0 + dy / ln * back))
        else:
            run = min(17.0, 4.6 * t0)
            sx = x0 + (rnd.uniform(.1, .35) * run * (1 if x0 > CX else -1))
            keys.insert(0, (0, min(65, max(3, sx)), y0 + run * .93))
    t1, x1, y1 = keys[-1]
    if scorer:
        out = 1 if x1 >= CX else -1
        keys += [(goal + .35, x1 - out * .1, max(2.5, y1 - 1.3)), (goal + 2.4, x1 + out * 7.5, max(5.5, y1 + 3.0)),
                 (goal + AFTER, x1 + out * 9, max(6.2, y1 + 4))]
    else:
        gx, gy = tl["touch"][-1]["p"]
        out = 1 if gx >= CX else -1
        keys.append((max(t1 + .8, goal), x1 + (gx - x1) * .12, y1 + max(-2.2, (gy + 4 - y1) * .25)))
        ex, ey = gx + out * 6 + rnd.uniform(-2.5, 1.5), max(8.5, gy + 7) + rnd.uniform(0, 3)
        far = math.dist((ex, ey), keys[-1][1:])
        w = min(1, 5.4 * (AFTER - .6) / far)
        keys.append((goal + AFTER, keys[-1][1] + (ex - keys[-1][1]) * w, keys[-1][2] + (ey - keys[-1][2]) * w))
    return keys


def _free(track, others: list, ball, upto: int, gap: float, ball_gap: float) -> bool:
    b = ball[:upto]
    d = np.hypot(track[:upto, 0] - b[:, 0], track[:upto, 1] - b[:, 1])
    if (d[b[:, 2] < 2.2] < ball_gap).any():
        return False
    return all((np.hypot(*(track - o).T) > gap).all() for o in others)


def build(goal: dict, seed: int = 0) -> dict:
    """Denetlenmiş gol -> sahne sözlüğü. Denetim uyarısı kalmayana kadar farklı yerleşim dener; olmazsa ValueError."""
    why = "?"
    for n in range(12):
        sc, warn = _try(goal, random.Random(seed * 101 + n))
        if not warn:
            return sc
        why = warn[0]
    raise ValueError(f"sahne kurulamadı: {why}")


def _try(goal: dict, rnd: random.Random) -> tuple:
    steps = goal["adimlar"]
    tl = timeline(steps, rnd)
    G, side, shot = tl["goal"], tl["side"], tl["touch"][-1]["p"]
    end = G + AFTER
    t = np.arange(int(end * HZ) + 2) / HZ
    ball = _ball(tl["seg"], t)
    gi = int(G * HZ)
    warn: list = []
    players: list = []

    def put(name, team, keys, **kw):
        pos = spline(keys, t)
        players.append(dict(name=name, team=team, pos=pos, kicks=[], pose=[], dive=0, **kw))
        return players[-1]

    # Topa dokunanlar
    order: dict = {}
    for i, s in enumerate(steps):
        order.setdefault(s["oyuncu"] if s["oyuncu"] != "bilinmiyor" else f"?{i}", []).append(i)
    for name, idx in order.items():
        p = put(name, "A", _actor_keys(idx, tl, steps, len(steps) - 1 in idx, rnd), aktor=True)
        for i in idx:
            tt = [x for x in tl["touch"] if x["i"] == i][-1]["t"]
            if steps[i]["tip"] not in ("kafa", "top_kapma", "calim", "tac"):
                p["kicks"].append([round(tt, 3), 1 if side < 0 else -1])
    actors = {i: p for p in players for i in order[p["name"]]}

    if steps[0]["tip"] == "top_kapma":              # topu kaptıran rakip
        a, b = tl["seg"][0]["a"], tl["seg"][0]["b"]
        d = np.array(b, float) - a
        d /= np.hypot(*d)
        put("kaptiran", "B", [(0, *(a - d * .6)), (1.4, *(b - d * 1.15)), (2.2, *(b - d * .8 + (side * .8, 0))), (end, b[0] + side * 2, b[1] - 3)])

    for n, sg in enumerate(x for x in tl["seg"] if x.get("defl")):   # topun sektiği savunmacı
        mx, my = sg["a"]
        put(f"sek{n}", "B", [(0, mx + side * 1.5, my + 5), (sg["t0"], mx, my - .45), (sg["t0"] + 1.2, mx - side * .8, max(2.6, my - .9)),
                             (end, mx - side, max(3, my))])

    # Kaleci: top ile kale arasında; gol vuruşunda uzanır ama yetişemez
    k = []
    for tt in np.linspace(0, tl["shot"], 5):
        b = ball[min(len(ball) - 1, int(tt * HZ))]
        k.append((tt, CX + max(-2.3, min(2.3, (b[0] - CX) * .11)), 1.5 if b[1] < 25 else 3.0))
    if steps[-1]["tip"] == "penalti":
        k = [(0, CX, .3), (tl["shot"], CX, .3)]
    for ts, m in tl["saves"]:
        k = [x for x in k if abs(x[0] - ts) > .5] + [(ts, m[0] - (.75 if m[0] > CX else -.75), 1.1)]
    k.sort()
    kx = k[-1][1]
    if abs(tl["gx"] - kx) < 1.75:
        kx = tl["gx"] - math.copysign(1.75, tl["gx"] - CX)
        k[-1] = (k[-1][0], kx, k[-1][2])
    k.append((end, kx + math.copysign(.35, tl["gx"] - kx), k[-1][2]))
    gk = put(goal.get("kaleci") or "K", "G", k)
    gk["dive"] = -1 if tl["gx"] > kx else 1
    for ts, _m in tl["saves"]:
        gk["pose"].append([round(ts - .2, 3), round(ts + .75, 3), "block"])
    gk["pose"].append([round(tl["shot"] + .12, 3), round(end, 3), "block"])

    def place(name, team, cand, gap=1.0, ball_gap=1.25, tries=260):
        for n in range(tries):
            keys = cand(n)
            tr = spline(keys, t)
            sp = np.hypot(*np.diff(tr, axis=0).T) * HZ
            if sp.max() > 7.6 or not _free(tr, [p["pos"] for p in players], ball, gi + 12, gap, ball_gap):
                continue
            return put(name, team, keys)
        warn.append(f"{name} yerleşmedi")
        return None

    u = rnd.uniform
    # Orta/ara pas anında ofsayt çizgisini tutan savunmacı
    recv = []
    for s in tl["seg"]:
        if s["k"] == "pas" and s.get("tip") not in ("korner", "tac", "sekme", "kurtarilan_sut", "savunmadan_seken"):
            j = next((x["i"] for x in tl["touch"] if abs(x["t"] - s["t1"]) < .01), None)
            if j is not None:
                recv.append((s["t0"], actors[j], s["a"][1]))

    def line_y(tt):
        ys = [min(spline_at(r, tt), by) for t0, r, by in recv if abs(t0 - tt) < .05]
        return min(ys) - .8 if ys else None

    def spline_at(p, tt):
        return float(p["pos"][min(len(t) - 1, int(tt * HZ)), 1])

    drop = 1.0 if ball[0, 1] < 12 else 1.7          # savunma atakla birlikte geri gelir
    penalty = steps[-1]["tip"] == "penalti"
    if recv:
        ys = [(tt, max(2.6, line_y(tt))) for tt, _r, _b in recv]
        ys = [(tt, min([y] + [y2 + 5.2 * (t2 - tt) for t2, y2 in ys if t2 > tt])) for tt, y in ys]

        def cand(n):
            x = CX - side * u(-9, 13)
            out = [(tt, x + u(-1, 1), y) for tt, y in ys]
            y0 = min(out[0][2] + 2.2 * out[0][0] * drop, out[0][2] + 9)
            return [(-.01, x + u(-2, 2), y0)] + out + [(max(G, out[-1][0] + .4), out[-1][1] + u(-1.5, 1.5), max(2.6, out[-1][2] - u(-1, 1.2))),
                                                      (end, out[-1][1], max(3.0, out[-1][2] + 1))]
        place("d0", "B", cand)

    # Adam adama: her dokunuşta en yakın savunmacı 1,6-3,2 m
    for name, idx in order.items():
        if penalty or steps[idx[0]]["tip"] in ("korner", "tac", "serbest_vurus"):
            continue
        a = actors[idx[0]]["pos"]
        tt = [x for x in tl["touch"] if x["i"] == idx[-1]][-1]["t"]

        def cand(n, a=a, tt=tt):
            r, w = u(1.5, 2.1 + n * .012), u(0, 2 * math.pi)
            ox, oy = math.cos(w) * r, math.sin(w) * r * .9
            f = lambda q: a[min(len(a) - 1, int(q * HZ))]
            late = u(.75, 1.25)
            return [(0, f(0)[0] + ox * 1.6, max(3, f(0)[1] + oy - 1.0)), (tt * .55, f(tt * .55)[0] + ox * 1.25, max(2.8, f(tt * .55)[1] + oy * late)),
                    (tt, f(tt)[0] + ox, max(2.4, f(tt)[1] + oy)), (max(G, tt + .3) + .5, f(tt)[0] + ox * 1.4, max(2.8, f(tt)[1] + oy * 1.4)),
                    (end, f(tt)[0] + ox * 1.8, max(3.2, f(tt)[1] + oy * 1.8))]
        place(f"m{idx[0]}", "B", cand)

    by_end = max(6.0, min(20.0, shot[1] + 3))
    left = 6 - sum(p["team"] == "B" for p in players)
    for j in range(max(2, left)):                    # ceza sahasını dolduran savunmacılar
        def cand(n, j=j):
            x, y = CX + u(-13, 13), u(17.5, 23) if penalty else u(4.5, by_end + 4)
            if steps[-1]["tip"] == "serbest_vurus" and j < 4:   # baraj
                bx, by = shot
                d = math.dist((bx, by), (CX, 0))
                x = bx + (CX - bx) / d * 9.15 + (j - 1.5) * .95 - side * .9
                return [(0, x + n * .004, by - by / d * 9.15), (end, x + n * .004, by - by / d * 9.15)]
            dy = 0 if penalty else min(11, 2.4 * G) * u(.5, 1) * (drop - .6)
            return [(0, x + u(-3, 3), y + dy), (G * .6, x + u(-1, 1), y + dy * .3), (G, x, y), (end, x + u(-2, 2), y + u(-1, 2))]
        wall = steps[-1]["tip"] == "serbest_vurus"
        place(f"s{j}", "B", cand, gap=.7 if wall else 1.0, ball_gap=.0 if wall else 1.25)

    for j in range(4 if len(order) < 4 else 3):      # hücum desteği: topun gerisinden gelir
        def cand(n, j=j):
            x, y = CX + u(-20, 20), max(shot[1] + 2.5, 9) + u(0, 13)
            if penalty:
                y = u(17.5, 25)
            dy = 0 if penalty else min(13, 3.0 * G) * u(.6, 1)
            out = 1 if shot[0] >= CX else -1
            ex, ey = shot[0] + out * 6 + u(-3.5, 3), max(8.5, shot[1] + 6) + u(0, 5)
            w = min(1, 5.2 * (AFTER - .3) / max(.1, math.dist((ex, ey), (x, y))))
            return [(0, x + u(-2, 2), y + dy), (G * .6, x + u(-1, 1), y + dy * .35), (G + .3, x, y),
                    (end, x + (ex - x) * w, y + (ey - y) * w)]
        place(f"h{j}", "A", cand, gap=.75)

    # Sevinç, üzüntü, hız, yön
    for n, p in enumerate(players):
        if p["team"] == "A":
            p["pose"].append([round(G + .1 + .04 * (n % 5), 3), 99, "cheer"])
        elif p["team"] == "B" and n % 2:
            p["pose"].append([round(G + .5, 3), 99, "sad"])
        v = np.gradient(p["pos"], 1 / HZ, axis=0)
        sp = np.hypot(v[:, 0], v[:, 1])
        p["sp"], p["phase"] = sp, np.cumsum(sp) / HZ * 2.25 + n
        if sp[:gi].max() > 9.2:
            warn.append(f"{p['name']} çok hızlı {sp.max():.1f}")
        want = np.where(sp > 1.3, np.arctan2(v[:, 1], v[:, 0]), np.arctan2(ball[:, 1] - p["pos"][:, 1], ball[:, 0] - p["pos"][:, 0]))
        if p["team"] == "G":
            want = np.full(len(t), math.pi / 2)
        a, face = float(want[0]), np.zeros(len(t))
        for i, w in enumerate(want):
            a += max(-.15, min(.15, (w - a + math.pi) % (2 * math.pi) - math.pi))
            face[i] = a
        p["face"] = face
    warn += _check(players, ball, tl, recv, actors, gi)
    cap = [(0.0 if n == 0 else x["t"], x["i"]) for n, x in enumerate(tl["touch"]) if not x.get("al")]
    scene = dict(goal=G, shot=tl["shot"], end=end, side=side, ball=ball, players=players, steps=cap, shot_at=shot, gx=tl["gx"],
                 last_pass=max([s["t0"] for s in tl["seg"] if s["k"] == "pas"], default=max(0, tl["shot"] - 1.3)),
                 kicks=[(s["t0"], 1.0 if s["k"] == "sut" else .7) for s in tl["seg"] if s["k"] in ("pas", "sut") and s.get("tip") != "sekme"])
    return scene, warn


def _check(players, ball, tl, recv, actors, gi) -> list:
    warn = []
    jump = np.hypot(*np.diff(ball[:, :2], axis=0).T).max()
    if jump > .6:
        warn.append(f"top sıçradı {jump:.2f}")
    for x in tl["touch"]:
        n = int(round(x["t"] * HZ))
        d = math.dist(actors[x["i"]]["pos"][n], ball[n, :2])
        if d > 1.1:
            warn.append(f"dokunuş uzak {d:.1f}")
    for t0, r, by in recv:
        n = int(t0 * HZ)
        line = sorted(p["pos"][n, 1] for p in players if p["team"] in "BG")[1]
        if r["pos"][n, 1] < min(line, by) - .05:
            warn.append(f"ofsayt görüntüsü {r['name']}")
    act = [p for p in players if p.get("aktor")]
    for i, p in enumerate(act):
        for q in act[i + 1:]:
            if np.hypot(*(p["pos"][:gi] - q["pos"][:gi]).T).min() < .6:
                warn.append(f"çakışma {p['name']} {q['name']}")
    return warn
