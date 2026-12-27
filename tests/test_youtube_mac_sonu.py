"""Maç sonu Reels'ini YouTube Shorts'a yükleme testleri (ağ yok, sahte yükleyici).
Çalıştır: python3 tests/test_youtube_mac_sonu.py"""
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
for _k in ("YT_MATCH_END", "YT_MATCH_END_DAILY_MAX", "YT_MATCH_END_PRIVACY", "DRY_RUN",
           "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
    os.environ.pop(_k, None)

import youtube_mac_sonu as ym  # noqa: E402

POSTED = Path("posted.json")
VIDEO = Path("latest_reel.mp4")


class FakeUploader:
    def __init__(self, results):
        self.results = list(results)   # her çağrı için URL ya da ("", hata)
        self.calls = []
        self.last_error = ""

    def upload_short(self, path, title, description="", tags=None, privacy=None, thumbnail=""):
        assert Path(path).exists() and Path(path).read_bytes() == b"video", "kopya video yüklenmeli"
        self.calls.append({"title": title, "description": description, "tags": tags, "privacy": privacy})
        res = self.results.pop(0)
        if isinstance(res, tuple):
            self.last_error = res[1]
            return None
        return res


sent = []


def fake_telegram(path, title, kind):
    assert Path(path).exists()
    sent.append((title, kind))
    return True


def reset(state=None):
    ym._queue.clear()
    sent.clear()
    POSTED.write_text(json.dumps({"other": 1, **({ym.STATE_KEY: state} if state else {})}), encoding="utf-8")
    VIDEO.write_bytes(b"video")


def state():
    return json.loads(POSTED.read_text(encoding="utf-8")).get(ym.STATE_KEY) or {}


def keys():
    os.environ.update(YT_CLIENT_ID="1-a.apps.googleusercontent.com", YT_CLIENT_SECRET="GOCSPX-x", YT_REFRESH_TOKEN="1//t")


def main():
    # Anahtar yoksa kapalı: sıraya alınmaz, çağıran Telegram'a yollar
    reset()
    assert ym.queue(VIDEO, "A 1-0 B | Maç Sonu", "açıklama", "k1", "match_end") is False
    keys()
    # Uygun olmayan tür (haber videosu, fikstür) YouTube'a gitmez
    assert ym.queue(VIDEO, "x", "y", "k1", "publisher_video") is False
    assert ym.queue(VIDEO, "x", "y", "k1", "fixture") is False
    # YT_MATCH_END=0 kapatır
    os.environ["YT_MATCH_END"] = "0"
    assert ym.queue(VIDEO, "x", "y", "k1", "match_end") is False
    os.environ.pop("YT_MATCH_END")

    # Başarılı yükleme: kopya yüklenir, < > temizlenir, anahtar kaydedilir, posted.json'daki diğer alanlar korunur
    reset()
    assert ym.queue(VIDEO, "Galatasaray 2-1 Fenerbahçe | Maç Sonu (Süper Lig)", "MS <özet>\n#maçsonucu", "k1",
                    "match_end", tags=["Galatasaray", "Fenerbahçe"]) is True
    assert ym.queue(VIDEO, "aynı maç", "y", "k1", "match_end") is True  # aynı turda ikinci kez sıraya girmez
    VIDEO.write_bytes(b"baska video")  # tur içinde dosya değişse de kopya yüklenir
    up = FakeUploader(["https://youtube.com/shorts/abc"])
    ym.flush(POSTED, fake_telegram, uploader=up)
    assert len(up.calls) == 1 and up.calls[0]["privacy"] == "public"
    assert "<" not in up.calls[0]["description"] and "Galatasaray" in up.calls[0]["tags"]
    assert state()["uploaded"]["k1"][1] == "https://youtube.com/shorts/abc" and not sent
    assert json.loads(POSTED.read_text())["other"] == 1
    assert not ym._queue

    # Aynı maç sonraki turda tekrar sıraya girse de ikinci kez yüklenmez
    VIDEO.write_bytes(b"video")
    ym.queue(VIDEO, "Galatasaray 2-1 Fenerbahçe", "y", "k1", "match_end")
    up = FakeUploader([])
    ym.flush(POSTED, fake_telegram, uploader=up)
    assert not up.calls and not sent

    # Günlük sınır (kota günü): dolunca video Telegram'a gider, YouTube denenmez
    now = time.time()
    day = ym.quota_day(now)
    reset({"log": [[now - 60, day, "a"], [now - 30, day, "b"]], "uploaded": {}})
    os.environ["YT_MATCH_END_DAILY_MAX"] = "2"
    ym.queue(VIDEO, "C 0-0 D | Maç Sonu", "y", "k2", "match_end")
    up = FakeUploader([])
    ym.flush(POSTED, fake_telegram, uploader=up)
    assert not up.calls and sent == [("C 0-0 D | Maç Sonu", "match_end")]
    os.environ.pop("YT_MATCH_END_DAILY_MAX")

    # Kanal yükleme sınırı: sonraki kota gününe kadar duraklar, video ve sıradakiler Telegram'a gider
    reset()
    ym.queue(VIDEO, "E 1-1 F | Maç Sonu", "y", "k3", "match_end")
    ym.queue(VIDEO, "G 2-0 H | Maçın Akışı", "y", "k4", "match_flow")
    up = FakeUploader([("", "<HttpError 400 ... reason 'uploadLimitExceeded'>")])
    ym.flush(POSTED, fake_telegram, uploader=up)
    st = state()
    assert len(up.calls) == 1 and len(sent) == 2 and "k3" not in st["uploaded"]
    assert st["pause_until"] > time.time() and st["pause_until"] <= ym.next_quota_reset(time.time()) + 1
    # Duraklama sürerken YouTube denenmez
    ym.queue(VIDEO, "I 3-1 J | Maç Sonu", "y", "k5", "match_end")
    up = FakeUploader([])
    sent.clear()
    ym.flush(POSTED, fake_telegram, uploader=up)
    assert not up.calls and len(sent) == 1

    # İzin/kanal hatası: 24 saat duraklama
    reset()
    ym.queue(VIDEO, "K 1-0 L | Maç Sonu", "y", "k6", "match_end")
    up = FakeUploader([("", "YouTube izni beklenen kanala (@mansetotesispor) ait değil: başka bir kanal seçilmiş.")])
    ym.flush(POSTED, fake_telegram, uploader=up)
    assert state()["pause_until"] > time.time() + 23 * 3600 and len(sent) == 1

    # Geçici hata: duraklama yok, video Telegram'a, sıradaki yine denenir; yeniden deneme yok (çift yükleme riski)
    reset()
    ym.queue(VIDEO, "M 1-0 N | Maç Sonu", "y", "k7", "match_end")
    ym.queue(VIDEO, "O 1-0 P | Maç Sonu", "y", "k8", "match_end")
    up = FakeUploader([("", "connection reset"), "https://youtube.com/shorts/ok"])
    ym.flush(POSTED, fake_telegram, uploader=up)
    st = state()
    assert len(up.calls) == 2 and not st.get("pause_until") and "k8" in st["uploaded"] and "k7" not in st["uploaded"]
    assert sent == [("M 1-0 N | Maç Sonu", "match_end")]

    # Yükleyici hiç istisna fırlatsa bile flush bot turunu düşürmez
    reset()
    ym.queue(VIDEO, "Q 1-0 R", "y", "k9", "match_end")

    class Boom:
        last_error = ""

        def upload_short(self, *a, **k):
            raise RuntimeError("beklenmedik")
    ym.flush(POSTED, fake_telegram, uploader=Boom())
    assert not ym._queue and sent == [("Q 1-0 R", "match_end")]

    # Deneme modu: anahtarsız da sıraya girer, yükleme yapılmaz, log.jsonl'a yazılır
    for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        os.environ.pop(k)
    os.environ["DRY_RUN"] = "1"
    reset()
    assert ym.queue(VIDEO, "S 2-2 T | Maç Sonu", "y", "k10", "match_end") is True
    up = FakeUploader([])
    ym.flush(POSTED, fake_telegram, uploader=up)
    assert not up.calls and not sent
    log = Path("dryrun_out/log.jsonl").read_text(encoding="utf-8")
    assert '"api": "youtube"' in log and "S 2-2 T" in log
    os.environ.pop("DRY_RUN")

    # Rapor satırı
    data = {ym.STATE_KEY: {"log": [[time.time() - 100, "d", "x"]], "pause_until": 0}}
    from datetime import datetime, timedelta, timezone
    line = ym.report_line(data, datetime.now(timezone(timedelta(hours=3))))
    assert line.endswith(": 1"), line
    assert ym.report_line({}, datetime.now()) == ""

    print("test_youtube_mac_sonu: tümü geçti")


if __name__ == "__main__":
    main()
