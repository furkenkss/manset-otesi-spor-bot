"""Son denetim kapısı (ağ yok, Gemini sahte). Çalıştır: python3 tests/test_son_denetim.py"""
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
os.environ["GEMINI_API_KEY"] = "test"
import bot  # noqa: E402
import son_denetim as sd  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

TMP = Path(tempfile.mkdtemp())
os.chdir(TMP)


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def card(name, w=1080, h=1350, blank=False):
    im = Image.new("RGB", (w, h), (10, 20, 40))
    if not blank:
        ImageDraw.Draw(im).rectangle((100, 100, w - 100, h // 2), fill=(240, 240, 240))
    im.save(TMP / name)
    return TMP / name


class G:
    """Sırayla verilen yanıtları döndüren sahte Gemini; son yanıt tekrarlanır. int = HTTP hata kodu."""
    def __init__(self, *answers):
        self.answers, self.calls, self.images = list(answers), 0, []

    def post(self, url, json=None, **k):
        a = self.answers[min(self.calls, len(self.answers) - 1)]
        self.calls += 1
        self.images.append(len(json["contents"][0]["parts"]) - 1)
        me = self

        class R:
            status_code = a if isinstance(a, int) else 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": a if isinstance(a, str) else me.dump(a)}]}}]}
        return R()

    @staticmethod
    def dump(a):
        return json.dumps(a)


OK_ = {"hatalar": [], "sil": [], "alakasiz_etiketler": []}
CAP = "Trabzonspor, Kocaelispor'u 2-0 yendi\n\nTrabzonspor sahasında Kocaelispor'u iki golle geçti ve liderliğe yükseldi.\n\n@mansetotesispor\n#spor #futbol #süperlig"
ERR = {"tur": "kesik_metin", "yer": "gorsel", "alinti": "golle geçti ve lider", "aciklama": "cümle yarım", "guven": 95}
img = card("a.jpg")
notes = []


def gate(kind="post", images=None, caption=CAP, gem=None, **k):
    sd.begin()
    notes.clear()
    return sd.gate(kind, images if images is not None else [img], caption, "@x", requests_mod=gem or G(OK_), sleep_fn=lambda s: None,
                   notify=lambda *a, **k: notes.append(a), **k)


data = {}
sd.NO_SECOND_HOURS = range(0)  # saat testten testa değişmesin
sd.bind(data)
g = G(OK_)
check(gate(gem=g) == CAP and g.calls == 2, "temiz paylaşım iki ayrı okumayla onaylanır")
check(sd.consume_pass() and not sd.consume_pass(), "onay tek yayınlık izin verir")
check(gate(gem=G({**OK_, "hatalar": [ERR]}, {"dogrulanan": [1]})) is None and not sd.consume_pass(), "doğrulanan hata engeller, izin yok")
check(sd.turn_lost() and notes, "engel bildirilir")
check(gate(gem=G({**OK_, "hatalar": [ERR]}, {"dogrulanan": []})) == CAP, "ikinci okumada doğrulanmayan hata engellemez")
check(gate(gem=G({**OK_, "hatalar": [{**ERR, "guven": 50}]})) == CAP, "emin olunmayan bulgu engellemez")
check(gate(gem=G({**OK_, "hatalar": [{**ERR, "tur": "bozuk_karakter", "alinti": "MÖ SPOR"}]})) == CAP, "sayfanın kendi markası hata sayılmaz")
check(gate(gem=G({**OK_, "hatalar": [{**ERR, "tur": "begenmedim"}]})) == CAP, "listede olmayan hata türü yok sayılır")
g = G({**OK_, "hatalar": [ERR]}, 503)
check(gate(gem=g) is None, "hata bulundu ama ikinci okuma yapılamadı: güvenli taraf, engel")
g = G(503)
check(gate(gem=g) == CAP and data[sd.STATE_KEY]["gunler"], "yapay zekâya ulaşılamazsa kurallarla yayınlanır")
check(gate(gem=G("bozuk")) == CAP, "bozuk yanıt botu düşürmez")

# kurallar
check(gate(images=[card("bos.jpg", blank=True)]) is None, "boş görsel engellenir")
check(gate(images=[TMP / "yok.jpg"]) is None, "görsel dosyası yoksa engellenir")
check(gate(images=[card("kucuk.jpg", 400, 400)]) is None, "küçük görsel engellenir")
check(gate(caption=CAP.replace("iki golle", "None golle")) is None, "yer tutucu (None) engellenir")
check(gate(caption=CAP.replace("geçti", "geÃ§ti &#039;")) is None, "HTML artığı engellenir")
got = gate(caption=CAP.replace("geçti ve", "geçti. ONE OF THE BEST TEAMS IN THE LEAGUE https://t.co/abc Takım"))
check(got and "t.co" not in got and "BEST" not in got and "Takım" in got, "gömülü tweet silinip yayınlanır")
junk = CAP.replace("yükseldi.", "yükseldi. Editör: Ali Veli")
check(gate(caption=junk, gem=G({**OK_, "sil": ["Editör: Ali Veli"], "hatalar": [{**ERR, "tur": "artik", "yer": "aciklama", "alinti": "Editör: Ali Veli"}]}))
      == CAP, "açıklama hatası düzeltilip yayınlanır")
rows = "NBA'de bu gece\n\n03:00 Lakers - Bulls\n04:30 Heat - Spurs\n\n@x\n#nba #basketbol #spor"
check(gate(caption=rows, gem=G({**OK_, "sil": ["04:30 Heat - Spurs"]})) == rows, "veri satırı yapay zekâ istese de silinmez")

check(gate(caption=CAP.replace("sahasında", "Français العربية македонски sahasında")) is None, "site dil menüsü engellenir")
g = G({**OK_, "hatalar": [{**ERR, "tur": "artik", "yer": "aciklama", "alinti": "Spor Futbol Galeri Haberler"}]})
check(gate(caption=CAP.replace("yükseldi.", "yükseldi. Spor Futbol Galeri Haberler"), gem=g) is None and g.calls == 1,
      "açıklamada birebir duran artık ikinci okumayı beklemeden engeller")

MENU = "Ana Sayfa Galeri Video Yazarlar Canlı Borsa Giriş Yap"
check(gate(caption=CAP.replace("sahasında", MENU + " sahasında"), gem=G({**OK_, "sil": [MENU]})) == CAP, "site menüsü silinip yayınlanır")

# bütün slaytlar ve video kareleri okunur
g = G(OK_)
check(gate("carousel", [card(f"s{i}.jpg") for i in range(6)], gem=g) and g.images == [6, 6], "carousel'in bütün sayfaları okunur")
check(gate("carousel", [img, card("s9.jpg", blank=True)]) is None, "tek boş sayfa carousel'i durdurur")
check(gate("story", caption="") == "", "Story açıklamasız onaylanır")
vid, black = TMP / "v.mp4", TMP / "b.mp4"
for out, src in ((vid, "testsrc=s=720x1280:d=6:r=10"), (black, "color=black:s=720x1280:d=6:r=10")):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-pix_fmt", "yuv420p", str(out)], check=True)
g = G(OK_)
check(gate("reel", [], gem=g, video=vid) == CAP and g.images == [4, 4], "Reels'in 4 karesi okunur")
check(gate("reel", [], video=black) is None, "siyah video engellenir")
check(gate("reel", [], video=TMP / "yok.mp4") is None, "video yoksa engellenir")

# özel paylaşım: engellenince işaret geri alınır, ikinci engelde bırakılır
saved = []
data = {"special_days": {"g": []}, "daily_counts": {"g": {"posts": 1}}, "urls": []}
sd.bind(data, lambda d: saved.append(json.dumps(d)))


def special(ok):
    r = sd.gate("post", [img], CAP, "@x", requests_mod=G(OK_ if ok else {**OK_, "hatalar": [ERR]}, {"dogrulanan": [1]}), sleep_fn=lambda s: None)
    if r is not None:
        sd.consume_pass()
    data["special_days"]["g"].append("kart")
    data["daily_counts"]["g"]["posts"] += 1
    return True


check(sd.run_special(special, False) is False and data["special_days"]["g"] == [] and data["daily_counts"]["g"]["posts"] == 1,
      "engellenen özel kart 'yapıldı' sayılmaz, tur haberle sürer")
check(json.loads(saved[-1])["special_days"]["g"] == [], "geri alma diske de yazılır")
check(sd.run_special(special, False) is False and data["special_days"]["g"] == ["kart"], "ikinci engelde kart bırakılır")
check(sd.run_special(special, True) is True, "onaylanan özel kart normal işler")

# haber düzeltme
sd.begin()
sd._block = {"hatalar": [{"alinti": "Yarım kalan cüm"}]}
art = {"title": "Başlık", "summary": "Trabzonspor maçı kazandı ve üç puanı hanesine yazdırdı. Yarım kalan cüm hatalı. Takım gelecek hafta deplasmana gidecek."}
check(sd.repair_article(art) and "Yarım" not in art["summary"], "hatalı cümle özetten çıkar")
check(not sd.repair_article(art), "düzeltecek şey yoksa sıradaki habere geçilir")

sd._block = {"hatalar": [{"tur": "celiski", "alinti": "SÜPER LİG"}]}
art = {"title": "Ziraat Türkiye Kupası'nda günün maçları", "category": "SÜPER LİG", "summary": "x"}
check(sd.repair_article(art, "FUTBOL") and art["category"] == "FUTBOL", "yanlış kategori genel kategoriye çevrilip yeniden denenir")
check(not sd.repair_article(art, "FUTBOL"), "ikinci kez aynı düzeltme yapılmaz")

# bot bağlantısı: her yayın fonksiyonu kapıdan geçer, kilit denetimsiz yayını durdurur
for fn, kind in ((bot.publish_feed_post, "post"), (bot.publish_carousel_post, "carousel"), (bot.publish_story, "story"), (bot.publish_reel, "reel")):
    check(f'_final_gate("{kind}"' in inspect.getsource(fn), f"{fn.__name__} son denetimden geçer")
src = (ROOT / "bot.py").read_text(encoding="utf-8")
check(len(re.findall(r"/media_publish\"", src)) == 1, "media_publish tek yerden çağrılır (kilidin arkasında)")
sd.begin()
bot.DRY_RUN = True
try:
    bot._post_media_publish("cid")
    raise SystemExit("kilit çalışmadı")
except RuntimeError:
    print("OK  denetlenmemiş yayın kilide takılır")

# haber turu döngüsü: engel -> aynı haber düzeltilmiş -> sıradaki haber
now = datetime.now(timezone(timedelta(hours=3)))
line = sd.report_line({sd.STATE_KEY: {"gunler": {(now - timedelta(days=1)).strftime("%Y-%m-%d"): {"onay": 5, "engel": 1}}}}, now)
check("5 onay" in line and "1 engel" in line, "günlük rapor satırı")
# anlam denetimi (24.12.2026)
sd.bind({})
def meaning(extra, confirm=None, kind="post", article=None):
    sd.begin()
    sd.current_article = article
    return sd.gate(kind, [img], CAP, "@x", requests_mod=G({**OK_, **extra}, confirm or {"dogrulanan": [1]}), sleep_fn=lambda s: None)
NEWS = {"title": "Başlık", "summary": "Özet"}
BLIND = {"okur": {"belli": False, "eksik": "yıldız kim", "guven": 95}}
check(meaning(BLIND, article=NEWS) is None and sd.blocked()["hatalar"][0]["tur"] == "belirsiz_ozne", "kim olduğu belli olmayan haber engellenir")
check(meaning(BLIND) == CAP, "haber olmayan kartta özne sorulmaz")
check(meaning({"arka_plan": {"uyuyor": False, "neden": "borsa ekranı", "guven": 90}}, article=NEWS) is None, "ilgisiz arka plan engellenir")
check(meaning({"arka_plan": {"uyuyor": False, "neden": "emin değil", "guven": 40}}, article=NEWS) == CAP, "emin olunmayan arka plan engellemez")
today = datetime.now(timezone(timedelta(hours=3)))
check(meaning({"tarihte_bugun": (today - timedelta(days=3)).strftime("%d.%m")}, kind="story") is None, "Tarihte Bugün'de başka günün olayı engellenir")
check(meaning({"tarihte_bugun": today.strftime("%d.%m")}, kind="story") == CAP, "bugünün olayı geçer")
LIST = {"maclar": ["Gaziantep - Balıkesirspor", "Göztepe - Çorum FK", "Trabzonspor - Sebat Spor"]}
check(meaning({"baslik_tam": {"tam": False, "alinti": "Korku dolu", "guven": 95}}, article=NEWS) is None, "yarım başlık engellenir")
check(meaning({"olay_gunu": (today - timedelta(days=4)).strftime("%d.%m")}, article=NEWS) is None, "eski olay engellenir")
check(meaning({"olay_gunu": today.strftime("%d.%m")}, article=NEWS) == CAP, "bugünkü olay geçer")
check(meaning(LIST, kind="story") == CAP and sd.consume_pass(), "maç listesi ilk Story'de geçer")
check(meaning({"maclar": LIST["maclar"][:2]}, kind="story") is None, "aynı maçlar ikinci Story'de engellenir")
check(meaning({"maclar": ["Beşiktaş - Eskişehirspor", "Keçiörengücü - Kocaelispor"]}, kind="story") == CAP, "yeni maçlar geçer")
check(meaning(LIST) == CAP, "aynı liste gönderi olarak geçer")
sd.begin()
sd.current_article = NEWS
check(sd.gate("post", [img], CAP, "@x", requests_mod=G(503), sleep_fn=lambda s: None) is None and sd.turn_skipped()
      and not sd.turn_lost(), "denetlenemeyen haber yayınlanmaz, haber harcanmaz")

# ikinci okuma: yayından ÖNCE, engeller
data = {}
sd.bind(data)
BAD = {"sorun": True, "ne": "haberin kendisi yok", "guven": 92}
def publish(second=OK_, kind="post", title="Başlık bir", first=OK_):
    sd.begin()
    notes.clear()
    sd.current_article = {"title": title, "summary": "Özet"}
    return sd.gate(kind, [img], CAP, "@x", requests_mod=G(first, second), sleep_fn=lambda s: None, notify=lambda *a, **k: notes.append(a))
check(publish(BAD) is None and not sd.consume_pass() and sd.turn_lost() and "haberin kendisi yok" in notes[0][1],
      "ikinci okuyucunun bulduğu sorun paylaşımı yayından önce engeller")
check(publish({"sorun": True, "ne": "emin değil", "guven": 40}) == CAP, "emin olunmayan bulgu engellemez")
check(publish(503) == CAP, "ikinci okuyucuya ulaşılamazsa ilk denetim geçerli")
check(publish(title="Yayınlanan haber") == CAP and sd.consume_pass(), "temiz paylaşım geçer")
sd.published("123")
g = G(OK_, OK_)
seen = []
post = g.post
g.post = lambda url, json=None, **k: (seen.append(json["contents"][0]["parts"][0]["text"]), post(url, json=json, **k))[1]
sd.begin()
sd.current_article = {"title": "Sonraki", "summary": "Özet"}
sd.gate("post", [img], CAP, "@x", requests_mod=g, sleep_fn=lambda s: None)
check("Yayınlanan haber" in seen[1], "ikinci okuyucu bugün paylaşılanları görür")
sd.begin()
sd.current_article = {"title": "t", "summary": "s"}
check(sd.gate("post", [img], CAP, "@x", requests_mod=G({**OK_, "haber": {"var": False, "eksik": "ne kararlaştırıldı", "guven": 95}}, {"dogrulanan": [1]}),
              sleep_fn=lambda s: None) is None and sd.blocked()["hatalar"][0]["tur"] == "bos_icerik", "boş açıklamalı haber engellenir")
sd.begin()
sd.current_article = {"title": "t", "summary": "s"}
check(sd.gate("post", [img], CAP, "@x", requests_mod=G({**OK_, "hatalar": [ERR]}, 503), sleep_fn=lambda s: None) is None
      and sd.turn_skipped() and not sd.turn_lost(), "ikinci okumaya ulaşılamayan haber harcanmaz")

# kota: sabah saatlerinde ve deneme turunda ikinci okuma istek harcamaz
for hours, env in ((range(0, 24), ""), (range(0), "1")):
    sd.NO_SECOND_HOURS, os.environ["DRY_RUN"] = hours, env
    data = {}
    sd.bind(data)
    sd.begin()
    sd.current_article = {"title": "t", "summary": "s"}
    g = G(OK_, BAD)
    check(sd.gate("post", [img], CAP, "@x", requests_mod=g, sleep_fn=lambda s: None) == CAP
          and not data[sd.STATE_KEY]["gunler"][sd._today()].get("ikinci"), "kota darken ikinci okuma yapılmaz")
os.environ.pop("DRY_RUN")

print("TÜM TESTLER GEÇTİ")
