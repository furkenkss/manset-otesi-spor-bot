# -*- coding: utf-8 -*-
"""Maç sonu videosunun HyperFrames çizimi (furkan 27.12.2026: "güzel olmuş kullanalım").

`render` mac_sonu_video.render ile aynı parametreleri alır. Sahne assets/mac_sonu_hf/template.html'dedir; veri ve yazı
boyları burada hazırlanır, hiçbiri uydurulmaz. HyperFrames (Node) kurulamaz ya da çizemezse eski Pillow sahnesi
(mac_sonu_video.render) kullanılır. Paketler yalnız maç videosu üretilirken, GitHub Actions'ta kurulur.
HeyGen hesabı/anahtarı yok, telemetri kapalı, alt sürece bot sırları verilmez.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import ImageFont

import data_reels as dr
import kalite
import mac_sonu_video as old
import takim_logo
import tr_names

ROOT = Path(__file__).resolve().parent
APP = ROOT / "assets" / "mac_sonu_hf"
CLI = APP / "node_modules" / ".bin" / "hyperframes"
FONTS = ROOT / "assets" / "fonts"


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


def _size(text: str, width: int, start: int, low: int = 18, weight: str = "Black") -> int:
    for size in range(start, low, -2):
        if ImageFont.truetype(str(FONTS / f"InterDisplay-{weight}.otf"), size).getlength(text) <= width:
            return size
    return low


def build_data(home, away, home_score, away_score, competition, goals, brand, home_color=None, away_color=None,
               date_str="", source_note="Veri: ESPN", duration=None, stats=None, logos=None, details=None,
               verdict="") -> dict:
    """Şablonun çizeceği veri. Kurallar mac_sonu_video.render ile aynıdır."""
    brand = dr._check_brand(brand)
    home, away = str(home).strip(), str(away).strip()
    hs, as_ = int(home_score), int(away_score)
    gl = sorted((dict(g) for g in goals or [] if g.get("side") in ("home", "away")), key=old._minute_key)
    if sum(g["side"] == "home" for g in gl) != hs or sum(g["side"] == "away" for g in gl) != as_:
        gl = []  # skoru tutmayan gol listesi gösterilmez
    stat_rows = old._stat_rows(stats)
    details = [] if stat_rows else [(k, str(v)) for k, v in details or [] if k != "Maç sonu"][:3]
    duration = float(duration or old.duration_for(gl, stats, details))
    hc, ac = old._colors(logos, home_color, away_color, brand["accent"])
    up = tr_names.tr_upper

    winner = 0 if hs > as_ else (1 if as_ > hs else -1)
    if winner < 0 and verdict.endswith("PENALTILARLA KAZANDI"):
        winner = 0 if verdict.startswith(up(home)) else 1
    conf = old.confetti_colors((home, away)[winner], logos[winner] if logos else None, (hc, ac)[winner]) \
        if winner >= 0 else []

    bases = [dr._parse_minute(str(g.get("minute", "")).split("+")[0]) for g in gl]
    span = 120 if any(m is not None and m > 90 for m in bases) else 90
    detail = "   •   ".join(f"{up(k)} {v}" for k, v in details) if gl else ""
    top = 1124 if detail else 1070
    track = 0 < len(gl) <= 5 and None not in bases
    row_h = min(78, (1478 - top - (100 if track else 8)) / max(1, len(gl)))

    tally, counts, rows = [0, 0], {}, []
    for g, minute in zip(gl, bases):
        side = 0 if g["side"] == "home" else 1
        tally[side] += 1
        player, tag = str(g.get("player", "") or "").strip(), str(g.get("tag", "") or "")
        counts[side, player] = nth = counts.get((side, player), 0) + 1
        name = (player or "Gol") + (" (P)" if "pen" in tag else "") + (" (KK)" if "k.k" in tag else "")
        sub, gold = "", False
        if "k.k" not in tag:
            if nth >= 3:
                sub, gold = "HAT-TRICK" if nth == 3 else f"{nth}. GOLÜ", True
            elif g.get("assist") and g["assist"] != player:
                sub = f"Asist: {g['assist']}"
        start = max(16, min(36, int(row_h * 0.5)))
        rows.append({"minute": str(g.get("minute", "")), "name": name, "sub": sub, "gold": gold, "side": side,
                     "score": list(tally), "pos": min(minute or 0, span) / span,
                     "size": _size(name + ("   " + sub if sub else ""), 540, start, 16, "ExtraBold")})

    stats_out = []
    for label, h, a in stat_rows:
        try:
            hn, an = float(h.strip("%").replace(",", ".")), float(a.strip("%").replace(",", "."))
        except ValueError:
            hn = an = 1.0
        stats_out.append([up(label), h, a, hn / ((hn + an) or 1.0)])

    comp = up(str(competition or ""))
    step = min(0.42, old.STAG_TOTAL / max(1, len(rows) - 1))
    return {
        "duration": duration, "comp": comp, "compSize": _size(comp, 800, 36),
        "meta": "  •  ".join(x for x in (str(date_str), brand["handle"], source_note) if x),
        "names": [[up(t), _size(up(t), 440, 46)] for t in (home, away)], "score": [hs, as_], "win": winner,
        "verdict": verdict, "verdictSize": _size(verdict, 900, 46),
        "detail": detail, "detailSize": _size(detail, 900, 28, 18, "Bold"),
        "marquee": [(up((home, away)[max(winner, 0)]) + "  •  ") * 4, (up(verdict or "MAÇ SONU") + "  •  ") * 4],
        "hc": list(hc), "ac": list(ac), "acc": list(brand["accent"]), "conf": [list(c) for c in conf],
        "goals": rows, "track": track, "span": span, "top": top, "t0": 0.7, "step": step,
        "stats": stats_out, "details": [[up(k), v] for k, v in details],
        # gol varsa istatistik sonda açılır; golsüz/golcüsüz maçta baştan durur
        "tStats": None if not (stats_out or (details and not rows)) else
        (round(duration - old.STATS_HOLD, 2) if rows else 0.3),
    }


def _render(out_path: Path, data: dict, logos, final_frame) -> None:
    _ensure()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        html = (APP / "template.html").read_text(encoding="utf-8")
        html = html.replace('data-duration="0"', f'data-duration="{data["duration"]}"')
        html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
        (work / "index.html").write_text(html, encoding="utf-8")
        shutil.copy(APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
        for font in FONTS.glob("InterDisplay-*.otf"):
            shutil.copy(font, work)
        for i, side in enumerate(("home", "away")):
            logo = logos[i] if logos and logos[i] is not None else takim_logo.initials_logo(data["names"][i][0])
            logo.save(work / f"{side}.png")
        _run([CLI, "render", "--output", out_path.resolve(), "--fps", old.FPS, "--quality", "high"], work, 420)
    if final_frame:
        _run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.1", "-i", out_path.resolve(), "-frames:v", "1",
              "-q:v", "2", "-pix_fmt", "yuvj444p", Path(final_frame).resolve()], ROOT, 60)


def render(out_path, *args, final_frame=None, **kwargs) -> Path:
    out = Path(out_path)
    try:
        data = build_data(*args, **kwargs)
        _render(out, data, kwargs.get("logos"), final_frame)
        print("Maç sonu videosu HyperFrames ile çizildi.")
        return out
    except Exception as exc:
        print(f"::warning::HyperFrames çizemedi, eski maç sonu sahnesi kullanılıyor: {exc}")
        return old.render(out_path, *args, final_frame=final_frame, **kwargs)
