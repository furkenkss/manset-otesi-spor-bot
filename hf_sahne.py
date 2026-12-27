# -*- coding: utf-8 -*-
"""Fikstür ve quiz Reels'inin HyperFrames çizimi (furkan 27.12.2026: "diğerleri güzel").

İkisi de ilk karede tam ekran kancayla açılır, sayfa adı ve MÖ rozeti taşır. Kurulum, ortam ve geri dönüş mac_sonu_hf
ile ortaktır: çizilemezse eski Pillow sahnesi kullanılır. Şablonlar assets/mac_sonu_hf/ içindedir (aynı Node paketi).
Yazı ve veri uydurulmaz; kanca yalnız listedeki takım adlarından kurulur.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

import data_reels as dr
import kalite
import mac_sonu_hf as hf
import mac_sonu_video
import takim_logo
import tr_names

HOOK_SEC = 1.9
PER_PAGE, MAX_PAGES, PAGE_SEC = 6, 10, 5.0
_BIG = re.compile(r"\b(galatasaray|fenerbahçe|beşiktaş|trabzonspor|real madrid|barcelona|man\.? united|manchester united|"
                  r"man\.? city|manchester city|liverpool|arsenal|chelsea|tottenham|bayern|dortmund|psg|juventus|inter|milan|napoli)\b")


def _big(name: str) -> bool:
    return bool(_BIG.search(tr_names.tr_lower(name)))


def _render(template: str, data: dict, images: dict, out: Path, fps: int = 30) -> None:
    hf._ensure()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        html = (hf.APP / template).read_text(encoding="utf-8")
        html = html.replace('data-duration="0"', f'data-duration="{data["duration"]}"')
        html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
        (work / "index.html").write_text(html, encoding="utf-8")
        shutil.copy(hf.APP / "node_modules" / "gsap" / "dist" / "gsap.min.js", work)
        for font in hf.FONTS.glob("InterDisplay-*.otf"):
            shutil.copy(font, work)
        for name, image in images.items():
            image.save(work / name)
        hf._run([hf.CLI, "render", "--output", out.resolve(), "--fps", fps, "--quality", "high"], work, 420)


# ---------------------------------------------------------------- fikstür
def fixture_hook(rows: list, images: dict) -> dict:
    """Listedeki büyük takımlar (en çok 3) adıyla; yoksa genel soru."""
    teams = list(dict.fromkeys(t for r in rows for t in (r["home"], r["away"]) if _big(t)))[:3]
    if not teams:
        tv = any(r.get("tv") for r in rows)
        return {"logos": [], "line": "Günün maçları", "accent": "saat kaçta, hangi kanalda?" if tv else "saat kaçta?", "size": 96}
    logos = []
    for i, team in enumerate(teams):
        logo = takim_logo.get(team)
        if logo is not None:
            images[f"hook{i}.png"] = logo
            logos.append(f"hook{i}.png")
    line = teams[0] if len(teams) == 1 else ", ".join(teams[:-1]) + " ve " + teams[-1]
    return {"logos": logos, "line": line, "accent": "bugün sahada!", "size": 76}


def fixture_duration(n: int) -> float:
    """Sayfa başına PAGE_SEC; tek sayfa en az 15 sn. Çağıran müziği bu süreye göre hazırlar."""
    return max(15.0, round(HOOK_SEC + -(-n // PER_PAGE) * PAGE_SEC + 1.0, 1))


def _page_rows(rows: list, images: dict, offset: int, crest_fn, accent: tuple) -> list:
    """Bir sayfanın satır yerleşimi (ülke başlığı her sayfanın başında yeniden yazılır)."""
    heads = [r["group"] if r["group"] and (i == 0 or r["group"] != rows[i - 1]["group"]) else "" for i, r in enumerate(rows)]
    top, bottom, gap = 515, 1375, 14
    height = int(min(270, (bottom - top - 56 * sum(map(bool, heads))) / len(rows) - gap))
    out, y = [], top
    for i, (row, head) in enumerate(zip(rows, heads), start=0):
        y += 56 if head else 0
        big = height >= 200
        logos = [takim_logo.get(row["home"]), takim_logo.get(row["away"])]
        hc, ac = mac_sonu_video._colors(logos, None, None, accent)
        crests = crest_fn(row["home"], row["away"], 200) if crest_fn else None
        names = [None, None]
        for side, _crest in enumerate(crests or ()):
            logo = logos[side] or takim_logo.initials_logo((row["home"], row["away"])[side])
            images[f"m{offset + i}_{side}.png"] = logo
            names[side] = f"m{offset + i}_{side}.png"
        width = 300 if big else 340 - (18 + min(96, height - 16) + 12) - 4
        size = min(hf._size(t, width, 34 if big else min(32, int(height * .34)), 20, "ExtraBold")
                   for t in (row["home"], row["away"]))
        out.append({**row, "group": head, "y": y, "h": height, "nameSize": size, "hl": names[0], "al": names[1],
                    "hc": list(hc), "ac": list(ac), "big": _big(row["home"]) or _big(row["away"])})
        y += height + gap
    return out


def fixture_data(rows, title, subtitle, date_str, source_note, brand, duration, crest_fn=None) -> tuple[dict, dict]:
    brand = dr._check_brand(brand)
    rows = [{k: " ".join(str(r.get(k) or "").split()) for k in ("time", "home", "away", "tv", "group")} for r in rows]
    if not rows or not all(r["home"] and r["away"] for r in rows):
        raise ValueError("Fikstür satırı eksik.")
    if len(rows) > PER_PAGE * MAX_PAGES:
        raise ValueError("Fikstür videosuna sığmayacak kadar çok maç.")
    images: dict = {}
    count = -(-len(rows) // PER_PAGE)
    size = -(-len(rows) // count)  # dengeli bölme: 7 maç 4+3, tek satırlık sayfa olmasın
    pages = [_page_rows(rows[i:i + size], images, i, crest_fn, brand["accent"]) for i in range(0, len(rows), size)]
    title = title or "GÜNÜN FİKSTÜRÜ"
    data = {"duration": duration, "hookSec": HOOK_SEC, "accent": list(brand["accent"]), "brand": brand["label"],
            "glow": "rgba(%d,%d,%d,.28)" % brand["accent"], "hook": fixture_hook(rows, images),
            "title": title, "titleSize": hf._size(title, 940, 88),
            "sub": " • ".join(x for x in (subtitle, date_str, source_note) if x),
            "pages": pages, "pageSec": round((duration - HOOK_SEC - 1.0) / len(pages), 3)}
    return data, images


def render_fixture(out_path, rows, title, subtitle, date_str, source_note, brand, duration=15.0, audio_path=None,
                   highlight=None, crest_fn=None):
    """data_reels.render_fixture_reel ile aynı parametreler (sessiz video). Çok maçta sayfa eklenir."""
    try:
        data, images = fixture_data(rows, title, subtitle, date_str, source_note, brand, float(duration), crest_fn)
        _render("fikstur.html", data, images, Path(out_path))
        print(f"Fikstür videosu HyperFrames ile çizildi ({len(data['pages'])} sayfa).")
        return Path(out_path)
    except Exception as exc:
        if len(rows) > 8:
            raise  # eski sahne 8 maçtan sonrasını keser: video yok, çağıran sayfalı karta döner
        print(f"::warning::HyperFrames çizemedi, eski fikstür sahnesi kullanılıyor: {exc}")
        kwargs = {} if highlight is None else {"highlight": highlight}
        return dr.render_fixture_reel(out_path, rows, title, subtitle, date_str, source_note, brand,
                                      duration=duration, audio_path=audio_path, crest_fn=crest_fn, **kwargs)


# ---------------------------------------------------------------- quiz
def quiz(questions: list, audio, out_path, ask: float, show: float, end: float, logos_fn) -> None:
    """Quiz videosunu çizip verilen sesle birleştirir; olmazsa istisna verir (çağıran eski sahneye döner)."""
    images, items = {}, []
    for n, q in enumerate(questions):
        top, opts = logos_fn(q)
        images.update({f"t{n}_{k}.png": logo for k, logo in enumerate(top)})
        images.update({f"o{n}_{k}.png": logo for k, logo in enumerate(opts)})
        items.append({"question": q["question"], "options": q["options"], "ok": q["correct_index"], "fact": q["fact"],
                      "top": len(top), "logos": bool(opts)})
    data = {"duration": round(HOOK_SEC + len(items) * (ask + show) + end, 2), "hookSec": HOOK_SEC, "ask": ask, "show": show,
            "accent": [250, 204, 21], "glow": "#222b52", "brand": "MANŞET ÖTESİ SPOR",
            "hook": {"logos": [], "line": "3 spor sorusu", "accent": "3’te 3 yapabilir misin?", "size": 100}, "q": items}
    with tempfile.TemporaryDirectory() as tmp:
        silent, wav = Path(tmp) / "v.mp4", Path(tmp) / "a.wav"
        _render("quiz.html", data, images, silent)
        audio.save(wav)
        hf._run(["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", Path(out_path).resolve()], hf.ROOT, 120)
