"""Ek oyun videosu: logodan takımı bil (logoquiz).

Sözleşme shorts_oyun ile aynı: pick_X(history, now_tr) -> sözlük ya da None; X_scene(item) -> (frame(t), ses).
Armalar o.crest(ad, boyut) ile gelir; logo inmezse logoquiz yapılmaz.
Misket yarışı ve penaltı düellosu furkan'ın isteğiyle kaldırıldı (22.12.2026), geri ekleme.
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
LOGO_DAYS = 30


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
            o._tespit(d, 1272, item, INK)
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


# ---------------------------------------------------------------- ortak kulüp: içerik (furkan 27.12.2026: yeni türler)
COMMON_ROUNDS, _C_NAMES, _C_THINK, _C_SHOW = 3, 1.0, 4.0, 2.0
CLUB_DAYS = 30


def _used(history, prefix: str) -> list:
    """'prefix:YYYY-MM-DD:a+b+c' anahtarlarındaki (tarih, öğe) çiftleri."""
    out = []
    for key in history or ():
        p = str(key).split(":")
        if len(p) >= 3 and p[0] == prefix:
            out += [(p[1], x) for x in p[2].split("+")]
    return out


def pick_common(history, now_tr: datetime) -> dict | None:
    """Üç futbolcu, tek ortak kulüp. Üçünün bankada başka ortak kulübü (kariyer sonrası notu dahil) varsa o üçlü
    kurulmaz: cevap tek olmalı."""
    careers = o.load_careers()
    clubs = {s[1] for c in careers for s in c["stops"]}
    all_clubs = {}
    for c in careers:
        note = " ".join([str(c.get("after") or ""), *c.get("fact", [])])
        all_clubs[c["id"]] = {s[1] for s in c["stops"]} | {k for k in clubs if k in note}
    recent = set()
    for day, slug in _used(history, "common"):
        try:
            if (now_tr.date() - datetime.strptime(day, "%Y-%m-%d").date()).days < CLUB_DAYS:
                recent.add(slug)
        except ValueError:
            continue
    rng = random.Random(f"common:{now_tr:%Y-%m-%d}:{len(history or ())}")
    pool = sorted(k for k in clubs if o._slug(k) not in recent)
    rng.shuffle(pool)
    rounds, seen = [], set()
    for club in pool:
        players = [c for c in careers if c["id"] not in seen and any(s[1] == club for s in c["stops"])]
        for _ in range(30):
            if len(players) < 3:
                break
            three = rng.sample(players, 3)
            if set.intersection(*(all_clubs[c["id"]] for c in three)) == {club}:
                rounds.append({"club": club, "players": [c["name"] for c in three]})
                seen.update(c["id"] for c in three)
                break
        if len(rounds) == COMMON_ROUNDS:
            break
    if len(rounds) < COMMON_ROUNDS:
        return None
    key = f"common:{now_tr:%Y-%m-%d}:" + "+".join(o._slug(r["club"]) for r in rounds)
    return {"type": "common", "rounds": rounds, "key": key,
            "title": f"{rounds[0]['players'][0]}, {rounds[0]['players'][1]}... Ortak kulüp hangisi?",
            "description": "Üç futbolcunun formasını giydiği ortak kulübü bul. Üç soru, cevaplar videoda.",
            "cta": "Kaçta kaç yaptın?", "hashtags": ["#Futbol", "#FutbolQuiz", "#OrtakKulüp"]}


def common_scene(item: dict) -> tuple:
    rounds = item["rounds"]
    ask = 3 * _C_NAMES + _C_THINK
    length = ask + _C_SHOW
    end = len(rounds) * length
    base = o._background((8, 40, 52), (6, 14, 30), [(180, 420, 460, (0, 150, 130)), (920, 1400, 430, (60, 60, 170))])
    logos = [badge(r["club"], 300) for r in rounds]

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        if t >= end:
            o._text(d, 540, 330, f"{len(rounds)}'te kaç yaptın?", 92, YELLOW)
            for n, r in enumerate(rounds):
                y = 600 + 300 * n
                _paste(img, logos[n].resize((220, 220), Image.Resampling.LANCZOS), 210, y)
                o._text(d, 360, y - 34, r["club"], 66, anchor="lm", maxw=660)
                o._text(d, 360, y + 46, ", ".join(p.split()[-1] for p in r["players"]), 36, (190, 215, 225), "Bold",
                        maxw=660, anchor="lm")
            if item.get("comment_cta", True):
                o._text(d, 540, 1520, "Skorunu yoruma yaz", 52, WHITE)
            return img
        n = min(len(rounds) - 1, int(t / length))
        u = t - n * length
        r = rounds[n]
        o._text(d, 540, 190, "ORTAK KULÜP HANGİSİ?", 76)
        o._text(d, 540, 272, f"Soru {n + 1} / {len(rounds)}", 44, YELLOW, "Bold")
        for i, name in enumerate(r["players"]):
            y = 370 + 190 * i
            k = o._back((u - i * _C_NAMES) / .3) if u >= i * _C_NAMES else 0
            if k <= 0:
                d.rounded_rectangle([60, y, 1020, y + 160], 34, outline=(40, 90, 105), width=4)
                continue
            x = 60 + int(500 * max(0.0, 1 - k))
            d.rounded_rectangle([x, y, x + 960, y + 160], 34, fill=(16, 62, 80), outline=(0, 190, 165), width=4)
            o._text(d, x + 480, y + 80, name, 64, maxw=900)
        if u < ask:
            d.ellipse([390, 990, 690, 1290], fill=(12, 44, 60), outline=YELLOW, width=10)
            left = ask - u
            o._text(d, 540, 1140, str(min(int(_C_THINK), int(left) + 1)) if left <= _C_THINK else "?", 160, YELLOW)
        else:
            z = max(.05, min(1.08, o._back((u - ask) / .35)))
            pic = logos[n].resize((int(300 * z),) * 2, Image.Resampling.BILINEAR)
            _paste(img, pic, 540, 1130)
            d.rounded_rectangle([60, 1320, 1020, 1450], 44, fill=YELLOW)
            o._text(d, 540, 1385, r["club"], 80, DARK, maxw=900)
        return img

    a = o._Audio(end + 3.2)
    for n in range(len(rounds)):
        t0 = n * length
        for i in range(3):
            a.whoosh(t0 + i * _C_NAMES, .3)
            a.tone(t0 + i * _C_NAMES + .12, 392 * 2 ** (i * 3 / 12), .4, .2, 8)
        for i in range(int(_C_THINK * 2)):
            _noise(a, t0 + 3 * _C_NAMES + i * .5, .035, .12, 3, 11, False)
        for i, semi in enumerate((0, 4, 7, 12)):
            a.tone(t0 + ask + i * .06, 523 * 2 ** (semi / 12), .8, .13, 4.5)
    a.beat(0, end, bpm=100, vol=.6)
    a.fanfare(end + .1, .2)
    return frame, a


# ---------------------------------------------------------------- hangisi daha değerli: içerik
VALUE_ROUNDS, _V_ASK, _V_SHOW = 5, 3.2, 2.0
_MIN_GAP = 1.06  # bundan yakın değerler sorulmaz: güncellemede sıra değişebilir


def pick_value(history, now_tr: datetime) -> dict | None:
    """Kadro değeri karşılaştırması (content_bank/takim_degerleri.json). Aynı ikili tekrar sorulmaz; zorluk artar."""
    import deger_siralamasi
    import takim_logo
    data = deger_siralamasi.load()
    teams = data["takimlar"]
    used = {x for _, x in _used(history, "value")}
    pair_id = lambda a, b: "~".join(sorted((o._slug(a["ad"]), o._slug(b["ad"]))))
    pairs = [(a, b) for i, a in enumerate(teams) for b in teams[i + 1:]
             if max(a["deger"], b["deger"]) / min(a["deger"], b["deger"]) >= _MIN_GAP and pair_id(a, b) not in used]
    rng = random.Random(f"value:{now_tr:%Y-%m-%d}:{len(history or ())}")
    rng.shuffle(pairs)
    pairs.sort(key=lambda p: -round(max(p[0]["deger"], p[1]["deger"]) / min(p[0]["deger"], p[1]["deger"]), 0))
    pool = [p for p in pairs if max(p[0]["deger"], p[1]["deger"]) / min(p[0]["deger"], p[1]["deger"]) < 2.5]
    rounds, seen = [], set()
    for level in range(VALUE_ROUNDS):
        low, high = ((1.6, 2.5), (1.4, 1.8), (1.2, 1.5), (1.1, 1.25), (_MIN_GAP, 1.12))[level]
        for a, b in pool:
            ratio = max(a["deger"], b["deger"]) / min(a["deger"], b["deger"])
            if low <= ratio < high and not {a["ad"], b["ad"]} & seen:
                pair = [a, b] if rng.random() < .5 else [b, a]
                if not o._NO_LOGOS and any(takim_logo.get(t["ad"]) is None for t in pair):
                    continue
                rounds.append(pair)
                seen |= {a["ad"], b["ad"]}
                break
    if len(rounds) < VALUE_ROUNDS:
        return None
    key = f"value:{now_tr:%Y-%m-%d}:" + "+".join(pair_id(*r) for r in rounds)
    return {"type": "value", "rounds": rounds, "key": key, "source": data["kaynak"],
            "title": f"{rounds[0][0]['ad']} mi, {rounds[0][1]['ad']} mi? Hangi kadro daha değerli?",
            "description": f"5 eşleşmede daha değerli kadroyu seç. Değerler: {data['kaynak']}.",
            "cta": "5'te kaç yaptın?", "hashtags": ["#Futbol", "#FutbolQuiz", "#TransferHaberleri"]}


def _value_badge(team: dict, size: int) -> Image.Image:
    name = team["ad"]
    if not o._NO_LOGOS:
        import takim_logo
        logo = takim_logo.get(name)
        if logo is not None:
            return takim_logo.crest(logo, size)
    return badge(name, size)


def value_scene(item: dict) -> tuple:
    rounds = item["rounds"]
    length = _V_ASK + _V_SHOW
    end = len(rounds) * length
    base = o._background((48, 14, 20), (14, 10, 34), [(540, 380, 440, (170, 40, 40)), (540, 1280, 440, (40, 60, 170))])
    logos = [[_value_badge(t, 260) for t in r] for r in rounds]

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        if t >= end:
            o._text(d, 540, 560, "5'te kaç yaptın?", 100, YELLOW)
            o._text(d, 540, 720, "Takımın listede miydi?", 58)
            if item.get("comment_cta", True):
                o._text(d, 540, 860, "Skorunu yoruma yaz", 52)
            return img
        n = min(len(rounds) - 1, int(t / length))
        u = t - n * length
        show = u >= _V_ASK
        best = max(x["deger"] for x in rounds[n])
        o._text(d, 540, 180, "HANGİ KADRO DAHA DEĞERLİ?", 68)
        o._text(d, 540, 258, f"Soru {n + 1} / {len(rounds)}", 42, YELLOW, "Bold")
        for i, team in enumerate(rounds[n]):
            y = 340 + 640 * i
            win = show and team["deger"] == best
            x = 60 + int((1 - o._ease(u / .3)) * (1100 if i else -1100))
            d.rounded_rectangle([x, y, x + 960, y + 500], 46, fill=(20, 120, 70) if win else (34, 26, 62),
                                outline=(90, 255, 170) if win else (110, 90, 170), width=10 if win else 4)
            _paste(img, logos[n][i], x + 480, y + 170)
            o._text(d, x + 480, y + 352, team["ad"], 66, maxw=880)
            if show:
                value = team["deger"] * o._ease((u - _V_ASK) / .6)
                o._text(d, x + 480, y + 438, f"{value:,.0f} milyon €".replace(",", "."), 58, YELLOW)
        if not show:
            d.ellipse([465, 845, 615, 995], fill=YELLOW)
            o._text(d, 540, 920, str(min(3, int(_V_ASK - u) + 1)), 90, DARK)
        else:
            o._text(d, 540, 1540, f"Kaynak: {item['source']}", 30, o.MUTED, "SemiBold")
        return img

    a = o._Audio(end + 3.2)
    for n in range(len(rounds)):
        t0 = n * length
        a.whoosh(t0, .35)
        for i in range(3):
            a.tone(t0 + _V_ASK - 3 + i, 1175, .12, .2, 22, 0)
        for i, semi in enumerate((0, 4, 7)):
            a.tone(t0 + _V_ASK + i * .07, 587 * 2 ** (semi / 12), .7, .14, 5)
    a.beat(0, end, bpm=118, vol=.7)
    a.fanfare(end + .1, .2)
    return frame, a


PICKERS = {"logoquiz": pick_logoquiz, "common": pick_common, "value": pick_value}
SCENES = {"logoquiz": logoquiz_scene, "common": common_scene, "value": value_scene}
