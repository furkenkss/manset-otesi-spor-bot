"""Sporda Tarihte Bugün testleri (ağ yok, sahte requests). Çalıştır: python tests/test_tarihte_bugun.py"""
import importlib
import io
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

from PIL import Image  # noqa: E402

import sports_history as sh  # noqa: E402


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


events = sh.load_events()
by_id = {e["id"]: e for e in events}
check(len(events) >= 60, f"arşivde {len(events)} olay var")
check(len(by_id) == len(events), "olay kimlikleri benzersiz")
for e in events:
    m, d = (int(x) for x in e["md"].split("-"))
    datetime(int(e["year"]), m, d)  # geçersiz tarih varsa patlar
check(True, "tüm tarihler geçerli")

# --- Her olay kesilmeden çizilebiliyor (fotoğraflı ve fotoğrafsız)
photo = Image.new("RGB", (1600, 1000), (40, 90, 60))
for e in events:
    sh.render_story(e, "today", Path("t.jpg"), photo=photo, credit="Fotoğraf: Ad Soyad / Wikimedia Commons (CC BY 4.0)", index=3, total=3)
    sh.render_story(e, "today", Path("t.jpg"), photo=None)
im = Image.open("t.jpg")
check(im.size == (1080, 1920), "Story boyutu 1080x1920")
long_ev = dict(by_id["tr-hirvatistan-2008"], detail="çok uzun " * 80)
try:
    sh.render_story(long_ev, "today", Path("t.jpg"))
    check(False, "sığmayan metin reddedilmeli")
except ValueError:
    check(True, "sığmayan metin kesilmiyor, reddediliyor")

# --- Seçim: tam gün eşleşmesi, Türk sporu önce
plan = sh.plan_for_day(events, datetime(2027, 6, 18, 8), {})
check([p["kind"] for p in plan] == ["today"] * len(plan) and len(plan) == 2, "18 Haziran: 2 olay, TARİHTE BUGÜN")
check({p["id"] for p in plan} == {"tr-japonya-2002", "tr-gurcistan-2024"}, "18 Haziran olayları doğru")
check(sh.plan_for_day(events, datetime(2026, 12, 20, 8), {}) == [], "20 Aralık: bugün olay yok, yakın günün olayı çıkmaz")
check([p["id"] for p in sh.plan_for_day(events, datetime(2026, 12, 29, 8), {"pele-anma-2022": "2026-12-22"})] == ["pele-anma-2022"],
      "yanlış günde gösterilmiş olay kendi gününde yine çıkar")
old = {"sports_history": {"day": "2026-12-24", "plan": [{"id": "wc-final-2022", "kind": "week"}], "done": []}}
check(sh.next_item(old, datetime(2026, 12, 24, 8), events) is None, "eski plandan başka günün olayı yayınlanmaz")

# --- Durum: her turda bir olay, sonra biter; yeniden kullanım kilidi
data = {}
now = datetime(2027, 6, 18, 8, 10)
seen = []
while True:
    nx = sh.next_item(data, now, events)
    if not nx:
        break
    seen.append((nx[0]["id"], nx[2], nx[3]))
    sh.mark_done(data, nx[0]["id"], now)
check([s[1] for s in seen] == [1, 2] and all(s[2] == 2 for s in seen), "olaylar teker teker (1/2, 2/2)")
plan_next_year = sh.plan_for_day(events, datetime(2027, 12, 20), data["sports_history"]["used"])
check(all(p["id"] not in data["sports_history"]["used"] for p in plan_next_year), "kullanılan olay 300 gün tekrar çıkmaz")


# --- Fotoğraf: Commons lisans/isim filtresi ve stok yedeği
class Resp:
    def __init__(self, js=None, content=b"", status=200):
        self._js, self.content, self.status_code = js, content, status

    def json(self):
        return self._js


buf = io.BytesIO()
Image.new("RGB", (1400, 900), (10, 20, 30)).save(buf, "JPEG")
JPEG = buf.getvalue()


def page(pid, title, lic, w=2000, h=1300):
    return {"pageid": pid, "title": title, "imageinfo": [{
        "url": f"https://upload.example/{pid}.jpg", "thumburl": f"https://upload.example/{pid}_1280.jpg",
        "descriptionurl": f"https://commons.example/{pid}", "mime": "image/jpeg", "width": w, "height": h,
        "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a>Foto Grafçı</a>"}}}]}


