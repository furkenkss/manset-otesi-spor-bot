"""Shorts denetçisi testleri (ağ yok, sahte Gemini). Çalıştır: python3 tests/test_shorts_denetim.py"""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import shorts_denetim as d  # noqa: E402
import shorts_generator as g  # noqa: E402

TMP = Path(tempfile.mkdtemp())
ITEM = {"type": "career", "name": "Didier Drogba", "key": "career:drogba"}
META = {"kind": "game", "title": "Le Mans, Guingamp, Marsilya... Bu futbolcu kim?", "description": "Cevap sonda. #Futbol", "key": "career:drogba"}


def clip(name, video="testsrc2=s=1080x1920:r=10", audio="sine=f=440", sec=9):
    out = TMP / name
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", video]
    cmd += ["-f", "lavfi", "-i", audio] if audio else []
    subprocess.run([*cmd, "-t", str(sec), "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def ask(answer, why=""):
    d._ask = lambda *a, **k: (answer, why)


def test_metin():
    assert d.check_text(META, ITEM) == []
    for change, word in (({"title": "Didier Drogba kim?"}, "cevap"), ({"title": "BeÅŸiktaÅŸ maçı ne olur"}, "bozuk"),
                         ({"description": "Kesin kazanır, banko kupon"}, "bahis"), ({"title": "Kısa"}, "uzunluğu"),
                         ({"title": "Şoke eden kariyer yolu"}, "tuzağı"), ({"key": ""}, "anahtarı")):
        assert any(word in x for x in d.check_text({**META, **change}, ITEM)), change
    assert any("daha önce" in x for x in d.check_text(META, ITEM, ["career:drogba"]))
    assert any("simülasyon" in x for x in d.check_text(META, {"type": "penalty"}))
    quiz = {"question": "Hangisi ofsayttır?", "options": ["Gol", "Kornerden gol", "Taç", "Aut"], "correct_index": 1}
    assert d.check_text({**META, "kind": "quiz", "description": "Hangisi ofsayttır?"}, quiz) == []


def test_video():
    good = clip("iyi.mp4")
    ask({"hatalar": []})
    res = d.audit(good, META, ITEM)
    assert res["ok"] and res["vision"] and d.approved(good, {"denetim": res})
    ask({"hatalar": [{"kare": 2, "sorun": "yazı kesik"}]})
    res = d.audit(good, META, ITEM)
    assert not res["ok"] and "yazı kesik" in res["issues"][0] and not d.approved(good, {"denetim": res})
    ask(None, "http_429")  # görüntü denetimi yapılamadı: kodla çizilen geçer, haber geçmez
    assert d.audit(good, META, ITEM)["ok"] and not d.audit(good, {**META, "kind": "news"}, {})["ok"]
    for path, word in ((clip("sessiz.mp4", audio="anullsrc"), "ses duyulmuyor"), (clip("yok.mp4", audio=None), "ses yok"),
                       (clip("bos.mp4", video="color=c=navy:s=1080x1920:r=10"), "boş kare"),
                       (clip("kisa.mp4", sec=3), "süre"), (clip("yatay.mp4", video="testsrc2=s=1920x1080:r=10"), "boyutu")):
        assert any(word in x for x in d.audit(path, META, ITEM)["issues"]), word
    assert not d.audit(TMP / "olmayan.mp4", META, ITEM)["ok"]
    good.write_bytes(good.read_bytes() + b"x")
    assert not d.approved(good, {"denetim": {"ok": True, "sha": "x"}}) and not d.approved(good, {})


def test_yeniden_uretim():
    """Reddedilen video silinir, başka içerikle yenisi yapılır; hiçbiri geçmezse tur durur."""
    made = []
    g.pick_content = lambda mode, hist, now: ("game", {"type": "x", "key": next(k for k in "abcdef" if k not in hist)})
    g.build_meta = lambda kind, item: {"kind": kind, "title": item["key"], "key": item["key"]}
    g.render = lambda kind, item, out: (made.append(item["key"]), Path(out).write_text(item["key"]))
    real, out = d.audit, str(TMP / "x.mp4")
    d.audit = lambda v, m, i, h: {"ok": i["key"] == "c", "issues": ["hata"], "sha": "s"}
    now = datetime.now(timezone(timedelta(hours=3)))
    assert g.make_checked("game", ["a"], now, out)[1]["key"] == "c" and made == ["b", "c"] and Path(out).exists()
    d.audit = lambda v, m, i, h: {"ok": False, "issues": ["hata"], "sha": ""}
    try:
        g.make_checked("game", [], now, out)
        raise AssertionError("hatalı video geçti")
    except RuntimeError as exc:
        assert "hata" in str(exc) and not Path(out).exists()
    d.audit = real


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)
