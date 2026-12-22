"""Ek oyun videoları testleri (ağ yok, armalar sahte). Çalıştır: python3 test_shorts_oyun_ek.py"""
import subprocess, sys, tempfile, time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import shorts_oyun as o  # noqa: E402
import shorts_oyun_ek as e  # noqa: E402

NOW = datetime(2026, 12, 22, 13, 7, tzinfo=timezone(timedelta(hours=3)))


def fake_crest(name, size):
    img = Image.new("RGBA", (size, size))
    ImageDraw.Draw(img).polygon([(0, 0), (size, 0), (size // 2, size)], fill=(*e._colors(name)[0], 255))
    return img


o.crest = fake_crest


def _series(kind, days):
    hist, got = [], []
    for day in range(days):
        item = e.PICKERS[kind](hist, NOW + timedelta(days=day))
        if item:
            assert item["key"].split(":")[:2] == [kind, f"{NOW + timedelta(days=day):%Y-%m-%d}"]
            hist.append(item["key"])
            got.append((day, item))
    return got


def test_tekrar():
    for kind, limit, ident in (("marble", e.MARBLE_DAYS, lambda i: i["group"]),
                               ("penalty", e.PENALTY_DAYS, lambda i: (i["home"], i["away"]))):
        got = _series(kind, 100)
        last = {}
        for day, item in got:
            assert day - last.get(ident(item), -999) >= limit
            last[ident(item)] = day
        assert len(last) == (len(e.GROUPS) if kind == "marble" else len(o.PAIRS))
    got = _series("logoquiz", 90)
    last = {}
    for day, item in got:
        assert len(set(item["teams"])) == 4
        for name in item["teams"]:
            assert day - last.get(name, -999) >= e.LOGO_DAYS
            assert name not in item["title"] + item["description"] + " ".join(item["hashtags"])
            last[name] = day
    assert len(got) >= 27  # 41 kulüp: 30 günde 10 video
    assert len(e.GROUPS) >= 5 and all(len(set(g[3])) == 8 for g in e.GROUPS)


def test_arma_yok():
    o.crest = lambda name, size: None
    try:
        e.pick_logoquiz([], NOW)
        raise AssertionError("RuntimeError beklenirdi")
    except RuntimeError:
        pass
    finally:
        o.crest = fake_crest
    o.crest = lambda name, size: None if name == "Galatasaray" else fake_crest(name, size)
    try:
        assert all("Galatasaray" not in e.pick_logoquiz([], NOW + timedelta(days=d))["teams"] for d in range(20))
    finally:
        o.crest = fake_crest


def test_marble_adil():
    win, lengths = Counter(), []
    for i in range(48):
        r = e.simulate_marbles(f"a{i}")
        assert r["done"], f"a{i}: yarış bitmedi (takılan top)"
        win[r["finish"][0]] += 1
        lengths.append(r["done"])
    assert len(win) >= 7 and max(win.values()) <= 14, win
    assert e.simulate_marbles("a1")["frames"] == e.simulate_marbles("a1")["frames"]
    assert e.build_track("a1")["circles"] != e.build_track("a2")["circles"]
    r = e.good_race("t")
    assert len(r["changes"]) >= 3 and r["stuck"] < 2


def test_penalti_adil():
    win = Counter()
    for i in range(600):
        shots, score = e.good_shootout(f"p{i}")
        assert score[0] != score[1] and 8 <= len(shots) <= 12
        assert score == [sum(s["result"] == "gol" for s in shots if s["team"] == k) for k in (0, 1)]
        assert 15 <= e._PH + len(shots) * e._SHOT + e._END <= 32
        win[score[1] > score[0]] += 1
    assert min(win.values()) > 250, win
    assert e.good_shootout("p1") == e.good_shootout("p1")


def test_cizim():
    """Kareler çizilir; yazılar güvenli alanda ve üst üste binmez; süre sınırda."""
    boxes, orig = [], o._text

    def spy(d, x, y, text, size, fill=o.WHITE, weight="Black", maxw=960, anchor="mm", **kw):
        s = size
        while s > 12 and o._font(s, weight).getlength(text) > maxw:
            s -= 2
        dy = e.VIEW_Y if d.im.size[1] == e.VIEW_H else 0
        x0, y0, x1, y1 = d.textbbox((x, y), text, font=o._font(s, weight), anchor=anchor)
        if d.im.size[1] in (e.VIEW_H, o.H) and not (d.im.size[1] == o.H and y > o.H):
            boxes.append((x0, y0 + dy, x1, y1 + dy, text))
        orig(d, x, y, text, size, fill, weight, maxw, anchor, **kw)

    o._text = spy
    try:
        items = [e.pick_marble([], NOW), e.pick_logoquiz([], NOW), e.pick_penalty([], NOW)]
        for item in items:
            for cta in (True, False):
                boxes.clear()
                frame, audio = e.SCENES[item["type"]]({**item, "comment_cta": cta})
                lo, hi = (18, 28) if item["type"] == "marble" else (15, 32)
                assert lo <= audio.dur <= hi, (item["type"], audio.dur)
                static = list(boxes)
                for k in range(int(audio.dur * 2) + 1):
                    boxes.clear()
                    img = frame(min(k / 2, audio.dur - .04))
                    assert img.size == (o.W, o.H) and img.mode == "RGB"
                    seen = static + boxes
                    for i, a in enumerate(seen):
                        assert a[0] >= 60 and a[2] <= 1020 and a[3] <= o.SAFE_BOTTOM, (item["type"], k / 2, a)
                        assert cta or "Yorum" not in a[4] and "yorum" not in a[4] and a[4] != item["cta"]
                        for b in seen[i + 1:]:
                            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]), (k / 2, a, b)
                if item["type"] != "logoquiz":
                    assert any(b[4] == e.NOTICE for b in static) and e.NOTICE in item["description"]
    finally:
        o._text = orig
    audio = o._Audio(1.0)
    audio.tone(0, 440)
    out = Path(tempfile.mkdtemp()) / "x.mp4"
    o._encode(frame, audio, out)
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout.split()
    assert streams == ["h264", "aac"]


if __name__ == "__main__":
    start = time.time()
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            t = time.time()
            fn()
            print("OK ", name, f"{time.time() - t:.1f}s")
    print(f"toplam {time.time() - start:.1f}s")
