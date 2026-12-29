"""Acil şerit testi (ağ yok; iki repoda aynı dosya): yol verme, kayıt birleştirme, çift paylaşım önlemi, tarayıcı ve
workflow ayarları. Çalıştır: python tests/test_acil.py"""
import copy
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import acil  # noqa: E402
import acil_tarama as at  # noqa: E402

os.environ.update(GITHUB_TOKEN="x", GITHUB_REPOSITORY="o/r", GITHUB_RUN_ID="1", GITHUB_WORKFLOW_REF="o/r/.github/workflows/bot.yml@refs/heads/main")
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
CLOCK = [time.time()]
acil.time = type("T", (), {"time": staticmethod(lambda: CLOCK[0])})
slept = []


def fake_sleep(s):
    slept.append(s)
    CLOCK[0] += s


def run(title, status, end=0.0, rid=2):
    return {"id": rid, "display_title": title, "status": status, "updated_at": iso(end or CLOCK[0])}


def setup(data, urgent=False):
    os.environ["ACIL"] = "1" if urgent else "0"
    slept.clear()
    acil.bind(data)


BASE = {"urls": ["a"], "today_items": [], "posted_scores": [], "daily_counts": {"g": {"reels": 3, "breaking": 0}}, "last_breaking_iso": "",
        "account_guard": {"log": []}, "score_retries": {"m": 1}}

# 1) Acil tur yoksa normal tur hiç beklemez
data = copy.deepcopy(BASE)
setup(data)
acil._gh_get = lambda path, params=None: {"workflow_runs": [run("Bot", "in_progress"), run("ACİL • reel", "completed", CLOCK[0] - 9999)]}
assert acil.before_publish("X", sleep=fake_sleep) and not slept

# 2) Acil tur sürüyorsa bekler, kaydını alır, 8 dk arayı korur
data = copy.deepcopy(BASE)
setup(data)
urls = data["urls"]  # başka yerde tutulan başvuru bozulmamalı
data["urls"].append("bizim")
data["daily_counts"]["g"]["reels"] = 4
data["score_retries"].pop("m")
polls, END = [0], CLOCK[0] + 45


def gh(path, params=None):
    polls[0] += 1
    return {"workflow_runs": [run("ACİL • breaking", "in_progress" if polls[0] < 4 else "completed", END)]}


remote = copy.deepcopy(BASE)
remote["urls"].append("acil")
remote["posted_scores"].append("s")
remote["last_breaking_iso"] = "2026-12-22T21:00:00"
remote["daily_counts"]["g"]["breaking"] = 1
acil._gh_get, acil.fetch_remote = gh, lambda: (remote["account_guard"]["log"].append([CLOCK[0] - 60, "feed"]), remote)[1]
assert acil.before_publish("X", sleep=fake_sleep)
assert slept[:3] == [15, 15, 15] and 400 < slept[3] <= 420, slept
assert data["urls"] is urls and urls == ["a", "bizim", "acil"], urls
assert data["daily_counts"]["g"] == {"reels": 4, "breaking": 1} and data["posted_scores"] == ["s"]
assert data["last_breaking_iso"].startswith("2026") and "m" not in data["score_retries"]
assert acil.before_publish("X", sleep=fake_sleep) and len(slept) == 4, "ikinci yayında yeniden beklememeli"

# 3) Acil turun paylaştığı haber normal turda yeniden çıkmaz; başka haber çıkar
same = lambda t, s, items: any(set(t.split()) & set(i["title"].split()) for i in items)  # noqa: E731
data = copy.deepcopy(BASE)
setup(data)
remote = copy.deepcopy(BASE)
remote["today_items"].append({"title": "Merkez faiz"})
acil._gh_get, acil.fetch_remote = (lambda p, q=None: {"workflow_runs": [run("ACİL • econ_flash", "completed")]}), lambda: remote
assert not acil.before_publish("", {"title": "faiz kararı"}, lambda: [], same, sleep=fake_sleep) and acil.duplicate()
assert acil.before_publish("", {"title": "hava durumu"}, lambda: [], same, sleep=fake_sleep) and not acil.duplicate()

