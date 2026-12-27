---
name: youtube-shorts
description: YouTube Shorts başlığı, ilk karesi, yeni Shorts türü ya da izlenme sonuçları üzerinde çalışırken kullan.
---

<!-- Kaynak: github.com/Jakeschincariol/youtube-agent-skill ve github.com/AgriciDaniel/claude-youtube (MIT, LICENSE);
     yalnız metin, projeye uyarlandı. Kaynaklardaki doğrulanmamış eşik ve yüzdeler bilerek alınmadı. -->

# YouTube Shorts kontrol listesi

CLAUDE.md ve `shorts_denetim.py` kuralları (tık tuzağı, bahis dili, cevabı ele verme, tekrar, güvenli alan)
bu listeden üstündür; burada tekrar edilmez.

## Video
1. İlk kare: selam, logo açılışı, giriş yok. Konu ya da soru sessiz izlerken de okunur.
2. Başlık: önemli sözcük ilk ~40 karakterde. Abartı sıfatı yerine isim, sayı, tarih (yalnız kaynakta varsa).
3. Başlığın söylediği şey videoda karşılanır.
4. Son sahne doğal biçimde başa bağlanabiliyorsa bağla; ABONE OL şeridi, kariyer/logo cevabı ve
   "gerçek sonuç değildir" notu bozulmaz.
5. Özgünlük: her videoda o videoya özgü bir bilgi olsun (`shorts_tespit.py`).

## Ölçüm (YouTube Studio'dan elle)
- Bak: "izlendi / kaydırıldı" oranı, ortalama izlenme yüzdesi, etkileşimli izlenme, kazanılan abone.
- Kendi türlerimizi birbiriyle karşılaştır; dışarıdan eşik alma, birkaç videoyla hüküm verme.
- En büyük tek kaybı ve ona karşı tek değişikliği yaz; sonucu görmeden ikinciyi ekleme.
- Sayıyı görmeden tahmin yürütme; elde veri yoksa iste.
