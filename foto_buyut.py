# -*- coding: utf-8 -*-
"""Haber fotoğrafının büyük hali (iki repoda aynı dosya; furkan 23.12.2026: "görseller en az Full HD olsun").

RSS ve og:image çoğu zaman fotoğrafın 864x486 ya da 1200x675 küçültülmüş kopyasını verir; aslı aynı sunucuda durur.
`best` küçük fotoğrafın büyük adreslerini dener (adres kuralı + haber sayfasındaki aynı dosya adlı görseller) ve aynı
fotoğraf olduğunu görüntüden doğrular. Bulunamazsa ya da doğrulanamazsa elimizdeki kopya kullanılır: haber elenmez.
"""
from __future__ import annotations

import html
import io
import re
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from PIL import Image, ImageOps

GOOD_W, GOOD_H = 1920, 1080   # bu ölçüdeki fotoğraf için daha büyüğü aranmaz
MAX_SIDE = 2880               # daha büyüğü küçültülür (6000x4000 ajans fotoğrafı işlemleri yavaşlatmasın)
MAX_TRIES = 4                 # fotoğraf başına en çok ek indirme
MAX_BYTES = 20_000_000
_UA = {"User-Agent": "Mozilla/5.0"}
_IMG_URL_RE = re.compile(r"""https?:(?:\\?/){2}[^"'\s<>()]+?\.(?:jpe?g|png|webp)(?:\?[^"'\s<>()]*)?""", re.I)


def _rules(url: str) -> list:
    """Sunucusu bilinen adreslerin büyük hali."""
    parts = urlsplit(url)
    host, path = parts.netloc.lower(), parts.path
    base = f"{parts.scheme}://{parts.netloc}"
    out = []
    if host.endswith("aa.com.tr"):
        out.append(re.sub(r"/thumbs_[a-z]_[a-z]_", "/", url))
    if "tmgrup.com.tr" in host:  # Sabah, A Spor, Fotomaç: ?u= fotoğrafın aslı
        out += parse_qs(parts.query).get("u", [])
    m = re.match(r"(/i/[^/]+/)\d+/\d+x\d+(/.+)", path)  # CNN Türk, Hürriyet, Milliyet, Fanatik
    if m:
        out += [f"{base}{m.group(1)}100/0x0{m.group(2)}", f"{base}{m.group(1)}100/1920x1080{m.group(2)}"]
    m = re.match(r"/(?:mnc|mn)[a-z]*/\d+/\d+(/.+)", path)  # Yeni Şafak
    if m:
        out += [f"{base}/mncropresize/1920/1080{m.group(1)}", f"{base}{m.group(1)}"]
    m = re.match(r"/rcman/[^/]+(/.+)", path)  # Dünya, Ekonomim
    if m:
        out.append(f"{base}{m.group(1)}")
    if re.search(r"_cover\.\w+$", path):
        out.append(re.sub(r"_cover(\.\w+)$", r"\1", f"{base}{re.sub(r'^/rcman/[^/]+', '', path)}"))
    m = re.search(r"-\d{3,4}x\d{3,4}(\.\w+)$", path)  # WordPress
    if m:
        out.append(f"{base}{path[:m.start()]}{m.group(1)}")
    if parts.query and re.search(r"(?:^|&)(?:w|h|width|height|quality|resize|fit)=", parts.query):
        out.append(f"{base}{path}")
    return out


def _file_key(url: str) -> str:
    """Aynı fotoğrafın farklı ölçülerinde değişmeyen dosya adı (ölçü ekleri atılır)."""
    name = unquote(urlsplit(url).path).rsplit("/", 1)[-1].lower()
    name = re.sub(r"\.\w{2,5}$", "", name)
    return re.sub(r"^thumbs_[a-z]_[a-z]_|[-_]\d{2,4}x\d{2,4}$|_(?:cover|big|large|small|thumb|\d{1,2}|\d{2,4}px?)$", "", name)


def larger_urls(url: str, page: str = "") -> list:
    out = [u for u in _rules(url) if u]
    key = _file_key(url)
    if page and len(key) >= 8:
        for raw in _IMG_URL_RE.findall(page):
            u = html.unescape(raw.replace("\\/", "/"))
            if _file_key(u) == key:
                out.append(u)
                out += _rules(u)
    seen, uniq = {url}, []
    for u in out:
        u = urljoin(url, u)
        if u.startswith("http") and u not in seen:
            seen.add(u)
            uniq.append(u)
    return uniq


def _open(content: bytes) -> Image.Image:
    with Image.open(io.BytesIO(content)) as raw:
        return ImageOps.exif_transpose(raw).convert("RGB")


def _similar(a: Image.Image, b: Image.Image) -> float:
    """İki aynı oranlı görselin gri ton benzerliği (-1..1)."""
    pa, pb = (list(im.convert("L").resize((24, 24), Image.Resampling.BOX).getdata()) for im in (a, b))
    ma, mb = sum(pa) / len(pa), sum(pb) / len(pb)
    num = sum((x - ma) * (y - mb) for x, y in zip(pa, pb))
    den = (sum((x - ma) ** 2 for x in pa) * sum((y - mb) ** 2 for y in pb)) ** 0.5
    return num / den if den else 0.0


def same_photo(small: Image.Image, big: Image.Image) -> bool:
    """Büyük görsel, küçüğün kendisi ya da onun kırpılmamış hali mi?"""
    ratio = small.width / small.height
    cw, ch = min(big.width, round(big.height * ratio)), min(big.height, round(big.width / ratio))
    if cw * ch < 0.5 * big.width * big.height:
        return False
    for f in (0.5, 0.0, 0.25, 0.75, 1.0):
        x, y = round((big.width - cw) * f), round((big.height - ch) * f)
        if _similar(small, big.crop((x, y, x + cw, y + ch))) >= 0.93:
            return True
    return False


def _shrink(content: bytes, im: Image.Image) -> bytes:
    if max(im.size) <= MAX_SIDE:
        return content
    im = im.copy()
    im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=96, subsampling=0)
    return buf.getvalue()


def best(content: bytes, url: str, page: str = "", others=(), requests_mod=None) -> bytes:
    """`content` (url'den inen görsel) için aynı fotoğrafın en büyük halini döner; yoksa kendisini. Hata fırlatmaz.
    others: haberin diğer görsel adresleri (RSS/og:image); aynı fotoğrafın büyüğüyse kullanılır."""
    try:
        first = cur = _open(content)
    except Exception:
        return content
    try:
        urls = larger_urls(url, page) + [u for u in others if u != url]
        for u in list(dict.fromkeys(urls))[:MAX_TRIES]:
            if cur.width >= GOOD_W and cur.height >= GOOD_H:
                break
            try:
                r = requests_mod.get(u, timeout=12, headers=_UA)
                if r.status_code != 200 or not 20_000 < len(r.content) <= MAX_BYTES:
                    continue
                im = _open(r.content)
            except Exception:
                continue
            if im.width >= cur.width * 1.05 and im.height >= cur.height and same_photo(first, im):
                content, cur = r.content, im
        if cur is not first:
            print(f"Fotoğrafın büyük hali bulundu: {first.width}x{first.height} -> {cur.width}x{cur.height}")
        return _shrink(content, cur)
    except Exception as exc:
        print(f"Büyük fotoğraf araması atlandı: {type(exc).__name__}")
        return content
