"""Videoların sesi: Openverse CC0 müziği ve kanca efektleri (ağ çağrısı yok)."""
import math
import struct
import sys
import tempfile
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import video_reels as v


class R:
    status_code = 200
    content = b"x" * 40_000

    def __init__(self, results=()):
        self.results = list(results)

    def json(self):
        return {"results": self.results}


def track(i, **kw):
    return {"id": i, "license": "cc0", "duration": 30_000, "url": "https://cdn.freesound.org/previews/a.mp3",
            "title": "Rising trap loop", "tags": [{"name": "loop"}], "creator": "a", **kw}


def test_openverse_uygunsuz_parcalari_eler():
    bad = [track("ses", tags=[{"name": "voice"}]), track("korku", title="eerie acappella looped instrumental"), track("kisa", duration=3000), track("cc-by", license="by"),
           track("baska-site", url="https://example.com/a.mp3"), track("kullanildi")]
    with tempfile.TemporaryDirectory() as d, mock.patch.object(v, "probe_media", return_value={"audio": True}), \
            mock.patch.object(v.requests, "get", side_effect=[R(bad + [track("iyi")]), R()]):
        dest, rec = v._music_from_openverse(Path(d), "news", {"kullanildi"})
        assert rec["id"] == "iyi" and rec["provider"] == "openverse" and dest.exists()
        assert v.credit_line([rec]) == ""  # CC0: açıklamaya atıf yazılmaz


def test_openverse_kota_dolunca_sentez():
    r = R()
    r.status_code = 429
    with mock.patch.object(v.requests, "get", return_value=r):
        assert v._music_from_openverse(Path("."), "sport", set()) is None


def _rms(path, start, end):
    with wave.open(str(path)) as w:
        w.setpos(int(start * w.getframerate()))
        raw = w.readframes(int((end - start) * w.getframerate()))
    vals = struct.unpack(f"<{len(raw) // 2}h", raw)
    return math.sqrt(sum(x * x for x in vals) / len(vals))


def test_efektler_acilisa_ve_kanca_sonuna_eklenir():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "sessiz.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(2), w.setsampwidth(2), w.setframerate(44100)
            w.writeframes(b"\0" * 44100 * 4 * 5)
        v.add_sfx(p)
        assert _rms(p, 0.0, 0.5) > 300 and _rms(p, 1.82, 2.3) > 100  # vuruş ve geçiş
        assert _rms(p, 1.0, 1.7) < 20 and _rms(p, 3.0, 4.9) < 20  # arası ve sonrası dokunulmamış


def test_sentez_yedek_kalir_ve_efekt_eklenir():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(v, "_music_from_library", return_value=None), \
            mock.patch.object(v, "_music_from_freesound", return_value=None), \
            mock.patch.object(v, "_music_from_openverse", return_value=None), \
            mock.patch.object(v, "WORK_DIR", Path(d)), mock.patch.object(v, "add_sfx") as sfx:
        m4a = Path(d) / "muzik.m4a"
        v.subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=6", "-c:a", "aac",
                          str(m4a)], check=True)
        v.real_music(m4a, 6.0, {})
        assert v.probe_media(m4a)["audio"] and sfx.called


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK", name)