# 4) Acil tur beklemez; normal turun commit edilmemiş paylaşımını Instagram'dan görür; kendi paylaşımını tekrar saymaz
data = copy.deepcopy(BASE)
setup(data, urgent=True)
acil._gh_get = lambda *a: 1 / 0
cap = "MS | Fenerbahçe 2-1 Erzincanspor (Türkiye Kupası)\n\nGoller"
media = lambda age, c=cap: lambda: [{"caption": c, "timestamp": iso(CLOCK[0] - age).replace("Z", "+0000")}]  # noqa: E731
assert not acil.before_publish(cap, None, media(200), None, sleep=fake_sleep) and acil.duplicate()
assert acil.before_publish(cap.replace("2-1", "3-1"), None, media(200), None, sleep=fake_sleep), "farklı skor farklı içerik"
assert acil.before_publish(cap, None, media(9999), None, sleep=fake_sleep) and not slept, "eski gönderi karışmaz"
assert acil.before_publish("Başka bir haber başlığı", None, media(10), None, sleep=fake_sleep) and 60 < slept[-1] <= 66
acil.note_published(cap)
assert acil.before_publish(cap, {"title": "faiz"}, media(200), same, sleep=fake_sleep)

# 5) GitHub'a ulaşılamazsa normal yayın durmaz; takılan acil tur en çok 12 dk beklenir
data = copy.deepcopy(BASE)
setup(data)
assert acil.before_publish("X", sleep=fake_sleep) and not slept
acil._gh_get = lambda p, q=None: {"workflow_runs": [run("ACİL • reel", "in_progress")]}
assert acil.before_publish("X", sleep=fake_sleep) and sum(slept) == acil.MAX_WAIT_SEC

# 5b) Açıklamasız Story: diğer şerit bu tur sürerken aynı maçı kaydettiyse durur (24.12.2026: Trabzonspor iki kez)
M = "2026-12-24|Türkiye Kupası|Trabzonspor|Sebat Spor"
data = copy.deepcopy(BASE)
setup(data)
remote = copy.deepcopy(BASE)
remote["posted_scores"].append(M)
acil._gh_get, acil.fetch_remote = (lambda p, q=None: {"workflow_runs": [run("ACİL • breaking", "completed")]}), lambda: remote
acil.claim("posted_scores", M, str.lower)
assert not acil.before_publish("", sleep=fake_sleep) and acil.duplicate() and M in data["posted_scores"]
acil.claim()
assert acil.before_publish("", sleep=fake_sleep) and not acil.duplicate(), "bırakılan kayıt başka yayını durdurmaz"
data = copy.deepcopy(remote)  # tur başında zaten kayıtlıysa karar çağıranındır (yeniden deneme), kapı karışmaz
setup(data)
acil.claim("posted_scores", M, str.lower)
assert acil.before_publish("", sleep=fake_sleep)

# 6) Workflow: iki şerit, bekleyen iptal edilmez, ad eşleşir
wf = next(p for p in (ROOT / ".github/workflows/spor_bot.yml", ROOT / ".github/workflows/instagram_news_bot.yml") if p.exists())
text = wf.read_text(encoding="utf-8")
assert re.search(r"^run-name: .*'ACİL • \{0\}'", text, re.M) and "  queue: max\n  cancel-in-progress: false" in text
assert re.search(r"group: .*inputs\.slot == ''\) && '[\w-]+-acil' \|\|", text) and "actions: read" in text and " ACIL: " in text
assert at.TITLE_BREAKING.startswith(acil.TITLE_PREFIX)

