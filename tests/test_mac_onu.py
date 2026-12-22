"""Maç önü Story testleri (ağ yok, sahte ESPN). Çalıştır: python tests/test_mac_onu.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(os.environ.get("G4_OUT", tempfile.mkdtemp()))
os.chdir(tempfile.mkdtemp())

import match_preview as mp  # noqa: E402

bot = importlib.import_module("bot")
TR = timezone(timedelta(hours=3))


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


now = datetime(2026, 12, 20, 16, 30, tzinfo=TR)


def ev_json(i, home, away, start_utc, color_h="", color_a="", form_h=None, state="pre"):
    ch = {"homeAway": "home", "team": {"id": "1", "shortDisplayName": home, "displayName": home, "color": color_h}}
    ca = {"homeAway": "away", "team": {"id": "2", "shortDisplayName": away, "displayName": away, "color": color_a}}
    if form_h:
        ch["form"] = form_h
        ca["form"] = "LDWWL"
    return {"id": i, "date": start_utc, "competitions": [{
        "competitors": [ch, ca], "venue": {"fullName": "Rams Park"},
        "status": {"type": {"state": state}}}]}


# 19:30 TSİ = 16:30Z -> 3 saat sonra
payload = {"events": [
    ev_json("10", "Galatasaray", "Rizespor", "2026-12-20T16:30Z", "FDB913", "009A44", "WWDLW"),
    ev_json("11", "Kayserispor", "Konyaspor", "2026-12-20T16:30Z"),
    ev_json("12", "Fenerbahçe", "Antalyaspor", "2026-12-20T20:30Z"),
    ev_json("13", "Beşiktaş", "Sivasspor", "2026-12-20T12:00Z"),
]}


def fake_fetch(sport, lg, d):
    return payload if lg == "tur.1" else {}


data = {}
ev = mp.find_upcoming(now, data, bot.TURKISH_BIG_CLUBS, fetch=fake_fetch)
check(ev and ev["id"] == "10", "1-4 saat içindeki büyük maç seçildi")
check(ev["home_form"] == "G M B G G" and ev["away_form"] == "M G G B M", "form G/B/M çevrildi (en yeni sonda)")
# pencere dışı
check(mp.find_upcoming(now + timedelta(hours=2, minutes=30), {}, bot.TURKISH_BIG_CLUBS, fetch=fake_fetch) is None,
      "30 dk kala (pencere dışı) seçilmez")
check(mp.find_upcoming(now - timedelta(minutes=45), {}, bot.TURKISH_BIG_CLUBS, fetch=fake_fetch)["id"] == "10", "4 saate yakın seçilir")
check(mp.find_upcoming(now - timedelta(hours=9), {}, bot.TURKISH_BIG_CLUBS, fetch=fake_fetch) is None, "4 saatten uzak seçilmez")
check(mp.find_upcoming(now, {}, bot.TURKISH_BIG_CLUBS, fetch=fake_fetch)["id"] == "10", "büyük olmayan maç (Kayseri-Konya) atlanır")

# yayın + bir kez kilidi
calls = []
std = lambda _l: [{"pos": "1", "team": "Galatasaray", "pts": "40"}, {"pos": "9", "team": "Rizespor", "pts": "20"}]
ok = mp.try_publish(now, data, "20 Aralık 2026", OUT / "ornek_story.jpg", big_clubs=bot.TURKISH_BIG_CLUBS,
                    upload=lambda p: calls.append(p) or "http://x/y.jpg", publish=lambda u: True,
                    standings_fn=std, color_fn=bot.get_club_poster_color, fetch=fake_fetch)
check(ok and len(data["match_previews"]) == 1, "yayınlandı ve kilit yazıldı")
ok2 = mp.try_publish(now, data, "x", OUT / "b.jpg", big_clubs=bot.TURKISH_BIG_CLUBS, upload=lambda p: "u",
                     publish=lambda u: True, fetch=fake_fetch)
check(not ok2, "aynı maç ikinci kez yayınlanmaz")
d2 = {}
check(not mp.try_publish(now, d2, "x", OUT / "c.jpg", big_clubs=bot.TURKISH_BIG_CLUBS, upload=lambda p: "u",
                         publish=lambda u: False, fetch=fake_fetch) and not d2.get("match_previews"),
      "yayın başarısızsa kilit yazılmaz")
check(not mp.try_publish(now, {}, "x", OUT / "c.jpg", big_clubs=bot.TURKISH_BIG_CLUBS,
                         upload=lambda p: 1 / 0, publish=lambda u: True, fetch=fake_fetch), "hata sessizce False")
# 3 gün sonra temizlik
old = {"match_previews": {"eski": 1.0, "yeni": __import__("time").time()}}
mp.prune_state(old)
check(list(old["match_previews"]) == ["yeni"], "3 günden eski kayıt temizlendi")
# eksik veriyle kart (form/stat/sıra yok)
e2 = dict(ev, home_form="", away_form="", venue="")
mp.build_preview_story(e2, OUT / "eksik.jpg", "20 Aralık 2026", {})
from PIL import Image  # noqa: E402
check(Image.open(OUT / "eksik.jpg").size == (1080, 1920), "eksik veriyle 1080x1920 kart")
# uzun isim, Avrupa
e3 = dict(ev, home="Şanlıurfaspor Gençlik Spor Kulübü", away="Ğüçlü İğdır Öğrenci", league="ŞAMPİYONLAR LİGİ", league_code="uefa.champions")
mp.build_preview_story(e3, OUT / "uzun.jpg", "20 Aralık 2026", {"home": "3. SIRA • 30 PUAN"})
check(mp.tv_channel("ŞAMPİYONLAR LİGİ") == "TRT / tabii" and mp.tv_channel("SÜPER LİG") == "beIN Sports", "yayıncı eşlemesi")
print("TAMAM")
