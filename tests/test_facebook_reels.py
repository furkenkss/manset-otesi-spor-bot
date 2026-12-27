"""Facebook sayfasına Reels yükleme testleri (ağ yok, sahte requests.request).
Çalıştır: python3 tests/test_facebook_reels.py"""
import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
for _k in ("FB_PAGE_TOKEN", "FACEBOOK_REELS", "FACEBOOK_PUBLISHER_VIDEO", "DRY_RUN"):
    os.environ.pop(_k, None)

import requests  # noqa: E402
import account_guard  # noqa: E402
import dry_run  # noqa: E402
import facebook_reels as fr  # noqa: E402

time.sleep = lambda *_a, **_k: None  # bekleme yok
fr.STATUS_POLLS = (0,)
trial_end, fr.TRIAL_END = fr.TRIAL_END, 0  # deneme haftası ayrı sınanır (en altta)

IG = "17890000"
PAGE_TOKEN = "EAAGIZLI-SAYFA-TOKEN"
USER_TOKEN = "EAAGIZLI-KULLANICI-TOKEN"
FIELDS = "id,name,instagram_business_account"

calls = []   # requests.request çağrıları
notes = []   # bildirimler


class Resp:
    def __init__(self, payload=None, status=200):
        self.status_code = status
        self._p = payload if payload is not None else {}

    def json(self):
        return self._p


def err(code, sub=0, message="hata", status=400):
    return Resp({"error": {"code": code, "error_subcode": sub, "message": message}}, status)


def phase_of(method, url, kw):
    data = kw.get("data")
    if url.endswith("/me"):
        return "me"
    if url.endswith("/me/accounts"):
        return "accounts"
    if url.startswith("https://rupload.facebook.com/"):
        return "upload"
    if url.endswith("/video_reels"):
        return data["upload_phase"]
    return "status"


def graph(overrides=None):
    """Sahte Graph. overrides: {adım: Resp | istisna | fonksiyon(kw)}."""
    overrides = overrides or {}
    defaults = {
        "me": Resp({"id": "PAGE1", "name": "Manşet", "instagram_business_account": {"id": IG}}),
        "start": Resp({"video_id": "VID1"}),
        "upload": Resp({"success": True}),
        "finish": Resp({"success": True}),
        "status": Resp({"status": {"video_status": "ready"}}),
    }

    def fake_request(method, url, **kw):
        step = phase_of(method, url, kw)
        entry = {"step": step, "method": method, "url": url, **kw}
        if step == "upload":
            entry["body"] = kw["data"].read()
        calls.append(entry)
        r = overrides.get(step, defaults.get(step))
        assert r is not None, f"beklenmeyen istek: {method} {url}"
        if isinstance(r, BaseException):
            raise r
        return r(kw) if callable(r) else r

    requests.request = fake_request


def forbidden(*a, **k):
    raise AssertionError("ağ isteği yapılmamalıydı")


requests.get = requests.post = forbidden
requests.request = forbidden


def notify(title, body, level="info"):
    notes.append((title, body, level))


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def video(content=b"\x00\x01" * 500):
    p = Path(tempfile.mkdtemp()) / "latest_reel.mp4"
    p.write_bytes(content)
    return p


def fresh(token=PAGE_TOKEN, data=None):
    """Temiz tur: boş kuyruk, yeni posted.json."""
    for k in ("FACEBOOK_REELS", "FACEBOOK_PUBLISHER_VIDEO", "DRY_RUN"):
        os.environ.pop(k, None)
    os.environ["FB_PAGE_TOKEN"] = token
    calls.clear()
    notes.clear()
    fr._queue.clear()
    fr._started = time.monotonic()
    posted = Path(tempfile.mkdtemp()) / "posted.json"
    posted.write_text(json.dumps(data if data is not None else {"urls": ["a"], "daily_counts": {"x": {"reels": 1}}}),
                      encoding="utf-8")
    return posted