# 7) Tarayıcı: iki kaynaklı kesin haber; soru, iddia, tek kaynak ve eski haber sayılmaz
now = time.time()
it = lambda s, t, tier=1, age=5: {"source": s, "tier": tier, "title": t, "summary": "", "pub_ts": now - age * 60}  # noqa: E731
A, B = "Ankara'da kar nedeniyle okullar tatil edildi", "Ankara'da okullar tatil: Kar yağışı etkili oldu"
assert at.find_big_news([it("AA", A), it("Sabah", B, 2)], now, "haber")
for bad in ([it("AA", A)], [it("AA", A), it("AA", B)], [it("X", A, 2), it("Y", B, 2)], [it("AA", A, age=90), it("NTV", B, age=90)],
            [it("AA", "Ankara'da okullar tatil mi, kar tatili var mı?"), it("NTV", B)]):
    assert not at.find_big_news(bad, now, "haber"), bad
assert at.find_big_news([it("AA", "Malatya'da 5,6 büyüklüğünde deprem meydana geldi")], now, "haber")
assert at.find_big_news([it("AA", "Malatya'da 4,1 büyüklüğünde deprem meydana geldi")], now, "haber")  # 29.12.2026: 4,0+ hemen
assert not at.find_big_news([it("AA", "Malatya'da 3,5 büyüklüğünde deprem meydana geldi")], now, "haber")
assert at.find_big_news([it("AA", "Trabzonspor'da teknik direktör Fatih Tekke istifa etti"), it("Fotomaç", "Fatih Tekke Trabzonspor'dan istifa etti", 2)], now, "spor")
assert at.already_shared({"today_items": [{"title": A}]}, [B])

now_tr = datetime.now(at.TR_TZ).replace(hour=21, minute=0)
assert at.news_limit({"last_breaking_iso": (now_tr - timedelta(minutes=20)).isoformat()}, now_tr)
assert at.news_limit({"daily_counts": {f"{now_tr:%Y-%m-%d}": {"breaking": 4}}}, now_tr) and not at.news_limit({}, now_tr)
assert at.blocked_reason({"account_guard": {"cooldown_until": now_tr.timestamp() + 60}}, now_tr) and not at.blocked_reason({}, now_tr)


# 8) Biten maç: ESPN + Maçkolik, yalnız dört büyükler, yalnız biten; kaydı varsa yeniden başlatılmaz
class R:
    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d


def get(url, params=None, **kw):
    start = now_tr - timedelta(hours=2)
    if "mackolik" in url:
        if params["matchDate"] != f"{now_tr:%Y-%m-%d}":
            return R({"data": {}})
        m = lambda h, a, st: {"competitionId": "k", "state": st, "mstUtc": start.timestamp() * 1000, "homeTeam": {"name": h}, "awayTeam": {"name": a}}  # noqa: E731
        return R({"data": {"competitions": {"k": {"id": "k", "name": "Ziraat Türkiye Kupası", "country": {"name": "Türkiye"}}},
                           "matches": {"1": m("Fenerbahçe", "Erzincanspor", "post"), "2": m("Beşiktaş", "X", "live"), "3": m("Y", "Z", "post")}}})
    if "uefa.europa/" not in url or params["dates"] != f"{now_tr:%Y%m%d}":
        return R({"events": []})
    return R({"events": [{"date": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "competitions": [{
        "status": {"type": {"state": "post", "completed": True}},
        "competitors": [{"homeAway": "home", "team": {"displayName": "Besiktas"}}, {"homeAway": "away", "team": {"displayName": "Lyon"}}]}]}]})


ms = at.finished_matches(now_tr, get)
assert [m["home"] for m in ms] == ["Besiktas", "Fenerbahçe"], ms
assert at.match_shared({"posted_scores": [f"{now_tr:%Y-%m-%d}|uefa.europa|Beşiktaş|Lyon"]}, ms[0])
assert at.match_shared({"posted_scores": [f"{now_tr:%Y-%m-%d}|Türkiye Kupası|Fenerbahçe|Erzincanspor"]}, ms[1])
assert not at.match_shared({"posted_scores": [f"{now_tr:%Y-%m-%d}|tur.1|Galatasaray|Rize"]}, ms[1])

