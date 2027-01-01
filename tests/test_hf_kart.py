# -*- coding: utf-8 -*-
"""Haber kartının HyperFrames sahnesi: katmanlar kartı verir; çizilemezse eski video çıkar.
Çalıştır: python3 tests/test_hf_kart.py"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageChops

import dikey_kart
import hf_kart


def main():
    tmp = Path(tempfile.mkdtemp())
    Image.new("RGB", (1200, 900), (90, 120, 80)).save(tmp / "foto.jpg")
    dikey_kart.kanca_acik = lambda: True  # saat karşılaştırmasından bağımsız
    card = dikey_kart.draw_card(tmp / "kart.jpg", photo=tmp / "foto.jpg", badge="SON DAKİKA", badge_fill=(214, 31, 38),
                                badge_text=(255, 255, 255), label_color=(255, 107, 114), category="GÜNDEM",
                                title="Uzun bir haber başlığı iki üç satıra yayılır ve kesilmez", summary="Kısa özet.",
                                date_str="27 Aralık 2026", date_pill=lambda *a: None, note="Kaynak: AA")
    s = hf_kart.scene(card)
    assert s and s["photo"].size == (1080, 980)
    base = Image.new("RGB", (1080, 1920), dikey_kart.BG)
    base.paste(s["photo"], (0, 0))
    base.paste(s["shade"].convert("RGB"), (0, 0), s["shade"].getchannel("A"))
    for image, x, y in s["layers"]:
        base.paste(image.convert("RGB"), (x, y), image.getchannel("A"))
    diff = ImageChops.difference(base, Image.open(card).convert("RGB")).convert("L")
    assert sum(diff.histogram()[24:]) < 2000, "katmanlar kartı vermiyor (yalnız JPEG farkı olmalı)"
    assert any(y >= s["late"] for _, _, y in s["layers"]) and any(1000 <= y < s["late"] for _, _, y in s["layers"])
    print("OK  katmanlar birleşince kart çıkıyor")

    kanca = s["intro"]
    assert kanca.size == (1080, 1920) and kanca.getpixel((10, 300))[3] == 0 and kanca.getpixel((10, 1400))[3] == 255
    assert kanca.getchannel("R").point(lambda v: 255 if v > 200 else 0).crop((0, 800, 1080, 1560)).getbbox(), "büyük başlık yok"
    print("OK  ilk saniyelerde büyük başlık (kanca)")

    os.environ.pop("GITHUB_ACTIONS", None)
    hf_kart.CLI = tmp / "yok"
    assert hf_kart.render(s, tmp / "v.mp4", 10.0) is False
    print("OK  HyperFrames yoksa eski video")

    Image.new("RGB", (1080, 1920)).save(card)
    assert hf_kart.scene(card) is None
    print("OK  kart yeniden yazılınca sahne kullanılmıyor")


if __name__ == "__main__":
    main()
