# -*- coding: utf-8 -*-
"""Yayınlanan gönderilerin dökümü (günlük denetim; kullanıcı isteği 24.12.2026; iki repoda aynı dosya).

Instagram'dan son N saatin gönderilerini ve canlı Story'leri YALNIZ OKUR (Graph API'ye 2 istek), her biri için bir
kontak sayfası (carousel'in bütün sayfaları / videodan kareler) ve index.jsonl yazar. Yayın, silme, yorum yok.
Meta soğumasında ya da erişim kesintisinde hiç istek atmaz. Erişim anahtarı yazdırılmaz.

Kullanım: python araclar/gonderi_dokum.py ÇIKTI_DİZİNİ [--saat 30]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import bas_denetci as bd  # noqa: E402

CELL_W, CELL_H, COLS = 360, 640, 5


def sheet(pics: list) -> Image.Image:
    """Kareleri oranı bozmadan küçültüp tek görselde yan yana dizer (kırpma yok)."""
    rows = (len(pics) + COLS - 1) // COLS
    out = Image.new("RGB", (CELL_W * min(len(pics), COLS), CELL_H * rows), (128, 128, 128))
    for i, im in enumerate(pics):
        im = im.copy()
        im.thumbnail((CELL_W - 6, CELL_H - 6))
        out.paste(im, ((i % COLS) * CELL_W + 3, (i // COLS) * CELL_H + 3))
    return out


def dump(posts: list, out: Path, since: datetime, req=requests) -> list:
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    fresh = sorted((m for m in posts if bd.posted_at(m) >= since), key=bd.posted_at)
    for i, m in enumerate(fresh, 1):
        pics: list = []
        try:
            for child in ((m.get("children") or {}).get("data")) or [m]:
                pics += bd.media_images(child, req)[0]
        except Exception as exc:
            print(f"::warning::{m.get('id')} medyası indirilemedi ({type(exc).__name__})")
        name = f"{i:02d}_{bd.posted_at(m):%d%m_%H%M}_{m['tur']}.jpg" if pics else ""
        if pics:
            sheet(pics).save(out / name, quality=80)
        rows.append({"id": m.get("id"), "tur": m["tur"], "saat": f"{bd.posted_at(m):%d.%m %H:%M}", "dosya": name,
                     "adres": m.get("permalink", ""), "aciklama": m.get("caption") or ""})
    with (out / "index.jsonl").open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cikti")
    ap.add_argument("--saat", type=float, default=30)
    args = ap.parse_args()
    token, user_id = os.environ.get("IG_ACCESS_TOKEN", ""), os.environ.get("IG_USER_ID", "")
    if not token or not user_id:
        print("::error::IG_ACCESS_TOKEN / IG_USER_ID yok")
        return 1
    try:
        posted = json.loads((ROOT / "posted.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        posted = {}
    if bd.meta_paused(posted, time.time()):
        print("::warning::Meta soğuması ya da erişim kesintisi var; Instagram'a gidilmedi.")
        return 1
    posts = bd.fetch_posts(token, user_id, limit=50)
    rows = dump(posts, Path(args.cikti), datetime.now(bd.TR) - timedelta(hours=args.saat))
    print(f"Döküm: {len(rows)} gönderi, {sum(1 for r in rows if not r['dosya'])} tanesinin medyası okunamadı")
    return 0 if posts else 1


if __name__ == "__main__":
    raise SystemExit(main())
