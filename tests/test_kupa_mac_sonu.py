"""Türkiye Kupası anlık maç sonu: penaltıyla biten maçta kazanan, Türkçe hashtag, ilk yarı/penaltı ayrıntı paneli,
çizim Reels'i (skor başlıklı), çizim olmazsa kart (maç akışı videosu yok); beIN'den golcüler ve ilk yarı yedeği
(tests/veri: 22.12.2026 gerçek beIN fikstür ve Kasımpaşa 5-3 Malatya Yeşilyurtspor olayları).
Ağ yok (Maçkolik/ESPN/Instagram sahte). Çalıştır: python3 tests/test_kupa_mac_sonu.py"""
import importlib
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

bot = importlib.import_module("bot")
import sports_cards
import tr_names


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


# --- Sonuç satırı
v = sports_cards.result_verdict
check(v("Trabzonspor", "Samsunspor", 1, 1, {"home": 4, "away": 3}) == "TRABZONSPOR PENALTILARLA KAZANDI", "penaltı: ev sahibi")
check(v("Fenerbahçe", "Beşiktaş", 0, 0, {"home": "2", "away": "4"}) == "BEŞİKTAŞ PENALTILARLA KAZANDI", "penaltı: deplasman (metin sayı)")
check(v("Galatasaray", "Göztepe", 2, 2, None) == "BERABERE", "penaltısız beraberlik")
check(v("Galatasaray", "Göztepe", 2, 2, {}) == "BERABERE", "boş penaltı")
check(v("Galatasaray", "Göztepe", 3, 1, {"home": 4, "away": 3}) == "GALATASARAY KAZANDI", "normal sürede galibiyet penaltıya bakmaz")

# --- Türkçe küçük harf
check(tr_names.tr_lower("ZİRAAT TÜRKİYE KUPASI") == "ziraat türkiye kupası", "tr_lower İ/I")

# --- Maçkolik ayrıntıları
check(bot._mackolik_pair({"home": 1, "away": 0}) == (1, 0) and bot._mackolik_pair("2-1") == (2, 1), "skor alanı okunur")
check(bot._mackolik_pair(None) is None and bot._mackolik_pair({"home": None}) is None, "boş skor alanı None")
d = bot.mackolik_details({"home_score": "1", "away_score": "1", "ht": {"home": 0, "away": 1}, "pen": {"home": 4, "away": 3}})
check(d == [("İlk yarı", "0-1"), ("Maç sonu", "1-1"), ("Penaltılar", "4-3")], f"ayrıntı satırları ({d})")
check(bot.mackolik_details({"home_score": "2", "away_score": "0"}) == [], "yalnız maç sonu varsa panel yok")
c = bot.mackolik_drawing_caps({"home_score": "1", "away_score": "1", "ht": {"home": 0, "away": 1},
                               "pen": {"home": 4, "away": 3}}, "ZİRAAT TÜRKİYE KUPASI")
check(c == ["TÜRKİYE KUPASI", "İLK YARI 0-1", "MAÇ SONU 1-1", "PENALTILAR 4-3"], f"çizim başlıkları ({c})")
out = Path("ayrinti.jpg")
sports_cards.build_match_result_card("Trabzonspor", "Samsunspor", 1, 1, "ZİRAAT TÜRKİYE KUPASI", "22.12.2026", out,
                                     pen={"home": 4, "away": 3}, details=d)
from PIL import Image
check(Image.open(out).size == (1080, 1350), "ayrıntı panelli kart üretildi")

# --- beIN: fikstür, eşleştirme, goller (gerçek veri)
import json
VERI = ROOT / "tests" / "veri"
FIKSTUR = json.loads((VERI / "bein_kupa_fikstur.json").read_text(encoding="utf-8"))
OLAYLAR = json.loads((VERI / "bein_olaylar_1521537.json").read_text(encoding="utf-8"))
FIKSTUR_HTML = ('<html><script id="__NEXT_DATA__" type="application/json">'
                + json.dumps({"props": {"pageProps": {"data": FIKSTUR}}}, ensure_ascii=False) + "</script></html>")
fx = bot.bein_cup_fixtures(FIKSTUR_HTML)
check(len(fx) == 16, f"beIN fikstüründen 16 maç ({len(fx)})")
check(bot.bein_cup_fixtures("<html>Yükleniyor...</html>") == [], "veri yoksa boş liste")
_ts = lambda hh, mm: datetime(2026, 12, 22, hh, mm, tzinfo=bot.TR_TZ).timestamp()
f = bot.bein_find_match(fx, {"home": "Kasımpaşa", "away": "Yeşilyurt SK", "start_ts": _ts(16, 30)})
check(f and f["id"] == 1521537, "Maçkolik adı farklı rakip: ev sahibi adı ve saatle eşleşti")
f = bot.bein_find_match(fx, {"home": "Fenerbahçe", "away": "Erzincanspor", "start_ts": _ts(20, 30)})
check(f and f["id"] == 1521533, "Fenerbahçe maçı eşleşti")
check(bot.bein_find_match(fx, {"home": "Fenerbahçe", "away": "Erzincanspor", "start_ts": _ts(18, 30)}) is None,
      "saat tutmazsa eşleşme yok")
