import importlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
bot = importlib.import_module("bot")

def puan(title):
    return bot.score_article({"title": title, "summary": "", "category": "SÜPER LİG"}, 0)

transfer = puan("Trabzonspor Kovacic için teklif hazırlıyor")
sakatlik = puan("Beşiktaş'ta yıldız oyuncu sakatlandı")
duz = puan("Trabzonspor antrenmanına devam etti")
sponsor = puan("Trabzonspor yeni forma sponsoru ile imza attı")
assert transfer > duz and sakatlik > duz, (transfer, sakatlik, duz)
assert sponsor < duz, (sponsor, duz)
print("OK haber puanı")
