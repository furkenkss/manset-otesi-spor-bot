"""Çizim Denetçisi + fotoğraftan çizim + maç sonu çizim Reels testleri (ağ yok, sahte Gemini/Cloudflare).
Çalıştır: python tests/test_cizim_denetcisi.py"""
import base64
import importlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

from PIL import Image, ImageDraw  # noqa: E402

import ai_illustration as ai  # noqa: E402
import cizim_denetcisi as cd  # noqa: E402


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def make_img(path, size=(900, 700), color=(30, 120, 60)):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, color)
    d = ImageDraw.Draw(im)
    for i in range(0, size[0], 40):
        d.line([(i, 0), (size[0] - i, size[1])], fill=(240, 240, 240), width=6)
    im.save(path, "JPEG")
    return Path(path)


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code = status
        self._p = payload or {}
        self.text = text or json.dumps(self._p)

    def json(self):
        return self._p


def gemini_json(obj):
    return Resp(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}]})


class FakeReq:
    """Gemini isteğini yakalar; sıradaki yanıtı döner."""
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        self.calls.append({"url": url, "json": json, "headers": headers})
        r = self.replies.pop(0) if self.replies else Resp(500)
        return r


os.environ["GEMINI_API_KEY"] = "test-key"
img = make_img("a.jpg")

# --- review_drawing: onay / ret / kapalı hata ---
fr = FakeReq([gemini_json({"approve": True, "issues": []})])
r = cd.review_drawing(img, "goal scene", requests_mod=fr)
check(r["approve"] is True and not r["fallback"], "temiz çizim onaylanır")
sent = fr.calls[0]["json"]["contents"][0]["parts"]
check(any("inline_data" in p for p in sent), "görsel Gemini'ye gönderilir")
check(len([p for p in sent if "inline_data" in p]) == 1 and "ORIGINAL PHOTO" not in sent[0]["text"],
      "kaynaksız denetimde tek görsel")
check("three stars" in sent[0]["text"] and "eyes" in sent[0]["text"] and "Hair, ears" in sent[0]["text"], "istem yıldız ve yüz kuralını içerir (saç/kulak serbest)")
check(fr.calls[0]["headers"]["x-goog-api-key"] == "test-key" and "key=" not in fr.calls[0]["url"], "anahtar başlıkta")

fr = FakeReq([gemini_json({"approve": False, "issues": ["solda üç yıldız var"]})])
r = cd.review_drawing(img, requests_mod=fr)
check(r["approve"] is False and "üç yıldız" in r["issues"][0], "yıldızlı çizim reddedilir")

fr = FakeReq([gemini_json({"approve": False, "issues": ["Beşiktaş forması mavi çizilmiş"]})])
r = cd.review_drawing(img, requests_mod=fr, source_path=p2 if False else make_img("src.jpg", color=(0, 0, 0)))
sent = fr.calls[0]["json"]["contents"][0]["parts"]
check(r["approve"] is False and len([p for p in sent if "inline_data" in p]) == 2 and "ORIGINAL PHOTO" in sent[0]["text"],
      "fotoğraftan çizimde kaynak foto da gönderilir, forma rengi karşılaştırılır")
check(cd.review_drawing(img, source_path="yok.jpg")["approve"] is False, "kaynak foto açılamazsa onay yok")
fr = FakeReq([gemini_json({"approve": "true"})])
check(cd.review_drawing(img, requests_mod=fr)["approve"] is False, "approve kesin true değilse onay yok")

fr = FakeReq([Resp(500), Resp(500), Resp(500)])
r = cd.review_drawing(img, requests_mod=fr)
check(r["approve"] is False and r["fallback"], "Gemini hata verirse çizim ONAYLANMAZ (kapalı hata)")

fr = FakeReq([Resp(200, {"candidates": [{"content": {"parts": [{"text": "bozuk json"}]}}]})])
check(cd.review_drawing(img, requests_mod=fr)["approve"] is False, "bozuk yanıtta onay yok")

os.environ["GEMINI_API_KEY"] = ""
check(cd.review_drawing(img)["approve"] is False, "anahtar yoksa onay yok")
os.environ["GEMINI_API_KEY"] = "test-key"

