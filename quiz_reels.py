"""Spor Instagram sayfasında 3 soruluk quiz Reels'i (furkan 23.12.2026: YouTube'daki quiz 869 izlendi, Instagram'da da olsun).

Sorular YouTube Shorts ile ortak bankadan (content_bank/shorts_quiz.json) yalnız okunur; çizim shorts_oyun yardımcılarıyla.
Mevcut bir akşam Reels turunun yerine geçer, günlük sayı artmaz. Çıkma kuralı: 19-21 arası, en az GAP_DAYS günde bir,
pazar değil (haftalık test günü) ve o akşam oyun Reels'i (derbi/kariyer) çıkmadıysa. Sorulan soru bir daha sorulmaz.
Seslendirme yok, sesler sentez. Takım soruluyorsa kulüp logosu/ülke bayrağı görünür (ipucu vermeyecek şekilde).
"""
from __future__ import annotations

import random
import re
from datetime import datetime

from PIL import Image, ImageDraw

import hf_sahne
import oyun_reels
import shorts_content
import shorts_logo
import shorts_oyun as o
import takim_logo

STATE_KEY = "quiz_reels"
GAP_DAYS = 3
HOURS = oyun_reels.HOURS
COUNT = 3
OUTRO = "Spor quizleri, maç sonuçları ve transferler burada"
TITLES = ("3 soruda spor bilgini dene", "Bu 3 spor sorusunun kaçını bilirsin?", "Spor hafızan ne kadar güçlü?",
          "3 soruluk spor quizi: Kaç doğru yaparsın?")
ASK, SHOW, INTRO, END = 6.5, 3.0, .4, 3.0
GREEN, ROW, LINE = (0, 168, 100), (30, 42, 84), (74, 96, 152)


# ---------------------------------------------------------------- ne zaman, hangi sorular
def due(data: dict, now_tr: datetime) -> bool:
    st, today = data.get(STATE_KEY) or {}, now_tr.strftime("%Y-%m-%d")
    if now_tr.hour not in HOURS or now_tr.weekday() == 6 or st.get("tried") == today:
        return False
    if (data.get(oyun_reels.STATE_KEY) or {}).get("last") == today:
        return False
    try:
        return (now_tr.date() - datetime.strptime(st["last"], "%Y-%m-%d").date()).days >= GAP_DAYS
    except (KeyError, TypeError, ValueError):
        return True


def _answer(q: dict) -> str:
    return q["options"][q["correct_index"]]


def _group(q: dict) -> str:
    """Aynı turnuvanın/takımın iki sorusu aynı videoya girmesin: wc2002-..., gs-2000-..., euro2008-..."""
    return q["id"].split("-")[0]


def _leaks(a: dict, b: dict) -> bool:
    """Bir sorunun metni ya da bilgi notu ötekinin cevabını söylüyor mu?"""
    ka, kb = takim_logo.key(_answer(a)), takim_logo.key(_answer(b))
    ta, tb = (takim_logo.key(q["question"] + q["fact"]) for q in (a, b))
    return ka == kb or (len(ka) > 2 and ka in tb) or (len(kb) > 2 and kb in ta)


def pick(data: dict, now_tr: datetime, bank=None) -> dict | None:
    """Hiç sorulmamış 3 soru: ilki futbol kulübü sorusu (en ilgi çekeni), diğerleri farklı konudan. Yetmezse None."""
    bank = shorts_content.load_quiz_bank() if bank is None else bank
    used = set((data.get(STATE_KEY) or {}).get("used") or ())
    fresh = [q for q in bank or () if q["id"] not in used]
    rng = random.Random(f"quiz:{now_tr:%Y-%m-%d}")
    rng.shuffle(fresh)
    fresh.sort(key=lambda q: not (q.get("clubs") and not q.get("basket")))  # kararlı: karışık sıra korunur
    chosen = fresh[:1]
    rest = fresh[1:]
    rng.shuffle(rest)
    for q in rest:
        if len(chosen) < COUNT and all(_group(q) != _group(c) and not _leaks(q, c) for c in chosen):
            chosen.append(q)
    if len(chosen) < COUNT:
        return None
    return {"questions": chosen, "title": rng.choice(TITLES), "key": "quiz:" + "+".join(q["id"] for q in chosen)}


def note_try(data: dict, now_tr: datetime) -> None:
    data.setdefault(STATE_KEY, {})["tried"] = now_tr.strftime("%Y-%m-%d")


