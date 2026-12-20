"""Spor metin editörü testleri (ağ yok, sahte ESPN/Gemini). Çalıştır: python3 tests/test_spor_metin.py"""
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

import spor_metin as sm  # noqa: E402

TR = timezone(timedelta(hours=3))
NOW = datetime(2026, 12, 20, 18, 0, tzinfo=TR)


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


class FakeResp:
    def __init__(self, text, status=200):
        self.status_code = status
        self._t = text

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self._t}]}}]}


def gen_returning(text, calls):
    def g(payload, timeout=8):
        calls.append(1)
        return FakeResp(text), "m"
    return g


def art(title, summary="", link="http://x/1"):
    return {"title": title, "summary": summary, "link": link, "category": "SÜPER LİG", "source": "t"}


def ev(i, home, away, hs, as_, hours_ago=3, lg="tur.1", goals=None):
    st = (NOW - timedelta(hours=hours_ago)).timestamp()
    return {"id": str(i), "home": home, "away": away, "home_full": home, "away_full": away, "home_id": f"h{i}", "away_id": f"a{i}",
            "home_score": str(hs), "away_score": str(as_), "state": "post", "tr_date": "2026-12-20", "start_ts": st,
            "goals": goals or []}


def scoreboard(events_by_lg):
    def f(sport, lg, d):
        return [dict(e) for e in events_by_lg.get(lg, [])]
    return f


def prep(a, evs=None, standings=None, gen=None, data=None, ai=False):
    sm.reset_state()
    return sm.prepare_article(a, data=data if data is not None else {}, now=NOW, fetch_scoreboard=scoreboard(evs or {}),
                              fetch_standings=standings, generate=gen, use_ai_neutral=ai)


# ---------------- S1 ----------------
body8 = ("Bournemouth Liverpool karşısında 8 gol yedi. Maçın ardından Bournemouth teknik direktörü basın toplantısında "
         "oyuncularından özür diledi ve yeni isteklerini açıkladı.")
a = art("8 gol yiyen takımın teknik direktöründen basın toplantısında olay istek! Kimse ne olduğunu...", body8)
r = prep(a)
# gerçek bir spor haberi için "direktöründen" eki bilinmeyen biçimde: kural değil ise Gemini yok -> atla
check(not r.ok, "S1: 8 gol yiyen takım, ek tanınmıyor/Gemini yok -> atlandı")

a = art("8 gol yiyen takımın teknik direktöründen basın toplantısında olay istek! Kimse ne olduğunu...", body8)
calls = []
r = prep(a, gen=gen_returning("8 gol yiyen Bournemouth'un teknik direktöründen basın toplantısında istek", calls))
check(r.ok and "Bournemouth" in a["title"] and "olay" not in a["title"] and "!" not in a["title"], f"S1: Gemini ile ad açıldı -> {a['title']}")
check(len(calls) <= 1, "S1: tur başına en çok 1 Gemini isteği")

a = art("8 gol yiyen takımın teknik direktöründen basın toplantısında olay istek! Kimse ne olduğunu...", body8)
calls = []
r = prep(a, gen=gen_returning("8 gol yiyen Arsenal'in teknik direktöründen basın toplantısında istek", calls))
check(not r.ok, "S1: Gemini metinde olmayan isim uydurursa atlanır")
a = art("8 gol yiyen takımın teknik direktöründen basın toplantısında olay istek! Kimse ne olduğunu...", body8)
r = prep(a, gen=gen_returning("9 gol yiyen Bournemouth'un teknik direktöründen basın toplantısında istek", []))
check(not r.ok, "S1: Gemini sayıyı değiştirirse atlanır")

# kural tabanlı: tek kulüp cümlesi, ek 'ın' tanınır
a = art("8 gol yiyen takımın hocası konuştu", "Bournemouth 8 gol yedi ve hoca konuştu.")
r = prep(a)
check(r.ok and "Bournemouth'un" in a["title"], f"S1 kural: {a['title']}")