check(cd.review_drawing("yok.jpg")["approve"] is False, "açılamayan görsel onaylanmaz")

# --- review_source_photos: toplu eleme ---
p2 = make_img("b.jpg", color=(200, 10, 10))
p3 = make_img("c.jpg", color=(10, 10, 200))
fr = FakeReq([gemini_json({"photos": [{"index": 0, "ok": True, "reason": "maç anı"},
                                      {"index": 1, "ok": False, "reason": "kadro grafiği"}]})])
v = cd.review_source_photos([img, p2, p3], "BJK 3-0 RİZE", requests_mod=fr)
check(v[0]["ok"] and not v[1]["ok"] and not v[2]["ok"], "kaynak fotolar tek istekte elenir, yanıtsız olan RED")
check(len(fr.calls) == 1, "kaynak denetimi tek Gemini çağrısı")
fr = FakeReq([Resp(429), Resp(429), Resp(429)])
check(all(not x["ok"] for x in cd.review_source_photos([img, p2], requests_mod=fr)), "kaynak denetimi yapılamazsa hepsi RED")

# --- audit_drawings + istatistik ---
data = {}
fr = FakeReq([gemini_json({"approve": True}), gemini_json({"approve": False, "issues": ["fazla kol"]}),
              gemini_json({"approve": True})])
log = []
ps, cs = cd.audit_drawings([img, p2, p3], ["A", "B", "C"], data=data, requests_mod=fr, log=log)
check([p.name for p in ps] == ["a.jpg", "c.jpg"] and cs == ["A", "C"], "yalnız onaylı çizimler kalır")
day = list(data["cizim_denetcisi"])[0]
check(data["cizim_denetcisi"][day] == {"onay": 2, "red": 1} and len(log) == 3, "onay/red sayacı ve günlük")

# --- generate_scene_images denetçiden geçer ---
os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"] = "acc", "tok"
os.environ["AI_ILLUSTRATION"] = "1"  # üretimde kapalı; denetçi akışı açıkken sınanır
orig_cf, orig_audit = ai.cf_generate, cd.audit_drawings
ai.cf_generate = lambda prompt, out, **k: make_img(out) and True
seen = {}


def fake_audit(paths, caps, scenes=None, data=None, requests_mod=None, log=None):
    seen["scenes"] = scenes
    return paths[:1], caps[:1]


cd.audit_drawings = fake_audit
ps, cs = ai.generate_scene_images([("goal", "GOL"), ("crowd", "TRİBÜN"), ("save", "KURTARIŞ")], "Beşiktaş", "w1", {})
check(len(ps) == 1 and cs == ["GOL"], "sahne çizimleri denetçi onayına bağlı")
check(seen["scenes"] and "goalkeeper" in seen["scenes"][0], "denetçiye beklenen sahne bildirilir")
ai.cf_generate, cd.audit_drawings = orig_cf, orig_audit
check("no stars" in ai.STYLE and "no crests" in ai.STYLE, "çizim istemi yıldız/arma yasaklar")

# --- cf_photo_to_drawing: multipart, girdi < 512 ---
big = make_img("big.jpg", size=(2000, 1300))
out_png = io.BytesIO()
make_img("gen.jpg", size=(1024, 1024))
with open("gen.jpg", "rb") as f:
    gen_b64 = base64.b64encode(f.read()).decode()
calls = []


def fake_post(url, headers=None, files=None, timeout=None, **kw):
    calls.append({"url": url, "headers": headers, "files": files})
    return Resp(200, {"result": {"image": gen_b64}})


orig_post = ai.requests.post
ai.requests.post = fake_post
ok = ai.cf_photo_to_drawing(big, "out/d.jpg", "black and white for one team", seed=7)
ai.requests.post = orig_post
check(ok and Path("out/d.jpg").exists(), "fotoğraf çizime çevrilir")
c = calls[0]
check("flux-2-klein-4b" in c["url"] and "/accounts/acc/" in c["url"], "FLUX.2 klein 4B uç noktası")
fname, raw, mime = c["files"]["input_image_0"]
with Image.open(io.BytesIO(raw)) as im:
    check(max(im.size) < 512, f"girdi görseli 512'den küçük ({im.size})")
