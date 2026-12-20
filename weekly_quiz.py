# -*- coding: utf-8 -*-
"""
"Haftanın 5 Haberi Testi" carousel'ı (iki repoda aynı dosya).

- Pazar akşamı özgün carousel slotunda (`original_pm`) o günün özgün kartı yerine yayınlanır; test üretilemezse
  normal özgün carousel'a düşülür (bkz. original_content.run_original_carousel).
- Veri: botun son 7 günde paylaştığı haberlerden küçük bir havuz (`posted.json` > `weekly_pool`: tarih, başlık,
  kısa özet, kategori). `save_posted` her kayıtta `harvest` çağırır; havuz 7 gün / 50 kayıtla sınırlıdır.
- Sorular: önce kural tabanlı (başlıktaki rakam/skor), ardından Gemini (katı JSON). Her soru doğrulanır:
  3 farklı şık, doğru şık haber metniyle tutarlı, bozuk Türkçe yok, metin kutuya sığıyor. Emin olunamayan soru atlanır.
  5 soru çıkmazsa 4 olur; 4'ten azsa test yapılmaz.
- Tasarım ve görsel kimlik original_content.py'deki Pillow yardımcılarını kullanır (1080x1350).
- Hafta kilidi: `posted.json` > `weekly_quiz[YYYY-Www]`, yayından ÖNCE yazılır (Meta hatasında süreç sonlansa bile
  aynı test tekrar paylaşılmaz).
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw

import original_content as oc
from original_content import (
    CATEGORY_ACCENTS, DEFAULT_ACCENT, DIM, H, MARGIN, MUTED, PAGES, W, WHITE,
    _backdrop, _badge, _draw_lines, _fit_block, _font, _footer, _progress, _text_w, _wrap,
)

TR_TZ = timezone(timedelta(hours=3))
POOL_KEY = "weekly_pool"
QUIZ_KEY = "weekly_quiz"
POOL_DAYS = 7
POOL_MAX = 50
MAX_QUESTIONS = 5
MIN_QUESTIONS = 4
LETTERS = "ABC"

QUIZ_TEXT = {
    "news": {
        "title": "HAFTANIN {n} HABERİ: KENDİNİ TEST ET",
        "badge": "HAFTALIK TEST",
        "intro": "Bu hafta gündemi ne kadar takip ettin? {n} soruyu kaydırarak çöz.",
        "tags": ["#haftanınhaberleri", "#bilgiyarışması"],
    },
    "sport": {
        "title": "HAFTANIN SPOR TESTİ: KENDİNİ TEST ET",
        "badge": "SPOR TESTİ",
        "intro": "Bu hafta sporu ne kadar takip ettin? {n} soruyu kaydırarak çöz.",
        "tags": ["#haftanınspor", "#sporquiz"],
    },
}
PAGE_ACCENT = {"news": DEFAULT_ACCENT, "sport": CATEGORY_ACCENTS["FUTBOL"]}


# ----------------------------------------------------------------------------
# Havuz (son 7 günün paylaşımları)
# ----------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(TR_TZ)


def week_key(now_tr: datetime) -> str:
    return now_tr.strftime("%G-W%V")


def _prune_pool(pool: list, now_tr: datetime) -> list:
    cutoff = (now_tr - timedelta(days=POOL_DAYS)).strftime("%Y-%m-%d")
    return [p for p in pool if isinstance(p, dict) and p.get("d", "") >= cutoff and p.get("t")][-POOL_MAX:]


def harvest(data: dict, now_tr: datetime | None = None) -> None:
    """today_items'taki yeni paylaşımları (başlık, kısa özet, kategori) haftalık havuza ekler. Tekrar çağrılabilir."""
    try:
        now_tr = now_tr or _now()
        pool = _prune_pool(data.get(POOL_KEY, []), now_tr)
        seen = {p["t"].strip().lower() for p in pool}
        for it in data.get("today_items", []) or []:
            title = str(it.get("title", "")).strip()
            if not title or title.lower() in seen:
                continue
            summ = str(it.get("sum") or it.get("summary") or "").strip()
            pool.append({"d": now_tr.strftime("%Y-%m-%d"), "t": title[:200], "s": summ[:260],
                         "c": str(it.get("category", "")).strip()})
            seen.add(title.lower())
        data[POOL_KEY] = pool[-POOL_MAX:]
        quiz = data.get(QUIZ_KEY)
        if isinstance(quiz, dict) and len(quiz) > 8:
            data[QUIZ_KEY] = {k: quiz[k] for k in sorted(quiz)[-8:]}
    except Exception as exc:  # havuz bozulsa bile asıl kayıt akışı etkilenmesin
        print(f"Haftalık havuz güncellenemedi: {exc}")