goals, ht = bot.bein_goals(OLAYLAR["Data"], "5", "3")
check(ht == (1, 0), f"ilk yarı beIN'den 1-0 ({ht})")
check(len(goals) == 8 and goals[0]["minute"] == "9'" and goals[0]["player"] == "Claudio Winck", "goller sıralı, ilk gol 9'")
check(goals[-1]["minute"] == "90+4'", f"uzatma dakikası 90+4' ({goals[-1]['minute']})")
own = [g for g in goals if g["own_goal"]]
check(len(own) == 1 and own[0]["team_id"] == "home" and own[0]["player"] == "Mert Göze", "kendi kalesine gol ev sahibine")
check(bot.bein_goals(OLAYLAR["Data"], "4", "3") == ([], None), "skoru tutmayan gol listesi kullanılmaz")

# --- Gerçek yol: try_instant_big_club_score_card, Kupa maçı (Maçkolik), yayın sahte
start = datetime(2026, 12, 22, 20, 30, tzinfo=bot.TR_TZ)
m = {"label": "Türkiye Kupası", "home": "Trabzonspor", "away": "Samsunspor", "home_score": "1", "away_score": "1",
     "tr_date": "2026-12-22", "tr_time": "20:30", "state": "post", "substate": "", "pen": {"home": "4", "away": "3"},
     "ht": {"home": 0, "away": 1}}
ev = dict(m, start_ts=start.timestamp(), id="", home_id="", goals=[], note=bot.mackolik_pen_note(m))
got = {}


class _Resp:
    def __init__(self, code, text="", data=None):
        self.status_code, self.text, self._d = code, text, data

    def json(self):
        return self._d


bein_on = [False]


def _fake_get(url, *a, **k):
    if not bein_on[0]:
        return _Resp(404)
    if url == bot.BEIN_CUP_FIXTURE_URL:
        return _Resp(200, FIKSTUR_HTML)
    if url == bot.BEIN_MATCH_EVENTS_URL.format(1521533):
        return _Resp(200, data=OLAYLAR)
    return _Resp(404)


bot.requests.get = _fake_get
bot._cup_score_events = lambda now_tr: {"Türkiye Kupası": [ev]}
bot.fetch_espn_scoreboard = lambda *a, **k: []
bot.upload_to_imgbb = lambda p, *a, **k: str(p)
bot.save_posted = lambda d: None
bot._feed_paused = lambda: False
bot._quiz_score = lambda *a, **k: None
bot.write_step_summary = lambda *a, **k: None
bot.takim_logo.pair = lambda *a, **k: None


def _no_video(fn, out, **k):  # video üretilemezse kart Post'una dönülür
    got["video"] = k
    return None


_real_render, _real_story = bot.video_reels.render_data_reel, bot.publish_story
bot.video_reels.render_data_reel = _no_video
drawing_ok = [False]


def _drawing(*a, **k):
    got["caps"] = k.get("caps_override")
    return drawing_ok[0]


bot.build_match_drawing_reel = _drawing
bot.push_reel_to_github = lambda *a, **k: "reel-url"
bot.shorts_telegram.send_reel_for_shorts = lambda *a, **k: None


def _reel(url, caption, *a, **k):
    got["reel_caption"] = caption
    return True


bot.publish_reel = _reel
_orig_card = sports_cards.build_match_result_card


def _card(*a, **k):
    got["pen"] = k.get("pen")
    return _orig_card(*a, **k)


sports_cards.build_match_result_card = _card


def _post(url, caption, *a, **k):
    got["caption"] = caption
    shutil.copy(url, "kart.jpg")
    return True


bot.publish_feed_post = _post
bot.publish_story = lambda url, *a, **k: True
data = {"daily_counts": {"2026-12-22": {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}}, "posted_scores": []}
ok = bot.try_instant_big_club_score_card(datetime(2026, 12, 22, 23, 5, tzinfo=bot.TR_TZ), data, "22.12.2026 23:05")
check(ok is True, "Kupa maçı anlık maç sonu kartıyla yayın yoluna girdi")
check(got.get("pen") == {"home": "4", "away": "3"}, "penaltı sonucu karta geçti")
check(got["video"]["verdict"] == "TRABZONSPOR PENALTILARLA KAZANDI" and got["video"]["details"] == d, "Kupa maçında da animasyonlu video denendi")
check(got.get("caps") == ["TÜRKİYE KUPASI", "İLK YARI 0-1", "MAÇ SONU 1-1", "PENALTILAR 4-3"], "çizim Reels'i skor başlıklarıyla denendi")
check("İlk yarı: 0-1" in got.get("caption", "") and got["caption"].count("Penaltılar") == 1, "açıklamada ilk yarı, penaltı bir kez")
check("Penaltılar: 4-3" in got.get("caption", ""), "açıklamada penaltı sonucu")
check("#ziraattürkiyekupası" in got.get("caption", ""), "hashtag Türkçe: #ziraattürkiyekupası")
check(data["posted_scores"] == ["2026-12-22|Türkiye Kupası|Trabzonspor|Samsunspor"], "maç tek kez işaretlendi")
check(Path("kart.jpg").exists(), "kart üretildi")
data2 = dict(data, daily_counts={"2026-12-22": {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}})
check(bot.try_instant_big_club_score_card(datetime(2026, 12, 22, 23, 30, tzinfo=bot.TR_TZ), data2, "22.12.2026 23:30") is False,
      "aynı maç ikinci kez paylaşılmaz")
