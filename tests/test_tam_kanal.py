"""Fikstürde tam yayın kanalı (kullanıcı isteği 22.12.2026): TRT Spor/Yıldız, ATV/A Spor, S Sport/S Sport 2.
Ağ yok; sayfa biçimleri 22.12.2026'da GitHub sunucusundan alınan sayfalara göre kısaltılmış örnekler.
Çalıştır: python3 tests/test_tam_kanal.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())
bot = importlib.import_module("bot")


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


PAD = "<div>" + "x" * 2100 + "</div>"
TRT = ("<title>TRT Spor 22 Aralık 2026 tarihli Yayın Akışı</title>" + PAD
       + "<li><b>14:30</b><span>SPOR BÜLTENİ</span></li>"
       + "<li><b>23:00</b><span>İTALYA SÜPER KUPA FİNAL FUTBOL KARŞILAŞMASI  INTER - LAZIO (Canlı)</span></li>"
       + "<li><b>02:00</b><span>İTALYA SÜPER KUPA FİNAL FUTBOL KARŞILAŞMASI  INTER - LAZIO</span></li>")
TRT_ESKI = TRT.replace("22 Aralık 2026", "21 Aralık 2026")
ATV = (PAD + '<li style="" data-filter-date="2026-12-22" class="x"><h2 class="flow-card_time">20:30</h2>'
       '<h3  class="flow-card_title">Fenerbah&#xE7;e - Erzincan F.Y.</h3></li>'
       '<li style="" data-filter-date="2026-12-23" class="x"><h2 class="flow-card_time">20:30</h2>'
       '<h3  class="flow-card_title">Galatasaray - Muş Spor</h3></li>')
LSTV1 = (PAD + "<h2>S Sport Canlı Yayını ve TV Listesi</h2><div>Pazartesi, 21 Aralık</div><span>Ara 21</span><i>--></i>"
         "<b>15:00</b><b>FT</b><a>Athletic Club</a><b>2 - 1</b><a>Real Betis</a><a>LaLiga</a>"
         "<p>*Live Soccer TV, S Sport canlı yayınını sağlamaz.</p>")
LSTV2 = (PAD + "<h2>S Sport 2 Canlı Yayını ve TV Listesi</h2><span>Ara 20</span><i>--></i>"
         "<b>14:45</b><a>Atalanta vs Napoli</a><a>Serie A</a><p>*Live Soccer TV, S Sport 2</p>")
PAGES = {"trt-spor/": TRT, "trt-spor-2/": TRT_ESKI, "83/4/atv": ATV, "s-sport-turkey": LSTV1, "s-sport-2-turkey": LSTV2}
calls = []


class R:
    def __init__(self, text, code=200):
        self.text, self.status_code = text, code


def fake_get(url, **kw):
    calls.append(url)
    for k, v in PAGES.items():
        if k in url:
            return R(v)
    return R("", 404)


bot.requests.get = fake_get
bot.time.sleep = lambda *_a: None
bot.fetch_bein_guide = lambda now: [("beIN Sports 2", "22:00", "Tottenham - Bournemouth")]
now = datetime(2026, 12, 22, 10, 30, tzinfo=bot.TR_TZ)

trt = bot.fetch_trt_guide(now)
check([(c, t) for c, t, _n, _d in trt] == [("TRT Spor", "23:00")], f"TRT: yalnız canlı yayın, eski günün akışı atlanır ({trt})")
atv = bot.fetch_hurriyet_guide(now)
check([(c, t, n) for c, t, n, _d in atv] == [("ATV", "20:30", "Fenerbahçe - Erzincan F.Y.")], f"ATV: yalnız bugün ({atv})")

rows = ["14:30 | Konyaspor-Ümraniyespor (Türkiye Kupası)", "20:30 | Fenerbahçe-Erzincanspor (Türkiye Kupası)",
        "23:00 | Inter-Lazio (İtalya Süper Kupası)", "20:00 | Beşiktaş Fuzul-Fenerbahçe (EuroLeague)",
        "22:00 | Tottenham-Bournemouth (PL)", "21:00 | Real Madrid-Sevilla (La Liga)"]
out = bot.add_exact_channels(rows, now)
check(out[1].endswith("(Türkiye Kupası • ATV)"), "Kupa maçı ATV akışında: ATV")
check(out[0].endswith("(Türkiye Kupası • A Spor)"), "Kupa maçı ATV'de yok: A Spor")
check(out[2].endswith("(İtalya Süper Kupası • TRT Spor)"), "yayıncısı bilinmeyen kupa TRT akışında bulundu")
check(out[3] == rows[3], "EuroLeague'e futbol akışından kanal uydurulmaz")
check(out[4].endswith("(PL • beIN Sports 2)"), "beIN eşleşmesi sürüyor")
check(out[5] == rows[5], "S Sport akışında olmayan maç genel adla kalır")

bot._GUIDE_CACHE.clear()
d20 = datetime(2026, 12, 20, 10, 0, tzinfo=bot.TR_TZ)
out2 = bot.add_exact_channels(["23:00 | Athletic Bilbao-Real Betis (La Liga)", "22:45 | Atalanta-Napoli (Serie A)"], d20)
check(out2[0].endswith("(La Liga • S Sport)"), "S Sport: takım adı + ±1 gün")
check(out2[1].endswith("(Serie A • S Sport 2)"), "S Sport 2")
check(bot.append_tv_channel_to_row(out2[1]).endswith("S Sport 2") or "S Sport 2" in bot.get_league_tv_channel("Serie A • S Sport 2"),
      "kartta tam kanal kullanılır")

bot._GUIDE_CACHE.clear()
calls.clear()
bot.add_exact_channels(["20:00 | Beşiktaş Fuzul-Fenerbahçe (EuroLeague)"], now)
check(calls == [], "yalnız EuroLeague varken hiçbir akış çekilmez")
PAGES.clear()
bot._GUIDE_CACHE.clear()
check(bot.add_exact_channels(rows[:2], now) == rows[:2], "akış alınamazsa satırlar olduğu gibi (A Spor tahmini yok)")
print("\nTüm tam kanal testleri geçti.")
