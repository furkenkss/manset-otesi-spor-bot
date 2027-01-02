"""Aynı olay denetimi testi (ağ yok). Çalıştır: python tests/test_ayni_olay.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ayni_olay as ao  # noqa: E402

SOZCU = {"title": "Galatasaray'da ayrılık: Resmen açıklandı", "title_orig": "Galatasaray'da flaş ayrılık: Resmen açıklandı",
         "sum": 'Sarı-kırmızılı kulüpten yapılan açıklamada, "Galatasaray Çağdaş Faktoring Kadın Basketbol Takımı Başantrenörü '
                'Frederic Dusart ile yollarımızı ayırma kararı alınmıştır." denildi.', "link": "https://a/1"}
ASPOR = ("Galatasaray Çağdaş Faktoring'de Frederic Dusart ile yollar ayrıldı!",
         "Galatasaray Çağdaş Faktoring Kadın Basketbol Takımı, Fransız başantrenör Frederic Dusart ile yollarını ayırma kararı aldı.")

# 23.12.2026 14.27 ve 15.13: gerçek çift paylaşım
assert ao.find_shared(*ASPOR, [SOZCU])
assert ao.find_shared("Işıl Alben'den sonra Dusart ile de yollar ayrıldı", "Galatasaray'da Frederic Dusart dönemi bitti.", [SOZCU])
# ters sıra: önce A Spor, sonra Sözcü
assert ao.find_shared(SOZCU["title_orig"], SOZCU["sum"], [{"title": ASPOR[0], "sum": ASPOR[1]}])

# Farklı haberler geçmeli
for t, s in [
    ("Galatasaray Çağdaş Faktoring'de Dusart'ın yerine gelen isim belli oldu", "Kadın Basketbol Takımı'nın yeni başantrenörü açıklandı."),
    ("Galatasaray'da Boteli gelişmesi! İşte yeni transfer formülü",
     "Sarı-kırmızılı kulüp, ara transfer döneminde genç golcüyü kadrosuna katmak için çalışma yapıyor."),
    ("Galatasaray'da sakatlık şoku", "Sarı-kırmızılı kulüpten yapılan açıklamada oyuncunun üç hafta sahalardan uzak kalacağı belirtildi."),
]:
    assert not ao.find_shared(t, s, [SOZCU]), t

# Aynı maçın skoru; saat skor sayılmaz; maç yorumu ayrı haberdir
MAC = {"title": "Trabzonspor sahasında kaybetti", "sum": "Trabzonspor, Kocaelispor'a 1-0 yenildi."}
assert ao.find_shared("Trabzonspor 1-0 Kocaelispor maç sonucu", "", [MAC])
assert not ao.find_shared("Thomas Reis: 5 puan fazla", "Trabzonspor, Kocaelispor'a 1-0 yenildi.", [MAC])
assert not ao._scores("maç 20:45'te") and ao._scores("6 - 1") == {"6-1"}
assert not ao.find_shared("", "", [SOZCU]) and not ao.find_shared(*ASPOR, None)

# Bot: seçim ve yayın öncesi denetim aynı kuralı kullanır
import bot  # noqa: E402

assert bot._is_duplicate_event_24h(*ASPOR, [SOZCU])
bot.enrich_summary_from_url = lambda link, summary, title="": summary


def cand(title, summary, source, score):
    return {"title": title, "summary": summary, "source": source, "link": f"https://x/{source}", "score": score, "tier": 1, "lang": "tr",
            "corroborations": 3, "trusted_corroborations": 2, "category": "SÜPER LİG", "kw": bot.extract_keywords(title), "pub_ts": time.time()}


other = cand("Fenerbahçe'de Talisca antrenmana döndü", "Fenerbahçe'de sakatlığı geçen Talisca bugün takımla birlikte çalıştı.", "NTV Spor", 90)
pick = bot.pick_verified_article([cand(*ASPOR, "A Spor", 121), other], "", "", [SOZCU], [])
assert pick and pick["source"] == "NTV Spor", pick

# 2.01.2027: Leeds 3-1 Everton hem "Gecenin sonuçları"nda hem ayrı haberde çıktı
R = [{"home": "Leeds United", "away": "Everton", "hs": "3", "as": "1"}, {"home": "Manchester City", "away": "Chelsea", "hs": 2, "as": 0}]
assert ao.shared_result("Leeds United yeni yıla galibiyetle başladı: Leeds United 3-1 Everton", R)
assert ao.shared_result("Chelsea, Manchester City'ye 0-2 yenildi", R)
assert not ao.shared_result("Leeds United, Everton'dan Alcaraz'ı istiyor", R)  # skor yok: ayrı haber
assert not ao.shared_result("Leeds United 3-1 kazandı, sıradaki rakip Arsenal", R)
assert not ao.shared_result("Galatasaray 3-1 Everton", R)
leeds = dict(cand("Leeds United yeni yıla galibiyetle başladı: Leeds United 3-1 Everton", "Maç sonucu: Leeds United 3-1 Everton.", "NTV Spor", 117), link="https://x/leeds")
data = {"urls": [], "today_items": [], "recent_topics": [], "shared_results": [dict(R[0], ts=time.time())]}
bot._spor_metin_hazirla, bot.save_posted, bot.enrich_summary_from_url = (lambda *a, **k: True), (lambda d: None), (lambda link, s, title="": s)
from datetime import datetime  # noqa: E402
got = bot._pick_prepared([leeds, other], data, datetime.now(bot.TR_TZ), first=leeds)
assert got and got["source"] == "NTV Spor" and "Talisca" in got["title"], got
data["shared_results"][0]["ts"] -= 90000
assert bot._pick_prepared([leeds], data, datetime.now(bot.TR_TZ), first=leeds) is leeds  # 24 saat sonra engellemez
print("ayni_olay: tamam")
