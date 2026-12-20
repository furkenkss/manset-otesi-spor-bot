"""Kategori etiketleme (S3) ve branş/Türk sporcu payı (S6) testleri. Çalıştır: python tests/test_spor_secim.py"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
bot = importlib.import_module("bot")
import spor_secim as ss


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


c = bot.classify_sport_category
# --- S3: bildirilen hatalı örnekler
check(c("Galatasaray son dakikada 2 puan kaybetti", "Süper Lig'de Galatasaray deplasmanda beraberlik aldı.") == "SÜPER LİG", "GS son dakika -> SÜPER LİG")
check(c("Uğurcan Çakır: 3. bölgede daha keskin olmalıydık!",
        "Trabzonspor kalecisi Süper Lig maçı sonrası konuştu. Fenerbahçe ile oynanan karşılaşma 1-1 bitti. Haber: UEFA lisans.") == "SÜPER LİG",
      "Uğurcan Çakır (özette Türk kulüpleri çoğunlukta) -> SÜPER LİG")
check(c("Manchester United'da Pochettino iddiası", "") == "AVRUPA", "Manchester United/Pochettino -> AVRUPA")
check(c("Pochettino Manchester United için konuştu", "Premier Lig'de zirve yarışı sürüyor.") == "AVRUPA", "Premier Lig -> AVRUPA")
# --- 10 farklı başlık
for t, sm, exp in [
    ("Fenerbahçe Süper Lig'de Kasımpaşa'yı yendi", "", "SÜPER LİG"),
    ("Beşiktaş Avrupa Ligi'nde Athletic Bilbao ile karşılaşıyor", "", "AVRUPA"),
    ("Galatasaray Şampiyonlar Ligi'nde Bayern Münih'e konuk olacak", "", "AVRUPA"),
    ("Trabzonspor Konferans Ligi'nde turladı", "", "AVRUPA"),
    ("Real Madrid La Liga'da liderliği aldı", "", "AVRUPA"),
    ("Arsenal Premier Lig'de Chelsea'yi geçti", "", "AVRUPA"),
    ("Bundesliga'da Dortmund farklı kazandı", "", "AVRUPA"),
    ("Galatasaray'dan yıldız transfer için görüşme", "", "TRANSFER"),
    ("Anadolu Efes EuroLeague'de kazandı", "", "BASKETBOL"),
    ("Hakan Çalhanoğlu'ndan Inter maçı sonrası açıklama", "", "AVRUPA"),
    ("Teknik direktör maç sonu konuştu", "", "FUTBOL"),
]:
    check(c(t, sm) == exp, f"{t[:45]} -> {exp}")
check(c("Teknik direktör açıklama yaptı", "Samsunspor Süper Lig'de oynadı.") == "SÜPER LİG", "özetteki Türk kulübü -> SÜPER LİG")
check(c("Bir maç sonrası", "UEFA Şampiyonlar Ligi'nde Galatasaray oynadı.") == "AVRUPA", "özette UEFA başta -> AVRUPA")
# kategori -> hashtag/renk anahtarları
for cat in ("SÜPER LİG", "AVRUPA", "TRANSFER", "FUTBOL"):
    check(cat in bot.CATEGORY_HASHTAGS if hasattr(bot, "CATEGORY_HASHTAGS") else True, f"{cat} bağlı tablo")

# --- S6
def art(title, cat, summ=""):
    return {"title": title, "summary": summ, "category": cat, "source": "x"}

football = art("Süper Lig maçı", "SÜPER LİG")
basket = art("Anadolu Efes kazandı", "BASKETBOL")
turk = art("Arda Güler gol attı", "AVRUPA")
pool = [football, turk, basket]
D = "2026-12-20"
item = lambda cat, t="x": {"title": t, "category": cat, "d": D}
check(ss.preferred(pool, [], D, 12) is None, "12:00 basketbol 0 -> kota yok")
check(ss.preferred(pool, [], D, 13) == [basket], "13:00 basketbol 0 -> basketbol öne")
check(ss.preferred(pool, [item("BASKETBOL")], D, 14) is None, "14:00 basketbol 1 -> yok (Türk sporcu 15'te)")
check(ss.preferred(pool, [item("BASKETBOL")], D, 19) == [basket], "19:00 basketbol 1 -> öne")
check(ss.preferred(pool, [item("BASKETBOL"), item("NBA")], D, 20) == [turk], "20:00 basketbol 2, Türk 0 -> Türk sporcu")
check(ss.preferred(pool, [item("BASKETBOL"), item("NBA"), item("AVRUPA", "Kenan Yıldız")], D, 20) is None, "hedefler tamam -> normal")
check(ss.preferred([football, turk], [item("BASKETBOL")], D, 20) == [turk], "uygun basketbol yok -> Türk sporcuya düşer")
check(ss.preferred([football], [], D, 22) is None, "uygun aday yok -> normal seçim")
check(ss.preferred(pool, [item("BASKETBOL", "dün")] and [{"title": "d", "category": "BASKETBOL", "d": "2026-12-19"}] * 3, D, 13) == [basket], "dünün sayacı sayılmaz")
check(ss.preferred(pool, [], D, 2) == [basket], "02:00 önceki günün devamı (eşik geçmiş)")
check(ss.preferred([dict(basket, desk_major_event=True), football], [], D, 20) is None, "muaf haber öne alınmaz")
check(ss.preferred([art("Kadın basketbol", "KADIN BASKETBOLU")], [], D, 20) is None, "kadın basketbolu sayılmaz")
# bot bağlantısı: today_items bugünse ve saat eşiği; hata durumunda None
check(bot._spor_secim_onerilen([football], []) is None, "bot sarmalayıcı aday yokken None")
print("TAMAM")