# Çizim Reels'i üretilirse kart Post'u yerine Reels yayınlanır
got.clear()
drawing_ok[0] = True
data3 = {"daily_counts": {"2026-12-22": {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}}, "posted_scores": []}
ok = bot.try_instant_big_club_score_card(datetime(2026, 12, 22, 23, 5, tzinfo=bot.TR_TZ), data3, "22.12.2026 23:05")
check(ok is True and "reel_caption" in got and "caption" not in got, "çizim Reels'i yayınlandı, kart Post'u çıkmadı")
check(data3["posted_scores"] == ["2026-12-22|Türkiye Kupası|Trabzonspor|Samsunspor"], "Reels sonrası maç işaretlendi")
# beIN golcüleri: Fenerbahçe maçı (olaylar 5-3 maçınınki), Maçkolik ilk yarıyı vermedi
got.clear()
drawing_ok[0] = False
bein_on[0] = True
start_fb = datetime(2026, 12, 22, 20, 30, tzinfo=bot.TR_TZ)
fb = {"label": "Türkiye Kupası", "home": "Fenerbahçe", "away": "Erzincanspor", "home_score": "5", "away_score": "3",
      "tr_date": "2026-12-22", "tr_time": "20:30", "state": "post", "substate": "", "pen": None, "ht": None}
fb = dict(fb, start_ts=start_fb.timestamp(), id="", home_id="", goals=[], note="")
bot._cup_score_events = lambda now_tr: {"Türkiye Kupası": [fb]}
data4 = {"daily_counts": {"2026-12-22": {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}}, "posted_scores": []}
ok = bot.try_instant_big_club_score_card(datetime(2026, 12, 22, 22, 40, tzinfo=bot.TR_TZ), data4, "22.12.2026 22:40")
check(ok is True, "beIN verili Kupa maçı yayın yoluna girdi")
check("Goller: 9' Claudio Winck" in got.get("caption", ""), "açıklamada beIN golcüleri")
check("İlk yarı: 1-0" in got.get("caption", ""), "ilk yarı Maçkolik'te yokken beIN'den geldi")
check(got.get("caps") is None, "golcü varken çizim Reels'i gol başlıklarını kullanır")
check(Path("kart.jpg").exists(), "golcülü kart üretildi")
shutil.copy("kart.jpg", "/tmp/kupa_bein_kart.jpg")
# Uçtan uca: gerçek video üretimi; gönderi Reels'i ve aynı görüntüden Story videosu yayına gider (ağ sahte)
bot.video_reels.render_data_reel = _real_render
bot.publish_reel = _reel
bot.publish_story = _real_story
bot.GITHUB_REPOSITORY = "x/y"
bot.publish_media = lambda p, *a, **k: f"url:{Path(p).name}"
bot.time.sleep = lambda *a: None
gated, sent = [], []
bot._final_gate = lambda kind, caption="", image_urls=None, default=None, **k: gated.append((kind, image_urls)) or caption
bot._pre_publish_gate = lambda *a, **k: True
bot._post_media_publish = lambda *a, **k: _Resp(200, data={"id": "1"})
bot.ig_check_response = lambda r, *a, **k: {"id": "1"}
bot.requests.post = lambda url, *a, **k: sent.append(k.get("data") or {}) or _Resp(200, data={"id": "1"})
bot.run_management_board_review = lambda *a, **k: {"approved": True, "log": []}
bot.wait_for_container = lambda *a, **k: True
got.clear()
data5 = {"daily_counts": {"2026-12-22": {"reels": 0, "posts": 0, "stories": 0, "breaking": 0}}, "posted_scores": []}
ok = bot.try_instant_big_club_score_card(datetime(2026, 12, 22, 22, 40, tzinfo=bot.TR_TZ), data5, "22.12.2026 22:40")
check(ok is True and "reel_caption" in got and "caption" not in got, "maç sonu videolu Reels olarak çıktı")
check(Path("mac_sonu_story.mp4").exists() and Path("mac_sonu_story.jpg").exists(), "Story videosu ve son karesi hazır")
check(any(d.get("video_url") == "url:mac_sonu_story.mp4" and d.get("media_type") == "STORIES" for d in sent),
      f"Story video olarak gönderildi ({sent})")
check([k for k, _ in gated].count("story") == 1, "Story son denetimden geçti")
shutil.copy("mac_sonu_story.jpg", "/tmp/kupa_bein_story.jpg")
print("Tüm Kupa maç sonu testleri geçti.")
