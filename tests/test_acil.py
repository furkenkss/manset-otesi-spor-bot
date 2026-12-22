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
assert not at.find_big_news([it("AA", "Malatya'da 4,1 büyüklüğünde deprem meydana geldi")], now, "haber")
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
bot.acil.before_publish = lambda *a, **k: False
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
print("test_acil: TAMAM")
