# -*- coding: utf-8 -*-
"""Haber kaynaklarının fotoğraf ölçüleri: RSS/og:image kopyası, bulunan büyük hali ve denenen adresler. Yalnız okur."""
import ast, html, io, re, sys, collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import foto_buyut as fb  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"}


def size(u):
    try:
        r = requests.get(u, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        return f"{Image.open(io.BytesIO(r.content)).size} {len(r.content) // 1024}KB" if r.status_code == 200 else str(r.status_code)
    except Exception as e:
        return type(e).__name__


def one(job):
    src, feed = job
    out = []
    try:
        ents = feedparser.parse(requests.get(feed, timeout=15, headers=UA).content).entries[:3]
    except Exception as e:
        return [f"## {src}: {type(e).__name__}"]
    for e in ents:
        urls = [(i.get("url") or "") for k in ("media_content", "media_thumbnail") for i in (e.get(k) or [])[:1]]
        urls += [(i.get("href") or "") for i in (e.get("enclosures") or [])[:1]]
        page = ""
        try:
            page = requests.get(e.link, timeout=15, headers=UA).text
        except Exception:
            pass
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](.*?)["\']', page) or \
            re.search(r'<meta[^>]+content=["\'](.*?)["\'][^>]+property=["\']og:image["\']', page)
        if m:
            urls.append(html.unescape(m.group(1)))
        urls = [u for u in dict.fromkeys(urls) if u.startswith("http")]
        out.append(f"## {src} | {e.get('title', '')[:50]}")
        for u in urls[:2]:
            out.append(f"  ASIL {size(u)} {u[:200]}")
            for c in fb.larger_urls(u, page)[:fb.MAX_TRIES]:
                out.append(f"     -> {size(c)} {c[:200]}")
            try:
                c0 = requests.get(u, timeout=15, headers=fb._UA).content
                c1 = fb.best(c0, u, page, urls, requests)
                i0, i1 = fb._open(c0), fb._open(c1)
                out.append(f"  SONUC {src}: {i0.size} {len(c0) // 1024}KB => {i1.size} {len(c1) // 1024}KB" + (f" ayrinti {fb._detail(i1, i0.width):.1f}" if i1.width > i0.width else ""))
            except Exception as x:
                out.append(f"  SONUC {type(x).__name__}")
        big = collections.Counter(re.sub(r"\d{5,}", "N", x.replace("\\/", "/"))[:140] for x in fb._IMG_URL_RE.findall(page) if re.search(r"1920|2048|1600|/0x0/|original", x))
        out += [f"     sayfada: {k}" for k, _ in big.most_common(3)]
        for v in list(dict.fromkeys(re.findall(r'https?:(?:\\?/){2}[^"\'\s<>]+\.mp4', page)))[:3]:
            v = v.replace("\\/", "/")
            import subprocess
            p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,bit_rate", "-of", "csv=p=0", v], capture_output=True, text=True, timeout=30)
            out.append(f"  VIDEO {p.stdout.strip()} {v[:160]}")
    return out


if __name__ == "__main__":
    jobs = []
    for f in sys.argv[1:]:
        for n in ast.parse(Path(f).read_text(encoding="utf-8")).body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "RSS_SOURCES":
                jobs += [(s["source"], s["url"]) for s in ast.literal_eval(n.value) if s.get("tier") != 3]
    with ThreadPoolExecutor(12) as ex:
        for block in ex.map(one, jobs):
            print("\n".join(block), flush=True)
