# Manşet Ötesi Spor Botu (@mansetotesispor)

GitHub Actions üzerinde cron ile çalışan Instagram haber otomasyonu. Sunucu yok; her tur bir workflow çalıştırmasıdır.
Kardeş repo: `furkenkss/manset-otesi-bot` (@manset.otesi, haber botu; `telegram_sync.py` orada). Kodun büyük kısmı iki repoda aynıdır, ayrı bakım gerekir.

## Akış
RSS'ten haber çek → kaynak güvenilirliği + çapraz doğrulama + tekrar kontrolü → Gemini ile özet/görsel denetimi →
Pillow/ffmpeg ile kart, Story, Reels üret → medyayı herkese açık URL'ye koy → Instagram Graph API ile yayınla →
`posted.json` güncelle ve commit'le.

## Dosyalar
| Dosya | Görev |
|---|---|
| `bot.py` | Ana akış (`main()`), haber seçimi, caption, kart/Reels üretimi, Instagram yayını |
| `ai_editor_agent.py` | Gemini Vision yayın ajanı: görsel denetimi (`gemini_vision_review`), büyüme/estetik özellikleri |
| `gemini_client.py` | Gemini REST istemcisi: model yedek zinciri, anahtar `x-goog-api-key` başlığında |
| `graph_config.py` | `GRAPH_BASE` (Graph API sürümü tek yerde) |
| `media_host.py` | Instagram'ın indireceği görsel/video: `media` dalına geçmişsiz tek commit olarak yayınlar |
| `editorial_team.py` | Metin/UI temizliği, editör ajanları, paylaşım uzmanı |
| `board_upgrades.py`, `growth_engine_v2.py`, `growth_and_ops.py`, `ops_plus.py`, `media_hd.py` | Büyüme, operasyon, bildirim, HD görsel modülleri |
| `original_content.py` + `content_bank/` | Telifsiz özgün bilgi carousel'ları: kendi yazdığımız evergreen kartlar (JSON), Pillow ile 6 slayt (kapak, 4 bilgi, takip et kapanışı), Story duyurusu. `mode=original`, günde en çok 2 (sabah/akşam slot kilidi) |
| `cronjob_sync.py` + `cronjob_sync.yml` | cron-job.org köprüsü: workflow'daki her cron slotu için cron-job.org'da `workflow_dispatch` işi kurar (GitHub cron gecikmesine karşı). Elle çalışır: plan/sync/refresh/remove |
| `category_desks.py` | Kategori masaları (kural tabanlı, Gemini harcamaz): "O anlar kamerada" gibi video vaadini başlık/özetten siler, taze büyük depremi (TR ≥5.0, dünya ≥6.5) SON DAKİKA olarak işaretler (`desk_major_event`) |
| `account_guard.py` | Hesap koruma (bot/spam incelemesine karşı): API erişim engeli: code 200 + 5258005 "API access blocked" (`api_blocked`, uygulama düzeyi) tur başarısız olmadan çıkar (exit 0), 24 saat soğuma, Telegram bildirimi 24 saatte bir (`api_blocked_notified_at`), engel sonrası doğrulama/kota çağrısı yok; token değişince (`note_token`) soğuma hemen kalkar (2207051'in aksine); yayın günlüğü, akış gönderileri arası en az 10 dk, saatte en çok 3 akış / 6 toplam yayın (gerekirse turu birkaç dk erteler, sığmazsa atlar), 02:30–07:00 TSİ gece sessizliği (Meta soğuması son 8 saatte bittiyse 23:00–07:00 arası da paylaşım yok, hesap sabah döner), Meta `content_publishing_limit` kotasının %85'inde durma, hesap engeli (368 / 2207042 / tek başına 2207051) sonrası 3 → 12 → 24 saat soğuma; code 4 + 2207051 "Application request limit reached" Instagram hesap yayın kısıtıdır (spam koruması; hesaba bağlı, yeni token/uygulama kaldırmaz): 1 → 3 → 6 saat; saf uygulama limitleri 17/32/613: 1 saat. Akış duraklatması: code 4 + 2207051 yalnız akış yayınında (`post_publish`/`carousel_publish`) gelir ve gönderi doğrulamayla yayında bulunursa hesap soğumaya alınmaz; yalnız Post/Carousel/özgün carousel/maç günü kartı `feed_pause_until` kadar (3 saat, 24 saatte ikinci olursa 6) atlanır, Story ve Reels sürer (`feed_pauses` 14 gün, Telegram: "Akış gönderileri X saat duraklatıldı"). Doğrulanamayan ya da Story/Reels adımındaki 2207051 eski tam soğumayı korur; atlanan özel paylaşımlar ve maç sonucu 'yapıldı' sayılmaz, duraklama sonrası penceresinde yeniden denenir. Turlar arası (Story dahil) son yayından en az 8 dk (tur başında; tur içi Post+Story eşi muaf) Durum `posted.json` > `account_guard`. Elle çalıştırma tempo ve gece kuralından muaf ama Meta soğumasına uyar (engel sürerken deneme engeli uzatıyor); deneme modu tamamen muaf |
| `video_reels.py` + `data_reels.py` + `assets/` + `music/` | Telifsiz gerçek video Reels: Pexels/Pixabay/Coverr stok klipleri (hassas haberde fotoğrafa döner; görsele kaynak/temsili notu yazılmaz, açıklamada yalnız şart olan atıf: Coverr, Unsplash, Wikimedia CC BY, CC BY müzik), uzay/bilimde NASA ve Wikimedia (yalnız CC0/PD/CC BY), hızlı geçişli liste videosu, veri animasyonları (haber: AFAD/USGS deprem haritası, Frankfurter dolar/euro grafiği; spor: maç akışı, puan durumu). Müzik: `music/manifest.json` > Freesound CC0 > sentez. Lisanslar `posted.json` > `media_licenses`, kullanılan klipler `video_clips_used`, özel video durumları `video_specials`. TV/kulüp/yayıncı videosu ve seslendirme yok |
| `account_guard.py` (ek) | Meta API ölçümü: `install_api_counter` Graph çağrılarını sayar, tur sonunda log + `posted.json > meta_api_calls[gün] = {publish, other, limit}` (14 gün); `nonessential_api_allowed()` soğuma/limit/yüksek kotada yayın dışı çağrıları (yorum temizliği, canlı doğrulama, token, son açıklamalar) atlatır. 2207052/9004 yedek URL denemesi turda en çok 1 ve yalnız yedek URL erişilebilirse. `note_token`: token değişince (ör. yeni Meta uygulaması; parmak izi `account_guard.token_fp`) yalnız saf uygulama istek limiti (17/32/613) soğumasını kaldırır; code 4 + 2207051 soğuması ve hesap engeli kalkmaz. Otomasyon sinyali azaltma: aynı turda iki media_publish arası 75–150 sn (`SAME_RUN_GAP_SEC`, Story konteyneri beklemeden sonra); hesap engeli/yayın kısıtı soğuması bitince 3 saat ısınma (tur başına tek yayın, son yayından ≥25 dk, soğuma bitişinden ≥15 dk sonra ilk yayın; elle çalıştırma da bitiş dakikasına uyar); otomatik ilk yorum varsayılan KAPALI (`ENABLE_FIRST_COMMENT=1` açar), spam yorum gizleme 6 saatte bir ve yayından ≥30 dk sonra; açıklamada hashtag ≤5 (karışık küme), CTA satırı son 3 kullanılandan farklı (`recent_ctas`), aynı gövde 24 saatte tekrar paylaşılmaz (`recent_captions`). `spor_bot.yml` timeout 20 dk |
| `dry_run.py` | `DRY_RUN=1` deneme modu: Instagram/ImgBB/Telegram/Discord sahte, çıktılar `dryrun_out/` → `media` dalı |
| `sports_history.py` + `assets/spor_tarihte_bugun.json` | Sporda Tarihte Bugün: her olay ayrı, fotoğraflı Story (07–16 TSİ arası her Story turunda bir olay; bugüne denk olay varsa en çok 3, yoksa ±7 gün içindeki en yakın 2 olay "TARİHTE BU HAFTA" ya da arşivden 2 olay "SPOR ARŞİVİ"; kart hep olayın gerçek tarihini yazar). Görsel: Wikimedia Commons (CC0/PD/CC BY, dosya adında olay kelimesi) → Pexels/Pixabay → çizilmiş zemin; kart üstünde yalnız Wikimedia CC BY ve Unsplash atfı. Metin kesilmez, sığmazsa olay atlanır. Durum `posted.json` > `sports_history` (olay ~300 gün tekrar çıkmaz). Arşive yalnız tarihi/skoru kesin olay ekle |
| `sports_cards.py` | NBA gece sonuçları, tam Süper Lig puan durumu ve maç sonu kartı tasarımları (ağ çağrısı yok) |
| `insights_weekly.py` | Pazartesi ilk turda haftalık etkileşim raporu (en çok 3 Graph çağrısı: takipçi + son 50 medya reach/saved/shares) → `posted.json` > `insights_weekly[YYYY-Www]` (12 hafta) + Telegram; gece yarısı sonrası ilk turda Telegram'a Instagram yayın kanalı için hazır günün özeti metni (`channel_summary_sent`). Soğumada ve DRY_RUN'da çalışmaz |
| `weekly_quiz.py` | Pazar akşamı özgün carousel slotunda (`original_pm`) "Haftanın 5 Haberi/Spor Testi": son 7 günün haberlerinden (`posted.json` > `weekly_pool`) 4–5 çoktan seçmeli soru (kural tabanlı + Gemini, metne dayanmayan soru atılır), cevap anahtarı slaytı. Kilit `weekly_quiz[hafta]`; üretilemezse normal özgün kart |
| `match_preview.py` | Maç önü "Kim kazanır?" Story'si: Story turunda 60–240 dk içinde başlayacak büyük kulüp maçı varsa o turun Story'si yerine (sayı artmaz) kulüp renkli kart (saat, yayıncı, varsa form/sıra). Kilit `match_previews` |
| `match_day_card.py` | Detaylı "MAÇ GÜNÜ" kartı (Post + Story): sezon puan grafiği, ligde son 5 maç (skor, rakip), karşılaştırma (sıra, puan, maç başı gol/yenen gol, iç saha/deplasman), aralarındaki son lig maçları (bu sezon + önceki 3). Kaynak ESPN maç listesi + puan durumu (anahtarsız, maç başına en çok 6 istek). Puan grafiği yalnız maç listesi tabloyla birebir tutuyorsa çizilir; verisi olmayan bölüm çıkmaz, hiç veri yoksa `build_matchday_poster_image` (sade kart). ESPN `form` alanı yeniden eskiye sıralıdır |
| `ai_illustration.py` | Yapay zekâ çizim görselleri (Cloudflare Workers AI, FLUX.1 schnell, ücretsiz): kişi/kulüp haberinde gol/VAR/transfer/sakatlık gibi olay varsa (`classify_news_scenes`, kural tabanlı) 3-4 çizim (yüzsüz manken figürler, kulüp forma renkleri, gerçek kişi adı prompta girmez) → her panel tek tek + son 2x2 ızgara Reels (`bot.build_illustration_reel`; sıra: yayıncı videosu → çizim → foto montaj → tek foto). Büyük kalın yazı: condensed font yok, DejaVu Bold %80 sıkıştırılır. Günde en çok 24 görsel (`posted.json` > `ai_illustrations`); CF anahtarı yoksa hiç çalışmaz |
| `cizim_denetcisi.py` | Defne, Çizim Denetçisi (Gemini Vision): üretilen HER yapay zekâ çizimini yayından önce denetler (yıldız/arma/logo, yazı/rakam, gerçekçi yüz, bozuk vücut, alakasız karakter, fotoğraf görünümü, beklenen sahne); onaylamadığı çizim Reels'e girmez. Denetim yapılamazsa (anahtar yok, hata) onay YOK (kapalı hata). Fotoğraftan çizime çevrilecek kaynakları da tek istekte eler (yalnız gerçek maç anı; logo/kadro grafiği/TV ekranı/basın toplantısı RED). Sayaç `posted.json` > `cizim_denetcisi[gün]` |
| `ai_illustration.py` (ek) | Maç sonu çizimi: `cf_photo_to_drawing` gerçek maç fotoğrafını FLUX.2 [klein] 4B (`CF_IMG2IMG_MODEL` ile değişir, girdi <512 px, multipart) ile pozisyonu koruyarak yüzsüz çizime çevirir; `match_captions` başlıkları maç verisinden yazar (gol dakikası + atan oyuncu, son panel MAÇ SONU skoru). `bot.build_match_drawing_reel`: maç haberlerinin fotoğrafları (beIN/Digiturk/DAZN ve `MEDIA_BLOCKLIST_SOURCES` hariç) → Defne kaynak eleme → çizim → Defne çizim denetimi → en az 2 onaylı çizim + son kare maç sonu kartı. Olmazsa eski maç akışı videosu. Deneme: workflow `mode=mac_sonu_cizim` + `dry_run` (son 3 günün büyük kulüp maçı; `dryrun_out/cizim_once_sonra.jpg`, `cizim_denetcisi.json`) |
| `shorts_telegram.py` | YouTube Shorts elle denemesi (21.12.2026, 2 hafta): yalnız kendi grafiğimiz olan Reels (günün fikstürü, maç sonu çizim/akış, maç akışı özel videosu, puan durumu) Instagram'da yayınlanınca aynı temiz mp4 + önerilen YouTube başlığı Telegram'a `sendVideo` ile gider. Haber sitesi videosu, foto kurgu, stok klipli liste gitmez (YouTube telif riski). Hata turu düşürmez, token loga yazılmaz; `SHORTS_TELEGRAM=0` kapatır |
| `posted.json` | Paylaşılanlar, günlük sayaçlar, token kontrol tarihi. **Botlar `main`'e yazar.** |

## Workflow'lar (`.github/workflows/`)
- `spor_bot.yml`: 12 Reels, 7 Post/özel kart (NBA, günün fikstürü, skor carousel, haber), 12 Story, 2 saatte bir son dakika/anlık büyük kulüp skor taraması (:56; haber botunun cron pencereleriyle çakışmasın diye cron dakikaları kaydırıldı, bkz. spor_bot.yml başlığı). Saatler TSİ = UTC+3, dakikalar GitHub yoğunluğundan kaçınmak için kasıtlı "tuhaf" (37, 7, 49...).
  Bot kendi içinde 45–150 sn rastgele bekler; `timeout-minutes: 10`. Tek `concurrency` grubu (`cancel-in-progress: false`; GitHub grupta yalnızca 1 bekleyen çalıştırma tutar).
- Checkout `ref` her zaman varsayılan dalın güncel ucudur (dry_run'da seçilen dal): varsayılan checkout tetik anındaki commit'i alır, concurrency'de bekleyen ikinci tur eski `posted.json` ile (slot kilidi yok) çalışıp çift paylaşım yapıyordu (20.12.2026). Özel paylaşım yayınında Meta rate-limit çıkar ve doğrulama sonuçsuzsa anahtar `_arm_special` ile 'yapıldı' yazılır; maç sonucu kartı yazılmaz, soğuma sonrası yeniden denenir (kickoff+11 sa, ertesi sabah 07–11 arası maçın tarihiyle).
- Futbol fikstürü/skor kaynağı: günün fikstürü ana kaynak Maçkolik (`fetch_mackolik_fixtures`, Türkçe adlar, ESPN'de olmayan Ziraat Türkiye Kupası ve TFF Süper Kupa), ESPN yedek. Maç Günü Story'si ve gün sonu skor carousel'i ESPN liglerine ek olarak Kupa maçlarını Maçkolik'ten alır (gol dakikası yok). Maçkolik ertelenen maçı `state=pre`, `substate=postponed` verir; ara sıra boş yanıt döner (3 deneme, sonra None).
- `posted.json` commit adımı `if: always()` ve çakışmada uzak sürümle birleştirip yeniden dener. Bu, yayın sonrası hata olsa bile tekrar paylaşımı önler; bozma.
- Telegram köprüsü ve `GH_SYNC_PAT` haber reposundadır; o köprü bu repoyu da günceller.
- `bot_durum.yml`: yalnız elle (workflow_dispatch). `araclar/bot_durum.py --actions --telegram` iki botun durumunu (kısıt/ısınma/gece/API engeli, son ve sıradaki paylaşım, son 24 saatin hatalı turları: canlı mı deneme mi) Telegram'a yollar. Yalnız okur; kurallar `account_guard.py`'den okunur, orada sabit adı değişirse rapor bilinen değere düşer.

## Deneme modu (DRY_RUN) ve zamanlama
- Actions > workflow > Run workflow > `dry_run` kutusu: bot gerçek RSS/ESPN/Gemini ile her şeyi üretir ama hiçbir şey yayınlamaz,
  `posted.json` commit edilmez; görseller ve açıklamalar (`log.jsonl`) `media` dalına `dryrun-*` adıyla konur (2 saat kalır).
  Her değişiklikten sonra önce deneme modunda çalıştırıp çıktıları gözle kontrol et.
- Yayın fonksiyonları (`publish_feed_post`, `publish_story`, `publish_reel`, carousel) yayınlarsa doğru (truthy), kurul reddederse False döner.
  Durum ("paylaşıldı") yalnızca yayın başarılıysa işaretlenmeli.
  Carousel da kuruldan geçer (ilk slayt + açıklama). Reddedilen haberin linki işaretlenir (her turda takılmasın) ama sayaç artmaz.
- Özel paylaşımlar tam saat yerine zaman penceresinde çalışır (GitHub cron'u saatlerce gecikebiliyor). Spor botunda "yayın günü"
  04:00 TSİ'de başlar (`special_days` anahtarı); günlük sayaçlar (`daily_counts`) takvim gününe göredir.
- Her sabah 07:00 sonrası ilk tur dünün raporunu Telegram'a yollar (`maybe_send_daily_report`).

## Özgün içerik ve zamanlama (cron-job.org)
- Özgün carousel'lar dış fotoğraf/metin kullanmaz; içerik `content_bank/*.json` içindedir. Yeni kart eklerken sayı/isim/tarih gibi eskiyen bilgi yazma; `validate_item` bozuk Türkçe ve site artığı içeren kartı atlar, kutuya sığmayan metni kesmez, kartı atlar.
- Durum `posted.json` içinde: `original_content.used` (kullanılan kart id'leri, banka bitince baştan döner, son 10 hariç), `special_days[gün]` içinde `original_am`/`original_pm`, `daily_counts[gün].originals`.
- `RUN_SLOT`: zamanlanmış turda cron'un UTC `HHMM` değeri (2 saatlik tarama için `auto`). cron-job.org aynı slotu `workflow_dispatch` `slot` girdisiyle gönderir. `claim_run_slot` slotu 12 saat kilitler: hangisi önce gelirse o çalışır, GitHub'ın geciken kopyası atlanır. Elle çalıştırmada (slot boş) kilit yoktur.
- Secret'lar: `CRONJOB_API_KEY`, `CRONJOB_GH_TOKEN` (yalnızca Actions yazma izni olan ayrı fine-grained token; cron-job.org istek başlığında saklar). Ücretsiz kota günde 100 API isteği; senkron kaldığı yerden devam eder.

## Secret'lar ve değişkenler
Secret: `IG_USER_ID`, `IG_ACCESS_TOKEN`, `GEMINI_API_KEY`, `IMGBB_API_KEY`, `PIXABAY_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL`, opsiyonel `PEXELS_API_KEY`, `FREESOUND_API_KEY`, `COVERR_API_KEY` (Demo: saatte 50 istek, açıklamada "Videos by Coverr") `CF_ACCOUNT_ID` + `CF_API_TOKEN` (Cloudflare Workers AI, ücretsiz günde 10.000 nöron; FLUX schnell çizim görselleri) ve `UNSPLASH_ACCESS_KEY` (makale fotoğrafı yoksa/bozuksa yedek foto; fotoğrafçı atfı + download_location ping) (ücretsiz) (spor workflow'unda kullanılanlar için `spor_bot.yml`'e bak).
Opsiyonel repo değişkenleri (Settings > Secrets and variables > Actions > Variables; boşsa kod varsayılanı):
- `GEMINI_MODEL`: virgüllü model listesi, başa eklenir (varsayılan zincir `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.8-flash`; `gemini-2.5-flash` Aralık 2026 itibarıyla 404 veriyor)
- `GRAPH_API_VERSION`: varsayılan `v25.0` (v21.0 21 Ocak 2027'de kapanıyor)
- `MEDIA_BLOCKLIST_SOURCES`: virgüllü kaynak adları; bu yayıncıların fotoğraf/videosu kullanılmaz (itiraz gelirse)
- `SHOW_SOURCE_CREDIT`: `1` ise kart/açıklamalarda `Kaynak:` satırı geri gelir (varsayılan kapalı, kullanıcı isteği)
- `ALLOW_PUBLISHER_VIDEO`: spor botunda varsayılan AÇIK (kullanıcı kararı 21.12.2026): kişi/kulüp haberinde (`names_specific_subject`) Reels önce haber sayfasındaki yayıncı .mp4'ünü (ses atılır, kendi müziğimiz) kullanır; beIN/Digiturk/DAZN görüntüsü hiç kullanılmaz (`PUBLISHER_VIDEO_BLOCK`). Video yoksa 2-5 güncel haber fotoğrafından hızlı kurgu (`build_photo_montage_reel`), o da yoksa tek fotoğraf; bu haberlerde stok video/Unsplash yok. `0` kapatır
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

## Bilinen açık konular
- `SPORTS_EXCLUDE_KEYWORDS` bu botta tanımlı değil; yalnızca `not is_sports_bot` dalında geçtiği için zararsız ölü kod (haber botunda tanımlı).
- `editorial_team.py` / `media_hd.py` içinde bot.py'de yeniden tanımlandığı için kullanılmayan kopyalar var (`strip_ui_junk`, `LEAGUE_TV_CHANNELS_TR` vb.). Çalışan sürüm `bot.py`'dekidir.
- Instagram token'ı elle yenileniyor (otomatik yenileme yok); `main()` günde bir kez kalan süreyi kontrol edip ≤7 günde bildirim gönderir.
- Haber fotoğrafları yayıncı sitelerinden çekilir; lisans yok ve `Kaynak:` satırı artık varsayılan kapalı. Risk için `MEDIA_BLOCKLIST_SOURCES`.
- Repo public olmak zorunda: Instagram, `raw.githubusercontent.com` URL'lerinden medya indirir.
