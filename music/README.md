# Telifsiz Reels müzikleri

Bot her Reels için müziği şu sırayla seçer:

1. **Bu klasördeki kütüphane** (`manifest.json` içindeki `tracks`). Pixabay Music gibi ticari kullanıma açık,
   atıf istemeyen parçaları indirip buraya koy (mp3, 1–3 MB), `manifest.json`'a lisansıyla birlikte ekle.
   Lisansı yazılmayan parça kullanılmaz.
2. **Freesound CC0** (`FREESOUND_API_KEY` secret'ı varsa): yalnızca Creative Commons 0 (kamu malı) parçalar.
3. **Botun kendi sentez müziği** (her zaman çalışır, lisans gerektirmez).

Kullanılan her parçanın kaynağı ve lisansı `posted.json` > `media_licenses` içine yazılır.
TV, dizi, şarkı (sanatçı kaydı) veya kulüp marşı **eklenmez**.