def fake_get(url, params=None, headers=None, timeout=None):
    if "commons.wikimedia.org" in url:
        return Resp({"query": {"pages": {
            "1": page(1, "File:Semih Senturk 2008.jpg", "CC BY-SA 3.0"),          # SA reddedilir
            "2": page(2, "File:Random stadium.jpg", "CC BY 2.0"),                 # anahtar kelime yok
            "3": page(3, "File:Semih Şentürk logo.png", "CC0"),                    # logo reddedilir
            "4": page(4, "File:Semih Şentürk Fenerbahçe.jpg", "CC BY 2.0"),       # kabul
            "5": page(5, "File:Ümit Davala 2002.jpg", "CC BY 4.0"),
            "6": page(6, "File:Arda Guler Turkey.jpg", "Public domain"),
        }}})
    return Resp(content=JPEG)


with mock.patch.object(sh.requests, "get", side_effect=fake_get):
    img, rec = sh.find_photo(by_id["tr-hirvatistan-2008"])
check(rec and rec["id"] == "4" and rec["provider"] == "wikimedia", "Commons: yalnız CC BY + ilgili isimli fotoğraf seçildi")
check("Foto Grafçı" in sh.credit_text(rec) and "CC BY 2.0" in sh.credit_text(rec), "atıf satırında sahip ve lisans var")


def fake_get_stock(url, params=None, headers=None, timeout=None):
    if "commons.wikimedia.org" in url:
        return Resp({"query": {"pages": {}}})
    if "pixabay.com/api" in url:
        return Resp({"hits": [{"id": 77, "largeImageURL": "https://cdn.example/77.jpg", "pageURL": "p", "user": "kullanici",
                               "imageWidth": 1920, "imageHeight": 1280}]})
    return Resp(content=JPEG)


with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "x", "PEXELS_API_KEY": ""}), \
        mock.patch.object(sh.requests, "get", side_effect=fake_get_stock):
    img, rec = sh.find_photo(by_id["fb-euroleague-2017"])
    img2, rec2 = sh.find_photo(by_id["fb-euroleague-2017"], used_keys={"pixabay:77"})
check(rec and rec["provider"] == "pixabay", "Commons boşsa stok fotoğrafa düşer")
check(rec2 is None, "kullanılmış stok fotoğraf tekrar seçilmez")

# --- bot.py entegrasyonu: Story turunda sıradaki olay paylaşılır, sayaç artar
bot = importlib.import_module("bot")
data = {}
now = datetime(2027, 6, 18, 8, 10)
published = []
with mock.patch.object(sh.requests, "get", side_effect=fake_get), \
        mock.patch.object(bot, "upload_to_imgbb", return_value="https://img.example/s.jpg"), \
        mock.patch.object(bot, "publish_story", side_effect=lambda u: published.append(u) or True), \
        mock.patch.object(bot, "save_posted", lambda d: None):
    r1 = bot.try_special_post_or_story("story", now, data, "18.06.2027 • 08:10 TSİ")
    r2 = bot.try_special_post_or_story("story", now.replace(hour=12), data, "18.06.2027 • 12:04 TSİ")
    r3 = bot.try_special_post_or_story("story", now.replace(hour=13), data, "18.06.2027 • 13:43 TSİ")
check(r1 and r2 and len(published) == 2, "iki Story turunda iki ayrı olay paylaşıldı")
check(data["daily_counts"]["2027-06-18"]["stories"] == 2, "Story sayacı 2")
check(len(data["sports_history"]["done"]) == 2, "plan tamamlandı")
check(any(x.get("provider") == "wikimedia" for x in data.get("media_licenses", [])), "fotoğraf lisansı posted.json'a yazıldı")
check(not r3 or len(published) == 2, "plan bitince tarihte bugün tekrar paylaşılmaz")

data = {}
with mock.patch.object(sh.requests, "get", side_effect=fake_get), \
        mock.patch.object(bot, "upload_to_imgbb", return_value="u"), \
        mock.patch.object(bot, "publish_story", return_value=False), \
        mock.patch.object(bot, "save_posted", lambda d: None):
    bot.try_special_post_or_story("story", now, data, "x")
check(data["daily_counts"]["2027-06-18"]["stories"] == 0 and len(data["sports_history"]["done"]) == 1,
      "kurul reddederse olay işaretlenir ama sayaç artmaz")
print("Tüm testler geçti.")
