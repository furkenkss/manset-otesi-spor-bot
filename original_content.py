# -*- coding: utf-8 -*-
"""
Özgün ve telifsiz bilgi carousel'ları (iki repoda aynı dosya).

- İçerik `content_bank/news.json` veya `content_bank/sport.json` içindedir: kendi yazdığımız, zamandan bağımsız
  (evergreen) açıklayıcı kartlar. Dış fotoğraf, logo veya yayıncı metni kullanılmaz; tüm görseller Pillow ile çizilir.
- Carousel: kapak (kanca) + 4 bilgi slaytı + kapanış slaytı (akılda kalsın, iki seçenekli soru, kaydet/takip et,
  kardeş sayfa). Kapanış slaytı takipçi dönüşümü içindir: kaydeden/kaydıran kişiye net bir "takip et" çağrısı.
- Ağ çağrısı yapmaz; yayınlama bot.py'deki fonksiyonlarla yapılır (bkz. `run_original_carousel`).
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import post_reels
from contrast import readable_on_dark, text_on
import kalite

W, H = 1080, 1350
SW, SH = 1080, 1920
MARGIN = 84

BANK_DIR = Path(__file__).resolve().parent / "content_bank"

PAGES = {
    "news": {
        "handle": "@manset.otesi",
        "brand": "MANŞET ÖTESİ",
        "mono": "MÖ",
        "sister": "@mansetotesispor",
        "sister_line": "Spor tarafı için: @mansetotesispor",
        "bank": "news.json",
        # Haber hesabının marka rengi (logodaki kırmızı). Kategoriden bağımsız tüm slaytlarda kullanılır;
        # böylece EKONOMİ gibi yeşil kategoriler spor hesabının yeşil şablonuna benzemez.
        "accent": (239, 68, 68),
        "extra_tags": ["#bilgi", "#gündem"],
        "follow_lines": [
            "Her gün bir konuyu 1 dakikada anlatıyoruz. Seriyi kaçırmamak için @manset.otesi'yi takip et.",
            "Lazım olduğunda bulmak için kaydet; yeni açıklayıcı kartlar için @manset.otesi'yi takip et.",
            "Bunu bilmesi gereken birine gönder. Gündemi anlaşılır takip etmek için @manset.otesi.",
        ],
    },
    "sport": {
        "handle": "@mansetotesispor",
        "brand": "MANŞET ÖTESİ SPOR",
        "mono": "MÖ",
        "sister": "@manset.otesi",
        "sister_line": "Gündem ve ekonomi için: @manset.otesi",
        "bank": "sport.json",
        "extra_tags": ["#spor", "#futbolbilgisi"],
        "follow_lines": [
            "Her gün bir kuralı ya da taktiği 1 dakikada anlatıyoruz. Seriyi kaçırmamak için @mansetotesispor'u takip et.",
            "Maç izlerken lazım olacak; kaydet. Yeni kartlar için @mansetotesispor'u takip et.",
            "Bunu tartıştığın arkadaşına gönder. Skorlar ve spor bilgisi için @mansetotesispor.",
        ],
    },
}

CATEGORY_ACCENTS = {
    "EKONOMİ": (16, 185, 129),
    "TEKNOLOJİ": (56, 189, 248),
    "DÜNYA": (99, 102, 241),
    "GÜNDEM": (239, 68, 68),
    "FUTBOL": (34, 197, 94),
    "BASKETBOL": (249, 115, 22),
    "GENEL": (168, 85, 247),
}
DEFAULT_ACCENT = (239, 68, 68)
WHITE = (255, 255, 255)
MUTED = (174, 188, 208)
DIM = (120, 136, 160)

_MOJIBAKE_RE = re.compile(r"Ã.|Ä.|Å.|â€|\ufffd")
_JUNK_RE = re.compile(r"devamını oku|sonraki haber|önceki haber|haberin devamı", re.IGNORECASE)

MAX_DAILY_ORIGINALS = 2
ORIGINAL_GAP_DAYS = 7  # furkan 24.12.2026: haftada bir; arada slot normal gönderi olur


# ----------------------------------------------------------------------------
# İçerik bankası
# ----------------------------------------------------------------------------
def _item_texts(item: dict) -> list[str]:
    out = [item.get("hook", ""), item.get("title", ""), item.get("takeaway", ""), item.get("question", "")]
    for s in item.get("slides", []):
        out += [s.get("head", ""), s.get("body", "")]
    return out


def validate_item(item: dict) -> tuple[bool, str]:
    """Kartı basmadan önce son güvenlik: alanlar dolu, 4 slayt, bozuk Türkçe/site artığı yok."""
    for key in ("id", "series", "category", "hook", "title", "takeaway", "question"):
        if not str(item.get(key, "")).strip():
            return False, f"eksik alan: {key}"
    slides = item.get("slides") or []
    if len(slides) != 4 or any(not s.get("head") or not s.get("body") for s in slides):
        return False, "4 dolu slayt yok"
    for t in _item_texts(item):
        if _MOJIBAKE_RE.search(t or ""):
            return False, "bozuk Türkçe karakter"
        if _JUNK_RE.search(t or ""):
            return False, "site artığı / tık ifadesi"
    return True, "ok"


def load_bank(page_kind: str, bank_dir: Path | None = None) -> list[dict]:
    path = (bank_dir or BANK_DIR) / PAGES[page_kind]["bank"]
    try:
        items = json.loads(path.read_text(encoding="utf-8")).get("items", [])
    except Exception as exc:
        print(f"Özgün içerik bankası okunamadı ({path}): {exc}")
        return []
    good = []
    for it in items:
        ok, why = validate_item(it)
        if ok:
            good.append(it)
        else:
            print(f"Özgün kart atlandı [{it.get('id')}]: {why}")
    return good


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").strip().lower())


def already_on_instagram(item: dict, recent_captions: list[str] | None) -> bool:
    """Kartın kancası/başlığı son gönderilerin açıklamasında geçiyorsa True. Meta yayını tamamlayıp yine de hata
    döndürdüğünde (ör. 2207051) durum kaydı kaçabiliyor; bu kontrol aynı kartın ikinci kez paylaşılmasını önler."""
    if not recent_captions:
        return False
    hook, title = _norm(item.get("hook", "")), _norm(item.get("title", ""))
    for cap in recent_captions:
        c = _norm(cap)
        if (hook and hook in c) or (title and f"• {title}" in c):
            return True
    return False


# Hesaptan elle silinip yeniden yayınlanacak kartlar. Her biri bir kez öne alınır; yayınlanınca
# state["republished"] listesine yazılır ve bir daha öne alınmaz.
REPUBLISH_IDS: tuple[str, ...] = (
    "eko-enflasyon",  # 20.12: haber hesabında spor yeşili şablonla çıktı, kırmızı tasarımla yeniden
)


def pick_next_item(bank: list[dict], state: dict, recent_captions: list[str] | None = None) -> dict | None:
    """Kullanılmamış kartlardan seçer; aynı seriyi/kategoriyi art arda vermez. Banka biterse en eski
    kullanılanlardan yeniden başlar (son 10 kart hariç), böylece akış hiç durmaz ama yakın tekrar olmaz."""
    if not bank:
        return None
    for it in bank:
        if already_on_instagram(it, recent_captions) and it["id"] not in state.get("used", []):
            print(f"Özgün kart zaten Instagram'da yayında, kullanıldı sayılıyor: {it['id']}")
            mark_used(it, state)
    done = set(state.get("republished", []))
    for rid in REPUBLISH_IDS:
        if rid in done:
            continue
        it = next((x for x in bank if x["id"] == rid), None)
        if it is None:
            continue
        if recent_captions and already_on_instagram(it, recent_captions):
            # Silinmemiş: yeniden yayınlamaya gerek yok, bir daha denenmesin
            state["republished"] = list(state.get("republished", [])) + [rid]
            continue
        return it
    used = list(state.get("used", []))
    used_set = set(used)
    pool = [it for it in bank if it["id"] not in used_set]
    if not pool:
        recent = set(used[-10:])
        pool = [it for it in bank if it["id"] not in recent] or list(bank)
        state["used"] = used[-10:]
    last_series = state.get("last_series", "")
    last_cat = state.get("last_category", "")
    for pref in (
        lambda it: it["series"] != last_series and it["category"] != last_cat,
        lambda it: it["series"] != last_series,
        lambda it: True,
    ):
        cand = [it for it in pool if pref(it)]
        if cand:
            # Serileri dengeli döndür: en az kullanılmış seriden ilk kart
            counts: dict[str, int] = {}
            by_id = {it["id"]: it for it in bank}
            for uid in state.get("used", []):
                s = by_id.get(uid, {}).get("series")
                if s:
                    counts[s] = counts.get(s, 0) + 1
            cand.sort(key=lambda it: counts.get(it["series"], 0))
            return cand[0]
    return None


def mark_used(item: dict, state: dict) -> None:
    state["used"] = (list(state.get("used", [])) + [item["id"]])[-400:]
    if item["id"] in REPUBLISH_IDS and item["id"] not in state.get("republished", []):
        state["republished"] = list(state.get("republished", [])) + [item["id"]]
    state["last_series"] = item["series"]
    state["last_category"] = item["category"]


# ----------------------------------------------------------------------------
# Çizim yardımcıları
# ----------------------------------------------------------------------------
_FONT_CACHE: dict[tuple[int, bool], ImageFont.ImageFont] = {}


def _font(size: int, bold: bool = False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    cands = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    f = None
    for p in cands:
        if os.path.exists(p):
            f = ImageFont.truetype(p, size=size)
            break
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _text_w(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    b = draw.textbbox((0, 0), text, font=font)
    return b[2] - b[0]


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words = (text or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if _text_w(draw, trial, font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_block(draw, text: str, max_w: int, max_h: int, sizes: tuple[int, ...], bold: bool, spacing: float = 1.28):
    """Metni kutuya sığan en büyük puntoyla satırlara böler. Hiçbir zaman metin kesmez: en küçük puntoda da
    sığmazsa ValueError fırlatır (kart basılmaz)."""
    for sz in sizes:
        f = _font(sz, bold)
        lines = _wrap(draw, text, f, max_w)
        line_h = int(sz * spacing)
        if lines and len(lines) * line_h <= max_h and all(_text_w(draw, ln, f) <= max_w for ln in lines):
            return f, lines, line_h
    raise ValueError(f"Metin kutuya sığmadı: {text[:40]}...")


def _draw_lines(draw, xy: tuple[int, int], lines: list[str], font, line_h: int, fill) -> int:
    x, y = xy
    for ln in lines:
        draw.text((x, y), ln, font=font, fill=fill)
        y += line_h
    return y


def _backdrop(w: int, h: int, accent: tuple) -> Image.Image:
    """Koyu degrade + vurgu renginde yumuşak ışık + ince geometrik doku (tamamen kod ile üretilir)."""
    grad = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        grad.putpixel((0, y), (int(9 + 8 * t), int(13 + 10 * t), int(24 + 18 * t)))
    base = grad.resize((w, h)).convert("RGBA")
    glow = Image.new("RGBA", (w // 4, h // 4), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([(w // 4 - 150, -70), (w // 4 + 70, 150)], fill=(*accent, 70))
    gd.ellipse([(-90, h // 4 - 130), (110, h // 4 + 60)], fill=(*accent, 34))
    glow = glow.filter(ImageFilter.GaussianBlur(28)).resize((w, h), Image.Resampling.BILINEAR)
    base = Image.alpha_composite(base, glow)
    tex = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    td = ImageDraw.Draw(tex)
    for gx in range(0, w, 54):
        for gy in range(0, h, 54):
            td.point((gx, gy), fill=(255, 255, 255, 22))
    return Image.alpha_composite(base, tex).convert("RGB")


def _badge(draw, x: int, y: int, text: str, accent: tuple, size: int = 26) -> int:
    f = _font(size, True)
    tw = _text_w(draw, text, f)
    x2 = x + tw + 44
    draw.rounded_rectangle([(x, y), (x2, y + size + 26)], radius=(size + 26) // 2, fill=(*accent, 255))
    fg = text_on(accent)
    draw.text(((x + x2) // 2, y + (size + 26) // 2), text, font=f, fill=fg, anchor="mm")
    return x2


def _footer(draw, w: int, h: int, page: dict, accent: tuple, right_text: str) -> None:
    fy = h - 128
    draw.line([(MARGIN, fy), (w - MARGIN, fy)], fill=(255, 255, 255, 40), width=1)
    draw.rounded_rectangle([(MARGIN, fy + 30), (MARGIN + 52, fy + 82)], radius=12, fill=(*accent, 255))
    draw.text((MARGIN + 26, fy + 56), page["mono"], font=_font(24, True), fill=text_on(accent), anchor="mm")
    draw.text((MARGIN + 70, fy + 56), page["handle"], font=_font(28, True), fill=WHITE, anchor="lm")
    draw.text((w - MARGIN, fy + 56), right_text, font=_font(24, True), fill=MUTED, anchor="rm")


def _progress(draw, w: int, y: int, idx: int, total: int, accent: tuple) -> None:
    seg_w, gap = 46, 10
    x = w - MARGIN - total * seg_w - (total - 1) * gap
    for i in range(total):
        col = (*accent, 255) if i <= idx else (255, 255, 255, 50)
        draw.rounded_rectangle([(x, y), (x + seg_w, y + 8)], radius=4, fill=col)
        x += seg_w + gap


# ----------------------------------------------------------------------------
# Slaytlar
# ----------------------------------------------------------------------------
def render_cover(item: dict, page: dict, accent: tuple, out: Path, total: int) -> Path:
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    _badge(d, MARGIN, 92, item["series"], accent)
    _progress(d, W, 116, 0, total, accent)
    # Büyük dekoratif soru/ünlem işareti (kod ile çizilir)
    # Silik dekoratif soru işareti ayrı katmanda (metnin arkasında, saydam)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((W - 40, H - 900), "?", font=_font(560, True), fill=(*accent, 34), anchor="ra")
    im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    y = 300
    f, lines, lh = _fit_block(d, item["hook"], W - 2 * MARGIN, 470, (92, 84, 76, 68, 62, 56), True, 1.18)
    y = _draw_lines(d, (MARGIN, y), lines, f, lh, WHITE)
    y += 34
    d.rectangle([(MARGIN, y), (MARGIN + 140, y + 8)], fill=(*accent, 255))
    y += 44
    f2, l2, lh2 = _fit_block(d, item["title"], W - 2 * MARGIN, 140, (44, 40, 36), True)
    _draw_lines(d, (MARGIN, y), l2, f2, lh2, (*readable_on_dark(accent), 255))
    # Kaydır çağrısı
    py = H - 250
    pf = _font(30, True)
    label = post_reels.kaydir("KAYDIR VE ÖĞREN  →", "İZLE VE ÖĞREN")
    pw = _text_w(d, label, pf) + 64
    d.rounded_rectangle([(W - MARGIN - pw, py), (W - MARGIN, py + 70)], radius=35, outline=(*accent, 255), width=3)
    d.text((W - MARGIN - pw // 2, py + 35), label, font=pf, fill=WHITE, anchor="mm")
    d.text((MARGIN, py + 35), "KAYDET", font=_font(26, True), fill=MUTED, anchor="lm")
    _footer(d, W, H, page, accent, "")
    im.convert("RGB").save(out, "JPEG", **kalite.JPEG)
    return out


def _verdict_color(head: str) -> tuple:
    """"Doğru mu Yanlış mı?" serisinde hüküm başlığı renkli: Doğru yeşil, Yanlış kırmızı, Kısmen doğru amber."""
    low = (head or "").lower()
    if not low.startswith("kısa cevap"):
        return WHITE
    if "kısmen" in low:
        return (251, 191, 36)
    if "yanlış" in low:
        return (248, 113, 113)
    if "doğru" in low:
        return (74, 222, 128)
    return WHITE


def render_point(item: dict, idx: int, page: dict, accent: tuple, out: Path, total: int) -> Path:
    slide = item["slides"][idx]
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    _badge(d, MARGIN, 92, item["title"].upper() if len(item["title"]) <= 30 else item["series"], accent, 24)
    _progress(d, W, 116, idx + 1, total, accent)
    num = f"{idx + 1:02d}"
    num_h = 250
    f, lines, lh = _fit_block(d, slide["head"], W - 2 * MARGIN, 180, (66, 60, 54, 48), True, 1.16)
    head_h = len(lines) * lh
    top, bottom = 200, H - 180
    body_max = bottom - top - num_h - head_h - 76
    fb, lb, lhb = _fit_block(d, slide["body"], W - 2 * MARGIN, body_max, (48, 45, 42, 39, 36, 34), False, 1.42)
    block_h = num_h + head_h + 76 + len(lb) * lhb
    # İçerik bloğunu dikeyde ortala (kısa metinlerde alt yarı boş kalmasın)
    y = top + max(0, (bottom - top - block_h) // 2)
    d.text((MARGIN - 6, y), num, font=_font(210, True), fill=(*readable_on_dark(accent), 255))
    y += num_h
    y = _draw_lines(d, (MARGIN, y), lines, f, lh, _verdict_color(slide["head"]))
    y += 30
    d.rectangle([(MARGIN, y), (MARGIN + 90, y + 6)], fill=(*accent, 255))
    y += 46
    _draw_lines(d, (MARGIN, y), lb, fb, lhb, (226, 232, 240))
    _footer(d, W, H, page, accent, f"{idx + 2}/{total}" + post_reels.kaydir("  •  KAYDIR →", ""))
    im.convert("RGB").save(out, "JPEG", **kalite.JPEG)
    return out


def render_outro(item: dict, page: dict, accent: tuple, out: Path, total: int) -> Path:
    im = _backdrop(W, H, accent)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))
    _badge(d, MARGIN, 92, "AKILDA KALSIN", accent)
    _progress(d, W, 116, total - 1, total, accent)
    # Özet kutusu
    y = 210
    ft, lt, lht = _fit_block(d, item["takeaway"], W - 2 * MARGIN - 70, 260, (52, 48, 44, 40, 36), True, 1.24)
    box_h = len(lt) * lht + 70
    d.rounded_rectangle([(MARGIN, y), (W - MARGIN, y + box_h)], radius=26, fill=(255, 255, 255, 16), outline=(*accent, 255), width=3)
    _draw_lines(d, (MARGIN + 36, y + 36), lt, ft, lht, WHITE)
    y += box_h + 54
    d.text((MARGIN, y), "SENCE?", font=_font(30, True), fill=(*readable_on_dark(accent), 255))
    y += 52
    fq, lq, lhq = _fit_block(d, item["question"], W - 2 * MARGIN, 190, (42, 38, 35, 32), False, 1.3)
    y = _draw_lines(d, (MARGIN, y), lq, fq, lhq, (226, 232, 240))
    d.text((MARGIN, y + 8), "Cevabını yorumlara yaz.", font=_font(28, False), fill=MUTED)
    # Takip et / kaydet bloğu
    cy = H - 470
    d.rounded_rectangle([(MARGIN, cy), (W - MARGIN, cy + 250)], radius=30, fill=(*accent, 255))
    fg = text_on(accent)
    d.text((W // 2, cy + 62), "TAKİP ET", font=_font(56, True), fill=fg, anchor="mm")
    hf = _font(44, True)
    d.text((W // 2, cy + 132), page["handle"], font=hf, fill=fg, anchor="mm")
    d.text((W // 2, cy + 200), "Kaydet  •  Paylaş  •  Her gün yeni kart", font=_font(30, True), fill=fg, anchor="mm")
    d.text((W // 2, cy + 290), page["sister_line"], font=_font(28, True), fill=MUTED, anchor="mm")
    _footer(d, W, H, page, accent, f"{total}/{total}")
    im.convert("RGB").save(out, "JPEG", **kalite.JPEG)
    return out


def render_story_mirror(item: dict, page: dict, accent: tuple, cover_path: Path, out: Path) -> Path:
    """Yeni gönderiyi takipçilere duyuran 9:16 Story: kapak küçültülmüş + 'yeni gönderi' bandı."""
    im = _backdrop(SW, SH, accent)
    d = ImageDraw.Draw(im, "RGBA")
    _badge(d, MARGIN, 150, "YENİ GÖNDERİ", accent, 30)
    with Image.open(cover_path) as cv:
        cw = SW - 2 * MARGIN + 40
        ch = int(cw * cv.height / cv.width)
        card = cv.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
    cx, cy = (SW - cw) // 2, 280
    shadow = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([(cx + 10, cy + 18), (cx + cw + 10, cy + ch + 18)], radius=30, fill=(0, 0, 0, 140))
    im = Image.alpha_composite(im.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(18))).convert("RGB")
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (cw, ch)], radius=30, fill=255)
    im.paste(card, (cx, cy), mask)
    d = ImageDraw.Draw(im, "RGBA")
    ty = cy + ch + 70
    d.text((SW // 2, ty), post_reels.kaydir("Profilde: kaydır, kaydet", "Profilde: izle, kaydet"), font=_font(44, True), fill=WHITE, anchor="mm")
    d.text((SW // 2, ty + 70), page["handle"], font=_font(38, True), fill=(*readable_on_dark(accent), 255), anchor="mm")
    im.convert("RGB").save(out, "JPEG", **kalite.JPEG)
    return out


def page_accent(item: dict, page_kind: str) -> tuple:
    """Sayfanın sabit marka rengi varsa onu, yoksa kategori rengini döner (spor: kategoriye göre)."""
    fixed = PAGES.get(page_kind, {}).get("accent")
    if fixed:
        return fixed
    return CATEGORY_ACCENTS.get(item.get("category", ""), DEFAULT_ACCENT)


def render_carousel(item: dict, page_kind: str, out_dir: Path) -> list[Path]:
    page = PAGES[page_kind]
    accent = page_accent(item, page_kind)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 6
    slides = [render_cover(item, page, accent, out_dir / "orig_1.jpg", total)]
    for i in range(4):
        slides.append(render_point(item, i, page, accent, out_dir / f"orig_{i + 2}.jpg", total))
    slides.append(render_outro(item, page, accent, out_dir / "orig_6.jpg", total))
    return slides


# ----------------------------------------------------------------------------
# Açıklama (caption)
# ----------------------------------------------------------------------------
def build_original_caption(item: dict, page_kind: str, variant: int = 0) -> str:
    page = PAGES[page_kind]
    tags = []
    for t in list(item.get("hashtags", []))[:3] + page["extra_tags"]:
        t = t.strip()
        if t.startswith("#") and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
    def _join(head: str, body: str) -> str:
        head = head.strip()
        return f"{head} {body}" if head.endswith(("?", "!", ".")) else f"{head}: {body}"

    lines = [item["hook"], f"{item['series']} • {item['title']}", ""]
    for n, s in enumerate(item["slides"], 1):
        lines.append(f"{n}) {_join(s['head'], s['body'])}")
    lines += [
        "",
        f"Akılda kalsın: {item['takeaway']}",
        "",
        f"{item['question']} Yorumlara yaz.",
        "",
        page["follow_lines"][variant % len(page["follow_lines"])],
        page["sister_line"],
        "",
        " ".join(tags[:5]),
    ]
    return "\n".join(lines).strip()


FOLLOW_CTAS = {
    "news": (
        "Gündemi sade ve hızlı takip etmek için @manset.otesi'yi takip et.",
        "Önemli gelişmeleri kaçırmamak için @manset.otesi'yi takip et, gönderiyi kaydet.",
        "Bu haberi bilmesi gereken birine gönder; günün özeti için @manset.otesi'yi takip et.",
    ),
    "sport": (
        "Skorlar, transferler ve maç sonu kartları için @mansetotesispor'u takip et.",
        "Maç günlerini kaçırmamak için @mansetotesispor'u takip et, gönderiyi kaydet.",
        "Bunu takımını tutan arkadaşına gönder; spor gündemi için @mansetotesispor'u takip et.",
    ),
}


def follow_cta_line(page_kind: str, seed: str = "") -> str:
    """Haber açıklamalarına eklenen takip çağrısı. Aynı haber için hep aynı cümle (tutarlı), haberler arasında dönüşümlü."""
    opts = FOLLOW_CTAS.get(page_kind) or FOLLOW_CTAS["news"]
    return opts[sum(map(ord, seed or "")) % len(opts)]


# ----------------------------------------------------------------------------
# Yayın akışı (bot.py'den çağrılır)
# ----------------------------------------------------------------------------
def original_slot_key(now_tr: datetime) -> str:
    return "original_am" if now_tr.hour < 16 else "original_pm"


def card_due(data: dict, now_tr: datetime) -> bool:
    """Zamanlı turda özgün kart sırası mı? Son bilgi kartından ORIGINAL_GAP_DAYS gün geçmediyse değil.
    Pazar akşamının haftalık testi bu aralığa takılmaz ve bilgi kartı sayılmaz."""
    try:
        import weekly_quiz
        if weekly_quiz.is_quiz_day(now_tr) and weekly_quiz.week_key(now_tr) not in data.get("weekly_quiz", {}):
            return True
    except Exception as exc:
        print(f"Haftalık test kontrolü atlandı: {exc}")
    days = [now_tr - timedelta(days=i) for i in range(ORIGINAL_GAP_DAYS)]
    last = data.get("original_content", {}).get("last_card")
    if last:
        return last < days[-1].strftime("%Y-%m-%d")
    # last_card henüz yazılmamışsa günlük sayaca bak (pazar günleri haftalık test olabilir, sayılmaz)
    counts = data.get("daily_counts", {})
    return not any(counts.get(d.strftime("%Y-%m-%d"), {}).get("originals", 0) for d in days if d.weekday() != 6)


def run_original_carousel(
    page_kind: str,
    data: dict,
    now_tr: datetime,
    upload_fn: Callable[[Path], str],
    publish_carousel_fn: Callable[..., str],
    publish_story_fn: Callable[[str], object] | None = None,
    sanitize_fn: Callable[[str], str] | None = None,
    max_daily_stories: int = 16,
    out_dir: Path = Path("."),
    force: bool = False,
    recent_captions: list[str] | None = None,
    save_fn: Callable[[dict], None] | None = None,
    fix_fn: Callable[[str], str] | None = None,
) -> tuple[bool, str]:
    """Günde en çok 2 (sabah/akşam) özgün carousel yayınlar. Durum `data` içinde tutulur:
    data['original_content'] = {used, last_series, last_category}; slot kilidi data['special_days'][gün].
    Dönüş: (yayınlandı_mı, açıklama)."""
    today_key = now_tr.strftime("%Y-%m-%d")
    done = data.setdefault("special_days", {}).setdefault(today_key, [])
    counts = data.setdefault("daily_counts", {}).setdefault(today_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
    slot = original_slot_key(now_tr)
    if not force:
        if slot in done:
            return False, f"{slot} bugün zaten yapıldı"
        if counts.get("originals", 0) >= MAX_DAILY_ORIGINALS:
            return False, "günlük özgün içerik limiti doldu"

    # Pazar akşamı: önce "Haftanın 5 Haberi Testi" denenir; üretilemezse normal özgün kart akışı sürer
    try:
        import weekly_quiz
        if weekly_quiz.is_quiz_day(now_tr):
            qres = weekly_quiz.run_weekly_quiz(
                page_kind, data, now_tr, upload_fn, publish_carousel_fn, publish_story_fn, sanitize_fn,
                max_daily_stories, out_dir, recent_captions, save_fn, fix_fn)
            if qres is not None:
                return qres
    except Exception as exc:
        print(f"Haftalık test atlandı: {exc}")

    state = data.setdefault("original_content", {})
    bank = load_bank(page_kind)
    item = pick_next_item(bank, state, recent_captions)
    if not item:
        return False, "özgün içerik bankası boş"

    try:
        slides = render_carousel(item, page_kind, out_dir)
    except ValueError as exc:
        # Sığmayan metin karta basılmaz; kart kullanılmış sayılır ki her tur aynı karta takılmasın
        mark_used(item, state)
        return False, f"kart çizilemedi [{item['id']}]: {exc}"

    variant = len(state.get("used", []))
    caption = build_original_caption(item, page_kind, variant)
    if sanitize_fn:
        caption = sanitize_fn(caption)

    urls = [upload_fn(p) for p in slides]
    if not all(urls):
        return False, "görsel yükleme başarısız"
    # Kart ve slot yayından ÖNCE kullanıldı sayılır ve kaydedilir: yayın fonksiyonu Meta hatasında süreci sonlandırsa
    # (sys.exit) bile durum kaybolmaz, aynı kart bir sonraki turda tekrar paylaşılmaz.
    mark_used(item, state)
    state["last_card"] = today_key
    if slot not in done:
        done.append(slot)
    if save_fn:
        save_fn(data)
    pub_id = publish_carousel_fn(urls, caption, review_image=slides[0])
    if not pub_id:
        return False, f"kurul reddetti [{item['id']}]"
    counts["originals"] = counts.get("originals", 0) + 1
    counts["posts"] = counts.get("posts", 0) + 1

    if publish_story_fn and counts.get("stories", 0) < max_daily_stories:
        try:
            story = render_story_mirror(item, PAGES[page_kind], page_accent(item, page_kind),
                                        slides[0], out_dir / "orig_story.jpg")
            if publish_story_fn(upload_fn(story)):
                counts["stories"] = counts.get("stories", 0) + 1
        except Exception as exc:
            print(f"Özgün içerik Story aynası atlandı: {exc}")
    return True, f"{item['series']} • {item['title']} ({item['id']})"
