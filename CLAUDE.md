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
| `dry_run.py` | `DRY_RUN=1` deneme modu: Instagram/ImgBB/Telegram/Discord sahte, çıktılar `dryrun_out/` → `media` dalı |
| `sports_cards.py` | NBA gece sonuçları, tam Süper Lig puan durumu ve maç sonu kartı tasarımları (ağ çağrısı yok) |
| `posted.json` | Paylaşılanlar, günlük sayaçlar, token kontrol tarihi. **Botlar `main`'e yazar.** |

## Workflow'lar (`.github/workflows/`)
- `spor_bot.yml`: 12 Reels, 7 Post/özel kart (NBA, günün fikstürü, skor carousel, haber), 12 Story, 2 saatte bir son dakika/anlık büyük kulüp skor taraması (:23). Saatler TSİ = UTC+3, dakikalar GitHub yoğunluğundan kaçınmak için kasıtlı "tuhaf" (37, 7, 49...).
  Bot kendi içinde 45–150 sn rastgele bekler; `timeout-minutes: 10`. Tek `concurrency` grubu (`cancel-in-progress: false`; GitHub grupta yalnızca 1 bekleyen çalıştırma tutar).
- `posted.json` commit adımı `if: always()` ve çakışmada uzak sürümle birleştirip yeniden dener. Bu, yayın sonrası hata olsa bile tekrar paylaşımı önler; bozma.
- Telegram köprüsü ve `GH_SYNC_PAT` haber reposundadır; o köprü bu repoyu da günceller.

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

## Secret'lar ve değişkenler
Secret: `IG_USER_ID`, `IG_ACCESS_TOKEN`, `GEMINI_API_KEY`, `IMGBB_API_KEY`, `PIXABAY_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL` (spor workflow'unda kullanılanlar için `spor_bot.yml`'e bak).
Opsiyonel repo değişkenleri (Settings > Secrets and variables > Actions > Variables; boşsa kod varsayılanı):
- `GEMINI_MODEL`: virgüllü model listesi, başa eklenir (varsayılan zincir `gemini-2.5-flash` → `gemini-3.5-flash-lite` → `gemini-3.8-flash`)
- `GRAPH_API_VERSION`: varsayılan `v25.0` (v21.0 21 Ocak 2027'de kapanıyor)
- `MEDIA_BLOCKLIST_SOURCES`: virgüllü kaynak adları; bu yayıncıların fotoğraf/videosu kullanılmaz (itiraz gelirse)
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
- Haber fotoğrafları yayıncı sitelerinden çekilir; atıf (`Kaynak:`) var ama lisans yok. Risk için `MEDIA_BLOCKLIST_SOURCES`.
- Repo public olmak zorunda: Instagram, `raw.githubusercontent.com` URL'lerinden medya indirir.