body_p = "Fenerbahçe'nin deneyimli kalecisi sakatlandı. Arda Güler maçta çok iyi oynadı, Arda Güler gol attı ve takımı sırtladı."
a = art("Yıldız futbolcudan maç sonu açıklama geldi", body_p)
r = prep(a)
check(r.ok and a["title"].startswith("Arda Güler'den"), f"S1: yıldız futbolcu -> {a['title']}")
a = art("Ünlü teknik direktör Okan Buruk'a övgü yağdı", "Okan Buruk için konuştu.")
r = prep(a)
check(r.ok and a["title"] == "Ünlü teknik direktör Okan Buruk'a övgü yağdı", "S1: adı zaten yazan başlık kapalı sayılmaz")
a = art("Konuk takım sahadan mağlup ayrıldı oyuncular tepki gösterdi", "Maçta iki takım da çok mücadele etti.")
r = prep(a)
check(not r.ok, "S1: konuk takım, isim yok -> atlandı")
check(sm.attach_suffix("Güler", "abl") == "Güler'den" and sm.attach_suffix("Mourinho", "gen") == "Mourinho'nun"
      and sm.attach_suffix("Bournemouth", "loc") == "Bournemouth'ta" and sm.attach_suffix("Arda", "dat") == "Arda'ya", "S1: ek uyumu")

# ---------------- Temiz başlıklar değişmemeli ----------------
temiz = [
    "Galatasaray Avrupa Ligi'nde Lyon'u konuk edecek",
    "Fenerbahçe yeni teknik direktörünü açıkladı",
    "Beşiktaş Gençlerbirliği karşısında 3-1 kazandı",
    "Trabzonspor'da Onuachu sakatlık nedeniyle kadroda yok",
    "Milli takım Almanya hazırlık maçı kadrosu belli oldu",
    "Real Madrid Barcelona derbisi için biletler satışa çıktı",
    "Arda Güler Real Madrid'de yeni sözleşme imzaladı",
    "Süper Lig'de 17. hafta programı açıklandı",
    "Okan Buruk basın toplantısında Galatasaray'ın hedeflerini anlattı",
    "Kayserispor yeni transferini resmen duyurdu",
]
for t in temiz:
    a = art(t, "Galatasaray Lyon karşısında hazırlıklarını sürdürüyor. Okan Buruk açıklama yaptı.")
    r = prep(a)
    check(r.ok and a["title"] == t and not a.get("score_enriched"), f"temiz değişmedi: {t[:45]}")

# ---------------- S2 ----------------
g5 = [{"team_id": "h1", "player": "Onuachu", "minute": "12'", "own_goal": False, "penalty": False},
      {"team_id": "h1", "player": "Trezeguet", "minute": "40'", "own_goal": False, "penalty": True}]
E = {"tur.1": [ev(1, "Trabzonspor", "Kayserispor", 5, 0, goals=g5), ev(2, "Galatasaray", "Rizespor", 1, 1)]}
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor sahasında rakibini farklı yendi.")
r = prep(a, E)
check(r.ok and a["title"] == "Trabzonspor'dan 5 gollük galibiyet: Trabzonspor 5-0 Kayserispor", f"S2 eşleşme: {a['title']}")
check("Onuachu" in a["summary"] and "12'" in a["summary"] and a["summary"].startswith("Maç sonucu: Trabzonspor 5-0"), "S2: golcü/dakika özete eklendi")
check(a["title_orig"] == "Trabzonspor'dan 5 gollük galibiyet!", "S2: title_orig korunur")

a = art("Galatasaray son dakikada 2 puan kaybetti", "Galatasaray Rizespor ile berabere kaldı.")
r = prep(a, E)
check(r.ok and a["title"].endswith("Galatasaray 1-1 Rizespor"), f"S2 beraberlik: {a['title']}")

