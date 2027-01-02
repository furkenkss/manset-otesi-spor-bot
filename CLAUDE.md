# Manşet Ötesi Spor Botu (@mansetotesispor)

GitHub Actions üzerinde cron ile çalışan Instagram haber otomasyonu. Sunucu yok; her tur bir workflow çalıştırmasıdır.
Kardeş repo: `furkenkss/manset-otesi-bot` (@manset.otesi, haber botu; `telegram_sync.py` orada). Kodun büyük kısmı iki repoda aynıdır, ayrı bakım gerekir.

## Akış
RSS'ten haber çek → kaynak güvenilirliği + çapraz doğrulama + tekrar kontrolü → Gemini ile özet/görsel denetimi →
Pillow/ffmpeg ile kart, Story, Reels üret → medyayı herkese açık URL'ye koy → Instagram Graph API ile yayınla →
`posted.json` güncelle ve commit'le.

## Kalıcı kararlar (kullanıcının)
- Yeni içerik: ayrıntı bütün platformlarda aynı, tek platforma düzeltme yapma. Haber içeriği net ve sade olur; slogan yok.
- **Kapalı, kullanıcı istemeden açma:** `silinen_esitle.py` (`SILINEN_SIL`), `deneme_reels.py` (`TRIAL_REELS`), `ai_illustration.py` (`AI_ILLUSTRATION`).
- Videoda **kancaya aşırı önem**: her haber videosu dev puntolu kutularla açılır (`dikey_kart.intro`). X'e kapak basılmaz.
- Yayıncının "SON DAKİKA" görseli, bulanık ya da habere uymayan klip ve fotoğraf kullanılmaz; "fotoğraftan video" (parallax) beğenilmedi.
- Transfer söylentisi "İddia:" ile işaretlenir. Kim/ne olduğu başlıktan anlaşılmayan, eski ya da haber olmayan içerik paylaşılmaz.
- Tema: Sevgililer Günü ve kandil yok.
- Aynı olay iki kez paylaşılmaz; paylaşım tekrarı kullanıcının en önemli şikâyetidir.
- Takımla ilgili her paylaşımda orijinal kulüp logosu görünür. TikTok'ta logo denemesi sürüyor (2.01.2027, bir logolu bir logosuz); edge-tts kullanılmaz.
- Misket yarışı, penaltı düellosu, arşiv/genel geçmiş içeriği ve Pazar "Efsaneler" kaldırıldı, geri ekleme.
- Fikstür, NBA programı ve NBA sonuçları akışa gitmez, yalnız Story. Hafta Sonu Rehberi yalnız derbi haftasında.
- YouTube'a yalnız yarışma gitmez; içerik çeşitli olur.

## Dosyalar
**Bir dosyaya dokunmadan ya da yeni özellik önermeden önce ayrıntısını oku:** `grep -F '<dosya>' DOSYALAR.md` (kural, geçmiş hata, eşik ve test adı orada).
Dosya adına bağlı olmayan dersler (deprem eşiği, son dakika, izlenme ölçümü...) da orada: `grep '^| [^`]' DOSYALAR.md`
Yeni dosya ya da kural: ayrıntı `DOSYALAR.md`'ye, buraya yalnız tek kısa satır. Bu dosya 200 satırı geçmesin.

