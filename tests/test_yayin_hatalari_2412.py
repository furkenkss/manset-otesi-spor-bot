"""24.12.2026 yayınlarındaki hatalar (gerçek örneklerle). Çalıştır: python3 tests/test_yayin_hatalari_2412.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot  # noqa: E402
import isimsiz  # noqa: E402
from site_artigi import strip_site_header  # noqa: E402

fails = []


def check(cond, name):
    print(("GEÇTİ " if cond else "KALDI ") + name)
    if not cond:
        fails.append(name)


# Sponsorlu bülten (Story)
T = "24 Aralık 2026 tarihinde ekonomide öne çıkan gelişmeler"
check(isimsiz.is_sponsored(T, "24 Aralık 2026 tarihinde ekonomide öne çıkan gelişmeler Halkbank'ın katkılarıyla yayınlandı."), "sponsorlu bülten")
check(not isimsiz.is_sponsored("Tarihi köprü restore edildi", "Köprü, Valiliğin katkılarıyla restore edildi."), "düz 'katkılarıyla' haberi elenmez")

# Site artığı: büyük harfli ara başlık ve söyleşi cümlesi
for before, gone in (
    ("Adem Bona 8 sayıyla mücadele etti. JAMES HARDEN EN FAZLA ASİST YAPAN OYUNCULARI LİSTESİNDE İLK 10'A GİRDİ Cleveland Cavaliers kazandı.", "HARDEN EN FAZLA"),
    ("İşletmeler KOBİ olarak sınıflandırılıyor. KOBİ'LER TOPLAM GİRİŞİMLERİN YÜZDE 99,7'SİNİ OLUŞTURDU 2025 yılında girişimlerin çoğu KOBİ oldu.", "OLUŞTURDU"),
    ("Kanat oyuncusu 2027'de imza atacak. \"OLISE EN GEÇ 2028'DE REAL MADRID'E İMZA ATACAK\" Plettenberg haberinde bunu aktardı.", "OLISE EN GEÇ"),
    ("Türkiye ile Irak arasında mutabakat zaptı imzalandı. Bakan Uraloğlu NTV'nin sorularını yanıtladı.", "sorularını"),
):
    check(gone not in strip_site_header(before), f"artık silinir: {gone}")
for keep in (
    "Toplantıya partiler katıldı. TBMM AKP CHP MHP DEM temsilcileri Ankara'da buluştu.",
    "Şirket açıklama yaptı. TÜRK HAVA YOLLARI ANONİM ORTAKLIĞI Yönetim Kurulu toplandı.",
    "Taraftar tribünde pankart açtı. \"BU ŞEHİR SENİNLE HER ZAMAN GURUR DUYUYOR\" yazılı pankart alkışlandı.",
    "Bakan, NTV'nin sorularını yanıtlarken yeni teşvik paketini açıkladı.",
):
    check(strip_site_header(keep) == keep, f"dokunulmaz: {keep[:60]}")

# Yarım / bilgi saklayan başlık
for t in ("Trabzonspor'a Paul Onuachu piyangosu. Yeni adresi ve bonservis ücreti...",
          "Benzine zam geldi, tablo değişti: İşte 24 Aralık 2026 güncel benzin, motorin ve LPG fiyatları",
          "Devran dönüyor yapay zeka bu 20 mesleği bitiriyor. Bu meslek yüzde 94 yok oldu"):
    check(isimsiz.incomplete(t) and not isimsiz.clearly_ok(t), f"yarım/saklı: {t[:50]}")
for t in ("İşte benzinin yeni fiyatı: Litresi 55,20 TL oldu", "Merkez Bankası faizi yüzde 40'a indirdi",
          "Fenerbahçe'de kriz… Başkan Aziz Yıldırım açıklama yaptı", "Jankat Yılmaz: \"Bu iş bitmedi...\""):
    check(not isimsiz.incomplete(t), f"tam başlık: {t[:50]}")


def gemini(new):
    def gen(payload, timeout=0):
        class R:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": json.dumps(
                    {"anlasiliyor": True, "baslik": new, "bilgi_var": True, "ozet": ""})}]}}]}

        return R(), "m"

    return gen


CUT = "Trabzonspor'a Paul Onuachu piyangosu. Yeni adresi ve bonservis ücreti..."
BODY = "Paul Onuachu, 5 milyon euro bonservis bedeliyle Suudi Arabistan kulübü Al Shabab ile anlaştı."


def run(new):
    a = {"title": CUT, "summary": BODY}
    isimsiz.reset_state()
    return isimsiz.apply(a, gemini(new), fetch_text=None), a["title"]


check(not run("")[0], "kopuk başlığın tamamı yazılamazsa paylaşılmaz")
check(not run(CUT.rstrip("."))[0], "yalnız üç noktası silinmiş başlık kabul edilmez")
full = "Paul Onuachu, 5 milyon euroya Trabzonspor'dan Al Shabab'a gitmek için anlaştı"
check(run(full) == (True, full), "tam cümleyle paylaşılır")

# Kart başlığı "…" ile kesilmez
LONG = "Emre Belözoğlu, Aziz Yıldırım ile yaptığı transfer zirvesinde Ademola Lookman'ı takımda görmek istediğini belirtti"
for args in ((LONG, 25, 5), (LONG, 23, 6, 62, 78), (LONG, 34, 3, 38, 50)):
    lines, size, lh = bot.fit_title_lines(*args)
    check(" ".join(lines) == LONG and len(lines) * lh <= args[2] * (args[4] if len(args) > 4 else 68), f"başlık tam sığar ({args[1]})")
check(bot.fit_title_lines("Kısa bir başlık", 25, 5)[1:] == (56, 68), "kısa başlıkta yazı küçülmez")

# Büyük harf ve yazım
import tr_names  # noqa: E402
import sports_history  # noqa: E402
from board_upgrades import normalize_turkish_entities  # noqa: E402

check(sports_history.tr_upper("Manchester United 2–3 Galatasaray") == "MANCHESTER UNITED 2–3 GALATASARAY", "UNITED noktasız")
check(tr_names.tr_upper("Manchester City'nin") == "MANCHESTER CITY'NİN", "Türkçe ek İ alır")
check(tr_names.tr_upper("istanbul derbisi") == "İSTANBUL DERBİSİ", "Türkçe sözcükte İ")
check(normalize_turkish_entities("Ral Betis'ten Isco") == "Real Betis'ten Isco", "Ral Betis")

# NBA açıklaması: bütün maçlar ve düzgün Türkçe
bot.fetch_nba_player_line = lambda *a: {"team": "Houston Rockets", "color": "", "pts": "27", "reb": "11", "ast": "7", "min": "32"}
bot.takim_logo.get_nba = lambda n: None
evs = [{"id": str(i), "home": "Rockets" if i == 0 else f"H{i}", "away": f"A{i}", "home_score": "1", "away_score": "2"} for i in range(15)]
lines = bot.build_nba_night_slides(evs, "24.12.2026", "23 Aralık gecesi", prefix="/tmp/nba_test")[1]
check(len(lines) == 16 and "27 sayı • 11 rib • 7 ast" in lines[0], "15 maç + vurgu satırı")
src = (Path(__file__).resolve().parent.parent / "bot.py").read_text(encoding="utf-8")
check('"\\n".join(lines[:12])' not in src, "açıklama maç listesini kesmez")

# Logo: biri inmezse öteki yine görünür
import takim_logo as tl  # noqa: E402
from PIL import Image  # noqa: E402

img = Image.new("RGBA", (50, 50), (200, 0, 0, 255))
tl.fetch = lambda u: img.copy() if "1895" in str(u) else None
p = tl.pair("Beşiktaş", "Eskişehirspor")
check(p is not None and p[0].size == (50, 50) and p[1] is not None, "tek logo eksikken rozetle tamamlanır")
check(tl.pair("Muş Spor", "Eskişehirspor") is None, "ikisi de yoksa logosuz")
tl._extra["futbol"][tl.key("Eskişehirspor")] = "https://x/yedek.png"
tl.fetch = lambda u: img.copy() if "yedek" in str(u) else None
check(tl.get("Eskişehirspor") is not None, "listedeki adres inmezse maç verisindeki logo")

sys.exit(1 if fails else 0)
