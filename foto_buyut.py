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
import shutil
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from PIL import Image, ImageChops, ImageOps, ImageStat

import kalite

GOOD_W, GOOD_H = 1920, 1080   # bu ölçüdeki fotoğraf için daha büyüğü aranmaz
MAX_SIDE = 2880               # daha büyüğü küçültülür (6000x4000 ajans fotoğrafı işlemleri yavaşlatmasın)
MAX_TRIES = 5                 # fotoğraf başına en çok ek indirme
MAX_OTHERS = 2                # küçük fotoğrafta denenecek başka kaynak
MAX_BYTES = 20_000_000
MIN_DETAIL = 1.0              # bundan az yeni ayrıntı getiren "büyük" kopya, şişirilmiş kopyadır
_UA = {"User-Agent": "Mozilla/5.0"}
_IMG_URL_RE = re.compile(r"""https?:(?:\\?/){2}[^"'\s<>()]+?\.(?:jpe?g|png|webp)(?:\?[^"'\s<>()]*)?""", re.I)


_width = GOOD_W


def begin() -> None:
    """Yeni haber için fotoğraf aranıyor (kendi çizdiğimiz harita gibi indirilmeyen görsel "küçük" sayılmasın)."""
    global _width
    _width = GOOD_W


def small() -> bool:
    """Son indirilen fotoğraf (bizim büyütmemizden önce) 1080 pikselden dar mı?"""
    return _width < kalite.MIN_W


def used(width: int) -> None:
    """Büyük aslı elenip indirilen kopya kullanıldı: küçüklük onun ölçüsüne göre."""
    global _width
    _width = width


def prefer_large(out_img: Path, others, fetch) -> None:
    """out_img'deki fotoğraf küçükse aynı olayın başka kaynaktaki büyük fotoğrafıyla değiştirir; yoksa dokunmaz.
    others: aynı olayın diğer haberleri. fetch(haber, yol): fotoğrafı indirip denetleyen fonksiyon."""
    if not small():
        return
    tmp = out_img.with_name(out_img.stem + "_buyuk" + out_img.suffix)
    try:
        for b in list(others)[:MAX_OTHERS]:
            if fetch(b, tmp) and not small():
                shutil.move(str(tmp), str(out_img))
                print(f"Küçük fotoğraf yerine aynı olayın büyük fotoğrafı: {b.get('source', '')}")
                return
    except Exception as exc:
        print(f"Büyük fotoğraf için başka kaynak denenemedi: {type(exc).__name__}")
    finally:
        tmp.unlink(missing_ok=True)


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
        # 0x0 = yüklenen asıl dosya. Sabit ölçü (1920x1080) isteme: sunucu küçük fotoğrafı şişirip gönderiyor
        out.append(f"{base}{m.group(1)}100/0x0{m.group(2)}")
    m = re.match(r"/(?:mnc|mn)[a-z]*/\d+/\d+(/.+)", path)  # Yeni Şafak
    if m:
        out.append(f"{base}{m.group(1)}")
    m = re.match(r"/rcman/[^/]+(/.+)", path)  # Dünya, Ekonomim
    if m:
        out.append(f"{base}{m.group(1)}")
    if re.search(r"_cover\.\w+$", path):
        out.append(re.sub(r"_cover(\.\w+)$", r"\1", f"{base}{re.sub(r'^/rcman/[^/]+', '', path)}"))
    m = re.search(r"[-_]\d{2,4}x\d{2,4}(\.\w+)$", path)  # WordPress, Webrazzi
    if m:
        out.append(f"{base}{path[:m.start()]}{m.group(1)}")
    m = re.match(r"(.*/)\d{3,4}x\d{3,4}(_?)([^/]+)$", path)  # Euronews (en büyüğü 1920), DonanımHaber
    if m:
        out.append(f"{base}{m.group(1)}1920x1080_{m.group(3)}" if m.group(2) else f"{base}{m.group(1)}{m.group(3)}")
    if parts.query and re.search(r"(?:^|&)(?:w|h|width|height|quality|resize|fit|format|mode)=", parts.query):
        out.append(f"{base}{path}")
    return out


