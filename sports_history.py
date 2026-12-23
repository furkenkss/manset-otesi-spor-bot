"""Sporda Tarihte Bugün: her olay ayrı, fotoğraflı bir Story (1080x1920).

- Olaylar `assets/spor_tarihte_bugun.json` arşivinden gelir (tarih/skor/golcü elle doğrulanmış kayıtlar).
- Seçim: önce bugünün tarihi (TARİHTE BUGÜN). Yoksa ±7 gün içindeki en yakın olaylar (TARİHTE BU HAFTA),
  o da yoksa arşivden (SPOR ARŞİVİ). Kart her zaman olayın gerçek tarihini yazar; başka günün olayı "bugün" diye sunulmaz.
- Görsel: Wikimedia Commons (yalnız CC0 / kamu malı / CC BY, dosya adında olayla ilgili kelime şartı) →
  Pexels / Pixabay stok fotoğraf → çizilmiş yedek zemin. Görsele not yazılmaz; atfı şart olan kaynakta (Wikimedia CC BY, Unsplash)
  sahibine kart üzerinde küçük atıf yapılır.
- Metin asla yarıda kesilmez: sığmazsa yazı küçülür, yine sığmazsa render_story ValueError fırlatır
  (testler arşivdeki her olayı çizer).
- Durum posted.json > sports_history: {"day", "plan", "done", "used"}.
"""
from __future__ import annotations

import io
import json
import os
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import takim_logo
from contrast import readable_on_dark, text_on
import kalite

BANK_PATH = Path(__file__).with_name("assets") / "spor_tarihte_bugun.json"
W, H = 1080, 1920
BG = (9, 14, 27)
WHITE = (248, 250, 252)
SOFT = (203, 213, 225)
MUTED = (148, 163, 184)
GOLD = (245, 158, 11)
HANDLE = "@mansetotesispor"
UA = "MansetOtesiBot/1.0 (GitHub Actions; telifsiz gorsel arayici)"
TR_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
MAX_PER_DAY = 3          # bugünün tarihiyle eşleşen olay sayısı üst sınırı
MAX_FALLBACK = 2         # bugüne denk olay yoksa (yakın tarih / arşiv)
REUSE_AFTER_DAYS = 300   # aynı olay yaklaşık yılda bir kez
WEEK_WINDOW = 7

KIND_BADGE = {"today": "TARİHTE BUGÜN", "week": "TARİHTE BU HAFTA", "archive": "SPOR ARŞİVİ"}
SPORT_LABEL = {"futbol": "FUTBOL", "basketbol": "BASKETBOL", "voleybol": "VOLEYBOL", "okculuk": "OKÇULUK",
               "atletizm": "ATLETİZM", "f1": "FORMULA 1", "tenis": "TENİS", "boks": "BOKS"}
STOCK_QUERIES = {
    "futbol": ["soccer stadium", "soccer ball goal net", "soccer match"],
    "basketbol": ["basketball arena", "basketball hoop"],
    "voleybol": ["volleyball net", "volleyball match"],
    "okculuk": ["archery target", "archery"],
    "atletizm": ["running track athletics", "sprinter track"],
    "f1": ["race car track", "motorsport race track"],
    "tenis": ["tennis court grass", "tennis ball court"],
    "boks": ["boxing ring", "boxing gloves"],
}
_WIKI_OK_RE = re.compile(r"^(cc0|cc[- ]zero|public domain|pd\b|pd-|cc[- ]by[- ](1\.0|2\.0|2\.5|3\.0|4\.0)$|cc[- ]by$)", re.I)
# Stok aramada "football" Amerikan futbolu da getiriyor: etiket/açıklamada bunlar varsa ele
_STOCK_BAD_RE = re.compile(r"(american football|nfl|rugby|baseball|helmet|quarterback|touchdown|cricket)", re.I)
_WIKI_BAD_TITLE_RE = re.compile(r"(logo|crest|badge|emblem|map|kit|signature|flag|seal|diagram|chart|\.svg|\.gif|\.tif)", re.I)


# ---------------------------------------------------------------- yardımcılar
def _font(size: int, bold: bool = True):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def tr_upper(s: str) -> str:
    return (s or "").replace("i", "İ").replace("ı", "I").upper()