def record_score(data: dict, home: str, away: str, hs, as_, league: str, now_tr: datetime | None = None) -> None:
    """Spor botu: yayınlanan maç sonucunu havuza ekler (skor sorusu için)."""
    try:
        now_tr = now_tr or _now()
        pool = _prune_pool(data.get(POOL_KEY, []), now_tr)
        title = f"{home} {hs}-{as_} {away}"
        if any(p["t"].lower() == title.lower() for p in pool):
            return
        pool.append({"d": now_tr.strftime("%Y-%m-%d"), "t": title, "s": "", "c": str(league or "FUTBOL"),
                     "k": "score", "h": home, "a": away, "hs": int(hs), "as": int(as_)})
        data[POOL_KEY] = pool[-POOL_MAX:]
    except Exception as exc:
        print(f"Skor havuza eklenemedi: {exc}")


# ----------------------------------------------------------------------------
# Metin yardımcıları
# ----------------------------------------------------------------------------
def _fold(t: str) -> str:
    t = (t or "").replace("İ", "i").replace("I", "ı").lower()
    return t.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))


def _tokens(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _fold(t))


def _numbers(t: str) -> set[str]:
    out = set()
    for m in re.findall(r"\d+(?:[.,]\d+)*", t or ""):
        out.add(m.replace(",", "."))
        out.add(re.sub(r"[.,]", "", m))
    return out


def _grounded(option: str, source: str) -> bool:
    """Şıktaki rakamların hepsi ve anlamlı kelimelerin çoğu haber metninde geçiyor mu."""
    nums = _numbers(option)
    if nums and not any(n in _numbers(source) for n in nums):
        return False
    for m in re.findall(r"\d+(?:[.,]\d+)*", option):
        if m.replace(",", ".") not in _numbers(source) and re.sub(r"[.,]", "", m) not in _numbers(source):
            return False
    words = [w for w in _tokens(option) if len(w) >= 4 and not w.isdigit()]
    src = _tokens(source)
    if not words:
        return bool(nums)
    hit = 0
    for w in words:
        stem = w[:5] if len(w) > 5 else w
        if any(s.startswith(stem) or (len(s) >= 4 and w.startswith(s[:5])) for s in src):
            hit += 1
    return hit / len(words) >= 0.6


def _clean(text: str, fix_fn: Callable[[str], str] | None) -> str:
    t = str(text or "")
    if fix_fn:
        try:
            t = fix_fn(t)
        except Exception:
            pass
    return re.sub(r"\s+", " ", t).strip()


def _bad_text(t: str) -> bool:
    return bool(oc._MOJIBAKE_RE.search(t) or oc._JUNK_RE.search(t) or "�" in t)


# ----------------------------------------------------------------------------
# Soru doğrulama
# ----------------------------------------------------------------------------
_BAD_OPTS = ("hepsi", "hicbiri", "yukaridakilerin", "bilinmiyor", "hepsi de")


def _scratch_draw() -> ImageDraw.ImageDraw:
    return ImageDraw.Draw(Image.new("RGB", (W, H)))


def _question_layout(d, q: dict):
    """Soru slaytı yerleşimi; sığmazsa ValueError (soru atlanır, metin kesilmez)."""
    inner = W - 2 * MARGIN
    fq, lq, lhq = _fit_block(d, q["q"], inner, 360, (54, 50, 46, 42, 38), True, 1.22)
    q_h = len(lq) * lhq
    opts = []
    for text in q["options"]:
        fo, lo, lho = _fit_block(d, text, inner - 130, 126, (40, 37, 34, 32, 30), True, 1.25)
        box_h = max(110, len(lo) * lho + 46)
        opts.append((fo, lo, lho, box_h))
    gap = 26
    block_h = 48 + q_h + 56 + sum(o[3] for o in opts) + gap * 2
    top, bottom = 200, H - 170
    if block_h > bottom - top:
        raise ValueError(f"Soru slayta sığmadı: {q['q'][:40]}")
    return fq, lq, lhq, q_h, opts, gap, block_h