# 9) bot.py bağlantısı: tekrar çıkarsa hiçbir Meta yayını yapılmaz ve tur sıradaki haberle sürebilir (turn_lost)
os.environ.update(IG_USER_ID="1", IG_ACCESS_TOKEN="t", DRY_RUN="0")
import bot  # noqa: E402

posts = []
bot.requests.post = lambda *a, **k: posts.append(a)
real_gate, bot.acil.before_publish = acil.before_publish, lambda *a, **k: False
bot.son_denetim.begin()
assert bot._final_gate("reel", "Başlık") is None and bot.son_denetim.turn_lost() and not bot.son_denetim.repair_article({"title": "x"})
saved = []
bot.save_posted = saved.append
bot.account_guard.pace_before_publish = lambda *a: None
bot.son_denetim._passes = 1
os.environ["ACIL"] = "0"
try:
    bot._post_media_publish("1")
    raise AssertionError("yayın durmalıydı")
except SystemExit as exc:
    assert exc.code == 0 and saved
assert not posts
# 9b) Maç sonucu kartı: acil tur Story'yi çıkarmışsa normal tur ikinci kez çıkarmaz (uçtan uca)
if hasattr(bot, "try_instant_big_club_score_card"):
    from types import SimpleNamespace
    now_tr = datetime(2026, 12, 24, 20, 48, tzinfo=at.TR_TZ)
    ev = {"state": "post", "tr_date": "2026-12-24", "home": "Trabzonspor", "away": "Sebat Spor", "home_score": 4,
          "away_score": 1, "id": "1", "note": "", "goals": []}
    other = {"posted_scores": ["2026-12-24|Türkiye Kupası|Trabzonspor|Sebat Spor"]}
    keep = {n: getattr(bot, n) for n in ("_cup_score_events", "fetch_espn_scoreboard", "_result_window_ok", "bein_enrich_cup_event",
                                        "fetch_match_stats", "mackolik_details", "takim_logo", "mackolik_drawing_caps",
                                        "_publish_match_end_reel", "publish_feed_post", "upload_to_imgbb", "story_from_post",
                                        "publish_story", "write_step_summary", "get_dynamic_accent")}
    import sports_cards  # noqa: E402
    card, sports_cards.build_match_result_card = sports_cards.build_match_result_card, lambda *a, **k: None
    bot.acil.before_publish = real_gate
    bot._cup_score_events = lambda n: {"Türkiye Kupası": [dict(ev)]}
    bot.fetch_espn_scoreboard = lambda *a: []
    bot._result_window_ok = lambda *a: True
    bot.bein_enrich_cup_event = lambda e: e
    bot.fetch_match_stats = bot.mackolik_details = lambda *a: []
    bot.takim_logo = SimpleNamespace(pair=lambda *a: None)
    bot.mackolik_drawing_caps = lambda *a: []
    bot._publish_match_end_reel = lambda *a, **k: None
    bot.upload_to_imgbb = lambda *a: "u"
    bot.story_from_post = bot.write_step_summary = lambda *a, **k: None
    bot.get_dynamic_accent = lambda *a: (0, 0, 0)
    stories = []
    bot.publish_feed_post = lambda u, c: bot._acil_gate(c) and False  # akış kartı son denetimde engellendi
    bot.publish_story = lambda u: bot._acil_gate("") and not stories.append(u)
    for urgent_published, expected in ((True, 0), (False, 1)):
        data = {"posted_scores": [], "daily_counts": {"2026-12-24": {}}}
        setup(data)
        del stories[:]
        CLOCK[0] += 3600
        remote = other if urgent_published else {"posted_scores": []}
        acil._gh_get = lambda p, q=None: {"workflow_runs": [run("ACİL • breaking", "completed")]}
        acil.fetch_remote = lambda: copy.deepcopy(remote)
        bot._latest_media = lambda: []
        bot.try_instant_big_club_score_card(now_tr, data, "24.12.2026 • 20:48 TSİ")
        assert len(stories) == expected and len(data["posted_scores"]) == 1, (stories, data["posted_scores"])
        assert acil._claim is None
    for n, v in keep.items():
        setattr(bot, n, v)
    sports_cards.build_match_result_card = card
    bot.acil.before_publish = lambda *a, **k: False