E2 = {"tur.1": [ev(1, "Trabzonspor", "Kayserispor", 5, 0), ev(3, "Trabzonspor", "Konyaspor", 2, 0, hours_ago=30)]}
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor galip geldi.")
check(not prep(a, E2).ok, "S2: çoklu aday -> atlandı")
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor Kayserispor'u yendi.")
r = prep(a, E2)
check(r.ok and "Kayserispor" in a["title"], "S2: özetteki rakip çoklu adayı daraltır")
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor galip geldi.")
check(not prep(a, {"tur.1": []}).ok, "S2: eşleşme yok -> atlandı")
a = art("Fenerbahçe Anadolu Efes'i yendi", "Basketbol Süper Ligi maçı.")
check(prep(a, {}).ok, "S2: basketbol atlanmaz")
a = art("Djokovic finalde Alcaraz'ı yendi", "Tenis turnuvası finali.")
check(prep(a, {}).ok, "S2: tenis/spor dışı futbol değil, dokunulmaz")
Eold = {"tur.1": [ev(1, "Trabzonspor", "Kayserispor", 5, 0, hours_ago=60)]}
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor galip geldi.")
check(not prep(a, Eold).ok, "S2: 36 saatten eski maç eşleşmez")
posted = {"posted_scores": ["2026-12-20|tur.1|Trabzonspor|Kayserispor"]}
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor galip geldi.")
r = prep(a, E, data=posted)
check(not r.ok and "zaten yayınlandı" in r.reason, "S2: posted_scores'ta olan maç -> tekrar")
a = art("Beşiktaş Gençlerbirliği karşısında 3-1 kazandı", "x")
check(prep(a, {"tur.1": []}).ok, "S2: skoru olan başlık atlanmaz")

# ---------------- S5 ----------------
def table(rows):
    def f(limit=None):
        return [{"team": t, "p": str(p), "w": "0", "d": "0", "l": "0", "gd": "0", "pts": str(pts), "pos": str(i + 1)}
                for i, (t, p, pts) in enumerate(rows)]
    return f


def make_rows(tr_p, tr_pts, order_tr_first=False):
    names = ["Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor", "Samsunspor", "Göztepe", "Konyaspor", "Rizespor",
             "Kayserispor", "Alanyaspor", "Antalyaspor", "Başakşehir"]
    rows = []
    for i, n in enumerate(names):
        rows.append([n, 16, 40 - 3 * i])
    for r_ in rows:
        if r_[0] == "Trabzonspor":
            r_[1], r_[2] = tr_p, tr_pts
        if r_[0] == "Kayserispor":
            r_[1] = tr_p
    return rows


# Yükseldi: önceki görüntüde 4. sırada 22 puan/15 maç; şimdi 25 puan/16 maç 3. sırada
data = {}
sm.reset_state()
prev_rows = [[n, 15 if n in ("Trabzonspor", "Kayserispor") else 16, pts] for n, _, pts in make_rows(16, 25)]
prev_rows = [r_ for r_ in prev_rows]
# Trabzonspor önceki tabloda 4. (indeks 3), şimdi 3. olacak şekilde puanlar
now_rows = [["Galatasaray", 16, 40], ["Fenerbahçe", 16, 36], ["Trabzonspor", 16, 33], ["Beşiktaş", 16, 33], ["Samsunspor", 16, 28],
            ["Göztepe", 16, 25], ["Konyaspor", 16, 22], ["Rizespor", 16, 20], ["Kayserispor", 16, 18], ["Alanyaspor", 16, 17],
            ["Antalyaspor", 16, 15], ["Başakşehir", 16, 14]]
old_rows = [["Galatasaray", 16, 40], ["Fenerbahçe", 16, 36], ["Beşiktaş", 16, 33], ["Trabzonspor", 15, 28], ["Samsunspor", 16, 28],
            ["Göztepe", 16, 25], ["Konyaspor", 16, 22], ["Rizespor", 16, 20], ["Kayserispor", 15, 18], ["Alanyaspor", 16, 17],
            ["Antalyaspor", 16, 15], ["Başakşehir", 16, 14]]
data = {}
sm.record_standings(data, table(old_rows)(), (NOW - timedelta(hours=5)).timestamp())
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor sahasında rakibini farklı yendi.")
# 28 -> 33 : 5 puan fark; beklenen 3 olmalı. Puanı 31 yap
now_rows[2][2] = 31
r = prep(a, E, standings=table(now_rows), data=data)
check(r.ok and a.get("standing_line") == "Bu sonuçla Trabzonspor 31 puanla 3. sıraya yükseldi.", f"S5 yükseldi: {a.get('standing_line')}")

# Geriledi: Galatasaray 1-1 Rizespor; önce 1. şimdi 2.
now2 = [["Fenerbahçe", 16, 38], ["Galatasaray", 16, 37], ["Beşiktaş", 16, 33], ["Trabzonspor", 16, 31], ["Samsunspor", 16, 28],
        ["Göztepe", 16, 25], ["Konyaspor", 16, 22], ["Rizespor", 16, 21], ["Kayserispor", 16, 18], ["Alanyaspor", 16, 17],
        ["Antalyaspor", 16, 15], ["Başakşehir", 16, 14]]