def fits(q: dict) -> bool:
    try:
        _question_layout(_scratch_draw(), q)
        return True
    except ValueError:
        return False


def validate_question(q: dict, source: str, fix_fn=None, rule: bool = False) -> dict | None:
    """Geçerliyse temizlenmiş soruyu, değilse None döner."""
    try:
        text = _clean(q.get("q"), fix_fn)
        opts = [_clean(o, fix_fn) for o in (q.get("options") or [])]
        ans = q.get("answer")
        expl = _clean(q.get("explain"), fix_fn)
    except Exception:
        return None
    if len(opts) != 3 or not isinstance(ans, int) or not 0 <= ans <= 2:
        return None
    if not text or not expl or len(text) > 190 or len(expl) > 130 or any(not o or len(o) > 52 for o in opts):
        return None
    if len({_fold(o) for o in opts}) != 3:
        return None
    if any(_bad_text(t) for t in [text, expl, *opts]):
        return None
    if any(any(b in _fold(o) for b in _BAD_OPTS) for o in opts):
        return None
    correct = opts[ans]
    if not rule:
        if not _grounded(correct, source):
            return None
        if sum(1 for i, o in enumerate(opts) if i != ans and _grounded(o, source)) > 1:
            return None
        fc = _fold(correct)
        if len(fc) >= 4 and fc in _fold(text):
            return None  # cevap soruda açıkça yazıyor
    out = {"q": text, "options": opts, "answer": ans, "explain": expl}
    return out if fits(out) else None


# ----------------------------------------------------------------------------
# Kural tabanlı sorular (Gemini'siz yedek)
# ----------------------------------------------------------------------------
_MONTHS = ("ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik")
_SCORE_RE = re.compile(r"(?<![\w.,])(\d{1,2})\s*[-–]\s*(\d{1,2})(?![\d.,]|\s*[-–]\s*\d)")
_NUM_RE = re.compile(r"(?<![\w.,\-/])(%?)(\d{1,3}(?:[.,]\d)?)(?![\d])")


def _seed(text: str) -> random.Random:
    return random.Random(int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16))


def _place(correct: str, others: list[str], rng: random.Random) -> tuple[list[str], int]:
    pos = rng.randrange(3)
    opts = list(others[:2])
    opts.insert(pos, correct)
    return opts, pos


def _after_is_month_or_dot(text: str, end: int) -> bool:
    rest = text[end:end + 12]
    if re.match(r"\.\s", rest) or re.match(r":\d", rest):
        return True
    return any(_fold(rest).lstrip().startswith(m) for m in _MONTHS)


def rule_question(entry: dict) -> dict | None:
    title = entry.get("t", "")
    rng = _seed(title)
    if entry.get("k") == "score":
        h, a, hs, as_ = entry["h"], entry["a"], entry["hs"], entry["as"]
        correct = f"{hs}-{as_}"
        cands = []
        for x, y in ((hs, as_ + 1), (hs + 1, as_), (hs + 1, as_ + 1), (max(hs - 1, 0), as_), (hs, max(as_ - 1, 0)), (hs + 2, as_)):
            s = f"{x}-{y}"
            if s != correct and s != f"{as_}-{hs}" and s not in cands:
                cands.append(s)
        if len(cands) < 2:
            return None
        rng.shuffle(cands)
        opts, pos = _place(correct, cands, rng)
        return {"q": f"{h} - {a} maçı kaç bitti?", "options": opts, "answer": pos,
                "explain": f"Maç {h} {hs}-{as_} {a} olarak sona erdi."}
    m = _SCORE_RE.search(title)
    if m and entry.get("c") and not _after_is_month_or_dot(title, m.end()) and (int(m.group(1)) <= 15 and int(m.group(2)) <= 15):
        x, y = int(m.group(1)), int(m.group(2))
        correct = f"{x}-{y}"
        cands = []
        for a_, b_ in ((x, y + 1), (x + 1, y), (x + 1, y + 1), (max(x - 1, 0), y), (x, max(y - 1, 0))):
            s = f"{a_}-{b_}"
            if s != correct and s != f"{y}-{x}" and s not in cands:
                cands.append(s)
        if len(cands) >= 2:
            rng.shuffle(cands)
            opts, pos = _place(correct, cands, rng)
            masked = title[:m.start()] + "___" + title[m.end():]
            return {"q": f"Başlıktaki skor kaçtı? “{masked}”", "options": opts, "answer": pos,
                    "explain": f"Haberde doğru skor {correct}."}
    for m in _NUM_RE.finditer(title):
        if _after_is_month_or_dot(title, m.end()):
            continue
        pct, num = m.group(1), m.group(2)
        sep = "," if "," in num else "."
        is_dec = bool(re.search(r"[.,]\d$", num))
        val = float(num.replace(",", "."))
        if val <= 0:
            continue
        if is_dec:
            offs = [-0.5, -0.3, 0.3, 0.5, 0.8, -0.8]
            vals = [round(val + o, 1) for o in offs]
            fmt = lambda v: f"{v:.1f}".replace(".", sep)
        else:
            step = max(1, round(val * 0.1))
            offs = [-step, step, 2 * step, -2 * step, 3 * step]
            vals = [int(val + o) for o in offs]
            fmt = lambda v: str(int(v))
        vals = [v for v in vals if v > 0 and v != val]
        uniq = []
        for v in vals:
            if v not in uniq:
                uniq.append(v)
        if len(uniq) < 2:
            continue
        rng.shuffle(uniq)
        correct = pct + fmt(val)
        opts, pos = _place(correct, [pct + fmt(v) for v in uniq[:2]], rng)
        masked = title[:m.start()] + pct + "___" + title[m.end():]
        return {"q": f"Başlıktaki eksik rakam hangisi? “{masked}”", "options": opts, "answer": pos,
                "explain": f"Haberde geçen doğru rakam {correct}."}
    return None


