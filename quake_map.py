"""Telifsiz deprem harita kartı.

Deprem haberlerinde yayıncı fotoğrafı yerine kendi çizdiğimiz harita kullanılır:
- Merkez üssü, büyüklük, derinlik ve saat resmi açık veriden okunur: önce AFAD (deprem.afad.gov.tr), olmazsa
  Kandilli (koeri.boun.edu.tr), yurt dışı büyük depremlerde USGS. Hepsi kamuya açık deprem kataloglarıdır.
- Harita Natural Earth (kamu malı) sınırlarından Pillow ile çizilir (geo/turkiye_harita.json). Dış harita karosu yok.
- Veri bulunamazsa haberdeki il adından yaklaşık konum kullanılır; o da yoksa harita üretilmez (normal fotoğraf akışı).

İki repoda (haber + spor) aynı dosyadır. Ağ hatalarında sessizce False döner, botu durdurmaz.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from category_desks import earthquake_magnitude, is_real_earthquake_event

TR_TZ = timezone(timedelta(hours=3))
GEO_FILE = Path(__file__).with_name("geo") / "turkiye_harita.json"
MAP_CACHE = Path("quake_map.png")
# Reels üst fotoğraf alanı 1080x980 (compose_framed_reel_bg); üs marka şeridinin altında ortada dursun
MAP_CACHE_REEL = Path("quake_map_reel.png")
MIN_MAP_MAGNITUDE = 4.0

AFAD_URL = "https://deprem.afad.gov.tr/apiv2/event/filter"
KANDILLI_URL = "http://www.koeri.boun.edu.tr/scripts/lst0.asp"
USGS_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
_UA = {"User-Agent": "Mozilla/5.0 (compatible; haber-karti/1.0)"}

# Renkler (koyu haber teması)
SEA = (9, 17, 32)
LAND = (30, 41, 59)
LAND_TR = (51, 65, 85)
BORDER = (100, 116, 139)
GRID = (255, 255, 255, 10)
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
RED = (239, 68, 68)


def _fold(s: str) -> str:
    """'Kahramanmaraş' → 'kahramanmaras' (il adı eşleştirmesi için)."""
    s = (s or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _font(size: int, bold: bool = False):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


_GEO_CACHE: dict | None = None


def load_geo() -> dict:
    global _GEO_CACHE
    if _GEO_CACHE is None:
        try:
            _GEO_CACHE = json.loads(GEO_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"Deprem haritası: harita verisi okunamadı ({exc})")
            _GEO_CACHE = {"countries": {}, "cities": []}
    return _GEO_CACHE


# ----------------------------------------------------------------------------
# Resmi kataloglardan olayı bul
# ----------------------------------------------------------------------------
def _f(v) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _best_match(events: list[dict], mag: float | None, place_hint: str) -> dict | None:
    """Büyüklüğü en yakın (±0.3) ve yer adı tutan en yeni olayı seçer."""
    hint = _fold(place_hint)
    scored = []
    for e in events:
        m = e.get("mag")
        if m is None or e.get("lat") is None or e.get("lon") is None:
            continue
        if mag is not None and abs(m - mag) > 0.31:
            continue
        place_ok = bool(e.get("place")) and any(
            tok and len(tok) >= 3 and tok in hint for tok in re.split(r"[^a-z]+", _fold(e.get("place", "")))
        )
        dm = abs(m - mag) if mag is not None else 0.0
        scored.append((0 if place_ok else 1, dm, -(e.get("ts") or 0), e))
    if not scored:
        return None
    scored.sort(key=lambda x: x[:3])
    return scored[0][3]


def fetch_afad(requests_mod, now_utc: datetime, hours: int = 6) -> list[dict]:
    start = (now_utc - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    end = (now_utc + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    r = requests_mod.get(AFAD_URL, params={"start": start, "end": end, "minmag": 3.5, "orderby": "timedesc"},
                         timeout=10, headers=_UA)
    if r.status_code != 200:
        return []
    out = []
    for e in r.json() or []:
        ts = None
        try:
            # AFAD tarihi UTC verir (ör. 2026-12-19T22:58:21)
            ts = datetime.fromisoformat(str(e.get("date", "")).replace("Z", "")).replace(tzinfo=timezone.utc).timestamp()
        except Exception:
            pass
        place = str(e.get("location") or "").strip() or " ".join(
            str(e.get(k) or "") for k in ("district", "province")).strip()
        out.append({"lat": _f(e.get("latitude")), "lon": _f(e.get("longitude")), "mag": _f(e.get("magnitude")),
                    "depth": _f(e.get("depth")), "place": place, "ts": ts, "src": "AFAD"})
    return out


_KANDILLI_RE = re.compile(
    r"^(\d{4}\.\d{2}\.\d{2})\s+(\d{2}:\d{2}:\d{2})\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(\d+\.?\d*)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+?)\s{2,}",
)


def fetch_kandilli(requests_mod) -> list[dict]:
    r = requests_mod.get(KANDILLI_URL, timeout=10, headers=_UA)
    if r.status_code != 200:
        return []
    try:
        text = r.content.decode("windows-1254", errors="replace")
    except Exception:
        text = r.text
    out = []
    for line in text.splitlines():
        m = _KANDILLI_RE.match(line.strip() + "  ")
        if not m:
            continue
        mags = [_f(x) for x in (m.group(6), m.group(7), m.group(8))]
        mags = [x for x in mags if x is not None]
        if not mags:
            continue
        try:
            ts = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y.%m.%d %H:%M:%S").replace(tzinfo=TR_TZ).timestamp()
        except ValueError:
            ts = None
        out.append({"lat": _f(m.group(3)), "lon": _f(m.group(4)), "depth": _f(m.group(5)), "mag": max(mags),
                    "place": m.group(9).strip(), "ts": ts, "src": "Kandilli"})
    return out


def fetch_usgs(requests_mod) -> list[dict]:
    r = requests_mod.get(USGS_URL, timeout=10, headers=_UA)
    if r.status_code != 200:
        return []
    out = []
    for f in (r.json() or {}).get("features", []):
        p, g = f.get("properties", {}), (f.get("geometry") or {}).get("coordinates") or [None, None, None]
        out.append({"lat": _f(g[1]), "lon": _f(g[0]), "depth": _f(g[2]), "mag": _f(p.get("mag")),
                    "place": str(p.get("place") or ""), "ts": (p.get("time") or 0) / 1000.0, "src": "USGS"})
    return out


def _province_fallback(text: str, mag: float | None) -> dict | None:
    """Katalog yoksa haberdeki il adından yaklaşık konum (yalnızca büyük şehir merkezleri bilinir)."""
    ft = _fold(text)
    best = None
    for name, lat, lon, rank, adm1 in load_geo().get("cities", []):
        for key in {_fold(adm1).replace("k. maras", "kahramanmaras"), _fold(name)}:
            if key and len(key) >= 3 and re.search(r"\b" + re.escape(key), ft):
                if best is None or (rank or 9) < (best[3] or 9):
                    best = (name, lat, lon, rank, adm1)
    if not best:
        return None
    return {"lat": best[1], "lon": best[2], "mag": mag, "depth": None, "place": best[4] or best[0],
            "ts": None, "src": "il merkezi", "approx": True}


def find_quake_event(text: str, requests_mod, now_utc: datetime | None = None) -> dict | None:
    """Haber metnindeki depremi resmi kataloglarda bulur. Bulamazsa il merkezine düşer."""
    now_utc = now_utc or datetime.now(timezone.utc)
    mag = earthquake_magnitude(text)
    for name, fn in (("AFAD", lambda: fetch_afad(requests_mod, now_utc)),
                     ("Kandilli", lambda: fetch_kandilli(requests_mod)),
                     ("USGS", lambda: fetch_usgs(requests_mod))):
        try:
            events = [e for e in fn() if not e.get("ts") or now_utc.timestamp() - e["ts"] <= 8 * 3600]
        except Exception as exc:
            print(f"Deprem haritası: {name} verisi alınamadı ({exc})")
            continue
        ev = _best_match(events, mag, text)
        if ev:
            print(f"Deprem haritası: {name} kaydı bulundu ({ev['mag']} • {ev['place']} • {ev['lat']},{ev['lon']})")
            return ev
    ev = _province_fallback(text, mag)
    if ev:
        print(f"Deprem haritası: katalogda yok, il merkezi kullanılıyor ({ev['place']})")
    return ev


# ----------------------------------------------------------------------------
# Çizim
# ----------------------------------------------------------------------------
def quake_fact_line(event: dict) -> str:
    """Karta/açıklamaya eklenecek tek satırlık resmi veri özeti."""
    parts = []
    place = re.sub(r"\s+", " ", str(event.get("place") or "")).strip()
    if place and not event.get("approx"):
        parts.append(f"Merkez üssü: {place}")
    if event.get("depth") is not None:
        parts.append(f"Derinlik: {event['depth']:.0f} km")
    if event.get("ts"):
        parts.append(f"Saat: {datetime.fromtimestamp(event['ts'], TR_TZ).strftime('%H:%M')}")
    return " • ".join(parts)


def render_quake_map(event: dict, out_path: Path, size: tuple = (1080, 1350), marker_y: float = 0.29) -> bool:
    """Kart düzenine uygun harita: merkez üssü yatayda ortada ve üst bölgede (Post/Story/Reels kırpmalarında
    görünür kalır), büyüklük yazısı üssün hemen sağında. Üstteki marka şeridi ve alttaki başlık alanı boş kalır."""
    W, H = size
    lat0, lon0 = float(event["lat"]), float(event["lon"])
    MX, MY = W / 2, H * marker_y
    span_lon = 9.0
    kx = W / span_lon
    ky = kx / math.cos(math.radians(lat0))  # eşdikdörtgen düzeltmesi: yerel olarak eşit ölçek

    def Q(lon, lat):
        return (MX + (lon - lon0) * kx, MY - (lat - lat0) * ky)

    img = Image.new("RGB", (W, H), SEA)
    d = ImageDraw.Draw(img, "RGBA")
    geo = load_geo()
    for code, rings in geo.get("countries", {}).items():
        fill = LAND_TR if code == "TUR" else LAND
        for ring in rings:
            pts = [Q(x, y) for x, y in ring]
            if len(pts) >= 3:
                d.polygon(pts, fill=fill, outline=BORDER)
    for lon in range(int(lon0 - 6), int(lon0 + 7)):
        x, _ = Q(lon, lat0)
        d.line([(x, 0), (x, H)], fill=GRID, width=1)
    for lat in range(int(lat0 - 8), int(lat0 + 8)):
        _, y = Q(lon0, lat)
        d.line([(0, y), (W, y)], fill=GRID, width=1)

    ex, ey = Q(lon0, lat0)
    mag = event.get("mag")
    big = f"{mag:.1f}" if isinstance(mag, (int, float)) else "DEPREM"
    f_big, f_lbl, f_city = _font(72, True), _font(28, True), _font(26, True)
    depth = event.get("depth")
    lbl = f"Derinlik {depth:.0f} km" if depth is not None else "büyüklük"
    # Etiket alanı (üssün sağı): Story yan kırpmasında da görünür kalacak genişlikte
    px, py = ex + 118, ey - 62
    pw, ph = max(d.textlength(big, font=f_big), d.textlength(lbl, font=f_lbl)) + 10, 124

    # Şehirler (rozet, halkalar ve alt metin bölgesine yazı düşmesin)
    shown = 0
    for name, lat, lon, rank, _adm1 in sorted(geo.get("cities", []), key=lambda c: (c[3] or 9)):
        if (rank or 9) > 7:
            continue
        x, y = Q(lon, lat)
        tw = d.textlength(name, font=f_city) + 24
        if not (30 < x < W - 30 - tw and 30 < y < H * 0.62) or math.hypot(x - ex, y - ey) < 125:
            continue
        if px - 20 < x + tw and x - 10 < px + pw + 20 and py - 24 < y < py + ph + 24:
            continue
        if marker_y > 0.4 and 0.22 * H < y < 0.36 * H:
            continue  # Reels kadrajı: marka şeridi/tarih bu bantta
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=WHITE)
        d.text((x + 12, y), name, font=f_city, fill=(226, 232, 240), anchor="lm", stroke_width=3, stroke_fill=SEA)
        shown += 1
        if shown >= 8:
            break

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([ex - 160, ey - 160, ex + 160, ey + 160], fill=(*RED, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(38))
    img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img, "RGBA")
    for r, a in ((105, 70), (70, 125), (40, 205)):
        d.ellipse([ex - r, ey - r, ex + r, ey + r], outline=(*RED, a), width=5)
    d.ellipse([ex - 15, ey - 15, ex + 15, ey + 15], fill=RED, outline=WHITE, width=4)

    d.text((px, py), big, font=f_big, fill=WHITE, stroke_width=5, stroke_fill=SEA)
    d.text((px + 2, py + 86), lbl, font=f_lbl, fill=(254, 202, 202), stroke_width=4, stroke_fill=SEA)

    out_path = Path(out_path)
    fmt = "JPEG" if out_path.suffix.lower() in (".jpg", ".jpeg") else "PNG"
    img.save(out_path, format=fmt, **({"quality": 94} if fmt == "JPEG" else {}))
    return True


def quake_map_for_article(article: dict, out_img: Path, requests_mod=None) -> bool:
    """Deprem haberiyse harita kartını out_img'ye yazar ve True döner. Aynı haber için bir kez üretilir."""
    text = f"{article.get('title', '')} {article.get('summary', '')}"
    if not is_real_earthquake_event(text):
        return False
    mag = earthquake_magnitude(text)
    if mag is None or mag < MIN_MAP_MAGNITUDE:
        return False
    cached = article.get("_quake_map")
    try:
        if cached and Path(cached).exists():
            if Path(cached).resolve() != Path(out_img).resolve():
                Image.open(cached).convert("RGB").save(out_img, quality=94) if str(out_img).lower().endswith((".jpg", ".jpeg")) else shutil.copyfile(cached, out_img)
            return True
        if requests_mod is None:
            import requests as requests_mod  # noqa: PLC0415
        ev = find_quake_event(text, requests_mod)
        if not ev:
            return False
        if not (18.0 <= float(ev["lon"]) <= 54.0 and 28.0 <= float(ev["lat"]) <= 48.0):
            print("Deprem haritası: olay harita bölgesi dışında (Türkiye ve çevresi), normal fotoğraf akışı.")
            return False
        if ev.get("mag") is None:
            ev["mag"] = mag
        render_quake_map(ev, MAP_CACHE)
        render_quake_map(ev, MAP_CACHE_REEL, size=(1080, 980), marker_y=0.52)
        article["_quake_map"] = str(MAP_CACHE)
        article["_quake_map_reel"] = str(MAP_CACHE_REEL)
        article["quake_event"] = {k: ev.get(k) for k in ("lat", "lon", "mag", "depth", "place", "src", "ts")}
        fact = quake_fact_line(ev)
        if fact and fact not in (article.get("summary") or ""):
            # Sıfır tık: merkez üssü/derinlik/saat kartta ve (henüz yazılmadıysa) açıklamada görünsün
            article["summary"] = f"{fact}. {article.get('summary', '')}".strip()
        if Path(out_img).resolve() != MAP_CACHE.resolve():
            Image.open(MAP_CACHE).convert("RGB").save(out_img, quality=94) if str(out_img).lower().endswith((".jpg", ".jpeg")) else shutil.copyfile(MAP_CACHE, out_img)
        print("Deprem haritası: telifsiz harita kartı fotoğraf yerine kullanılıyor.")
        return True
    except Exception as exc:
        print(f"Deprem haritası üretilemedi ({exc}); normal fotoğraf akışına dönülüyor.")
        return False


def use_reel_variant(article: dict, out_img: Path) -> bool:
    """Reels için üssü üst fotoğraf alanının ortasına alan harita sürümünü out_img'ye yazar."""
    path = article.get("_quake_map_reel")
    if not path or not Path(path).exists():
        return False
    try:
        im = Image.open(path).convert("RGB")
        if str(out_img).lower().endswith((".jpg", ".jpeg")):
            im.save(out_img, quality=94)
        else:
            im.save(out_img)
        return True
    except Exception as exc:
        print(f"Reels deprem haritası atlandı: {exc}")
        return False
