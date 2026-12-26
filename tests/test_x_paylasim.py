"""X paylaşımı testleri (sahte requests). Çalıştır: python3 tests/test_x_paylasim.py"""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import x_paylasim as x  # noqa: E402

CAPTION = """[SON DAKİKA] Galatasaray'da ayrılık resmen açıklandı

Daha fazlası için takip et.

Sarı-kırmızılı kulüp oyuncuyla yolların ayrıldığını duyurdu. Açıklamada teşekkür edildi. Oyuncunun yeni adresi henüz belli değil.

Sizce doğru karar mı? Yorumlara yaz.

Fotoğraf: Ali Veli / Wikimedia Commons (CC BY 4.0)

@mansetotesispor
#Galatasaray #Transfer #SuperLig"""


class R:
    def __init__(self, body, code=200):
        self.body, self.status_code, self.text = body, code, json.dumps(body)

    def json(self):
        return self.body


def fake(calls, create=None, channel="mansetotesispor"):
    def request(method, url, **kw):
        if url == x.UPLOAD:
            calls.append("upload")
            return R({"id": "a1", "status": "ready"}, 201)
        q = kw["json"]["query"]
        if "organizations" in q:
            calls.append("org")
            return R({"data": {"account": {"organizations": [{"id": "o1"}]}}})
        if "channels(" in q:
            calls.append("channels")
            return R({"data": {"channels": [{"id": "c1", "name": channel, "displayName": "", "service": "twitter",
                                             "isDisconnected": False, "isLocked": False}]}})
        calls.append(("create", kw["json"]["variables"]["input"]))
        return create or R({"data": {"createPost": {"post": {"id": "p1", "status": "sent"}}}})
    return request


def test_metin():
    t = x.x_text(CAPTION)
    assert x.weight(t) <= 280, x.weight(t)
    assert t.startswith("SON DAKİKA: Galatasaray'da ayrılık resmen açıklandı")
    assert "takip" not in t.lower() and "@" not in t and "Yorum" not in t and "?" not in t
    assert "Wikimedia Commons (CC BY 4.0)" in t
    assert "#Galatasaray #Transfer" in t and "#SuperLig" not in t
    body = t.split("\n\n")[1]
    assert body.endswith(".")  # cümle ortasından kesilmez
    uzun = x.x_text("[SPOR] " + "kelime " * 80)
    assert x.weight(uzun) <= 280 and uzun.endswith("…")
    assert x.weight("⚽ş") == 3
    uc = x.x_text("Başlık\n\nBir oldu. İki oldu. Üç oldu. https://ornek.com/a")
    assert "İki oldu." in uc and "Üç" not in uc and "http" not in uc


def gemini(text):
    def generate(payload, models=None):
        assert models == x.X_MODELS
        return R({"candidates": [{"content": {"parts": [{"text": text}]}}]}), models[0]
    return generate


def test_x_yazimi():
    iyi = "Galatasaray ayrılığı resmen açıkladı.\n\nSarı-kırmızılılar oyuncuya teşekkür etti."
    t = x.compose(CAPTION, gemini(iyi))
    assert t.startswith(iyi) and "CC BY 4.0" in t and t.endswith("#Galatasaray #Transfer") and x.weight(t) <= 280
    for kotu in ("Galatasaray, Icardi ile yollarını ayırdı.",        # açıklamada olmayan ad
                 "Galatasaray 5 milyon euro aldı.",                   # olmayan sayı
                 "Galatasaray'da oyuncu istifa etti.",                # olmayan iddia
                 "Galatasaray'da neler oluyor?",                      # soru
                 "İşte Galatasaray'da ayrılık.", "kelime " * 60):
        assert x.compose(CAPTION, gemini(kotu)) == x.x_text(CAPTION), kotu
    assert x.compose(CAPTION, lambda p, models=None: (None, "")) == x.x_text(CAPTION)


def kur(tmp):
    os.environ.update(BUFFER_API_KEY="SECRETKEY", GITHUB_REPOSITORY="u/manset-otesi-spor-bot")
    os.environ.pop("DRY_RUN", None)
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("BUFFER_X_HANDLE", None)
    img = Path(tmp) / "k.jpg"
    img.write_bytes(b"jpg")
    posted = Path(tmp) / "posted.json"
    posted.write_text(json.dumps({"urls": ["u"]}), encoding="utf-8")
    return img, posted


def test_yayin_ve_kanal_saklama():
    with tempfile.TemporaryDirectory() as tmp:
        img, posted = kur(tmp)
        calls = []
        x.requests.request = fake(calls)
        x.queue(CAPTION, images=[img])
        x.flush(posted)
        assert [c if isinstance(c, str) else c[0] for c in calls] == ["org", "channels", "upload", "create"]
        inp = calls[-1][1]
        assert inp["mode"] == "shareNow" and inp["assets"] == [{"image": {"id": "a1"}}] and inp["channelId"] == "c1"
        data = json.loads(posted.read_text(encoding="utf-8"))
        assert data["urls"] == ["u"] and len(data["x_paylasim"]["log"]) == 1
        calls.clear()
        x.queue(CAPTION, images=[img])
        x.flush(posted)
        assert [c if isinstance(c, str) else c[0] for c in calls] == ["upload", "create"]  # kanal yeniden sorulmaz


def test_baska_hesaba_yayinlanmaz_ve_hata_turu_dusurmez():
    with tempfile.TemporaryDirectory() as tmp:
        img, posted = kur(tmp)
        calls, notes = [], []
        x.requests.request = fake(calls, channel="kisisel")
        x.queue(CAPTION, images=[img])
        x.flush(posted, lambda *a, **k: notes.append(a))
        assert "upload" not in calls and notes
        assert json.loads(posted.read_text(encoding="utf-8"))["x_paylasim"]["pause_reason"] == "auth"
        calls.clear()
        x.queue(CAPTION, images=[img])
        x.flush(posted)
        assert not calls  # duraklatılmış


def test_limit_duraklatir_anahtar_sizmaz():
    with tempfile.TemporaryDirectory() as tmp:
        img, posted = kur(tmp)
        notes = []
        x.requests.request = fake([], create=R({"message": "SECRETKEY"}, 429))
        x.queue(CAPTION, images=[img])
        x.flush(posted, lambda *a, **k: notes.append(a))
        assert "SECRETKEY" not in str(notes)
        assert json.loads(posted.read_text(encoding="utf-8"))["x_paylasim"]["pause_reason"] == "limit"


def test_gunluk_sinir_gune_yayilir():
    def now(h):
        return datetime(2026, 12, 26, h, 0, tzinfo=x.TR)
    log = [[now(8).timestamp(), "ok"]] * 5
    assert not x.allowed_now(log, now(8)) and x.allowed_now(log, now(20))
    assert not x.allowed_now([[now(8).timestamp(), "ok"]] * x.DAILY_CAP, now(23))


def test_anahtar_yoksa_kapali():
    os.environ.pop("BUFFER_API_KEY", None)
    assert not x.queue(CAPTION, images=["yok.jpg"])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK", name)