prompt = c["files"]["prompt"][1]
check("blank" in prompt and "stars" in prompt and "black and white" in prompt, "çevirme istemi: yüzsüz, yıldızsız, forma rengi")
check("tok" not in json.dumps(c["files"]["prompt"]), "token isteme yazılmaz")
check(c["files"]["seed"][1] == "7", "tohum gönderilir")

ai.requests.post = lambda *a, **k: Resp(400, text="bad acc tok")
check(ai.cf_photo_to_drawing(big, "out/e.jpg") is False, "CF hatasında False")
ai.requests.post = orig_post

# --- generate_photo_drawings: onaysız çizim düşer ---
orig_conv = ai.cf_photo_to_drawing
ai.cf_photo_to_drawing = lambda src, out, kits="", size=1024, seed=None: make_img(out) and True
verd = iter([True, False, False, True])
cd.audit_drawings = lambda paths, caps, scenes=None, data=None, requests_mod=None, log=None, sources=None: (
    (paths, caps) if (sources and next(verd)) else ([], []))
data = {}
pairs = ai.generate_photo_drawings([img, p2, p3], "Beşiktaş Rizespor", "w2", data, max_out=4, tries=2)
check([s.name for _d, s in pairs] == ["a.jpg", "c.jpg"], "fotoğraftan çizimde yalnız onaylılar kalır")
check(sum(data["ai_illustrations"].values()) == 4, "her deneme kotadan düşer (reddedilen foto 2 kez denendi)")
ai.cf_photo_to_drawing, cd.audit_drawings = orig_conv, orig_audit

# --- maç verisinden başlıklar ---
goals = [{"minute": "74'", "player": "Rafa Silva", "tag": ""},
         {"minute": "44'", "player": "C. Immobile", "tag": " (pen.)"},
         {"minute": "50'", "player": "Gedson Fernandes", "tag": ""}]
caps = ai.match_captions(goals, "3", "0", 4)
check(caps == ["44' PENALTI IMMOBİLE", "50' GOL GEDSON FERNANDES", "74' GOL RAFA SİLVA", "MAÇ SONU 3-0"],
      f"gol dakikası/oyuncu sıralı, son kare skor: {caps}")
caps = ai.match_captions(goals, 3, 0, 2)
check(caps == ["44' PENALTI IMMOBİLE", "MAÇ SONU 3-0"], "panel azsa ilk gol + skor")
check(ai.match_captions([], "0", "0", 4) == ["GOLSÜZ BİTTİ", "MAÇ SONU 0-0"], "golsüz maç")
check(ai.match_captions([{"minute": "12'", "player": "X", "tag": " (k.k.)"}], 1, 0, 3)[0] == "12' KENDİ KALESİNE X",
      "kendi kalesine gol")
check("GÜNCEL HABER" not in str(ai.classify_news_scenes("Galatasaray'da gol sevinci", "Transfer imza")),
      "dolgu başlığı 'GÜNCEL HABER' kalktı")

# --- bot: maç sonu çizim Reels'i önce denenir, olmazsa maç akışı ---
os.environ.setdefault("IG_USER_ID", "1")
os.environ.setdefault("IG_ACCESS_TOKEN", "x")
bot = importlib.import_module("bot")
ev = {"tr_date": "2026-12-20", "home": "Besiktas", "away": "Rizespor", "home_score": "3", "away_score": "0",
      "start_ts": 1_000_000.0, "id": "1"}
published = []
bot.publish_reel = lambda url, cap, **kw: published.append(cap) or True
bot.push_reel_to_github = lambda: "https://x/reel.mp4"
bot.build_match_drawing_reel = lambda *a, **k: True
data = {}
res = bot._publish_match_end_reel(ev, "tur.1", "SÜPER LİG", "Beşiktaş", "Rizespor", goals, [], (1, 2, 3),
                                  "20.12.2026", "MS | cap", data)
check(res is True and published == ["MS | cap"], "çizim Reels'i hazırsa o yayınlanır")
check("2026-12-20|tur.1|Besiktas|Rizespor" in data["video_matches_done"], "aynı maçın akış videosu ayrıca çıkmaz")

