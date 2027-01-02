"""Kategori sınıflandırma ve Türkçe isim düzeltme testleri. Çalıştır: python tests/test_kategori_isim.py"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tr_names

bot = importlib.import_module("bot")


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


# --- Kategori
c = bot.classify_sport_category
check(c("TFF 1. Lig'in 19. haftasında Bandırmaspor deplasmanda Esenler Erokspor'a 8-1 kaybetti",
        "Trendyol 1 Lig'de oynanan maçta Bandırmaspor mağlup oldu.") == "1. LİG", "1. Lig haberi 1. LİG")
check(c("Bandırmaspor deplasmanda 8-1 yenildi", "Trendyol 1. Lig'in 19. haftası") == "1. LİG", "özette 1. Lig geçince 1. LİG")
check(c("Trendyol 1. Lig'de puan durumu değişti", "") == "1. LİG", "Trendyol 1. Lig")
check(c("Galatasaray Süper Lig'de liderliği korudu", "Sarı-kırmızılılar kazandı") == "SÜPER LİG", "Süper Lig başlığı")
check(c("Fenerbahçe derbide Beşiktaş'ı yendi", "Süper Lig'in 20. haftası") == "SÜPER LİG", "Fenerbahçe maçı")
check(c("Trabzonspor'da kritik karar", "") == "SÜPER LİG", "Trabzonspor")
check(c("Ligue 1'de PSG kazandı", "") != "1. LİG", "Ligue 1 1. LİG değil")
check(c("Kadın voleybol Galatasaray 1. Lig", "") != "1. LİG", "voleybol 1. LİG olmaz")
# 1.01.2027: basketbol ve Norwich haberi SÜPER LİG etiketiyle engellendi
check(c("TBF'den Fenerbahçe ve Galatasaray'a ağır ceza", "") == "BASKETBOL", "TBF başlığı BASKETBOL")
check(c("Fenerbahçe'de olmamıştı, İngiltere'de bambaşka birine dönüştü. Musaba yine konuşuluyor", "Norwich City, Lincoln City'yi yendi.") == "AVRUPA", "İngiltere'deki maç AVRUPA")
check(c("Fenerbahçe İngiltere'de kamp yapacak", "") == "SÜPER LİG", "İngiltere kampı SÜPER LİG kalır")
_art = {"title": "Fenerbahçe ve Galatasaray'a ağır ceza", "category": "SÜPER LİG", "tier": 1, "lang": "tr",
        "summary": "Türkiye Basketbol Federasyonu, kupa finalindeki olaylar nedeniyle iki kulübe seyircisiz oynama cezası verdi."}
bot.verify_sports_relevance(_art)
check(_art["category"] == "BASKETBOL", "tam metin gelince SÜPER LİG etiketi BASKETBOL olur")
check("1. LİG" in bot.CATEGORY_HASHTAGS and "1. LİG" in bot.LEAGUE_ACCENT_COLORS, "1. LİG hashtag ve renk tanımlı")

# --- İsimler
p = tr_names.fix_player_name
check(p("M. Ibrahimoglu") == "M. İbrahimoğlu", "Ibrahimoglu")
for a, b in [("Yilmaz", "Yılmaz"), ("Calhanoglu", "Çalhanoğlu"), ("Ozturk", "Öztürk"), ("Akturkoglu", "Aktürkoğlu"),
             ("Kokcu", "Kökçü"), ("Guler", "Güler"), ("Yildiz", "Yıldız"), ("Unal", "Ünal"), ("Cakir", "Çakır"),
             ("Celik", "Çelik"), ("Kilic", "Kılıç"), ("Bardakci", "Bardakcı"), ("Ozcan", "Özcan"), ("Akaydin", "Akaydın"),
             ("Elmali", "Elmalı"), ("Kadioglu", "Kadıoğlu"), ("Muldur", "Müldür"), ("Yazici", "Yazıcı"), ("Akgun", "Akgün"),
             ("Ilkay", "İlkay"), ("Irfan", "İrfan"), ("Ismail", "İsmail"), ("Ugurcan", "Uğurcan"), ("Dogan", "Doğan"),
             ("Gurler", "Gürler"), ("Tufan", "Tufan")]:
    check(p(a) == b, f"{a} -> {b}")
for foreign in ["Icardi", "Mertens", "Osimhen", "Victor Osimhen", "M. Salah", "Dzeko", "Lemina", "Bruno Fernandes"]:
    check(p(foreign) == foreign, f"yabancı ad değişmez: {foreign}")
check(p("Mehmetoglu") == "Mehmetoğlu", "-oglu kuralı")

t = tr_names.fix_team_name
for a, b in [("Genclerbirligi", "Gençlerbirliği"), ("Goztepe", "Göztepe"), ("Caykur Rizespor", "Çaykur Rizespor"),
             ("Fatih Karagumruk", "Fatih Karagümrük"), ("Eyupspor", "Eyüpspor"), ("Kasimpasa", "Kasımpaşa"),
             ("Basaksehir", "Başakşehir"), ("Besiktas", "Beşiktaş"), ("Fenerbahce", "Fenerbahçe"), ("Corum FK", "Çorum FK"),
             ("Igdir FK", "Iğdır FK"), ("Bandirmaspor", "Bandırmaspor"), ("Umraniyespor", "Ümraniyespor"),
             ("Sariyer", "Sarıyer"), ("Keciorengucu", "Keçiörengücü"), ("Ankaragucu", "Ankaragücü"), ("Turkiye", "Türkiye"),
             ("Gaziantep FK", "Gaziantep FK"), ("Esenler Erokspor", "Esenler Erokspor"), ("Gençlerbirliği", "Gençlerbirliği")]:
    check(t(a) == b, f"{a} -> {b}")
check(bot.normalize_tr_sports_name("Genclerbirligi") == "Gençlerbirliği", "bot.normalize_tr_sports_name uygular")
check(t(t("Besiktas")) == "Beşiktaş", "idempotent")
print("TÜM TESTLER GEÇTİ")


# --- Takım adı: ESPN kesik/ASCII biçimleri ve maç sonu kartı
f = tr_names.fix_team_name
for a, b in [("Genclerbirli", "Gençlerbirliği"), ("Genclerbirligi", "Gençlerbirliği"), ("Genclerbirligi SK", "Gençlerbirliği"),
             ("GENCLERBIRLI", "Gençlerbirliği"), ("Corum FK", "Çorum FK"), ("Fatih Karagumruk", "Fatih Karagümrük"),
             ("Gençlerbirliği", "Gençlerbirliği"), ("Kocaelispor", "Kocaelispor"), ("Istanbul Basaksehir", "Başakşehir")]:
    check(f(a) == b, f"takım {a} -> {b}")
check(f(f("Genclerbirli")) == "Gençlerbirliği", "fix_team_name idempotent")
check(tr_names.tr_upper("Gençlerbirliği") == "GENÇLERBİRLİĞİ", "tr_upper i->İ")
check(tr_names.pick_team_name({"displayName": "Genclerbirligi", "shortDisplayName": "Genclerbirli"}) == "Gençlerbirliği", "displayName tercih")
check(tr_names.pick_team_name({"shortDisplayName": "Genclerbirli"}) == "Gençlerbirliği", "yalnız kısa ad da düzelir")

import sports_cards
from PIL import Image
out = Path("/tmp/mac_sonucu_test.png")
sports_cards.build_match_result_card(
    bot.normalize_tr_sports_name("Genclerbirli"), bot.normalize_tr_sports_name("Corum FK"), 2, 1, "SÜPER LİG", "20.12.2026", out,
    goals=[{"minute": "19'", "player": "S. Koita", "side": "home"}, {"minute": "54'", "player": "S. Uçan", "side": "home"},
           {"minute": "22'", "player": "A. Kyziridis", "side": "away"}],
    stats=[("Topla Oynama", "52", "48"), ("Şut", "12", "7")], story=True)
im = Image.open(out)
check(im.size == (1080, 1920), "Story kartı üretildi")
# KAZANDI satırı: aynı metni üreten kodun girdisi düzeltilmiş olmalı
check(tr_names.tr_upper(bot.normalize_tr_sports_name("Genclerbirli")) + " KAZANDI" == "GENÇLERBİRLİĞİ KAZANDI", "KAZANDI satırı")