def _ascii(s: str) -> str:
    s = (s or "").replace("ı", "i").replace("İ", "I")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def _strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def load_events(path: Path = BANK_PATH) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            events = json.load(f).get("events", [])
    except Exception as exc:
        print(f"Tarihte bugün arşivi okunamadı: {exc}")
        return []
    ok = []
    for e in events:
        if not all(e.get(k) for k in ("id", "md", "year", "title", "detail", "tag")):
            continue
        if not re.fullmatch(r"\d{2}-\d{2}", e["md"]):
            continue
        ok.append(e)
    return ok


def event_date(e: dict) -> datetime:
    m, d = (int(x) for x in e["md"].split("-"))
    return datetime(int(e["year"]), m, d)


def date_label(e: dict) -> str:
    m, d = (int(x) for x in e["md"].split("-"))
    return f"{d} {TR_MONTHS[m - 1]} {e['year']}"


# ---------------------------------------------------------------- seçim / durum
def _md_distance(md: str, today: datetime) -> int:
    m, d = (int(x) for x in md.split("-"))
    best = 999
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            best = min(best, abs((datetime(y, m, d) - datetime(today.year, today.month, today.day)).days))
        except ValueError:  # 29 Şubat
            continue
    return best


def plan_for_day(events: list[dict], today: datetime, used: dict) -> list[dict]:
    """Bugünün Story planı: [{'id', 'kind'}]. Türk sporu önce gelir."""
    cutoff = (today - timedelta(days=REUSE_AFTER_DAYS)).strftime("%Y-%m-%d")
    fresh = [e for e in events if used.get(e["id"], "0000") < cutoff]
    # Aynı gün kartında aynı olay iki kez çıkmasın; aynı md+yıl+skor kopyalarını ele
    exact = [e for e in fresh if _md_distance(e["md"], today) == 0]
    exact.sort(key=lambda e: (not e.get("tr"), -int(e["year"])))
    if exact:
        return [{"id": e["id"], "kind": "today"} for e in exact[:MAX_PER_DAY]]
    week = [e for e in fresh if _md_distance(e["md"], today) <= WEEK_WINDOW]
    week.sort(key=lambda e: (_md_distance(e["md"], today), not e.get("tr")))
    if week:
        return [{"id": e["id"], "kind": "week"} for e in week[:MAX_FALLBACK]]
    pool = fresh or list(events)
    # Arşiv: en uzun süredir kullanılmayan, Türk sporu önce; tarih sırası güne göre döner
    pool.sort(key=lambda e: (used.get(e["id"], "0000"), not e.get("tr"), _md_distance(e["md"], today)))
    return [{"id": e["id"], "kind": "archive"} for e in pool[:MAX_FALLBACK]]


def next_item(data: dict, now_tr: datetime, events: list[dict] | None = None) -> tuple[dict, str, int, int] | None:
    """Sıradaki paylaşılmamış olay: (olay, tür, sıra(1..), toplam). Plan gün başında bir kez kurulur."""
    events = events if events is not None else load_events()
    if not events:
        return None
    st = data.setdefault("sports_history", {})
    day = now_tr.strftime("%Y-%m-%d")
    if st.get("day") != day:
        st.update({"day": day, "plan": plan_for_day(events, now_tr, st.get("used", {})), "done": []})
    by_id = {e["id"]: e for e in events}
    plan = [p for p in st.get("plan", []) if p.get("id") in by_id]
    for i, p in enumerate(plan):
        if p["id"] not in st.get("done", []):
            return by_id[p["id"]], p.get("kind", "archive"), i + 1, len(plan)
    return None


def mark_done(data: dict, event_id: str, now_tr: datetime) -> None:
    st = data.setdefault("sports_history", {})
    st.setdefault("done", []).append(event_id)
    used = st.setdefault("used", {})
    used[event_id] = now_tr.strftime("%Y-%m-%d")
    # Sözlük büyümesin: yalnız son 400 kayıt
    if len(used) > 400:
        for k in sorted(used, key=used.get)[: len(used) - 400]:
            used.pop(k, None)