# 10) Richarlison (23.12.2026): CNN Türk saati 3 saat ileri olduğu için bot tek kaynak görmüştü; tarayıcının bulgusu bota geçer
f = at.fix_clock([now + 175 * 60, now + 100 * 60, now - 5 * 60, 0.0], now)
assert [round((now - x) / 60) for x in f[:3]] == [5, 80, 185] and f[3] == 0.0
assert at.fix_clock([now + 170 * 60, now - 60], now) == [now - 10 * 60, now - 60], "tek ileri damga yalnız kendisi düzelir"
assert at.fix_clock([now - 60, now + 60], now) == [now - 60, now + 60]
R1, R2 = "Trabzonspor'da Richarlison imzayı attı!", "Richarlison imzayı attı! İşte Trabzonspor'un yeni transferinin sözleşme süresi ve maliyeti..."
hit = at.find_big_news([it("CNN Türk Spor", R1), it("AjansSpor", R2, 2)], now, "spor")
assert hit
cand = lambda t, tier=2, age=5: {"source": "AjansSpor", "tier": tier, "title": t, "summary": "", "link": "", "age_minutes": age, "corroborations": 1, "trusted_corroborations": 0}  # noqa: E731
bot.enrich_summary_from_url = lambda link, s, **k: s
os.environ["ACIL_HABER"] = ""
assert bot.pick_breaking_article([cand(R2)]) == (None, False), "tarayıcı bulgusu yoksa tek kaynak yetmez"
import json  # noqa: E402
sent, runs = [], []


def gh_api(method, url, token, **kw):
    if method == "POST":
        sent.append(kw["json"]["inputs"])
    return type("X", (), {"status_code": 204, "raise_for_status": lambda s: None, "json": lambda s: {"workflow_runs": [
        {"display_title": at.TITLE_BREAKING, "created_at": iso(now - m * 60)} for m in runs]}})()


at._gh = gh_api
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
start = lambda: at.start_bot("spor", R1, at.NEWS_RETRY_MIN, False, now, hit)  # noqa: E731
assert start()
for runs, ok in (([5], False), ([20], True), ([20, 40, 60], False), ([80, 100, 120], True)):
    assert start() is ok, runs
os.environ["ACIL_HABER"] = sent[0]["acil_haber"]
art, major = bot.pick_breaking_article([cand("Fenerbahçe kupada rakibini farklı yendi"), cand(R2)])
assert art["title"] == R2 and major and art["corroborations"] == 2 and art["trusted_corroborations"] == 1
assert bot.pick_breaking_article([cand("Fenerbahçe kupada rakibini farklı yendi")]) == (None, False)
os.environ["ACIL_HABER"] = json.dumps({"titles": [R1], "sources": ["AjansSpor"]})
assert bot.pick_breaking_article([cand(R2)]) == (None, False)
assert "ACIL_HABER: ${{ inputs.acil_haber }}" in text and "      acil_haber:" in text
# 11) Yalnız genel sözcükler ortaksa ayrı haber sayılır; kişi adı ortaksa aynı haber
import editorial_team as et  # noqa: E402
G = "Barış Göktürk, Fenerbahçe'deki görevlerinden istifa etti! Sebeplerini tek tek açıkladı"
assert not et.is_same_topic_within_24h(G, ["İbrahim Hacıosmanoğlu, istifa etmek için tek şartını açıkladı"])[0]
assert et.is_same_topic_within_24h(G, ["Fenerbahçe Başkan Vekili Göktürk, görevinden istifa etti"])[0]
print("test_acil: TAMAM")