def run(posted, caption="Açıklama ğüş #spor"):
    """Bir Reels sıraya koy + flush; konsol çıktısını döner."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert fr.queue_reel(video(), caption) is True
        fr.flush(posted, IG, notify)
    return buf.getvalue()


def state(posted):
    return json.loads(posted.read_text(encoding="utf-8")).get(fr.STATE_KEY) or {}


def steps():
    return [c["step"] for c in calls]


def test_deneme_haftasi():
    fr.TRIAL_END = time.time() + 86400
    try:
        fresh()
        check(fr.queue_reel(video(), "c") is False, "deneme: haber olmayan video sıraya alınmıyor")
        day_start = (time.time() - 8 * 3600) // 86400 * 86400 + 8 * 3600
        for count, expected in ((fr.TRIAL_CAP - 1, True), (fr.TRIAL_CAP, False)):
            posted = fresh(data={fr.STATE_KEY: {"log": [[day_start, "v"]] * count}})
            graph()
            with contextlib.redirect_stdout(io.StringIO()):
                check(fr.queue_reel(video(), "c", news=True), "deneme: haber sıraya alınıyor")
                fr.flush(posted, IG, notify)
            check(("upload" in steps()) is expected, f"deneme: günde {count} yüklemeden sonra {'gidiyor' if expected else 'atlanıyor'}")
    finally:
        fr.TRIAL_END = 0


def test_kapali():
    posted = fresh()
    os.environ.pop("FB_PAGE_TOKEN")
    graph()
    before = posted.read_bytes()
    check(not fr.enabled() and fr.queue_reel(video(), "c") is False, "token yoksa kapalı, sıraya alınmıyor")
    fr.flush(posted, IG, notify)
    check(not calls and posted.read_bytes() == before, "token yoksa istek yok, posted.json değişmiyor")
    posted = fresh(token="   ")
    check(fr.queue_reel(video(), "c") is False, "yalnız boşluk olan token kapalı sayılıyor")
    posted = fresh()
    os.environ["FACEBOOK_REELS"] = "0"
    check(not fr.enabled() and fr.queue_reel(video(), "c") is False, "FACEBOOK_REELS=0 kapatıyor")
    fr.flush(posted, IG, notify)
    check(not calls, "FACEBOOK_REELS=0 iken istek yok")


def test_basarili_akis():
    posted = fresh()
    graph()
    content = b"VIDEO" * 100
    src = video(content)
    check(fr.queue_reel(src, "Başlık satırı") is True and not calls, "queue_reel ağ isteği yapmıyor")
    copy = fr._queue[0]["path"]
    src.write_bytes(b"sonradan degisti")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fr.flush(posted, IG, notify)
    check(steps() == ["me", "start", "upload", "finish", "status"], f"istek sırası: {steps()}")
    me, start, up, fin, st = calls
    base = f"{fr.GRAPH_BASE}/PAGE1/video_reels"
    check(me["method"] == "GET" and me["url"] == f"{fr.GRAPH_BASE}/me"
          and me["params"] == {"fields": FIELDS, "access_token": PAGE_TOKEN}, "sayfa sorgusu")
    check(start["method"] == "POST" and start["url"] == base
          and start["data"] == {"upload_phase": "start", "access_token": PAGE_TOKEN}, "başlat isteği")
    check(up["url"] == f"https://rupload.facebook.com/video-upload/{fr.GRAPH_API_VERSION}/VID1"
          and up["method"] == "POST", "yükle URL")
    check(up["headers"] == {"Authorization": f"OAuth {PAGE_TOKEN}", "offset": "0", "file_size": str(len(content)),
                            "Content-Type": "application/octet-stream"}, "yükle başlıkları")
    check(up["body"] == content, "sıraya alındığı andaki video (kopya) yüklendi")
    check(fin["url"] == base and fin["data"] == {"upload_phase": "finish", "video_id": "VID1",
                                                 "video_state": "PUBLISHED", "description": "Başlık satırı",
                                                 "access_token": PAGE_TOKEN}, "yayınla alanları")
    check(st["method"] == "GET" and st["url"] == f"{fr.GRAPH_BASE}/VID1"
          and st["params"] == {"fields": "status", "access_token": PAGE_TOKEN}, "durum sorgusu")
    check(all(c.get("timeout") for c in calls), "her istekte zaman aşımı var")
    data = json.loads(posted.read_text(encoding="utf-8"))
    check([e[1] for e in data[fr.STATE_KEY]["log"]] == ["VID1"], "log kaydı yazıldı")
    check(data["urls"] == ["a"] and data["daily_counts"] == {"x": {"reels": 1}}, "posted.json diğer anahtarlar korundu")
    check(PAGE_TOKEN not in posted.read_text(encoding="utf-8") and PAGE_TOKEN not in out.getvalue(),
          "token posted.json'da ve çıktıda yok")
    check(not fr._queue and not copy.exists() and not notes, "kuyruk ve geçici kopya temizlendi, bildirim yok")


def test_kullanici_tokeni():
    posted = fresh(token=USER_TOKEN)
    pages = [
        {"id": "YANLIS", "access_token": "tok-yanlis", "instagram_business_account": {"id": "999"}},
        {"id": "BAGSIZ", "access_token": "tok-bagsiz"},
        {"id": "DOGRU", "access_token": "tok-dogru", "instagram_business_account": {"id": IG}},
    ]
    graph({"me": err(100, message="nonexisting field"), "accounts": Resp({"data": pages})})
    out = run(posted)
    check(steps() == ["me", "accounts", "start", "upload", "finish", "status"], f"me -> me/accounts: {steps()}")
    check(calls[1]["url"] == f"{fr.GRAPH_BASE}/me/accounts" and calls[1]["params"]["access_token"] == USER_TOKEN
          and "access_token" in calls[1]["params"]["fields"], "sayfa listesi kullanıcı token'ı ile")
    check("/DOGRU/video_reels" in calls[2]["url"] and calls[2]["data"]["access_token"] == "tok-dogru"
          and calls[3]["headers"]["Authorization"] == "OAuth tok-dogru"
          and calls[4]["data"]["access_token"] == "tok-dogru", "IG_USER_ID'ye bağlı sayfa ve onun token'ı")
    check("tok-dogru" not in out and USER_TOKEN not in out, "kullanıcı/sayfa token'ı çıktıda yok")


def test_yanlis_sayfa():
    wrong = {"id": "Y", "access_token": "t", "instagram_business_account": {"id": "999"}}
    cases = [
        ("sayfa token'ı başka hesaba bağlı", {"me": Resp(wrong)}),
        ("listede doğru sayfa yok", {"me": err(100), "accounts": Resp({"data": [wrong, {"id": "Z", "access_token": "t"}]})}),
        ("sayfa listesi boş", {"me": err(100), "accounts": Resp({"data": []})}),
    ]
    for name, ov in cases:
        posted = fresh()
        graph(ov)
        run(posted)
        check(not {"start", "upload", "finish"} & set(steps()), f"yanlış sayfa ({name}): HİÇ yükleme isteği yok")
        check(state(posted).get("pause_reason") == "auth" and len(notes) == 1, f"yanlış sayfa ({name}): duraklatma + bildirim")
    posted = fresh()
    graph()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fr.queue_reel(video(), "c")
        fr.flush(posted, "", notify)
    check(steps() == ["me"], "IG_USER_ID boşsa yükleme yok")


def test_190_duraklatma():
    posted = fresh()
    graph({"me": err(190, message="Session has expired", status=401)})
    t0 = time.time()
    run(posted)
    st = state(posted)
    check(st["pause_reason"] == "auth" and abs(st["pause_until"] - t0 - 24 * 3600) < 60, "190 -> 24 saat duraklatma")
    check(len(notes) == 1 and notes[0][2] == "warn", "bildirim bir kez")
    calls.clear()
    notes.clear()
    out = run(posted)
    check(not calls and not notes and "duraklatılmış" in out, "ikinci turda istek ve bildirim yok")
    os.environ["FB_PAGE_TOKEN"] = "YENI-TOKEN"
    graph()
    run(posted)
    check("finish" in steps() and state(posted)["pause_until"] == 0 and len(state(posted)["log"]) == 1,
          "token değişince yeniden deniyor")
    for code, sub in ((10, 0), (200, 0), (100, 33)):
        posted = fresh()
        graph({"me": err(code, sub)})
        run(posted)
        check(state(posted).get("pause_reason") == "auth" and steps() == ["me"], f"code {code}/{sub} -> auth duraklatma")


def test_368_limit():
    posted = fresh()
    graph({"finish": err(368, message="blocked")})
    t0 = time.time()
    run(posted)
    st = state(posted)
    check(st["pause_reason"] == "limit" and abs(st["pause_until"] - t0 - 12 * 3600) < 60, "368 -> 12 saat duraklatma")
    check(not st["log"] and len(notes) == 1, "log'a başarı yazılmadı, bildirim bir kez")
    os.environ["FB_PAGE_TOKEN"] = "YENI-TOKEN"
    calls.clear()
    notes.clear()
    run(posted)
    check(not calls and state(posted)["pause_until"] == st["pause_until"], "token değişse de limit duraklatması kalkmıyor")
    st = state(posted)
    st["pause_until"] = time.time() - 1
    fr._save_state(posted, st)
    graph()
    run(posted)
    check("finish" in steps(), "süre dolunca yeniden deniyor")


def test_bildirim_araligi_ve_diger_hata():
    posted = fresh()
    graph({"start": err(1, message="bilinmeyen", status=500)})
    run(posted)
    run(posted)
    check(len(notes) == 1 and not state(posted).get("pause_until"), "diğer hata: duraklatma yok, 24 saatte tek bildirim")


def test_red_yeniden_deneme():
    posted = fresh()
    answers = [err(6000, 1363130, "problem uploading"), Resp({"success": True})]
    graph({"finish": lambda kw: answers.pop(0)})
    run(posted)
    check(steps().count("start") == 2 and len(state(posted)["log"]) == 1 and not notes,
          "6000 (video reddedildi): bir kez baştan denendi ve yayınlandı")
    posted = fresh()
    graph({"finish": err(6000, 1363130, "problem uploading")})
    run(posted)
    check(steps().count("start") == 2 and not state(posted)["log"] and len(notes) == 1,
          "6000 iki kez: üçüncü deneme yok, tek bildirim")


def test_yayinla_zaman_asimi():
    posted = fresh()
    graph({"finish": requests.Timeout(f"read timeout ?access_token={PAGE_TOKEN}")})
    fr.queue_reel(video(), "c")
    copy = fr._queue[0]["path"]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fr.flush(posted, IG, notify)  # istisna fırlatmamalı
    check(steps().count("finish") == 1 and steps().count("start") == 1, "zaman aşımı: tekrar denenmedi")
    check(PAGE_TOKEN not in buf.getvalue() + str(notes) + posted.read_text(encoding="utf-8"),
          "istisna metnindeki token sızmadı")
    check(not fr._queue and not copy.exists(), "kuyruk temizlendi")
    calls.clear()
    fr.flush(posted, IG, notify)
    check(not calls, "sonraki flush aynı videoyu yeniden göndermiyor")


def test_token_sizmaz():
    leak = f"Max retries: /me?access_token={PAGE_TOKEN}"
    for step in ("me", "start", "upload", "finish", "status"):
        for exc in (requests.ConnectionError(leak), RuntimeError(leak)):
            posted = fresh()
            graph({step: exc})
            out = run(posted)
            assert PAGE_TOKEN not in out + str(notes) + posted.read_text(encoding="utf-8"), (step, type(exc).__name__, out)
    print("OK  her adımda istisna metnindeki token çıktıya/bildirime yazılmıyor")

    def bad_notify(*a, **k):
        raise RuntimeError(leak)

    posted = fresh()
    graph({"start": err(190)})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fr.queue_reel(video(), "c")
        fr.flush(posted, IG, bad_notify)
    check(PAGE_TOKEN not in buf.getvalue() and state(posted).get("pause_reason") == "auth",
          "bildirim hata verse de flush düşmüyor, durum kaydediliyor")


def test_yayinci_videosu():
    fresh()
    check(fr.queue_reel(video(), "c", publisher_video=True) is False and not fr._queue,
          "yayıncı videosu varsayılan sıraya girmiyor")
    os.environ["FACEBOOK_PUBLISHER_VIDEO"] = "1"
    check(fr.queue_reel(video(), "c", publisher_video=True) is True and len(fr._queue) == 1,
          "FACEBOOK_PUBLISHER_VIDEO=1 ile giriyor")
    fresh()
    check(fr.queue_reel("yok.mp4", "c") is False and not fr._queue, "dosya yoksa istisna yok, False")


def test_dry_run():
    posted = fresh()
    os.environ["DRY_RUN"] = "1"
    requests.request = forbidden
    dry_run.OUT_DIR = Path(tempfile.mkdtemp()) / "out"
    before = posted.read_bytes()
    run(posted, "deneme açıklaması")
    check(posted.read_bytes() == before and not notes, "DRY_RUN: ağ yok, posted.json değişmiyor")
    entry = json.loads((dry_run.OUT_DIR / "log.jsonl").read_text(encoding="utf-8").strip())
    check(entry["api"] == "facebook" and entry["caption"] == "deneme açıklaması" and entry["bytes"] == 1000,
          "DRY_RUN: log.jsonl kaydı")
    os.environ.pop("FB_PAGE_TOKEN")
    check(fr.enabled(), "DRY_RUN token olmadan da açık")


def test_gunluk_sinir_ve_sure():
    now = time.time()
    fp = fr.hashlib.sha256(PAGE_TOKEN.encode()).hexdigest()[:12]
    full = [[now - 100, f"v{i}"] for i in range(fr.DAILY_CAP)]
    posted = fresh(data={fr.STATE_KEY: {"token_fp": fp, "log": full}})
    graph()
    run(posted)
    check(not calls and len(state(posted)["log"]) == fr.DAILY_CAP, "DAILY_CAP dolunca istek yok")
    old = [[now - 90000, f"v{i}"] for i in range(fr.DAILY_CAP)]
    posted = fresh(data={fr.STATE_KEY: {"token_fp": fp, "log": old}})
    graph()
    run(posted)
    check(len(state(posted)["log"]) == 1, "24 saatten eski kayıtlar sayılmıyor ve siliniyor")
    posted = fresh()
    graph()
    fr._started = time.monotonic() - fr.MAX_RUN_AGE_SEC - 1
    run(posted)
    check(not calls, "uzun süren turda atlanıyor")
    fr._started = time.monotonic()


def test_islem_hatasi():
    for status in ({"video_status": "error"}, {"processing_phase": {"status": "error"}},
                   {"publishing_phase": {"status": "error"}}):
        posted = fresh()
        graph({"status": Resp({"status": status})})
        out = run(posted)
        check(not state(posted)["log"] and "Reels yayınlandı" not in out and len(notes) == 1,
              f"işlem hatası başarı sayılmıyor: {status}")
    posted = fresh()
    graph({"status": err(1)})
    run(posted)
    check(len(state(posted)["log"]) == 1, "durum okunamazsa (yayın kabul edilmişti) başarı sayılıyor")
    for step, resp in (("start", Resp({})), ("upload", Resp({"success": False})), ("finish", Resp({}))):
        posted = fresh()
        graph({step: resp})
        run(posted)
        check(not state(posted)["log"] and steps()[-1] == step, f"{step} onaylanmazsa akış duruyor")


def test_rapor_satiri():
    now = fr.datetime.now(fr.timezone.utc)
    check(fr.report_line({}, now) == "", "rapor: hiç kullanılmadıysa boş")
    line = fr.report_line({fr.STATE_KEY: {"log": [[now.timestamp() - 5, "a"], [now.timestamp() - 90000, "b"]],
                                          "pause_until": now.timestamp() + 3600}}, now)
    check("24 saat): 1" in line and "duraklatıldı" in line, f"rapor satırı: {line}")


def test_api_sayaci():
    # Sayaç requests.get/post'u sarar; modül yalnız requests.request kullanmalı
    account_guard.install_api_counter(requests)
    before = account_guard.api_call_totals()
    posted = fresh()
    graph()
    run(posted)
    check("finish" in steps() and account_guard.api_call_totals() == before, "install_api_counter kurulu: sayaç artmıyor")


def test_publish_reel():
    fresh()
    bot = importlib.import_module("bot")
    bot.time.sleep = lambda *_a, **_k: None
    work = Path(tempfile.mkdtemp())
    bot.OUTPUT_REEL = video()
    bot.DRY_RUN = False
    bot.IG_USER_ID, bot.IG_ACCESS_TOKEN = IG, "ig-tok"
    bot.send_ops_notification = lambda *a, **k: None
    bot.editor_audit_published_post = lambda *a, **k: None
    bot._guard_caption = lambda c, label: c
    bot._pre_publish_gate = lambda label: True
    bot._final_gate = lambda kind, caption="", *a: caption
    bot.son_denetim.consume_pass = lambda: True
    requests.request = forbidden
    caption = "Galatasaray maçtan galip ayrıldı ve liderliği sürdürdü"

    def setup(publish_response, media=()):
        fr._queue.clear()
        bot.POSTED_FILE = work / f"p{time.monotonic_ns()}.json"
        account_guard.bind({"urls": []}, bot.POSTED_FILE)
        bot._PUBLISH_HALTED = False
        bot._PUBLISHED_IDS.clear()
        bot._reel_has_publisher_video = False

        def fake_get(url, *a, **k):
            if (k.get("params") or {}).get("fields") == "status_code":
                return IgResp(200, {"status_code": "FINISHED"})
            return IgResp(200, {"data": list(media)})

        def fake_post(url, *a, **k):
            return publish_response if url.endswith("/media_publish") else IgResp(200, {"id": "c1"})

        bot.requests.get, bot.requests.post = fake_get, fake_post

    class IgResp(Resp):
        def __init__(self, status, payload):
            super().__init__(payload, status)
            self.text = json.dumps(payload)
            self.headers = {}

    ok = IgResp(200, {"id": "pub1"})
    setup(ok)
    check(bot.publish_reel("http://x/r.mp4", caption) is True and len(fr._queue) == 1
          and fr._queue[0]["caption"] == caption, "publish_reel: Instagram başarılıysa sıraya koyuyor")
    setup(ok)
    bot._reel_has_publisher_video = True
    check(bot.publish_reel("http://x/r.mp4", caption) is True and not fr._queue,
          "publish_reel: yayıncı videosu sıraya girmiyor")
    setup(ok)
    bot._PUBLISH_HALTED = True
    check(bot.publish_reel("http://x/r.mp4", caption) is False and not fr._queue,
          "publish_reel: _PUBLISH_HALTED iken sıraya koymuyor")
    setup(ok)
    bot._guard_caption = lambda c, label: None
    check(bot.publish_reel("http://x/r.mp4", caption) is False and not fr._queue,
          "publish_reel: açıklama koruması reddederse koymuyor")
    bot._guard_caption = lambda c, label: c
    setup(ok)
    bot._pre_publish_gate = lambda label: False
    check(bot.publish_reel("http://x/r.mp4", caption) is False and not fr._queue,
          "publish_reel: yayın kapısı reddederse koymuyor")
    bot._pre_publish_gate = lambda label: True

    limit = IgResp(403, {"error": {"message": "Application request limit reached", "code": 4,
                                   "error_subcode": 2207051}})
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime())
    setup(limit, [{"id": "999", "caption": caption, "timestamp": stamp, "media_product_type": "REELS"}])
    r = bot.publish_reel("http://x/r.mp4", caption)
    check(r is True and bot._PUBLISH_HALTED and not fr._queue,
          "publish_reel: kısıt bildiren (doğrulanmış) yayında Facebook'a koymuyor")
    setup(limit)
    try:
        bot.publish_reel("http://x/r.mp4", caption)
    except SystemExit:
        pass
    check(not fr._queue, "publish_reel: Instagram başarısızsa koymuyor")


def test_hata_mesajinda_token():
    # Graph hata MESAJI token'ı yankılayabilir (ör. "Malformed access token <token>")
    posted = fresh()
    graph({"me": err(190, message=f"Malformed access token {PAGE_TOKEN}")})
    out = run(posted)
    check(PAGE_TOKEN not in out, "Graph hata mesajındaki token konsola yazılmıyor")
    check(PAGE_TOKEN not in str(notes), "Graph hata mesajındaki token bildirime yazılmıyor")


def test_facebook_aciklamasi():
    line = fr.FB_FOLLOW_LINE
    atif = "🎞️ Videos by Coverr (coverr.co)\nFoto: A / Wikimedia Commons (CC BY 4.0) • Unsplash"
    src = ("Başlık\n\nGündemi kaçırmamak için @manset.otesi'ni takip et.\n\nGol kaydetti, kaydetmeyi unutmadı. "
           "Resmi açıklamalar için AFAD'ı takip edin.\n\nBu haberi görmesi gereken arkadaşına gönder.\n\n"
           f"{atif}\n\n@manset.otesi\n#gündem #haber")
    check(fr.facebook_caption(src) == (
        f"Başlık\n\n{line}\n\nGol kaydetti, kaydetmeyi unutmadı. Resmi açıklamalar için AFAD'ı takip edin.\n\n"
        f"Bu haberi görmesi gereken arkadaşına gönder.\n\n{atif}\n\n#gündem #haber"),
        "takip satırı sadeleşir, @hesap satırı silinir; haber, atıf ve etiketler kalır")
    ornekler = [
        "Önemli gelişmeleri kaçırmamak için @manset.otesi'yi takip et, gönderiyi kaydet.",
        "Bu haberi bilmesi gereken birine gönder; günün özeti için @manset.otesi'yi takip et.",
        "Günün önemli haberleri her gün 1 dakikada @manset.otesi'nde: takip et.",
        "Bunu bilmesi gereken birine gönder. Gündemi anlaşılır takip etmek için @manset.otesi.\nSpor tarafı için: @mansetotesispor",
        "Kaydet, hafta boyunca lazım olacak.\nTakvim için @manset.otesi'yi takip et.",
        "Skor, transfer ve puan durumu her gün @mansetotesispor'da: takip et.\n@mansetotesispor",
        "Maç sonuçları ve resmi haberler için kaydetmeyi unutma.",
    ]
    for o in ornekler:
        out = fr.facebook_caption(f"Başlık\n\n{o}\n\n#spor")
        check("@manset" not in out and "aydet" not in out and out.count(line) == 1, f"çağrı tek sade cümle: {o[:40]}")
    check(fr.facebook_caption("A\n\n@manset.otesi #gündem") == "A\n\n#gündem", "satır içi etiket korunur")
    fresh()
    fr.queue_reel(video(), "Haber.\n\n@manset.otesi")
    check(fr._queue[0]["caption"] == "Haber.", "kuyruğa Facebook kopyası girer")
    fr._queue.clear()


def main():
    test_facebook_aciklamasi()
    test_kapali()
    test_deneme_haftasi()
    test_basarili_akis()
    test_kullanici_tokeni()
    test_yanlis_sayfa()
    test_190_duraklatma()
    test_368_limit()
    test_bildirim_araligi_ve_diger_hata()
    test_red_yeniden_deneme()
    test_yayinla_zaman_asimi()
    test_token_sizmaz()
    test_yayinci_videosu()
    test_dry_run()
    test_gunluk_sinir_ve_sure()
    test_islem_hatasi()
    test_rapor_satiri()
    test_api_sayaci()
    test_publish_reel()
    test_hata_mesajinda_token()
    print("test_facebook_reels: tümü geçti")


if __name__ == "__main__":
    main()
