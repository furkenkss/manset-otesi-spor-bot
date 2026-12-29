"""Story "profildeki son gönderide" yönlendirmesi yalnız gönderi yayındaysa çıkar. Çalıştır: python3 tests/test_story_yonlendirme.py"""
import os, re, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(os.environ.get("STORY_OUT", tempfile.mkdtemp()))
os.chdir(tempfile.mkdtemp())
import bot, sports_cards  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

TEAMS = [("76ers", "Hornets"), ("Knicks", "Cavaliers"), ("Kings", "Magic"), ("Trail Blazers", "Nets"), ("Bulls", "Heat"),
         ("Suns", "Timberwolves"), ("Rockets", "Spurs"), ("Lakers", "Jazz"), ("Celtics", "Pacers"), ("Bucks", "Pistons"),
         ("Hawks", "Raptors"), ("Grizzlies", "Pelicans"), ("Nuggets", "Clippers"), ("Warriors", "Mavericks"), ("Thunder", "Wizards")]
EVENTS = [{"id": str(i), "state": "post", "away": a, "home": h, "away_abbr": a[:3].upper(), "home_abbr": h[:3].upper(),
           "away_score": str(96 + i), "home_score": str(107 - i % 3), "away_color": "1d428a", "home_color": "00788c",
           "status_detail": "Final/OT" if i == 3 else "Final"} for i, (a, h) in enumerate(TEAMS)]

# Karta yazılan metinleri ve alt sınırlarını topla
texts, _orig = [], ImageDraw.ImageDraw.text
def _spy(self, xy, text, *a, **k):
    texts.append((str(text), self.textbbox(xy, text, font=k.get("font"), anchor=k.get("anchor"))))
    return _orig(self, xy, text, *a, **k)
ImageDraw.ImageDraw.text = _spy
REDIRECT = re.compile(r"son gönderi|yeni post|profil", re.I)
def redirected():
    return any(REDIRECT.search(t) for t, _ in texts)

# 1) Ayna Story: yazı yalnız post_live=True iken
Image.new("RGB", (1080, 1350)).save("p.jpg")
for live in (True, False):
    texts.clear()
    bot.story_from_post(Path("p.jpg"), Path("s.jpg"), note="MAÇ SONUCU", post_live=live)
    assert redirected() is live
print("OK  ayna Story yönlendirmesi gönderiye bağlı")

# 2) Gönderisiz NBA Story'si: her maç kartta, yönlendirme ve sayfa numarası yok, yanıt kutusu alanı boş
HL = {"name": "Alperen Şengün", "team": "Houston Rockets • 36 dk", "line": "28 SAYI • 12 RİB • 11 AST", "color": "ce1141"}
for n in (1, 4, 10, 15):
    for hl in (None, HL):
        texts.clear()
        f = OUT / f"nba_{n}_{'hl' if hl else 'x'}.jpg"
        sports_cards.build_nba_results_story(bot._nba_card_games(EVENTS[:n]), f, "22.12.2026 • 13:39 TSİ", f"Dün gece • {n} maç", highlight=hl)
        assert Image.open(f).size == (1080, 1920)
        written = {t for t, _ in texts}
        assert all(a in written and h in written for a, h in TEAMS[:n]), n
        assert not redirected() and not any(re.fullmatch(r".*\d/\d", t) for t in written)
        assert max(b[3] for _, b in texts) < 1720
print("OK  NBA Story'si 1-15 maçı eksiksiz gösterir")

# 3) Uçtan uca: sabah gönderisi çıkmamışken Story turu
bot.fetch_espn_scoreboard = lambda sport, lg, day: EVENTS[:10] if lg == "nba" else []
bot.fetch_nba_player_line = lambda *a, **k: None
bot.upload_to_imgbb = lambda p: "https://x/s.jpg"
bot.save_posted = lambda d: None
bot.write_step_summary = lambda *a, **k: None
src = (ROOT / "bot.py").read_text(encoding="utf-8")
now = datetime(2026, 12, 22, 13, 39, tzinfo=timezone(timedelta(hours=3)))
bot.sports_history.build_next_story = lambda *a, **k: None
for ok in (True, False):
    bot.publish_story = lambda url: ok
    data = {"daily_counts": {"2026-12-22": {"stories": 2}}, "special_days": {"2026-12-22": ["original_am", "matchday"]}}
    texts.clear()
    assert bot.try_special_post_or_story("story", now, data, "22.12.2026 • 13:39 TSİ") is True
    assert "nba_results" in data["special_days"]["2026-12-22"] and not redirected()
    assert {"76ers", "Pistons"} <= {t for t, _ in texts}   # ilk ve onuncu maç
    assert data["daily_counts"]["2026-12-22"]["stories"] == (3 if ok else 2)
print("OK  Story turu: yönlendirme yok, sayaç yalnız yayında artar")

# 3b) Program listeleri akışa gitmez: post turu hiçbir şey yayınlamaz, Story turu yalnız Story yayınlar
sent = []
bot.publish_story = lambda url: sent.append("story") or True
bot.publish_feed_post = bot.publish_carousel_post = bot.publish_reel = lambda *a, **k: sent.append("akış") or True
bot.fetch_espn_scoreboard = lambda sport, lg, day: [dict(e, state="pre", tr_time="21:00") for e in EVENTS[:10]] if lg == "nba" else []
for mode, out in (("post", []), ("story", ["story"])):
    sent.clear()
    data = {"daily_counts": {}, "special_days": {"2026-12-22": ["original_am", "matchday"]}}
    bot.try_special_post_or_story(mode, now.replace(hour=19), data, "22.12.2026 • 19:03 TSİ")
    assert sent == out and ("nba_fixture_night" in data["special_days"]["2026-12-22"]) is bool(out), (mode, sent)
print("OK  NBA fikstürü yalnız Story")

# 4) Gönderi varlığını iddia eden her Story metni yayın sonucuna bağlı
for line in src.splitlines():
    if "Yeni post yayında" in line and not line.strip().startswith("#"):
        assert "if _p_ok else" in line, line
print("OK  'Yeni post yayında' metinleri yayın sonucuna bağlı")
