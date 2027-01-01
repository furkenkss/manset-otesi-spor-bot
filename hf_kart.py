# -*- coding: utf-8 -*-
"""Haber kartının HyperFrames çizimi (iki repoda aynı dosya; furkan 27.12.2026: "bütün videoları hyperframe yap").

dikey_kart.py kartı çizerken katmanlarını (fotoğraf, gölge, rozet, başlık satırları, özet) buraya kaydeder; post_reels.py
o kartı videoya çevirirken katmanları hareketle getirir. Son kare kartın kendisidir: yazı yeniden dizilmez, kesilmez.
Sahne yoksa (kart sonradan yeniden yazıldıysa) ya da HyperFrames kurulamaz/çizemezse çağıran eski videoyu üretir.
Paketler yalnız GitHub Actions'ta kurulur; HeyGen hesabı/anahtarı yok, telemetri kapalı, alt sürece sır verilmez.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "assets" / "mac_sonu_hf"
CLI = APP / "node_modules" / ".bin" / "hyperframes"

_SCENES: dict = {}  # kart dosyasının özeti -> sahne


def _env() -> dict:
    keep = ("PATH", "HOME", "HYPERFRAMES_BROWSER_PATH")
    return {**{k: os.environ[k] for k in keep if k in os.environ}, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}


def _run(cmd: list, cwd: Path, timeout: int) -> None:
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=_env(), capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).name} {cmd[1]} başarısız: {(r.stderr or r.stdout)[-600:]}")


def _ensure() -> None:
    if CLI.exists():
        return
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("HyperFrames kurulu değil (assets/mac_sonu_hf içinde `npm ci`)")
    try:
        _run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], APP, 180)
        _run([CLI, "browser", "ensure"], APP, 180)
    except Exception:
        shutil.rmtree(APP / "node_modules", ignore_errors=True)
        raise


def _key(path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def register(card, scene: dict) -> None:
    """scene: photo (RGB ya da None), shade (RGBA), accent, late (y sınırı), layers [(RGBA, x, y)] geliş sırasıyla,
    intro (RGBA ya da yok): ilk 2 saniyede üstte duran büyük başlık."""
    _SCENES[_key(card)] = scene


def scene(card) -> dict | None:
    try:
        return _SCENES.get(_key(card))
    except OSError:
        return None


def film(template: str, data: dict, images: dict, out: Path, fps: int = 30, timeout: int = 420) -> None:
    """Şablonu görsellerle birlikte sessiz videoya çizer (images: dosya adı -> PIL). Hata olursa istisna verir."""
    _ensure()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name, image in images.items():
            image.save(work / name)
        html = (APP / template).read_text(encoding="utf-8")
        html = html.replace('data-duration="0"', f'data-duration="{data["duration"]}"')
        (work / "index.html").write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")
        shutil.copy(APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
        _run([CLI, "render", "--output", Path(out).resolve(), "--fps", fps, "--quality", "high"], work, timeout)


def scenes(out_path, base, pages: list, duration: float, color: tuple, audio_path=None) -> bool:
    """Pillow'da dizilmiş sahneler (yazı yeniden dizilmez). pages: {full: bitmiş kare, bg: parçasız zemin, start, len,
    bar: ilerleme çubuğunun dolacak dilimi [x, w] ya da None, rects: [(x0, y0, x1, y1, tür)]}. Tür: "big" ilk kareden
    görünür, "head" alttan gelir (ikisi de base'e göre zeminsiz kesilir), "row" kutu olarak sağdan gelir.
    False: çizilemedi (çağıran Pillow sahnesine döner)."""
    try:
        from PIL import ImageChops
        images, data = {}, {"duration": round(duration, 2), "color": "rgb(%d,%d,%d)" % color, "pages": []}
        for i, page in enumerate(pages):
            images[f"b{i}.png"] = page["bg"]
            layers = []
            for j, (x0, y0, x1, y1, kind) in enumerate(page["rects"]):
                box = (int(x0), int(y0), int(x1), int(y1))
                part = page["full"].crop(box)
                if kind != "row":  # yazı zeminsiz hareket eder, yoksa büyürken kutunun kenarı görünür
                    mask = ImageChops.difference(part, base.crop(box)).convert("L").point(lambda v: min(255, v * 6))
                    part = part.convert("RGBA")
                    part.putalpha(mask)
                images[f"l{i}_{j}.png"] = part
                layers.append([f"l{i}_{j}.png", box[0], box[1], kind])
            data["pages"].append({"bg": f"b{i}.png", "layers": layers, "bar": page["bar"],
                                  "start": round(page["start"], 3), "len": round(page["len"], 3)})
        out = Path(out_path)
        silent = out.with_name("sahne_sessiz.mp4") if audio_path else out
        film("sahne.html", data, images, silent, timeout=180 + int(duration * 6))
        if audio_path:
            _mux(silent, audio_path, out, duration)
        print(f"Sahne videosu HyperFrames ile çizildi ({len(pages)} sahne).")
        return True
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, eski sahne videosu kullanılıyor: {exc}")
        return False


def reel(card, music: Path, out_mp4: Path, duration: float, fps: int = 30) -> bool:
    """Kartın sahnesini çizip verilen müzikle birleştirir. False: sahne yok ya da çizilemedi."""
    sahne = scene(card)
    if not sahne:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        silent = Path(tmp) / "sessiz.mp4"
        if not render(sahne, silent, duration, fps):
            return False
        _mux(silent, music, out_mp4, duration)
    if sahne.get("theme") is not None:  # özel gün çerçevesi hareketli videonun tamamına
        import tema
        tema.video(out_mp4, sahne["theme"])
    return True


def pages(out_mp4: Path, music: Path, duration: float, sheets: list, fade: float, fps: int = 30) -> bool:
    """Kart sayfaları (liste, carousel, düz kart): sheets = [{bg: kare, rows: [(kare, x, y)], start, stag, zoom}].
    False: çizilemedi (çağıran ffmpeg yoluna döner)."""
    try:
        _ensure()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            data = {"duration": round(duration, 2), "fade": fade, "pages": []}
            for i, sheet in enumerate(sheets):
                sheet["bg"].save(work / f"s{i}.png")
                rows = []
                for j, (image, x, y) in enumerate(sheet["rows"]):
                    image.save(work / f"s{i}_{j}.png")
                    rows.append([f"s{i}_{j}.png", x, y])
                data["pages"].append({"bg": f"s{i}.png", "rows": rows, "start": round(sheet["start"], 3),
                                      "stag": sheet["stag"], "zoom": sheet["zoom"]})
            html = (APP / "sayfalar.html").read_text(encoding="utf-8")
            html = html.replace('data-duration="0"', f'data-duration="{data["duration"]}"')
            (work / "index.html").write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")
            shutil.copy(APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
            silent = work / "sessiz.mp4"
            _run([CLI, "render", "--output", silent, "--fps", fps, "--quality", "high"], work, 180 + int(duration * 6))
            _mux(silent, music, out_mp4, duration)
        print(f"Kart videosu HyperFrames ile çizildi ({len(sheets)} sayfa).")
        return True
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, eski kart videosu kullanılıyor: {exc}")
        return False


def _mux(silent: Path, music: Path, out_mp4: Path, duration: float) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(music), "-map", "0:v", "-map", "1:a",
                    "-t", f"{duration:.2f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                    str(out_mp4)], check=True, timeout=120, capture_output=True)


def bands(image, gap: int = 8) -> list:
    """Şeffaf yazı katmanını yatay dilimlere böler: [(RGBA, y)]. İ/Ü noktası gibi küçük boşluklar ayırmaz."""
    alpha = image.getchannel("A")
    rows = [y for y in range(image.height) if alpha.crop((0, y, image.width, y + 1)).getbbox()]
    out, start = [], None
    for y, nxt in zip(rows, rows[1:] + [None]):
        start = y if start is None else start
        if nxt is None or nxt - y > gap:
            out.append((image.crop((0, start, image.width, y + 1)), start))
            start = None
    return out


def moving(png: Path, duration: float, base=None, fps: int = 30) -> Path:
    """Video üstüne binen yazı katmanı (PNG) -> hareketli, saydam MOV; base: altında sabit duran gölge (RGBA).
    Çizilemezse png döner (çağıran sabit katmanla sürer)."""
    out_mov = Path(png).with_suffix(".mov")
    try:
        _ensure()
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with Image.open(png) as raw:
                layers = []
                for i, (band, y) in enumerate(bands(raw.convert("RGBA"))):
                    band.save(work / f"k{i}.png")
                    layers.append([f"k{i}.png", y])
            if base is not None:
                base.save(work / "zemin.png")
            intro = (scene(png) or {}).get("intro")
            if intro is not None:
                intro.save(work / "intro.png")
            data = {"duration": duration, "base": base is not None, "layers": layers, "intro": intro is not None}
            html = (APP / "katman.html").read_text(encoding="utf-8")
            html = html.replace('data-duration="0"', f'data-duration="{duration}"')
            (work / "index.html").write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")
            shutil.copy(APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
            _run([CLI, "render", "--output", out_mov.resolve(), "--format", "mov", "--fps", fps, "--quality", "high"],
                 work, 300)
        print("Video üstü yazılar HyperFrames ile hareketlendirildi.")
        return out_mov
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, sabit yazı katmanı kullanılıyor: {exc}")
        return Path(png)


def render(scene: dict, out_mp4: Path, duration: float, fps: int = 30) -> bool:
    """Sessiz videoyu çizer. False: çizilemedi (çağıran eski videoyu üretir)."""
    try:
        _ensure()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            layers = []
            for i, (image, x, y) in enumerate(scene["layers"]):
                image.save(work / f"k{i}.png")
                layers.append([f"k{i}.png", x, y])
            scene["shade"].save(work / "shade.png")
            if scene["photo"] is not None:
                scene["photo"].save(work / "photo.png")
            if scene.get("intro") is not None:
                scene["intro"].save(work / "intro.png")
            data = {"duration": duration, "photo": scene["photo"] is not None, "accent": list(scene["accent"]),
                    "late": scene["late"], "layers": layers, "intro": scene.get("intro") is not None}
            html = (APP / "kart.html").read_text(encoding="utf-8")
            html = html.replace('data-duration="0"', f'data-duration="{duration}"')
            (work / "index.html").write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")
            shutil.copy(APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
            _run([CLI, "render", "--output", Path(out_mp4).resolve(), "--fps", fps, "--quality", "high"], work, 300)
        print("Haber kartı videosu HyperFrames ile çizildi.")
        return True
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, eski kart videosu kullanılıyor: {exc}")
        return False
