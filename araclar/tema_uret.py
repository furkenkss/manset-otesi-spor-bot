"""Özel gün çerçevelerini HyperFrames ile üretir (assets/tema/sahne.html -> assets/tema/*.jpg, *.mp4).

Bot çalışırken çizmez: hazır dosyaları kullanır (tema.py). Yeni gün ya da yazı eklenince bir kez çalıştırılır:
    (cd assets/mac_sonu_hf && npm ci) && python araclar/tema_uret.py [ad ...]
Çıktı iki repoya da kopyalanır.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mac_sonu_hf as hf  # noqa: E402
import tema  # noqa: E402

LOOP = 6  # saniye; sahnedeki bütün hareketler bu sürede başa döner


def scene_data(theme: str, text: str) -> dict:
    return {"theme": theme, "text": text, "havai": text.startswith(("23 NİSAN", "19 MAYIS", "30 AĞUSTOS", "29 EKİM")),
            "balon": text.startswith("23 NİSAN"), "gray": theme == "anma"}


def render(theme: str, text: str) -> None:
    hf._ensure()
    out = tema.ASSETS
    name = tema.slug(text)
    page = (out / "sahne.html").read_text(encoding="utf-8")
    for suffix, height in (("", 1350), ("_dikey", 1920)):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            html = page.replace("__H__", str(height)).replace("__DUR__", str(LOOP))
            (work / "index.html").write_text(html.replace("__DATA__", json.dumps(scene_data(theme, text), ensure_ascii=False)),
                                             encoding="utf-8")
            shutil.copy(hf.APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
            shutil.copy(hf.FONTS / "InterDisplay-Black.otf", work)
            clip = work / "o.mp4"
            hf._run([hf.CLI, "render", "--output", clip, "--fps", 30, "--quality", "high"], work, 600)
            hf._run(["ffmpeg", "-y", "-v", "error", "-ss", "1.3", "-i", clip, "-frames:v", "1", "-q:v", "3",
                     "-pix_fmt", "yuvj444p", out / f"{name}{suffix}.jpg"], ROOT, 60)
            if suffix:  # ortası içerikle örtülür: düz renge boyanır, döngü dosyası küçük kalır
                x, y, cw, ch = tema.layout(1080, height)
                hf._run(["ffmpeg", "-y", "-v", "error", "-i", clip, "-vf",
                         f"drawbox=x={x}:y={y}:w={cw}:h={ch}:color=black:t=fill", "-an", "-c:v", "libx264", "-preset",
                         "slow", "-crf", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out / f"{name}.mp4"], ROOT, 300)
    print(f"{theme}: {text} hazır", flush=True)


if __name__ == "__main__":
    for theme_name, label in dict.fromkeys([*tema.FIXED.values(), *tema.RELIGIOUS.values()]):
        if len(sys.argv) < 2 or tema.slug(label) in sys.argv[1:] or theme_name in sys.argv[1:]:
            render(theme_name, label)