- `bot.py`: Ana akış, haber seçimi, caption, kart/Reels üretimi, Instagram yayını
- `ai_editor_agent.py`: Gemini Vision yayın ajanı
- `gemini_client.py`: Gemini istemcisi, model yedekleri, kota
- `graph_config.py`: Meta API adresi ve sürümü
- `media_host.py`: Görsel/videoyu Instagram'ın indireceği adrese koyar
- `editorial_team.py`: Metin/UI temizliği, editör ajanları, paylaşım uzmanı
- `board_upgrades.py`, `growth_engine_v2.py`, `growth_and_ops.py`, `ops_plus.py`, `media_hd.py`: Büyüme, operasyon, bildirim, HD görsel modülleri
- `original_content.py` + `content_bank/`: Telifsiz özgün bilgi carousel'ları
- `cronjob_sync.py` + `cronjob_sync.yml`: cron-job.org köprüsü (zamanlama)
- `category_desks.py`: Kategori masaları, video vaadi, deprem eşiği
- `account_guard.py`: Hesap koruma, Meta API sayacı ve kotası, akış duraklatma
- `video_reels.py` + `data_reels.py` + `assets/` + `music/`: Telifsiz video Reels; data_reels: veri Reels'leri
- `acil.py` + `acil_tarama.py`: Acil şerit: son dakika bekleyen turu beklemez
- `tema.py`: Özel gün temaları
- `dry_run.py`: DRY_RUN=1 deneme modu
- `sports_history.py` + `assets/spor_tarihte_bugun.json`: Sporda tarihte bugün
- `sports_cards.py`: NBA gece sonuçları, tam Süper Lig puan durumu ve maç sonu kartı tasarımları
- `tek_mac.py`: Tek maçlık listede dolu sayfa
- `mac_sonu_video.py`: Animasyonlu maç sonu videosu
- `mac_sonu_hf.py` + `assets/mac_sonu_hf/`: Maç sonu sahnesi (HyperFrames)
- `hf_sahne.py` + `assets/mac_sonu_hf/{fikstur,quiz}.html`: Fikstür ve quiz Reels'i (HyperFrames)
- `gecenin_sonuclari.py`: Gecenin sonuçları carousel'ı ve Story'si
- `deneme_haftasi.py`: 3-9 Ocak az ama güçlü denemesi (video/Story kararı)
- `insights_weekly.py`: Haftalık etkileşim raporu
- `weekly_quiz.py`: Pazar testi carousel'ı
- `match_preview.py`: Maç önü "Kim kazanır?" Story'si
- `match_day_card.py`: Maç günü kartı
- `ai_illustration.py`: KAPALI: yapay zekâ çizimleri
- `cizim_denetcisi.py`: Yapay zekâ çizim denetçisi
- `foto_uygunluk.py`: Yedek fotoğraf/video aynı olaydan mı
- `shorts_siralama.py`: Shorts tür planı ve sıralama videosu
- `shorts_kanca.py` + `araclar/youtube_kapak.py`: Shorts kapağı ve kancası
- `shorts_telegram.py`: Shorts elle denemesi
- `youtube_mac_sonu.py`: Maç sonu Reels'i Shorts'a da
- `facebook_reels.py`: Reels'i Facebook sayfasına da yükler
- `youtube_shorts_bot.yml` + `shorts_generator.py` + `shorts_content.py` + `yt_uploader.py`: YouTube Shorts botu
- `shorts_oyun.py` + `shorts_oyun_ek.py` + `content_bank/shorts_kariyer.json` + `assets/fonts/`: Oyun videoları (kariyer, derbi, lig yarışı)
- `shorts_oyun_yeni.py` + `assets/mac_sonu_hf/{rules,blind,memory}.html`: Kural anlatımı, kör sıralama, hafıza oyunu
- `shorts_tespit.py`: Videonun verisinden tek tespit cümlesi
- `shorts_logo.py`: Shorts'ta kulüp logosu/bayrak
- `shorts_denetim.py`: Shorts denetçisi
- `tiktok_telegram.py` + `tiktok_telegram.yml`: TikTok sürümü ve teslimi
- `buffer_tiktok.py`: TikTok otomatik yayını (Buffer)
- `ayni_olay.py`: Aynı olay iki kez paylaşılmaz
- `isimsiz.py`: Kim/ne belli olmayan başlığı eler, kısa kancayı yazar
- `ozet_satiri.py`: Özet listelerinde asıl bilgi cümlesi
- `site_artigi.py`: Sayfadan çekilen metindeki menü/etiket artığını siler
- `aciklama_denetcisi.py`: Açıklama metni denetçisi
- `son_denetim.py`: Her paylaşımdan önceki son denetim kapısı
- `takim_logo.py` + `assets/takim_logolari.json`: Her takım paylaşımında kulüp logosu
- `bot.COUNTRY_LEAGUES` / `group_rows_by_country`: Maç listeleri ülke başlıklarıyla
- `gunluk_seri.py`: Günlük Reels serisi
- `oyun_reels.py`: Instagram oyun Reels'i
- `quiz_reels.py`: 3 soruluk quiz Reels'i
- `gol_maket.py` + `gol_maket_veri.py` + `gol_maket_sahne.py` + `gol_maket_ses.py` + `assets/gol_maket/`: Oyuncak maket gol Reels'i
- `deger_siralamasi.py` + `content_bank/takim_degerleri.json`: En değerli 20 takım
- `haftalik_siralama.py`: Haftalık puan durumu / gol krallığı serisi
- `hf_kart.py` + `assets/mac_sonu_hf/kart.html`: Haber kartı videosu (HyperFrames)
- `post_reels.py`: Tek görselli gönderiyi Reels'e çevirir
- `yollar_ayrildi.py`: Ayrılık haberi kartları
- `kisi_foto.py`: Kişi fotoğrafı yalnız kaynakla doğrulanır
- `gorsel_secimi.py`: Haber fotoğrafı ve stok klip denetimi
- `kalite.py` + `foto_buyut.py`: En az Full HD görsel/video
- `carousel_link.py`: Carousel yayınlanınca gönderi linki Telegram'a gider
- `kulup_duyuru.py`: Kulübün resmi açıklaması kartı
- `bas_denetci.py` + `bas_denetci.yml`: Yayınlanan gönderiyi sonradan okuyan baş denetçi
- `silinen_esitle.py`: KAPALI: silinen gönderinin kopyalarını siler
- `araclar/gonderi_dokum.py` + `gonderi_dokum.yml`: Günlük denetim dökümü (yalnız okur)
- `yil_ozeti.py` + `yarin.py` + `sahne_reels.py` + `assets/yil_ozeti_2026.json`: 2026'da takımın, her akşam Yarın ne var
- `kapak.py`: Reels kapağı
- `deneme_reels.py`: KAPALI: deneme Reels'i
- `spor_gorseli.py`: Fotoğrafsız spor kartına görsel
- `dikey_kart.py`: Haberin 9:16 kartı ve kanca (intro)
- `x_paylasim.py`: X paylaşımı (Buffer)
- `x_analiz.py`: X günlük analizi
- `.claude/agents/`: Ajan ekibi (botlar kullanmaz)
- `.claude/rules/sade-kod.md`: Sade kod kuralı
- `.claude/skills/youtube-shorts/`: Shorts başlık/ilk kare/ölçüm kontrol listesi
- `ilk11.py` + `iddia_karnesi.py` + `assets/iddia_tohum.json`: İlk 11'ini sen kur; iddia karnesi
- `transfer_panosu.py`: Devre arası transfer panosu
- `posted.json`: Paylaşılanlar, günlük sayaçlar, token kontrol tarihi

