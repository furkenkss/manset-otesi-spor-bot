"""Türkiye Kupası anlık maç sonu: penaltıyla biten maçta kazanan, Türkçe hashtag, ilk yarı/penaltı ayrıntı paneli,
çizim Reels'i (skor başlıklı), çizim olmazsa kart (maç akışı videosu yok).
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

# --- Gerçek yol: try_instant_big_club_score_card, Kupa maçı (Maçkolik), yayın sahte
start = datetime(2026, 12, 22, 20, 30, tzinfo=bot.TR_TZ)
m = {"label": "Türkiye Kupası", "home": "Trabzonspor", "away": "Samsunspor", "home_score": "1", "away_score": "1",
     "tr_date": "2026-12-22", "tr_time": "20:30", "state": "post", "substate": "", "pen": {"home": "4", "away": "3"},
     "ht": {"home": 0, "away": 1}}
ev = dict(m, start_ts=start.timestamp(), id="", home_id="", goals=[], note=bot.mackolik_pen_note(m))
got = {}
bot._cup_score_events = lambda now_tr: {"Türkiye Kupası": [ev]}
bot.fetch_espn_scoreboard = lambda *a, **k: []
bot.upload_to_imgbb = lambda p, *a, **k: str(p)
bot.save_posted = lambda d: None
bot._feed_paused = lambda: False
bot._quiz_score = lambda *a, **k: None
bot.write_step_summary = lambda *a, **k: None
bot.takim_logo.pair = lambda *a, **k: None


def _no_flow(*a, **k):
    raise AssertionError("Kupa maçında maç akışı videosu üretilmemeli (gol verisi yok)")


bot.video_reels.render_data_reel = _no_flow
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
print("Tüm Kupa maç sonu testleri geçti.")
