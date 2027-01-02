"""TikTok videosunu Telegram'a gönderme testleri (sahte requests). Çalıştır: python3 tests/test_tiktok_telegram.py"""
import contextlib, io, json, os, re, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cronjob_sync  # noqa: E402
import shorts_content  # noqa: E402
import shorts_oyun  # noqa: E402
import tiktok_telegram as tt  # noqa: E402

NOW = datetime(2026, 12, 22, 15, 5, tzinfo=timezone.utc)
calls, status = [], {"sendVideo": 200, "sendMessage": 200}


class R:
    def __init__(self, code):
        self.status_code = code


def fake_post(url, data=None, files=None, timeout=None):
    method = url.rsplit("/", 1)[1]
    calls.append((method, data))
    return R(status[method])


def main():
    tmp = Path(tempfile.mkdtemp())
    tt.HISTORY_PATH = tmp / "h.json"
    # Logo denemesi (2.01.2027): sırayla bir logolu bir logosuz; logo oyunları hep logolu, kural anlatımı sayılmaz
    day, hist, seen = datetime(2027, 1, 2, tzinfo=tt.TR), [], []
    for t in ("common", "logoquiz", "career", "rules", "blind"):
        item = {"type": t, "key": t + ":x"}
        seen.append(tt.with_logo(item, hist))
        hist += [m for m in [tt.logo_mark(item, f"Başlık: {t}\nmetin", hist, day)] if m]
    assert seen == [True, True, False, True, True], seen
    assert hist[0] == "logo:2027-01-02:evet:common:Başlık: common" and len(hist) == 4
    assert "logoquiz" in tt.KINDS and tt.with_logo({"type": "memory"}, hist)
    tt.LOGO_TEST, tt.KINDS = False, tuple(k for k in tt.KINDS if k != "logoquiz")  # aşağısı eski, logosuz düzen
    tt.requests.post = fake_post
    os.environ.update(TELEGRAM_BOT_TOKEN="SECRET123", TELEGRAM_CHAT_ID="42")

    # Kaynaktaki içerik kutusu (x 60-1020, y 80-1560) TikTok'un açık bıraktığı alana sığar
    k = tt.SCALE_W / tt.W
    assert tt.SAFE["left"] <= tt.OFF_X + 60 * k and tt.OFF_X + 1020 * k <= tt.SAFE["right"]
    assert tt.SAFE["top"] <= tt.OFF_Y + 80 * k and tt.OFF_Y + 1560 * k <= tt.SAFE["bottom"]
    assert abs(tt.SCALE_H / tt.H - k) < .002

    # Açıklama: her türde en çok 5 etiket, tekrarsız; kariyer açıklaması cevabı vermez
    for item in (shorts_oyun.pick_career([]), shorts_oyun.pick_sim([], NOW)):
        cap = tt.build_caption(item)
        tags = re.findall(r"#\w+", cap)
        assert 1 <= len(tags) <= 5 and len({t.lower() for t in tags}) == len(tags), cap
        if item["type"] == "career":
            assert item["name"].lower() not in cap.lower()
    many = {"title": "a", "description": "b", "cta": "c", "hashtags": [f"#t{i}" for i in range(9)] + ["#T1"]}
    assert len(re.findall(r"#\w+", tt.build_caption(many))) == 5

    assert tt.slot_key("1503", NOW) == "slot:2026-12-22:1503"
    assert tt.slot_key("1503", datetime(2026, 12, 23, 1, 0, tzinfo=timezone.utc)) == "slot:2026-12-22:1503"
    assert tt.main(["--slot", "2599"]) == 2

    # Üretim sahte: gönderim, kilit ve hata davranışı
    shorts_oyun.build = lambda item, out: Path(out).write_bytes(b"x") and str(out)
    tt.fit_for_tiktok = lambda src, dst, **kw: Path(dst).write_bytes(b"y") and str(dst)
    voiced_items = []

    def fake_voice(src, item, dst):
        voiced_items.append(item["type"])
        Path(dst).write_bytes(b"v")
        return True
    tt.tiktok_ozgun.add_voice = fake_voice
    audits, verdicts = [], []

    def fake_audit(video, meta, item, history=()):
        audits.append((meta, list(history)))
        ok = verdicts.pop(0) if verdicts else True
        return {"ok": ok, "issues": [] if ok else ["yazı kesik"], "vision": True, "sha": "x"}
    tt.shorts_denetim.audit = fake_audit
    status["sendVideo"] = 500
    assert tt.main(["--slot", "1503"]) == 1 and not tt.HISTORY_PATH.exists()  # gitmeyen video kullanılmış sayılmaz
    status["sendVideo"] = 200
    calls.clear()
    assert tt.main(["--slot", "1503"]) == 0
    assert [c[0] for c in calls] == ["sendVideo", "sendMessage"]
    hist = shorts_content.load_history(tt.HISTORY_PATH)
    assert len(hist) == 2 and hist[1].startswith("slot:")
    calls.clear()
    assert tt.main(["--slot", "1503"]) == 0 and not calls  # aynı slot ikinci kez gitmez
    assert tt.main([]) == 0 and len(shorts_content.load_history(tt.HISTORY_PATH)) == 3  # elle: kilit yok, içerik farklı
    status["sendMessage"] = 500  # açıklama gitmese de video gittiği için tekrarlanmaz
    assert tt.main([]) == 0 and len(shorts_content.load_history(tt.HISTORY_PATH)) == 4
    calls.clear()
    assert tt.main(["--dry-run", str(tmp / "d")]) == 0 and not calls and (tmp / "d" / "tiktok_aciklama.txt").exists()
    # Özgünlük: logo bilmecesi TikTok'a gelmez, her videoya yorum eklenir, açıklamada yapay zekâ ses notu olur
    assert "logoquiz" not in tt.KINDS and voiced_items and "logoquiz" not in voiced_items
    assert tt.tiktok_ozgun.AI_VOICE_NOTE in (tmp / "d" / "tiktok_aciklama.txt").read_text(encoding="utf-8")
    assert tt.tiktok_ozgun.AI_VOICE_NOTE not in tt.build_caption(shorts_oyun.pick_career([]))
    # Örnek gönderimi: deneme notuyla Telegram'a gider, geçmişe yazılmaz
    status["sendMessage"] = 200
    before = shorts_content.load_history(tt.HISTORY_PATH)
    assert tt.main(["--dry-run", str(tmp / "o"), "--ornek"]) == 0
    assert [c[0] for c in calls] == ["sendVideo", "sendMessage"] and "Deneme örneği" in calls[0][1]["caption"], calls
    assert shorts_content.load_history(tt.HISTORY_PATH) == before
    calls.clear()

    # Denetim: reddedilen video gitmez, başka içerik denenir; üçü de geçmezse yalnız uyarı gider, kilit yazılmaz
    status["sendMessage"] = 200
    before = shorts_content.load_history(tt.HISTORY_PATH)
    audits.clear()
    verdicts[:] = [False, True]
    assert tt.main([]) == 0 and len(audits) == 2 and audits[0][0]["key"] != audits[1][0]["key"]
    after = shorts_content.load_history(tt.HISTORY_PATH)
    assert audits[1][0]["key"] in after and audits[0][0]["key"] not in after and audits[1][1] == before
    assert [c[0] for c in calls] == ["sendVideo", "sendMessage"]
    calls.clear()
    notes = []
    tt.shorts_denetim.notify = notes.append
    verdicts[:] = [False] * 3
    assert tt.main(["--slot", "0001"]) == 1 and not calls and len(notes) == 1 and "yazı kesik" in notes[0]
    assert shorts_content.load_history(tt.HISTORY_PATH) == after

    def boom(*a, **k):
        raise RuntimeError("Max retries for url: /botSECRET123/sendVideo")
    tt.requests.post = boom
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert not tt.send(tmp / "d" / "tiktok.mp4", "x")
    assert "SECRET123" not in buf.getvalue()

    # Günlük gönderim Shorts iş akışında: TikTok'un kendi saati yok, yükleme adımından sonra çağrılır
    assert cronjob_sync.parse_workflow(ROOT / ".github/workflows/tiktok_telegram.yml") == []
    wf = (ROOT / ".github/workflows/youtube_shorts_bot.yml").read_text(encoding="utf-8")
    assert len(cronjob_sync.parse_workflow(ROOT / ".github/workflows/youtube_shorts_bot.yml")) == 5
    assert wf.index("yt_uploader.py --video") < wf.index("--short shorts_meta.json --slot-key") < wf.index("git add")

    # Shorts'un TikTok hâli
    import shorts_generator as sg
    tt.requests.post = fake_post
    calls.clear()
    verdicts.clear()
    rendered = []

    def fake_render(kind, item, out):
        rendered.append((kind, item["key"], shorts_oyun._NO_LOGOS, sg.ALLOW_EDGE))
        sg.last_voice = "gemini"
        Path(out).write_bytes(b"r")
    sg.render = fake_render
    shorts_content.HISTORY_PATH = tmp / "shorts.json"
    tt.HISTORY_PATH = tmp / "h2.json"
    quiz = {**shorts_content.pick_quiz([])}
    path = tmp / "meta.json"

    def short(kind, item, slot):
        path.write_text(json.dumps({"kind": kind, "item": item}), encoding="utf-8")
        assert tt.main(["--short", str(path), "--slot-key", slot]) == 0
        return shorts_content.load_history(tt.HISTORY_PATH)
    hist = short("quiz", quiz, "slot:2026-12-23:1807")
    assert rendered == [("quiz", quiz["key"], True, False)] and hist == [quiz["key"], "slot:2026-12-23:1807"]
    cap = calls[1][1]["text"]
    assert cap.startswith(quiz["question"]) and "#Shorts" not in cap and tt.tiktok_ozgun.AI_VOICE_NOTE in cap
    assert quiz["options"][quiz["correct_index"]] not in cap.replace(quiz["question"], "")
    n = len(calls)
    assert short("quiz", quiz, "slot:2026-12-23:1807") == hist and len(calls) == n  # aynı tur ikinci kez gitmez
    career = shorts_oyun.pick_career([])
    hist = short("game", career, "slot:2026-12-23:1623")
    assert career["key"] in hist
    # TikTok'a gitmiş futbolcu ve logo bilmecesi yerine kariyer dışı yeni oyun gider; YouTube'a çıkmış derbi seçilmez
    sim = shorts_oyun.pick_sim([], datetime.now(tt.TR))
    shorts_content.mark_used(sim["key"], path=shorts_content.HISTORY_PATH)
    for item in (career, {"type": "logoquiz", "key": "logoquiz:x"}):
        before = len(hist)
        hist = short("game", item, "")
        assert len(hist) == before + 1 and hist[-1].split(":")[0] in ("sim", "race", "common", "value") and hist[-1] != sim["key"], hist
    assert tt.already_sent({"type": "race", "key": "race:2026-12-24:tur.1:16"}, ["race:2026-12-23:tur.1:16"], NOW)
    assert not tt.already_sent({"type": "race", "key": "race:2026-12-24:tur.1:18"}, ["race:2026-12-23:tur.1:16"], NOW)
    # Geçmiş: gitmemiş olan gider, gitmiş/bilinmeyen atlanır
    calls.clear()
    other = next(c["id"] for c in shorts_oyun.load_careers() if "career:" + c["id"] not in hist)
    assert tt.main(["--gecmis", f"career:{other},{career['key']},quiz:yok"]) == 0
    assert [c[0] for c in calls] == ["sendVideo", "sendMessage"]
    assert shorts_content.load_history(tt.HISTORY_PATH)[-1] == "career:" + other
    print("test_tiktok_telegram: tümü geçti")


if __name__ == "__main__":
    main()