## Workflow'lar (`.github/workflows/`)
- `spor_bot.yml`: 12 Reels, 7 Post/özel kart (NBA, günün fikstürü, gecenin sonuçları, haber), 12 Story, 2 saatte bir son dakika/anlık büyük kulüp skor taraması (:56; haber botunun cron pencereleriyle çakışmasın diye cron dakikaları kaydırıldı, bkz. spor_bot.yml başlığı). Saatler TSİ = UTC+3, dakikalar GitHub yoğunluğundan kaçınmak için kasıtlı "tuhaf" (37, 7, 49...).
  Bot kendi içinde 45–150 sn rastgele bekler; `timeout-minutes: 40`. Zamanlanmış turlar tek `concurrency` grubunda (`queue: max`: bekleyen iptal edilmez); elle/tarayıcıyla başlatılan tur ayrı acil şeritte (`acil.py`).
- Checkout `ref` her zaman varsayılan dalın güncel ucudur (dry_run'da seçilen dal): varsayılan checkout tetik anındaki commit'i alır, concurrency'de bekleyen ikinci tur eski `posted.json` ile (slot kilidi yok) çalışıp çift paylaşım yapıyordu (20.12.2026). Özel paylaşım yayınında Meta rate-limit çıkar ve doğrulama sonuçsuzsa anahtar `_arm_special` ile 'yapıldı' yazılır; maç sonucu kartı yazılmaz, soğuma sonrası yeniden denenir (kickoff+11 sa, ertesi sabah 07–11 arası maçın tarihiyle).
- Futbol fikstürü/skor kaynağı: günün fikstürü ana kaynak Maçkolik (`fetch_mackolik_fixtures`, Türkçe adlar, ESPN'de olmayan Ziraat Türkiye Kupası ve TFF Süper Kupa), ESPN yedek. Maç Günü Story'si ve dört büyüklerin maç sonucu ESPN liglerine ek olarak Kupa maçlarını Maçkolik'ten alır (gol dakikası yok). Maçkolik ertelenen maçı `state=pre`, `substate=postponed` verir; ara sıra boş yanıt döner (3 deneme, sonra None).
- Kurulum `.github/scripts/kurulum.sh` (iki repoda aynı): paket indirme 90 sn'de bitmezse kesilir, ana Ubuntu sunucusuyla 2 kez daha denenir. Bottan önce çalışır, paylaşımı tekrarlatmaz. Yeni paket oraya eklenir.
- `posted.json` commit adımı `if: always()` ve çakışmada uzak sürümle birleştirip yeniden dener. Bu, yayın sonrası hata olsa bile tekrar paylaşımı önler; bozma.
- Telegram köprüsü ve `GH_SYNC_PAT` haber reposundadır; o köprü bu repoyu da günceller.
- `youtube_kontrol.yml`: yalnız elle, yalnız okur. `mode=izlenme`: bütün Shorts'ların izlenmesi. Verilen video kimliklerinin YouTube'daki gerçek görünürlüğünü yazar (`yt_uploader.py --check`).
- `gonderi_sil.yml`: yalnız elle. `araclar/gonderi_sil.py` verilen Instagram kısa kodlarını ve Facebook video kimliklerini SİLER (geri alınamaz; yalnız kullanıcı isteyince). Instagram silme `instagram_manage_contents` izni ister.
- `facebook_kontrol.yml`: yalnız elle. `araclar/facebook_kontrol.py` `FB_PAGE_TOKEN` ve `IG_ACCESS_TOKEN` için sayfa bağı, izin ve bitiş tarihini kontrol eder; yalnız okur, token yazdırmaz. `mode=izlenme` (`araclar/facebook_izlenme.py`) sayfadaki videoların izlenmesini kayda yazar (yalnız okur, hep başarılı biter). 27.12.2026 ölçümü: 11:00 TSİ'den sonraki ilk 5-6 video ~200+ izlenme alıyor, sonrakiler 0-10 (neden Meta'da belgelenmiş değil).
- `bot_durum.yml`: yalnız elle (workflow_dispatch). `araclar/bot_durum.py --actions --telegram` iki botun durumunu (kısıt/ısınma/gece/API engeli, son ve sıradaki paylaşım, son 24 saatin hatalı turları: canlı mı deneme mi) Telegram'a yollar. Yalnız okur; kurallar `account_guard.py`'den okunur, orada sabit adı değişirse rapor bilinen değere düşer.

## Telegram'a kendiliğinden bildirim yok (furkan 24.12.2026)
furkan Telegram'a bakmıyor, bildirimleri kapalı. Yukarıda "Telegram" diye geçen kendiliğinden bildirimlerin hepsi artık `kayit.yaz()` ile repodaki `bildirim_kaydi.jsonl`'a düşer (`send_ops_notification` dahil; iş akışının son adımı `.github/scripts/kayit_gonder.sh` main'e ekler, son 500 satır). Sabah denetimi bu dosyayı okur; kullanıcıdan bir şey gerekiyorsa proje sohbetinde söylenir. Carousel linki gönderilmez. Telegram'a yalnız istenen şey gider: komut köprüsü, elle çalıştırılan gönderimler, Buffer yayını olmazsa TikTok yedek videosu (spor). Yeni bildirim eklerken Telegram'a istek atma. Test: `tests/test_kayit.py`

## Deneme modu (DRY_RUN) ve zamanlama
- Actions > workflow > Run workflow > `dry_run` kutusu: bot gerçek RSS/ESPN/Gemini ile her şeyi üretir ama hiçbir şey yayınlamaz,
  `posted.json` commit edilmez; görseller ve açıklamalar (`log.jsonl`) `media` dalına `dryrun-*` adıyla konur (2 saat kalır).
  `media` dalı herkese açıktır ve eski commit'ler silinse de GitHub'da okunabilir: başka sitenin ham sayfasını ya da sır içerebilecek çıktıyı oraya koyma.
  `dry_run.publish_outputs` metin dosyalarındaki anahtar/token biçimlerini maskeler; bu yolu atlayıp `publish_media` ile metin yükleme. Test: `tests/test_deneme_sir.py`
  Her değişiklikten sonra önce deneme modunda çalıştırıp çıktıları gözle kontrol et.
- Yayın fonksiyonları (`publish_feed_post`, `publish_story`, `publish_reel`, carousel) yayınlarsa doğru (truthy), kurul reddederse False döner.
  Durum ("paylaşıldı") yalnızca yayın başarılıysa işaretlenmeli.
  Story'de "yeni post yayında / profildeki son gönderide" yazısı da yalnız o turdaki gönderi gerçekten yayınlandıysa çıkar
  (`story_from_post(post_live=...)`); gönderisiz Story bütün bilgiyi kendi içinde verir (`build_nba_results_story`).
  Carousel da kuruldan geçer (ilk slayt + açıklama). Reddedilen haberin linki işaretlenir (her turda takılmasın) ama sayaç artmaz.
- Özel paylaşımlar tam saat yerine zaman penceresinde çalışır (GitHub cron'u saatlerce gecikebiliyor). Spor botunda "yayın günü"
  04:00 TSİ'de başlar (`special_days` anahtarı); günlük sayaçlar (`daily_counts`) takvim gününe göredir.
- Her sabah 07:00 sonrası ilk tur dünün raporunu Telegram'a yollar (`maybe_send_daily_report`).

## Dikey (9:16) video ve Story'de sayfa adı yazılmaz (furkan 27.12.2026)
Reels, Story, Shorts, TikTok ve Facebook'ta uygulama kendi menüsünü ve profil adını videonun üstüne bindiriyor; gömülü
@hesap adı bunlarla üst üste biniyordu. Yeni dikey şablonda üst 250 px ve alt 360 px'e marka/hesap yazısı koyma; üstteki
"MÖ" rozeti ve ekran ortasındaki takip kapanışı kalır. 4:5 gönderi kartlarındaki imza aynen kalır.

## Yeni paylaşım türü eklerken: son denetim
- Instagram: yalnız `publish_feed_post` / `publish_carousel_post` / `publish_story` / `publish_reel` kullan, denetim kendiliğinden çalışır. Görseli `upload_to_imgbb` ile yükle (denetlenecek yerel dosyayı o kaydeder), Reels'i `OUTPUT_REEL`'e yaz. `media_publish`'i doğrudan çağırma: kilit `RuntimeError` verir.
- `main()` içinde yeni özel kartı `son_denetim.run_special(fonksiyon, ...)` ile çağır (fonksiyon paylaştıysa True döner): engellenen kart 'yapıldı' sayılmaz.
- Instagram dışı gönderim (Facebook, TikTok, Shorts): Instagram'da onaylanmış aynı video/görsel yeniden denetlenmez. Yalnız o platforma giden içerikte göndermeden önce `son_denetim.gate("reel", None, açıklama, handle, video=yol)` çağır (görsel için `gate("post", [yol], açıklama, handle)`); `None` dönerse gönderme, dönen açıklamayı kullan. Bu yolda ardından `son_denetim.consume_pass()` çağır ki izin başka yayına kalmasın.
- Yeni türün meşru tasarımı hata sanılıyorsa `_PROMPT` içindeki "HATA SAYILMAYANLAR" listesine ekle ve iki repoya kopyala. Test: `tests/test_son_denetim.py`, sonra `dry_run`.

## Özgün içerik ve zamanlama (cron-job.org)
- Özgün carousel'lar dış fotoğraf/metin kullanmaz; içerik `content_bank/*.json` içindedir. Yeni kart eklerken sayı/isim/tarih gibi eskiyen bilgi yazma; `validate_item` bozuk Türkçe ve site artığı içeren kartı atlar, kutuya sığmayan metni kesmez, kartı atlar.
- Durum `posted.json` içinde: `original_content.used` (kullanılan kart id'leri, banka bitince baştan döner, son 10 hariç), `special_days[gün]` içinde `original_am`/`original_pm`, `daily_counts[gün].originals`.
- `RUN_SLOT`: zamanlanmış turda cron'un UTC `HHMM` değeri (2 saatlik tarama için `auto`). cron-job.org aynı slotu `workflow_dispatch` `slot` girdisiyle gönderir. `claim_run_slot` slotu 12 saat kilitler: hangisi önce gelirse o çalışır, GitHub'ın geciken kopyası atlanır. Elle çalıştırmada (slot boş) kilit yoktur.
- Secret'lar: `CRONJOB_API_KEY`, `CRONJOB_GH_TOKEN` (yalnızca Actions yazma izni olan ayrı fine-grained token; cron-job.org istek başlığında saklar). Ücretsiz kota günde 100 API isteği; senkron kaldığı yerden devam eder.

## Secret'lar ve değişkenler
Secret: `IG_USER_ID`, `IG_ACCESS_TOKEN`, `GEMINI_API_KEY`, `IMGBB_API_KEY`, `PIXABAY_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL`, opsiyonel `PEXELS_API_KEY`, `FREESOUND_API_KEY`, `COVERR_API_KEY` (Demo: saatte 50 istek, açıklamada "Videos by Coverr") `CF_ACCOUNT_ID` + `CF_API_TOKEN` (Cloudflare Workers AI, ücretsiz günde 10.000 nöron; FLUX schnell çizim görselleri) ve `UNSPLASH_ACCESS_KEY` (makale fotoğrafı yoksa/bozuksa yedek foto; fotoğrafçı atfı + download_location ping) (ücretsiz) (spor workflow'unda kullanılanlar için `spor_bot.yml`'e bak).
Opsiyonel secret `FB_PAGE_TOKEN` (Facebook sayfa token'ı; `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`; Meta uygulaması Live modda olmalı, yoksa gönderiyi yalnız uygulama rolü olanlar görür).
Opsiyonel repo değişkenleri (Settings > Secrets and variables > Actions > Variables; boşsa kod varsayılanı):
- `GEMINI_MODEL`: virgüllü model listesi, başa eklenir (varsayılan zincir `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.8-flash`; `gemini-2.5-flash` Aralık 2026 itibarıyla 404 veriyor)
- `GRAPH_API_VERSION`: varsayılan `v25.0` (v21.0 21 Ocak 2027'de kapanıyor)
- `MEDIA_BLOCKLIST_SOURCES`: virgüllü kaynak adları; bu yayıncıların fotoğraf/videosu kullanılmaz (itiraz gelirse)
- `SHOW_SOURCE_CREDIT`: kart/açıklamalarda küçük `Kaynak:` satırı (varsayılan AÇIK, furkan 27.12.2026); `0` kapatır
- `ALLOW_PUBLISHER_VIDEO`: spor botunda varsayılan AÇIK (kullanıcı kararı 21.12.2026): kişi/kulüp haberinde (`names_specific_subject`) Reels önce haber sayfasındaki yayıncı .mp4'ünü (ses atılır, kendi müziğimiz) kullanır; beIN/Digiturk/DAZN görüntüsü hiç kullanılmaz (`PUBLISHER_VIDEO_BLOCK`). Video yoksa 2-5 güncel haber fotoğrafından hızlı kurgu (`build_photo_montage_reel`), o da yoksa tek fotoğraf; bu haberlerde stok video/Unsplash yok. `0` kapatır
- `FACEBOOK_REELS`: `0` Facebook yüklemesini kapatır
Secret değerlerini sohbete/loga yazma.

## Çalışma kuralları (Claude için)
- **`main`'e doğrudan yazma.** Dal + PR aç. Botlar canlı çalışır; hatalı commit gerçek bir paylaşıma dönüşebilir.
- `main` sürekli ilerler (bot `posted.json` commit'ler). PR açmadan önce `origin/main`'i çek, çakışma varsa çöz.
- `git add -A` yapma; önce `git status` bak. Test sırasında `__pycache__` üretilir, `.gitignore`'da ama yine de kontrol et.
- Bota `git pull/push` ekleme. Medya `media_host.publish_media` ile `media` dalına gider, `main`'e binary commit'lenmez.
- Gerçek Instagram/Gemini anahtarı yok. Test: sahte `requests` ile, geçici bare git repo ile (media_host), `importlib` ile `bot.py` import'u.
  Böyle test edemediğin şeyi PR açıklamasında açıkça yaz.
- Bu repo ve kardeşi aynı kodu paylaşır: bir düzeltmeyi iki repoya da uygula (spor botunda satır numaraları farklı).
- Kullanıcı şimdilik **ücretsiz** ilerliyor (Gemini ücretsiz katman, ImgBB, public repo ile Actions). Ücretli servis ekleme, önce sor.
- Dil: kullanıcıyla Türkçe konuş; kod yorumları ve commit mesajları Türkçe.

## Fotoğraf gürültü filtresi
`media_hd.detect_image_corruption_or_glitch`: yalnız doygunluk yüksekliği ret sebebi değildir (kırmızı bayrak/forma dolu gerçek fotoğraf reddedilebiliyordu, 23.12.2026); ayrıca renk sıçraması ya da sert kenar gerekir. İki repoda aynı.

## Bilinen açık konular
- `SPORTS_EXCLUDE_KEYWORDS` bu botta tanımlı değil; yalnızca `not is_sports_bot` dalında geçtiği için zararsız ölü kod (haber botunda tanımlı).
- `editorial_team.py` / `media_hd.py` içinde bot.py'de yeniden tanımlandığı için kullanılmayan kopyalar var (`strip_ui_junk`, `LEAGUE_TV_CHANNELS_TR` vb.). Çalışan sürüm `bot.py`'dekidir.
- Instagram token'ı elle yenileniyor (otomatik yenileme yok); `main()` günde bir kez kalan süreyi kontrol edip ≤7 günde bildirim gönderir.
- Haber fotoğrafları yayıncı sitelerinden çekilir; lisans yok (`Kaynak:` satırı izin yerine geçmez). Risk için `MEDIA_BLOCKLIST_SOURCES`.
- Repo public olmak zorunda: Instagram, `raw.githubusercontent.com` URL'lerinden medya indirir.
