# -*- coding: utf-8 -*-
"""Maç sonu videosunun gol sahneleri (furkan 25.12.2026: "goller teker teker detaylı animasyonlu olsun").

Her gol ayrı bir sahne: takım renginde zemin, skor tabelası, şut, uçan top, atlayan kaleci, sallanan ağ, "GOL!",
dakika, golcü ve ayrıntısı (asist, penaltı, kendi kalesine, maçtaki kaçıncı golü, hat-trick).
Top ve kaleci temsilidir (simge çizim), golün gerçek gelişimini anlatmaz; yazılan her bilgi maç verisindendir.
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFilter

import data_reels as dr
import takim_logo
import tr_names

W, H = dr.W, dr.H
GOLD = (250, 204, 21)
INK = (7, 11, 22)
WHITE = (255, 255, 255)

GOAL_L, GOAL_R, GOAL_T, GOAL_B = 120, W - 120, 640, 1060      # kale ağzı
BACK = (200, 700, W - 200, 1010)                              # ağın arka yüzü (derinlik)
SHOT = 0.30            # şutun çekildiği an
HIT = 0.95             # topun ağa değdiği an


def _background(color: tuple, seed: int) -> Image.Image:
    q = 4
    w, h = W // q, H // q
    small = Image.new("RGB", (w, h), INK)
    d = ImageDraw.Draw(small)
    cx, cy = w // 2, 850 // q
    rnd = random.Random(seed)
    for i in range(36):  # merkezden yayılan ışınlar
        a = i * math.tau / 36 + rnd.uniform(-0.03, 0.03)
        d.polygon([(cx, cy), (cx + math.cos(a) * h, cy + math.sin(a) * h),
                   (cx + math.cos(a + 0.07) * h, cy + math.sin(a + 0.07) * h)], fill=dr._mix(INK, color, 0.34))
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse([cx - 120, cy - 120, cx + 120, cy + 120], fill=170)
    small.paste(dr._mix(INK, color, 0.55), (0, 0, w, h), glow.filter(ImageFilter.GaussianBlur(40)))
    im = small.filter(ImageFilter.GaussianBlur(1)).resize((W, H), Image.BICUBIC)
    shade = Image.new("L", (1, H))
    for y in range(H):
        edge = max(0.0, 1 - y / 560, (y - 1080) / 420)
        shade.putpixel((0, y), int(225 * min(1.0, edge)))
    im.paste(INK, (0, 0, W, H), shade.resize((W, H)))
    d = ImageDraw.Draw(im)
    d.rectangle([0, GOAL_B + 4, W, GOAL_B + 12], fill=(226, 232, 240))  # kale çizgisi
    return im


def _net(d: ImageDraw.ImageDraw, hit: tuple, bulge: float, color: tuple):
    """Kale ağı: ızgara noktaları topun değdiği yerin çevresinde dışarı itilir."""
    nx, ny = 22, 11
    bx0, by0, bx1, by1 = BACK

    def point(i, j):
        x = bx0 + (bx1 - bx0) * i / nx
        y = by0 + (by1 - by0) * j / ny
        dx, dy = x - hit[0], y - hit[1]
        k = math.exp(-(dx * dx + dy * dy) / (150.0 ** 2)) * bulge
        edge = math.sin(math.pi * i / nx) * math.sin(math.pi * j / ny) ** 0.5 if 0 < i < nx and 0 < j < ny else 0.0
        return x + dx * k * 0.35 * edge, y + dy * k * 0.35 * edge - 34 * k * edge

    pts = [[point(i, j) for j in range(ny + 1)] for i in range(nx + 1)]
    net = dr._mix(color, WHITE, 0.55)
    for i in range(nx + 1):
        d.line(pts[i], fill=net, width=2, joint="curve")
    for j in range(ny + 1):
        d.line([pts[i][j] for i in range(nx + 1)], fill=net, width=2, joint="curve")
    for x, y, tx, ty in ((GOAL_L, GOAL_T, bx0, by0), (GOAL_R, GOAL_T, bx1, by0), (GOAL_L, GOAL_B, bx0, by1),
                         (GOAL_R, GOAL_B, bx1, by1)):
        d.line([(x, y), (tx, ty)], fill=net, width=4)


def _frame_posts(d: ImageDraw.ImageDraw):
    d.line([(GOAL_L, GOAL_B), (GOAL_L, GOAL_T), (GOAL_R, GOAL_T), (GOAL_R, GOAL_B)], fill=WHITE, width=18, joint="curve")
    for x in (GOAL_L, GOAL_R):
        d.ellipse([x - 9, GOAL_T - 9, x + 9, GOAL_T + 9], fill=WHITE)


def _keeper(d: ImageDraw.ImageDraw, u: float, side: int):
    """Simge kaleci: u=0 ortada bekliyor, u=1 side yönüne tam uzanmış."""
    cx = W / 2 + side * 210 * u
    cy = 920 - 70 * math.sin(math.pi * min(1.0, u) * 0.7)
    ang = side * math.radians(68) * u

    def rot(x, y):
        return (cx + x * math.cos(ang) - y * math.sin(ang), cy + x * math.sin(ang) + y * math.cos(ang))

    body, edge = (30, 41, 59), (148, 163, 184)
    reach = 40 + 80 * u
    limbs = [[(-30, -50), (-75, -70 - reach * 0.6), (-55, -90 - reach)],
             [(30, -50), (75, -70 - reach * 0.6), (55, -90 - reach)],
             [(-18, 45), (-48, 100), (-52, 140)], [(18, 45), (48, 100), (52, 140)]]
    for width, col in ((34, edge), (24, body)):
        for limb in limbs:
            d.line([rot(*p) for p in limb], fill=col, width=width, joint="curve")
        d.line([rot(0, -60), rot(0, 50)], fill=col, width=width + 34)
    hx, hy = rot(0, -105)
    d.ellipse([hx - 31, hy - 31, hx + 31, hy + 31], fill=body, outline=edge, width=5)
    for gx, gy in (limbs[0][-1], limbs[1][-1]):
        x, y = rot(gx, gy)
        d.ellipse([x - 21, y - 21, x + 21, y + 21], fill=GOLD)


def _ball(d: ImageDraw.ImageDraw, x: float, y: float, r: float, spin: float):
    d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE, outline=INK, width=max(2, int(r * 0.08)))

    def penta(px, py, pr, a0):
        d.polygon([(px + pr * math.cos(a0 + k * math.tau / 5), py + pr * math.sin(a0 + k * math.tau / 5))
                   for k in range(5)], fill=INK)

    penta(x, y, r * 0.38, spin)
    for k in range(5):
        a = spin + math.pi + k * math.tau / 5
        penta(x + math.cos(a) * r * 0.76, y + math.sin(a) * r * 0.76, r * 0.19, a)


class Scene:
    """Tek golün sahnesi. goal: {minute, player, side, tag, assist}; score: golden SONRAKİ (ev, dep)."""

    def __init__(self, goal: dict, score: tuple, home: str, away: str, color: tuple, crests: dict,
                 nth: int, index: int, total: int, duration: float, handle: str, competition: str):
        self.g, self.score, self.color, self.nth = goal, score, color, nth
        self.home, self.away, self.crests, self.duration = home, away, crests, duration
        self.index, self.total, self.handle = index, total, handle
        rnd = random.Random(f"{home}{away}{index}{goal.get('minute')}")
        tag = str(goal.get("tag", "") or "")
        self.pen, self.own = "pen" in tag, "k.k" in tag
        corner = rnd.choice((-1, 1))
        self.hit = (W / 2 + corner * rnd.uniform(250, 320), rnd.choice((rnd.uniform(735, 790), rnd.uniform(930, 985))))
        self.keeper_side = -corner if self.pen else corner     # penaltıda ters köşe, diğerinde uzanıp yetişemiyor
        self.start = (W / 2, 1330) if self.pen else (W / 2 - corner * rnd.uniform(120, 330), rnd.uniform(1290, 1400))
        self.curve = 0 if self.pen else -corner * rnd.uniform(90, 230)
        self.sparks = [(rnd.uniform(0, math.tau), rnd.uniform(260, 620), rnd.uniform(5, 13),
                        rnd.choice((color, WHITE, GOLD))) for _ in range(70)]
        self.base = _background(color, rnd.randrange(10 ** 6))
        self._static(competition)

    def _static(self, competition: str):
        d = ImageDraw.Draw(self.base)
        cf, cl, _ = dr._fit_text(f"{tr_names.tr_upper(competition)}  •  GOL {self.index}/{self.total}",
                                 W - 160, 30, 20, True, 1)
        d.text((W // 2, 252), cl[0], font=cf, fill=(203, 213, 225), anchor="mm")
        dr._rr(self.base, 60, 292, W - 60, 452, 80, (255, 255, 255))
        for side, cx in (("home", 140), ("away", W - 140)):
            c = self.crests[side].resize((132, 132), Image.Resampling.LANCZOS)
            self.base.paste(c, (cx - 66, 306), c)
        if self.handle:
            d.text((W // 2, 1560), self.handle, font=dr._font(34, True), fill=(226, 232, 240), anchor="mm")
        for side, team, x in (("home", self.home, 310), ("away", self.away, W - 310)):
            f, lines, size = dr._fit_text(tr_names.tr_upper(team), 190, 32, 18, True, 2)
            y = 372 - (len(lines) - 1) * size * 0.55
            for ln in lines:
                d.text((x, y), ln, font=f, fill=INK, anchor="mm")
                y += size * 1.12

    def _details(self) -> list:
        """(metin, altın mı) satırları: yalnız veriden."""
        out = []
        name = str(self.g.get("player", "") or "")
        if self.own:
            out.append(("KENDİ KALESİNE", False))
        if self.pen:
            out.append(("PENALTIDAN", False))
        if self.g.get("assist") and not self.own and self.g["assist"] != name:
            out.append((f"ASİST: {self.g['assist']}", False))
        if not self.own and self.nth >= 3:
            out.append(("HAT-TRICK!" if self.nth == 3 else f"MAÇTAKİ {self.nth}. GOLÜ!", True))
        elif not self.own and self.nth == 2:
            out.append(("MAÇTAKİ 2. GOLÜ", True))
        return out[:2]

    def frame(self, t: float) -> Image.Image:
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        since = t - HIT
        bulge = 0.0 if since < 0 else math.exp(-since * 2.6) * math.cos(since * 13) * 1.0 + 0.25 * (1 - math.exp(-since * 3))
        _net(d, self.hit, bulge, self.color)
        _keeper(d, dr._ease(dr._seg(t, SHOT + 0.12, 0.55)), self.keeper_side)
        _frame_posts(d)

        # skor tabelası: gol ağa değince yeni skor
        before = list(self.score)
        before[0 if self.g["side"] == "home" else 1] -= 1
        shown = self.score if since >= 0 else before
        pop = 1 + 0.45 * max(0.0, 1 - since / 0.4) if since >= 0 else 1.0
        for i, (side, x) in enumerate((("home", W // 2 - 62), ("away", W // 2 + 62))):
            f = dr._font(int(78 * (pop if side == self.g["side"] else 1.0)), True)
            d.text((x, 372), str(shown[i]), font=f, fill=INK, anchor="mm")
        d.text((W // 2, 368), "-", font=dr._font(60, True), fill=(100, 116, 139), anchor="mm")

        # top: bekler, şut, falsolu uçuş, ağdan yere süzülür
        if self.pen:
            d.ellipse([W / 2 - 16, 1372, W / 2 + 16, 1384], fill=WHITE)
        u = dr._clamp01((t - SHOT) / (HIT - SHOT))
        (sx, sy), (hx, hy) = self.start, self.hit

        def at(v):
            return (sx + (hx - sx) * v + self.curve * math.sin(math.pi * v),
                    sy + (hy - sy) * v - 130 * math.sin(math.pi * v), 62 - 30 * v)

        if since < 0:
            if t < SHOT:  # geri gerilme: top yaklaşır, nişan halkası daralır
                a = dr._seg(t, 0.0, SHOT)
                rr = 190 - 110 * a
                d.ellipse([sx - rr, sy - rr * 0.45, sx + rr, sy + rr * 0.45], outline=self.color, width=8)
            else:
                for k in range(9, 0, -1):  # iz
                    v = u - k * 0.028
                    if v > 0:
                        x, y, r = at(v)
                        r *= 1 - k * 0.08
                        d.ellipse([x - r, y - r, x + r, y + r], fill=dr._mix(self.color, WHITE, 0.75 - k * 0.07))
            x, y, r = at(u ** 0.8)
        else:
            x, y, r = hx, hy + min(GOAL_B - 34 - hy, 700 * max(0.0, since - 0.18) ** 2), 32
        _ball(d, x, y, r, t * 14 if since < 0 else HIT * 14 + since * 2)

        if since >= 0:
            for a, v, s, col in self.sparks:  # kıvılcımlar
                if since < 0.9:
                    px = hx + math.cos(a) * v * since
                    py = hy + math.sin(a) * v * since + 420 * since * since
                    rr = s * (1 - since / 0.9)
                    d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=col)
            self._gol_text(im, d, since)
            self._name_card(im, d, since)
        if 0 <= since < 0.18:
            im = Image.blend(im, Image.new("RGB", (W, H), WHITE), 0.55 * (1 - since / 0.18))
        if 0 <= since < 0.45:  # sarsıntı
            k = 22 * (1 - since / 0.45)
            shaken = Image.new("RGB", (W, H), INK)
            shaken.paste(im, (int(k * math.sin(since * 90)), int(k * math.cos(since * 70))))
            im = shaken
        return im

    def _gol_text(self, im, d, since: float):
        letters = "GOL!"
        f = dr._font(190, True)
        widths = [d.textlength(c, font=f) for c in letters]
        x = (W - sum(widths) - 14 * (len(letters) - 1)) / 2
        for i, (c, w) in enumerate(zip(letters, widths)):
            a = (since - 0.07 * i) / 0.3
            if a > 0:
                y = 556 - (1 - dr._bounce(dr._clamp01(a))) * 260 + (6 * math.sin(since * 7 - i) if a > 1 else 0)
                d.text((x + w / 2, y), c, font=f, fill=GOLD, anchor="mm", stroke_width=12, stroke_fill=INK)
            x += w + 14

    def _name_card(self, im, d, since: float):
        p = dr._ease(dr._clamp01((since - 0.35) / 0.4))
        if p <= 0:
            return
        off = int((1 - p) * W)
        y0 = 1110
        dr._rr(im, 50 - off, y0, W - 50 - off, y0 + 350, 40, INK, 0.93)
        dr._rr(im, 50 - off, y0, 72 - off, y0 + 350, 11, self.color)
        scorer_side = self.g["side"]
        c = self.crests[scorer_side].resize((150, 150), Image.Resampling.LANCZOS)
        im.paste(c, (110 - off, y0 + 30), c)
        minute = str(self.g.get("minute", ""))
        d.text((W - 110 - off, y0 + 105), minute, font=dr._font(110, True), fill=WHITE, anchor="rm")
        name = tr_names.tr_upper(str(self.g.get("player", "") or "GOL"))
        q = dr._ease(dr._clamp01((since - 0.55) / 0.35))
        if q > 0:
            f, lines, size = dr._fit_text(name, W - 220, 82, 40, True, 1)
            d.text((W // 2 + off * 0.3 + (1 - q) * 120, y0 + 228), lines[0], font=f, fill=dr._mix(INK, WHITE, q), anchor="mm")
        a = dr._ease(dr._clamp01((since - 0.8) / 0.35))
        rows = self._details()
        if a > 0 and rows:
            txt = "   •   ".join(r[0] for r in rows)
            f, lines, _ = dr._fit_text(txt, W - 220, 40, 24, True, 1)
            col = GOLD if any(g for _t, g in rows) else (203, 213, 225)
            d.text((W // 2 - off, y0 + 306 + (1 - a) * 16), lines[0], font=f, fill=dr._mix(INK, col, a), anchor="mm")
