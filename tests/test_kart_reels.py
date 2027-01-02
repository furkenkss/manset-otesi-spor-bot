"""Post/Carousel -> Reels testleri (sahte Instagram, gerçek ffmpeg). Çalıştır: python3 tests/test_kart_reels.py"""
import json, os, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
os.environ.pop("FREESOUND_API_KEY", None)
os.environ["TEMA"] = "0"  # özel gün çerçevesi görsel adreslerini değiştirir (tests/test_tema.py ayrı)
import bot, account_guard, post_reels, son_denetim, video_reels  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

TMP = Path(tempfile.mkdtemp())
os.chdir(TMP)
NOW = datetime.now(timezone(timedelta(hours=3)))


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def card(name):
    im = Image.new("RGB", (1080, 1350), (10, 20, 40))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1079, 1349), outline=(255, 0, 0), width=14)
    d.rectangle((100, 200, 980, 600), fill=(240, 240, 240))
    im.save(TMP / name, quality=95)
    return TMP / name


class R:
    def __init__(self, payload, status=200):
        self.status_code, self._p, self.text = status, payload, json.dumps(payload)

    def json(self):
        return self._p


sent, gates = [], []


def post(url, **kw):
    sent.append(kw.get("data") or {})
    return R({"id": f"c{len(sent)}"})


def gate(kind, caption="", urls=None, default=None):
    gates.append((kind, len(urls or [])))
    son_denetim._passes += 1
    return caption


bot.requests.post = post
bot.requests.get = lambda url, **kw: R({"status_code": "FINISHED", "data": []})
bot.time.sleep = lambda *_: None
account_guard.pace_before_publish = lambda *a, **k: None
if hasattr(account_guard, "warmup_blocks_publish"):
    account_guard.warmup_blocks_publish = lambda *a, **k: False
bot.run_management_board_review = lambda **k: {"approved": True, "log": []}
bot.run_post_publish_team = lambda **k: {"mert": {}, "critical_issues": []}
bot.send_ops_notification = lambda *a, **k: None
bot._final_gate = gate
bot.DRY_RUN = False
bot.GITHUB_REPOSITORY = "o/r"
bot.push_reel_to_github = lambda: "https://x/reel.mp4"
if hasattr(bot, "editor_audit_published_post"):
    bot.editor_audit_published_post = lambda *a, **k: None
if hasattr(bot, "facebook_reels"):
    bot.facebook_reels.queue_reel = lambda *a, **k: True
CARDS = [card(f"s{i}.jpg") for i in range(3)]
URLS = [f"https://x/{i}.jpg" for i in range(3)]
bot._HOSTED_LOCAL_PATHS.update(dict(zip(URLS, CARDS)))


def reset(paused=False):
    sent.clear()
    gates.clear()
    data = {"daily_counts": {}}
    account_guard.bind(data, TMP / "posted.json")
    account_guard._last_publish_mono = 0
    son_denetim.bind(data, lambda d: None)
    son_denetim.begin()
    if hasattr(bot, "PUBLISH_HALT"):
        bot.PUBLISH_HALT["on"] = False
    bot._PUBLISH_HALTED = False
    if paused:
        account_guard.record_feed_pause("post_publish")
    return data


N = [0]


def cap():
    N[0] += 1
    return f"Test haber açıklaması numara {N[0]} burada\n\n@hesap #gündem"


