"""22.12.2026 paylaşım denetiminde bulunan hatalar (ağ yok, ffmpeg gerekir). Çalıştır: python3 tests/test_paylasim_denetimi.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from category_desks import major_earthquake_reason as quake  # noqa: E402
from site_artigi import strip_site_header  # noqa: E402


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


# --- Başlık başındaki "son dakika" etiketi artıkları
for raw, exp in [
    ("SON DAKİKA... Konya'da 5 katlı bina çöktü", "Konya'da 5 katlı bina çöktü"),
    ("... Konya'da çöken binaya ilişkin soruşturmada 6 kişi gözaltına alındı", "Konya'da çöken binaya ilişkin soruşturmada 6 kişi gözaltına alındı"),
    ("Son dakika haberi: Borsa günü yükselişle tamamladı", "Borsa günü yükselişle tamamladı"),
    ("SON DAKİKA I İBB Davası'nda gelişme: 134 ayrı eylem", "İBB Davası'nda gelişme: 134 ayrı eylem"),
    ("Son dakika: Iğdır'da deprem meydana geldi", "Iğdır'da deprem meydana geldi"),
    ("Son dakikada gelen gol Galatasaray'a yetti", "Son dakikada gelen gol Galatasaray'a yetti"),
    ("Son dakika haberi İzmir'de deprem meydana geldi", "İzmir'de deprem meydana geldi"),
    ("-5 derece görüldü, yollar buz tuttu", "-5 derece görüldü, yollar buz tuttu"),
    ("15 yıllık sır perdesi... Yeni gelişme", "15 yıllık sır perdesi... Yeni gelişme"),
]:
    check(bot.clean_seo_title(raw) == exp, f"{raw[:45]} -> {bot.clean_seo_title(raw)[:45]}")

# --- Afet Masası yalnız başlığı deprem olan haberi işaretler
check(quake("Van'da 5,4 büyüklüğünde deprem Muradiye", title="Van'da 5,4 büyüklüğünde deprem") != "", "gerçek deprem işaretlenir")
check(quake("İmamoğlu davasında mütalaa. Van'da 5,4 büyüklüğünde deprem oldu", title="İmamoğlu davasında mütalaa") == "", "özete sızan deprem işaretlemez")

check(quake("Malatya'da 5,6 büyüklüğünde deprem oldu, vatandaşlar sokağa döküldü", title="Malatya'da 5.6! Vatandaşlar sokakta") != "", "büyüklük yazan başlık işaretlenir")

# --- AA dil menüsü ve fotoğraf künyesi açıklamaya girmez
BODY = "Gençlerbirliği, Ziraat Türkiye Kupası 5. eleme turunda yarın deplasmanda Bandırmaspor'a konuk olacak."
T = "Gençlerbirliği, Ziraat Türkiye Kupası'nda yarın Bandırmaspor'a konuk olacak"
LANG = "EDITION Türkçe English BHSC Pусский Français العربية Kurdî کوردی Shqip فارسی македонски Bahasa Indonesia Español "
check(strip_site_header(LANG + "Spor Futbol " + T + " " + BODY, T) == BODY, "AA menüsü temizlenir")
check(strip_site_header("GÜNDEM DÜNYA EKONOMİ SPOR ANALİZ Yemen'de savaş " + LANG + "Dünya " + T + " " + BODY, T) == BODY, "AA üst menü + dil menüsü temizlenir")
check(strip_site_header("Reuters " + BODY, T) == BODY, "Reuters künyesi temizlenir")
for keep in ("Reuters ABD'li yetkililere dayandırdığı haberinde görüşmelerin bu hafta başlayacağını yazdı.",
             "Reuters Haber Ajansı'nın aktardığına göre piyasalarda sert düşüş yaşandı ve endeks geriledi.",
             "Reuters'a konuşan kaynaklar anlaşmanın bu hafta imzalanacağını söyledi, taraflar henüz açıklama yapmadı."):
    check(strip_site_header(keep, T) == keep, f"dokunulmaz: {keep[:30]}")

check(strip_site_header("Karar ocak ayında açıklanacak. Fatih Erel 22 Aralık 2026 • Güncelleme: 22 Aralık 2026 İSTANBUL Premier Lig "
                        "kurallarına göre komisyonun 30 günü bulunuyor.", T)
      == "Karar ocak ayında açıklanacak. Premier Lig kurallarına göre komisyonun 30 günü bulunuyor.", "AA muhabir/tarih satırı temizlenir")

# --- Hareketli Reels: sağlam video sahte BOZUK sayılmaz, bozuk kare yakalanır
os.chdir(tempfile.mkdtemp())
im = Image.new("RGB", (1080, 1920), (10, 14, 25))
d = ImageDraw.Draw(im)
for i in range(12):  # yüksek kontrastlı desen: kırpma kayması en çok burada fark yaratır
    d.rectangle([(i * 90, 300), (i * 90 + 45, 960)], fill=(235, 235, 225))
    d.rectangle([(0, 320 + i * 55), (1080, 340 + i * 55)], fill=(120, 40, 40))
im.save("bg.png")
N = 250
FX, FY = 0.42, 0.31
XF, YF = f"max(0,min(iw-iw/zoom,{FX}*iw-iw/zoom/2))", f"max(0,min(ih-ih/zoom,{FY}*ih-ih/zoom/2))"
ZP = {
    "zoom_out": f"z='if(lte(on,1),1.16,max(zoom-0.0007,1.0))':x='{XF}'",
    "zoom_in": f"z='min(zoom+0.0008,1.12)':x='{XF}'",
    "pan_left": f"z='1.12':x='max(0,(iw-iw/zoom)*(1-on/{N}))'",
    "pan_right": f"z='1.12':x='min(iw-iw/zoom,(iw-iw/zoom)*(on/{N}))'",
}
src = Path(bot.__file__).read_text(encoding="utf-8")
check("max(zoom-0.0007,1.0)" in src and "min(zoom+0.0008,1.12)" in src and src.count("zoompan=z='1.12'") == 2,
      "bot.py zoom/pan formülleri motion_crop ile aynı")
for motion, expr in ZP.items():
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "bg.png", "-t", "1.3", "-vf",
                    f"scale=2160:3840,zoompan={expr}:y='{YF}':d={N}:s=1080x1920:fps=25", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "r.mp4"], check=True)
    ok, why = bot.reel_video_matches_source(Path("r.mp4"), Path("bg.png"), crop_fn=lambda n: bot.motion_crop(motion, n, N, FX, FY))
    check(ok and float(why.split("=")[1]) < 12, f"{motion}: {why}")
Image.new("RGB", (1080, 1920), (0, 200, 0)).save("bad.png")
ok, why = bot.reel_video_matches_source(Path("r.mp4"), Path("bad.png"), crop_fn=lambda n: bot.motion_crop("pan_right", n, N, FX, FY))
check(not ok, f"kaynakla uyuşmayan video yakalanır: {why}")

# --- Kategori ve kapalı ifade ("Anadolu kulübü")
import spor_metin as sm  # noqa: E402
import cizim_denetcisi as cd  # noqa: E402

MT = "Anadolu kulübünden Montella'ya tarihi teklif. İtalyanlar bir anda ortaya çıkıp \"Bize gelsin\" dedi"
MB = ("Son olarak A Milli Takım'ı çalıştıran Vincenzo Montella, an itibarıyla boşta. İtalyan çalıştırıcı için son olarak Çorum FK "
      "iddiaları gündeme gelmiş, Anadolu kulübünün Montella'ya 5 milyon euro teklif ettiği yazılmıştı.")
check(bot.classify_sport_category(MT, MB) == "TRANSFER", "boştaki hocaya teklif -> TRANSFER")
check(bot.classify_sport_category("A Milli Takım'ın aday kadrosu açıklandı", "") == "MİLLİ TAKIM", "milli takım başlığı korunur")
new, how = sm.resolve_closed(MT, MB)
check(new.startswith("Çorum FK'den Montella'ya"), f"kapalı ifade açılır: {new[:45]} ({how})")
check(not sm.has_closed("Anadolu kulüpleri toplantıda buluştu"), "genel çoğul ifade kapalı sayılmaz")
check(not sm.has_closed("Anadolu Efes kulübünden açıklama"), "Anadolu Efes etkilenmez")

# --- Defne: başlık bandı basılmış ana fotoğraf
im.resize((400, 300)).save("p.jpg")
P = [Path("p.jpg")] * 3
YES = [{"index": 1, "ok": True}, {"index": 2, "ok": True}]
real = cd._ask
try:
    for js, exp in [({"main_banner": True, "photos": YES}, 2), ({"main_banner": False, "photos": YES}, 3),
                    ({"main_banner": True, "photos": YES[:1]}, 2), ({"photos": YES}, 3)]:
        cd._ask = lambda *a, **k: (js, "")
        check(len(cd.keep_related_photos(P, {"title": "x"})) == exp, f"bant={js.get('main_banner')} onay={len(js['photos'])} -> {exp} foto")
finally:
    cd._ask = real

print("\nTüm paylaşım denetimi testleri geçti.")
