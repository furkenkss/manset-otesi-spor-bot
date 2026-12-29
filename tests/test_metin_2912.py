# -*- coding: utf-8 -*-
"""29.12.2026: yarım alıntıyla başlayan açıklama, "İşte/beklenen açıklama" başlığı, söylenti kesin gibi."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot  # noqa: E402
import isimsiz  # noqa: E402

TEXT = ('Başkan, sosyal medya hesabından açıklama yaptı. Yıldırım, "Hatalarımızı düzelteceğiz. Eksiklerimizi '
        'biliyoruz ve çalışıyoruz" ifadelerini kullandı. Samsunspor 14 puanla 12. sırada yer alıyor.')
for limit in (1100, 280, 150):
    out = bot.fit_clean_summary(TEXT, max_chars=limit, wrap_width=42, max_lines=30, prefer_facts=True)
    assert out and out.count('"') % 2 == 0, (limit, out)
    assert "Eksiklerimizi" not in out or 'Yıldırım, "Hatalarımızı' in out, (limit, out)
assert bot.split_turkish_sentences('Kulüp duyurdu. Hoca, "Yarım kalan söz. Devamı yok') == ["Kulüp duyurdu."]
assert bot.fit_clean_summary('Hoca maçtan sonra "Çok iyi oynadık."', max_chars=200, wrap_width=42, max_lines=5)

for t in ("İddia: İşte Celta Vigo'nun Lukaku'ya yaptığı teklif. Fenerbahçe'den ayrılmak için bunu istiyor",
          "İddia: Ve Napoli'den Beşiktaş için resmi açıklama geldi. Hem Politano hem de Rrahmani kararı verildi",
          "Ve Orban için Amedspor'dan beklenen transfer açıklaması sonunda geldi"):
    assert isimsiz.incomplete(t) and not isimsiz.clearly_ok(t), t
for t in ("Mahkeme, eski başkan hakkında tutuklama kararı verildi",
          "Amedspor'dan Orban açıklaması geldi: \"Göndermiyoruz\""):
    assert not isimsiz.incomplete(t), t

art = {"title": "Barış Alper Yılmaz için Napoli'den takas teklifi",
       "summary": "İtalyan basınında yer alan haberlere göre Napoli harekete geçti."}
isimsiz.apply(art, generate=lambda *a, **k: None, fetch_text=lambda link: "")  # yapay zekâ yoksa bekler, işaretlemez
assert not art["title"].startswith("İddia")
isimsiz.judge = lambda *a, **k: {"anlasiliyor": True, "bilgi_var": True, "soylenti": False, "ozet": "", "baslik": ""}
isimsiz.apply(art, generate=object(), fetch_text=lambda link: "")
assert art["title"].startswith("İddia: "), art["title"]
print("tamam")
