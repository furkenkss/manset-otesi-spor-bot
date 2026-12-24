# -*- coding: utf-8 -*-
"""Gönderi dökümü: son N saatin gönderileri, carousel'in bütün sayfaları, soğumada istek yok."""
import io
import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "araclar"))
import bas_denetci as bd  # noqa: E402
import gonderi_dokum as gd  # noqa: E402

buf = io.BytesIO()
Image.new("RGB", (1080, 1350), (200, 30, 30)).save(buf, "JPEG")


class Req:
    def get(self, url, **kw):
        return type("R", (), {"content": buf.getvalue()})()


def ts(hours):
    return (datetime.now(bd.TR) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S%z")


kids = {"data": [{"media_type": "IMAGE", "media_url": f"u{i}"} for i in range(10)]}
posts = [{"id": "1", "tur": "Carousel", "timestamp": ts(2), "caption": "Açıklama", "children": kids},
         {"id": "2", "tur": "Post", "timestamp": ts(50), "media_type": "IMAGE", "media_url": "x"}]
with tempfile.TemporaryDirectory() as tmp:
    rows = gd.dump(posts, Path(tmp), datetime.now(bd.TR) - timedelta(hours=30), Req())
    assert [r["id"] for r in rows] == ["1"], rows
    im = Image.open(Path(tmp) / rows[0]["dosya"])
    assert im.size == (gd.CELL_W * gd.COLS, gd.CELL_H * 2), im.size  # 10 sayfanın hepsi
    assert json.loads((Path(tmp) / "index.jsonl").read_text(encoding="utf-8"))["aciklama"] == "Açıklama"
print("gönderi dökümü testleri geçti")