def mark_done(data: dict, now_tr: datetime, item: dict) -> None:
    """Yalnız yayın başarılıysa."""
    st = data.setdefault(STATE_KEY, {})
    st["last"] = now_tr.strftime("%Y-%m-%d")
    st["used"] = (st.get("used") or []) + [q["id"] for q in item["questions"]]


def caption(item: dict) -> str:
    """Yorum/etiket çağrısı yok (Instagram etkileşim yemi saydığı içeriği önermiyor)."""
    qs = "\n".join(f"{n}. {q['question']}" for n, q in enumerate(item["questions"], 1))
    return f"{item['title']}\n\n{qs}\n\nCevaplar videoda.\n\n@mansetotesispor\n#SporQuiz #Futbol #Spor #ManşetÖtesiSpor"


# ---------------------------------------------------------------- çizim
def _wrap(text: str, size: int, maxw: int, weight: str) -> list:
    lines = [""]
    for w in text.split():
        trial = f"{lines[-1]} {w}".strip()
        if lines[-1] and o._font(size, weight).getlength(trial) > maxw:
            lines.append(w)
        else:
            lines[-1] = trial
    return lines


def _fit(text: str, size: int, maxw: int, max_lines: int, weight: str) -> tuple:
    while len(_wrap(text, size, maxw, weight)) > max_lines:
        size -= 2
    return size, _wrap(text, size, maxw, weight)


