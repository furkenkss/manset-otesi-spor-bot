# -*- coding: utf-8 -*-
"""Reels arka planı: bulanık ya da habere uymayan video kullanılmaz (24.12.2026 otoyol haberi)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gorsel_secimi  # noqa: E402

NEWS = {"title": "İstanbul-Tekirdağ arası 1 saatin altına düşüyor", "summary": "Kınalı-Malkara Otoyolu tamamlanıyor."}


def _video(path: Path, vf: str) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:d=3:r=10", "-vf", vf,
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def _gemini(answer):
    class R:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]}
    gorsel_secimi.generate_content = lambda payload, **kw: (R() if answer is not None else None, "m")


def test_video_denetimi():
    real = gorsel_secimi.generate_content
    try:
        with tempfile.TemporaryDirectory() as d:
            sharp = _video(Path(d) / "net.mp4", "null")
            blurry = _video(Path(d) / "bulanik.mp4", "gblur=sigma=25,eq=brightness=-0.25")
            _gemini({"videolar": [{"no": 1, "uygun": True}]})
            res = gorsel_secimi.check_videos([(blurry, 3.0), (sharp, 3.0)], NEWS)
            assert not res[0][0] and "bulanık" in res[0][1], res
            assert res[1][0], res
            _gemini({"videolar": [{"no": 1, "uygun": False, "neden": "ofis görüntüsü"}]})
            assert gorsel_secimi.check_videos([(sharp, 3.0)], NEWS) == [(False, "ofis görüntüsü")]
            _gemini(None)  # denetlenemeyen video kullanılmaz
            assert not gorsel_secimi.check_videos([(sharp, 3.0)], NEWS)[0][0]
    finally:
        gorsel_secimi.generate_content = real


def test_altina_altin_degil():
    import bot
    if hasattr(bot, "_ECON_STOCK_RE"):
        art = {"title": NEWS["title"], "summary": "", "category": "GÜNDEM"}
        assert bot.pick_pixabay_queries(art, strict=True) == []
        assert bot.pick_pixabay_queries(dict(art, title="Gram altın rekor kırdı"), strict=True)


if __name__ == "__main__":
    test_video_denetimi()
    test_altina_altin_degil()
    print("OK")
