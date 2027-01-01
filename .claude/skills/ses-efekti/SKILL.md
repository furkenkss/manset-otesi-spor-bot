---
name: ses-efekti
description: Videolara yeni ses efekti ya da müzik eklerken, var olanı değiştirirken kullan.
---
Botlar bunları çalıştırmaz; efekt bir kez üretilip depoya konur.

- Üretim: [earshot](https://github.com/Leonxlnx/earshot) (MIT; ürettiği ses atıfsız ve ticari kullanılabilir).
  `pip install "earshot @ git+https://github.com/Leonxlnx/earshot"`, sonra
  `earshot make "a fast airy whoosh transition" -o gecis.wav --n 3 --seed 3`.
- Denetim: [sfxwright](https://github.com/m4bwav/sfxwright) (MIT), `python -I skills/sfxwright/scripts/sfx.py check *.wav`
  (kırpılma, tık, kesik son). İşaret "dinle" demektir; beğeniye kulak karar verir.
- Yeri: `assets/sfx/` (mono 44,1 kHz wav); karıştırma `video_reels.add_sfx`. Kanca süresi (1,9 sn) değişirse
  oradaki `adelay` de değişir. Bu klasör ve işlev iki repoda aynıdır.
- Müzik: `music/manifest.json` > Freesound CC0 > Openverse CC0 > sentez (`video_reels.prepare_music`).
  Openverse anahtarsız aramayı IP başına günde yaklaşık 10 ile sınırlar; dolunca sentez müzik çıkar.
