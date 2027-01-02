"""Buffer ile TikTok yayını testleri (sahte requests). Çalıştır: python3 tests/test_buffer_tiktok.py"""
import base64, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import buffer_tiktok as bt  # noqa: E402
import tiktok_telegram as tt  # noqa: E402

calls, plan = [], {}


class R:
    def __init__(self, code, body=None):
        self.status_code, self.body, self.text = code, body, "SECRETKEY hata"

    def json(self):
        return self.body


def fake_post(url, json=None, data=None, headers=None, timeout=None):
    assert headers["Authorization"] == "Bearer SECRETKEY"
    if url == bt.UPLOAD:
        calls.append("upload")
        meta = dict(p.split(" ") for p in headers["Upload-Metadata"].split(","))
        assert base64.b64decode(meta["organizationId"]) == b"org1" and headers["Upload-Length"] == str(len(data))
        return R(plan.get("upload", 201), {"id": "a1", "status": "ready"})
    q = json["query"]
    if "organizations" in q:
        return R(plan.get("auth", 200), {"data": {"account": {"organizations": [{"id": "org1"}]}}})
    if "channels(" in q:
        return R(200, {"data": {"channels": [{"id": "c0", "name": "kisisel", "service": "tiktok"},
                                             {"id": "c1", "name": plan.get("name", "mansetotesispor"), "service": "tiktok"}]}})
    if "createPost" in q:
        calls.append("create")
        inp = json["variables"]["input"]
        assert inp["channelId"] == "c1" and inp["mode"] == "shareNow" and inp["schedulingType"] == "automatic"
        assert inp["assets"] == [{"video": {"id": "a1"}}] and "tiktok" in inp["metadata"]
        create = plan.get("create")
        if create == "timeout":
            raise TimeoutError
        if create:
            return R(200, {"data": {"createPost": {"message": create}}})
        return R(200, {"data": {"createPost": {"post": {"id": "p1", "status": "sending"}}}})
    state = plan.get("state", "sent")
    return R(200, {"data": {"post": {"status": state, "externalLink": "https://tiktok.com/v/1",
                                     "error": {"message": "olmaz"} if state == "error" else None}}})


def main():
    bt.requests.post, bt.time.sleep = fake_post, lambda s: None
    video = Path(tempfile.mkdtemp()) / "v.mp4"
    video.write_bytes(b"video")
    sent, notes = [], []
    tt.send = lambda v, caption, note="": sent.append(note) or True
    tt.shorts_denetim.notify = notes.append

    # Anahtar yoksa eski yol: Telegram'a video, Buffer'a istek yok
    os.environ.pop("BUFFER_API_KEY", None)
    assert tt.deliver(video, "Başlık\n\nmetin") and len(sent) == 1 and not calls

    os.environ["BUFFER_API_KEY"] = "SECRETKEY"

    def run(**p):
        plan.clear(), plan.update(p), calls.clear(), sent.clear(), notes.clear()
        assert tt.deliver(video, "Başlık\n\nmetin")
        assert "SECRETKEY" not in " ".join(sent + notes)

    run()  # yayınlandı: video Telegram'a gitmez
    assert calls == ["upload", "create"] and not sent and "yayınlandı" in notes[0] and "tiktok.com" in notes[0]
    run(state="sending")  # kuyrukta kaldı: yine elle yükleme istenmez
    assert not sent and "kuyruğunda" in notes[0]
    run(create="timeout")  # sonuç belirsiz: video gönderilmez, createPost yeniden denenmez
    assert not sent and calls == ["upload", "create"] and "kontrol" in notes[0]
    for bad in ({"create": "limit doldu"}, {"state": "error"}, {"upload": 403}, {"auth": 401}, {"name": "baskasi"}):
        run(**bad)  # kesin yayınlanmadı: Telegram'a düşer
        assert len(sent) == 1 and "elle yükle" in sent[0] and not notes, bad
    run(name="baskasi")  # hesap adı tutmuyorsa hiçbir şey yüklenmez
    assert not calls
    # Logo denemesi ölçümü: aynı başlıklı eski video sayılmaz, kol gün + başlıkla bulunur
    import contextlib
    import io
    old = bt.find_channel, bt._graphql
    node = lambda day, v: {"node": {"text": "Hafıza testi\nmetin", "dueAt": day, "metrics": [{"type": "views", "value": v}]}}
    bt.find_channel = lambda: ("o", "c")
    bt._graphql = lambda q, v=None: {"posts": {"edges": [node("2027-01-03T10:00", 50), node("2027-01-01T10:00", 9)]}}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bt.measure(["career:x", "logo:2027-01-03:evet:memory:Hafıza testi"])
    bt.find_channel, bt._graphql = old
    assert "ÖZET logo=evet: 1 video, ortalama 50" in buf.getvalue() and "ÖZET logo=-: 1 video, ortalama 9" in buf.getvalue()
    print("OK")


if __name__ == "__main__":
    main()
