"""TikTok özgünleştirme testleri: logosuz üretim, yorum zamanları, ses karışımı. Çalıştır: python3 tests/test_tiktok_ozgun.py"""
import base64, json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import shorts_oyun as o  # noqa: E402
import shorts_oyun_ek  # noqa: E402
import tiktok_ozgun as oz  # noqa: E402

NOW = datetime(2026, 12, 22, 23, 0, tzinfo=timezone(timedelta(hours=3)))


def test_logos_off():
    calls = []
    o.requests.get = lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(RuntimeError("ağ yok"))
    with o.logos_off():
        assert o.crest("Galatasaray", 100) is None and not calls  # logo indirilmeye çalışılmaz
        assert o.badge("Galatasaray", 98) is None
        assert shorts_oyun_ek.badge("Galatasaray", 98).size == (98, 98)  # baş harfli rozet
    assert not o._NO_LOGOS
    # pick_game kinds: logo bilmecesi istenmezse hiç seçilmez
    hist = []
    for _ in range(6):
        item = o.pick_game(hist, NOW, get=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ağ yok")), derbies=list(o.PAIRS),
                           kinds=("career", "sim", "race"))
        assert item and item["type"] != "logoquiz"
        hist.append(item["key"])


def test_narration():
    career = o.pick_career([])
    lines = oz.narration(career)
    hook, step, wait = 1.2, 2.0, 3.0
    reveal = hook + step * len(career["stops"]) + wait
    named = [t for t, text in lines if career["name"] in text]
    assert named and min(named) >= reveal  # cevap ekranda çıkmadan okunmaz
    assert all(career["name"] not in text for t, text in lines if t < reveal)
    sim = o.pick_sim([], NOW)
    s = o.good_match(sim["seed"])[0][-1][2]
    last = oz.narration(sim)[-1]
    assert last[0] >= o.SIM_SEC and f"{max(s)} {min(s)}" in last[1] and "simülasyon" in last[1]
    assert oz.narration({"type": "bilinmeyen"}) == []
    # aynı video için cümleler hep aynı
    assert oz.narration(career) == lines


def test_mix():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = tmp / "v.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=1080x1920:d=4:r=30", "-f", "lavfi",
                        "-i", "sine=frequency=200:duration=4", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", str(src)], check=True)
        voice = tmp / "s.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=500:duration=2", str(voice)], check=True)
        out = oz.mix(src, [(.2, "a"), (3.0, "b")], [voice, voice], tmp / "o.mp4")
        assert 5.4 < oz._duration(out) < 5.9  # son cümle bitene kadar son kare uzar
        out2 = oz.mix(src, [(.2, "a")], [voice], tmp / "o2.mp4")
        assert abs(oz._duration(out2) - 4) < .2
        # ses yoksa video olduğu gibi kopyalanır
        real, oz._voices = oz._voices, lambda texts, d: None
        try:
            assert oz.add_voice(src, o.pick_career([]), tmp / "k.mp4") is False
            assert (tmp / "k.mp4").read_bytes() == src.read_bytes()
        finally:
            oz._voices = real


def _tone(path, spec):
    """spec: [(süre, ses var mı)] -> wav"""
    parts = "".join(f"[{i}]" for i in range(len(spec)))
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for dur, on in spec:
        cmd += ["-f", "lavfi", "-i", (f"sine=frequency=400:duration={dur}" if on else f"anullsrc=r=44100:cl=mono:d={dur}")]
    cmd += ["-filter_complex", f"{parts}concat=n={len(spec)}:v=0:a=1", "-ar", "24000", "-ac", "1", str(path)]
    subprocess.run(cmd, check=True)
    return path


class R:
    def __init__(self, code, body):
        self.status_code, self._body = code, body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def test_split():
    with tempfile.TemporaryDirectory() as tmp:
        wav = _tone(Path(tmp) / "a.wav", [(1.5, 1), (.7, 0), (1.0, 1), (.5, 0), (2.0, 1), (.15, 0), (.8, 1)])
        parts = oz.split_speech(wav, 3, tmp)  # en uzun iki duraklamadan keser, kısa nefes payını bölmez
        assert parts and len(parts) == 3
        lens = [oz._duration(x) for x in parts]
        assert abs(lens[0] - 1.55) < .15 and abs(lens[1] - 1.1) < .15 and abs(lens[2] - 3.0) < .2, lens
        assert oz.split_speech(wav, 6, tmp) is None  # yeterli duraklama yok


def test_gemini_only():
    with tempfile.TemporaryDirectory() as tmp:
        audio = base64.b64encode(_tone(Path(tmp) / "s.wav", [(1.2, 1)]).read_bytes()).decode()
        ok = R(200, {"candidates": [{"content": {"parts": [{"inlineData": {"data": audio}}]}}]})
        minute = R(429, {"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier",
                                                               "quotaValue": "3"}]}, {"retryDelay": "20s"}]}})
        day = R(429, {"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                                                            "quotaValue": "15"}]}, {"retryDelay": "20s"}]}})
        os.environ["GEMINI_API_KEY"] = "K"
        sleeps = []
        queue = [minute, ok]
        assert oz._gemini_tts("a", Path(tmp) / "1.wav", post=lambda *a, **k: queue.pop(0), sleep=sleeps.append)
        assert sleeps == [22]  # dakikalık kotada bekleyip aynı modelle yeniden dener
        queue = [day, ok]
        sleeps.clear()
        assert oz._gemini_tts("a", Path(tmp) / "2.wav", post=lambda *a, **k: queue.pop(0), sleep=sleeps.append)
        assert not sleeps  # günlük kotada beklemez, sıradaki modele geçer
        queue = [day, day]
        assert not oz._gemini_tts("a", Path(tmp) / "3.wav", post=lambda *a, **k: queue.pop(0), sleep=sleeps.append)
        # Kota yoksa edge-tts'e düşmez: yorum yok
        real = oz._gemini_tts
        oz._gemini_tts = lambda text, out, **k: False
        try:
            assert oz._voices(["Bir.", "İki."], tmp) is None
        finally:
            oz._gemini_tts = real


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)