def _file_key(url: str) -> str:
    """Aynı fotoğrafın farklı ölçülerinde değişmeyen dosya adı (ölçü ekleri atılır)."""
    name = unquote(urlsplit(url).path).rsplit("/", 1)[-1].lower()
    name = re.sub(r"\.\w{2,5}$", "", name)
    return re.sub(r"^thumbs_[a-z]_[a-z]_|^\d{3,4}x\d{3,4}_?|[-_]\d{2,4}x\d{2,4}$|_(?:cover|big|large|small|thumb|\d{1,2}|\d{2,4}px?)$", "", name)


def _named_width(url: str) -> int:
    """Adreste yazan genişlik (yoksa 0)."""
    m = re.search(r"(?:[?&]w(?:idth)?=|(?<!\d))(\d{2,4})(?:x\d{2,4}(?!\d)|(?=&|$))", url)
    return int(m.group(1)) if m else 0


def larger_urls(url: str, page: str = "", min_w: int = 0) -> list:
    """Aynı fotoğrafın daha büyük olabilecek adresleri; ölçüsü adresinde yazan küçük kopyalar (< min_w) atılır."""
    out = [u for u in _rules(url) if u]
    key = _file_key(url)
    if page and len(key) >= 8:
        for raw in _IMG_URL_RE.findall(page):
            u = html.unescape(raw.replace("\\/", "/").replace("\\u0026", "&")).rstrip("\\")
            if _file_key(u) == key:
                rules = _rules(u)  # aslı biliniyorsa ölçülü kopya denenmez: küçük aslın şişirilmişi olabilir
                if rules or not 0 < _named_width(u) <= min_w:
                    out += rules or [u]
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
    for f in (0.5, 0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9, 1.0):
        x, y = round((big.width - cw) * f), round((big.height - ch) * f)
        if _similar(small, big.crop((x, y, x + cw, y + ch))) >= 0.93:
            return True
    return False


def _detail(im: Image.Image, base_w: int) -> float:
    """Görselin, `base_w` genişliğindeki kopyasında bulunmayan ayrıntısı. Sunucunun şişirdiği kopyada ~0."""
    g = im.convert("L")
    small = g.resize((base_w, max(1, round(g.height * base_w / g.width))), Image.Resampling.LANCZOS)
    return ImageStat.Stat(ImageChops.difference(g, small.resize(g.size, Image.Resampling.BICUBIC))).rms[0]


def _better(cur: Image.Image, cur_bytes: int, im: Image.Image, im_bytes: int) -> bool:
    if im.width >= cur.width * 1.05 and im.height >= cur.height:
        return _detail(im, cur.width) >= MIN_DETAIL
    # Ölçü yakın ama çok daha az sıkıştırılmış: asıl dosya (CNN Türk/Hürriyet 0x0, NTV Spor)
    return im.width >= cur.width * 0.95 and im.height >= cur.height * 0.9 and im_bytes >= cur_bytes * 1.8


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
    global _width
    try:
        first = cur = _open(content)
    except Exception:
        return content
    _width = first.width
    try:
        urls = larger_urls(url, page, first.width) + [x for u in others if u != url for x in (*_rules(u), u)]
        for u in list(dict.fromkeys(u for u in urls if u != url))[:MAX_TRIES]:
            if cur.width >= GOOD_W and cur.height >= GOOD_H:
                break
            try:
                r = requests_mod.get(u, timeout=12, headers=_UA)
                if r.status_code != 200 or not 20_000 < len(r.content) <= MAX_BYTES:
                    continue
                im = _open(r.content)
            except Exception:
                continue
            if same_photo(first, im) and _better(cur, len(content), im, len(r.content)):
                content, cur = r.content, im
        _width = cur.width
        if cur is not first:
            print(f"Fotoğrafın büyük hali bulundu: {first.width}x{first.height} -> {cur.width}x{cur.height}")
        return _shrink(content, cur)
    except Exception as exc:
        print(f"Büyük fotoğraf araması atlandı: {type(exc).__name__}")
        return content