old2 = [["Galatasaray", 15, 36], ["Fenerbahçe", 15, 35], ["Beşiktaş", 16, 33], ["Trabzonspor", 16, 31], ["Samsunspor", 16, 28],
        ["Göztepe", 16, 25], ["Konyaspor", 16, 22], ["Rizespor", 15, 20], ["Kayserispor", 16, 18], ["Alanyaspor", 16, 17],
        ["Antalyaspor", 16, 15], ["Başakşehir", 16, 14]]
old2[0][2] = 36
old2.sort(key=lambda x: -x[2])
data = {}
sm.record_standings(data, table(old2)(), (NOW - timedelta(hours=5)).timestamp())
a = art("Galatasaray son dakikada 2 puan kaybetti", "Galatasaray Rizespor ile berabere kaldı.")
r = prep(a, E, standings=table(now2), data=data)
check(a.get("standing_line") == "Bu sonuçla Galatasaray 37 puanla 2. sıraya geriledi.", f"S5 geriledi: {a.get('standing_line')}")

# Emin değil: tablo henüz güncellenmemiş (Trabzonspor hâlâ 15 maç), anlık görüntü de yok
stale = [list(x) for x in old_rows]
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor sahasında rakibini farklı yendi.")
r = prep(a, E, standings=table(stale), data={})
check(r.ok and not a.get("standing_line"), "S5: tablo güncel değil -> satır yok")
# Anlık görüntü varken tablo hâlâ eski
d = {}
sm.record_standings(d, table(old_rows)(), (NOW - timedelta(hours=5)).timestamp())
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor sahasında rakibini farklı yendi.")
r = prep(a, E, standings=table(stale), data=d)
check(r.ok and not a.get("standing_line"), "S5: görüntüyle aynı eski tablo -> satır yok")
# Kıyas yok ama tablo güncel ve maç eski (>265 dk): "32 puanla 3. sırada"
E_old = {"tur.1": [ev(1, "Trabzonspor", "Kayserispor", 5, 0, hours_ago=6)]}
a = art("Trabzonspor'dan 5 gollük galibiyet!", "Trabzonspor sahasında rakibini farklı yendi.")
r = prep(a, E_old, standings=table(now_rows), data={})
check(a.get("standing_line") == "Bu sonuçla Trabzonspor 31 puanla 3. sırada.", f"S5 kıyassız: {a.get('standing_line')}")
# Süper Lig dışı: satır yok
EU = {"uefa.europa": [ev(9, "Lyon", "Galatasaray", 1, 2, lg="uefa.europa")]}
a = art("Galatasaray Avrupa Ligi'nde Lyon'u yendi", "Galatasaray deplasmanda kazandı.")
r = prep(a, EU, standings=table(now_rows), data={})
check(r.ok and not a.get("standing_line"), "S5: Süper Lig dışı maçta satır yok")

# ---------------- bot.py bağlantısı ve kart ----------------
bot = importlib.import_module("bot")
art_ = art("Trabzonspor'dan 5 gollük galibiyet", "Trabzonspor sahasında rakibini 5-0 yendi. Onuachu ve Trezeguet gol attı.")
art_["standing_line"] = "Bu sonuçla Trabzonspor 31 puanla 3. sıraya yükseldi."
cap = bot.build_caption(art_)
check("📊 Bu sonuçla Trabzonspor 31 puanla 3. sıraya yükseldi." in cap, "açıklamada 📊 satırı")
bot.POST_IMAGE = OUT / "puan_etkisi_ornek.jpg"
bot.build_feed_post_image("SÜPER LİG", "Trabzonspor'dan 5 gollük galibiyet: Trabzonspor 5-0 Kayserispor",
                          "Trabzonspor 5-0 Kayserispor. Onuachu 12' ve Trezeguet 40' (pen.) gol attı; Trabzonspor sahasında rakibini farklı yendi.",
                          "t", "20.12.2026 • 18:00 TSİ", standing=art_["standing_line"])
check(bot.POST_IMAGE.exists(), "kart çizildi")
d = {"urls": [], "today_items": []}
bot._spor_metin_hazirla = bot._spor_metin_hazirla  # import edilebilir
print("TAMAM")
