"""Açıklamaya site menüsü/editör satırı girmesin (ağ yok). Çalıştır: python3 tests/test_site_artigi.py"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
import bot
import site_artigi  # noqa: E402
from site_artigi import strip_site_header as s  # noqa: E402

BODY = "Trendyol Süper Lig'in 16. haftası bugün oynanan tek maçla tamamlandı. Trabzonspor, Kocaelispor'a 1-0 mağlup oldu."
NTV = ("Trend: # Transfer # Süper Lig # Futbol Galatasaray | Fenerbahçe | Beşiktaş Spor Haberleri Foto Galeri Trendyol Süper "
       "Lig'de 2026 Yılını Galatasaray Zirvede Bitirdi: Puan Durumu Ve Ara Dönüşü Fikstür 21.12.2026 22:30 Süper Lig'de 16. "
       "hafta maçları tamamlandı. 21.12.2026 22:30 Anadolu Ajansı " + BODY)
# 21-22.12.2026'da görülen gerçek metinler: (metin, başlık, beklenen)
CASES = [
    (NTV, "2026 yılını Galatasaray zirvede bitirdi", BODY),
    ("Futbol Haberleri Berkan Kutlu'dan Trabzonspor maçı sonrası transfer itirafı Trabzonspor Kocaelispor Süper Lig Berkan Kutlu'dan "
     "Trabzonspor maçı sonrası transfer itirafı Editör: Orhan Gülek Berkan Kutlu, Trabzonspor-Kocaelispor maçının ardından konuştu.",
     "Berkan Kutlu'dan Trabzonspor maçı sonrası transfer itirafı", "Berkan Kutlu, Trabzonspor-Kocaelispor maçının ardından konuştu."),
    ("Dış Haber Haberleri FIFA'dan Kayserispor'a ağır fatura: Faiz de işleyecek! Kayserispor TFF 1. Lig FIFA FIFA'dan Kayserispor'a "
     "ağır fatura: Faiz de işleyecek! Editör: Orhan Gülek FIFA, Kayserispor'un eski futbolcuları için karar verdi.",
     "FIFA'dan Kayserispor'a ağır fatura: Faiz de işleyecek", "FIFA, Kayserispor'un eski futbolcuları için karar verdi."),
    ("HABERLER Gündem Haberleri Eski AYM Başkanı Özkaya'dan Cumhurbaşkanı Erdoğan'a veda ziyareti Eski Anayasa Mahkemesi (AYM) Başkanı "
     "Kadir Özkaya, veda ziyaretinde bulundu. Haberlerimizi Google’da Takip Edin",
     "Eski AYM Başkanı Özkaya'dan Cumhurbaşkanı Erdoğan'a veda ziyareti",
     "Eski Anayasa Mahkemesi (AYM) Başkanı Kadir Özkaya, veda ziyaretinde bulundu."),
    ("Son Dakika Haberleri... İBB Davası kapsamında Ekrem İmamoğlu hakkında hapis cezası istendi. Devamı için tıklayınız",
     "İBB Davası'nda gelişme", "İBB Davası kapsamında Ekrem İmamoğlu hakkında hapis cezası istendi."),
    ("TBF Başkanı Hidayet Türkoğlu, Dünya Basketbol Günü için kutlama mesajı yayımladı. | Anadolu Ajansı", "TBF Başkanı",
     "TBF Başkanı Hidayet Türkoğlu, Dünya Basketbol Günü için kutlama mesajı yayımladı."),
    # Normal metin değişmez (içinde tarih/başlık geçse de)
    (BODY, "Trabzonspor yenildi", BODY),
    ("Maç 21.12.2026 22:30 itibarıyla başladı ve ev sahibi takım sahadan galip ayrıldı.", "Maç başladı",
     "Maç 21.12.2026 22:30 itibarıyla başladı ve ev sahibi takım sahadan galip ayrıldı."),
    ("Deprem haberleri sonrası vatandaşlar parklarda sabahladı, ekipler çalışmalarını sürdürüyor.", "Deprem",
     "Deprem haberleri sonrası vatandaşlar parklarda sabahladı, ekipler çalışmalarını sürdürüyor."),
]
for text, title, want in CASES:
    got = s(text, title)
    assert got == want, f"\n  got : {got}\n  want: {want}"
assert s("Resmi Beşiktaş'ın sezon başında kadrosuna kattığı kaleci konuştu.", "") == "Beşiktaş'ın sezon başında kadrosuna kattığı kaleci konuştu."
assert s("Resmi Gazete'de yayımlanan karar yürürlüğe girdi.", "").startswith("Resmi Gazete")
assert s("", "x") == "" and s(None, "x") == ""


class R:
    status_code = 200
    text = f"<title>2026 yılını Galatasaray zirvede bitirdi | Süper Lig</title><p>{NTV}</p>"


bot.requests.get = lambda *a, **k: R()
got = bot.enrich_summary_from_url("https://x/1", "", title="2026 yılını Galatasaray zirvede bitirdi")
assert got == BODY, got

# CNN Türk (23.12.2026): <article> içindeki svg <path> etiketi paragraf sayılıyor, yan menü haber metnine giriyordu
MENU = ('<svg><path d="M11 5L7 9"/></svg></button><h2>Son Dakika Haberler</h2><a>10:46 Merkez Bankası açıkladı! Vatandaşın enflasyon '
        'algısı yükseldi</a><h2>Öne Çıkanlar</h2><a>Zemheri başladı ama kara kış gelmedi!</a>')
RSS = "Fenerbahçe Başkan Vekili Barış Göktürk, istifa ettiğini açıkladı."


class C:
    status_code = 200
    text = f"<title>Barış Göktürk istifa etti</title><article>{MENU}<p>Kısa.</p></article>"


bot.requests.get = lambda *a, **k: C()
assert bot.enrich_summary_from_url("https://x/2", RSS, title="Barış Göktürk istifa etti") == RSS
C.text = f'<title>Barış Göktürk istifa etti</title><article><p class="a">{RSS} Kararını kulüp yönetimine iletti.</p>{MENU}<p>Kısa.</p></article>'
assert bot.enrich_summary_from_url("https://x/3", RSS, title="Barış Göktürk istifa etti") == f"{RSS} Kararını kulüp yönetimine iletti."

# Kısa kulüp haberi geçer, ekonomi haberi yine elenir
A = {"title": "Barış Göktürk istifa etti", "summary": RSS, "tier": 1, "lang": "tr", "corroborations": 3}
assert bot.verify_sports_relevance(dict(A))
assert not bot.verify_sports_relevance({**A, "corroborations": 1})
assert not bot.verify_sports_relevance({**A, "title": "Merkez Bankası enflasyon beklentisini açıkladı", "summary": "Fenerbahçe Üniversitesi uzmanı enflasyon ve faiz kararını yorumladı."})

# Reklam kutusu: "SPONSORLU" başlığından sonrası ve iki kez geçen tanıtım satırı metne girmez
AD = "<p>Balayınızı Kıbrıs’ın En Lüks Otellerinde Geçirin!</p>"
BODY2 = f'<p>{RSS} Kararını kulüp yönetimine iletti.</p>'
for tail in (f"<span>SPONSORLU</span>{AD}", AD + AD, f"<h3>ÖNE ÇIKANLAR</h3>{AD}"):
    C.text = f"<title>Barış Göktürk istifa etti</title><article>{BODY2}{tail}</article>"
    got = bot.enrich_summary_from_url("https://x/4", RSS, title="Barış Göktürk istifa etti")
    assert got == f"{RSS} Kararını kulüp yönetimine iletti.", got
C.text = f"<title>Barış Göktürk istifa etti</title><article><h3>En Çok Okunanlar</h3>{BODY2}</article>"
assert "Kararını" in bot.enrich_summary_from_url("https://x/5", RSS, title="Barış Göktürk istifa etti")
# 24.12.2026: "sıcak gelişme" notu karta basıldı
got = site_artigi.strip_site_header("Barış Göktürk görevinden istifa ettiğini açıkladı. Bu bir sıcak gelişme haberidir. Kısa süre içinde güncellenecektir. Güncellemeler için sayfayı lütfen tekrar ziyaret edin.")
assert got.strip() == "Barış Göktürk görevinden istifa ettiğini açıkladı.", got
print("TÜM TESTLER GEÇTİ")

# 23.12.2026: AA bülten notunun son cümlesi açıklamada kalmıştı
import site_artigi as _sa  # noqa: E402
_t = "Göktürk istifa ettiğini açıkladı. Bu bir sıcak gelişme haberidir. 'de @anadoluajansi ve X’te @AACanli hesaplarını takip edebilirsiniz."
assert _sa.strip_site_header(_t).strip() == "Göktürk istifa ettiğini açıkladı.", repr(_sa.strip_site_header(_t))