bot.build_match_drawing_reel = lambda *a, **k: False
bot.video_reels.render_data_reel = lambda *a, **k: None
check(bot._publish_match_end_reel(ev, "tur.1", "SÜPER LİG", "Beşiktaş", "Rizespor", goals, [], (1, 2, 3),
                                  "20.12.2026", "MS", {}) is None, "çizim yoksa eski yola (akış videosu/kart) dönülür")

# --- haber eşleştirme ---
importlib.reload(bot)
bot._MATCH_RSS_CACHE[:] = [
    {"title": "Beşiktaş, Rizespor'u 3-0 yendi", "summary": "", "link": "https://ntv/1", "source": "NTV",
     "image_url": "https://ntv/1.jpg", "pub_ts": 1_000_000.0 + 7200},
    {"title": "Beşiktaş - Rizespor maç özeti", "summary": "", "link": "https://beinsports.com.tr/x", "source": "A Spor",
     "image_url": "", "pub_ts": 1_000_000.0 + 7300},
    {"title": "Beşiktaş Rizespor eski haber", "summary": "", "link": "https://a/2", "source": "AA",
     "image_url": "", "pub_ts": 1_000_000.0 - 3600},
    {"title": "Fenerbahçe kazandı", "summary": "", "link": "https://a/3", "source": "AA", "image_url": "",
     "pub_ts": 1_000_000.0 + 3600},
]
arts = bot.find_match_articles(ev, "Beşiktaş", "Çaykur Rizespor")
check([a["link"] for a in arts] == ["https://ntv/1"], "yalnız maçtan sonraki, beIN olmayan, iki takımı anan haber")
check(bot._team_token("Çaykur Rizespor") == "rizespor" and bot._team_token("Beşiktaş") == "besiktas", "takım anahtarı")

# --- bot.build_match_drawing_reel uçtan uca (sahte foto/çizim, gerçek ffmpeg) ---
bot.DRY_RUN = True
photos = [make_img(f"ph{i}.jpg", color=(20 * i, 90, 40)) for i in range(4)]
bot.collect_match_photos = lambda *a, **k: photos
cd.review_source_photos = lambda paths, ctx="", requests_mod=None: [
    {"ok": i != 1, "reason": "test"} for i in range(len(paths))]
ai.generate_photo_drawings = lambda good, text, work, data, audit_log=None, max_out=4: [
    (make_img(Path(work) / f"d{i}.jpg", size=(1024, 1024), color=(200, 60 + 40 * i, 30)), g)
    for i, g in enumerate(good[:max_out])]
card = make_img("latest_post.jpg", size=(1080, 1350), color=(10, 20, 40))
os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"], os.environ["GEMINI_API_KEY"] = "a", "b", "c"
ok = bot.build_match_drawing_reel(ev, "Beşiktaş", "Rizespor", goals, (232, 185, 60), {}, final_card=card)
check(ok and bot.OUTPUT_REEL.exists() and bot.OUTPUT_REEL.stat().st_size > 10000, "maç sonu çizim Reels'i üretildi")
check(list(Path("dryrun_out").glob("cizim_once_sonra_*.jpg")) and list(Path("dryrun_out").glob("cizim_denetcisi_*.json")),
      "deneme modunda önce/sonra ve denetçi kararları yazılır")
ai.generate_photo_drawings = lambda *a, **k: [(photos[0], photos[0])]
check(bot.build_match_drawing_reel(ev, "Beşiktaş", "Rizespor", goals, (1, 2, 3), {}) is False,
      "onaylı çizim 2'den azsa çizim Reels'i yok")
os.environ["GEMINI_API_KEY"] = ""
check(bot.build_match_drawing_reel(ev, "Beşiktaş", "Rizespor", goals, (1, 2, 3), {}) is False,
      "Gemini anahtarı yoksa (denetim yapılamaz) çizim Reels'i yok")

bot.DRY_RUN = False
check(bot.run_match_drawing_demo(None, "", {}) is False, "deneme komutu gerçek modda çalışmaz")
print("\nTüm çizim denetçisi testleri geçti.")
