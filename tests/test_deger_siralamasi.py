"""En değerli takımlar Reels'i testleri (ağ yok). Çalıştır: python3 tests/test_deger_siralamasi.py"""
import copy, json, os, sys, tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import deger_siralamasi as ds  # noqa: E402

D = ds.load()
NOW = datetime(2026, 12, 23, 18, 0, tzinfo=bot.TR_TZ)


def test_values_and_caption():
    assert ds.value_parts(1490) == ("1,49", "milyar €") and ds.value_parts(842) == ("842", "milyon €")
    assert ds.value_parts(999.6) == ("1,00", "milyar €")
    assert ds.facts(D["takimlar"]) == ("Premier Lig: 11 takım", "1 milyar € üstü: 8 takım")
    cap = ds.caption(D)
    assert all(f"{i}. {t['ad']}: " in cap for i, t in enumerate(D["takimlar"], 1))
    assert "Veri: Transfermarkt" in cap and len(cap) < 2000
    final = bot.sanitize_and_validate_caption(bot.put_reel_follow_line(cap))
    assert "20. Juventus: 563 milyon €" in final and "Veri: Transfermarkt" in final, final


def test_bad_list_rejected():
    def swap(d): d["takimlar"][0], d["takimlar"][1] = d["takimlar"][1], d["takimlar"][0]
    def drop(d): d["takimlar"].pop()
    def dup(d): d["takimlar"][3]["ad"] = d["takimlar"][2]["ad"]
    def huge(d): d["takimlar"][0]["deger"] = 14900
    for change in (swap, drop, dup, huge):
        d = copy.deepcopy(D)
        change(d)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.json"
            p.write_text(json.dumps(d), encoding="utf-8")
            try:
                ds.load(p)
            except ValueError:
                continue
        raise AssertionError(change.__name__)


def test_frames():
    times, table, dur = ds.clock()
    assert len(times) == 20 and times == sorted(times) and dur < 40
    frame, audio = ds.scene(ds.value_spec(D), [Image.new("RGBA", (200, 200), (200, 30, 30, 255))] * 20)
    assert audio.dur == dur
    for t in (0, .5, 1.9, *times, table - .01, table + .1, dur):
        img = frame(t)
        assert img.size == (1080, 1920) and img.mode == "RGB"


def test_publish_once_and_only_marked_on_success():
    calls, ok = [], {"v": False}
    bot.save_posted = lambda d: None
    bot.write_step_summary = lambda *a, **k: None
    bot.video_reels.verify_reel = lambda *a: (True, "ok")
    bot._publish_video_special = lambda *a: calls.append(a) or ok["v"]
    real, ds.build = ds.build, lambda *a: "x"
    try:
        data = {}
        assert not bot.run_value_ranking(NOW, data) and not ds.posted(data, D["key"])
        ok["v"] = True
        assert bot.run_value_ranking(NOW, data) and ds.posted(data, D["key"])
        assert not bot.run_value_ranking(NOW, data) and len(calls) == 2
    finally:
        ds.build = real


def test_cooldown_stops_live_run():
    """Meta soğuması/erişim kesintisi elle başlatılan bu modu da durdurur (kapıdan önce çalışmaz)."""
    src = (ROOT / "bot.py").read_text(encoding="utf-8")
    main = src[src.index("\ndef main():"):]
    assert main.index("account_guard_gate(mode") < main.index('FORCE_MODE == "en_degerli"') < main.index("claim_run_slot(data")


def test_missing_logo_stops():
    real, ds.takim_logo.get = ds.takim_logo.get, lambda n: None
    try:
        ds.build(D, "/tmp/yok.mp4")
    except RuntimeError as exc:
        assert "Juventus" in str(exc)
    else:
        raise AssertionError("logosuz video üretildi")
    finally:
        ds.takim_logo.get = real


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