# ----------------------------------------------------------------------------
# Gemini ile soru üretimi (katı JSON)
# ----------------------------------------------------------------------------
def _gemini_prompt(cands: list[dict], page_kind: str) -> str:
    rows = "\n".join(
        f"[{i}] ({c.get('c', '')}) BAŞLIK: {c['t']} | ÖZET: {c.get('s', '') or '-'}" for i, c in enumerate(cands)
    )
    return (
        "Sen bir Türkçe haber testi editörüsün. Aşağıdaki, bu hafta paylaşılan haberlerden her biri için EN FAZLA 1 çoktan "
        "seçmeli soru yaz (tam 3 şık).\n"
        "KURALLAR:\n"
        "- Doğru cevap YALNIZCA başlıkta/özette AÇIKÇA yazan bilgiden çıkmalı. Tahmin, yorum, dış bilgi, uydurma YOK.\n"
        "- Soru tek başına anlaşılır olsun (kime/neye ait olduğu yazsın); cevabı soru metninde verme.\n"
        "- Yanlış şıklar makul ama metne göre açıkça yanlış olsun. 'Hepsi', 'Hiçbiri' şıkkı yazma.\n"
        "- Şıklar kısa (en çok 45 karakter), Türkçe karakterleri doğru kullan, emoji yok.\n"
        "- Emin değilsen o haberi ATLA (listeye ekleme).\n"
        "- aciklama: doğru cevabı haberdeki bilgiyle tek cümlede açıkla (en çok 110 karakter), bilgiyi saklama.\n"
        'ÇIKTI: yalnızca JSON dizisi: [{"id":0,"soru":"...","secenekler":["...","...","..."],"dogru":0,"aciklama":"..."}] '
        "(id haber numarası, dogru = doğru şıkkın 0-2 indeksi).\n\nHABERLER:\n" + rows
    )


def _parse_json_list(text: str) -> list:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        val = json.loads(text)
    except Exception:
        m = re.search(r"\[.*\]", text, re.S)
        if not m:
            return []
        try:
            val = json.loads(m.group(0))
        except Exception:
            return []
    return val if isinstance(val, list) else []


