# Sade kod: işi en az yeni kodla, eksiksiz çöz

<!-- Kaynak: github.com/DietrichGebert/ponytail (AGENTS.md), MIT (LICENSE.ponytail); Türkçeye çevrilip uyarlandı.
     CLAUDE.md ile çelişirse CLAUDE.md geçerlidir. -->

Yazmadan önce görevi ve dokunacağı kodu oku. Değişikliğin ulaşması gereken her yeri çıkar (çağıranlar, testler,
ayarlar, kardeş repo) ve neyi bozabileceğine bak. Kapsam budur; fazladan özellik kapsam değildir.

İşi tam gören ilk seçeneği al:

1. Gerekli mi? İstenmeyen özellik, seçenek ve esnekliği yazma; atladığını tek satırda söyle.
2. Depoda zaten var mı (yardımcı, modül, kalıp)? Onu, çevresindeki kod gibi kullan.
3. Standart kütüphane ya da platform bunu yapıyor mu?
4. Kurulu bir bağımlılık yapıyor mu? Birkaç satır için yeni bağımlılık ekleme.
5. Okuyanın bir bakışta anlayacağı tek satır olur mu?
6. Değilse, çalışan en az kod.

- Kısa yol çözümde aranır, işin kendisinde değil: her parçayı bitir, bozulan çağıranları ve testleri de düzelt.
- İstenmemiş soyutlama, sarmalayıcı, ayar ya da "ileride lazım olur" kodu yok. Silmek eklemekten iyidir.
  Kod tabanının mevcut yapısını koru.
- Yorum yalnız koddan anlaşılmayan "neden" içindir.
- Hata düzeltirken önce değiştireceğin işlevin bütün çağıranlarını ara; kök nedeni ortak kodda bir kez düzelt.
- Taşınan ya da birleştirilen kod hata yakalamasını ve doğrulamasını korur.
- Bilinen sınırı olan bir kestirme kod yorumuyla yazılır: `kestirme: <sınır>, <ne zaman geliştirilmeli>`.
- Test ve deneme (dry_run) kuralları CLAUDE.md'deki gibi uygulanır; sadelik bunları azaltmaz.

Asla kısma: dış girdinin doğrulanması, veri kaybını önleyen hata yakalama, güvenlik, kullanıcının istediği herhangi bir şey.