# ---------------------------------------------------------------- telifsiz fotoğraf
def search_wikimedia_photos(query: str, keywords: list[str], limit: int = 20, context: list[str] | None = None) -> list[dict]:
    """Commons fotoğrafları: yalnız CC0/PD/CC BY, en az 900 px, dosya adında anahtar kelime.
    context verilirse dosya adında bunlardan biri de geçmeli (ör. Messi + 'argentina': kulüp forması elenir)."""
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
            "gsrsearch": f"filetype:bitmap {query}", "gsrlimit": limit,
            "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280,
        }, headers={"User-Agent": UA}, timeout=20)
        if r.status_code != 200:
            return []
        pages = ((r.json().get("query") or {}).get("pages") or {}).values()
    except Exception as exc:
        print(f"Wikimedia fotoğraf araması uyarısı ({query}): {exc}")
        return []
    kws = [_ascii(k) for k in keywords if k]
    ctx = [_ascii(k) for k in (context or []) if k]
    out = []
    for p in pages:
        title = p.get("title") or ""
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
        if not lic or not _WIKI_OK_RE.match(lic.strip()):
            continue
        if (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if int(ii.get("width") or 0) < 900 or int(ii.get("height") or 0) < 600:
            continue
        if _WIKI_BAD_TITLE_RE.search(title):
            continue
        if kws and not any(k in _ascii(title) for k in kws):
            continue
        if ctx and not any(k in _ascii(title) for k in ctx):
            continue
        out.append({
            "provider": "wikimedia", "id": str(p.get("pageid")), "download_url": ii.get("thumburl") or ii.get("url"),
            "alt_url": ii.get("url") if int(ii.get("size") or 0) <= 15_000_000 else "",
            "page_url": ii.get("descriptionurl") or "", "author": _strip_html((meta.get("Artist") or {}).get("value", ""))[:60],
            "license": lic, "license_url": _strip_html((meta.get("LicenseUrl") or {}).get("value", "")),
            "width": int(ii.get("width") or 0), "height": int(ii.get("height") or 0), "stock": False,
        })
    out.sort(key=lambda c: -min(c["width"] * c["height"], 6_000_000))
    return out


def search_pexels_photos(query: str) -> list[dict]:
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        return []
    try:
        r = requests.get("https://api.pexels.com/v1/search", params={"query": query, "per_page": 15, "orientation": "portrait"},
                         headers={"Authorization": key}, timeout=15)
        if r.status_code != 200:
            return []
        return [{
            "provider": "pexels", "id": str(p.get("id")), "download_url": (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("large"),
            "page_url": p.get("url", ""), "author": (p.get("photographer") or "")[:60], "license": "Pexels License",
            "license_url": "https://www.pexels.com/license/", "width": p.get("width", 0), "height": p.get("height", 0), "stock": True,
        } for p in r.json().get("photos", []) if (p.get("src") or {}).get("large") and not _STOCK_BAD_RE.search(p.get("alt") or "")]
    except Exception as exc:
        print(f"Pexels fotoğraf araması uyarısı ({query}): {exc}")
        return []


def search_pixabay_photos(query: str) -> list[dict]:
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        return []
    try:
        r = requests.get("https://pixabay.com/api/", params={"key": key, "q": query, "image_type": "photo", "safesearch": "true",
                                                             "per_page": 20, "min_width": 1080}, timeout=15)
        if r.status_code != 200:
            return []
        return [{
            "provider": "pixabay", "id": str(h.get("id")), "download_url": h.get("largeImageURL"),
            "page_url": h.get("pageURL", ""), "author": (h.get("user") or "")[:60], "license": "Pixabay Content License",
            "license_url": "https://pixabay.com/service/license-summary/", "width": h.get("imageWidth", 0),
            "height": h.get("imageHeight", 0), "stock": True,
        } for h in r.json().get("hits", []) if h.get("largeImageURL") and not _STOCK_BAD_RE.search(h.get("tags") or "")]
    except Exception as exc:
        print(f"Pixabay fotoğraf araması uyarısı ({query}): {exc}")
        return []


def _download_image(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
        if r.status_code != 200 or len(r.content) > 20_000_000:
            print(f"Fotoğraf indirilemedi (HTTP {r.status_code}): {url[:90]}")
            return None
        img = Image.open(io.BytesIO(r.content))
        img.load()
        img = img.convert("RGB")
        if img.width < 800 or img.height < 450:
            return None
        return img
    except Exception as exc:
        print(f"Fotoğraf indirilemedi: {exc}")
        return None


def find_photo(event: dict, used_keys: set | None = None) -> tuple[Image.Image | None, dict | None]:
    """Olay için telifsiz fotoğraf: Commons (olaya özel) → stok (spora göre) → yok."""
    used_keys = used_keys or set()
    cands: list[dict] = []
    for q in event.get("wiki", [])[:3]:
        cands += search_wikimedia_photos(q, event.get("kw", []), context=event.get("kw_ctx"))
        if len(cands) >= 3:
            break
    for q in STOCK_QUERIES.get(event.get("sport", ""), ["stadium"]):
        cands += search_pexels_photos(q) + search_pixabay_photos(q) + search_unsplash_photos(q)
    seen = set()
    for c in cands:
        key = f"{c['provider']}:{c['id']}"
        if key in seen or key in used_keys or not c.get("download_url"):
            continue
        seen.add(key)
        img = _download_image(c["download_url"])
        if img is None and c.get("alt_url") and c["alt_url"] != c["download_url"]:
            img = _download_image(c["alt_url"])
        if img is not None:
            if c.get("provider") == "unsplash":
                import video_reels
                video_reels.unsplash_track_download(c)  # Unsplash API kuralı: kullanılan fotoğraf bildirilir
            return img, c
    return None, None


def search_unsplash_photos(query: str) -> list[dict]:
    """Unsplash (UNSPLASH_ACCESS_KEY varsa) dikey yüksek çözünürlüklü stok fotoğraf."""
    try:
        import video_reels
        return [c for c in video_reels.search_unsplash_photos(query, orientation="portrait")
                if not _STOCK_BAD_RE.search(c.get("tags") or "")]
    except Exception as exc:
        print(f"Unsplash fotoğraf araması uyarısı ({query}): {exc}")
        return []


def credit_text(rec: dict | None) -> str:
    if not rec:
        return ""
    who = (rec.get("author") or "").strip()
    if rec.get("provider") == "wikimedia":
        return f"Fotoğraf: {who + ' / ' if who else ''}Wikimedia Commons ({rec.get('license', '')})"
    if rec.get("provider") == "unsplash":
        # Story'de açıklama yok; Unsplash API kuralı fotoğrafçı atfını görüntülendiği yerde ister
        return f"Foto: {who + ' / ' if who else ''}Unsplash"
    # Pexels/Pixabay lisansı atıf istemez: kaynak adı görsele yazılmaz
    return ""


# ---------------------------------------------------------------- çizim
def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = (text or "").split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            if draw.textlength(w, font=font) > max_w:
                return []  # tek kelime sığmıyor
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_block(draw, text: str, sizes: tuple, bold: bool, max_w: int, max_lines: int):
    for s in sizes:
        f = _font(s, bold)
        lines = _wrap(draw, text, f, max_w)
        if lines and len(lines) <= max_lines:
            return f, lines, int(s * 1.28)
    return None, [], 0


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    sc = max(w / img.width, h / img.height)
    im = img.resize((max(w, int(img.width * sc + 0.5)), max(h, int(img.height * sc + 0.5))), Image.LANCZOS)
    x = (im.width - w) // 2
    y = max(0, min(im.height - h, int((im.height - h) * 0.35)))  # yüzler genelde üst yarıda
    return im.crop((x, y, x + w, y + h))


def _backdrop(accent: tuple) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for y in range(0, H, 4):
        t = y / H
        d.rectangle([(0, y), (W, y + 4)], fill=tuple(int(BG[i] * (1 - t * 0.4) + (4, 7, 14)[i] * t * 0.4) for i in range(3)))
    glow = Image.new("L", (W // 4, H // 4), 0)
    ImageDraw.Draw(glow).ellipse([(-60, -80), (W // 4 + 60, 260)], fill=70)
    glow = glow.filter(ImageFilter.GaussianBlur(40)).resize((W, H))
    img.paste(Image.new("RGB", (W, H), accent), (0, 0), glow)
    return img


def render_story(event: dict, kind: str, out_path: Path, photo: Image.Image | None = None, credit: str = "",
                 index: int = 1, total: int = 1, accent: tuple = GOLD) -> Path:
    canvas = _backdrop(accent)
    margin = 64
    max_w = W - 2 * margin
    probe = ImageDraw.Draw(canvas)

    # --- metin bloklarını önce ölç (fotoğraf yüksekliği içeriğe göre ayarlanır)
    title_f, title_l, title_lh = _fit_block(probe, event["title"], (60, 56, 52, 48, 44), True, max_w, 3)
    det_f, det_l, det_lh = _fit_block(probe, event["detail"], (36, 34, 32, 30, 28), False, max_w, 6)
    if not title_l or not det_l:
        raise ValueError(f"Metin karta sığmıyor: {event['id']}")
    score = (event.get("score") or "").strip()
    score_f = None
    if score:
        stxt = tr_upper(score)
        for s in (48, 44, 40, 36, 32):
            f = _font(s, True)
            if probe.textlength(stxt, font=f) <= max_w - 60:
                score_f = f
                break
        if score_f is None:
            raise ValueError(f"Skor satırı sığmıyor: {event['id']}")
    note = (event.get("score_note") or "").strip()
    score_h = (score_f.size + 48 + (40 if note else 0)) if score else 0

    year_h = 150
    tag_h = 52
    content_h = year_h + 26 + tag_h + 30 + len(title_l) * title_lh + 30 + (score_h + 30 if score else 0) + len(det_l) * det_lh
    footer_top = 1708
    # İçerik alta yaslanır (boşluk kalmaz); fotoğraf kalan alanı doldurur
    content_top = footer_top - 60 - content_h
    if content_top < 600:
        raise ValueError(f"Kart içeriği çok uzun: {event['id']}")
    photo_h = min(1150, content_top + 40)

    # --- fotoğraf alanı
    if photo is not None:
        ph = _cover(photo, W, photo_h)
        canvas.paste(ph, (0, 0))
    else:
        # Fotoğraf bulunamadı: dev yıl filigranı + spor adı (yine boş görünmez)
        wd = ImageDraw.Draw(canvas)
        wd.text((W // 2, photo_h // 2 + 40), str(event["year"]), font=_font(330, True), fill=(*[int(c * 0.22) for c in accent],), anchor="mm")
    # Fotoğrafın alt yarısı zemine erir; üst kısım rozet için hafif kararır
    shade = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shade)
    fade_start = int(photo_h * 0.45)
    for y in range(fade_start, photo_h):
        sd.line([(0, y), (W, y)], fill=int(255 * ((y - fade_start) / (photo_h - fade_start)) ** 1.4))
    sd.rectangle([(0, photo_h), (W, H)], fill=255)
    canvas = Image.composite(_backdrop(accent), canvas, shade)
    top_mask = Image.new("L", (W, H), 0)
    tm = ImageDraw.Draw(top_mask)
    for y in range(0, 280):
        tm.line([(0, y), (W, y)], fill=int(170 * (1 - y / 280)))
    canvas = Image.composite(Image.new("RGB", (W, H), (5, 8, 16)), canvas, top_mask)
    d = ImageDraw.Draw(canvas, "RGBA")

    d.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))

    # --- üst rozet + sayaç
    badge = KIND_BADGE.get(kind, "SPOR ARŞİVİ")
    bf = _font(30, True)
    bw = int(d.textlength(badge, font=bf)) + 56
    d.rounded_rectangle([(margin, 96), (margin + bw, 156)], radius=30, fill=(*accent, 255))
    d.text((margin + bw // 2, 126), badge, font=bf, fill=text_on(accent), anchor="mm")
    if total > 1:
        ct = f"{index}/{total}"
        cf = _font(28, True)
        cw = int(d.textlength(ct, font=cf)) + 40
        d.rounded_rectangle([(W - margin - cw, 98), (W - margin, 154)], radius=28, fill=(10, 15, 28, 190), outline=(255, 255, 255, 90), width=2)
        d.text((W - margin - cw // 2, 126), ct, font=cf, fill=WHITE, anchor="mm")

    # --- fotoğraf atfı (alt kenar, yalnız şart olan kaynaklarda: Wikimedia CC BY, Unsplash)
    if photo is not None and credit:
        crf = _font(19, False)
        c = credit
        while c and d.textlength(c, font=crf) > max_w:
            c = c[:-2].rstrip() + "…"
        d.text((W - margin, photo_h - 131), c, font=crf, fill=(203, 213, 225), anchor="rm")

    # --- içerik
    y = content_top
    yf = _font(150, True)
    d.text((margin - 6, y), str(event["year"]), font=yf, fill=(*readable_on_dark(accent), 255))
    yw = int(d.textlength(str(event["year"]), font=yf))
    side_x = margin + yw + 34
    d.text((side_x, y + 38), tr_upper(date_label(event).rsplit(" ", 1)[0]), font=_font(40, True), fill=WHITE)
    place = event.get("place", "")
    if place:
        d.text((side_x, y + 92), f"{place}  •  {SPORT_LABEL.get(event.get('sport', ''), 'SPOR')}", font=_font(30, False), fill=MUTED)
    y += year_h + 26

    tf2 = _font(26, True)
    tag = tr_upper(event["tag"])
    tw = int(d.textlength(tag, font=tf2)) + 40
    tw = min(tw, max_w)
    in_title, in_score = takim_logo.teams_in(event["title"]), takim_logo.teams_in(event.get("score") or "")
    logos = [lg for lg in (takim_logo.get(n, sp) for n, sp in (in_score if len(in_score) > len(in_title) else in_title)) if lg is not None]
    if logos and tw + len(logos) * 100 < max_w:
        takim_logo.paste_row(canvas, logos, W - margin, y + tag_h // 2 - 6, 88)
        d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle([(margin, y), (margin + tw, y + tag_h)], radius=12, fill=(*accent, 40), outline=(*accent, 200), width=2)
    d.text((margin + 20, y + tag_h // 2), tag, font=tf2, fill=(*readable_on_dark(accent), 255), anchor="lm")
    y += tag_h + 30

    for ln in title_l:
        d.text((margin, y), ln, font=title_f, fill=WHITE)
        y += title_lh
    y += 30

    if score:
        box_h = score_h
        d.rounded_rectangle([(margin, y), (W - margin, y + box_h)], radius=22, fill=(17, 26, 46, 235), outline=(255, 255, 255, 40), width=2)
        d.rounded_rectangle([(margin, y), (margin + 10, y + box_h)], radius=5, fill=(*accent, 255))
        d.text((W // 2, y + 24 + score_f.size // 2), tr_upper(score), font=score_f, fill=WHITE, anchor="mm")
        if note:
            d.text((W // 2, y + 24 + score_f.size + 26), tr_upper(note), font=_font(26, True), fill=(*readable_on_dark(accent), 255), anchor="mm")
        y += box_h + 30

    for ln in det_l:
        d.text((margin, y), ln, font=det_f, fill=SOFT)
        y += det_lh

    # --- alt imza
    q = "Bu anı hatırlıyor musun?" if event.get("tag") != "ANMA" else "Saygıyla anıyoruz."
    d.text((margin, footer_top - 6), q, font=_font(30, True), fill=(*readable_on_dark(accent), 255), anchor="ls")
    d.line([(margin, footer_top + 14), (W - margin, footer_top + 14)], fill=(255, 255, 255, 50), width=1)
    fy = footer_top + 40
    d.rounded_rectangle([(margin, fy), (margin + 56, fy + 56)], radius=12, fill=(*accent, 255))
    d.text((margin + 28, fy + 28), "MÖ", font=_font(24, True), fill=text_on(accent), anchor="mm")
    d.text((margin + 74, fy + 28), HANDLE, font=_font(28, True), fill=WHITE, anchor="lm")
    d.text((W - margin, fy + 28), "MANŞET ÖTESİ SPOR", font=_font(22, True), fill=MUTED, anchor="rm")

    canvas.convert("RGB").save(out_path, format="JPEG", **kalite.JPEG)
    return out_path


def build_next_story(data: dict, now_tr: datetime, out_path: Path, accent: tuple = GOLD) -> dict | None:
    """Sıradaki olayı fotoğrafıyla çizer. Dönüş: {'event','kind','index','total','record'} ya da None."""
    nxt = next_item(data, now_tr)
    if not nxt:
        return None
    event, kind, idx, total = nxt
    used_keys = set(data.get("video_clips_used", []))
    photo, rec = find_photo(event, used_keys)
    if photo is None:
        print(f"Tarihte bugün: '{event['id']}' için telifsiz fotoğraf bulunamadı, çizilmiş zemin kullanılıyor.")
    render_story(event, kind, out_path, photo=photo, credit=credit_text(rec), index=idx, total=total, accent=accent)
    return {"event": event, "kind": kind, "index": idx, "total": total, "record": rec}
