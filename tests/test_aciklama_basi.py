# -*- coding: utf-8 -*-
"""30.12.2026: açıklama haberin ilk cümlesi düşmüş, öznesiz ve küçük harfle çıktı. Ağ yok. İki repoda aynı dosya."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("IG_USER_ID", "123")
os.environ.setdefault("IG_ACCESS_TOKEN", "tok")
os.environ["GEMINI_API_KEY"] = ""
import bot  # noqa: E402
import isimsiz  # noqa: E402

# Yayınlanan gerçek metinler: (başlık, özet)
CASES = [
    ("Beşiktaş, Vaclav Cerny'den kendisine kulüp bulmasını istedi",
     "Ara transfer döneminde sağ kanada takviye yapmak isteyen Beşiktaş, diğer yandan yabancı oyuncu kontenjanında yer açmak "
     "için çalışmalarını sürdürüyor. siyah-beyazlılar, bu bölgeye yeni bir transfer yapılmasının ardından Vaclav Cerny ile "
     "yollarını ayırmayı planlıyor. Futbol Direktörü Önder Özen'in 29 yaşındaki futbolcudan kulüp bulmasını istediği belirtildi."),
    ("Napoli, Barış Alper Yılmaz için takas teklif edecek",
     "İtalyan basınında yer alan haberlere göre Napoli, Galatasaray'da forma giyen Barış Alper Yılmaz'ı kadrosuna katmak için "
     "harekete geçti. Napoli'nin bu transfer için Noa Lang'i takas formülüne dahil edebileceği öne sürüldü."),
    ("Balogun'dan Galatasaray formalı paylaşım",
     "Monaco forması giyen Folarin Balogun, sosyal medya hesabından Galatasaray formasıyla antrenman yaptığı fotoğrafları "
     "paylaştı. Ismail Jakobs'un 4 numaralı formasıyla görünen 25 yaşındaki futbolcunun bu paylaşımı ilgi gördü."),
    ("Samsunspor Başkanı Yüksel Yıldırım taraftara seslendi",
     "Samsunspor Başkanı Yüksel Yıldırım, açıklamasında taraftarlara umutsuzluğa kapılmama çağrısı yaptı. Yıldırım, "
     "\"Hatalarımızı düzelteceğiz. Eksiklerimizi biliyoruz\" ifadelerini kullandı. Samsunspor 14 puanla 12. sırada yer alıyor."),
]
for title, summary in CASES:
    want = summary.replace(". siyah-", ". Siyah-")
    cap = bot.build_caption({"title": title, "summary": summary, "category": "SPOR", "source": "A Spor", "link": ""}, reel=True)
    assert want in cap, cap
    card = bot.build_direct_card_summary(title, summary)  # Gemini yokken kart metni de aynı yoldan geçer
    assert card and want.startswith(card), card

fit = bot.fit_clean_summary
assert fit("istanbul'da oynanan maçı Fenerbahçe kazandı.").startswith("İstanbul'da")
for text in ("iPhone 18 modelinin satışı Türkiye'de başladı.", "e-Devlet üzerinden başvurular bugün başladı."):
    assert fit(text) == text, fit(text)

# Gemini açıklamasının ilk cümlesi atılacaksa kalanı tek başına yayınlanmaz; sonraki cümle atılırsa ilk cümle kalır
SRC = ("Beşiktaş, Vaclav Cerny ile yollarını ayırmayı planlıyor ve kanat oyuncusu için teklif bekliyor. "
       "Futbolcu bu sezon 26 karşılaşmada görev aldı ve takımına 6 gol ile 2 asistlik katkı sağladı.")
FIRST, SECOND = SRC.split(". ", 1)[0] + ".", SRC.split(". ", 1)[1]
BAD = "Beşiktaş, Vaclav Cerny için Galatasaray ile görüşüyor."
assert isimsiz.valid_summary(f"{BAD} {SECOND}", SRC) == ""
assert isimsiz.valid_summary(f"{FIRST} {BAD} {SECOND}", SRC) == SRC
print("tamam")
