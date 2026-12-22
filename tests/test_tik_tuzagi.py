"""Tık tuzağı başlık katmanı (ağ yok, Gemini yok). Çalıştır: python3 tests/test_tik_tuzagi.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import neutral_headline as N  # noqa: E402

CASES = [
    ("Vlahovic'in niyetini öğrenen Premier Lig kulüpleri neye uğradığını şaşırdı! Beşiktaşlılar mest oldu",
     "Vlahovic'in niyetini öğrenen Premier Lig kulüpleri şaşırdı"),
    ('Richarlison transferi Galatasaray\'ın önünü açtı. Sane "Tamam" dediği an fitil ateşlenecek',
     "Richarlison transferi Galatasaray'ın önünü açtı"),
    ('Anadolu kulübünden Montella\'ya tarihi teklif. İtalyanlar bir anda ortaya çıkıp "Bize gelsin" dedi',
     'Anadolu kulübünden Montella\'ya tarihi teklif. İtalyanlar "Bize gelsin" dedi'),
    ('Nübel\'den flaş Süper Lig itirafı! "Başka bir seviyede" diyerek 3 isim verdi, biri ezeli rakipten',
     'Nübel\'den Süper Lig itirafı. "Başka bir seviyede" diyerek 3 isim verdi, biri ezeli rakipten'),
    ("Okan Buruk'un olay yaratan sözleri gündem oldu", "Okan Buruk'un sözleri gündem oldu"),
    ("Yok artık! Galatasaray'dan Osimhen için yeni teklif", "Galatasaray'dan Osimhen için yeni teklif"),
    ("Arda Güler'in golü herkesi şaşırttı", "Arda Güler'in golü dikkat çekti"),
]
for src, want in CASES:
    got = N.neutralize_title(src, use_ai=False)[0]
    assert got == want, f"{src}\n -> {got}\n != {want}"

# Dokunulmaması gerekenler
for t in ["Flaş TV yayın hayatına yeniden başlıyor", "Telefonlarda flaş bellek dönemi sona eriyor",
          "Şok market zinciri yeni şube açtı", "Beşiktaş Fuzul-Fenerbahçe Tarfin", "Messi bakın ne dedi",
          "Fenerbahçe'de korkutan sakatlık: Hastaneye kaldırıldı", "Manchester City 2-1 Hull City (Premier Lig)"]:
    assert N.clean_clickbait(t) == t, f"{t} -> {N.clean_clickbait(t)}"

# Gemini önerisi reddedilse de tık tuzağı temizlenmiş başlık gider
N._ai_rewrite = lambda *a, **k: "Bambaşka uydurma sözcüklerden oluşan alakasız cümle"
got = N.neutralize_title("Flaş! Galatasaray'dan olay yaratan teklif, ortalık karıştı")[0]
assert "olay yaratan" not in got and "ortalık" not in got and "Flaş" not in got, got

# Belirsiz kısa başlık: özette karşılığı varsa tamamlanır, yoksa aynen kalır; title_orig korunur
art = {"title": "Haaland için 310 milyon Euro",
       "summary": "Real Madrid, Haaland için 310 milyon Euro ödemeye hazırlanıyor. Kulüpten açıklama yok."}
N.apply_neutral_title(art, use_ai=False)
assert art["title"] == "Real Madrid, Haaland için 310 milyon Euro ödemeye hazırlanıyor", art
assert art["title_orig"] == "Haaland için 310 milyon Euro"
for summary in ["", "Haaland'ın geleceği konuşuluyor.", "Bu rakam Haaland için 310 milyon Euro olarak konuşuluyor."]:
    art = {"title": "Haaland için 310 milyon Euro", "summary": summary}
    N.apply_neutral_title(art, use_ai=False)
    assert art["title"] == "Haaland için 310 milyon Euro" and "title_orig" not in art, art
print("TÜM TESTLER GEÇTİ")