def main():
    data = reset()
    check(bot.publish_feed_post(URLS[0], cap()) is True, "tek Post akış açıkken de yayınlanır")
    check([d.get("media_type") for d in sent if d.get("media_type")] == ["REELS"] and not any("image_url" in d for d in sent),
          "tek Post Reels olarak gider")
    check(gates == [("post", 1)], "son denetim kartın kendisini okur")
    info = video_reels.probe_media(bot.OUTPUT_REEL)
    check(abs(info["duration"] - post_reels.CARD_SEC) < 0.3 and info["audio"], "kart videosu ~10 sn, müzikli")
    check([e[1] for e in data["account_guard"]["log"]] == ["feed"] and not data["daily_counts"],
          "hesap koruma akış yayını sayar, Reels sayacına dokunulmaz")

    data = reset(paused=True)
    check(bot.publish_feed_post(URLS[0], cap()) is True, "duraklatmada tek Post Reels olarak çıkar")
    sent.clear()
    gates.clear()
    son_denetim.begin()
    check(bool(bot.publish_carousel_post(URLS, cap())), "duraklatmada carousel slayt videosu olur")
    check(gates == [("carousel", 3)] and [d.get("media_type") for d in sent if d.get("media_type")] == ["REELS"],
          "bütün slaytlar denetlenir, REELS gider")
    info = video_reels.probe_media(bot.OUTPUT_REEL)
    check(abs(info["duration"] - post_reels.duration_for(3)) < 0.3, "slayt videosu süresi")

    reset()
    bot.publish_carousel_post(URLS, cap())
    check([d.get("media_type") for d in sent if d.get("media_type")] == ["REELS"], "akış açıkken de carousel video olur")

    # Satır kutusu taşıyan liste kartı: animasyonlu, 2 sayfa tek videoda
    import kart_anim
    pages = []
    for i in range(2):
        with Image.open(CARDS[i]) as im:
            im.save(TMP / f"liste{i}.jpg", quality=95, comment=kart_anim.comment([(100, 200, 981, 601)]))
        pages.append(TMP / f"liste{i}.jpg")
    check(kart_anim.boxes(pages[0]) == [(100, 200, 981, 601)] and not kart_anim.boxes(CARDS[0]), "satır kutuları karttan okunur")
    post_reels.render(pages, TMP / "liste.mp4", profile="sport", synth_wav_fn=bot._video_synth_wav)
    info = video_reels.probe_media(TMP / "liste.mp4")
    want = kart_anim.plan([0, 1], post_reels.FADE_SEC)[2]  # ilk sayfanın ilk satırı baştan yerinde
    check(abs(info["duration"] - want) < 0.3 and want >= 7, "animasyonlu 2 sayfalık liste videosu")
    # Maç listesi Story'si: sayfalar tek videoda; video üretilemezse sabit görsel
    reset()
    real_media, bot.publish_media = bot.publish_media, lambda path, repo, **k: "https://x/story.mp4"
    if hasattr(bot, "with_video"):
        check(bot.publish_story(bot.with_video(URLS[0], pages)) == "video", "liste Story'si video olarak yayınlanır")
        check(sent[0].get("media_type") == "STORIES" and sent[0].get("video_url") == "https://x/story.mp4",
              "Story videosu video_url ile gider")
        check(gates == [("story", 2)], "videodaki bütün sayfalar denetlenir")
        check(video_reels.probe_media(bot.STORY_VIDEO)["duration"] <= 60, "Story videosu 60 sn'yi aşmaz")
        reset()
        check(bot.publish_story(bot.with_video(URLS[0], [TMP / "yok.jpg"])) is True and sent[0].get("image_url") == URLS[0],
              "video yoksa sabit Story")
    bot.publish_media = real_media
    real = post_reels.render
    post_reels.render = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ffmpeg yok"))
    reset()
    check(bot.publish_feed_post(URLS[0], cap()) is True and any("image_url" in d for d in sent),
          "video üretilemezse akış açıkken eski tek Post")
    reset(paused=True)
    check(bot.publish_feed_post(URLS[0], cap()) is False and not sent, "video üretilemezse duraklatmada atlanır")

    def special(d):
        d.setdefault("special_days", {}).setdefault("g", []).append("kart")
        bot.publish_carousel_post(URLS, cap())
        return True

    data = reset(paused=True)
    son_denetim.run_special(special, data)
    check(not data.get("special_days") and not sent, "atlanan özel paylaşımın 'yapıldı' işareti geri alınır")
    post_reels.render = real
    reset(paused=True)
    check(post_reels.kaydir("Kaydır", "İzle") == "İzle", "duraklatmada kart metni 'kaydır' demez")
    reset()
    check(post_reels.kaydir("Kaydır", "İzle") == "İzle", "carousel hep video: kaydır yazmaz")
    print("TÜM TESTLER GEÇTİ")


if __name__ == "__main__":
    main()