def _disc(name: str, size: int) -> Image.Image | None:
    """Beyaz disk üstünde logo ya da bayrak."""
    logo = shorts_logo.find(name)
    if logo is None:
        return None
    n = size * 3
    img = Image.new("RGBA", (n, n))
    ImageDraw.Draw(img).ellipse([0, 0, n - 1, n - 1], fill=o.WHITE)
    logo = logo.convert("RGBA")
    k = n * .68 / max(logo.size)
    logo = logo.resize((max(1, int(logo.width * k)), max(1, int(logo.height * k))), Image.Resampling.LANCZOS)
    img.alpha_composite(logo, ((n - logo.width) // 2, (n - logo.height) // 2))
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _logos(q: dict) -> tuple:
    """(soru üstündeki kulüpler, şıkların logoları). Şıklarda ya dördü de ya hiçbiri; cevabı söyleyen kulüp üstte çıkmaz."""
    names = [f"{x} basket" if q.get("basket") else x for x in q["options"]]
    opts = [_disc(n, 96) for n in names]
    answer = takim_logo.key(_answer(q))
    top = [_disc(c, 150) for c in (q.get("clubs") or ())[:2] if takim_logo.key(re.sub(r"\s+basket$", "", c)) != answer]
    return [x for x in top if x], opts if all(opts) else []


def scene(item: dict, intro: float = INTRO) -> tuple:
    qs = item["questions"]
    base = o._background((10, 16, 40), (22, 30, 70), ((180, 420, 420, (40, 70, 170)), (930, 1500, 460, (110, 60, 150))))
    d = ImageDraw.Draw(base)
    o._text(d, 540, 186, "3 SORUDA KAÇ YAPARSIN?", 66, o.YELLOW)
    logos = [_logos(q) for q in qs]
    length = ASK + SHOW
    end = intro + len(qs) * length

    def card(n: int, reveal: bool) -> Image.Image:
        q, (top, opts) = qs[n], logos[n]
        img = base.copy()
        d = ImageDraw.Draw(img)
        for i in range(len(qs)):
            x = 540 + (i - (len(qs) - 1) / 2) * 200
            d.rounded_rectangle([x - 90, 262, x + 90, 280], 9, fill=o.YELLOW if i <= n else LINE)
        o._text(d, 540, 326, f"Soru {n + 1} / {len(qs)}", 40, o.MUTED, "Bold")
        for i, logo in enumerate(top):
            img.paste(logo, (int(540 + (i - (len(top) - 1) / 2) * 190) - 75, 372), logo)
        y0, y1 = (536, 770) if top else (380, 770)
        size, lines = _fit(q["question"], 60, 920, 4 if not top else 3, "ExtraBold")
        for i, line in enumerate(lines):
            o._text(d, 540, (y0 + y1) / 2 + (i - (len(lines) - 1) / 2) * size * 1.24, line, size, weight="ExtraBold")
        for i, opt in enumerate(q["options"]):
            y, right = 800 + 148 * i, reveal and i == q["correct_index"]
            fill = GREEN if right else ROW
            d.rounded_rectangle([80, y, 1000, y + 128], 34, fill=fill, outline=o.WHITE if right else LINE, width=5 if right else 3)
            color = o.WHITE if right or not reveal else o.MUTED
            d.ellipse([104, y + 27, 178, y + 101], fill=o.WHITE if right else LINE)
            o._text(d, 141, y + 64, "ABCD"[i], 42, GREEN if right else o.WHITE)
            if opts:
                img.paste(opts[i], (204, y + 16), opts[i])
            x = 330 if opts else 212
            o._text(d, x, y + 64, opt, 50, color, "Bold", maxw=960 - x, anchor="lm")
        if reveal:
            size, lines = _fit(q["fact"], 38, 900, 3, "SemiBold")
            for i, line in enumerate(lines):
                o._text(d, 540, 1432 + i * size * 1.25, line, size, weight="SemiBold")
        return img

    cards = [(card(n, False), card(n, True)) for n in range(len(qs))]

    def outro() -> Image.Image:
        img = o._background((10, 16, 40), (22, 30, 70), ((180, 420, 420, (40, 70, 170)), (930, 1500, 460, (110, 60, 150))))
        d = ImageDraw.Draw(img)
        o._text(d, 540, 330, "KAÇ DOĞRU YAPTIN?", 82, o.YELLOW)
        for n, q in enumerate(qs):
            y, opts = 480 + 300 * n, logos[n][1]
            d.rounded_rectangle([80, y, 1000, y + 260], 40, fill=ROW, outline=LINE, width=3)
            size, lines = _fit(q["question"], 34, 840, 2, "SemiBold")
            for i, line in enumerate(lines):
                o._text(d, 540, y + 50 + i * size * 1.25, line, size, o.MUTED, "SemiBold")
            size = min(60, int(60 * 660 / max(660, o._font(60).getlength(_answer(q)))))
            w = o._font(size).getlength(_answer(q)) + (116 if opts else 0)
            x = 540 - w / 2
            if opts:
                img.paste(opts[q["correct_index"]], (int(x), y + 140), opts[q["correct_index"]])
                x += 116
            o._text(d, x, y + 188, _answer(q), size, anchor="lm")
        return img

    last = outro()

    def frame(t):
        if t >= end:
            return last
        n = max(0, min(len(qs) - 1, int((t - intro) / length)))
        u = max(0.0, t - intro - n * length)
        if u >= ASK:
            return cards[n][1]
        img = cards[n][0].copy()
        d = ImageDraw.Draw(img)
        left = ASK - u
        color = (255, 86, 86) if left <= 3 else o.YELLOW
        d.rounded_rectangle([80, 1440, 860, 1476], 18, fill=ROW)
        d.rounded_rectangle([80, 1440, 80 + max(36, 780 * left / ASK), 1476], 18, fill=color)
        o._text(d, 936, 1458, str(int(left) + 1), 76, color)
        return img

    a = o._Audio(end + END)
    a.tone(0, 659, .3, .2, 8)
    a.tone(.15, 988, .5, .2, 7)
    for n in range(len(qs)):
        t0 = intro + n * length
        a.beat(t0, t0 + ASK - .3, 104 + 8 * n, .55)
        for k in range(3):
            a.tone(t0 + ASK - 3 + k, 1319, .12, .2, 22, 0)
        for k, semi in enumerate((0, 4, 7, 12)):
            a.tone(t0 + ASK + k * .06, 523 * 2 ** (semi / 12), .9, .13, 4.5)
    a.fanfare(end + .1, .2)
    return frame, a


def build(item: dict, out_path) -> str:
    """HyperFrames sahnesi (kendi kancasıyla: item["hooked"]); olmazsa eski sahne, kancayı çağıran ekler."""
    item.pop("hooked", None)
    try:
        audio = scene(item, hf_sahne.HOOK_SEC)[1]
        hf_sahne.quiz(item["questions"], audio, out_path, ASK, SHOW, END, _logos)
        item["hooked"] = True
        print("Quiz videosu HyperFrames ile çizildi.")
        return str(out_path)
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, eski quiz sahnesi kullanılıyor: {exc}")
    frame, audio = scene(item)
    return o._encode(frame, audio, out_path)