def gemini_questions(cands: list[dict], page_kind: str, fix_fn=None, requests_mod=None) -> dict[int, dict]:
    """{aday_indeksi: doğrulanmış soru}. Hata/bozuk JSON durumunda boş sözlük."""
    if not cands:
        return {}
    try:
        from gemini_client import generate_content
        payload = {
            "contents": [{"parts": [{"text": _gemini_prompt(cands, page_kind)}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        }
        r, model = generate_content(payload, timeout=40, requests_mod=requests_mod)
        if not model or r is None:
            print("Haftalık test: Gemini yanıt vermedi, kural tabanlı sorulara düşülüyor.")
            return {}
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as exc:
        print(f"Haftalık test: Gemini hatası ({str(exc)[:80]}).")
        return {}
    out: dict[int, dict] = {}
    for obj in _parse_json_list(raw):
        try:
            idx = int(obj["id"])
            if not 0 <= idx < len(cands) or idx in out:
                continue
            c = cands[idx]
            source = f"{c['t']} {c.get('s', '')}"
            q = validate_question({"q": obj.get("soru"), "options": obj.get("secenekler"),
                                   "answer": obj.get("dogru"), "explain": obj.get("aciklama")}, source, fix_fn)
            if q:
                out[idx] = q
        except Exception:
            continue
    print(f"Haftalık test: Gemini {len(out)} geçerli soru üretti.")
    return out


# ----------------------------------------------------------------------------
# Soru seçimi
# ----------------------------------------------------------------------------
def _score_entry(e: dict) -> float:
    s = min(len(e.get("s", "")), 200) / 50 + (3 if re.search(r"\d", e.get("t", "")) else 0)
    if e.get("k") == "score":
        s += 2
    return s


def _balance_answers(questions: list[dict], seed: str) -> None:
    """Doğru şık her seferinde aynı harfte olmasın: şıkları deterministik yer değiştirir."""
    rng = random.Random(seed)
    targets = [i % 3 for i in range(len(questions))]
    rng.shuffle(targets)
    for q, t in zip(questions, targets):
        a = q["answer"]
        if a != t:
            q["options"][a], q["options"][t] = q["options"][t], q["options"][a]
            q["answer"] = t


def build_questions(pool: list[dict], page_kind: str, now_tr: datetime, fix_fn=None, requests_mod=None) -> list[dict]:
    pool = _prune_pool(pool, now_tr)
    usable = [p for p in pool if p.get("k") == "score" or len(p["t"]) + len(p.get("s", "")) >= 45]
    # Farklı kategoriler önce; aynı kategoride daha bilgi yoğun olan
    usable.sort(key=_score_entry, reverse=True)
    ordered, seen_cats = [], set()
    for p in usable:
        if p.get("c") not in seen_cats:
            ordered.append(p)
            seen_cats.add(p.get("c"))
    ordered += [p for p in usable if p not in ordered]
    cands = ordered[:12]
    ai = gemini_questions(cands[:10], page_kind, fix_fn, requests_mod)
    results: list[tuple[dict, dict]] = []
    for i, c in enumerate(cands):
        q = ai.get(i) if i < 10 else None
        if not q:
            rq = rule_question(c)
            q = validate_question(rq, f"{c['t']} {c.get('s', '')}", fix_fn, rule=True) if rq else None
        if q:
            results.append((c, q))
    picked, cats = [], set()
    for c, q in results:  # önce farklı kategoriler
        if c.get("c") not in cats and len(picked) < MAX_QUESTIONS:
            picked.append((c, q))
            cats.add(c.get("c"))
    for c, q in results:
        if (c, q) not in picked and len(picked) < MAX_QUESTIONS:
            picked.append((c, q))
    picked.sort(key=lambda cq: cq[0].get("d", ""))
    questions = []
    for c, q in picked:
        q = dict(q, options=list(q["options"]), cat=(c.get("c") or "GÜNDEM").upper())
        questions.append(q)
    _balance_answers(questions, week_key(now_tr))
    return questions


# ----------------------------------------------------------------------------
# Slaytlar
# ----------------------------------------------------------------------------
def render_quiz_cover(page_kind: str, n: int, accent: tuple, out: Path, total: int) -> Path:
    page, txt = PAGES[page_kind], QUIZ_TEXT[page_kind]
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    _badge(d, MARGIN, 92, txt["badge"], accent)
    _progress(d, W, 116, 0, total, accent)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((W - 40, H - 900), "?", font=_font(560, True), fill=(*accent, 34), anchor="ra")
    im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    y = 300
    head, _, tail = txt["title"].format(n=n).partition(": ")
    f, lines, lh = _fit_block(d, head, W - 2 * MARGIN, 300, (92, 84, 76, 68, 62, 56), True, 1.18)
    y = _draw_lines(d, (MARGIN, y), lines, f, lh, WHITE)
    f1, l1, lh1 = _fit_block(d, tail, W - 2 * MARGIN, 150, (76, 68, 60, 54), True, 1.18)
    y = _draw_lines(d, (MARGIN, y + 10), l1, f1, lh1, (*accent, 255))
    y += 34
    d.rectangle([(MARGIN, y), (MARGIN + 140, y + 8)], fill=(*accent, 255))
    y += 44
    f2, l2, lh2 = _fit_block(d, f"{n} soru  •  3 şık  •  Cevaplar son slaytta", W - 2 * MARGIN, 140, (40, 36, 32), True)
    _draw_lines(d, (MARGIN, y), l2, f2, lh2, MUTED)
    py = H - 250
    pf = _font(30, True)
    label = "KAYDIR VE ÇÖZ  →"
    pw = _text_w(d, label, pf) + 64
    d.rounded_rectangle([(W - MARGIN - pw, py), (W - MARGIN, py + 70)], radius=35, outline=(*accent, 255), width=3)
    d.text((W - MARGIN - pw // 2, py + 35), label, font=pf, fill=WHITE, anchor="mm")
    d.text((MARGIN, py + 35), "KAYDET", font=_font(26, True), fill=MUTED, anchor="lm")
    _footer(d, W, H, page, accent, "")
    im.convert("RGB").save(out, "JPEG", quality=94)
    return out


def render_question(q: dict, idx: int, n: int, page_kind: str, accent: tuple, out: Path, total: int) -> Path:
    page = PAGES[page_kind]
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    cat = q.get("cat", "")
    _badge(d, MARGIN, 92, cat if cat and len(cat) <= 22 else QUIZ_TEXT[page_kind]["badge"], accent, 24)
    _progress(d, W, 116, idx + 1, total, accent)
    fq, lq, lhq, q_h, opts, gap, block_h = _question_layout(d, q)
    top, bottom = 200, H - 170
    y = top + max(0, (bottom - top - block_h) // 2)
    d.text((MARGIN, y), f"SORU {idx + 1}/{n}", font=_font(34, True), fill=(*accent, 255))
    y += 48
    y = _draw_lines(d, (MARGIN, y), lq, fq, lhq, WHITE)
    y += 56
    lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
    fg = (8, 12, 22) if lum > 150 else WHITE
    for i, (fo, lo, lho, box_h) in enumerate(opts):
        d.rounded_rectangle([(MARGIN, y), (W - MARGIN, y + box_h)], radius=24, fill=(255, 255, 255, 16),
                            outline=(255, 255, 255, 70), width=2)
        cx, cy = MARGIN + 54, y + box_h // 2
        d.ellipse([(cx - 36, cy - 36), (cx + 36, cy + 36)], fill=(*accent, 255))
        d.text((cx, cy), LETTERS[i], font=_font(40, True), fill=fg, anchor="mm")
        ty = y + (box_h - len(lo) * lho) // 2
        _draw_lines(d, (MARGIN + 110, ty), lo, fo, lho, WHITE)
        y += box_h + gap
    _footer(d, W, H, page, accent, f"{idx + 2}/{total}  •  KAYDIR →")
    im.convert("RGB").save(out, "JPEG", quality=94)
    return out


def render_answers(questions: list[dict], page_kind: str, accent: tuple, out: Path, total: int) -> Path:
    page = PAGES[page_kind]
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    _badge(d, MARGIN, 92, "CEVAP ANAHTARI", accent, 24)
    _progress(d, W, 116, total - 2, total, accent)
    d.text((MARGIN, 200), "DOĞRU CEVAPLAR", font=_font(56, True), fill=WHITE)
    lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
    fg = (8, 12, 22) if lum > 150 else WHITE
    inner = W - 2 * MARGIN - 120
    rows = []
    for q in questions:
        fa, la, lha = _fit_block(d, q["options"][q["answer"]], inner, 90, (36, 33, 30), True, 1.22)
        fe, le, lhe = _fit_block(d, q["explain"], inner, 120, (30, 28, 26, 24), False, 1.32)
        rows.append((fa, la, lha, fe, le, lhe, len(la) * lha + 8 + len(le) * lhe))
    top, bottom = 290, H - 160
    gap = 26
    if sum(max(r[6], 84) for r in rows) + gap * (len(rows) - 1) > bottom - top:
        raise ValueError("Cevap anahtarı slayta sığmadı")
    y = top
    for i, (q, r) in enumerate(zip(questions, rows)):
        fa, la, lha, fe, le, lhe, h = r
        h = max(h, 84)
        d.rounded_rectangle([(MARGIN, y), (MARGIN + 84, y + 84)], radius=20, fill=(*accent, 255))
        d.text((MARGIN + 42, y + 42), LETTERS[q["answer"]], font=_font(48, True), fill=fg, anchor="mm")
        d.text((MARGIN + 42, y + 104), f"S{i + 1}", font=_font(22, True), fill=MUTED, anchor="mm")
        ty = _draw_lines(d, (MARGIN + 120, y), la, fa, lha, WHITE) + 8
        _draw_lines(d, (MARGIN + 120, ty), le, fe, lhe, (203, 213, 225))
        y += max(h, 124) + gap if i < len(rows) - 1 else h
        if i < len(rows) - 1:
            d.line([(MARGIN + 120, y - gap // 2), (W - MARGIN, y - gap // 2)], fill=(255, 255, 255, 30), width=1)
    _footer(d, W, H, page, accent, f"{total - 1}/{total}  •  KAYDIR →")
    im.convert("RGB").save(out, "JPEG", quality=94)
    return out


def render_quiz_outro(n: int, page_kind: str, accent: tuple, out: Path, total: int) -> Path:
    page = PAGES[page_kind]
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    _badge(d, MARGIN, 92, "SKORUN?", accent)
    _progress(d, W, 116, total - 1, total, accent)
    y = 260
    f, lines, lh = _fit_block(d, "KAÇ DOĞRU YAPTIN?", W - 2 * MARGIN, 220, (96, 88, 80, 72), True, 1.18)
    y = _draw_lines(d, (MARGIN, y), lines, f, lh, WHITE) + 24
    d.rectangle([(MARGIN, y), (MARGIN + 140, y + 8)], fill=(*accent, 255))
    y += 56
    fb, lb, lhb = _fit_block(d, f"Yorumlara 0-{n} yaz. Kaydet, arkadaşını etiketle; o kaç yapacak?", W - 2 * MARGIN, 230,
                             (44, 40, 36, 32), False, 1.36)
    _draw_lines(d, (MARGIN, y), lb, fb, lhb, (226, 232, 240))
    cy = H - 470
    d.rounded_rectangle([(MARGIN, cy), (W - MARGIN, cy + 250)], radius=30, fill=(*accent, 255))
    lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
    fg = (8, 12, 22) if lum > 150 else WHITE
    d.text((W // 2, cy + 62), "TAKİP ET", font=_font(56, True), fill=fg, anchor="mm")
    d.text((W // 2, cy + 132), page["handle"], font=_font(44, True), fill=fg, anchor="mm")
    d.text((W // 2, cy + 200), "Kaydet  •  Paylaş  •  Her hafta yeni test", font=_font(30, True), fill=fg, anchor="mm")
    d.text((W // 2, cy + 290), page["sister_line"], font=_font(28, True), fill=MUTED, anchor="mm")
    _footer(d, W, H, page, accent, f"{total}/{total}")
    im.convert("RGB").save(out, "JPEG", quality=94)
    return out


def render_quiz(questions: list[dict], page_kind: str, out_dir: Path) -> list[Path]:
    accent = PAGE_ACCENT[page_kind]
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(questions)
    total = n + 3
    slides = [render_quiz_cover(page_kind, n, accent, out_dir / "quiz_1.jpg", total)]
    for i, q in enumerate(questions):
        slides.append(render_question(q, i, n, page_kind, accent, out_dir / f"quiz_{i + 2}.jpg", total))
    slides.append(render_answers(questions, page_kind, accent, out_dir / f"quiz_{n + 2}.jpg", total))
    slides.append(render_quiz_outro(n, page_kind, accent, out_dir / f"quiz_{n + 3}.jpg", total))
    return slides


# ----------------------------------------------------------------------------
# Açıklama ve yayın akışı
# ----------------------------------------------------------------------------
def build_quiz_caption(n: int, page_kind: str, variant: int = 0) -> str:
    page, txt = PAGES[page_kind], QUIZ_TEXT[page_kind]
    tags = []
    for t in txt["tags"] + page["extra_tags"] + ["#test"]:
        if t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
    return "\n".join([
        txt["title"].format(n=n),
        "",
        txt["intro"].format(n=n) + " Cevaplar son slaytta.",
        "",
        f"Kaç doğru? 0-{n} yaz, arkadaşını etiketle.",
        "",
        page["follow_lines"][variant % len(page["follow_lines"])],
        page["sister_line"],
        "",
        " ".join(tags[:5]),
    ]).strip()


def is_quiz_day(now_tr: datetime) -> bool:
    """Pazar (TSİ) akşam özgün carousel slotu."""
    return now_tr.weekday() == 6 and oc.original_slot_key(now_tr) == "original_pm"


def _already_posted(recent_captions: list[str] | None, n_title_markers=("haftanın", "kendini test et")) -> bool:
    for cap in recent_captions or []:
        c = _fold(cap)
        if all(_fold(m) in c for m in n_title_markers):
            return True
    return False


def run_weekly_quiz(
    page_kind: str,
    data: dict,
    now_tr: datetime,
    upload_fn: Callable[[Path], str],
    publish_carousel_fn: Callable[..., str],
    publish_story_fn: Callable[[str], object] | None = None,
    sanitize_fn: Callable[[str], str] | None = None,
    max_daily_stories: int = 16,
    out_dir: Path = Path("."),
    recent_captions: list[str] | None = None,
    save_fn: Callable[[dict], None] | None = None,
    fix_fn: Callable[[str], str] | None = None,
    requests_mod=None,
) -> tuple[bool, str] | None:
    """Testi yayınlar. None = test yapılmadı (normal özgün carousel akışı sürmeli); aksi halde (başarılı_mı, mesaj)."""
    wk = week_key(now_tr)
    if (data.get(QUIZ_KEY) or {}).get(wk):
        print(f"Haftalık test {wk} için zaten yapıldı.")
        return None
    if _already_posted(recent_captions):
        data.setdefault(QUIZ_KEY, {})[wk] = {"ts": now_tr.isoformat(), "note": "instagram'da bulundu"}
        print("Haftalık test Instagram'da zaten yayında, kilitlendi.")
        return None
    harvest(data, now_tr)
    questions = build_questions(data.get(POOL_KEY, []), page_kind, now_tr, fix_fn, requests_mod)
    slides = None
    while len(questions) >= MIN_QUESTIONS and slides is None:
        try:
            slides = render_quiz(questions, page_kind, out_dir)
        except ValueError as exc:
            print(f"Haftalık test çizilemedi ({exc}); bir soru eksiltiliyor.")
            questions = questions[:-1]
    if slides is None:
        print(f"Haftalık test üretilemedi: yeterli geçerli soru yok ({len(questions)}).")
        return None
    caption = build_quiz_caption(len(questions), page_kind, int(wk[-2:]))
    if sanitize_fn:
        caption = sanitize_fn(caption)
    urls = [upload_fn(p) for p in slides]
    if not all(urls):
        print("Haftalık test görsel yüklemesi başarısız; normal özgün carousel'a düşülüyor.")
        return None

    today_key = now_tr.strftime("%Y-%m-%d")
    done = data.setdefault("special_days", {}).setdefault(today_key, [])
    counts = data.setdefault("daily_counts", {}).setdefault(today_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
    slot = oc.original_slot_key(now_tr)
    # Hafta kilidi ve slot yayından ÖNCE yazılır (Meta hatasında süreç sonlansa bile tekrar paylaşılmaz)
    data.setdefault(QUIZ_KEY, {})[wk] = {"ts": now_tr.isoformat(), "q": len(questions)}
    if slot not in done:
        done.append(slot)
    if save_fn:
        save_fn(data)
    pub_id = publish_carousel_fn(urls, caption, review_image=slides[0])
    if not pub_id:
        return False, f"kurul reddetti [haftalık test {wk}]"
    counts["originals"] = counts.get("originals", 0) + 1
    counts["posts"] = counts.get("posts", 0) + 1
    accent = PAGE_ACCENT[page_kind]
    if publish_story_fn and counts.get("stories", 0) < max_daily_stories:
        try:
            story = oc.render_story_mirror({}, PAGES[page_kind], accent, slides[0], out_dir / "quiz_story.jpg")
            if publish_story_fn(upload_fn(story)):
                counts["stories"] = counts.get("stories", 0) + 1
        except Exception as exc:
            print(f"Haftalık test Story aynası atlandı: {exc}")
    return True, f"Haftalık test {wk} ({len(questions)} soru)"
