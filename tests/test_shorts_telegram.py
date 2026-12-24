"""Shorts için Reels'i Telegram'a gönderme testleri (sahte requests). Çalıştır: python3 tests/test_shorts_telegram.py"""
import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import shorts_telegram as st  # noqa: E402

calls = []


class R:
    def __init__(self, status=200):
        self.status_code = status


def fake_post(url, data=None, files=None, timeout=None):
    calls.append({"url": url, "data": data, "name": files["video"][0], "size": len(files["video"][1].read())})
    return R(200)


def boom(*a, **k):
    raise RuntimeError("Max retries for url: /botSECRET123/sendVideo")


def main():
    st.requests.post = fake_post
    os.environ["TELEGRAM_BOT_TOKEN"] = "SECRET123"
    os.environ["TELEGRAM_CHAT_ID"] = "42"
    os.environ.pop("SHORTS_TELEGRAM", None)
    assert st.send_reel_for_shorts(__file__, "Derbi", "derby") is False  # varsayılan kapalı
    os.environ["SHORTS_TELEGRAM"] = "1"
    tmp = Path(tempfile.mkdtemp()) / "latest_reel.mp4"
    tmp.write_bytes(b"\x00" * 1000)

    # Uygun tür: gider, başlık açıklamada
    assert st.send_reel_for_shorts(tmp, "Galatasaray 2-1 Fenerbahçe | Maç Sonu (Süper Lig)", "match_end") is True
    assert calls[-1]["url"].endswith("/sendVideo") and calls[-1]["data"]["chat_id"] == "42"
    assert "Galatasaray 2-1 Fenerbahçe" in calls[-1]["data"]["caption"] and calls[-1]["size"] == 1000

    # Uygun olmayan tür (haber videosu, foto kurgu, stok liste): gitmez
    n = len(calls)
    for kind in ("news", "publisher_video", "photo_montage", "day_list"):
        assert st.send_reel_for_shorts(tmp, "x", kind) is False
    assert len(calls) == n

    # Kapatma bayrağı ve eksik anahtar
    os.environ["SHORTS_TELEGRAM"] = "0"
    assert st.send_reel_for_shorts(tmp, "Derbi", "derby") is False
    os.environ["SHORTS_TELEGRAM"] = "1"
    os.environ["TELEGRAM_CHAT_ID"] = ""
    assert st.send_reel_for_shorts(tmp, "Derbi", "derby") is False
    os.environ["TELEGRAM_CHAT_ID"] = "42"

    # Dosya yok / çok büyük
    assert st.send_reel_for_shorts(tmp.parent / "yok.mp4", "Derbi", "derby") is False
    old = st.MAX_BYTES
    st.MAX_BYTES = 10
    assert st.send_reel_for_shorts(tmp, "Derbi", "derby") is False
    st.MAX_BYTES = old

    # Başlık 100 karaktere kısalır
    assert len(st._clean_title("a" * 300)) == 100

    # Hata turu düşürmez, token loga sızmaz
    import io, contextlib
    st.requests.post = boom
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert st.send_reel_for_shorts(tmp, "Derbi", "derby") is False
    assert "SECRET123" not in buf.getvalue() and "***" in buf.getvalue()
    print("test_shorts_telegram: tümü geçti")


if __name__ == "__main__":
    main()
