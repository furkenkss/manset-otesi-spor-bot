import html
import atexit
import copy
import json
import math
import os
import random
import shutil
import re
import struct
import subprocess
import socket
import sys
import textwrap
import time
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
# --- Modüler Mimari: HD Görsel & Editör Ekibi Ayrı Dosyalarda ---
from ai_editor_agent import (
    run_management_board_review, run_post_publish_team,
    gemini_vision_review,
    pick_grid_rhythm_accent, get_match_dual_accent,
    balance_headline_lines, apply_subtle_vignette,
    build_highlight_cover, build_h2h_derby_card,
    rotate_hashtags, verify_published_media,
    is_cross_page_duplicate, update_rss_source_health,
    is_stale_archive_article, format_daily_ops_digest,
)

from ops_plus import (
    send_ops_notification, notify_weekly_top3,
    build_interactive_poll_story_spec, render_interactive_poll_story,
    detect_official_priority_source, detect_transfer_kap_card,
    generate_reels_cover_image, build_title_and_relegation_chart,
    filter_toxic_or_spam_comment, hide_spam_comments_via_api, post_first_summary_comment,
)

import deneme_haftasi
import follow_outro
from original_content import follow_cta_line
from growth_and_ops import (
    check_token_expiry_warning, is_duplicate_image_dhash, record_image_dhash,
    fetch_weekly_insights_summary, format_official_decision_summary,
    build_daily_top5_carousel_spec, build_weekly_economy_card_spec,
    detect_turkish_star_series, fetch_espn_match_stats_rows, check_3h_match_reminder,
)
from media_hd import (
    detect_image_corruption_or_glitch,
    image_has_color_noise,
    crosscheck_decoders,
)
from editorial_team import (
    is_live_match_junk, sanitize_match_result_rows, strict_pre_publish_audit, is_same_topic_within_24h,
    run_publishing_specialist,
)


import feedparser
import requests
from site_artigi import clean_title, strip_site_header
import aciklama_denetcisi
import acil
import acil_tarama
import ayni_olay
import son_denetim
import gorsel_secimi
from PIL import Image, ImageDraw, ImageFont, ImageOps
from graph_config import GRAPH_BASE
from contrast import readable_on_dark, text_on
import insights_weekly
import takim_logo
import kart_anim
import tr_names
import yollar_ayrildi
import kulup_duyuru
from gemini_client import generate_content
from media_host import publish_media
from category_desks import desk_review
import isimsiz
import ozet_satiri
import spor_metin
import account_guard
import deneme_reels
import kapak
import original_content
import mac_sonu_video
import hf_kart
import hf_sahne
import mac_sonu_hf
import post_reels
import tema
import dikey_kart
import spor_gorseli
import caption_label
import shorts_telegram
import facebook_reels
import x_paylasim
import silinen_esitle
import youtube_mac_sonu
import shorts_tespit
import shorts_kanca
import shorts_siralama
import sports_history
import match_day_card
import tek_mac
import gecenin_sonuclari
import match_preview
import ai_illustration
import foto_buyut
import kalite

# Türkiye saati (UTC+3)
TR_TZ = timezone(timedelta(hours=3))

# ==========================================================
# YÜKSEK TEMPO (OTOMATİK, ONAYSIZ): 12 REELS + 7 POST/FİKSTÜR + 16 STORY + MAX 4 SON DAKİKA
# ==========================================================
MAX_DAILY_REELS = 12
MAX_DAILY_POSTS = 7
MAX_DAILY_STORIES = 16
MAX_DAILY_BREAKING = 4
MIN_HOURS_BETWEEN_POSTS = 0
MIN_MINUTES_BETWEEN_BREAKING = 60
MAX_ARTICLE_AGE_HOURS = 12
BREAKING_MAX_AGE_MINUTES = 25
# Tarama 2 saatte bir çalışıyor; 25 dk pencere büyük olayları kaçırıyordu. Taramada büyük olaylar bu pencerede
# yakalanır (aynı link/olay tekrar paylaşılmaz).
BREAKING_SCAN_MAX_AGE_MINUTES = 130
MAJOR_EVENT_PRIORITY_MINUTES = 150
# Haber sitesindeki yayıncı videosu (kullanıcı kararı, 21.12.2026): spor botunda varsayılan AÇIK, kişi/kulüp
# haberinde Reels'te kullanılır. beIN görüntüsü hiçbir koşulda kullanılmaz (PUBLISHER_VIDEO_BLOCK). Kapatmak: ALLOW_PUBLISHER_VIDEO=0.
ALLOW_PUBLISHER_VIDEO = os.environ.get("ALLOW_PUBLISHER_VIDEO", "1").strip() == "1"
PUBLISHER_VIDEO_BLOCK = ("bein", "digiturk", "dazn")
REEL_DURATION_SEC = 10.0
MOTION_STYLES = ["zoom_in", "zoom_out", "pan_left", "pan_right"]

RSS_SOURCES = [
    # 1. KADEME: Yüksek güvenilirlikli ajans & TV spor akışları (öncelikli)
    {"source": "Anadolu Ajansı", "url": "https://www.aa.com.tr/tr/rss/default?cat=spor", "sports_only": True, "tier": 1, "lang": "tr"},
    {"source": "TRT Haber", "url": "https://www.trthaber.com/spor_articles.rss", "sports_only": True, "tier": 1, "lang": "tr"},
    {"source": "NTV", "url": "https://www.ntv.com.tr/spor.rss", "sports_only": True, "tier": 1, "lang": "tr"},
    {"source": "NTV Spor", "url": "https://www.ntvspor.net/rss/anasayfa", "sports_only": True, "tier": 1, "lang": "tr"},
    {"source": "CNN Türk Spor", "url": "https://www.cnnturk.com/feed/rss/spor/news", "sports_only": True, "tier": 1, "lang": "tr"},
    {"source": "Sözcü Spor", "url": "https://www.sozcu.com.tr/rss/spor.xml", "sports_only": True, "tier": 1, "lang": "tr"},
    {"source": "A Spor", "url": "https://www.aspor.com.tr/rss/anasayfa.xml", "sports_only": True, "tier": 1, "lang": "tr"},
    # 2. KADEME: Popüler spor portalları (sadece 2+ kaynak doğrulamalı ve sıkı clickbait filtreli)
    {"source": "Fotomaç", "url": "https://www.fotomac.com.tr/rss/son24saat.xml", "sports_only": True, "tier": 2, "lang": "tr"},
    {"source": "Hürriyet Spor", "url": "https://www.hurriyet.com.tr/rss/spor", "sports_only": True, "tier": 2, "lang": "tr"},
    {"source": "Sabah Spor", "url": "https://www.sabah.com.tr/rss/spor.xml", "sports_only": True, "tier": 2, "lang": "tr"},
    {"source": "AjansSpor", "url": "https://ajansspor.com/rss", "sports_only": True, "tier": 2, "lang": "tr"},
    {"source": "Fotospor", "url": "https://www.fotospor.com/feed/rss_sondakika.xml", "sports_only": True, "tier": 2, "lang": "tr"},
    # 3. KADEME: Global / Avrupa (sadece çapraz doğrulama sinyali, doğrudan İngilizce yayınlanmaz)
    {"source": "BBC Sport", "url": "https://feeds.bbci.co.uk/sport/football/rss.xml", "sports_only": True, "tier": 3, "lang": "en"},
    {"source": "Sky Sports", "url": "https://www.skysports.com/rss/12040", "sports_only": True, "tier": 3, "lang": "en"},
    {"source": "ESPN Soccer", "url": "https://www.espn.com/espn/rss/soccer/news", "sports_only": True, "tier": 3, "lang": "en"},
]

TRANSFER_RUMOR_KEYWORDS = (
    "transfer", "bonservis", "kiralık", "teklif", "ilgileniyor", "peşinde",
    "imza", "anlaştı", "sözleşme", "takas", "menajer", "ayrılık", "talibi",
)


_KW_RE_CACHE: dict[str, re.Pattern] = {}
# Ekli hâlleri sık sık masum kelimelere dönüşen kısa anahtarlar: yalnızca tam kelime eşleşir
# (gelin/gelinen, tarif/tarife, anket/anketlere, şok/şoke, bim/bimodal, burç/burçak, damat/damatlık, aktüel/aktüerya).
_WHOLE_WORD_KWS = {"gelin", "tarif", "anket", "şok", "bim", "burç", "damat", "aktüel", "nereli"}


def has_keyword(text: str, keywords) -> bool:
    """Anahtar kelimeyi alt dize yerine kelime sınırıyla arar. _WHOLE_WORD_KWS'deki kısa anahtarlar ("gelin", "tarif",
    "anket", "şok") tam kelime olmalı: "gelinen", "tarifeleri", "anketlere" haberleri yanlışlıkla elenmesin."""
    low = text or ""
    for kw in keywords:
        pat = _KW_RE_CACHE.get(kw)
        if pat is None:
            core = kw.strip()
            whole = core in _WHOLE_WORD_KWS
            pat = re.compile(r"(?<!\w)" + re.escape(core) + (r"(?!\w)" if whole else ""))
            _KW_RE_CACHE[kw] = pat
        if pat.search(low):
            return True
    return False

QUESTION_CLICKBAIT_RE = re.compile(
    r"(\?\s*$|\b(mi|mı|mu|mü)\s+(oldu|oluyor|gelecek|gidecek|oynayacak|açıklandı|belli)\b|ne\s+zaman|hangi\s+kanalda|saat\s+kaçta|kimdir|kaç\s+yaşında)",
    re.IGNORECASE,
)


def _tr_lower(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


# "Son dakika... X", "Son dakika haberi: X", "SON DAKİKA I X" (I = dikey çizgi yerine yazılmış harf). Ek almış sözcük
# ("Son dakikada gelen gol") etiket değildir, dokunulmaz.
_SEO_PREFIX_RE = re.compile(
    r"^(?:son dakika|flaş haber|flaş|sıcak gelişme)(?![a-zçğıöşü'’])(?:\s+haber(?:i|leri)?(?=\s*[:|.…\-–—!]|\s+(?-i:[A-ZÇĞİÖŞÜ])))?"
    r"\s*(?:[:|\-–—!.…,•]+\s*|[Il]\s+)*", re.IGNORECASE)


def clean_seo_title(title: str) -> str:
    """'ASGARİ ÜCRET 2027 SON DAKİKA | X Ne Zaman? Y Ne Kadar?' gibi SEO başlıklarını temizler.
    Haber cümlesi bulunamazsa (yalnızca etiket/soru zinciri) boş döner; o haber atlanır."""
    t = re.sub(r"\s+", " ", title or "").strip()
    if "|" in t:
        def _is_tag(p: str) -> bool:
            letters = [c for c in p if c.isalpha()]
            upper_ratio = sum(1 for c in letters if c.isupper()) / max(1, len(letters))
            return upper_ratio > 0.8 or "son dakika" in _tr_lower(p)
        parts = [p.strip() for p in t.split("|") if p.strip()]
        good = [p for p in parts if not _is_tag(p) and "?" not in p and len(p) >= 20]
        t = good[0] if good else ""
    t = _SEO_PREFIX_RE.sub("", t)
    t = re.sub(r"^(?:\s|\.{2,}|[…|•:])+", "", t).strip()
    if t.count("?") >= 2:
        return ""
    return t


def fit_title_lines(title: str, width: int, max_lines: int, size: int = 56, line_h: int = 68) -> tuple[list[str], int, int]:
    """Başlık kartta "…" ile kesilmesin (24.12.2026): sığmazsa yazı küçültülür, ayrılan yükseklik aynı kalır.
    Dönüş: (satırlar, punto, satır yüksekliği)."""
    for sz in (size, size - 6, size - 12):
        lh, w = round(line_h * sz / size), int(width * size / sz)
        n = max_lines * line_h // lh
        lines = textwrap.wrap(title or "", width=w)
        if len(lines) <= n:
            return lines, sz, lh
    return wrap_title_lines(title, w, n), sz, lh


def wrap_title_lines(title: str, width: int, max_lines: int) -> list[str]:
    """Başlığı satırlara böler; sığmazsa son satırı kelime sınırında '…' ile bitirir (yarım kelime kalmaz)."""
    lines = textwrap.wrap(title or "", width=width)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    last = kept[-1]
    while len(last) > width - 1 and " " in last:
        last = last.rsplit(" ", 1)[0]
    kept[-1] = last.rstrip(" ,;:-–") + "…"
    return kept

# Niş / az takip edilen branşlar ve sıkıcı federasyon duyuruları kesin olarak elenir
NICHE_SPORTS_BLOCKLIST = [
    "curling", "okçuluk", "para okçuluk", "bocce", "eskrim", "kürek", "yelken",
    "kano", "sutopu", "masa tenisi", "badminton", "binicilik", "golf", "triatlon",
    "oryantiring", "halter", "güreş", "boks", "tekvando", "judo", "karate",
    "jimnastik", "kayak", "buz pateni", "ragbi", "kriket", "beyzbol", "hentbol",
    "ampute", "işitme engelliler", "bedensel engelliler", "dart", "bilardo",
    "briç", "satranç", "taslak faaliyet", "faaliyet takvimi", "genel kurul",
    "çalıştay", "sempozyum", "panel düzenlendi",
]

# Spor dışı haberlerin (savunma/askeri, siyaset, ekonomi, asayiş) sızmasını kesin engelle
NON_SPORTS_BLOCKLIST = [
    "füze", "roket", "savunma sanayi", "savunma bakanlığı", "askeri", "silah",
    "mühimmat", "savaş uçağı", "iha", "siha", "nükleer", "hava savunma",
    "denizaltı", "zırhlı", "tatbikat", "diplomasi", "büyükelçi", "dışişleri",
    "cumhurbaşkanlığı", "tbmm", "meclis", "seçim", "oy oranı", "enflasyon",
    "merkez bankası", "faiz kararı", "konut kredisi", "asgari ücret",
    "cinayet", "uyuşturucu", "gözaltı", "tutuklandı", "deprem", "heyelan",
    "orman yangını", "trafik kazası", "para transferi", "veri transferi",
]

# Sadece Türkiye'de yüksek ilgi gören ana akım sporlar kabul edilir
MAINSTREAM_SPORTS_KEYWORDS = [
    "süper lig", "türkiye kupası", "1. lig", "galatasaray", "fenerbahçe",
    "beşiktaş", "trabzonspor", "başakşehir", "samsunspor", "göztepe", "eyüpspor",
    "konyaspor", "antalyaspor", "alanyaspor", "kasımpaşa", "rizespor", "sivasspor",
    "kayserispor", "gaziantep", "hatayspor", "adana demirspor", "bodrum",
    "derbi", "tff", "pfdk", "mhk", "şampiyonlar ligi", "avrupa ligi",
    "konferans ligi", "uefa", "premier lig", "la liga", "serie a", "bundesliga",
    "ligue 1", "real madrid", "barcelona", "manchester", "liverpool", "arsenal",
    "bayern", "juventus", "inter", "milan", "psg", "a milli", "milli takım",
    "montella", "arda güler", "kenan yıldız", "hakan çalhanoğlu", "orkun kökçü",
    "ferdi kadıoğlu", "kerem aktürkoğlu", "merih demiral", "enes ünal",
    "semih kılıçsoy", "yunus akgün", "barış alper", "osimhen", "icardi",
    "mourinho", "okan buruk", "basketbol", "euroleague", "nba", "anadolu efes",
    "fenerbahçe beko", "alperen şengün", "adem bona", "voleybol",
    "filenin sultanları", "sultanlar ligi", "formula 1", "f1", "futbol",
    "futbolcu", "basketbolcu", "voleybolcu", "teknik direktör", "kaleci",
    "forvet", "stoper", "bonservis", "kiralık", "sözleşme imzaladı",
    "transfer dönemi", "transfer gelişmesi", "transfer teklifi", "kadrosuna kattı",
    "imza attı", "kap bildirimi", "maç sonucu", "puan durumu", "sakatlık",
    "sayıyla mağlup", "sayıyla galip", "sayıyla kazandı", "sayıyla yendi",
]

# Tıklama tuzağı, dedikodu, maç programı ve magazin ifadelerini ele
SKIP_KEYWORDS = [
    "sen seç", "oy ver", "anket", "çekiliş", "canlı izle", "şifresiz",
    "sponsorlu", "reklam", "tanıtım", "bültene abone", "muhtemel 11",
    "kimdir", "kaç yaşında", "nereli", "saat kaçta", "hangi kanalda",
    "burç", "astroloji", "survivor", "magazin", "gelin", "damat",
    "köşe yazısı", "analiz:", "yorum:", "şok", "skandal", "çıldırdı",
    "inanılmaz", "bakın ne dedi", "ortalığı karıştıran", "bombası",
    "ağızları açık bıraktı", "yürekleri ağza getirdi", "flaş iddia",
    "bomba iddia", "iddia edildi", "şoke oldu",
    "mi oldu", "mı oldu", "mu oldu", "mü oldu", "belli oldu mu", "açıklandı mı", "merak ediliyor",
    "transfer bombası", "transfer şoku", "flaş gelişme", "ortalığı yıktı", "herkes şok",
    "resmen belli oldu mu", "ilk 11'ler", "ilk 11", "iddiası", "öne sürüldü", "kulis",
    "duyum", "menajer önerisi", "piyango gibi", "gözler ona çevrildi", "işte o isim",
    "işte detaylar", "gelecek mi", "gidecek mi", "ayrılacak mı", "ortaya çıktı",
    "düğmeye bastı", "harekete geçti", "çıldırtan", "bomba transfer", "sürpriz iddia",
    "ofsayta takıldı", "ofsayt gerekçesiyle", "direkten döndü", "net fırsat kaçtı",
    "sarı kart gördü", "kornerden", "taç atışı", "penaltı bekledi", "canlı anlatım",
    "dakika dakika", "anlık gelişme", "golü iptal edildi", "gol iptal edildi",
]

TURKISH_BIG_CLUBS = (
    "galatasaray", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas",
    "trabzonspor", "başakşehir", "basaksehir", "samsunspor", "anadolu efes",
    "houston rockets", "rockets",
)

CATEGORY_PIXABAY_QUERIES = {
    "SÜPER LİG": ["soccer stadium", "football match", "soccer ball"],
    "TÜRKİYE KUPASI": ["soccer stadium", "football match", "soccer ball"],
    "1. LİG": ["soccer stadium", "football match", "soccer ball"],
    "RESMİ TRANSFER": ["soccer stadium", "football jersey", "soccer pitch"],
    "TRANSFER": ["soccer stadium", "football match", "soccer pitch"],
    "AVRUPA": ["soccer stadium night", "football match", "soccer ball"],
    "MİLLİ TAKIM": ["soccer stadium", "football match", "soccer pitch"],
    "BASKETBOL": ["basketball court", "basketball game", "basketball hoop"],
    "VOLEYBOL": ["volleyball", "volleyball match", "indoor sports"],
    "FORMULA 1": ["formula racing", "race car track", "motorsport"],
    "FUTBOL": ["football match", "soccer stadium", "soccer ball"],
}

CATEGORY_QUESTIONS = {
    "SÜPER LİG": "Sizce bu gelişme Süper Lig yarışını nasıl etkiler? Yorumlarda paylaşın.",
    "TÜRKİYE KUPASI": "Kupada bu gelişmeyi nasıl değerlendiriyorsunuz? Yorumlarda paylaşın.",
    "1. LİG": "1. Lig'de bu sonuç yükselme yarışını nasıl etkiler? Yorumlarda paylaşın.",
    "RESMİ TRANSFER": "Bu resmi transfer ilk 11'de nasıl bir etki yaratır? Görüşünüzü yazın.",
    "TRANSFER": "Bu transfer gelişmesini nasıl değerlendiriyorsunuz? Yorumlara yazın.",
    "AVRUPA": "Avrupa arenasındaki bu gelişme hakkında ne düşünüyorsunuz?",
    "MİLLİ TAKIM": "A Milli Takım'daki bu gelişmeyi nasıl yorumluyorsunuz?",
    "BASKETBOL": "Parkede yaşanan bu gelişmeyi nasıl değerlendiriyorsunuz?",
    "VOLEYBOL": "Filedeki bu performans hakkında görüşünüz nedir?",
    "FORMULA 1": "Piste dair bu gelişmeyi nasıl yorumluyorsunuz?",
    "FUTBOL": "Maç ve açıklamalar hakkında sizin yorumunuz nedir?",
}

CATEGORY_HASHTAGS = {
    "SÜPER LİG": ["#süperlig", "#futbol", "#spor", "#türkiye"],
    "1. LİG": ["#1lig", "#tff1lig", "#futbol", "#spor"],
    "TÜRKİYE KUPASI": ["#türkiyekupası", "#futbol", "#spor", "#türkiye"],
    "RESMİ TRANSFER": ["#transfer", "#resmitransfer", "#süperlig", "#futbol"],
    "TRANSFER": ["#transfer", "#futbol", "#süperlig", "#spor"],
    "AVRUPA": ["#avrupa", "#futbol", "#şampiyonlarligi", "#spor"],
    "MİLLİ TAKIM": ["#millitakım", "#bizimçocuklar", "#futbol", "#spor"],
    "BASKETBOL": ["#basketbol", "#euroleague", "#nba", "#spor", "#basket"],
    "VOLEYBOL": ["#voleybol", "#fileninsultanları", "#spor", "#türkiye"],
    "FORMULA 1": ["#formula1", "#f1", "#motorspor", "#spor"],
    "FUTBOL": ["#futbol", "#spor", "#süperlig", "#haber"],
    "NBA": ["#nba", "#basketbol", "#spor"],
    "KADIN FUTBOLU": ["#kadınfutbolu", "#kadınfutbolsüperligi", "#futbol", "#spor"],
    "KADIN BASKETBOLU": ["#kadınbasketbolu", "#kbsl", "#basketbol", "#spor"],
    "KADIN VOLEYBOLU": ["#voleybol", "#sultanlarligi", "#fileninsultanları", "#spor"],
}

TOPIC_HASHTAGS = {
    "galatasaray": "#galatasaray",
    "fenerbahçe": "#fenerbahçe",
    "beşiktaş": "#beşiktaş",
    "trabzonspor": "#trabzonspor",
    "derbi": "#derbi",
    "şampiyonlar ligi": "#şampiyonlarligi",
    "avrupa ligi": "#avrupaligi",
    "konferans ligi": "#konferansligi",
    "milli takım": "#millitakım",
    "arda güler": "#ardagüler",
    "kenan yıldız": "#kenanyıldız",
    "hakan çalhanoğlu": "#hakançalhanoğlu",
    "osimhen": "#osimhen",
    "icardi": "#icardi",
    "mourinho": "#mourinho",
    "okan buruk": "#okanburuk",
    "transfer": "#transfer",
    "kap": "#kap",
    "euroleague": "#euroleague",
    "nba": "#nba",
    "alperen şengün": "#alperenşengün",
    "fenerbahçe beko": "#fenerbahçebeko",
    "anadolu efes": "#anadoluefes",
    "voleybol": "#voleybol",
    "filenin sultanları": "#fileninsultanları",
    "formula 1": "#formula1",
    "tff": "#tff",
    "uefa": "#uefa",
}

SHARE_CTAS = [
    "Spor gündemini kaçırmamak için gönderiyi kaydet ve @mansetotesispor'u takip et.",
    "Maç sonuçları ve resmi haberler için kaydetmeyi unutma.",
    # Takip içeren seçenek 2/3 ağırlıkta çıksın (büyüme: izleyiciyi takipçiye çevirmek)
    "Spor gündemini kaçırmamak için gönderiyi kaydet ve @mansetotesispor'u takip et.",
    "Her gün skorlar, transferler ve puan durumu için @mansetotesispor'u takip et.",
]

# Reels açıklamasında haberin hemen ardından gelen takip + neden satırı (Instagram "...devamı" kesiminden önce görünsün)
REEL_FOLLOW_LINES = [
    "Her gün maç sonuçları, puan durumu ve transferler için @mansetotesispor'u takip et.",
    "Skor, transfer ve puan durumu her gün @mansetotesispor'da: takip et.",
    "Maç sonuçlarını ve transferleri kaçırmamak için @mansetotesispor'u takip et.",
]


def reel_follow_line(seed: str = "") -> str:
    """Reels açıklaması için her zaman takip nedeni içeren tek satır (aynı haber için aynı cümle)."""
    return REEL_FOLLOW_LINES[sum(map(ord, seed or "")) % len(REEL_FOLLOW_LINES)]


def put_reel_follow_line(caption: str, seed: str = "") -> str:
    """Açıklamanın 2. paragrafına takip satırı koyar (zaten ilk 300 karakterde takip çağrısı varsa dokunmaz)."""
    if not caption or "takip et" in caption[:300].lower():
        return caption
    first, sep, rest = caption.partition("\n\n")
    if re.match(r"1[.)]\s", first):  # numaralı listede takip satırı maddelerin arasına girmesin
        body, _, tail = caption.rpartition("\n\n")
        return f"{body}\n\n{reel_follow_line(seed or first)}\n\n{tail}" if body else caption
    return f"{first}\n\n{reel_follow_line(seed or first)}" + (f"\n\n{rest}" if sep else "")

BREAKING_KEYWORDS = [
    "son dakika", "resmi açıklama", "kap bildirimi", "imzayı attı",
    "kadrodan çıkarıldı", "sakatlık", "görevden alındı", "istifa",
    "pfdk", "ceza", "iptal", "ertelendi", "acil",
]

# Rutin haberler hiçbir zaman SON DAKİKA rozeti almaz.
ROUTINE_NEWS_KEYWORDS = [
    "hazırlıklarına başladı", "hazırlıklarını sürdürdü", "hazırlıklarını tamamladı", "antrenman", "idman",
    "çalışmalarını sürdürdü", "çalışmalara başladı", "kampına", "kampa girdi", "kamp çalışma", "kampını", "maçın hakemi belli oldu", "muhtemel 11",
    "bugün karşılaşacak", "bugün karşı karşıya", "maçı ne zaman", "hangi kanalda", "saat kaçta",
]

MAJOR_BREAKING_KEYWORDS = [
    "resmi açıklama", "kap bildirimi", "imzayı attı", "şampiyon oldu", "şampiyonluğa ulaştı", "şampiyonluğunu ilan",
    "görevden alındı", "istifa",
]

TURKISH_STOPWORDS = {
    "ve", "ile", "için", "bir", "bu", "da", "de", "mi", "mu", "mı", "mü",
    "son", "dakika", "yeni", "göre", "kadar", "olan", "oldu", "olarak",
    "açıkladı", "açıklandı", "duyurdu", "geldi", "dedi", "yaptı", "üzerine",
    "hakkında", "sonra", "önce", "karar", "haber", "spor", "maç", "nasıl",
}

POSTED_FILE = Path("posted.json")
STORY_IMAGE = Path("latest_story.jpg")
POST_IMAGE = Path("latest_post.jpg")
OVERLAY_PNG = Path("reel_overlay.png")
BED_WAV = Path("news_bed.wav")
MUSIC_M4A = Path("news_music.m4a")
STOCK_MP4 = Path("stock_bg.mp4")
OUTPUT_REEL = Path("latest_reel.mp4")
REEL_COVER = Path("latest_cover.jpg")

IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IMGBB_API_KEY = os.environ.get("IMGBB_API_KEY", "").strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "").strip()
FORCE_MODE = os.environ.get("FORCE_MODE", "auto").strip().lower()
SKIP_JITTER = os.environ.get("SKIP_JITTER", "0").strip() == "1"
# DRY_RUN=1: deneme modu. Instagram/ImgBB/Telegram/Discord sahte, hiçbir şey yayınlanmaz (bkz. dry_run.py).
DRY_RUN = os.environ.get("DRY_RUN", "0").strip() == "1"
if DRY_RUN:
    import dry_run as _dry_run
    _dry_run.install(requests)
    SKIP_JITTER = True
# Meta (Graph) API çağrı sayacı: DRY_RUN sahtesinden sonra kurulur, deneme modunda da sayar (bkz. account_guard.py)
account_guard.install_api_counter(requests)

BG_DARK = (15, 23, 42)
CARD_DARK = (20, 28, 46)
ACCENT_EMERALD = (16, 185, 129)
ACCENT_GOLD = (245, 158, 11)
ACCENT_RED = (214, 31, 38)
TEXT_WHITE = (248, 250, 252)
TEXT_MUTED = (180, 192, 210)

CLUB_ACCENT_COLORS = [
    (("galatasaray", "cimbom"), (234, 179, 8)),        # Sarı-Kırmızı vurgusu (altın sarı)
    (("fenerbahçe", "fenerbahce", "kanarya"), (59, 130, 246)),  # Lacivert-Sarı (elektrik mavi)
    (("beşiktaş", "besiktas", "kartal"), (226, 232, 240)),      # Siyah-Beyaz (parlak gümüş-beyaz)
    (("trabzonspor",), (190, 18, 60)),                  # Bordo-Mavi (bordo)
    (("başakşehir", "basaksehir"), (249, 115, 22)),     # Turuncu-Lacivert
    (("anadolu efes",), (37, 99, 235)),                 # Efes Mavi
    (("milli takım", "a milli", "filenin sultanları", "ay-yıldızlı"), (225, 29, 46)),  # Ay-Yıldız Kırmızı
]

LEAGUE_ACCENT_COLORS = {
    "RESMİ TRANSFER": (245, 158, 11),  # Altın damga
    "SÜPER LİG": (225, 29, 72),        # Kırmızı
    "1. LİG": (249, 115, 22),          # Turuncu
    "TÜRKİYE KUPASI": (225, 29, 72),
    "AVRUPA": (56, 189, 248),          # UEFA Açık Mavi
    "MİLLİ TAKIM": (225, 29, 46),      # Milli Kırmızı
    "BASKETBOL": (249, 115, 22),       # Parke Turuncu
    "VOLEYBOL": (168, 85, 247),        # Mor
    "FORMULA 1": (239, 68, 68),        # F1 Kırmızı
    "TRANSFER": (245, 158, 11),        # Altın
    "FUTBOL": (16, 185, 129),          # Zümrüt
    "NBA": (29, 78, 216),              # NBA Lacivert
    "KADIN FUTBOLU": (236, 72, 153),   # Pembe
    "KADIN BASKETBOLU": (234, 88, 12), # Koyu Turuncu
    "KADIN VOLEYBOLU": (192, 38, 211), # Fuşya
}


def get_dynamic_accent(category: str = "", title: str = "", is_breaking: bool = False) -> tuple:
    if is_breaking:
        return ACCENT_RED
    if category == "RESMİ TRANSFER":
        return ACCENT_GOLD
    tl = (title or "").lower()
    for kws, color in CLUB_ACCENT_COLORS:
        if any(kw in tl for kw in kws):
            return color
    return LEAGUE_ACCENT_COLORS.get(category, ACCENT_EMERALD)


def rgb_to_ffmpeg_hex(rgb: tuple) -> str:
    return f"0x{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


# "RESMİ TRANSFER" yalnız başlık tamamlanmış bir transferi söylüyorsa verilir. Özetteki geçmiş bilgi ("sezon başında
# kadrosuna kattığı kaleci konuştu", Nübel röportajı 22.12.2026) ya da "galibiyete imza attı" deyimi etiket getirmez.
_TRANSFER_DONE_RE = re.compile(
    r"kadrosuna (?:kattı|katmıştır)\b|kadrosuna katt(?:ığını|ıklarını) (?:açıkladı|duyurdu|bildirdi)|\bimzayı attı\b|sözleşme(?:yi|ye)? (?:imzaladı|imza attı)\b|"
    r"['’](?:n?[ae]|y[ae]) (?:resmen )?imza attı\b|\byıllık imza(?:yı)? attı\b|resmen imza(?:yı|ladı)?\b|"
    r"\bresmen (?:[\wçğıöşü]+['’](?:de|da|te|ta)|transfer (?:etti|oldu))(?!\w)|"
    r"transferi(?:ni)? (?:resmen )?(?:açıkladı|duyurdu|bitirdi|tamamladı|tamamlandı|resmileşti|kap['’]a bildirdi)\b")
_TRANSFER_OFFICIAL_RE = re.compile(
    r"kap bildirimi|kap['’]a bildir|resmi açıklama|resmen|resmileş|imzayı att|imza att|imzala|kadrosuna katt[ıi]\b|kadrosuna katt(?:ığını|ıklarını)")
_TRANSFER_NOT_DONE_RE = re.compile(
    r"\?|iddia|yalanla|\bimza(?:yı)? at(?:acak|ıyor|mak|madı)|bekleniyor|(?:uzat|yenile)(?:dı|di|tı|ti|n|rek|yan|yen)|sponsor|teknik direktör|"
    r"\b(?:gol|galibiyet|zafer|rekor|tarih|gece|maç|başarı|şampiyonlu)[\wçğıöşü]*(?:['’]\w+)? (?:resmen )?imza")


def is_completed_transfer(title: str, summary: str = "") -> bool:
    tl = re.sub(r"\s+", " ", _tr_lower(title))
    al = re.sub(r"\s+", " ", _tr_lower(f"{title} {summary}"))
    if not _TRANSFER_DONE_RE.search(tl) or _TRANSFER_NOT_DONE_RE.search(tl) or not _TRANSFER_OFFICIAL_RE.search(al):
        return False
    return any(k in al for k in ("transfer", "bonservis", "kiralık", "sözleşme", "kadrosuna"))


def detect_official_transfer(article: dict) -> bool:
    if not article:
        return False
    if article.get("tier", 2) != 1 and article.get("trusted_corroborations", 0) < 1:
        return False
    return is_completed_transfer(article.get("title", ""), article.get("summary", ""))


def write_step_summary(kind: str, title: str, detail: str = ""):
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not summary_path:
        return
    try:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(f"### [{kind}] {title}\n")
            if detail:
                f.write(f"- {detail}\n")
    except Exception:
        pass


_SP_WOMEN_RE = re.compile(r"\b(?:kadın|kadınlar|bayan|women|wnba|sultanlar ligi|filenin sultanları|kbsl)")
_SP_WOMEN_LEAGUE_RE = re.compile(r"\b(?:kadın(?:lar)? (?:futbol|basketbol|voleybol)|kadın (?:takım|takımı|milli takım)|sultanlar ligi|filenin sultanları|kbsl|wnba)")
_SP_VOLLEY_RE = re.compile(r"\b(?:voleybol|filenin|sultanlar ligi|efeler ligi|vakıfbank|eczacıbaşı|set vermedi|setlik|sete\b|set(?:ler)?\s+(?:aldı|kaybetti|verdi))")
_SP_BASKET_RE = re.compile(r"\b(?:basketbol|tbf\b|euroleague|eurocup|nba|wnba|bsl\b|pota(?:da|sı|sına|ya|nın)?\b|ribaund|alperen|şengün|adem bona|anadolu efes|fenerbahçe beko|beşiktaş fibabanka|çbk mersin|kbsl)")
_SP_NBA_RE = re.compile(r"\b(?:nba|alperen|şengün|rockets|lakers|celtics|warriors|knicks|bucks|nuggets|thunder|spurs|wembanyama|lebron|curry|jokic|giannis)")
# UEFA turnuvası ifadesi (Avrupa kupası haberi)
_SP_UEFA_RE = re.compile(r"\b(?:şampiyonlar ligi|avrupa ligi|konferans ligi|uefa|avrupa kupası)")
# Yabancı lig/kulüp/teknik direktör/oyuncu (Süper Lig kulübü yoksa AVRUPA). Oyuncu için kulüp KODLANMAZ, yalnız ad.
_SP_FOREIGN_RE = re.compile(r"\b(?:premier lig|la liga|serie a|bundesliga|ligue 1|real madrid|barcelona|manchester|man\.? ?(?:united|city)|liverpool|arsenal|chelsea|tottenham|newcastle|aston villa|west ham|brighton|everton|bayern|dortmund|leverkusen|juventus|inter\b|milan|napoli|atalanta|lazio|fiorentina|roma\b|psg|paris saint|marsilya|monaco|lyon|atletico|atlético|sevilla|villarreal|real sociedad|ajax|benfica|sporting lizbon|porto\b|celtic|pochettino|guardiola|klopp|ancelotti|arteta|xabi alonso|mbappe|mbappé|haaland|bellingham|vinicius|lamine yamal|arda güler|kenan yıldız|hakan çalhanoğlu|orkun kökçü|ferdi kadıoğlu)")
_SP_TR_CLUB_RE = re.compile(r"\b(?:süper lig|galatasaray|fenerbahçe|beşiktaş|trabzonspor|başakşehir|samsunspor|göztepe|eyüpspor|konyaspor|antalyaspor|alanyaspor|kasımpaşa|rizespor|sivasspor|kayserispor|gaziantep|hatayspor|adana demirspor|bodrum|kocaelispor|gençlerbirliği|karagümrük|erzurumspor|tff|pfdk|derbi|türkiye kupası|1\. lig)")

# TFF 1. Lig / Trendyol 1. Lig / "1 Lig" (Süper Lig'den önce kontrol edilir; "21. Lig", "Ligue 1" eşleşmez)
_SP_DROPPED_RE = re.compile(r"\b(?:antalyaspor|kayserispor|karagümrük)\w*")
_SP_LIG1_RE = re.compile(r"(?<![\d.])(?:tff\s*)?(?:trendyol\s*)?1\.?\s*lig(?!\s*[a-zçğıöşü])|\btff\s*1\.?\s*lig|\btrendyol\s*1\.?\s*lig")


def classify_sport_category(title: str, summary: str) -> str:
    """Önce BAŞLIK, gerekirse özet. Branş (voleybol/basketbol) ve kadın/erkek ayrımı kulüp adından önce gelir:
    'Galatasaray' geçen bir kadın voleybol haberi SÜPER LİG olmaz. Avrupa etiketi yalnızca başlıkta Avrupa
    kupası/kulübü/oyuncusu varsa ya da başlıkta Türk kulübü yokken özette varsa verilir."""
    tl = _tr_lower(title)
    al = _tr_lower(f"{title} {summary}")
    # Özette yalnızca lig/takım ifadeleri sayılır ("kadın taraftarlar" gibi geçişler erkek haberini değiştirmesin)
    women = bool(_SP_WOMEN_RE.search(tl) or _SP_WOMEN_LEAGUE_RE.search(al))

    if not women and is_completed_transfer(title, summary):
        return "RESMİ TRANSFER"
    if _SP_VOLLEY_RE.search(tl) or (not _SP_BASKET_RE.search(tl) and _SP_VOLLEY_RE.search(al)):
        if women or "sultanlar" in al or "filenin sultanları" in al:
            return "KADIN VOLEYBOLU"
        return "VOLEYBOL"
    if _SP_BASKET_RE.search(tl) or (not _SP_TR_CLUB_RE.search(tl) and _SP_BASKET_RE.search(al)) or (
        _SP_TR_CLUB_RE.search(tl) and _SP_BASKET_RE.search(al) and not re.search(r"\b(?:gol|futbol|penaltı|stadyum)", al)
    ):
        if women:
            return "KADIN BASKETBOLU"
        if _SP_NBA_RE.search(tl) or (_SP_NBA_RE.search(al) and "euroleague" not in al and "g ligi" not in al):
            return "NBA"
        return "BASKETBOL"
    if women:
        return "KADIN FUTBOLU"
    # Milli takım yalnız özette geçiyorsa ("son olarak A Milli Takım'ı çalıştıran X") teklif/transfer başlığı TRANSFER'dir
    _national = ("a milli", "milli takım", "uluslar ligi", "dünya kupası", "ay-yıldızlı", "euro 202")
    if any(k in tl for k in _national):
        return "MİLLİ TAKIM"
    if any(k in al for k in _national):
        return "TRANSFER" if re.search(r"\bteklif|transfer|bonservis|sözleşme|\bimza|\banlaş|\bindirim|^iddia:", tl) else "MİLLİ TAKIM"
    if re.search(r"\bf1\b|formula 1|verstappen|hamilton|leclerc|grand prix", tl):
        return "FORMULA 1"
    if any(k in tl for k in ("transfer", "bonservis", "kiralık", "sözleşme", "kadro dışı")):
        return "TRANSFER"
    # 28.12.2026: "Kayserispor'da imza" (metinde "1. Lig ekibi") SÜPER LİG etiketiyle çıkacaktı
    if (_SP_LIG1_RE.search(tl) or re.search(r"1\. lig (?:ekib|takım)", al[:300])) and "süper lig" not in tl:
        return "1. LİG"
    # Futbol: önce başlık. UEFA turnuvası -> AVRUPA; Süper Lig kulübü (UEFA yok) -> SÜPER LİG; yabancı lig/kulüp -> AVRUPA.
    if _SP_UEFA_RE.search(tl):
        return "AVRUPA"
    # 30.12.2026: küme düşen Antalyaspor'un borç haberi SÜPER LİG etiketiyle çıktı (2026-27 Süper Lig'de olmayanlar)
    if _SP_DROPPED_RE.search(tl) and not _SP_TR_CLUB_RE.search(_SP_DROPPED_RE.sub(" ", tl)):
        return "1. LİG"
    # Kupa maçı/haberi "SÜPER LİG" etiketiyle çıkarsa son denetim paylaşımı engelliyor
    if "süper lig" not in tl and ("türkiye kupası" in tl or "ziraat türkiye kupası" in al[:300]):
        return "TÜRKİYE KUPASI"
    # 1.01.2027: "Fenerbahçe'de olmamıştı, İngiltere'de bambaşka birine dönüştü" (Norwich) SÜPER LİG etiketiyle engellendi
    if re.search(r"\bingiltere['’]de\b|\bchampionship\b", tl) and "süper lig" not in tl and not re.search(r"\bkamp", tl):
        return "AVRUPA"
    if _SP_TR_CLUB_RE.search(tl):
        return "SÜPER LİG"
    if _SP_FOREIGN_RE.search(tl):
        return "AVRUPA"
    # Başlıkta ipucu yok: özet. Özet uzun/yayıncı artığı içerebilir; ağırlıkla karar verilir (başta geçen UEFA, bol Türk kulübü).
    if _SP_LIG1_RE.search(al) and "süper lig" not in al:
        return "1. LİG"
    n_tr = len(_SP_TR_CLUB_RE.findall(al))
    n_uefa = len(_SP_UEFA_RE.findall(al))
    n_foreign = len(_SP_FOREIGN_RE.findall(al))
    if n_uefa and (not n_tr or (_SP_UEFA_RE.search(al[:400]) and n_uefa >= n_tr)):
        return "AVRUPA"
    if n_tr and n_tr >= n_foreign:
        return "SÜPER LİG"
    if n_foreign:
        return "AVRUPA"
    return "FUTBOL"


def build_dynamic_hashtags(category: str, title: str, is_breaking: bool = False, summary: str = "") -> str:
    text = f"{title} {summary}"
    tags = ["#sondakika"] if is_breaking else []
    for kw, tag in TOPIC_HASHTAGS.items():
        if aciklama_denetcisi.topic_in(kw, title) and tag not in tags:
            tags.append(tag)
        if len(tags) >= 3:
            break
    for base_tag in aciklama_denetcisi.supported_tags(CATEGORY_HASHTAGS.get(category, ["#spor", "#futbol"]), text):
        if base_tag not in tags:
            tags.append(base_tag)
    return " ".join(tags[:5])



UI_JUNK_RE = re.compile(
    r"(?:"
    r"Bunlar da İlginizi Çekebilir|İlginizi Çekebilir|İçerikten Görseller|Bunlar da|İlgili Haberler|"
    r"Okumak için tıklayın|Abone ol(?:mak)?|Yorum yap(?:mak)?|Fotoğraf:\s*[^.]+|Haberin devamı[^.]+|"
    r"Font\s+Boyutu|Yazıyı\s+Büyüt|Yazıyı\s+Küçült|Yazı\s+Boyutu|"
    r"Linki\s+Kopyala|Bağlantıyı\s+Kopyala|Şurada\s+Paylaş!?|Okuma\s+süresi\s*:\s*\d+\s*(?:dk|dakika)|"
    r"(?:NSosyal|Flipboard)|"
    r"(?:AA|İHA|DHA)?\s*Oluşturulma\s+Tarihi\s*:\s*(?:[A-Za-zÇĞİÖŞÜçğıöşü]+\s+\d{1,2},?\s+\d{4}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})(?:\s+\d{1,2}:\d{2})?|"
    r"Güncelleme\s+Tarihi\s*:\s*(?:[A-Za-zÇĞİÖŞÜçğıöşü]+\s+\d{1,2},?\s+\d{4}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})(?:\s+\d{1,2}:\d{2})?|"
    r"Giriş\s*:\s*\d{1,2}[./-]\d{1,2}[./-]\d{4}\s*[-–]?\s*\d{1,2}:\d{2}|"
    r"Paylaş(?:\s+(?:NSosyal|Twitter|X|Facebook|Linked[Ii]n|Whats[Aa]pp|Flipboard|Telegram|Instagram|Linki\s+Kopyala))+|"
    r"(?:\b(?:Twitter|Facebook|Linked[Ii]n|Whats[Aa]pp|Telegram)\b\s*){2,}|"
    r"(?<!\S)[×+<>‹›]+(?!\S)"
    r")",
    re.IGNORECASE,
)

FORBIDDEN_CARD_ARTIFACTS = (
    "font boyutu",
    "yazıyı büyüt",
    "yazıyı küçült",
    "yazı boyutu",
    "linki kopyala",
    "bağlantıyı kopyala",
    "nsosyal",
    "flipboard",
    "oluşturulma tarihi",
    "güncelleme tarihi",
    "haberi paylaş",
    "anadolu ajansı web sitesinde",
    "aa haber akış sistemi",
    "haber akış sistemi (has)",
    "okur temsilcimize ulaşabilirsiniz",
    "&#039;",
    "&apos;",
    "&quot;",
    "&amp;",
)


AGENCY_BOILERPLATE_RE = re.compile(
    r"(?:"
    r"Haberi\s+Paylaş[^\n]*|"
    r"Anadolu\s+Ajansı\s+web\s+sitesinde[^\n]*|"
    r"AA\s+Haber\s+Akış\s+Sistemi[^\n]*|"
    r"\(HAS\)\s*üzerinden[^\n]*|"
    r"Abonelik\s+için\s+lütfen\s+iletişime\s+geçiniz\.?|"
    r"Bu\s+haberde\s+bir\s+hata\s+mı\s+var\??[^\n]*|"
    r"Her\s+türlü\s+talep,?\s*şik[aâ]yet\s+ve\s+görüş\s+için[^\n]*|"
    r"okur\s+temsilcimize\s+ulaşabilirsiniz\.?|"
    r"Bu\s+içerik\s+(?:AA|İHA|DHA)\s+abonelik[^\n]*|"
    r"Tüm\s+hakları\s+saklıdır\.?"
    r")",
    re.IGNORECASE,
)


def strip_agency_boilerplate(text: str) -> str:
    if not text:
        return ""
    text = fix_mojibake(text)
    # AA'nın metin sonu reklam/abonelik bloklarını ilk tetiklendikleri yerden kes
    cut_markers = (
        "haberi paylaş",
        "anadolu ajansı web sitesinde",
        "aa haber akış sistemi",
        "haber akış sistemi (has)",
        "abonelik için lütfen iletişime",
        "bu haberde bir hata mı var",
        "okur temsilcimize ulaşabilirsiniz",
        "her türlü talep, şikâyet",
        "her türlü talep, şikayet",
    )
    out = text
    low = out.lower()
    cut_idx = -1
    for m in cut_markers:
        pos = low.find(m)
        if pos != -1 and (cut_idx == -1 or pos < cut_idx):
            cut_idx = pos
    if cut_idx != -1:
        out = out[:cut_idx].strip()
    out = AGENCY_BOILERPLATE_RE.sub("", out)
    out = re.sub(r"[ \t]+", " ", out).strip()
    return out


def strip_ui_junk(text: str) -> str:
    t = deep_unescape_html(text or "")
    # Hürriyet / Demirören / haber sitesi paylaşım çubuğu ve başlangıç zaman damgası temizliği
    t = re.sub(
        r"^.*?(?:Linki\s+Kopyala|Bağlantıyı\s+Kopyala|Flipboard|NSosyal)\s*(?:(?:AA|İHA|DHA)\b)?\s*"
        r"(?:Oluşturulma\s+Tarihi\s*:\s*[^\n]{0,36}?\d{1,2}:\d{2})?\s*",
        "",
        t,
        flags=re.IGNORECASE,
    )
    t = UI_JUNK_RE.sub(" ", t)
    t = re.sub(r"^(?:AA|İHA|DHA)\s+(?=\S)", "", t)
    t = re.sub(r"[ \t]+", " ", t).strip()
    return t

CAPTION_BOILERPLATE_RE = re.compile(
    r"(?:(?:Sonraki|Önceki|İlgili|Benzer|Önerilen)\s+haber[^\n]*|"
    r"Devamını\s+oku[^\n]*|Bunu\s+da\s+okuyabilirsiniz[^\n]*|"
    r"Günün\s+öne\s+çıkanları[^\n]*|"
    r"Abone ol(?:mak)?|İlginizi çekebilir|Okumak için tıklayın|"
    r"Yorum yap(?:mak)?|Fotoğraf:\s*[^.]+|Haberin devamı[^.]+)\.?",
    re.IGNORECASE,
)


def sanitize_and_validate_caption(caption: str) -> str:
    """Caption metnini yazım/HTML artıkları, yarım cümle ve alakasız kalıplardan temizler."""
    text = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(caption or "")))
    text = CAPTION_BOILERPLATE_RE.sub("", text)
    text = re.sub(r"\((?:AA|İHA|DHA)\)", "", text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    # İlk satırdaki [ETİKET] sona hashtag olarak taşınır: ilk satır haberin kendisi olsun (kullanıcı isteği 21.12.2026)
    cleaned = caption_label.move_label_to_hashtag(cleaned)
    if len(cleaned) > 2100:
        cleaned = cleaned[:2100].rsplit("\n", 1)[0].strip()
    # Sayfa imzası yoksa hashtag satırının önüne ekle (editör denetimi imzasız açıklamayı uyarıyordu)
    if cleaned and "@mansetotesispor" not in cleaned:
        parts = cleaned.rsplit("\n", 1)
        if len(parts) == 2 and parts[1].lstrip().startswith("#"):
            cleaned = f"{parts[0]}\n@mansetotesispor\n{parts[1]}"
        else:
            cleaned = f"{cleaned}\n\n@mansetotesispor"
    return cleaned



# ==========================================================
# YAYIN ÖNCESİ KONTROL EDİTÖRÜ & TON SINIFLANDIRMASI
# ==========================================================
SENSITIVE_TONE_KEYWORDS = (
    "saygı duruşu", "vefat", "hayatını kaybetti", "başsağlığı", "taziye",
    "cenaze", "şehit", "ölüm", "öldü", "deprem", "felaket", "yas ilan", "yas tut", "milli yas", "anma",
    "yitirdi", "aci kayb", "acı kayb", "katliam", "intihar", "yaralandı",
)
INJURY_PENALTY_KEYWORDS = (
    "sakatlık", "sakatlandı", "ameliyat", "sezonu kapattı", "ceza", "pfdk",
    "men edildi", "ihraç", "kırmızı kart", "doping",
)
MATCH_RACE_KEYWORDS = (
    "maç sonucu", "puan durumu", "lider", "şampiyonluk", "derbi", "yendi",
    "mağlup", "berabere", "galibiyet", "yenilgi", "puan kaybetti", "kazandı",
)
TRANSFER_TONE_KEYWORDS = (
    "transfer", "imza attı", "bonservis", "kiralık", "sözleşme", "kadrosuna kattı",
    "uzattı", "resmen", "kap bildirimi",
)

def detect_article_tone(article: dict) -> str:
    text_l = f"{article.get('title', '')} {article.get('summary', '')}".lower()
    # Kelime başı eşleşmesi: "yas" -> "piyasa", "sel" -> "yükseldi" gibi yanlış hassas ton tespitini önler
    if any(re.search(r"(?<!\w)" + re.escape(k), text_l) for k in SENSITIVE_TONE_KEYWORDS):
        return "sensitive"
    if any(k in text_l for k in INJURY_PENALTY_KEYWORDS):
        return "injury_penalty"
    if any(k in text_l for k in TRANSFER_TONE_KEYWORDS):
        return "transfer"
    if any(k in text_l for k in MATCH_RACE_KEYWORDS):
        return "match_race"
    return "general"

_CTA_RECORD_RE = re.compile(r"rekor|tarihe geç|tarih yaz|tarihi (?:gece|başarı|an\b)|barajını (?:aş|geç)|kariyer(?:inin|inde)|ödül|yılın (?:futbolcu|oyuncu|sporcu)")
_CTA_TABLE_RE = re.compile(r"lider|zirve|şampiyonluk|puan (?:durumu|farkı|kayb|cetveli)|averaj")
_CTA_RESULT_RE = re.compile(r"maç sonucu|yendi|mağlup|berabere|kazandı|galip|devirdi|galibiyet|yenilgi|\b\d{1,3}-\d{1,3}\b(?!\.|\s*hafta)")


def build_contextual_cta(article: dict, tone: str) -> str:
    """Kapanış sorusu haberin KONUSUNA göre, yani başlığa bakarak seçilir. Özette "yenilgi" ya da "ceza sahası" geçmesi
    soruyu belirlemez (kariyer rekoru haberine "zirve yarışını nasıl etkiler" sorulmuştu, 22.12.2026)."""
    if tone == "sensitive" or (tone == "general" and not is_commentary_title_for_cta(article)):
        return ""
    t = _tr_lower(article.get("title", ""))
    if re.search(r"sakat|ameliyat|sezonu kapattı", t) and not re.search(r"sakat\w* yok|sakatlığı(?:nı)? atlat|iyileş", t):
        return "Geçmiş olsun. Sizce takım bu eksikliği nasıl kapatır?"
    if re.search(r"(?<!\w)ceza(?:sı\w*|ya|yı|lar\w*|landır\w*)?(?!\w)(?!\s*saha)|pfdk|men edildi|ihraç|kırmızı kart|doping", t):
        return "Bu kararı nasıl değerlendiriyorsunuz?"
    if re.search(r"transfer|teklif|imza|bonservis|kiralık|sözleşme|kadrosuna kat|kap bildirimi", t):
        return "Bu hamleyi nasıl değerlendiriyorsunuz? Yorumlarda paylaşın."
    if is_commentary_title_for_cta(article):
        return "Bu açıklamaya katılıyor musunuz?"
    if _CTA_RECORD_RE.search(t):
        return "Bu başarıyı nasıl değerlendiriyorsunuz? Yorumlarda paylaşın."
    if _CTA_TABLE_RE.search(t):
        return "Sizce bu sonuç zirve yarışını nasıl etkiler? Yorumlarda paylaşın."
    if _CTA_RESULT_RE.search(t):
        return "Sizce maçın öne çıkan ismi kimdi? Yorumlarda paylaşın."
    return "Bu gelişmeyi nasıl değerlendiriyorsunuz? Yorumlarda paylaşın."


def is_commentary_title_for_cta(article: dict) -> bool:
    return bool(re.search(r"eleştir|yorumcu|tepki|sert çıkış|(?<!\w)dedi|açıkladı|konuştu", _tr_lower(article.get("title", ""))))

def build_reel_hook_text(article: dict, is_breaking: bool = False) -> str:
    tone = detect_article_tone(article)
    if tone == "sensitive":
        return ""
    if is_breaking:
        return "SON DAKİKA"
    if tone == "transfer":
        return "RESMİ GELİŞME"
    if tone == "match_race":
        return "GÜNÜN ÖNE ÇIKANI"
    if tone == "injury_penalty":
        return "KULÜP GÜNDEMİ"
    return article.get("category", "SPOR")

SHOW_SOURCE_CREDIT = os.environ.get("SHOW_SOURCE_CREDIT", "1").strip() == "1"  # furkan 27.12.2026: "kaynağı aç ama küçük olsun"


def should_show_source(content_kind: str = "news", article: dict | None = None) -> bool:
    """Kart ve açıklamalarda 'Kaynak:' satırı kullanıcı isteğiyle varsayılan KAPALI; SHOW_SOURCE_CREDIT=1 ile açılır.
    Özgün/marka kartlarında (fikstür, skor, efsaneler, tarihte bugün) gereksiz 'Kaynak:' kalabalığını kaldırır;
    üçüncü taraf haber/alıntı içeriklerinde temiz kaynak atfı bırakır."""
    if not SHOW_SOURCE_CREDIT:
        return False
    if content_kind in ("original", "legends", "history_today", "fixture", "standings", "scores", "summary", "weekend_guide"):
        return False
    if not article:
        return False
    src = (article.get("source") or "").strip().lower()
    if not src or "manset" in src or "mö spor" in src:
        return False
    return True


def editor_assistant_fix_caption(article: dict, caption: str, is_breaking: bool = False, content_kind: str = "news") -> tuple[str, list[str]]:
    """Editör asistanı: unutulan @mansetotesispor etiketini, eksik hashtagleri, noktalama hatalarını ve ton uyumsuzluğunu otomatik düzeltir."""
    fixes = []
    cleaned = sanitize_and_validate_caption(caption)
    tone = detect_article_tone(article)

    # 1. Türkçe kesme işareti / noktalama boşluğu düzeltme
    fixed_punct = re.sub(r"\s+([,.;:!?\)\]])", r"\1", cleaned)
    fixed_punct = re.sub(
        r"\s+(['’])(nin|nın|nun|nün|in|ın|un|ün|de|da|te|ta|den|dan|ten|tan|e|a|ye|ya|i|ı|u|ü|yi|yı|yu|yü|le|la|yle|yla)\b",
        r"\1\2",
        fixed_punct,
        flags=re.IGNORECASE,
    )
    if fixed_punct != cleaned:
        cleaned = fixed_punct
        fixes.append("noktalama/kesme işareti düzeltildi")

    # 2. Hassas içerikte (yas/vefat/felaket) uygunsuz CTA temizliği
    if tone == "sensitive":
        before = cleaned
        for bad_line in (
            "Süper Lig yarışını nasıl etkiler",
            "zirve yarışını nasıl etkiler",
            "arkadaşına gönder",
            "Yorumlarda paylaşın",
            "maçın adamı kimdi",
            "öne çıkan ismi kimdi",
            "Sizce bu gelişme",
        ):
            cleaned = "\n".join(ln for ln in cleaned.splitlines() if bad_line.lower() not in ln.lower())
        if cleaned != before:
            fixes.append("hassas ton için uygunsuz CTA kaldırıldı")

    # 3. Genel spam CTA kaldır
    before_spam = cleaned
    cleaned = "\n".join(ln for ln in cleaned.splitlines() if "arkadaşına gönder" not in ln.lower())
    if cleaned != before_spam:
        fixes.append("genel spam CTA kaldırıldı")

    # 4. Kaynak politikası: özgün/marka paylaşımlarında gereksiz Kaynak: satırını kaldır
    if not should_show_source(content_kind, article):
        before_src = cleaned
        cleaned = "\n".join(ln for ln in cleaned.splitlines() if not ln.strip().lower().startswith("kaynak:"))
        if cleaned != before_src:
            fixes.append("özgün paylaşım için kaynak satırı temizlendi")

    # 5. Eksik @mansetotesispor marka imzası
    if "@mansetotesispor" not in cleaned.lower():
        cleaned = cleaned.rstrip() + "\n@mansetotesispor"
        fixes.append("@mansetotesispor imzası eklendi")

    # 6. Eksik veya az hashtag kontrolü (otomatik 5-7 arası)
    existing_tags = re.findall(r"#[\wçğıöşüÇĞİÖŞÜ]+", cleaned)
    if len(existing_tags) < 3:
        auto_tags = build_dynamic_hashtags(article.get("category", "FUTBOL"), article.get("title", ""), is_breaking=is_breaking, summary=article.get("summary", ""))
        cleaned = cleaned.rstrip() + "\n" + auto_tags
        fixes.append("eksik hashtagler tamamlandı")

    # 7. Unutulan kategori/resmi transfer etiketi
    if detect_official_transfer(article) and article.get("category") != "RESMİ TRANSFER":
        article["category"] = "RESMİ TRANSFER"
        fixes.append("RESMİ TRANSFER damgası eklendi")

    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if len(cleaned) > 2100:
        cleaned = cleaned[:2100].rsplit("\n", 1)[0].strip()
        fixes.append("caption 2100 karakter sınırına göre kırpıldı")
    return cleaned, fixes


def editorial_review_before_publish(article: dict, caption: str, is_breaking: bool = False, content_kind: str = "news") -> tuple[bool, str, str]:
    """Her paylaşım öncesi otonom Editör Yardımcısı kapısı: profile uygunluğu denetler, unutulan yerleri kendi düzeltir."""
    tone = detect_article_tone(article)
    title = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(article.get("title", "")))).strip()
    summary = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(article.get("summary", "")))).strip()
    summary = aciklama_denetcisi.clean_text(summary).strip()
    article["title"] = title
    article["summary"] = summary
    caption = aciklama_denetcisi.clean_caption(caption)
    if len(title) < 20 or len(summary) < 25:
        return False, caption, "Başlık veya özet eksik"
    bad_art = next((a for a in FORBIDDEN_CARD_ARTIFACTS if a in f"{title} {summary} {caption}".lower()), None)
    if bad_art:
        return False, caption, f"Artık UI/ajans/HTML kalıntısı engellendi: {bad_art}"
    if QUESTION_CLICKBAIT_RE.search(title):
        return False, caption, "Soru/tıklama tuzağı başlık"
    if article.get("tier", 2) == 2 and article.get("corroborations", 1) < 2:
        return False, caption, "2. kademe tek kaynak"
    if is_breaking and not article.get("desk_major_event") and (article.get("corroborations", 1) < 2 or article.get("trusted_corroborations", 0) < 1):
        return False, caption, "Son dakika yetersiz teyit"

    cleaned, fixes = editor_assistant_fix_caption(article, caption, is_breaking=is_breaking, content_kind=content_kind)
    fix_note = f", düzeltmeler: {', '.join(fixes)}" if fixes else ""
    if fixes:
        write_step_summary("EDİTÖR DÜZELTMESİ", title[:60], ", ".join(fixes))
    qa_ok, qa_data, qa_reason = qa_auditor_assistant(
        title[:40], title=title, summary=summary, caption=cleaned, is_house_card=(content_kind != "news")
    )
    if not qa_ok:
        return False, cleaned, qa_reason
    pub_ok, pub_data, pub_reason = publishing_specialist_gate(
        title[:40], article=article, caption=qa_data["caption"],
        is_breaking=is_breaking, is_house_card=(content_kind != "news"),
    )
    if not pub_ok:
        return False, qa_data["caption"], pub_reason
    # Son okuma: Reels dahil her haber açıklamasını Gemini okur; yalnız silme yapabilir, okunamazsa yayın durmaz
    final_cap, removed, notes = aciklama_denetcisi.gemini_audit(
        title, pub_data["caption"], question=build_contextual_cta(article, tone), handle="@mansetotesispor")
    for piece in removed:
        article["summary"] = re.sub(r"\s{2,}", " ", article["summary"].replace(piece, " ")).strip()  # kartta da çıkmasın
    print(f"Açıklama denetçisi: {', '.join(notes) or 'metin yok'}")
    return True, final_cap, f"OK (ton={tone}{fix_note}, {pub_reason})"


# ==========================================================
# 3. BAĞIMSIZ ASİSTAN: GÖRSEL, SIRALAMA & VERİ QA DENETÇİSİ
# ==========================================================
_DAY_ORDER_MAP = {
    "pzt": 0, "pazartesi": 0,
    "sal": 1, "salı": 1,
    "çar": 2, "çrş": 2, "çarşamba": 2,
    "per": 3, "prş": 3, "perşembe": 3,
    "cum": 4, "cuma": 4,
    "cmt": 5, "cumartesi": 5,
    "paz": 6, "pazar": 6,
}


def sort_and_validate_schedule_rows(rows: list[str]) -> tuple[list[str], list[str]]:
    """Maç/fikstür satırlarında Türkçe isimleri düzeltir ve gün+saat sırasını (Cmt→Paz, artan saat) garanti eder."""
    fixes = []
    parsed = []
    all_sched = True
    for idx, raw in enumerate(rows or []):
        clean_r = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(str(raw))))
        clean_r = normalize_tr_sports_name(clean_r)
        if clean_r != raw:
            fixes.append("satır metni/Türkçe takım adı düzeltildi")
        m = re.match(r"^(Pzt|Sal|Çar|Çrş|Per|Prş|Cum|Cmt|Paz)\s+(\d{1,2}):(\d{2})\s*\|", clean_r, re.IGNORECASE)
        if m:
            d_key = _DAY_ORDER_MAP.get(m.group(1).lower(), 99)
            t_min = int(m.group(2)) * 60 + int(m.group(3))
            parsed.append((d_key, t_min, idx, clean_r))
        else:
            all_sched = False
            parsed.append((99, 9999, idx, clean_r))

    if all_sched and len(parsed) >= 2:
        orig_order = [p[3] for p in parsed]
        parsed.sort(key=lambda x: (x[0], x[1], x[2]))
        sorted_rows = [p[3] for p in parsed]
        if sorted_rows != orig_order:
            fixes.append("hafta sonu/fikstür satırları kronolojik sıralandı (gün + saat)")
        return sorted_rows, list(dict.fromkeys(fixes))
    return [p[3] for p in parsed], list(dict.fromkeys(fixes))


def qa_auditor_assistant(
    context_label: str,
    title: str = "",
    summary: str = "",
    caption: str = "",
    rows: list[str] | None = None,
    footer_note: str = "",
    is_house_card: bool = False,
) -> tuple[bool, dict, str]:
    """3. Bağımsız Asistan: Editör'ün kaçırdığı sıralama, rozet taşması, UI artığı, Türkçe ad ve kaynak hatalarını yakalar."""
    fixes = []
    t = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(title or ""))).strip()
    s = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(summary or ""))).strip()
    c = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(caption or ""))).strip()
    f = (footer_note or "").strip()

    if is_house_card:
        if any(k in f.lower() for k in ("fikstür:", "espn", "kaynak:", "veri:")):
            f = ""
            fixes.append("özgün kart altındaki kaynak/ESPN satırı kaldırıldı")
        cleaned_lines = [ln for ln in c.splitlines() if not ln.strip().lower().startswith(("kaynak:", "fikstür:"))]
        if len(cleaned_lines) != len(c.splitlines()):
            c = "\n".join(cleaned_lines).strip()
            fixes.append("özgün kart caption'ından Kaynak satırı temizlendi")

    clean_rows = rows
    if rows is not None:
        clean_rows, r_fixes = sort_and_validate_schedule_rows(rows)
        fixes.extend(r_fixes)

    blob = " ".join([t, s, c, " ".join(clean_rows or [])]).lower()
    bad_art = next((a for a in FORBIDDEN_CARD_ARTIFACTS if a in blob), None)
    if bad_art:
        write_step_summary("QA ASİSTANI - RED", context_label, f"Kalıntı engellendi: {bad_art}")
        return False, {}, f"QA RED: artık kalıntı ({bad_art})"

    # Çift kodlanmış herhangi bir HTML entity kaldıysa engelle
    if re.search(r"&(?:#\d+|#x[0-9a-fA-F]+|amp|apos|quot);", blob):
        write_step_summary("QA ASİSTANI - RED", context_label, "HTML entity kalıntısı")
        return False, {}, "QA RED: HTML entity kalıntısı"

    if fixes:
        write_step_summary("QA ASİSTANI - DÜZELTME", context_label, ", ".join(fixes))
    else:
        write_step_summary("QA ASİSTANI - ONAY", context_label, "Tüm kontroller temiz")

    return True, {"title": t, "summary": s, "caption": c, "rows": clean_rows, "footer_note": f}, "QA OK"


def is_valid_article_photo(img_path: Path) -> bool:
    """Bozuk, küçük, aşırı ince veya düz logo/banner görsellerini reddeder."""
    try:
        from PIL import ImageStat
        with Image.open(img_path) as im:
            w, h = im.size
            if w < 500 or h < 280:
                return False
            ratio = w / max(h, 1)
            if ratio < 0.50 or ratio > 2.60:
                return False
            stat = ImageStat.Stat(im.convert("L"))
            if stat.stddev[0] < 16.0:
                print(f"Görsel kalite reddi [Düz logo/banner, stddev={stat.stddev[0]:.1f}]: {img_path.name}")
                return False
            return True
    except Exception:
        return False

def build_caption(article: dict, is_breaking: bool = False, reel: bool = False) -> str:
    prefix = "SON DAKİKA" if is_breaking else article["category"]
    tone = detect_article_tone(article)
    question = build_contextual_cta(article, tone)
    hashtags = build_dynamic_hashtags(article["category"], article["title"], is_breaking=is_breaking, summary=article.get("summary", ""))
    # Hashtagleri en fazla 5 alakalı etiketle sınırla (account_guard.HASHTAG_MAX)
    tags_list = [t for t in hashtags.split() if t.startswith("#")][:5]
    hashtags_clean = " ".join(tags_list)
    body_summary = fit_clean_summary(article["summary"], max_chars=1100, wrap_width=120, max_lines=20)
    parts = [f"[{prefix}] {article['title']}"]
    if reel and tone != "sensitive":
        # Reels: kanca (haberin kendisi) hemen ardından takip nedeni, "...devamı" kesiminden önce görünür
        parts.append(reel_follow_line(article.get("title", "")))
    parts.append(body_summary)
    if article.get("standing_line"):
        parts.append("📊 " + article["standing_line"])   # puan durumuna etkisi (yalnız doğrulanmış tabloyla)
    if question:
        parts.append(question)
    if tone != "sensitive" and not reel:
        parts.append(follow_cta_line("sport", article.get("title", "")))
    if should_show_source("news", article):
        parts.append(f"Kaynak: {article['source']} • @mansetotesispor\n{hashtags_clean}")
    else:
        parts.append(f"@mansetotesispor\n{hashtags_clean}")
    raw = "\n\n".join(parts)
    return sanitize_and_validate_caption(raw)



def pixel_wrap(draw, text: str, font, max_w: int) -> list[str]:
    """Metni karakter sayısına göre değil gerçek piksel genişliğine göre böler (özet kutusunun tamamını kullanır)."""
    lines, cur = [], ""
    for w in (text or "").split():
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_follow_pill(draw, right_x: int, center_y: int, left_limit: int, accent=None) -> None:
    """Alt bilgi satırının sağına küçük "TAKİP ET" hapı. Sol taraftaki kaynak yazısına değecekse çizilmez."""
    f = load_font(24, bold=True)
    label = "+ TAKİP ET"
    w = int(draw.textlength(label, font=f)) + 44
    x1 = right_x - w
    if x1 <= left_limit + 24:
        return
    draw.rounded_rectangle([(x1, center_y - 24), (right_x, center_y + 24)], radius=24, fill=accent or ACCENT_EMERALD)
    draw.text(((x1 + right_x) // 2, center_y), label, font=f, fill=TEXT_WHITE, anchor="mm")


def load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


_MOJIBAKE_MARKER_RE = re.compile(r"(?:Ã[¼¶§œ–‡]|Ä[±Ÿ°žŸ]|Å[Ÿž]|â€[™“”–—]|â€™|â€œ|â€\x9d|Ã\xa0)")


def fix_mojibake(text: str) -> str:
    """UTF-8 baytlarının latin-1/cp1252 olarak yanlış çözüldüğü Türkçe metinleri onarır."""
    if not text or not _MOJIBAKE_MARKER_RE.search(text):
        return text or ""
    for enc in ("cp1252", "latin-1"):
        try:
            fixed = text.encode(enc).decode("utf-8")
            if not _MOJIBAKE_MARKER_RE.search(fixed):
                return fixed
        except Exception:
            continue
    try:
        fixed = text.encode("latin-1", errors="ignore").decode("utf-8", errors="ignore")
        if fixed and len(fixed) >= len(text) * 0.7 and len(_MOJIBAKE_MARKER_RE.findall(fixed)) < len(_MOJIBAKE_MARKER_RE.findall(text)):
            return fixed
    except Exception:
        pass
    return text


def has_mojibake(text: str) -> bool:
    return bool(text and _MOJIBAKE_MARKER_RE.search(text))


try:
    from board_upgrades import (
        OpsHealthTracker,
        GRID_SAFE_BOTTOM_MARGIN_PX,
        extract_score_badge_text,
        get_locked_palette,
        select_clean_fallback_theme,
        cross_check_two_sources,
        is_stale_article,
        should_balance_club_or_category,
        verify_score_diff_consistency,
        normalize_turkish_entities,
        declutter_clickbait_title,
        build_why_it_matters_line,
        build_dynamic_hashtags as board_build_dynamic_hashtags,  # bot.py'deki (str donduren, is_breaking alan) surumu EZMEMESI icin takma ad
        check_page_boundary,
        detect_followup_development,
        build_morning_agenda_message,
        build_weekly_performance_report,
        build_post_publish_check_state,
        check_reel_cover_dimensions,
        detect_night_zero_reach,
        build_correction_comment,
        answer_follower_question,
        is_blacklisted_spam_comment,
        summarize_weekly_error_log,
        format_telegram_quick_alert,
    )
    _OPS_HEALTH = OpsHealthTracker(Path("ops_health_state.json"))
except Exception as _bu_err:
    print(f"[BOARD_UPGRADES] Import atlandı: {_bu_err}")
    _OPS_HEALTH = None


try:
    from growth_engine_v2 import (
        GrowthQueueTracker,
        build_saveable_five_point_card,
        format_carousel_hook_slide,
        is_dm_shareable_topic,
        next_grid_rhythm_slot,
        compute_trend_priority_bonus,
        build_delta_comparison_line,
        build_pre_match_three_stats,
        is_turkish_star_abroad,
        build_binary_comment_prompt,
        build_share_tag_hook,
        build_reel_two_second_hook,
        get_optimized_profile_bios,
        build_cross_promo_story_text,
        is_collab_candidate,
        select_format_for_peak_hour,
        build_weekly_top_five_digest,
        check_first_30min_momentum,
        compute_follower_conversion_rate,
        find_missing_trending_topics,
        should_refresh_pinned_post,
        build_pinned_poll_comment,
        suggest_sister_page_reply,
        suggest_highlight_album,
        compute_readability_score,
        build_breaking_burst_plan,
    )
    _GROWTH_V2 = GrowthQueueTracker(Path("growth_v2_state.json"))
except Exception as _gv2_err:
    print(f"[GROWTH_V2] Import atlandı: {_gv2_err}")
    _GROWTH_V2 = None


def deep_unescape_html(raw: str) -> str:
    text = raw or ""
    for _ in range(4):
        new_t = html.unescape(text)
        if new_t == text:
            break
        text = new_t
    text = fix_mojibake(text)
    text = text.replace("&#039;", "'").replace("&#39;", "'").replace("&apos;", "'").replace("\xa0", " ")
    return text


def clean_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = deep_unescape_html(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.;:!?)\]])", r"\1", text)
    text = re.sub(r"\s+(['’])(nin|nın|nun|nün|in|ın|un|ün|de|da|te|ta|den|dan|ten|tan|e|a|ye|ya|i|ı|u|ü|yi|yı|yu|yü|le|la|yle|yla)\b", r"\1\2", text, flags=re.IGNORECASE)
    return text


TR_ABBR_RE = re.compile(
    r"\b(Prof|Dr|Doç|Yrd|Av|Alb|Gen|Bşk|vb|vs|vd|bkz|örn|yy|sa|dk|sn|kr|TL|Ltd|Şti|T\.C|A\.Ş|M\.Ö|M\.S)\.",
    re.IGNORECASE,
)


def split_turkish_sentences(text: str) -> list[str]:
    """Türkçe sıra sayıları (16.) ve kısaltmaları (Prof., A.Ş.) bölmeden tam cümlelere ayırır."""
    protected = re.sub(r"\b(\d+)\.", r"\1__DOT__", text)
    protected = TR_ABBR_RE.sub(lambda m: m.group(0)[:-1] + "__DOT__", protected)
    # Ad baş harfi cümle sonu değildir (31.12.2026: "Mahsun E. Yakalanarak tutuklandı")
    protected = re.sub(r"\b([A-ZÇĞİÖŞÜ])\.(?=\s)", r"\1__DOT__", protected)
    parts = re.split(r"(?<=[.!?])\s+", protected)
    # Tırnak içindeki cümleler ayrılmaz (29.12.2026: açıklama 'Eksiklerimizi biliyoruz ..." ifadelerini' diye,
    # sözü söyleyen ve açılış tırnağı olmadan başladı). Kapanmayan tırnaklı kuyruk atılır.
    out, buf = [], ""
    for p in parts:
        buf = f"{buf} {p.replace('__DOT__', '.').strip()}".strip()
        if buf and len(re.findall('["“”]', buf)) % 2 == 0:
            out.append(buf)
            buf = ""
    return out


def _word_stems(text: str) -> set:
    return {w[:5] for w in re.findall(r"[a-zçğıöşüâîû]{4,}", _tr_lower(text))}


def _drop_unrelated_paragraphs(paras: list, reference: str) -> list:
    """Haber gövdesi yerine sayfadaki BAŞKA haberlerin metni gelmesin (AA'nın yalnız tablo görseli olan sayfasında
    "Süper Lig'de görünüm" kartına Konya'daki bina enkazı özeti yazılmıştı, 22.12.2026). Başlık/RSS özetiyle en az
    2 ortak sözcüğü olan ilk paragrafa kadar olanlar atılır; hiçbiri uymuyorsa boş döner (RSS özeti kalır)."""
    ref = _word_stems(reference)
    if len(ref) < 3:
        return paras  # karşılaştırmaya yetecek sözcük yok
    for i, p in enumerate(paras):
        if len(_word_stems(p) & ref) >= 2:
            return paras[i:]
    return []


def _page_title(page: str) -> str:
    m = (re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content="(.*?)"', page, flags=re.I | re.S)
         or re.search(r"<title[^>]*>(.*?)</title>", page, flags=re.I | re.S))
    return clean_html(m.group(1)) if m else ""


# Haberden sonra gelen yan kutuların başlığı ("SPONSORLU", "En Çok Okunanlar"...): etiketin tek başına metni
_SIDE_BOX_RE = re.compile(r">\s*(?:sponsorlu(?:\s+içerik)?|son dakika haberler[i]?|öne çıkanlar|en çok okunanlar)\s*<", re.I)


def _cut_side_boxes(scan_html: str) -> str:
    """Haber paragrafından sonraki ilk yan kutudan itibarı atılır (CNN Türk: "Balayınızı Kıbrıs'ın En Lüks Otellerinde
    Geçirin!" reklamı açıklamaya girmişti, 23.12.2026). Kutudan önce gerçek paragraf yoksa sayfaya dokunulmaz."""
    for m in _SIDE_BOX_RE.finditer(scan_html.replace("I", "ı").replace("İ", "i")):
        before = scan_html[:m.start() + 1]
        if any(len(clean_html(p)) >= 45 for p in re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", before, flags=re.I | re.S)):
            return before
    return scan_html


def enrich_summary_from_url(link: str, current_summary: str, min_target: int = 900, title: str = "") -> str:
    """Haber sayfasındaki tam metin; baştaki menü/başlık/editör satırı ve sondaki site artıkları temizlenmiş."""
    return aciklama_denetcisi.clean_text(strip_site_header(_fetch_article_summary(link, current_summary, min_target), title))


def _fetch_article_summary(link: str, current_summary: str, min_target: int = 900) -> str:
    """Caption için detaylı metin ve görsel için temiz cümleler sağlamak üzere haber sayfasından tam paragrafları çeker."""
    clean = (current_summary or "").strip()
    has_complete = bool(re.search(r"[^.][.!?](\s|$)", clean)) and not clean.endswith(("...", "…"))
    if has_complete and len(clean) >= 550:
        return clean
    if not link:
        return clean
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
        }
        r = requests.get(link, timeout=8, headers=headers)
        if r.status_code == 200:
            page_html = aciklama_denetcisi.strip_embeds(r.text)  # gömülü tweet haber paragrafı sanılmasın
            art_match = re.search(r"<article[^>]*>(.*?)</article>", page_html, flags=re.IGNORECASE | re.DOTALL)
            scan_html = art_match.group(1) if art_match else page_html
            # Sayfa içi JavaScript/CSS özet sanılmasın
            scan_html = re.sub(r"<(script|style|noscript)\b[^>]*>.*?</\1\s*>", " ", scan_html, flags=re.IGNORECASE | re.DOTALL)
            scan_html = _cut_side_boxes(scan_html)
            # "<p[^>]*>" svg içindeki <path> etiketini de paragraf sanıp yan menüyü haber metnine katıyordu (CNN Türk, 23.12.2026)
            paras = re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", scan_html, flags=re.IGNORECASE | re.DOTALL)
            collected = []
            for raw_p in paras:
                txt = strip_agency_boilerplate(strip_ui_junk(clean_html(raw_p)))
                if len(txt) >= 45 and not any(x in txt.lower() for x in ("abone ol", "çerez", "cookie", "reklam", "gizlilik", "tüm hakları", "ilginizi çekebilir", "içerikten görseller")):
                    collected.append(txt)
                    if len(" ".join(collected)) >= min_target * 2:
                        break
            # Aynı satır iki kez geçiyorsa (görsel yazısı + başlık) haber değil, tanıtım kutusudur
            collected = [p for p in collected if len(p) > 120 or collected.count(p) == 1]
            collected = _drop_unrelated_paragraphs(collected, f"{_page_title(r.text)} {clean}")
            while len(collected) > 1 and len(" ".join(collected[:-1])) >= min_target:
                collected.pop()
            if collected:
                return " ".join(collected)
            # <p> bulunamazsa meta description / og:description dene
            for pat in (
                r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\'](.*?)["\']',
                r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
            ):
                m = re.search(pat, r.text, flags=re.IGNORECASE | re.DOTALL)
                if m:
                    meta_txt = strip_ui_junk(clean_html(m.group(1)))
                    if len(meta_txt) >= 45:
                        return meta_txt
    except Exception:
        pass
    return clean



_DIRECT_CARD_CACHE: dict[str, str] = {}

def _capitalize_sentence(s: str) -> str:
    """Kaynakta küçük harfle başlayan cümle ("siyah-beyazlılar, ..."); "iPhone", "e-Devlet" gibi yazımlara dokunulmaz."""
    first = s.split()[0] if s.split() else ""
    if not first[:1].islower() or first != first.lower():
        return s
    return {"i": "İ", "ı": "I"}.get(s[0], s[0].upper()) + s[1:]


def _strip_all_boilerplate(text: str) -> str:
    t = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(text or "")))
    t = CAPTION_BOILERPLATE_RE.sub("", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def build_direct_card_summary(
    title: str,
    summary: str,
    max_chars: int = 210,
    wrap_width: int = 42,
    max_lines: int = 5,
) -> str:
    """Kart üzerinde okuyucuyu açıklamaya göndermeden skoru, ismi ve net sebebi gösterir."""
    cleaned = _strip_all_boilerplate(summary)
    if not cleaned:
        return ""
    cache_key = f"{(title or '')[:100]}||{cleaned[:240]}||{max_chars}"
    cached = _DIRECT_CARD_CACHE.get(cache_key)
    if cached is not None:
        return cached

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            prompt = (
                "Türkçe haber/spor kartı için okuyucunun AÇIKLAMAYI AÇMADAN olayı tam anlayacağı net bir özet yaz. "
                f"En fazla {max_chars} karakter, 1-2 kısa cümle olsun. Kurallar: "
                "1) Maç haberi ise skoru (metindeki gollerden net hesaplanabiliyorsa ör. 'Lecce 1-5 Inter') ve öne çıkan golcü/dakikayı DOĞRUDAN İLK KELİMELERDE yaz. "
                "2) Açıklama/eleştiri/transfer/gündem haberi ise 'Fenerbahçeli yıldız', 'ünlü isim', 'konuk takım', 'sert eleştiri' gibi gizleyici ifadeler KULLANMA; "
                "metindeki gerçek İSMİ ve NEDEN öyle dendiğini açık yaz (ör. 'Guendouzi ağır oynuyor, top ayağına geldiğinde hiçbir şey yapmıyor dedi'). "
                "3) Rakam, oran, fiyat, tarih veya karar varsa doğrudan öne al. "
                "4) 'detaylar belli oldu', 'kazanan taraf konuk takım oldu', 'böylesini görmedim diyerek' gibi boş girişler YAZMA. "
                "5) Metinde olmayan skor, isim veya bilgi UYDURMA. 'Sonraki haber' gibi site metinlerini yok say. "
                "Sadece final kart metnini döndür, tırnak veya başlık ekleme.\n\n"
                f"Başlık: {(title or '')[:180]}\n"
                f"Metin: {cleaned[:1100]}"
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 120},
            }
            resp, _gm = generate_content(payload, timeout=8)
            if resp is not None and resp.status_code == 200:
                data = resp.json()
                cands = data.get("candidates") or []
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    ai_txt = "".join(p.get("text", "") for p in parts).strip().strip('"').strip("'")
                    ai_txt = _strip_all_boilerplate(ai_txt)
                    # 28.12.2026: kartta uydurma "107-126" skoru çıktı (gerçek 102-119); kaynakta olmayan sayı reddedilir
                    invented = isimsiz._nh._numbers(ai_txt) - isimsiz._nh._numbers(f"{title} {cleaned}")
                    if 18 <= len(ai_txt) <= max_chars + 45 and not invented:
                        fitted = fit_clean_summary(ai_txt, max_chars=max_chars + 35, wrap_width=wrap_width, max_lines=max_lines)
                        if fitted:
                            _DIRECT_CARD_CACHE[cache_key] = fitted
                            return fitted
        except Exception:
            pass

    fallback = fit_clean_summary(cleaned, max_chars=max_chars, wrap_width=wrap_width, max_lines=max_lines)
    _DIRECT_CARD_CACHE[cache_key] = fallback
    return fallback


def fit_clean_summary(text: str, max_chars: int = 240, wrap_width: int = 42, max_lines: int = 5) -> str:
    """Özeti asla kelime/cümle ortasında '...' ile kesmez; her zaman tam cümle ile bitirir."""
    if not text:
        return ""
    cleaned = re.sub(r"\s+", " ", CAPTION_BOILERPLATE_RE.sub("", strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(text))))).strip()
    if cleaned.endswith(("...", "…")):
        m = re.match(r"^(.*(?<!\d)[.!?])\s+[^.!?]+(?:\.{3}|…)$", cleaned)
        if m:
            cleaned = m.group(1).strip()

    if has_mojibake(cleaned):
        return ""
    raw_sentences = split_turkish_sentences(cleaned)
    complete_sentences = [
        s for s in raw_sentences
        if len(s) >= 20 and s.rstrip('"”')[-1:] in (".", "!", "?") and not s.rstrip('"”').endswith(("...", "…"))
    ]
    # Cümle sırası değişmez, ilk cümle atılmaz: sonrakiler ona dayanır (30.12.2026: "siyah-beyazlılar, bu bölgeye..."
    # diye başlayan açıklama; "rakamlı cümle öne" kuralı haberin öznesini siliyordu)
    complete_sentences = [_capitalize_sentence(s) for s in complete_sentences]

    selected = []
    for s in complete_sentences:
        candidate = " ".join(selected + [s])
        lines = textwrap.wrap(candidate, width=wrap_width)
        if len(candidate) <= max_chars and len(lines) <= max_lines:
            selected.append(s)
        elif not selected and len(lines) <= max(max_lines + 3, 6) and len(candidate) <= max_chars + 140:
            selected.append(s)
            break
        elif len(re.findall('["“”]', s)) >= 2:
            continue  # sığmayan uzun alıntı atlanır, sonraki cümleler denenir
        else:
            break

    if selected:
        return " ".join(selected)
    return ""
    cleaned = re.sub(r"\s+", " ", strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(text)))).strip()
    if cleaned.endswith(("...", "…")):
        m = re.match(r"^(.*(?<!\d)[.!?])\s+[^.!?]+(?:\.{3}|…)$", cleaned)
        if m:
            cleaned = m.group(1).strip()

    raw_sentences = split_turkish_sentences(cleaned)
    complete_sentences = [
        s for s in raw_sentences
        if len(s) >= 20 and s.rstrip('"”')[-1:] in (".", "!", "?") and not s.rstrip('"”').endswith(("...", "…"))
    ]

    selected = []
    for s in complete_sentences:
        candidate = " ".join(selected + [s])
        lines = textwrap.wrap(candidate, width=wrap_width)
        if len(candidate) <= max_chars and len(lines) <= max_lines:
            selected.append(s)
        elif not selected and len(lines) <= max(max_lines + 3, 6) and len(candidate) <= max_chars + 140:
            selected.append(s)
            break
        elif len(re.findall('["“”]', s)) >= 2:
            continue  # sığmayan uzun alıntı atlanır, sonraki cümleler denenir
        else:
            break

    if selected:
        return " ".join(selected)
    return ""

def load_posted() -> dict:
    if POSTED_FILE.exists():
        try:
            data = json.loads(POSTED_FILE.read_text(encoding="utf-8"))
            data.setdefault("urls", [])
            data.setdefault("today_items", [])
            data.setdefault("daily_counts", {})
            data.setdefault("last_post_iso", "")
            data.setdefault("last_breaking_iso", "")
            data.setdefault("last_source", "")
            data.setdefault("last_category", "")
            data.setdefault("special_days", {})
            data.setdefault("used_legends", [])
            data.setdefault("recent_topics", [])
            data.setdefault("posted_scores", [])
            data.setdefault("posted_matchdays", [])
            data.setdefault("prev_standings", {})
            for key, field in (("today_items", "title"), ("weekly_pool", "t")):  # haber olmayanlar özetlere girmesin
                if key in data:
                    data[key] = [x for x in data[key]
                                 if not isimsiz.is_not_news(x.get(field), x.get("sum") or x.get("s"))]
            return data
        except Exception:
            pass
    return {
        "urls": [],
        "today_items": [],
        "daily_counts": {},
        "last_post_iso": "",
        "last_breaking_iso": "",
        "last_source": "",
        "last_category": "",
        "special_days": {},
        "used_legends": [],
        "recent_topics": [],
        "posted_scores": [],
        "posted_matchdays": [],
        "prev_standings": {},
    }


def save_posted(data: dict):
    try:
        import video_reels as _vr
        _vr.flush_pending_licenses(data)  # Unsplash vb. yedek fotoğrafların lisans kaydı
    except Exception as _le:
        print(f"Lisans kaydı atlandı: {_le}")
    insights_weekly.stamp_items(data, datetime.now(TR_TZ))  # today_items gün damgası (yayın kanalı özeti için)
    iddia_karnesi.harvest(data, datetime.now(TR_TZ))  # today_items kırpılmadan önce
    transfer_panosu.harvest(data, datetime.now(TR_TZ))
    data["urls"] = data["urls"][-500:]
    data["today_items"] = data["today_items"][-30:]  # 20 kayıt 19 saate yetiyordu, aynı haber ertesi sabah yeniden çıktı (2.01.2027)
    try:
        import weekly_quiz
        weekly_quiz.harvest(data)
    except Exception as _wq:
        print(f"Haftalık havuz atlandı: {_wq}")
    dates = sorted(data.get("daily_counts", {}).keys())[-14:]
    data["daily_counts"] = {d: data["daily_counts"][d] for d in dates}
    s_days = sorted(data.get("special_days", {}).keys())[-14:]
    data["special_days"] = {d: data["special_days"][d] for d in s_days}
    cutoff_ts = time.time() - 86400
    data["recent_topics"] = [t for t in data.get("recent_topics", []) if t.get("ts", 0) >= cutoff_ts][-60:]
    data["posted_scores"] = data.get("posted_scores", [])[-120:]
    data["score_retries"] = dict(list((data.get("score_retries") or {}).items())[-40:])
    data["posted_matchdays"] = data.get("posted_matchdays", [])[-120:]
    account_guard.flush_api_calls(data)
    silinen_esitle.add_pairs(data)
    POSTED_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _quiz_score(data: dict, home: str, away: str, ev: dict, league: str) -> None:
    """Haftalık test havuzuna maç sonucu ekler (hata verirse yayın akışını etkilemez)."""
    try:
        import weekly_quiz
        weekly_quiz.record_score(data, home, away, ev["home_score"], ev["away_score"], league)
    except Exception as exc:
        print(f"Haftalık test skor kaydı atlandı: {exc}")


def check_safety_limits(data: dict, mode: str, now_tr: datetime) -> bool:
    today_key = now_tr.strftime("%Y-%m-%d")
    counts = data["daily_counts"].get(today_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})

    if mode == "breaking":
        if counts.get("breaking", 0) >= MAX_DAILY_BREAKING:
            print(f"Son Dakika limiti doldu ({counts['breaking']}/{MAX_DAILY_BREAKING}). Atlanıyor.")
            return False
        last_b = data.get("last_breaking_iso", "")
        if last_b:
            try:
                diff_min = (now_tr - datetime.fromisoformat(last_b)).total_seconds() / 60.0
                if diff_min < MIN_MINUTES_BETWEEN_BREAKING:
                    print(f"Son Dakika beklemesi: {diff_min:.0f} dk geçti (min {MIN_MINUTES_BETWEEN_BREAKING} dk). Atlanıyor.")
                    return False
            except Exception:
                pass
        return True

    if mode == "story" and counts.get("stories", 0) >= MAX_DAILY_STORIES:
        print(f"Güvenlik limiti: Bugün zaten {counts['stories']} story paylaşıldı. Atlanıyor.")
        return False

    if mode == "post" and counts.get("posts", 0) >= MAX_DAILY_POSTS:
        print(f"Güvenlik limiti: Bugün zaten {counts['posts']} gönderi paylaşıldı. Atlanıyor.")
        return False

    if mode == "reel" and counts.get("reels", 0) >= MAX_DAILY_REELS:
        print(f"Güvenlik limiti: Bugün zaten {counts['reels']} reels paylaşıldı. Atlanıyor.")
        return False

    return True


def extract_keywords(title: str) -> set:
    words = re.findall(r"[a-zçğıöşü0-9]{4,}", title.lower())
    return {w for w in words if w not in TURKISH_STOPWORDS}


CATEGORY_PRIORITY_BONUS = {
    "RESMİ TRANSFER": 30,
    "SÜPER LİG": 24,
    "TÜRKİYE KUPASI": 24,
    "1. LİG": 14,
    "AVRUPA": 22,
    "MİLLİ TAKIM": 20,
    "BASKETBOL": 16,
    "TRANSFER": 15,
    "VOLEYBOL": 12,
    "FORMULA 1": 10,
    "FUTBOL": 8,
    "NBA": 14,
    "KADIN VOLEYBOLU": 12,
    "KADIN BASKETBOLU": 10,
    "KADIN FUTBOLU": 10,
}

HIGH_INTEREST_KEYWORDS = [
    "galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor", "derbi",
    "şampiyonlar ligi", "avrupa ligi", "konferans ligi", "milli takım",
    "arda güler", "kenan yıldız", "hakan çalhanoğlu", "orkun kökçü",
    "ferdi kadıoğlu", "osimhen", "icardi", "mourinho", "okan buruk",
    "alperen şengün", "filenin sultanları", "kap", "resmi açıklama",
    "tff", "uefa", "pfdk", "ceza", "sakatlık", "şampiyon", "euroleague", "nba",
    "maç sonucu", "puan durumu", "dedi", "açıkladı",
]

# Facebook ölçümü (1.01.2027, 72 video): dört büyük + transfer ortanca ~530 izlenme, diğerleri ~260
_BIG_NAME_RE = re.compile(r"galatasaray|fenerbahçe|beşiktaş|trabzonspor|arda güler|kenan yıldız|osimhen|icardi|asensio")
_HOT_NEWS_RE = re.compile(r"transfer|teklif|bonservis|kiralı|kiralama|imza|sözleşme|kadrosuna|talip|sakat|ameliyat")

LOW_INTEREST_KEYWORDS = [
    "ziyaret etti", "kabul etti", "bir araya geldi", "plaket",
    "tebrik etti", "mesaj yayımladı", "başsağlığı", "açılışını yaptı",
]


def score_article(article: dict, now_ts: float) -> int:
    score = CATEGORY_PRIORITY_BONUS.get(article.get("category", ""), 0)
    text = f"{article['title']} {article['summary']}".lower()

    rank = article.get("rank", 5)
    score += max(0, 35 - rank * 6)

    pub_ts = article.get("pub_ts", 0)
    if pub_ts:
        age_hours = max(0.0, (now_ts - pub_ts) / 3600.0)
        if age_hours <= 1.0:
            score += 35
        elif age_hours <= 3.0:
            score += 24
        elif age_hours <= 6.0:
            score += 14
        elif age_hours <= 12.0:
            score += 6

    hits = sum(1 for kw in HIGH_INTEREST_KEYWORDS if kw in text)
    score += min(45, hits * 16)

    if re.search(r"\d+", article["title"]):
        score += 10

    if len(article.get("summary", "")) >= 80:
        score += 10

    if article.get("corroborations", 1) >= 2:
        score += 25

    # Basketbol/voleybol Reels'i 3 haftada hiç 400 izlenmeyi geçmedi (1.01.2027): futbol varken geriye düşer
    if re.search(r"basketbol|voleybol|\bnba\b|euroleague", text):
        score -= 20

    low_hits = sum(1 for kw in LOW_INTEREST_KEYWORDS if kw in text)
    score -= low_hits * 28

    # Büyük kulüp/isim transfer ve sakatlık haberi öne, sponsorluk anlaşması geriye
    title = article["title"].lower()
    if "sponsor" in title:
        score -= 30
    elif _BIG_NAME_RE.search(title) and _HOT_NEWS_RE.search(title):
        score += 25

    return score


def fetch_candidate_news(posted_urls: set):
    # feedparser'ın kendi zaman aşımı yok: yanıt vermeyen tek bir site turu dakikalarca kilitlemesin
    socket.setdefaulttimeout(20)
    raw_items = []
    now_ts = time.time()

    for src in RSS_SOURCES:
        try:
            feed = feedparser.parse(src["url"])
            stamps = [e.get("published_parsed") or e.get("updated_parsed") for e in feed.entries]
            stamps = [time.mktime(p) if p else 0.0 for p in stamps]
            fixed = acil_tarama.fix_clock(stamps, now_ts)
            if fixed != stamps:
                print(f"[RSS SAATİ] {src['source']}: akış saati 3 saat ileri, düzeltildi.")
            # Son dakikada tarayıcı 15 başlık okur; bot daha azını okursa bulunan haber adaylarda yoktur
            for idx, entry in enumerate(feed.entries[:15 if FORCE_MODE == "breaking" else 12]):
                link = (entry.get("link") or "").strip()
                title = clean_title(clean_html(entry.get("title", "")))
                summary = clean_html(entry.get("summary") or entry.get("description") or "")
                if not link or not title or link in posted_urls:
                    continue
                lower_text = f"{title} {summary}".lower()

                # Spor dışı konuları, niş branşları, takvim duyurularını ve tıklama tuzağını kesin reddet
                if _has_blocklist_hit(lower_text, NON_SPORTS_BLOCKLIST):
                    continue
                if any(kw in lower_text for kw in NICHE_SPORTS_BLOCKLIST):
                    continue
                if has_keyword(lower_text, SKIP_KEYWORDS):
                    continue
                if len(title) < 20:
                    continue

                is_global = src.get("lang") == "en" or src.get("tier") == 3
                if not is_global:
                    if QUESTION_CLICKBAIT_RE.search(title):
                        continue
                    # Ana akım spor filtresi (Süper Lig / Avrupa / Türk yıldızlar / EuroLeague / NBA / Voleybol / F1)
                    if not any(kw in lower_text for kw in MAINSTREAM_SPORTS_KEYWORDS):
                        continue

                pub_ts = fixed[idx]
                if not pub_ts:
                    continue
                age_hours = (now_ts - pub_ts) / 3600.0
                if age_hours > MAX_ARTICLE_AGE_HOURS or age_hours < -0.5:
                    continue

                source_breaking = "son dakika" in _tr_lower(title)
                title = clean_seo_title(title)
                if not title:
                    continue
                category = classify_sport_category(title, summary)
                if is_completed_transfer(title, summary):
                    iddia_karnesi.see(title, summary, src["source"])
                transfer_panosu.see(title, summary, src["source"], pub_ts, link, src.get("tier", 2))
                if isimsiz.is_not_news(title, summary, link):
                    continue  # başka yayının seçkisi, yıl dökümü, köşe
                raw_items.append({
                    "source": src["source"],
                    "tier": src.get("tier", 2),
                    "lang": src.get("lang", "tr"),
                    "category": category,
                    "title": title,
                    "source_breaking": source_breaking,
                    "summary": summary,
                    "link": link,
                    "image_url": extract_rss_image_url(entry),
                    "rank": idx,
                    "pub_ts": pub_ts,
                    "age_minutes": max(0.0, (now_ts - pub_ts) / 60.0),
                    "kw": extract_keywords(title),
                })
        except Exception as exc:
            print(f"RSS hatası ({src['source']}): {exc}")

    for item in raw_items:
        other_sources = set()
        trusted_sources = set()
        if item.get("tier") == 1:
            trusted_sources.add(item["source"])
        for other in raw_items:
            if other["source"] != item["source"] and len(item["kw"] & other["kw"]) >= 2:
                other_sources.add(other["source"])
                if other.get("tier") in (1, 3):
                    trusted_sources.add(other["source"])
        item["corroborations"] = 1 + len(other_sources)
        item["trusted_corroborations"] = len(trusted_sources)
        tier_bonus = 25 if item.get("tier") == 1 else 0
        item["score"] = score_article(item, now_ts) + tier_bonus

    # 3. kademe (İngilizce global) haberler sadece doğrulama havuzunda kullanılır; yayına sadece Türkçe 1./2. kademe çıkar
    publishable = [it for it in raw_items if it.get("tier", 2) in (1, 2) and it.get("lang", "tr") == "tr"]
    publishable.sort(key=lambda x: (x.get("tier", 2) != 1, -x["score"]))
    return publishable


# Spor bağlamında da geçebilen "yumuşak" kelimeler: başlıkta açık spor bağlamı (kulüp, TFF, milli takım...)
# varsa haberi elemez. Örn. TFF olağanüstü genel kurul seçimi, kulüp başkanlık seçimi.
SOFT_NON_SPORTS_WORDS = {
    "seçim", "oy oranı", "meclis", "tbmm", "diplomasi", "büyükelçi", "dışişleri",
    "cumhurbaşkanlığı", "para transferi", "veri transferi", "gözaltı", "tutuklandı", "enflasyon",
}


NICHE_ADMIN_WORDS = {"taslak faaliyet", "faaliyet takvimi", "genel kurul", "çalıştay", "sempozyum", "panel düzenlendi"}


def _blocklist_hit_word(text_l: str, words: list) -> str:
    """Eşleşen yasaklı kelimeyi döner (yoksa ""). Kelime başından eşleşir: "seçim" "seçimi"ni yakalar
    ama başka bir kelimenin ortasındaki harf dizisini yakalamaz."""
    for kw in words:
        if len(kw) <= 4 and " " not in kw:
            pat = r"(?<![a-zçğıöşü])" + re.escape(kw) + r"(?![a-zçğıöşü])"
        else:
            pat = r"(?<![a-zçğıöşü])" + re.escape(kw)
        if re.search(pat, text_l):
            return kw
    return ""


def _has_blocklist_hit(text_l: str, words: list) -> bool:
    return bool(_blocklist_hit_word(text_l, words))


def _sports_text(text: str) -> str:
    """Küçük harf + şapkalı harfleri sadeleştirir ("Millî" → "milli") ki anahtar kelimeler eşleşsin."""
    return text.lower().replace("î", "i").replace("â", "a").replace("û", "u").replace("’", "'")

def verify_sports_relevance(article: dict) -> bool:
    """Paylaşımdan hemen önce haberin tam metniyle spor sayfasına uygunluğunu doğrular."""
    title_l = _sports_text(article["title"])
    full_l = _sports_text(f"{article['title']} {article.get('summary', '')}")
    # Akış özeti kısaysa branş anlaşılamaz ("FUTBOL" varsayılanı basketbol haberini son denetime takıyordu): tam metinle yeniden bak
    # Başlığında yalnız kulüp adı olan basketbol haberi de SÜPER LİG sanılıyordu (1.01.2027, TBF cezası)
    if article.get("category") in ("FUTBOL", "SÜPER LİG"):
        article["category"] = classify_sport_category(article["title"], article.get("summary", ""))
    hit = _blocklist_hit_word(full_l, NON_SPORTS_BLOCKLIST)
    # Açık spor bağlamı: başlıkta bir ana akım spor anahtarı ya da metnin tamamında en az iki farklı anahtar
    sports_ctx = any(kw in title_l for kw in MAINSTREAM_SPORTS_KEYWORDS) or \
        sum(1 for kw in MAINSTREAM_SPORTS_KEYWORDS if kw in full_l) >= 2
    if hit and hit in SOFT_NON_SPORTS_WORDS and sports_ctx:
        hit = ""
    if hit:
        at = full_l.find(hit)
        print(f"Doğrulama reddi [Spor Dışı: '{hit}']: {article['title']} | ...{full_l[max(0, at - 120):at + 120]}...")
        return False
    niche = _blocklist_hit_word(full_l, NICHE_SPORTS_BLOCKLIST)
    # "genel kurul" gibi idari kelimeler başlıkta TFF/kulüp geçiyorsa elemez (TFF Başkanı açıklaması vb.);
    # gerçek niş branşlar (güreş, golf...) her durumda elenir.
    if niche in NICHE_ADMIN_WORDS and any(kw in title_l for kw in MAINSTREAM_SPORTS_KEYWORDS):
        niche = ""
    if niche:
        print(f"Doğrulama reddi [Niş Branş: '{niche}']: {article['title']}")
        return False
    # Yalnız BAŞLIK: haber metninde geçen "ilk 11'de başladı", "öne sürüldü" gibi sıradan ifadeler büyük haberi eliyordu
    if isimsiz.is_sponsored(article.get("title", ""), article.get("summary", "")) or isimsiz.is_digest(article.get("title", "")):
        print(f"Doğrulama reddi [Sponsorlu/Bülten]: {article['title']}")
        return False
    if has_keyword(title_l, SKIP_KEYWORDS) or QUESTION_CLICKBAIT_RE.search(article["title"]):
        print(f"Doğrulama reddi [Tıklama Tuzağı / Soru Başlık]: {article['title']}")
        return False
    if article.get("tier", 2) == 3 or article.get("lang", "tr") != "tr":
        print(f"Doğrulama reddi [Global Doğrulama Kaynağı]: {article['title']}")
        return False
    if article.get("tier", 2) == 2:
        if article.get("corroborations", 1) < 2 and not article.get("desk_major_event"):
            print(f"Doğrulama reddi [2. Kademe Tek Kaynak]: {article['title']}")
            return False
        if any(kw in full_l for kw in TRANSFER_RUMOR_KEYWORDS) and article.get("trusted_corroborations", 0) < 1:
            print(f"Doğrulama reddi [2. Kademe Doğrulanmamış Transfer/İddia]: {article['title']}")
            return False
    title_hits = sum(1 for kw in MAINSTREAM_SPORTS_KEYWORDS if kw in title_l)
    full_hits = sum(1 for kw in MAINSTREAM_SPORTS_KEYWORDS if kw in full_l)
    if not fit_clean_summary(article.get("summary", ""), max_chars=280, wrap_width=42, max_lines=6):
        print(f"Doğrulama reddi [Açıklama Eksik/Yarım]: {article['title']}")
        return False
    if title_hits >= 1 or full_hits >= 2:
        return True
    # Başlığında yalnız kişi adı olan kısa haber ("Barış Göktürk istifa etti", Fenerbahçe başkan vekili): akışların hepsi spor
    # akışıdır, metinde bir spor anahtarı ve ikinci kaynak yeterli
    if full_hits >= 1 and article.get("corroborations", 1) >= 2:
        return True
    print(f"Doğrulama reddi [Yetersiz Spor Bağlamı]: {article['title']}")
    return False


def record_recent_topic(data: dict, title: str):
    kws = sorted(extract_keywords(title))
    data.setdefault("recent_topics", []).append({"ts": time.time(), "kw": kws, "title": title})



def _extract_scores_for_dedupe(text: str) -> set[str]:
    return {re.sub(r"\s+", "", m) for m in re.findall(r"\b\d{1,3}\s*[-:]\s*\d{1,3}\b", text or "")}


def _is_duplicate_event_24h(title: str, summary: str, today_items: list | None) -> bool:
    """Farklı başlıkla gelse bile aynı skor+takım veya aynı olay özetini 24 saat içinde yakalar."""
    combined = f"{title or ''} {summary or ''}".strip()
    cand_scores = _extract_scores_for_dedupe(combined)
    cand_kws = extract_keywords(combined)
    recent_texts = []
    for it in (today_items or []):
        if not isinstance(it, dict):
            continue
        p_title = str(it.get("title_orig") or it.get("title", ""))   # tekrar kontrolü orijinal başlıkla
        p_sum = str(it.get("summary", ""))
        p_combined = f"{p_title} {p_sum}".strip()
        recent_texts.append(p_combined)
        if cand_scores:
            prev_scores = _extract_scores_for_dedupe(p_combined)
            if cand_scores & prev_scores:
                prev_kws = extract_keywords(p_combined)
                if len(cand_kws & prev_kws) >= 1:
                    return True
    if is_same_topic_within_24h(combined, recent_texts)[0]:
        return True
    # Paylaşılanların özeti "sum" alanında; başlıkları farklı aynı olay özetle birlikte yakalanır.
    old = ayni_olay.find_shared(title, summary, today_items)
    if old:
        print(f"[AYNI OLAY] Zaten paylaşıldı, atlandı: {(title or '')[:80]}  ==  {old[:80]}")
    return bool(old)


def _spor_secim_onerilen(remaining: list, today_items: list | None) -> list | None:
    """Branş/Türk sporcu payı (spor_secim): kota devredeyse uygun adayları öne alır; hata verirse normal seçim."""
    try:
        import spor_secim
        from insights_weekly import day_key as _day_key
        now_tr = datetime.now(TR_TZ)
        got = spor_secim.preferred(remaining, today_items or [], _day_key(now_tr), now_tr.hour)
        if got:
            print(f"[SPOR DENGESİ] Kota için {len(got)} uygun aday öne alındı.")
        return got
    except Exception as exc:
        print(f"[SPOR DENGESİ] Atlandı: {exc}")
        return None


def pick_verified_article(candidates: list, last_source: str, last_category: str, today_items: list | None = None, recent_topics: list | None = None) -> dict | None:
    cutoff_ts = time.time() - 86400
    posted_kws = [extract_keywords(it.get("title", "")) for it in (today_items or [])]
    for rt in (recent_topics or []):
        if rt.get("ts", 0) >= cutoff_ts and rt.get("kw"):
            posted_kws.append(set(rt["kw"]))
    recent_titles_24h = [str(it.get("title", "")) for it in (today_items or []) if isinstance(it, dict)]
    remaining = [
        c for c in candidates
        if not any(len(c.get("kw", set()) & pk) >= 2 for pk in posted_kws if pk)
        and not _is_duplicate_event_24h(c.get("title", ""), c.get("summary", ""), today_items)
    ]
    while remaining:
        chosen = pick_next_article(_spor_secim_onerilen(remaining, today_items) or remaining, last_source, last_category)
        remaining.remove(chosen)
        chosen["summary"] = enrich_summary_from_url(chosen["link"], chosen["summary"], title=chosen.get("title", ""))
        if _is_duplicate_event_24h(chosen.get("title", ""), chosen.get("summary", ""), today_items):
            print(f"[DEDUPE-24H] Aynı olay/skor atlandı: {chosen.get('title','')[:70]}")
            continue
        # [BOARD_UPGRADES_CHECK]
        if "_OPS_HEALTH" in globals() and _OPS_HEALTH is not None and _OPS_HEALTH.is_source_muted(chosen.get("source", "")):
            print(f"[BARIS-MUTE] Kaynak geçici susturulmuş: {chosen.get('source','')}")
            continue
        if "check_page_boundary" in globals():
            _b_ok, _b_msg = check_page_boundary("sport", chosen.get("title", ""), chosen.get("summary", ""))
            if not _b_ok:
                print(f"[KAAN-BOUNDARY] {_b_msg} -> {chosen.get('title','')[:60]}")
                continue
        if "verify_score_diff_consistency" in globals():
            _sc_ok, _sc_msg = verify_score_diff_consistency(chosen.get("title", ""), chosen.get("summary", ""))
            if not _sc_ok:
                print(f"[KEREM-CONSISTENCY] {_sc_msg} -> {chosen.get('title','')[:60]}")
                continue
        if "normalize_turkish_entities" in globals():
            chosen["title"] = normalize_turkish_entities(chosen.get("title", ""))
            chosen["summary"] = normalize_turkish_entities(chosen.get("summary", ""))
        if "declutter_clickbait_title" in globals():
            chosen["title"] = declutter_clickbait_title(chosen.get("title", ""))
        if verify_sports_relevance(chosen):
            chosen["category"] = classify_sport_category(chosen["title"], chosen["summary"])
            if detect_official_transfer(chosen):
                chosen["category"] = "RESMİ TRANSFER"
            return chosen
    return None


def pick_next_article(candidates: list, last_source: str, last_category: str) -> dict:
    diff_both = [c for c in candidates if c["source"] != last_source and c["category"] != last_category]
    if diff_both:
        chosen = diff_both[0]
    else:
        diff_src = [c for c in candidates if c["source"] != last_source]
        chosen = diff_src[0] if diff_src else candidates[0]
    print(
        f"Seçilen spor haberi [Puan: {chosen.get('score', 0)}, Doğrulama: {chosen.get('corroborations', 1)} kaynak] "
        f"({chosen['source']} - {chosen['category']}): {chosen['title']}"
    )
    return chosen


def pick_breaking_article(candidates: list, max_age_minutes: int | None = None, major_only: bool = False) -> tuple[dict | None, bool]:
    """Son dakikalarda çıkan kritik spor haberlerini tarar. Afet Masası (category_desks): Türkiye'de >=5.0 /
    dünyada >=6.5 taze deprem tek kaynakla bile ÇOK BÜYÜK sayılır. major_only: normal son dakika dalı atlanır."""
    limit = BREAKING_MAX_AGE_MINUTES if max_age_minutes is None else max_age_minutes
    fresh = [c for c in candidates if c.get("age_minutes", 999) <= limit]
    fresh.sort(key=lambda c: c.get("age_minutes", 999))
    found = acil_tarama.pick_found(fresh, limit)
    if found:
        found["summary"] = enrich_summary_from_url(found.get("link", ""), found.get("summary", ""), title=found.get("title", ""))
        return found, True
    for c in fresh:
        if c.get("tier", 2) not in (1, 2) or c.get("lang", "tr") != "tr":
            continue
        title = c.get("title", "")
        if not QUESTION_CLICKBAIT_RE.search(title):
            from category_desks import major_earthquake_reason
            quake = major_earthquake_reason(f"{title} {c.get('summary', '')}", title=title)
            if quake:
                c["desk_major_event"] = quake
                print(f"ÇOK BÜYÜK SON DAKİKA [Afet Masası: {quake}]: {title}")
                return c, True
        text = f"{title} {c.get('summary', '')}".lower()
        if QUESTION_CLICKBAIT_RE.search(title) or has_keyword(text, SKIP_KEYWORDS):
            continue
        # Son dakika niteliği BAŞLIKTAN (ve kaynağın kendi "son dakika" etiketinden) anlaşılır; özet ve
        # yalnızca yüksek puan yetmez. Aksi halde "hazırlıklara başladı" gibi rutin haberler SON DAKİKA oluyordu.
        title_l = _tr_lower(title)
        if any(r in title_l for r in ROUTINE_NEWS_KEYWORDS):
            continue
        has_major_kw = any(kw in title_l for kw in MAJOR_BREAKING_KEYWORDS)
        has_break_kw = c.get("source_breaking", False) or any(kw in title_l for kw in BREAKING_KEYWORDS)
        corr = c.get("corroborations", 1)
        trusted = c.get("trusted_corroborations", 0)

        # SON DAKİKA İÇİN SIKI KURAL: En az 2 farklı kaynak + en az 1 adet 1./3. kademe teyidi zorunlu
        if corr < 2 or trusted < 1:
            continue

        if has_major_kw:
            print(f"DOĞRULANMIŞ BÜYÜK SON DAKİKA ({corr} kaynak, {trusted} üst kademe): {title}")
            c["summary"] = enrich_summary_from_url(c.get("link", ""), c.get("summary", ""), title=c.get("title", ""))
            return c, True

        if not major_only and has_break_kw:
            print(f"DOĞRULANMIŞ SON DAKİKA ({corr} kaynak, {trusted} üst kademe): {title}")
            c["summary"] = enrich_summary_from_url(c.get("link", ""), c.get("summary", ""), title=c.get("title", ""))
            return c, False

    return None, False


# ==========================================================
# CANLI SKOR, MAÇ GÜNÜ VE PUAN DURUMU (ESPN ÜCRETSİZ API)
# ==========================================================
def fetch_espn_scoreboard(sport: str, league: str, dates: str | None = None) -> list:
    url = f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard"
    params = {"dates": dates} if dates else {}
    try:
        r = requests.get(url, params=params, timeout=12)
        if r.status_code != 200:
            return []
        events = r.json().get("events", [])
        parsed = []
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            competitors = comp.get("competitors", [])
            if len(competitors) < 2:
                continue
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            status_type = comp.get("status", {}).get("type", {})
            state = status_type.get("state", "pre")
            dt_str = ev.get("date", "")
            tr_time = ""
            tr_date = ""
            start_ts = 0.0
            if dt_str:
                try:
                    dt_utc = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                    dt_tr = dt_utc.astimezone(TR_TZ)
                    tr_time = dt_tr.strftime("%H:%M")
                    tr_date = dt_tr.strftime("%Y-%m-%d")
                    start_ts = dt_utc.timestamp()
                except Exception:
                    pass
            goals = []
            for d in comp.get("details", []) or []:
                if not d.get("scoringPlay"):
                    continue
                ath = (d.get("athletesInvolved") or [{}])[0] or {}
                goals.append({
                    "team_id": str((d.get("team") or {}).get("id", "")),
                    "player": tr_names.fix_player_name(ath.get("shortName") or ath.get("displayName") or ""),
                    "minute": (d.get("clock") or {}).get("displayValue", ""),
                    "own_goal": bool(d.get("ownGoal")),
                    "penalty": bool(d.get("penaltyKick")),
                })
            for _c in (home, away):
                _t = _c.get("team", {})
                for _n in {_t.get("displayName", ""), _t.get("shortDisplayName", ""),
                           tr_names.pick_team_name(_t) if sport == "soccer" else _t.get("name", "")}:
                    takim_logo.register(_n, _t.get("logo", ""), "futbol" if sport == "soccer" else "nba")
            parsed.append({
                "id": str(ev.get("id", "")),
                "home_id": str(home.get("team", {}).get("id", "")),
                "away_id": str(away.get("team", {}).get("id", "")),
                "home_color": home.get("team", {}).get("color", ""),
                "away_color": away.get("team", {}).get("color", ""),
                "status_detail": status_type.get("shortDetail", "") or status_type.get("detail", ""),
                "home_abbr": home.get("team", {}).get("abbreviation", ""),
                "away_abbr": away.get("team", {}).get("abbreviation", ""),
                "home_full": tr_names.fix_team_name(home.get("team", {}).get("displayName", "")),
                "away_full": tr_names.fix_team_name(away.get("team", {}).get("displayName", "")),
                "goals": goals,
                "home": (tr_names.pick_team_name(home.get("team", {})) if sport == "soccer" else tr_names.fix_team_name(home.get("team", {}).get("shortDisplayName") or home.get("team", {}).get("displayName", ""))),
                "away": (tr_names.pick_team_name(away.get("team", {})) if sport == "soccer" else tr_names.fix_team_name(away.get("team", {}).get("shortDisplayName") or away.get("team", {}).get("displayName", ""))),
                "home_score": str(home.get("score", "")),
                "away_score": str(away.get("score", "")),
                "state": state,  # pre, in, post
                "tr_time": tr_time,
                "tr_date": tr_date,
                "start_ts": start_ts,
                "venue": comp.get("venue", {}).get("fullName", ""),
                "home_logo": home.get("team", {}).get("logo", ""),
                "away_logo": away.get("team", {}).get("logo", ""),
            })
        return parsed
    except Exception as exc:
        print(f"ESPN skor hatası ({league}): {exc}")
        return []


# Fikstür teşhisi (deneme modu ve Actions logu): kaynak başına ne geldiği. Her turda yeniden dolar.
FIXTURE_DIAG: list = []


def _euroleague_dt(g: dict):
    """EuroLeague maçının başlama anı (TSİ) ya da None. 'utcDate' önce: 'date' saat dilimsiz gelirse (salon yerel
    saati) Actions sunucusunda UTC sanılıp saat ve gün kayıyordu. Dilimsiz yerel saat Orta Avrupa saati (TSİ-2) sayılır."""
    for key, naive_tz in (("utcDate", timezone.utc), ("date", timezone(timedelta(hours=1)))):
        raw = str(g.get(key) or "").strip()
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except Exception:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=naive_tz)
        return dt.astimezone(TR_TZ)
    return None


def fetch_euroleague_games(now_tr: datetime) -> list:
    """EuroLeague v2 API üzerinden son maçları ve bugünkü programı çeker."""
    season_year = now_tr.year if now_tr.month >= 9 else now_tr.year - 1
    url = f"https://api-live.euroleague.net/v2/competitions/E/seasons/E{season_year}/games"
    results = []
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            FIXTURE_DIAG.append(f"EuroLeague API: HTTP {r.status_code} ({url})")
            print(f"EuroLeague API: HTTP {r.status_code}")
            return []
        payload = r.json()
        games = payload.get("data", payload) if isinstance(payload, dict) else payload
        if not isinstance(games, list):
            FIXTURE_DIAG.append(f"EuroLeague API: beklenmeyen yanıt ({type(payload).__name__}: {str(payload)[:160]})")
            return []
        if games:
            g0 = games[0] if isinstance(games[0], dict) else {}
            FIXTURE_DIAG.append(f"EuroLeague API: {len(games)} maç; örnek alanlar date={g0.get('date')!r} "
                                f"utcDate={g0.get('utcDate')!r} played={g0.get('played')!r}")
        for g in games:
            dt = _euroleague_dt(g)
            tr_date = dt.strftime("%Y-%m-%d") if dt else ""
            tr_time = dt.strftime("%H:%M") if dt else ""
            home_obj = g.get("local") or g.get("home") or {}
            away_obj = g.get("road") or g.get("away") or {}
            home_club = home_obj.get("club", {}) if isinstance(home_obj, dict) else {}
            away_club = away_obj.get("club", {}) if isinstance(away_obj, dict) else {}
            home_name = (home_club.get("abbreviatedName") or home_club.get("name") or home_obj.get("name") or "")[:18]
            away_name = (away_club.get("abbreviatedName") or away_club.get("name") or away_obj.get("name") or "")[:18]
            h_score = home_obj.get("score") if isinstance(home_obj, dict) else None
            a_score = away_obj.get("score") if isinstance(away_obj, dict) else None
            played = bool(g.get("played")) or (h_score is not None and a_score is not None and (int(h_score) > 0 or int(a_score) > 0))
            for _nm, _club in ((home_name, home_club), (away_name, away_club)):
                takim_logo.register(_nm, (_club.get("images") or {}).get("crest", ""))
            if home_name and away_name:
                results.append({
                    "home_crest": (home_club.get("images") or {}).get("crest", ""),
                    "away_crest": (away_club.get("images") or {}).get("crest", ""),
                    "home": home_name,
                    "away": away_name,
                    "home_score": str(h_score) if h_score is not None else "",
                    "away_score": str(a_score) if a_score is not None else "",
                    "played": played,
                    "tr_date": tr_date,
                    "tr_time": tr_time,
                })
    except Exception as exc:
        FIXTURE_DIAG.append(f"EuroLeague API hatası: {str(exc)[:160]}")
        print(f"EuroLeague API uyarısı: {exc}")
    return results


def fetch_superlig_standings(limit: int | None = 6) -> list:
    url = "https://site.api.espn.com/apis/v2/sports/soccer/tur.1/standings"
    try:
        r = requests.get(url, timeout=12)
        if r.status_code != 200:
            return []
        children = r.json().get("children", [])
        if not children:
            return []
        entries = children[0].get("standings", {}).get("entries", [])

        def _rank(ent):
            for s in ent.get("stats", []):
                if s.get("name") == "rank":
                    try:
                        return int(float(s.get("value", 999)))
                    except (TypeError, ValueError):
                        return 999
            return 999

        entries = sorted(entries, key=_rank)
        rows = []
        for idx, ent in enumerate(entries if limit is None else entries[:limit], start=1):
            team_name = tr_names.pick_team_name(ent.get("team", {}))
            _lg = (ent.get("team", {}).get("logos") or [{}])[0].get("href", "")
            for _n in (team_name[:18], normalize_tr_sports_name(team_name[:18])):
                takim_logo.register(_n, _lg)
            stats = {s.get("name"): s.get("displayValue", "0") for s in ent.get("stats", [])}
            rows.append({
                "pos": str(idx),
                "team": team_name[:18],
                "p": stats.get("gamesPlayed", "0"),
                "w": stats.get("wins", "0"),
                "d": stats.get("ties", "0"),
                "l": stats.get("losses", "0"),
                "gd": stats.get("pointDifferential", "0"),
                "pts": stats.get("points", "0"),
            })
        return rows
    except Exception as exc:
        print(f"Süper Lig puan durumu hatası: {exc}")
        return []


def _render_editorial_backdrop(W: int, H: int, accent: tuple) -> Image.Image:
    """Modern yayın grafiği arka planı: dikey koyu degrade + yumuşak köşe ışık parlaması."""
    from PIL import ImageFilter
    base = Image.new("RGB", (W, H), (7, 11, 22))
    grad = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / max(H - 1, 1)
        r = int(6 + (16 - 6) * (1 - abs(t - 0.35)))
        g = int(10 + (24 - 10) * (1 - abs(t - 0.35)))
        b = int(20 + (44 - 20) * (1 - abs(t - 0.35)))
        grad.putpixel((0, y), (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))
    base = grad.resize((W, H), Image.Resampling.BILINEAR).convert("RGBA")

    # Yumuşak köşe spot ışıkları
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([(W - 560, -260), (W + 260, 560)], fill=(*accent, 58))
    gd.ellipse([(-320, H - 520), (420, H + 260)], fill=(30, 64, 175, 42))
    glow = glow.filter(ImageFilter.GaussianBlur(110))
    base = Image.alpha_composite(base, glow)

    # İnce diyagonal doku çizgileri (çok hafif, göz yormaz)
    tex = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tex)
    for off in range(-H, W + H, 120):
        td.line([(off, 0), (off - H // 2, H)], fill=(255, 255, 255, 7), width=1)
    base = Image.alpha_composite(base, tex)
    return base



LEAGUE_TV_CHANNELS_TR = {
    "süper lig": "beIN Sports",
    "pl": "beIN Sports",
    "premier lig": "beIN Sports",
    "ligue 1": "beIN Sports",
    "1. lig": "beIN Sports",
    "la liga": "S Sport",
    "bundesliga": "S Sport",
    "serie a": "S Sport",
    "şamp. ligi": "TRT / tabii",
    "avrupa ligi": "TRT / tabii",
    "konf. ligi": "TRT / tabii",
    "euroleague": "S Sport",
    "nba": "S Sport",
    # 2026-27 yayıncıları (22.12.2026'da kontrol edildi: CNBC-e ve Ensonhaber yayın rehberleri, A Spor duyurusu)
    "türkiye kupası": "A Spor / ATV",
    "tff süper kupa": "A Spor / ATV",
    "fa cup": "TRT / tabii",
}


def split_league_label(league_label: str) -> tuple[str, str]:
    """'Süper Lig • beIN Sports 1' -> ('Süper Lig', 'beIN Sports 1'); kanal eki yoksa ('Süper Lig', '')."""
    base, _sep, ch = (league_label or "").partition("•")
    return base.strip(), ch.strip()


def get_league_tv_channel(league_label: str) -> str:
    base, exact = split_league_label(league_label)
    return exact or LEAGUE_TV_CHANNELS_TR.get(base.lower(), "")


# beIN yayın akışı (kullanıcı isteği 22.12.2026): fikstürde "beIN Sports" yerine maçın tam kanalı (beIN Sports 1/2/3/4).
# Kaynak: beinsports.com.tr/yayin-akisi/<kanal>/<gün> sayfasının __NEXT_DATA__ JSON'u. Akış tekrar yayınları da içerir;
# yalnız iki takım da eşleşir VE yayın saati başlama saatine ±10 dk ise canlı yayın sayılır. Bulunamazsa numara
# tahmin edilmez, genel "beIN Sports" kalır.
BEIN_GUIDE_CHANNELS = (("beinsports", "beIN Sports 1"), ("beinsports-2", "beIN Sports 2"),
                       ("beinsports-3", "beIN Sports 3"), ("beinsports-4", "beIN Sports 4"))
_BEIN_DAY_TAGS = ("pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar")
_BEIN_GUIDE_CACHE: dict = {}
_TEAM_ALIASES = {"man utd": "manchester united", "man united": "manchester united", "man city": "manchester city",
                 "nott'm forest": "nottingham forest", "c. palace": "crystal palace", "wolves": "wolverhampton"}


def fetch_bein_guide(now_tr: datetime) -> list:
    """Bugünün beIN 1-4 yayın akışı: [(kanal adı, 'HH:MM', 'Ev - Deplasman')]. Hata olursa eksik/boş liste."""
    day_iso = now_tr.strftime("%Y-%m-%d")
    if day_iso in _BEIN_GUIDE_CACHE:
        return _BEIN_GUIDE_CACHE[day_iso]
    out = []
    tag = _BEIN_DAY_TAGS[now_tr.weekday()]
    for slug, ch_name in BEIN_GUIDE_CHANNELS:
      for attempt in range(3):  # site ara sıra boş sayfa döndürüyor: yeniden dene
        try:
            r = requests.get(f"https://www.beinsports.com.tr/yayin-akisi/{slug}/{tag}", timeout=15, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"})
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text if r.status_code == 200 else "", re.S)
            if not m:
                raise ValueError(f"HTTP {r.status_code}, veri yok")
            pdata = (json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("data") or {})
            if str(pdata.get("event_date", ""))[:10] != day_iso:
                raise ValueError(f"akış tarihi {pdata.get('event_date')} != {day_iso}")
            for g in pdata.get("listTvGuides") or []:
                name = str(g.get("name", ""))
                if " - " in name and g.get("event_time"):
                    out.append((ch_name, str(g["event_time"])[:5], name))
            break
        except Exception as exc:
            print(f"beIN yayın akışı alınamadı ({ch_name}, deneme {attempt + 1}/3): {exc}")
            time.sleep(2 + 2 * attempt)
    _BEIN_GUIDE_CACHE[day_iso] = out
    return out


def _team_tokens(name: str) -> set:
    n = _tr_lower(name or "").replace("’", "'")
    n = _TEAM_ALIASES.get(n.strip(), n)
    n = n.translate(str.maketrans("çğıöşüâî", "cgiosuai"))
    return {t for t in re.split(r"[^a-z0-9']+", n) if len(t) >= 3 and t not in ("spor", "fk", "sk", "fc", "kulubu", "as")}


def _same_team(a: str, b: str) -> bool:
    ta, tb = _team_tokens(a), _team_tokens(b)
    return bool(ta & tb) or any(x.startswith(y) or y.startswith(x) for x in ta for y in tb if min(len(x), len(y)) >= 5)


def find_bein_channel(home: str, away: str, kickoff: str, guide: list) -> str:
    """Maçın canlı yayınlandığı beIN kanalı ('beIN Sports 2') ya da ''."""
    try:
        k_min = int(kickoff[:2]) * 60 + int(kickoff[3:5])
    except Exception:
        return ""
    for ch_name, tm, name in guide:
        g_home, _s, g_away = name.partition(" - ")
        try:
            diff = abs(int(tm[:2]) * 60 + int(tm[3:5]) - k_min)
        except Exception:
            continue
        if diff <= 10 and _same_team(home, g_home) and _same_team(away, g_away):
            return ch_name
    return ""


_GUIDE_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
             "Accept-Language": "tr-TR,tr;q=0.9"}
_GUIDE_CACHE: dict = {}
_TR_MONTHS_SHORT = ("oca", "şub", "mar", "nis", "may", "haz", "tem", "ağu", "eyl", "eki", "kas", "ara")
_TR_MONTHS_LONG = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")


def _guide_page(url: str) -> str:
    """Yayın akışı sayfası (bir kez yeniden dener); alınamazsa boş metin."""
    for attempt in range(2):
        try:
            r = requests.get(url, timeout=15, headers=_GUIDE_UA)
            if r.status_code == 200 and len(r.text) > 2000:
                return r.text
            raise ValueError(f"HTTP {r.status_code}")
        except Exception as exc:
            print(f"Yayın akışı alınamadı ({url.split('/')[2]}, deneme {attempt + 1}/2): {str(exc)[:100]}")
            time.sleep(2)
    return ""


def _page_text(page: str) -> str:
    """HTML -> '|' ile ayrılmış düz metin."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "|", t))
    return re.sub(r"\s*\|[\s|]*", "|", t)


def fetch_trt_guide(now_tr: datetime) -> list:
    """TRT Spor ve TRT Spor Yıldız'ın bugünkü CANLI yayınları (trthaber.com yayın akışı):
    [(kanal, 'HH:MM', başlık, None)]. Başlıkta lig ve takımlar büyük harfle: '... INTER - LAZIO (Canlı)'."""
    key = ("trt", now_tr.strftime("%Y-%m-%d"))
    if key in _GUIDE_CACHE:
        return _GUIDE_CACHE[key]
    out = []
    want_date = f"{now_tr.day} {_TR_MONTHS_LONG[now_tr.month - 1]} {now_tr.year}"
    for slug, ch in (("trt-spor", "TRT Spor"), ("trt-spor-2", "TRT Spor Yıldız")):
        txt = _page_text(_guide_page(f"https://www.trthaber.com/yayin-akisi/{slug}/{now_tr.strftime('%d-%m-%Y')}"))
        if want_date not in _tr_lower(txt):  # yanlış günün akışını kullanma
            continue
        for m in re.finditer(r"\|(\d{2}:\d{2})\|([^|]+?\(Canlı\))", txt):
            out.append((ch, m.group(1), m.group(2).strip(), None))
    _GUIDE_CACHE[key] = out
    return out


# Hürriyet TV rehberi: ATV. Ziraat Türkiye Kupası ve TFF Süper Kupa A Spor ile ATV'ye bölünüyor; A Spor'un kendi akışı
# GitHub sunucularına 403 veriyor, Hürriyet'te de A Spor yok. ATV akışı alındıysa ve maç orada yoksa maç A Spor'dadır.
HURRIYET_GUIDES = (("83/4/atv", "ATV"),)


def fetch_hurriyet_guide(now_tr: datetime) -> list:
    """ATV'nin bugünkü yayınları (hurriyet.com.tr TV rehberi): [(kanal, 'HH:MM', başlık, None)]."""
    day_iso = now_tr.strftime("%Y-%m-%d")
    key = ("hurriyet", day_iso)
    if key in _GUIDE_CACHE:
        return _GUIDE_CACHE[key]
    out = []
    for path, ch in HURRIYET_GUIDES:
        page = _guide_page(f"https://www.hurriyet.com.tr/tv-rehberi/yayin-akisi/{path}/")
        for item in page.split("<li ")[1:]:
            d = re.search(r'data-filter-date="(\d{4}-\d{2}-\d{2})"', item)
            tm = re.search(r'flow-card_time">\s*(\d{1,2}:\d{2})', item)
            ti = re.search(r'flow-card_title">(.*?)</h3>', item, re.S)
            if d and tm and ti and d.group(1) == day_iso:
                out.append((ch, tm.group(1).zfill(5), html.unescape(re.sub(r"<[^>]+>", "", ti.group(1))).strip(), None))
    _GUIDE_CACHE[key] = out
    return out


# Live Soccer TV kanal sayfaları: S Sport ve S Sport 2'nin maç listesi (yalnız futbol). Saatler ziyaretçinin saat
# dilimine göre yazıldığı için kullanılmaz; eşleşme takım adı ve tarihle (±1 gün).
LSTV_GUIDES = (("s-sport-turkey", "S Sport"), ("s-sport-2-turkey", "S Sport 2"))


def fetch_lstv_guide(now_tr: datetime) -> list:
    """S Sport / S Sport 2'de yayınlanan maçlar: [(kanal, None, 'Ev ... Dep', 'YYYY-MM-DD')]."""
    key = ("lstv", now_tr.strftime("%Y-%m-%d"))
    if key in _GUIDE_CACHE:
        return _GUIDE_CACHE[key]
    out = []
    mon_rx = "|".join(m.capitalize() for m in _TR_MONTHS_SHORT)
    for slug, ch in LSTV_GUIDES:
        txt = _page_text(_guide_page(f"https://www.livesoccertv.com/channels/{slug}/"))
        a, b = txt.find("TV Listesi|"), txt.find("*Live Soccer TV")
        seg = txt[a:b] if a >= 0 and b > a else ""
        for m in re.finditer(rf"\|({mon_rx})\s+(\d{{1,2}})\|-->\|(.*?)(?=\|(?:{mon_rx})\s+\d{{1,2}}\|-->|$)", seg):
            mon = [x.capitalize() for x in _TR_MONTHS_SHORT].index(m.group(1)) + 1
            year = now_tr.year + (1 if mon < now_tr.month - 6 else -1 if mon > now_tr.month + 6 else 0)
            try:
                d = datetime(year, mon, int(m.group(2))).strftime("%Y-%m-%d")
            except ValueError:
                continue
            out.append((ch, None, m.group(3), d))
    _GUIDE_CACHE[key] = out
    return out


def _title_has_team(title_tokens: set, team: str) -> bool:
    tt = _team_tokens(team)
    return bool(tt & title_tokens) or any(x.startswith(y) or y.startswith(x)
                                         for x in tt for y in title_tokens if min(len(x), len(y)) >= 5)


def find_guide_channel(home: str, away: str, kickoff: str, day_iso: str, guide: list, channels=None) -> str:
    """Yayın akışında maçı bulur: saat 10 dk içinde (ya da saatsiz kayıtta tarih ±1 gün) ve iki takım da başlıkta.
    channels verilirse yalnız adı onlardan biriyle başlayan kanallar. Dönen: kanal adı ya da ''."""
    try:
        k_min = int(kickoff[:2]) * 60 + int(kickoff[3:5])
        day = datetime.strptime(day_iso, "%Y-%m-%d")
    except Exception:
        return ""
    for ch, tm, title, date in guide:
        if channels and not ch.startswith(tuple(channels)):
            continue
        if tm:
            try:
                if abs(int(tm[:2]) * 60 + int(tm[3:5]) - k_min) > 10:
                    continue
            except Exception:
                continue
        elif not date or abs((datetime.strptime(date, "%Y-%m-%d") - day).days) > 1:
            continue
        toks = _team_tokens(title)
        if _title_has_team(toks, home) and _title_has_team(toks, away):
            return ch
    return ""


# Lig yayıncısı -> tam kanalı arayacağımız kanal aileleri (kullanıcı isteği 22.12.2026: kanal tam adıyla yazılsın)
_GUIDE_FAMILIES = {"beIN Sports": ("beIN",), "TRT / tabii": ("TRT",), "A Spor / ATV": ("A Spor", "ATV"), "S Sport": ("S Sport",),
                   "": ("beIN", "TRT", "A Spor", "ATV")}


def add_exact_channels(rows: list, now_tr: datetime) -> list:
    """'20:00 | A-B (Süper Lig)' satırlarına maçın tam yayın kanalını ekler: '(Süper Lig • beIN Sports 1)'.
    Kaynaklar: beIN 1-4 kendi akışı, TRT Spor/Yıldız (trthaber), A Spor/ATV (Hürriyet TV rehberi), S Sport/S Sport 2
    (Live Soccer TV, yalnız futbol). Akışlar yalnız gerektiğinde çekilir; eşleşme yoksa satır olduğu gibi kalır."""
    rx = re.compile(r"^(\d{1,2}:\d{2})\s*\|\s*(.+?)-(.+?)\s*\(([^()•]+)\)\s*$")
    parsed = [(r, rx.match(str(r))) for r in rows or []]
    needs = {get_league_tv_channel(m.group(4)) for _r, m in parsed if m and m.group(4).strip() not in ("EuroLeague", "NBA")}
    needs &= set(_GUIDE_FAMILIES)
    if not needs:
        return rows
    fams = {f for n in needs for f in _GUIDE_FAMILIES[n]}
    guide = []
    if "beIN" in fams:
        guide += [(c, t, n, None) for c, t, n in fetch_bein_guide(now_tr)]
    if "TRT" in fams:
        guide += fetch_trt_guide(now_tr)
    if fams & {"A Spor", "ATV"}:
        guide += fetch_hurriyet_guide(now_tr)
    if "S Sport" in fams:
        guide += fetch_lstv_guide(now_tr)
    if not guide:
        return rows
    day_iso = now_tr.strftime("%Y-%m-%d")
    out = []
    for r, m in parsed:
        if m:
            fam = _GUIDE_FAMILIES.get(get_league_tv_channel(m.group(4)))
            if fam and m.group(4).strip() not in ("EuroLeague", "NBA"):
                ch = find_guide_channel(m.group(2), m.group(3), m.group(1), day_iso, guide, fam)
                if not ch and fam == ("A Spor", "ATV") and any(g[0] == "ATV" for g in guide):
                    ch = "A Spor"  # ATV'nin bugünkü akışında yok: Kupa maçının diğer yayıncısı
                if ch:
                    r = f"{m.group(1)} | {m.group(2).strip()}-{m.group(3).strip()} ({m.group(4).strip()} • {ch})"
        out.append(r)
    return out

def append_tv_channel_to_row(row: str) -> str:
    m = re.search(r"\(([^)]+)\)", row or "")
    if m and "•" in m.group(1):
        # Tam kanal eki: '(PL • beIN Sports 2)' -> '(PL) • beIN Sports 2' (açıklamada diğer satırlarla aynı biçim)
        base, ch = split_league_label(m.group(1))
        return f"{row[:m.start()]}({base}){row[m.end():]} • {ch}"
    if m:
        ch = get_league_tv_channel(m.group(1))
        if ch and ch.lower() not in row.lower():
            return f"{row} • {ch}"
    return row

_LEAGUE_BADGE_COLORS = {
    "süper lig": (225, 29, 72),
    "pl": (124, 58, 237),
    "premier lig": (124, 58, 237),
    "la liga": (234, 88, 12),
    "bundesliga": (220, 38, 38),
    "serie a": (37, 99, 235),
    "ligue 1": (16, 185, 129),
    "şamp. ligi": (59, 130, 246),
    "avrupa ligi": (245, 158, 11),
    "konf. ligi": (16, 185, 129),
    "euroleague": (249, 115, 22),
    # Kupalar: liginin rengi
    "1. lig": (190, 18, 60),
    "türkiye kupası": (225, 29, 72),
    "tff süper kupa": (225, 29, 72),
    "İspanya Süper Kupası".lower(): (234, 88, 12),
    "İtalya Süper Kupası".lower(): (37, 99, 235),
    "fa cup": (124, 58, 237),
    "efl kupası": (124, 58, 237),
    "kral kupası": (234, 88, 12),
    "almanya kupası": (220, 38, 38),
    "İtalya Kupası".lower(): (37, 99, 235),  # Python: "İ".lower() birleşik nokta üretir
    "fransa kupası": (16, 185, 129),
}


# Maç listelerinde ülke başlıkları (kullanıcı isteği 22.12.2026: Türkiye ayrı, İtalya ayrı). Sıra ekrandaki sıradır.
COUNTRY_LEAGUES = [
    ("Türkiye", ("Süper Lig", "Türkiye Kupası", "TFF Süper Kupa", "1. Lig")),
    ("Avrupa Kupaları", ("Şamp. Ligi", "Avrupa Ligi", "Konf. Ligi")),
    ("İngiltere", ("PL", "FA Cup", "EFL Kupası")),
    ("İspanya", ("La Liga", "Kral Kupası", "İspanya Süper Kupası")),
    ("İtalya", ("Serie A", "İtalya Kupası", "İtalya Süper Kupası")),
    ("Almanya", ("Bundesliga", "Almanya Kupası")),
    ("Fransa", ("Ligue 1", "Fransa Kupası")),
    ("İskoçya", ("İskoçya Ligi",)),
    ("Hollanda", ("Eredivisie",)),
    ("Portekiz", ("Portekiz Ligi",)),
    ("Basketbol EuroLeague", ("EuroLeague",)),
]
OTHER_COUNTRY = "Diğer Maçlar"
COUNTRY_ORDER = [name for name, _lbls in COUNTRY_LEAGUES] + [OTHER_COUNTRY]
_COUNTRY_OF_LEAGUE = {lbl: name for name, lbls in COUNTRY_LEAGUES for lbl in lbls}
_DAY_FULL_NAMES = {"cmt": "CUMARTESİ", "paz": "PAZAR", "pzt": "PAZARTESİ", "sal": "SALI", "çar": "ÇARŞAMBA",
                   "per": "PERŞEMBE", "cum": "CUMA"}


_WEEK_ORDER = ("PAZARTESİ", "SALI", "ÇARŞAMBA", "PERŞEMBE", "CUMA", "CUMARTESİ", "PAZAR")


def league_country(label: str) -> str:
    """Lig/kupa etiketinin ülkesi ('PL • beIN Sports 1' -> 'İngiltere')."""
    return _COUNTRY_OF_LEAGUE.get(split_league_label(label)[0], OTHER_COUNTRY)


def country_title(name: str) -> str:
    """Başlık yazımı: 'İngiltere' -> 'İNGİLTERE'."""
    return name.replace("i", "İ").replace("ı", "I").upper()


def _row_day_name(row: str) -> str:
    m = re.match(r"^(Cmt|Paz|Pzt|Sal|Çar|Per|Cum)\s+", row or "", re.IGNORECASE)
    return _DAY_FULL_NAMES.get(m.group(1).lower(), "") if m else ""


def group_rows_by_country(rows: list) -> list:
    """'[Gün] HH:MM | Ev-Dep (Lig)' satırlarını [(başlık, satırlar)] yapar: gün, ülke (COUNTRY_ORDER), sonra saat sırası."""
    days = sorted({_row_day_name(r) for r in rows}, key=["", *_WEEK_ORDER].index)
    groups = {}
    for r in rows:
        lg = re.search(r"\(([^()]+)\)[^()]*$", r)
        tm = re.search(r"(\d{1,2}):(\d{2})", r)
        key = (days.index(_row_day_name(r)), COUNTRY_ORDER.index(league_country(lg.group(1) if lg else "")))
        groups.setdefault(key, []).append(((int(tm.group(1)), int(tm.group(2))) if tm else (99, 0), r))
    out = []
    for (d, c) in sorted(groups):
        title = country_title(COUNTRY_ORDER[c])
        out.append((f"{days[d]} • {title}" if days[d] else title,
                    [r for _t, r in sorted(groups[(d, c)], key=lambda x: x[0])]))
    return out


def country_caption(rows: list) -> str:
    """Açıklama metni: ülke başlığı ve altında o ülkenin maçları."""
    return "\n\n".join(hdr + "\n" + "\n".join(append_tv_channel_to_row(r) for r in grp)
                       for hdr, grp in group_rows_by_country(rows))


def _single_match_stats_card(tm: str, home: str, away: str, lg: str, date_str: str, out_path: Path, is_story: bool) -> bool:
    """Tek maçlık listede ESPN verisi varsa istatistikli Maç Günü kartı (puan grafiği, form, karşılaştırma)."""
    base, _ch = split_league_label(lg)
    code = next((c for c, label, _t in FIXTURE_COMPETITIONS if label == base), "")
    day = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", date_str or "")
    if not code or not day:
        return False
    try:
        ev = next((e for e in fetch_espn_scoreboard("soccer", code, day.group(3) + day.group(2) + day.group(1))
                   if e["tr_time"] == tm and _same_team(_card_team(e["home"]), home) and _same_team(_card_team(e["away"]), away)), None)
        if not ev:
            return False
        return match_day_card.build_card(
            ev, home, away, FIXTURE_TITLES.get(base, base), ev.get("venue", ""), date_str,
            match_day_card.fetch_stats(ev, code), out_path, home_logo=_cached_team_logo(ev.get("home_logo", "")),
            away_logo=_cached_team_logo(ev.get("away_logo", "")), logo_fn=_cached_team_logo,
            tv=get_league_tv_channel(lg), is_story=is_story)
    except Exception as exc:
        print(f"Tek maç istatistik kartı çizilemedi, büyük maç görünümüne dönülüyor: {exc}")
        return False


def build_table_card_image(
    badge: str,
    title: str,
    subtitle: str,
    rows: list[str],
    footer_note: str,
    date_str: str,
    out_path: Path,
    is_story: bool = False,
    accent=ACCENT_EMERALD,
    by_country: bool = False,
):
    """by_country: maç satırları ülke başlıkları altında, başlık içinde saate göre dizilir (kullanıcı isteği 22.12.2026)."""
    W, H = (1080, 1920) if is_story else (1080, 1350)
    canvas = _render_editorial_backdrop(W, H, accent)
    draw = ImageDraw.Draw(canvas)

    # Üst ince marka şeridi
    draw.rectangle([(0, 0), (W, 10)], fill=(*accent, 255))

    font_brand = load_font(28, bold=True)
    font_meta = load_font(25, bold=False)
    font_title = load_font(56 if is_story else 50, bold=True)
    font_sub = load_font(29, bold=True)
    font_day = load_font(24, bold=True)
    font_time = load_font(25, bold=True)
    font_row = load_font(31, bold=True)
    font_lg = load_font(21, bold=True)
    font_mono = load_font(26, bold=True)
    font_credit = load_font(26, bold=True)
    font_tag = load_font(22, bold=True)

    # Dinamik genişlikli üst rozet (asla kesilmez)
    top_y = 128 if is_story else 76
    bbox = draw.textbbox((0, 0), badge, font=font_brand)
    badge_tw = bbox[2] - bbox[0]
    badge_x2 = min(W - 300, max(340, 76 + badge_tw + 62))
    draw.rounded_rectangle([(76, top_y), (badge_x2, top_y + 58)], radius=29, fill=(*accent, 255))
    draw.text(((76 + badge_x2) // 2, top_y + 29), badge, font=font_brand, fill=text_on(accent), anchor="mm")
    draw.text((badge_x2 + 24, top_y + 29), date_str, font=font_meta, fill=(186, 200, 220), anchor="lm")

    # Güçlü başlık & alt başlık
    y = top_y + 110
    title_f = font_title
    for _tsz in (54 if is_story else 50, 48, 44, 40, 36):
        _cf = load_font(_tsz, bold=True)
        if (draw.textbbox((0, 0), title, font=_cf)[2]) <= (W - 152):
            title_f = _cf
            break
    draw.text((76, y), title, font=title_f, fill=TEXT_WHITE)
    y += 74 if is_story else 66
    draw.text((76, y), subtitle, font=font_sub, fill=(*readable_on_dark(accent), 255))
    y += 48
    draw.rectangle([(76, y), (200, y + 5)], fill=(*accent, 255))
    draw.rectangle([(200, y + 2), (W - 76, y + 3)], fill=(255, 255, 255, 28))
    y += 42 if is_story else 30

    rows, _qa_row_fixes = sort_and_validate_schedule_rows(rows)
    if _qa_row_fixes:
        print(f"QA Asistanı ({badge}): {', '.join(_qa_row_fixes)}")

    display_rows = rows[:8]
    # Satırların üstündeki başlıklar: ülke (by_country) ya da gün (Cmt / Paz); boşsa başlık çizilmez
    if by_country:
        sections = group_rows_by_country(display_rows)
        display_rows = [r for _hdr, grp in sections for r in grp]
        row_headers = [hdr for hdr, grp in sections for _r in grp]
    else:
        row_headers = [_row_day_name(r) for r in display_rows]
        if len({x for x in row_headers if x}) < 2:
            row_headers = [""] * len(display_rows)

    # Tek maç: satır yerine bütün sayfayı dolduran görünüm (furkan 1.01.2027)
    hero_boxes = []
    one = _LIST_ROW_RE.match(display_rows[0]) if len(display_rows) == 1 else None
    if one:
        home_n, away_n = takim_logo.split_match(one.group(2))
        if home_n and away_n:
            day_name = _row_day_name(display_rows[0])
            full = re.search(r"\(([^()]*)\)\s*$", display_rows[0])
            lg = full.group(1) if full else ""
            if not day_name and _single_match_stats_card(one.group(1), home_n, away_n, lg, date_str, out_path, is_story):
                return
            base = split_league_label(lg)[0]
            hero_boxes = tek_mac.draw(canvas, y, 1650 if is_story else 1190, home_n, away_n, one.group(1),
                                      f"{day_name} • Türkiye saati" if day_name else "Türkiye saati",
                                      chips=(FIXTURE_TITLES.get(base, base.upper()), get_league_tv_channel(lg)))
            draw = ImageDraw.Draw(canvas)
            display_rows, row_headers = [], []

    avail_h = (1650 if is_story else 1170) - y
    hdr_count = len({x for x in row_headers if x})
    hdr_h = 44 if is_story else 36
    hdr_pad = 10
    gap = 16 if is_story else 12
    if hdr_count > 4 and not is_story:
        hdr_h, hdr_pad, gap = 32, 5, 8
    total_overhead = hdr_count * hdr_h + max(hdr_count - 1, 0) * hdr_pad + max(len(display_rows) - 1, 0) * gap
    card_h = max(54 if by_country else 72,
                 min(114 if is_story else 88, (avail_h - total_overhead) // max(len(display_rows), 1)))

    last_hdr = ""
    row_boxes = hero_boxes
    for idx, row_text in enumerate(display_rows):
        lbl = row_headers[idx]
        if lbl and lbl != last_hdr:
            if last_hdr:
                y += hdr_pad
            draw.text((84, y + hdr_h // 2 - 2), lbl, font=font_day, fill=(*readable_on_dark(accent), 235), anchor="lm")
            lbl_w = draw.textbbox((0, 0), lbl, font=font_day)[2]
            draw.line([(98 + lbl_w, y + hdr_h // 2 - 2), (W - 76, y + hdr_h // 2 - 2)], fill=(255, 255, 255, 26), width=1)
            row_boxes.append((76, y, W - 75, y + hdr_h))
            y += hdr_h
            last_hdr = lbl

        # Glassmorphic koyu satır kartı + ince kenarlık
        row_boxes.append((76, y, W - 75, y + card_h + 1))
        fill_col = (18, 28, 48, 215) if idx % 2 == 0 else (14, 22, 39, 200)
        draw.rounded_rectangle([(76, y), (W - 76, y + card_h)], radius=18, fill=fill_col, outline=(255, 255, 255, 26), width=1)

        # Yapılandırılmış maç satırı ayrıştırması: [Gün] HH:MM | Ev-Dep (Lig)
        m_sched = re.match(
            r"^(?:(Cmt|Paz|Pzt|Sal|Çar|Per|Cum)\s+)?(\d{1,2}:\d{2})\s*\|\s*(.+?)(?:\s*\(([^)]+)\))?\s*$",
            row_text,
            re.IGNORECASE,
        )
        if m_sched:
            _, tm_str, match_str, lg_str = m_sched.groups()
            lg_str = (lg_str or "").strip()
            home_n, away_n = takim_logo.split_match(match_str)
            match_str = f"{home_n}  –  {away_n}" if home_n and away_n else match_str.strip()
            lg_color = _LEAGUE_BADGE_COLORS.get(split_league_label(lg_str)[0].lower(), accent)

            # Sol renkli vurgu + saat kapsülü
            draw.rounded_rectangle([(76, y + 18), (85, y + card_h - 18)], radius=4, fill=(*lg_color, 255))
            tx1, tx2 = 104, 224
            draw.rounded_rectangle([(tx1, y + card_h // 2 - 22), (tx2, y + card_h // 2 + 22)], radius=12, fill=(*accent, 34), outline=(*accent, 110), width=1)
            draw.text(((tx1 + tx2) // 2, y + card_h // 2), tm_str, font=font_time, fill=(241, 245, 249), anchor="mm")

            # Sağ lig etiketi kapsülü
            right_limit = W - 98
            if lg_str:
                tv_ch = get_league_tv_channel(lg_str)
                # Yalnız yayın kanalı (kullanıcı isteği 22.12.2026: "yayınlanan kanalı tek başına yaz"); lig rengi kapsülde ve
                # ülke başlığında. Kanalı bilinmeyen ligde lig adı. "A Spor / ATV" gibi iki kanal iki satır.
                lg_only = split_league_label(lg_str)[0]
                pill_lines = [c.strip() for c in tv_ch.split("/") if c.strip()][:2] if tv_ch else [lg_only]
                p_font = load_font(18 if len(pill_lines) == 2 else 21, bold=True)
                lw = int(max(draw.textlength(ln, font=p_font) for ln in pill_lines)) + 26
                ph = 24 if len(pill_lines) == 2 else 19
                lx1, lx2 = right_limit - lw, right_limit
                draw.rounded_rectangle([(lx1, y + card_h // 2 - ph), (lx2, y + card_h // 2 + ph)], radius=10, fill=(*lg_color, 44), outline=(*lg_color, 165), width=1)
                for li, ln in enumerate(pill_lines):
                    ly = y + card_h // 2 + (li * 22 - 11 if len(pill_lines) == 2 else 0)
                    draw.text(((lx1 + lx2) // 2, ly), ln, font=p_font, fill=(248, 250, 252), anchor="mm")
                right_limit = lx1 - 18

            # Orta takım adı (otomatik sığdırma)
            ls = min(58, card_h - 20)
            crests = takim_logo.match_crests(home_n, away_n, ls) if home_n and away_n else None
            max_mw = right_limit - (tx2 + 22) - (2 * (ls + 10) if crests else 0)
            row_f = font_row
            for sz in (32, 30, 28, 26, 24, 22, 20, 18):
                cand_f = load_font(sz, bold=True)
                bb = draw.textbbox((0, 0), match_str, font=cand_f)
                if (bb[2] - bb[0]) <= max_mw:
                    row_f = cand_f
                    break
                row_f = cand_f
            if crests and draw.textlength(match_str, font=row_f) > max_mw:
                crests = None  # iki uzun ad + uzun lig etiketi: yazı etikete binmesin
            text_x = tx2 + 22 + (ls + 10 if crests else 0)
            if crests:
                takim_logo.paste(canvas, crests[0], tx2 + 18 + ls / 2, y + card_h // 2, ls)
                takim_logo.paste(canvas, crests[1], text_x + draw.textlength(match_str, font=row_f) + 10 + ls / 2, y + card_h // 2, ls)
                draw = ImageDraw.Draw(canvas)
            draw.text((text_x, y + card_h // 2), match_str, font=row_f, fill=TEXT_WHITE, anchor="lm")
        else:
            # Genel satır (Puan durumu, Tarihte bugün, Skor vb.)
            draw.rounded_rectangle([(76, y + 18), (85, y + card_h - 18)], radius=4, fill=(*accent, 255))
            max_rw = (W - 76) - 134
            row_f = font_row
            for sz in (31, 29, 27, 25, 23):
                cand_f = load_font(sz, bold=True)
                bb = draw.textbbox((0, 0), row_text, font=cand_f)
                if (bb[2] - bb[0]) <= max_rw:
                    row_f = cand_f
                    break
                row_f = cand_f
            draw.text((112, y + card_h // 2), row_text, font=row_f, fill=TEXT_WHITE, anchor="lm")

        y += card_h + gap

    # Şık alt imza (MÖ monogram + marka + slogan)
    footer_y = 1715 if is_story else 1218
    _fl = (footer_note or "").lower()
    if is_story:  # Story'de sayfa adı yazılmaz (Instagram kendi adını gösterir)
        if footer_note and not any(k in _fl for k in ("arşivi", "veri:", "fikstür:", "espn")):
            draw.text((76, footer_y + 49), footer_note, font=font_credit, fill=TEXT_WHITE, anchor="lm")
    else:
        draw.line([(76, footer_y), (W - 76, footer_y)], fill=(255, 255, 255, 36), width=1)
        draw.rounded_rectangle([(76, footer_y + 24), (126, footer_y + 74)], radius=12, fill=(*accent, 255))
        draw.text((101, footer_y + 49), "MÖ", font=font_mono, fill=text_on(accent), anchor="mm")
        footer_line = f"{footer_note}  •  @mansetotesispor" if (footer_note and not any(k in _fl for k in ("arşivi", "veri:", "fikstür:", "espn"))) else "@mansetotesispor"
        draw.text((144, footer_y + 49), footer_line, font=font_credit, fill=TEXT_WHITE, anchor="lm")
        draw.text((W - 76, footer_y + 49), "MANŞET ÖTESİ SPOR", font=font_tag, fill=(148, 163, 184), anchor="rm")

    canvas.convert("RGB").save(out_path, format="JPEG", comment=kart_anim.comment(row_boxes), **kalite.JPEG)



# ---------- Yeni veri kartları (sports_cards.py) ----------
TR_NBA_PLAYERS = (("sengun", "Alperen Şengün"),)
TR_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def fetch_nba_player_line(event_id: str, needle: str) -> dict | None:
    """ESPN maç özetinden oyuncu istatistiği (sayı/ribaund/asist/dakika)."""
    if not event_id:
        return None
    try:
        r = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary",
                         params={"event": event_id}, timeout=12)
        if r.status_code != 200:
            return None
        for team_block in r.json().get("boxscore", {}).get("players", []):
            team_name = team_block.get("team", {}).get("displayName", "")
            team_color = team_block.get("team", {}).get("color", "")
            for st in team_block.get("statistics", []):
                labels = [str(x).upper() for x in st.get("labels", [])]
                for a in st.get("athletes", []):
                    nm = (a.get("athlete", {}) or {}).get("displayName", "")
                    if needle not in _tr_lower(nm).replace("ş", "s").replace("ü", "u"):
                        continue
                    vals = dict(zip(labels, a.get("stats", [])))
                    if not vals or a.get("didNotPlay"):
                        return None
                    return {"team": team_name, "color": team_color, "pts": vals.get("PTS", "0"),
                            "reb": vals.get("REB", "0"), "ast": vals.get("AST", "0"), "min": vals.get("MIN", "")}
    except Exception as exc:
        print(f"NBA oyuncu istatistiği alınamadı: {exc}")
    return None


def _nba_card_games(events: list) -> list:
    out = []
    for ev in events:
        note = "UZATMA" if "OT" in str(ev.get("status_detail", "")).upper() else ""
        out.append({
            "away_abbr": ev.get("away_abbr") or ev.get("away", "")[:3].upper(), "away_name": ev.get("away", ""),
            "away_score": ev.get("away_score", ""), "away_color": ev.get("away_color", ""),
            "home_abbr": ev.get("home_abbr") or ev.get("home", "")[:3].upper(), "home_name": ev.get("home", ""),
            "home_score": ev.get("home_score", ""), "home_color": ev.get("home_color", ""), "note": note,
        })
    return out


def _nba_night_games(events: list) -> tuple[list, dict | None]:
    """NBA gecesinin kart satırları (Türk oyuncunun maçı başta) ve Türk oyuncu vurgusu."""
    highlight = None
    def _has_tr(ev):
        txt = f"{ev.get('home_full', '')} {ev.get('away_full', '')} {ev.get('home', '')} {ev.get('away', '')}".lower()
        return "rockets" in txt or "houston" in txt
    events = sorted(events, key=lambda e: 0 if _has_tr(e) else 1)
    for needle, display in TR_NBA_PLAYERS:
        for ev in events:
            if _has_tr(ev):
                line = fetch_nba_player_line(ev.get("id", ""), needle)
                if line:
                    highlight = {"label": "TÜRK OYUNCU", "name": display, "team": f"{line['team']} • {line['min']} dk" if line.get("min") else line["team"],
                                 "line": f"{line['pts']} SAYI • {line['reb']} RİB • {line['ast']} AST", "color": line.get("color", "")}
                break
    return _nba_card_games(events), highlight


def build_nba_night_slides(events: list, date_str: str, night_label: str, prefix: str = "nba_slide") -> tuple[list, list, dict | None]:
    """NBA gece sonuçları: Türk oyuncu maçı başa, 6'şar maçlık slaytlar (vurgulu ilk slaytta 5).
    Dönüş: (slayt yolları, açıklama satırları, türk oyuncu vurgusu)"""
    import sports_cards
    games, highlight = _nba_night_games(events)
    chunks, first = [], (5 if highlight else 6)
    chunks.append(games[:first])
    rest = games[first:]
    while rest and len(chunks) < 3:
        chunks.append(rest[:6]); rest = rest[6:]
    paths = []
    for i, ch in enumerate(chunks):
        if not ch:
            continue
        p = Path(f"{prefix}_{i}.jpg")
        page = f"{i + 1}/{len(chunks)}" if len(chunks) > 1 else ""
        sports_cards.build_nba_results_card(ch, p, date_str, f"{night_label} • {len(games)} maç",
                                            highlight=highlight if i == 0 else None, page=page,
                                            logo_fn=takim_logo.get_nba)
        paths.append(p)
    lines = [f"{g['away_name']} {g['away_score']}-{g['home_score']} {g['home_name']}" for g in games]
    if highlight:
        lines.insert(0, f"⭐ {highlight['name']}: {highlight['line'].replace('İ', 'i').replace('I', 'ı').lower()}")
    return paths, lines, highlight


def hat_trick_line(goals: list) -> str:
    """Aynı oyuncu 3+ gol attıysa açıklamada öne çıkar (kendi kalesine goller sayılmaz)."""
    counts: dict = {}
    for g in goals or []:
        name = str(g.get("player") or "").strip()
        if name and "k.k" not in str(g.get("tag") or "") and not g.get("own_goal"):
            counts[name] = counts.get(name, 0) + 1
    return "".join(f"⭐ {name} {'hat-trick yaptı' if n == 3 else f'{n} gol attı'}!\n\n" for name, n in counts.items() if n >= 3)


def _espn_goals_for_card(ev: dict) -> list:
    """ESPN scoreboard gollerini kart biçimine çevirir: [{minute, player, side, tag}]."""
    goals = []
    for g in (ev.get("goals") or []):
        if not g.get("player"):
            continue
        goals.append({"minute": g.get("minute", ""), "player": g["player"],
                      "side": "home" if g.get("team_id") == ev.get("home_id") else "away",
                      "tag": " (k.k.)" if g.get("own_goal") else (" (pen.)" if g.get("penalty") else "")})
    return goals


def build_superlig_standings_slide(data: dict, date_str: str, subtitle: str, out_path: Path) -> list:
    """Tam Süper Lig puan durumu kartı; ▲▼ için önceki sıralamayı data['prev_standings']'ten alır ve günceller."""
    import sports_cards
    st = fetch_superlig_standings(limit=None)
    if not st:
        return []
    for r in st:
        r["team"] = normalize_tr_sports_name(r["team"]) if "normalize_tr_sports_name" in globals() else r["team"]
    prev = data.get("prev_standings", {}) or {}
    sports_cards.build_standings_card(st, out_path, date_str, subtitle, prev_positions=prev,
                                      highlight_teams=("galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor"),
                                      logo_fn=takim_logo.get)
    spor_metin.record_standings(data, st)   # "puan durumuna etkisi" satırı için maç öncesi kıyas görüntüsü
    data["prev_standings"] = {r["team"]: int(r["pos"]) for r in st}
    return st


def story_from_post(post_path: Path, story_path: Path, note: str, *, post_live: bool) -> None:
    """Post kartını 1080x1920 Story'ye yerleştirir (ayna Story).
    post_live: gönderi bu turda gerçekten yayınlandı mı? Yalnız o zaman "profildeki son gönderi" yönlendirmesi yazılır
    (22.12.2026: gönderisi olmayan NBA Story'si takipçiyi profilde bulunmayan gönderiye yolluyordu)."""
    W, H = 1080, 1920
    canvas = Image.new("RGB", (W, H), BG_DARK)
    with Image.open(post_path) as im:
        card = im.convert("RGB").resize((1000, 1250), Image.Resampling.LANCZOS)
    canvas.paste(card, (40, 300))
    d = ImageDraw.Draw(canvas)
    f = load_font(40, bold=True)
    d.rounded_rectangle([(40, 150), (W - 40, 250)], radius=24, fill=CARD_DARK)
    d.text((W // 2, 200), note, font=f, fill=TEXT_WHITE, anchor="mm")
    if post_live:
        d.text((W // 2, 1640), "Tamamı profildeki son gönderide", font=load_font(32), fill=TEXT_MUTED, anchor="mm")
    canvas.save(story_path, format="JPEG", **kalite.JPEG)


def _arm_special(data: dict, done_specials: list, key: str) -> None:
    """Özel paylaşım yayına gitmeden hemen önce çağrılır. Yayın adımı Meta rate-limit (403 code 4 / 2207051) ile
    kesilir ve yayının gerçekten çıkıp çıkmadığı doğrulanamazsa (doğrulama GET'i de aynı limite takılabiliyor),
    ig_check_response bu anahtarı 'yapıldı' sayar: Instagram çoğu zaman gönderiyi yine de yayınlıyor ve ikinci
    bir turda tekrar atmak (20.12.2026 çift NBA fikstürü) kaçırılan bir özel paylaşımdan daha kötü.
    Maç sonucu kartı bunun dışındadır (try_instant_big_club_score_card kendi anahtarıyla soğuma sonrası yeniden dener)."""
    _ARMED_SPECIAL.clear()
    _ARMED_SPECIAL.update({"data": data, "done": done_specials, "key": key})


def _mark_armed_special_attempted(step: str) -> None:
    """Rate-limit ile kesilen *_publish adımında doğrulama sonuçsuzsa silahlı özel paylaşımı 'yapıldı' yazar ve kaydeder."""
    if not step.endswith("_publish") or not _ARMED_SPECIAL:
        return
    try:
        key, done = _ARMED_SPECIAL["key"], _ARMED_SPECIAL["done"]
        if key not in done:
            done.append(key)
        save_posted(_ARMED_SPECIAL["data"])
        print(f"::notice::Özel paylaşım '{key}' rate-limit sonrası 'denendi' olarak kaydedildi (çift paylaşımı önler).")
    except Exception as exc:
        print(f"Özel paylaşım işareti yazılamadı: {exc}")


_FIXTURE_ROW_RE = re.compile(r"^\s*(\d{1,2}[:.]\d{2})\s*\|\s*(.+?)\s+-\s+(.+?)\s*\(([^)]+)\)|^\s*(\d{1,2}[:.]\d{2})\s*\|\s*(.+?)-(.+?)\s*\(([^)]+)\)")


def _fixture_rows_to_dicts(rows: list) -> list:
    """"20:00 | Galatasaray-Fenerbahçe (Süper Lig)" satırlarını animasyon girdisine çevirir; okunamayan satır atlanır."""
    out = []
    for r in rows or []:
        m = _FIXTURE_ROW_RE.match(str(r))
        if not m:
            continue
        g = [x for x in m.groups() if x is not None]
        t, home, away, lg = (x.strip() for x in g[:4])
        out.append({"time": t.replace(".", ":"), "home": home, "away": away, "league": split_league_label(lg)[0],
                    "tv": get_league_tv_channel(lg) or "", "group": country_title(league_country(lg))})
    return out


def _special_post_done(data: dict, done_specials: list, key: str, count_key: str, post_ok) -> bool:
    """Post/carousel yayınlandığı AN özel paylaşımı 'yapıldı' işaretler ve posted.json'a yazar. Sonraki Story adımı
    Meta hatasıyla sys.exit etse bile aynı özel paylaşım ertesi turda ikinci kez yayınlanmaz (Maç Günü çift paylaşım
    hatası: Post çıkıp Story rate-limit'e takılınca anahtar yazılmıyor, sonraki tur Post'u tekrar atıyordu)."""
    if not post_ok:
        return False
    if key not in done_specials:
        done_specials.append(key)
    data["daily_counts"][count_key]["posts"] = data["daily_counts"][count_key].get("posts", 0) + 1
    save_posted(data)
    return True


# Günün fikstürü carousel'i: ESPN slug, satır etiketi (kısa, kart rozetinde), slayt başlığı.
# Yedek kaynak (Maçkolik yanıt vermezse ya da yarışma orada yoksa). Slug'lar ESPN'de doğrulandı (21.12.2026);
# Türkiye Kupası ESPN'de yok (tur.cup 400), yalnız Maçkolik'ten gelir.
FIXTURE_COMPETITIONS = [
    ("tur.1", "Süper Lig", "SÜPER LİG"),
    ("tur.2", "1. Lig", "1. LİG"),
    ("eng.1", "PL", "PREMIER LİG"),
    ("eng.fa", "FA Cup", "FA CUP"),
    ("eng.league_cup", "EFL Kupası", "İNGİLTERE LİG KUPASI"),
    ("esp.1", "La Liga", "LA LIGA"),
    ("esp.copa_del_rey", "Kral Kupası", "İSPANYA KRAL KUPASI"),
    ("ger.1", "Bundesliga", "BUNDESLIGA"),
    ("ger.dfb_pokal", "Almanya Kupası", "ALMANYA KUPASI"),
    ("ita.1", "Serie A", "SERIE A"),
    ("ita.coppa_italia", "İtalya Kupası", "İTALYA KUPASI"),
    ("fra.1", "Ligue 1", "LIGUE 1"),
    ("fra.coupe_de_france", "Fransa Kupası", "FRANSA KUPASI"),
    ("uefa.champions", "Şamp. Ligi", "ŞAMPİYONLAR LİGİ"),
    ("uefa.europa", "Avrupa Ligi", "AVRUPA LİGİ"),
    ("uefa.europa.conf", "Konf. Ligi", "KONFERANS LİGİ"),
]
FIXTURE_TITLES = {lbl: title for _s, lbl, title in FIXTURE_COMPETITIONS}
FIXTURE_TITLES.update({"EuroLeague": "EUROLEAGUE", "Türkiye Kupası": "ZİRAAT TÜRKİYE KUPASI", "TFF Süper Kupa": "TFF SÜPER KUPA",
                       "İspanya Süper Kupası": "İSPANYA SÜPER KUPASI", "İtalya Süper Kupası": "İTALYA SÜPER KUPASI"})
# Sıra: Türk futbolu önce, sonra Avrupa kupaları, büyük ligler ve kupaları
_FIXTURE_ORDER = ["Süper Lig", "Türkiye Kupası", "TFF Süper Kupa", "1. Lig", "Şamp. Ligi", "Avrupa Ligi", "Konf. Ligi",
                  "PL", "FA Cup", "EFL Kupası", "La Liga", "Kral Kupası", "İspanya Süper Kupası", "Bundesliga",
                  "Almanya Kupası", "Serie A", "İtalya Kupası", "İtalya Süper Kupası", "Ligue 1", "Fransa Kupası", "EuroLeague"]


def groups_in_order(groups: dict) -> list:
    """Maçı olan lig etiketleri, FIXTURE_COMPETITIONS sırasıyla (Süper Lig önce)."""
    return [lbl for lbl in _FIXTURE_ORDER if groups.get(lbl)] + [lbl for lbl in groups if groups[lbl] and lbl not in _FIXTURE_ORDER]


# Maçkolik canlı sonuç JSON'u (kullanıcı önerisi 21.12.2026): Türkçe takım adları ve ESPN'de olmayan Ziraat Türkiye
# Kupası burada var. Fikstürün ana kaynağı; yanıt vermezse (ara sıra boş/HTML dönüyor) ESPN'e düşülür.
MACKOLIK_LOGO_URL = "https://file.mackolikfeeds.com/teams/{}"
MACKOLIK_LIVESCORES_URL = "https://www.mackolik.com/perform/p0/ajax/components/competition/livescores/json"
# (ülke, Maçkolik yarışma adı) -> fikstür etiketi. Lig adları sponsorla değişebildiği için "Trendyol " öneki atılarak bakılır.
MACKOLIK_COMPETITIONS = {
    ("Türkiye", "Süper Lig"): "Süper Lig",
    ("Türkiye", "1. Lig"): "1. Lig",
    ("Türkiye", "Ziraat Türkiye Kupası"): "Türkiye Kupası",
    ("Türkiye", "Türkiye Kupası"): "Türkiye Kupası",
    ("Türkiye", "Süper Kupa"): "TFF Süper Kupa",
    ("İngiltere", "Premier Lig"): "PL",
    ("İngiltere", "FA Cup"): "FA Cup",
    ("İngiltere", "Lig Kupası"): "EFL Kupası",
    ("İngiltere", "Carabao Kupası"): "EFL Kupası",
    ("İngiltere", "EFL Kupası"): "EFL Kupası",
    ("İspanya", "LaLiga"): "La Liga",
    ("İspanya", "Kral Kupası"): "Kral Kupası",
    ("İspanya", "Süper Kupa"): "İspanya Süper Kupası",
    ("Almanya", "Bundesliga"): "Bundesliga",
    ("Almanya", "Kupa"): "Almanya Kupası",
    ("Almanya", "DFB Kupası"): "Almanya Kupası",
    ("İtalya", "Serie A"): "Serie A",
    ("İtalya", "Kupa"): "İtalya Kupası",
    ("İtalya", "İtalya Kupası"): "İtalya Kupası",
    ("İtalya", "Süper Kupa"): "İtalya Süper Kupası",
    ("Fransa", "Ligue 1"): "Ligue 1",
    ("Fransa", "Kupa"): "Fransa Kupası",
    ("Avrupa", "Şampiyonlar Ligi"): "Şamp. Ligi",
    ("Avrupa", "Avrupa Ligi"): "Avrupa Ligi",
    ("Avrupa", "Konferans Ligi"): "Konf. Ligi",
}


def _mackolik_request(date_iso: str, sport: str = "Soccer"):
    return requests.get(
                MACKOLIK_LIVESCORES_URL, params={"sports[]": sport, "matchDate": date_iso},
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                         "Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
                timeout=15,
            )


def _fold_tr(text: str) -> str:
    """Karşılaştırma için küçük harf, Türkçe harfler sadeleşmiş: 'THY EuroLeague' -> 'thy euroleague'."""
    t = str(text or "").replace("İ", "i").replace("I", "ı").lower()
    return t.translate(str.maketrans("çğıöşüâî", "cgiosuai"))


def _is_euroleague_name(name: str) -> bool:
    """Maçkolik basketbol yarışma adı erkekler EuroLeague'i mi ('Turkish Airlines EuroLeague', 'Euroleague')?
    EuroCup ve kadınlar ligi değil."""
    f = re.sub(r"[^a-z0-9]", "", _fold_tr(name))
    return ("euroleague" in f or "avrupaligi" in f) and not any(x in f for x in ("women", "kadin", "eurocup", "u18", "nextgen"))


def fetch_mackolik_euroleague(date_iso: str, tries: int = 2) -> list | None:
    """Maçkolik basketbol verisinden o günün EuroLeague maçları (Türkçe takım adları, TSİ saat).
    Dönen: [{label='EuroLeague', home, away, tr_time, tr_date, state, substate}] ya da veri alınamazsa None."""
    for attempt in range(tries):
        try:
            r = _mackolik_request(date_iso, "Basketball")
            payload = r.json() if r.status_code == 200 else None
            if not payload or payload.get("status") != "success":
                raise ValueError(f"HTTP {r.status_code}")
            data = payload.get("data") or {}
            comps, names = set(), []
            for c in (data.get("competitions") or {}).values():
                nm = f"{(c.get('country') or {}).get('name', '')} / {c.get('name', '')}"
                names.append(nm)
                if _is_euroleague_name(c.get("name", "")):
                    comps.add(c.get("id"))
            FIXTURE_DIAG.append(f"Maçkolik basketbol {date_iso}: {len(names)} yarışma, EuroLeague eşleşen {len(comps)} "
                                f"({'; '.join(names[:25])})")
            out = []
            for m in (data.get("matches") or {}).values():
                if m.get("competitionId") not in comps or not m.get("mstUtc"):
                    continue
                # Logo burada kaydedilmez: Maçkolik logo adresi GitHub sunucularına 403 veriyor (22.12.2026), ilk kayıt
                # kalıcı olduğu için EuroLeague'in kendi arması (euroleague_day_games) yerine geçemiyordu
                dt_tr = datetime.fromtimestamp(int(m["mstUtc"]) / 1000, tz=timezone.utc).astimezone(TR_TZ)
                out.append({
                    "label": "EuroLeague",
                    "home": str((m.get("homeTeam") or {}).get("name", "")).strip(),
                    "away": str((m.get("awayTeam") or {}).get("name", "")).strip(),
                    "tr_time": dt_tr.strftime("%H:%M"), "tr_date": dt_tr.strftime("%Y-%m-%d"),
                    "state": str(m.get("state", "")), "substate": str(m.get("substate") or ""),
                })
            return [x for x in out if x["home"] and x["away"]]
        except Exception as exc:
            print(f"Maçkolik EuroLeague denemesi {attempt + 1}/{tries} başarısız: {exc}")
            FIXTURE_DIAG.append(f"Maçkolik basketbol {date_iso}: deneme {attempt + 1} başarısız ({str(exc)[:120]})")
            time.sleep(2 + 3 * attempt)
    return None


def fetch_mackolik_fixtures(date_iso: str, tries: int = 3) -> list | None:
    """Maçkolik'ten o günün futbol maçları (yalnız MACKOLIK_COMPETITIONS'takiler).
    Dönen: [{label, home, away, tr_time, tr_date, state}] ya da veri alınamazsa None (çağıran ESPN'e düşer)."""
    for attempt in range(tries):
        try:
            r = requests.get(
                MACKOLIK_LIVESCORES_URL, params={"sports[]": "Soccer", "matchDate": date_iso},
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                         "Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
                timeout=15,
            )
            payload = r.json() if r.status_code == 200 else None
            if not payload or payload.get("status") != "success":
                raise ValueError(f"HTTP {r.status_code}")
            data = payload.get("data") or {}
            comps = {}
            for c in (data.get("competitions") or {}).values():
                name = re.sub(r"^Trendyol\s+", "", str(c.get("name", "")).strip())
                label = MACKOLIK_COMPETITIONS.get(((c.get("country") or {}).get("name", ""), name))
                if label and c.get("sport", "S") == "S":
                    comps[c.get("id")] = label
            out = []
            for m in (data.get("matches") or {}).values():
                for _t in (m.get("homeTeam") or {}, m.get("awayTeam") or {}):  # ESPN'de olmayan alt lig kulüpleri
                    if m.get("competitionId") in comps and _t.get("id"):
                        takim_logo.register(_t.get("name", ""), MACKOLIK_LOGO_URL.format(_t["id"]))
                label = comps.get(m.get("competitionId"))
                if not label or not m.get("mstUtc"):
                    continue
                dt_tr = datetime.fromtimestamp(int(m["mstUtc"]) / 1000, tz=timezone.utc).astimezone(TR_TZ)
                out.append({
                    "label": label,
                    "home": str((m.get("homeTeam") or {}).get("name", "")).strip(),
                    "away": str((m.get("awayTeam") or {}).get("name", "")).strip(),
                    "tr_time": dt_tr.strftime("%H:%M"), "tr_date": dt_tr.strftime("%Y-%m-%d"),
                    "state": str(m.get("state", "")),
                    # Maçkolik ertelenen maçı state="pre", substate="postponed" verir (gözlem 20.12.2026)
                    "substate": str(m.get("substate") or ""),
                    "home_score": str((m.get("score") or {}).get("home", "") or ""),
                    "away_score": str((m.get("score") or {}).get("away", "") or ""),
                    "pen": (m.get("score") or {}).get("pen") or None,
                    "ht": (m.get("score") or {}).get("ht") or None,
                    "agg": (m.get("score") or {}).get("agg") or None,
                })
            return [x for x in out if x["home"] and x["away"]]
        except Exception as exc:
            print(f"Maçkolik fikstür denemesi {attempt + 1}/{tries} başarısız: {exc}")
            time.sleep(2 + 3 * attempt)
    return None


# Oynanmayacak maçlar (Maçkolik substate): fikstürde ve Maç Günü'nde gösterilmez
MACKOLIK_SKIP_SUBSTATES = ("postponed", "cancelled", "canceled", "abandoned")
# ESPN'de olmayan yarışmalar: Maç Günü Story'si ve gün sonu skorları bunları Maçkolik'ten ekler
MACKOLIK_ONLY_LABELS = ("Türkiye Kupası", "TFF Süper Kupa")


def mackolik_upcoming(ev: dict, day_key: str) -> bool:
    """Maçkolik maçı o gün oynanacak/oynanıyor mu (bitmiş, ertelenmiş, iptal değil)."""
    return (ev.get("tr_date") == day_key and ev.get("state") not in ("post", "postponed", "cancelled")
            and ev.get("substate") not in MACKOLIK_SKIP_SUBSTATES)


def mackolik_finished(ev: dict, day_key: str) -> bool:
    """Maçkolik maçı o gün bitmiş ve skoru belli mi."""
    return (ev.get("tr_date") == day_key and ev.get("state") == "post"
            and ev.get("substate") not in MACKOLIK_SKIP_SUBSTATES
            and str(ev.get("home_score", "")).isdigit() and str(ev.get("away_score", "")).isdigit())


def mackolik_pen_note(ev: dict) -> str:
    """Penaltılarla biten maçta 'Penaltılar: 4-3', yoksa boş."""
    pen = ev.get("pen") or {}
    if isinstance(pen, dict) and str(pen.get("home", "")).isdigit() and str(pen.get("away", "")).isdigit():
        return f"Penaltılar: {pen['home']}-{pen['away']}"
    return ""


def _mackolik_pair(v) -> tuple | None:
    """Maçkolik skor alanı ({'home': 1, 'away': 0} ya da '1-0') -> (1, 0); okunamazsa None."""
    if isinstance(v, dict):
        h, a = str(v.get("home", "")), str(v.get("away", ""))
    else:
        mm = re.fullmatch(r"\s*(\d{1,2})\s*[-:]\s*(\d{1,2})\s*", str(v or ""))
        h, a = (mm.group(1), mm.group(2)) if mm else ("", "")
    return (int(h), int(a)) if h.isdigit() and a.isdigit() else None


def mackolik_details(ev: dict) -> list:
    """Kupa maç sonu kartının ayrıntı satırları, yalnız Maçkolik'in verdiği skorlardan: [(etiket, değer)].
    İlk yarı, (iki maçlı turda) toplam skor, penaltılar. Gol dakikası/golcü yok (maç sayfası GitHub'a kapalı).
    Maç sonundan başka satır yoksa boş liste (kart eski sade düzende kalır)."""
    rows = []
    ht = _mackolik_pair(ev.get("ht"))
    if ht:
        rows.append(("İlk yarı", f"{ht[0]}-{ht[1]}"))
    rows.append(("Maç sonu", f"{ev.get('home_score')}-{ev.get('away_score')}"))
    agg = _mackolik_pair(ev.get("agg"))
    if agg:
        rows.append(("Toplam skor", f"{agg[0]}-{agg[1]}"))
    pen = _mackolik_pair(ev.get("pen"))
    if pen:
        rows.append(("Penaltılar", f"{pen[0]}-{pen[1]}"))
    return rows if len(rows) > 1 else []


def mackolik_drawing_caps(ev: dict, lg_base: str) -> list:
    """Kupa maç sonu çizim Reels'inin panel başlıkları (gol verisi yok; yalnız gerçek skorlar).
    Sıra: yarışma, ilk yarı, maç sonu, varsa penaltılar. Panel azsa baştakiler düşer."""
    caps = [lg_base.replace("ZİRAAT ", "")]
    ht = _mackolik_pair(ev.get("ht"))
    if ht:
        caps.append(f"İLK YARI {ht[0]}-{ht[1]}")
    caps.append(f"MAÇ SONU {ev.get('home_score')}-{ev.get('away_score')}")
    pen = _mackolik_pair(ev.get("pen"))
    if pen:
        caps.append(f"PENALTILAR {pen[0]}-{pen[1]}")
    return caps


# beIN SPORTS (Kupa golcüleri ve ilk yarı yedeği; kullanıcı isteği 22.12.2026). Maçkolik maç sayfası GitHub'a 403
# veriyor; beIN'in maç olayları API'si gol dakikası, atan oyuncu, kendi kalesine ve devreyi veriyor.
BEIN_CUP_FIXTURE_URL = "https://beinsports.com.tr/lig/ziraat-turkiye-kupasi/fikstur"
BEIN_MATCH_EVENTS_URL = "https://apigateway.beinsports.com.tr/api/match/{}/events"
_BEIN_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/124.0 Safari/537.36",
                 "Accept": "application/json, text/html", "Origin": "https://beinsports.com.tr",
                 "Referer": "https://beinsports.com.tr/"}
_BEIN_PERIOD_BASE = {"FirstHalf": 45, "SecondHalf": 90, "ExtraFirstHalf": 105, "ExtraSecondHalf": 120}


def bein_cup_fixtures(html: str) -> list:
    """beIN Kupa fikstür sayfasının __NEXT_DATA__ içindeki maçlar (yapı değişse de bulunur: homeTeam/awayTeam/id/
    matchDate taşıyan her sözlük)."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html or "", re.S)
    if not m:
        return []
    out = []

    def walk(o):
        if isinstance(o, dict):
            if {"homeTeam", "awayTeam", "id", "matchDate"} <= set(o):
                out.append(o)
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    try:
        walk(json.loads(m.group(1)))
    except ValueError:
        return []
    return out


def bein_find_match(fixtures: list, ev: dict) -> dict | None:
    """Maçkolik maçının beIN karşılığı: başlama saati 20 dk içinde ve ev ya da deplasman adı aynı (dört büyükler
    iki kaynakta da aynı yazılır; alt lig rakibinin adı farklı olabilir)."""
    hk, ak = tr_names.norm_key(ev.get("home", "")), tr_names.norm_key(ev.get("away", ""))
    for f in fixtures:
        try:
            ts = datetime.strptime(str(f.get("matchDate", ""))[:19], "%Y-%m-%dT%H:%M:%S").replace(
                tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
        if abs(ts - float(ev.get("start_ts") or 0)) > 20 * 60:
            continue
        fh = tr_names.norm_key((f.get("homeTeam") or {}).get("name", ""))
        fa = tr_names.norm_key((f.get("awayTeam") or {}).get("name", ""))
        if (hk and fh == hk) or (ak and fa == ak):
            return f
    return None


def _bein_minute(e: dict) -> str:
    """Resmi dakika, uzatma dakikası '45+2'' biçiminde (beIN sayfasıyla aynı)."""
    try:
        t = int(e.get("officialTime") or e.get("minute") or 0)
    except (TypeError, ValueError):
        return ""
    base = _BEIN_PERIOD_BASE.get(str(e.get("period", "")))
    if base and t > base:
        return f"{base}+{t - base}'"
    return f"{t}'"


def bein_goals(events: list, home_score, away_score) -> tuple[list, tuple | None]:
    """beIN maç olaylarından goller (ESPN gol biçiminde, team_id 'home'/'away') ve ilk yarı skoru.
    Penaltı atışları ve VAR'la iptal edilen goller sayılmaz. Gol sayısı maç skorunu tutmazsa ([], None): yanlış
    golcü yazılmasın."""
    goals, ht = [], [0, 0]
    for e in events or []:
        typ = str(e.get("type", ""))
        if e.get("eventType") != 1 and typ not in ("Goal", "Own", "OwnGoal", "Penalty", "PenaltyGoal"):
            continue
        if e.get("cancelledByVAR") or str(e.get("period", "")) == "ShootOut":
            continue
        side = {"Home": "home", "Away": "away"}.get(str(e.get("eventTeamSide", "")))
        player = ((e.get("goalPlayer") or e.get("player") or {}).get("name") or "").strip()
        if not side:
            return [], None
        if str(e.get("period", "")) == "FirstHalf":
            ht[0 if side == "home" else 1] += 1
        goals.append({"minute": _bein_minute(e), "player": player, "team_id": side,
                      "own_goal": typ.startswith("Own"), "penalty": "Penalty" in typ,
                      "assist": ((e.get("assistPlayer") or {}).get("name") or "").strip(),
                      "_sort": int(e.get("officialTime") or e.get("minute") or 0)})
    try:
        hs, as_ = int(home_score), int(away_score)
    except (TypeError, ValueError):
        return [], None
    if sum(g["team_id"] == "home" for g in goals) != hs or sum(g["team_id"] == "away" for g in goals) != as_:
        print(f"beIN golleri skoru tutmuyor ({len(goals)} gol, skor {hs}-{as_}); kullanılmadı.")
        return [], None
    goals.sort(key=lambda g: g.pop("_sort"))
    return [g for g in goals if g["player"]], tuple(ht)


def bein_enrich_cup_event(ev: dict) -> dict:
    """Kupa maçına beIN'den golcüler ve (Maçkolik vermediyse) ilk yarı skoru ekler. Hata turu düşürmez; veri yoksa
    maç olduğu gibi döner. Maçkolik'in ilk yarı skoru varsa ve beIN'inkiyle çelişirse golcüler kullanılmaz."""
    try:
        r = requests.get(BEIN_CUP_FIXTURE_URL, headers=_BEIN_HEADERS, timeout=15)
        f = bein_find_match(bein_cup_fixtures(r.text if r.status_code == 200 else ""), ev)
        if not f:
            print(f"beIN: {ev.get('home')}-{ev.get('away')} fikstürde bulunamadı.")
            return ev
        for side in ("home", "away"):  # alt lig rakibinin logosu
            takim_logo.register_backup(ev.get(side, ""), (f.get(side + "Team") or {}).get("logo", ""))
        r = requests.get(BEIN_MATCH_EVENTS_URL.format(int(f["id"])), headers=_BEIN_HEADERS, timeout=15)
        events = (r.json() or {}).get("Data") if r.status_code == 200 else None
        goals, ht = bein_goals(events or [], ev.get("home_score"), ev.get("away_score"))
    except Exception as exc:
        print(f"beIN verisi alınamadı ({ev.get('home')}-{ev.get('away')}): {exc}")
        return ev
    mk_ht = _mackolik_pair(ev.get("ht"))
    if ht and mk_ht and tuple(mk_ht) != tuple(ht):
        print(f"beIN ilk yarısı ({ht}) Maçkolik'le ({mk_ht}) çelişiyor; beIN golleri kullanılmadı.")
        return ev
    out = dict(ev)
    if ht and not mk_ht:
        out["ht"] = {"home": ht[0], "away": ht[1]}
        print(f"İlk yarı skoru beIN'den: {ht[0]}-{ht[1]}")
    if goals:
        out.update(goals=goals, home_id="home")
        print(f"beIN golcüleri: {', '.join(g['minute'] + ' ' + g['player'] for g in goals)}")
    return out


def mackolik_score_line(ev: dict) -> str:
    """'Ev 2 - 1 Dep' (penaltılarda '(P 4-3)' eki)."""
    line = f"{ev['home']} {ev['home_score']} - {ev['away_score']} {ev['away']}"
    note = mackolik_pen_note(ev)
    if note:
        line += " (P " + note.split(": ", 1)[1] + ")"
    return line


# Fikstürde EuroLeague (kullanıcı isteği 21.12.2026: "fikstürlerde neden euroleague yok"). Türk takımlarının maçı önce.
EUROLEAGUE_TR_TEAMS = ("anadolu efes", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas", "galatasaray", "türk telekom")


def _hhmm_min(t: str) -> int:
    try:
        return int(t[:2]) * 60 + int(t[3:5])
    except Exception:
        return -999


def euroleague_day_games(day_key: str, now_tr: datetime) -> list:
    """O günün oynanacak EuroLeague maçları [{home, away, tr_time}], saat sırasıyla. Ana kaynak Maçkolik basketbol
    (Türkçe adlar); Maçkolik yanıt vermez ya da o gün EuroLeague bulamazsa EuroLeague'in kendi API'si."""
    out, src = [], ""
    mk = fetch_mackolik_euroleague(day_key)
    try:
        api = fetch_euroleague_games(now_tr)  # arma (logo) ve yedek program
    except Exception as exc:
        api = []
        FIXTURE_DIAG.append(f"EuroLeague API hatası: {str(exc)[:120]}")
    api_day = [ev for ev in api if ev.get("tr_date") == day_key and ev.get("tr_time")]
    if mk:
        out = [ev for ev in mk if mackolik_upcoming(ev, day_key)]
        src = "Maçkolik"
        n_logo = 0
        for ev in out:  # Maçkolik'in Türkçe adlarına EuroLeague'in kendi armasını bağla (kartta logo eksik kalmasın)
            for g in api_day:
                if abs(_hhmm_min(g["tr_time"]) - _hhmm_min(ev["tr_time"])) <= 20 and (
                        _same_team(ev["home"], g["home"]) or _same_team(ev["away"], g["away"])):
                    for side in ("home", "away"):
                        if g.get(f"{side}_crest"):
                            takim_logo.register(ev[side], g[f"{side}_crest"])
                            n_logo += 1
                    break
        FIXTURE_DIAG.append(f"EuroLeague {day_key}: {n_logo} arma Maçkolik adlarına bağlandı")
    if not out:
        out = [ev for ev in api_day if not ev.get("played")]
        src = "EuroLeague API"
    msg = f"EuroLeague {day_key}: {len(out)} maç ({src}{', Maçkolik yanıt vermedi' if mk is None else ''})"
    print(msg)
    FIXTURE_DIAG.append(msg)
    return sorted(out, key=lambda e: e["tr_time"])


def collect_fixture_groups(day: datetime, now_tr: datetime, labels: tuple | None = None) -> dict:
    """Günün fikstürü: lig etiketi -> [(büyük_kulüp 0/1, 'HH:MM', 'HH:MM | Ev-Dep (Lig)')].
    Ana kaynak Maçkolik (Türkiye Kupası dahil); bir yarışma orada yoksa ESPN; EuroLeague ayrı (euroleague_day_games).
    labels verilirse yalnız o etiketler toplanır (ör. Süper Lig Reels'i için ('Süper Lig',))."""
    day_key, day_espn = day.strftime("%Y-%m-%d"), day.strftime("%Y%m%d")
    groups = {}

    def _want(label):
        return labels is None or label in labels

    def _add(label, home, away, tm):
        h_tr, a_tr = _card_team(home), _card_team(away)
        line = f"{tm} | {h_tr}-{a_tr} ({label})"
        low = line.lower()
        is_big = any(b in low for b in TURKISH_BIG_CLUBS) or (label == "EuroLeague" and any(b in low for b in EUROLEAGUE_TR_TEAMS))
        groups.setdefault(label, []).append((0 if is_big else 1, tm, line))

    mk = fetch_mackolik_fixtures(day_key)
    for ev in mk or []:
        if _want(ev["label"]) and mackolik_upcoming(ev, day_key):
            _add(ev["label"], ev["home"], ev["away"], ev["tr_time"])
    msg = f"Fikstür {day_key}: Maçkolik {'yanıt vermedi' if mk is None else f'{sum(len(v) for v in groups.values())} maç'}"
    print(msg)
    FIXTURE_DIAG.append(msg)
    for slug, label, _t in FIXTURE_COMPETITIONS:
        if label in groups or not _want(label):
            continue
        for ev in fetch_espn_scoreboard("soccer", slug, day_espn):
            if ev["tr_date"] == day_key or ev["state"] == "pre":
                _add(label, ev["home"], ev["away"], ev["tr_time"])
    if _want("EuroLeague"):
        for ev in euroleague_day_games(day_key, now_tr):
            _add("EuroLeague", ev["home"], ev["away"], ev["tr_time"])
    return groups


# Süper Lig fikstürü kendi animasyonlu Reels'inde (kullanıcı isteği 21.12.2026: "fikstürleri carousel olarak paylaşacak
# ama sen oradan süperliği ayır ve animasyonlu şekilde reels da paylaşırsın"). Reels turunda 09-14 TSİ, günde bir.
SUPERLIG_FIXTURE_REEL_KEY = "superlig_fixture_reel"
SUPERLIG_FIXTURE_REEL_FAIL = "superlig_fixture_reel_failed"


def superlig_reel_takes_fixture(done_specials: list, now_tr: datetime) -> bool:
    """Günün fikstür carousel'i Süper Lig'i dışarıda bıraksın mı: Reels yayınlandıysa ya da hâlâ yayınlanabilecekse evet.
    Reels üretilemediyse ya da pencere kapandıysa Süper Lig carousel'de kalır (fikstürden düşmesin)."""
    if SUPERLIG_FIXTURE_REEL_KEY in done_specials:
        return True
    if deneme_haftasi.active(now_tr):  # bu hafta fikstür videosu yok, Süper Lig listede kalır
        return False
    return SUPERLIG_FIXTURE_REEL_FAIL not in done_specials and now_tr.hour <= 14


def build_superlig_fixture_reel(rows: list, now_tr: datetime, data: dict, out_path=None):
    """Süper Lig satırlarından animasyonlu fikstür Reels'i üretir (yayınlamaz). Dönen: render sonucu ya da None."""
    items = [dict(it, group="") for it in _fixture_rows_to_dicts(sorted(rows, key=lambda r: r.split("|")[0].strip()))]
    if not items:
        return None  # tek lig: "TÜRKİYE" başlığı gereksiz
    n = len(items)
    if n == 1:   # tek maç: satır sahnesi boş kalıyor, tek maçlık büyük kart videoya çevrilir
        card = POST_IMAGE
        build_table_card_image("SÜPER LİG", "BUGÜNÜN MAÇI", "Saatler TSİ", rows, "", now_tr.strftime("%d.%m.%Y"), card,
                               is_story=True)
        try:
            rec = post_reels.render([card], out_path or OUTPUT_REEL, data=data, profile="sport", synth_wav_fn=_video_synth_wav)
        except Exception as exc:
            print(f"::warning::Tek maç videosu üretilemedi: {str(exc)[:160]}")
            return None
        return {"credit": video_reels.credit_line([rec] if rec else []), "records": [rec] if rec else []}
    return video_reels.render_data_reel(
        hf_sahne.render_fixture, out_path or OUTPUT_REEL, data=data, profile="sport", synth_wav_fn=_video_synth_wav,
        duration=hf_sahne.fixture_duration(n), rows=items, title="SÜPER LİG FİKSTÜRÜ",
        subtitle=f"Bugün {n} maç", date_str=now_tr.strftime("%d.%m.%Y"), source_note="Saatler TSİ",
        brand=dict(SPORT_VIDEO_BRAND, accent=get_dynamic_accent("Süper Lig", "")), crest_fn=takim_logo.match_crests)


def superlig_fixture_caption(rows: list, now_tr: datetime) -> str:
    lines = "\n".join(append_tv_channel_to_row(r).replace(" (Süper Lig)", "")
                      for r in sorted(rows, key=lambda r: r.split("|")[0].strip()))
    return (f"[SÜPER LİG] Bugünün maç programı ({now_tr.strftime('%d.%m.%Y')})\n\n" + lines
            + "\n\nBugün hangi maçın sonucunu merak ediyorsun?\n\n"
            "@mansetotesispor\n#süperlig #fikstür #futbol #maçgünü #ManşetÖtesiSpor")


def try_superlig_fixture_reel(now_tr: datetime, data: dict) -> bool:
    """Reels turunda (09-14 TSİ) bugünün Süper Lig maçlarını animasyonlu Reels olarak bir kez yayınlar.
    Maç yoksa ya da video üretilemezse False: tur normal akışla sürer (üretilemezse Süper Lig carousel'de kalır)."""
    if not (9 <= now_tr.hour <= 14) or deneme_haftasi.active(now_tr):  # deneme haftasında fikstür yalnız Story
        return False
    day = now_tr - timedelta(hours=4)
    today_key = day.strftime("%Y-%m-%d")
    done_specials = data.setdefault("special_days", {}).setdefault(today_key, [])
    if SUPERLIG_FIXTURE_REEL_KEY in done_specials or SUPERLIG_FIXTURE_REEL_FAIL in done_specials:
        return False
    groups = collect_fixture_groups(day, now_tr, labels=("Süper Lig",))
    rows = add_exact_channels([m[2] for m in groups.get("Süper Lig", [])], now_tr)
    if not rows:
        return False
    try:
        res = build_superlig_fixture_reel(rows, now_tr, data)
    except Exception as exc:
        print(f"::warning::Süper Lig fikstür Reels'i üretilemedi: {str(exc)[:160]}")
        res = None
    if not res:
        done_specials.append(SUPERLIG_FIXTURE_REEL_FAIL)  # Süper Lig carousel'e geri döner
        save_posted(data)
        return False
    if not _publish_video_special(data, now_tr, superlig_fixture_caption(rows, now_tr), res, "superlig_fixture"):
        return False  # kurul reddi ya da Meta hatası: sonraki Reels turu (pencere içindeyse) yeniden dener
    done_specials.append(SUPERLIG_FIXTURE_REEL_KEY)
    save_posted(data)
    shorts_telegram.send_reel_for_shorts(
        OUTPUT_REEL, f"Süper Lig Fikstürü {now_tr.strftime('%d.%m.%Y')} | Bugün hangi maçlar var?", "fixture")
    write_step_summary("REEL - SÜPER LİG FİKSTÜRÜ", "Bugünün Süper Lig maçları", f"{len(rows)} maç")
    return True


def plan_fixture_carousel(groups: dict, highlight_n: int = 8, per_slide: int = 8, max_slides: int = 10):
    """groups: etiket -> [(büyük_kulüp 0/1, 'HH:MM', satır)].
    Dönen: (öne çıkanlar [(…)] ülke ve saat sıralı, ülke sayfaları [(başlık, alt başlık, satırlar)]).
    Öne çıkanlar: önce Türk büyük kulüpleri, sonra her ligin en erken maçı sırayla (tek lig slaytı doldurmasın).
    Ülke sayfaları (Türkiye ayrı, İtalya ayrı; içinde saat sırası) yalnız maç sayısı öne çıkanlara sığmıyorsa çıkar;
    carousel 10 görseli aşmaz."""
    ranked = []
    for lbl in groups_in_order(groups):
        for rank, m in enumerate(sorted(groups[lbl], key=lambda x: (x[0], x[1]))):
            ranked.append(((m[0], rank, m[1]), COUNTRY_ORDER.index(league_country(lbl)), m))
    ranked.sort(key=lambda x: x[0])
    highlight = [m for _k, _c, m in sorted(ranked[:highlight_n], key=lambda x: (x[1], x[2][1]))]
    pages = []
    # Tüm maçlar tek karta sığıyorsa (≤8) ülke slaytları 1-2 maçlık boş sayfalar olur: carousel yok, tek kart/Reels
    if len(ranked) > highlight_n:
        for ci_, country in enumerate(COUNTRY_ORDER):
            rows = [m[2] for _k, c, m in sorted(ranked, key=lambda x: x[2][1]) if c == ci_]
            if not rows:
                continue
            # Dengeli bölme (9 maç -> 5+4; 8+1 gibi yarım slayt olmasın)
            n_chunks = -(-len(rows) // per_slide)
            size = -(-len(rows) // n_chunks)
            for i in range(0, len(rows), size):
                sub = f"{len(rows)} maç • Saatler TSİ"
                if n_chunks > 1:
                    sub = f"{i // size + 1}/{n_chunks} • " + sub
                pages.append((country_title(country), sub, rows[i:i + size]))
        # Carousel 10 görseli aşmaz. Eskiden sondaki sayfalar kesiliyordu; EuroLeague (sırada en sonda) kalabalık
        # futbol günlerinde hiç görünmüyordu. Fazlalık, futbolun en çok sayfalı ülkesinin son sayfalarından düşülür.
        eu_title = country_title("Basketbol EuroLeague")
        while len(pages) > max_slides - 1:
            counts = {}
            for t, _sub, _r in pages:
                if t != eu_title:
                    counts[t] = counts.get(t, 0) + 1
            if not counts:
                break
            drop = max(counts, key=lambda t: (counts[t], [p[0] for p in pages].index(t)))
            last = max(i for i, p in enumerate(pages) if p[0] == drop)
            pages.pop(last)
    return highlight, pages


_LIST_ROW_RE = re.compile(r"^\s*(\d{1,2}:\d{2})\s*\|\s*(.+?)(?:\s*\([^)]*\))*\s*$")
_STORY_MARK = "story_mac|"  # special_days[gün] içinde: bugün maç listesi Story'sinde gösterilen maç


def _list_match(row: str) -> tuple | None:
    """"13:00 | Gaziantep-Balıkesirspor (Kupa)" -> (saat, ev, deplasman), karşılaştırma için sadeleştirilmiş adlar."""
    m = _LIST_ROW_RE.match(str(row))
    if not m:
        return None
    home, away = takim_logo.split_match(m.group(2))
    fold = lambda t: " ".join(re.findall(r"[a-z0-9]+", takim_logo.fold(t or "")))
    return (m.group(1), fold(home), fold(away)) if home and away else None


def shown_in_list_story(done: list, row: str) -> bool:
    """Bu maç bugün bir liste Story'sinde gösterildi mi? Kaynaklar adları farklı yazabildiği için aynı saatte
    takımlardan birinin birebir ya da ikisinin de benzer olması yeterli (furkan 24.12.2026: aynı liste iki kez;
    26.12: "Newcastle - Man. City" gösterilmişken "Newcastle United - Manchester City" tek maçlık Story oldu)."""
    key = _list_match(row)
    if not key:
        return False
    for mark in done:
        if str(mark).startswith(_STORY_MARK):
            t, home, away = str(mark)[len(_STORY_MARK):].split("|")
            if t == key[0] and (home == key[1] or away == key[2]
                                or (_same_team(home, key[1]) and _same_team(away, key[2]))):
                return True
    return False


def mark_list_story(done: list, rows: list) -> None:
    for row in rows:
        key = _list_match(row)
        if key and _STORY_MARK + "|".join(key) not in done:
            done.append(_STORY_MARK + "|".join(key))


# Hafta sonu rehberinde yalnız derbisi listelenen Avrupa ligleri (furkan 25.12.2026: derbi yalnız Süper Lig değil)
WEEKEND_DERBY_ONLY_LEAGUES = (("ita.1", "Serie A"), ("ger.1", "Bundesliga"), ("fra.1", "Ligue 1"),
                              ("sco.1", "İskoçya Ligi"), ("ned.1", "Eredivisie"), ("por.1", "Portekiz Ligi"))


def is_weekend_derby(ev: dict) -> bool:
    """Derbi: shorts_oyun.PAIRS listesindeki eşleşme (ESPN takım kimlikleriyle)."""
    pair = frozenset((str(ev.get("home_id")), str(ev.get("away_id"))))
    ids = oyun_reels.shorts_oyun.ESPN_IDS
    return any(pair == frozenset((str(ids[a]), str(ids[b]))) for a, b in oyun_reels.shorts_oyun.PAIRS)


def try_special_post_or_story(mode: str, now_tr: datetime, data: dict, date_str: str) -> bool:
    """Maç Günü, Maç Sonuçları, Puan Durumu özel kartını üretip yayınlar. Başarılıysa True döner."""
    # GitHub zamanlanmış çalıştırmaları saatlerce gecikebiliyor; özel paylaşımlar tam saat yerine zaman
    # penceresinde ve "yayın günü"ne göre (gün 04:00 TSİ'de başlar) bir kez yapılır. 00:30'daki tur dünün
    # maç sonuçlarını dünün kaydıyla paylaşır, aynı özel paylaşım iki kez yapılmaz.
    day = now_tr - timedelta(hours=4)
    h = now_tr.hour
    today_key = day.strftime("%Y-%m-%d")
    # Günlük paylaşım sayaçları takvim gününe göre tutulur (main() bugünün sayacını açar)
    count_key = now_tr.strftime("%Y-%m-%d")
    data.setdefault("daily_counts", {}).setdefault(count_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
    done_specials = data.setdefault("special_days", {}).setdefault(today_key, [])
    yesterday_key = (day - timedelta(days=1)).strftime("%Y-%m-%d")
    today_espn = day.strftime("%Y%m%d")
    yest_espn = (day - timedelta(days=1)).strftime("%Y%m%d")

    # Program ve sonuç listeleri yalnız Story (30.12.2026 ölçümü, son 48 Reels: liste videoları ort. 99 erişim ve ilk
    # 3 sn'de %78 geçiliyor, futbol haberi ort. 287 ve %54). Akıştaki yerlerini normal haber gönderisi alır.
    # 0A. NBA BU GECENİN FİKSTÜRÜ STORY (kullanıcı isteği: gece değil gün içinde). Pencere 18-21.
    if mode == "story" and 18 <= h <= 21 and "nba_fixture_night" not in done_specials:
        nba_games = fetch_espn_scoreboard("basketball", "nba", today_espn)
        upcoming = [ev for ev in nba_games if ev["state"] == "pre"]
        if upcoming:
            upcoming.sort(key=lambda e: (0 if any(b in f"{e['home']} {e['away']}".lower() for b in ("houston", "rockets", "76ers", "philadelphia")) else 1, e["tr_time"] < "12:00", e["tr_time"]))  # gece yarısından sonrası sona
            import sports_cards
            # 8'den fazla maç 2. sayfaya geçer; sayfalar tek animasyonlu videoda arka arkaya gösterilir
            n_pages = -(-len(upcoming) // 8)
            size = -(-len(upcoming) // n_pages)
            paths = []
            for i in range(n_pages):
                p = POST_IMAGE if i == 0 else Path(f"nba_fixture_{i}.jpg")
                sports_cards.build_nba_fixture_card(upcoming[i * size:(i + 1) * size], p, date_str, "Tüm maç saatleri TSİ",
                                                    story=False, logo_fn=takim_logo.get_nba,
                                                    page=f"{i + 1}/{n_pages}" if n_pages > 1 else "")
                paths.append(p)
            sports_cards.build_nba_fixture_card(upcoming, STORY_IMAGE, date_str, "Tüm maç saatleri TSİ", story=True,
                                                max_games=len(upcoming), logo_fn=takim_logo.get_nba)
            _s_ok = publish_story(with_video(upload_to_imgbb(STORY_IMAGE), paths))
            done_specials.append("nba_fixture_night")
            if _s_ok:
                data["daily_counts"][count_key]["stories"] = data["daily_counts"][count_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("STORY - NBA FİKSTÜR", "Gece NBA Fikstürü", f"{len(upcoming)} maç")
            return True

    # 1. SABAH MAÇ GÜNÜ STORY (10-11 TSİ — TÜM LİGLER + EUROLEAGUE)
    if mode == "story" and 9 <= h <= 14 and "matchday" not in done_specials:
        matches = []
        for sport, lg, label in [
            ("soccer", "tur.1", "Süper Lig"),
            ("soccer", "eng.1", "PL"),
            ("soccer", "esp.1", "La Liga"),
            ("soccer", "ger.1", "Bundesliga"),
            ("soccer", "ita.1", "Serie A"),
            ("soccer", "fra.1", "Ligue 1"),
            ("soccer", "uefa.champions", "Şamp. Ligi"),
            ("soccer", "uefa.europa", "Avrupa Ligi"),
            ("soccer", "uefa.europa.conf", "Konf. Ligi"),
        ]:
            for ev in fetch_espn_scoreboard(sport, lg, today_espn):
                if ev["tr_date"] == today_key or ev["state"] == "pre":
                    h_tr = _card_team(ev["home"])
                    a_tr = _card_team(ev["away"])
                    line = f"{ev['tr_time']} | {h_tr}-{a_tr} ({label})"
                    is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                    matches.append((0 if is_big else 1, ev["tr_time"], line))
        # ESPN'de olmayan Türkiye Kupası / TFF Süper Kupa maçları Maçkolik'ten
        for ev in fetch_mackolik_fixtures(today_key) or []:
            if ev["label"] in MACKOLIK_ONLY_LABELS and mackolik_upcoming(ev, today_key):
                h_tr = _card_team(ev["home"])
                a_tr = _card_team(ev["away"])
                line = f"{ev['tr_time']} | {h_tr}-{a_tr} ({ev['label']})"
                is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                matches.append((0 if is_big else 1, ev["tr_time"], line))
        el_matches = []
        try:
            for ev in euroleague_day_games(today_key, now_tr):
                h_tr = _card_team(ev["home"])
                a_tr = _card_team(ev["away"])
                line = f"{ev['tr_time']} | {h_tr}-{a_tr} (EuroLeague)"
                is_big = any(b in line.lower() for b in EUROLEAGUE_TR_TEAMS)
                el_matches.append((0 if is_big else 1, ev["tr_time"], line))
        except Exception as exc:
            print(f"Maç Günü: EuroLeague alınamadı ({str(exc)[:120]})")
        # Günün Fikstürü Story'sinde gösterilen maçlar tekrar listelenmez; hepsi gösterildiyse bu Story turu
        # başka içerikle sürer (Story sayısı azalmaz)
        found = len(matches) + len(el_matches)
        matches = [m for m in matches if not shown_in_list_story(done_specials, m[2])]
        el_matches = [m for m in el_matches if not shown_in_list_story(done_specials, m[2])]
        repeated = found - len(matches) - len(el_matches)
        if repeated and not (matches or el_matches):
            print("Maç Günü Story'si atlandı: bugünkü maçların hepsi Günün Fikstürü Story'sinde gösterildi.")
            done_specials.append("matchday")
            save_posted(data)
        matches.sort(key=lambda x: (x[0], x[1]))
        el_matches.sort(key=lambda x: (x[0], x[1]))
        # EuroLeague futbolun arkasında kalıp listeden düşmesin: varsa en az bir (Türk takımı önce), en çok iki maç
        el_keep = el_matches[:2] if el_matches and el_matches[0][0] == 0 else el_matches[:1]
        selected_md = matches[:8 - len(el_keep)] + el_keep
        if len(selected_md) < 8:
            selected_md += [m for m in el_matches if m not in el_keep][:8 - len(selected_md)]
        selected_md.sort(key=lambda x: x[1])
        if selected_md:
            rows = add_exact_channels([m[2] for m in selected_md], now_tr)
            build_table_card_image(
                "MAÇ GÜNÜ", "GÜNÜN DİĞER MAÇLARI" if repeated else "GÜNÜN ÖNE ÇIKAN MAÇLARI", "Saatler TSİ • Skor tahminini paylaş!",
                rows, "", date_str, STORY_IMAGE, is_story=True, by_country=True
            )
            # İlk sayfa öne çıkanlar; sığmayan maçlar videonun sonraki sayfalarında (kesilmez)
            rest = sorted((m for m in matches + el_matches if m not in selected_md), key=lambda x: x[1])
            pages = [STORY_IMAGE]
            for i in range(0, min(len(rest), 40), 8):
                p = Path(f"matchday_page_{i // 8}.jpg")
                build_table_card_image(
                    "MAÇ GÜNÜ", "GÜNÜN DİĞER MAÇLARI", f"{len(matches) + len(el_matches)} maç • Saatler TSİ",
                    add_exact_channels([m[2] for m in rest[i:i + 8]], now_tr), "", date_str, p, is_story=True, by_country=True
                )
                pages.append(p)
            _s_ok = publish_story(with_video(upload_to_imgbb(STORY_IMAGE), pages))
            if _s_ok:
                mark_list_story(done_specials, [m[2] for m in selected_md + rest[:40]])
            done_specials.append("matchday")
            if _s_ok:
                data["daily_counts"][count_key]["stories"] = data["daily_counts"][count_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("STORY - MAÇ GÜNÜ", "Günün Öne Çıkan Maçları", f"{len(rows)} maç listelendi")
            return True

    # 0C. SABAH GÜNLÜK MAÇ FİKSTÜRÜ STORY (9-13 TSİ — TÜM LİGLER + KUPALAR)
    # Kullanıcı isteği (21.12.2026): fikstür yalnız Süper Lig'le dolmasın. 1. sayfa öne çıkanlar, ardından ülke sayfaları.
    if mode == "story" and 9 <= h <= 13 and "daily_fixture_noon" not in done_specials:
        groups = collect_fixture_groups(day, now_tr)  # lig etiketi -> [(büyük_kulüp, saat, satır)]
        # Süper Lig kendi animasyonlu Reels'inde (try_superlig_fixture_reel); carousel diğer ligler ve kupalar
        superlig_apart = bool(groups.get("Süper Lig")) and superlig_reel_takes_fixture(done_specials, now_tr)
        if superlig_apart:
            groups.pop("Süper Lig")
        selected_m, league_pages = plan_fixture_carousel(groups)
        if superlig_apart and not selected_m:
            # Bugün yalnız Süper Lig var: fikstürün tamamı Süper Lig Reels'inde, carousel/Story gereksiz
            done_specials.append("daily_fixture_noon")
            save_posted(data)
            print("Günün fikstürü: bugün yalnız Süper Lig maçı var, ayrı Reels'te paylaşılıyor.")
        if selected_m:
            rows = add_exact_channels([m[2] for m in selected_m], now_tr)
            league_pages = [(t, sub, add_exact_channels(r, now_tr)) for t, sub, r in league_pages]
            n_total = sum(len(v) for v in groups.values())
            use_carousel = bool(league_pages)  # tek karta sığmayan maçlar ek sayfalarda
            qa_ok, qa_data, qa_reason = qa_auditor_assistant(
                "Günün Fikstürü", title="BUGÜN HANGİ MAÇLAR VAR?", rows=rows, footer_note="", is_house_card=True
            )
            if not qa_ok:
                print(f"Günün fikstürü QA tarafından durduruldu: {qa_reason}")
                return False
            rows = qa_data["rows"]
            build_table_card_image(
                "GÜNÜN FİKSTÜRÜ", "BUGÜN HANGİ MAÇLAR VAR?",
                (f"Öne çıkanlar • {n_total} maç" if use_carousel else "Tüm başlama saatleri TSİ"),
                rows, "", date_str, POST_IMAGE, is_story=False, by_country=True
            )
            story_pages = [POST_IMAGE]
            if use_carousel:
                for idx_s, (pg_title, pg_sub, pg_rows) in enumerate(league_pages):
                    sp = Path(f"fixture_slide_{idx_s}.jpg")
                    build_table_card_image("GÜNÜN FİKSTÜRÜ", pg_title, pg_sub, pg_rows, "", date_str, sp, is_story=False)
                    story_pages.append(sp)
            build_table_card_image(
                "GÜNÜN FİKSTÜRÜ", "BUGÜN HANGİ MAÇLAR VAR?", "Saatler TSİ",
                rows, "", date_str, STORY_IMAGE, is_story=True, by_country=True
            )
            story_rows = rows + ([r for _t, _s, pg in league_pages for r in pg] if use_carousel else [])
            _s_ok = False
            if all(shown_in_list_story(done_specials, r) for r in story_rows):
                print("Günün fikstürü Story'si atlandı: aynı maçlar bugün Maç Günü Story'sinde gösterildi.")
            else:
                _s_ok = publish_story(with_video(upload_to_imgbb(STORY_IMAGE), story_pages))
                if _s_ok:
                    mark_list_story(done_specials, story_rows)
            done_specials.append("daily_fixture_noon")
            if _s_ok:
                data["daily_counts"][count_key]["stories"] = data["daily_counts"][count_key].get("stories", 0) + 1
            save_posted(data)
            if _s_ok:  # atlandıysa tur boşa gitmez, sıradaki Story işine geçilir
                write_step_summary("STORY - GÜNÜN FİKSTÜRÜ", "Öğlen Günlük Maç Fikstürü", f"{len(rows)} maç")
                return True

    # 0D. SPORDA TARİHTE BUGÜN (07-16 TSİ): her olay ayrı, fotoğraflı Story; her Story turunda bir olay
    # (08:04, 12:04, 13:43...). Olaylar assets/spor_tarihte_bugun.json, durum posted.json > sports_history.
    if mode == "story" and 7 <= h <= 16:
        try:
            hist = sports_history.build_next_story(data, now_tr, STORY_IMAGE, accent=ACCENT_GOLD)
        except Exception as _he:
            print(f"Tarihte bugün kartı üretilemedi: {_he}")
            hist = None
        if hist:
            ev = hist["event"]
            ok = publish_story(upload_to_imgbb(STORY_IMAGE))
            # Kurul reddetse de olay işaretlenir (her turda takılmasın); sayaç yalnız yayında artar
            sports_history.mark_done(data, ev["id"], now_tr)
            if ok:
                if hist.get("record"):
                    try:
                        video_reels.record_licenses(data, [hist["record"]], f"Tarihte bugün: {ev['title']}")
                    except Exception as _le:
                        print(f"Lisans kaydı uyarısı: {_le}")
                data["daily_counts"][count_key]["stories"] = data["daily_counts"][count_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary(
                "STORY - TARİHTE BUGÜN",
                f"{ev['year']} • {ev['title']}",
                f"{hist['index']}/{hist['total']} • {hist['kind']} • görsel: {(hist.get('record') or {}).get('provider', 'yok')}",
            )
            return True

    # 2A. CUMA AKŞAMI HAFTA SONU MAÇ REHBERİ STORY (20 TSİ)
    # Yalnız o hafta sonu derbi varsa (furkan 25.12.2026: aynı maçlar çok kez paylaşılıyordu).
    # Program listeleri akışa gitmez (liste videoları izlenmiyor, 1.01.2027)
    if mode == "story" and day.weekday() == 4 and 18 <= h <= 23 and "weekend_guide" not in done_specials:
        sat_dt = now_tr + timedelta(days=1)
        sun_dt = now_tr + timedelta(days=2)
        sat_espn, sun_espn = sat_dt.strftime("%Y%m%d"), sun_dt.strftime("%Y%m%d")
        sat_key, sun_key = sat_dt.strftime("%Y-%m-%d"), sun_dt.strftime("%Y-%m-%d")
        wk_matches = []
        has_derby = False
        for d_espn, d_key, d_lbl in ((sat_espn, sat_key, "Cmt"), (sun_espn, sun_key, "Paz")):
            for sport, lg, l_lbl in [
                ("soccer", "tur.1", "Süper Lig"),
                ("soccer", "eng.1", "PL"),
                ("soccer", "esp.1", "La Liga"),
                *(("soccer", code, name) for code, name in WEEKEND_DERBY_ONLY_LEAGUES),
            ]:
                derby_only = (lg, l_lbl) in WEEKEND_DERBY_ONLY_LEAGUES
                for ev in fetch_espn_scoreboard(sport, lg, d_espn):
                    if derby_only and not is_weekend_derby(ev):
                        continue
                    if ev["tr_date"] == d_key or ev["state"] == "pre":
                        h_tr = _card_team(ev["home"])
                        a_tr = _card_team(ev["away"])
                        line = f"{d_lbl} {ev['tr_time']} | {h_tr}-{a_tr} ({l_lbl})"
                        is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                        derby = is_weekend_derby(ev)
                        has_derby = has_derby or derby
                        # Derbi ilk 8'den düşmesin
                        wk_matches.append((0 if derby else 1 if is_big else 2, d_key, ev["tr_time"], line))
        # Önce öne çıkan 8 maçı seç, SONRA kesinlikle gün+saat (Cmt→Paz) sırasına diz
        wk_matches.sort(key=lambda x: (x[0], x[1], x[2]))
        selected_wk = wk_matches[:8]
        selected_wk.sort(key=lambda x: (x[1], x[2]))
        if selected_wk and not has_derby:
            print("Hafta sonu rehberi atlandı: bu hafta sonu derbi yok.")
        if selected_wk and has_derby:
            rows = [m[3] for m in selected_wk]
            qa_ok, qa_data, qa_reason = qa_auditor_assistant(
                "Hafta Sonu Rehberi", title="HAFTA SONU HANGİ MAÇLAR VAR?",
                caption="", rows=rows, footer_note="", is_house_card=True
            )
            if not qa_ok:
                print(f"Hafta sonu rehberi QA tarafından durduruldu: {qa_reason}")
                return False
            rows = qa_data["rows"]
            build_table_card_image(
                "HAFTA SONU REHBERİ", "HAFTA SONUNUN DEV MAÇLARI", "Saatler TSİ",
                rows, "", date_str, STORY_IMAGE, is_story=True, accent=(56, 189, 248), by_country=True
            )
            _s_ok = publish_story(upload_to_imgbb(STORY_IMAGE))
            if "weekend_guide" not in done_specials:
                done_specials.append("weekend_guide")
            if _s_ok:
                data["daily_counts"][count_key]["stories"] = data["daily_counts"][count_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("STORY - HAFTA SONU REHBERİ", "Hafta Sonu Maç Rehberi", f"{len(rows)} maç")
            return True

    # 2. Pazartesi puan durumu kartı kaldırıldı (23.12.2026): tablo salı günü animasyonlu seri olarak çıkar (haftalik_siralama.py)


    # 4. NBA GECENİN SONUÇLARI STORY (Alperen Şengün öncelikli)
    if mode == "story" and 8 <= h <= 19 and "nba_results_morning" not in done_specials and "nba_results" not in done_specials:
        games_yest = fetch_espn_scoreboard("basketball", "nba", yest_espn)
        finished = [g for g in games_yest if g["state"] == "post"]
        # 30.12.2026: 08:05'te üç maç sürerken liste "6 maç" diye çıktı; hepsi bitene kadar beklenir
        if finished and not any(g["state"] in ("pre", "in") for g in games_yest):
            # Gönderi yok: bütün maçlar Story'nin içinde
            import sports_cards
            games, hl = _nba_night_games(finished)
            sports_cards.build_nba_results_story(games, STORY_IMAGE, date_str, f"Dün gece • {len(games)} maç", highlight=hl,
                                                logo_fn=takim_logo.get_nba)
            slides = build_nba_night_slides(finished, date_str, "Dün gece", prefix="nba_story_slide")[0]
            _s_ok = publish_story(with_video(upload_to_imgbb(STORY_IMAGE), slides))
            done_specials.append("nba_results")
            if _s_ok:
                data["daily_counts"][count_key]["stories"] = data["daily_counts"][count_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("STORY - NBA", "NBA'de Gecenin Skorları", f"{len(finished)} maç")
            return True

    return False


def football_results_due(data: dict, now_tr: datetime) -> bool:
    """Şu an "Gecenin Sonuçları" saati mi ve o günün gönderisi hâlâ çıkmadı mı (ağ çağrısı yok)."""
    target = gecenin_sonuclari.target_day(now_tr)
    key = "daily_scores_story" if deneme_haftasi.active(now_tr) else "daily_scores"
    return bool(target) and key not in (data.get("special_days") or {}).get(target[0], [])


def _football_result_sections(day_key: str) -> tuple[list, int]:
    """([(lig başlığı, [maç])] öncelik sırasıyla, bitmemiş maç sayısı)."""
    groups, pending = gecenin_sonuclari.collect(day_key, fetch_mackolik_fixtures, fetch_espn_scoreboard,
                                                _espn_goals_for_card, FIXTURE_COMPETITIONS, mackolik_pen_note)
    day = datetime.strptime(day_key, "%Y-%m-%d").replace(hour=12, tzinfo=TR_TZ)
    for g in fetch_euroleague_games(day):  # basketbol, ama günün sonuçlarında öteden beri yer alıyor
        if g["tr_date"] != day_key:
            continue
        if not (g["played"] and g["home_score"].isdigit() and g["away_score"].isdigit()):
            pending += 1
            continue
        groups.setdefault("EuroLeague", []).append(dict(g, goals=[], note="", time=g["tr_time"]))
    for ms in groups.values():  # ESPN'de eşi bulunmayan maçın logosu takım adından
        for m in ms:
            for side in ("home", "away"):
                m[f"{side}_logo"] = m.get(f"{side}_logo") or takim_logo.url(m[side])
    return [(FIXTURE_TITLES.get(lbl, lbl.upper()), groups[lbl]) for lbl in groups_in_order(groups)], pending


def _cup_score_events(now_tr: datetime) -> dict:
    """ESPN'de olmayan Türkiye Kupası / TFF Süper Kupa maçları (Maçkolik), ESPN maçı biçiminde: {etiket: [maç]}.
    Gol dakikası ve istatistik yok (maç sayfası GitHub sunucularına 403 veriyor); penaltı sonucu 'note' alanında."""
    out: dict = {}
    days = [now_tr] + ([now_tr - timedelta(days=1)] if now_tr.hour < 11 else [])
    for d in days:
        key = d.strftime("%Y-%m-%d")
        for m in fetch_mackolik_fixtures(key) or []:
            if m["label"] in MACKOLIK_ONLY_LABELS and mackolik_finished(m, key):
                # Maçkolik ilk yarı/toplam skor alanının biçimi loga yazılır (kart paneli bu alanlardan çizilir)
                print(f"Kupa skor alanları: {m['home']}-{m['away']} ht={m.get('ht')!r} agg={m.get('agg')!r} pen={m.get('pen')!r}")
                start = datetime.strptime(f"{key} {m['tr_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=TR_TZ)
                out.setdefault(m["label"], []).append(dict(m, start_ts=start.timestamp(), id="", home_id="", goals=[],
                                                           note=mackolik_pen_note(m)))
    return out


def _note_shared_results(data: dict, sections: list) -> None:
    """Aynı maç sonra ayrı haber olarak çıkmasın (_pick_prepared okur)."""
    data["shared_results"] = [{"ts": time.time(), "home": m["home"], "away": m["away"], "hs": m["home_score"], "as": m["away_score"]}
                              for _t, ms in sections for m in ms]


def try_football_results(mode: str, now_tr: datetime, data: dict) -> bool:
    """GECENİN SONUÇLARI: günün bütün liglerdeki maçları carousel (post/son dakika turu) + tek Story. Gece bütün maçlar
    bitince, yetişmezse ertesi sabah. Akış duraklatılmışsa carousel slayt videosu (Reels) olarak çıkar.
    Kilitler maç gününün special_days kaydındadır: daily_scores (gönderi), daily_scores_story."""
    target = gecenin_sonuclari.target_day(now_tr)
    if not target:
        return False
    day_key, at_night = target
    done = data.setdefault("special_days", {}).setdefault(day_key, [])
    count_key = now_tr.strftime("%Y-%m-%d")
    counts = data.setdefault("daily_counts", {}).setdefault(count_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
    post_turn = mode in ("post", "breaking") and "daily_scores" not in done
    want_post = post_turn and not deneme_haftasi.active(now_tr)  # deneme haftasında yalnız Story
    want_story = "daily_scores_story" not in done and counts.get("stories", 0) < MAX_DAILY_STORIES \
        and (mode in ("story", "breaking") or post_turn)
    if not (want_post or want_story):
        return False
    sections, pending = _football_result_sections(day_key)
    if not sections:
        print(f"Gecenin sonuçları: {day_key} için biten maç yok.")
        return False
    if at_night and pending:
        print(f"Gecenin sonuçları: {pending} maç henüz bitmedi, sonraki tura bırakıldı.")
        return False
    label = gecenin_sonuclari.day_label(day_key)
    n_matches = sum(len(ms) for _t, ms in sections)
    post_ok = False
    if want_post:
        standings_path = None
        if at_night and any(t == "SÜPER LİG" for t, _ms in sections):
            standings_path = Path("carousel_standings.jpg")
            if not build_superlig_standings_slide(data, label, "Maçların ardından güncel tablo", standings_path):
                standings_path = None
        cards = gecenin_sonuclari.build_cards(sections, "gecenin_sonuclari", label, _cached_team_logo,
                                              max_slides=10 - (1 if standings_path else 0))
        caption = sanitize_and_validate_caption(
            f"Gecenin sonuçları: {label}\n\n" + gecenin_sonuclari.caption_lines(sections)
            + "\n\nGünün en dikkat çeken sonucu hangisiydi? Yorumlarda paylaşın.\n"
            + random.choice(SHARE_CTAS)
            + "\n@mansetotesispor\n" + gecenin_sonuclari.hashtags(sections))
        urls = [upload_to_imgbb(p) for p in cards + ([standings_path] if standings_path else [])]
        _arm_special(data, done, "daily_scores")
        if len(urls) >= 2:
            post_ok = bool(publish_carousel_post(urls, caption, review_image=cards[0]))
        else:
            import shutil
            shutil.copyfile(cards[0], POST_IMAGE)  # kurul denetimi POST_IMAGE'ı okur
            post_ok = bool(publish_feed_post(urls[0], caption))
        _ARMED_SPECIAL.clear()
        if post_ok:
            _note_shared_results(data, sections)
            _special_post_done(data, done, "daily_scores", count_key, True)
            if standings_path:
                done.append("standings_daily")
            for title, ms in sections:
                if title == "SÜPER LİG":  # dört büyüklerin maçı kendi paylaşımında haftalık test havuzuna eklenir
                    for m in ms:
                        if not gecenin_sonuclari.is_big4(f"{m['home']} {m['away']}"):
                            _quiz_score(data, m["home"], m["away"], m, title)
        elif not _feed_paused():
            # Kurul reddi/yayın hatası: en çok 3 deneme (her turda aynı kartlar yeniden üretilmesin)
            tries = data.setdefault("score_retries", {})
            key = f"{day_key}|gecenin_sonuclari"
            tries[key] = tries.get(key, 0) + 1
            if tries[key] >= 3:
                done.append("daily_scores")
                print("::warning::Gecenin sonuçları gönderisi 3 denemede yayınlanamadı, bırakılıyor.")
        save_posted(data)
    story_ok = False
    if want_story:
        leftover: list = []
        gecenin_sonuclari.build_story(sections, STORY_IMAGE, label, _cached_team_logo, post_live=post_ok, leftover=leftover)
        cards = gecenin_sonuclari.build_cards(sections, "gecenin_sonuclari", label, _cached_team_logo)
        shown = publish_story(with_video(upload_to_imgbb(STORY_IMAGE), cards))
        story_ok = bool(shown)
        if shown == "video":
            leftover = []  # video bütün maçları gösteriyor
        if story_ok:
            done.append("daily_scores_story")
            _note_shared_results(data, sections)
            counts["stories"] = counts.get("stories", 0) + 1
            save_posted(data)
            # Tek karta sığmayan maçlar kesilmez: 2. (gerekirse 3.) Story
            for _ in range(2):
                if not leftover or counts.get("stories", 0) >= MAX_DAILY_STORIES:
                    break
                rest: list = []
                gecenin_sonuclari.build_story(leftover, STORY_IMAGE, label, _cached_team_logo, post_live=post_ok, leftover=rest)
                leftover = rest
                if not publish_story(upload_to_imgbb(STORY_IMAGE)):
                    break
                counts["stories"] = counts.get("stories", 0) + 1
                save_posted(data)
    if post_ok or story_ok:
        write_step_summary("GECENİN SONUÇLARI", label, f"{n_matches} maç, {len(sections)} lig"
                           + ("" if post_ok else " (yalnız Story)"))
    return post_ok or story_ok


def try_night_results_reel_turn(now_tr: datetime, data: dict) -> bool:
    """Gece yarısından sonraki Reels turu da Gecenin Sonuçları'nı dener: 23:00 maçları 01:00'de bitiyor, o saatten
    sonra yalnız Reels turu kalıyordu ve 02:30 sessizliği yüzünden sonuçlar sabaha sarkıyordu (26.12.2026)."""
    return now_tr.hour < 3 and try_football_results("breaking", now_tr, data)


def run_football_results_demo(now_tr: datetime, data: dict) -> None:
    """Yalnız deneme modu (workflow: mode=gecenin_sonuclari + dry_run): dünün sonuçları, sabah turundaki gibi."""
    if not DRY_RUN:
        print("::error::gecenin_sonuclari modu yalnız deneme modunda (dry_run) çalışır.")
        return
    data["special_days"] = {}
    try_football_results("breaking", now_tr.replace(hour=9), data)


# ==========================================================
# PIXABAY SPOR VİDEO ARAMA (KONSER/MÜZİK FİLTRELİ)
# ==========================================================
PIXABAY_FORBIDDEN_TAGS = (
    "concert", "music", "stage", "singer", "dj", "party", "festival",
    "dance", "wedding", "guitar", "piano", "nightclub", "fireworks",
)
PIXABAY_SPORTS_TAGS = (
    "football", "soccer", "stadium", "basketball", "volleyball",
    "sport", "sports", "pitch", "goal", "athlete", "arena", "racing",
)


# Kategori → varsayılan branş (başlık/özette branş kelimesi yoksa)
_CATEGORY_SPORT = {
    "SÜPER LİG": "football", "TÜRKİYE KUPASI": "football", "1. LİG": "football", "RESMİ TRANSFER": "football", "TRANSFER": "football",
    "AVRUPA": "football", "MİLLİ TAKIM": "football", "FUTBOL": "football", "KADIN FUTBOLU": "football",
    "BASKETBOL": "basketball", "NBA": "basketball", "KADIN BASKETBOLU": "basketball",
    "VOLEYBOL": "volleyball", "KADIN VOLEYBOLU": "volleyball", "FORMULA 1": "racing",
}


def pick_pixabay_queries(article: dict) -> list:
    """Stok görüntü sorguları haberin branşına göre (başlık + özet, yoksa kategori). Basketbol haberine
    basketbol, voleybola voleybol; branşın stok karşılığı yoksa boş liste döner ve haberin kendi fotoğrafı kullanılır."""
    import video_reels as _vr
    cat = article.get("category", "FUTBOL")
    text = f"{article.get('title', '')} {article.get('summary', '')}"
    sport = _vr.detect_sport(text, default=_CATEGORY_SPORT.get(cat, ""))
    return _vr.sport_queries(sport)



ARTICLE_BG_IMG = Path("article_bg.jpg")


def extract_rss_image_url(entry) -> str:
    for key in ("media_content", "media_thumbnail"):
        items = entry.get(key) or []
        if isinstance(items, list) and items:
            u = (items[0].get("url") or "").strip()
            if u.startswith("http"):
                return u
    for enc in entry.get("enclosures") or []:
        u = (enc.get("href") or enc.get("url") or "").strip()
        if u.startswith("http") and any(ext in u.lower() for ext in (".jpg", ".jpeg", ".png", ".webp", "image")):
            return u
    return ""


def _media_blocked_for_source(article: dict) -> bool:
    """MEDIA_BLOCKLIST_SOURCES (virgüllü kaynak adları, örn. "Sözcü,Hürriyet") listesindeki yayıncıların
    fotoğrafı kullanılmaz; bot yedek görsele düşer. Varsayılan: boş."""
    raw = os.environ.get("MEDIA_BLOCKLIST_SOURCES", "")
    blocked = {s.strip().lower() for s in raw.split(",") if s.strip()}
    return bool(blocked) and str(article.get("source", "")).strip().lower() in blocked


def fetch_article_image(article: dict, out_img: Path) -> bool:
    """Haberin kendi fotoğrafını (RSS veya og:image) indirir ve çözünürlüğünü doğrular."""
    foto_buyut.begin()
    if _media_blocked_for_source(article):
        print(f"Medya engel listesi: {article.get('source')} fotoğrafı kullanılmıyor.")
        return False
    candidates = []
    if article.get("image_url"):
        candidates.append(article["image_url"])

    page = ""
    link = article.get("link", "")
    if link:
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
            }
            r = requests.get(link, timeout=8, headers=headers)
            if r.status_code == 200:
                page = r.text
                for pat in (
                    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](.*?)["\']',
                    r'<meta[^>]+content=["\'](.*?)["\'][^>]+property=["\']og:image["\']',
                    r'<meta[^>]+property=["\']og:image:secure_url["\'][^>]+content=["\'](.*?)["\']',
                    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\'](.*?)["\']',
                    r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\'](.*?)["\']',
                ):
                    m = re.search(pat, r.text, flags=re.IGNORECASE | re.DOTALL)
                    if m:
                        u = html.unescape(m.group(1).strip())
                        if u.startswith("http") and u not in candidates:
                            candidates.append(u)
        except Exception:
            pass

    for img_url in candidates:
        lower_u = img_url.lower()
        if any(bad in lower_u for bad in ("logo", "favicon", "default", "placeholder", "avatar")):
            continue
        if gorsel_secimi.template_url(img_url):
            print(f"Kanalın hazır görseli kullanılmadı (adres): {img_url[:110]}")
            continue
        try:
            resp = requests.get(img_url, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200 and len(resp.content) > 5_000:
                # RSS/og:image çoğu zaman küçük kopya verir: aynı fotoğrafın büyük aslı indirilir
                content = foto_buyut.best(resp.content, img_url, page, candidates, requests)
                # Büyük aslı bozuk/kalitesiz sayılırsa küçük kopya yine denenir: haber fotoğrafsız kalmasın
                for content in dict.fromkeys((content, resp.content)):
                    if len(content) <= 20_000:
                        continue
                    out_img.write_bytes(content)
                    crosscheck_decoders(out_img, img_url)
                    _is_glitch, _g_reason = detect_image_corruption_or_glitch(out_img)
                    if _is_glitch:
                        print(f'Bozuk/glitch görsel reddedildi ({_g_reason}): {img_url[:80]}')
                        continue
                    # DİKKAT: Image.open tembel açar. is_valid_article_photo (enhance_image_to_hd) aynı dosyanın üzerine
                    # yeni JPEG yazabilir; eski nesneyle sonradan convert() yapmak yeni dosyanın verisini eski başlıkla
                    # çözer ve fotoğrafı dijital çöpe (mor/yeşil/mavi bloklar) çevirir. Bu yüzden önce tam yükle ve kapat.
                    with Image.open(out_img) as im:
                        w, h = im.size
                        rgb = im.convert("RGB")
                    if content is resp.content:
                        foto_buyut.used(w)
                    rgb.save(out_img, format="JPEG", **kalite.JPEG)
                    if w >= 500 and h >= 280 and is_valid_article_photo(out_img):
                        _photo_ok, _photo_why = gorsel_secimi.check_photo(out_img, article, requests)
                        if not _photo_ok:
                            print(f"Haber görseli kullanılmadı ({_photo_why}): {img_url[:110]}")
                            break  # aynı fotoğrafın küçüğü de reddedilir
                        print(f"Haberin kendi görseli kullanılıyor ({w}x{h}): {img_url}")
                        return True
        except Exception:
            pass
    return False



def fetch_match_stats(sport: str, league: str, event_id: str, home_id: str = "") -> list:
    """ESPN maç özeti istatistikleri: [(etiket, ev sahibi, deplasman)]. Takım sırası homeAway/ID ile düzeltilir."""
    if not event_id:
        return []
    try:
        r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary",
                         params={"event": event_id}, timeout=12)
        if r.status_code != 200:
            return []
        teams = r.json().get("boxscore", {}).get("teams", [])
        if len(teams) < 2:
            return []
        def _is_home(tm):
            return tm.get("homeAway") == "home" or (home_id and str(tm.get("team", {}).get("id", "")) == str(home_id))
        teams = sorted(teams, key=lambda tm: 0 if _is_home(tm) else 1)
        def _stat(team, key):
            for st in team.get("statistics", []):
                if st.get("name") == key:
                    return str(st.get("displayValue", "")).strip()
            return ""
        out = []
        for key, label, pct in (("possessionPct", "Topla oynama", True), ("totalShots", "Şut", False),
                                ("shotsOnTarget", "İsabetli şut", False), ("wonCorners", "Korner", False),
                                ("foulsCommitted", "Faul", False)):
            hv, av = _stat(teams[0], key), _stat(teams[1], key)
            if hv and av:
                out.append((label, f"%{hv}" if pct else hv, f"%{av}" if pct else av))
        return out
    except Exception as exc:
        print(f"Maç istatistiği alınamadı: {exc}")
        return []

def _result_window_ok(ev: dict, now_tr: datetime) -> bool:
    """Biten maçın sonucu ne zamana kadar paylaşılabilir: başlangıçtan 11 saat (maç ~2 sa + 8 saat Meta soğuması/
    gece payı). Gece sessizliği ya da soğuma yüzünden akşam çıkamayan sonuç ertesi sabah 07:00-11:00 turlarında
    (başlangıçtan en çok 20 saat) maçın tarihiyle çıkar."""
    ts = float(ev.get("start_ts") or 0)
    if not ts:
        return ev.get("tr_date") == now_tr.strftime("%Y-%m-%d")
    age_h = (now_tr.timestamp() - ts) / 3600
    if age_h < 0:
        return False
    return age_h <= 11 or (7 <= now_tr.hour < 11 and age_h <= 20)


_MATCH_RSS_CACHE: list = []
MATCH_DRAWING_WORK = Path("pos_work")


def _team_token(name: str) -> str:
    """Takım adından haber eşleştirme anahtarı (ASCII küçük harf, en uzun ≥4 harfli sözcük)."""
    words = [w for w in re.split(r"[^a-z0-9]+", ai_illustration._ascii(name or "")) if len(w) >= 4]
    return max(words, key=len) if words else ai_illustration._ascii(name or "").strip()


def _match_rss_entries() -> list:
    """Türkçe 1./2. kademe RSS kayıtları (tur başına bir kez çekilir): [{title, summary, link, source, image_url, pub_ts}]."""
    if _MATCH_RSS_CACHE:
        return _MATCH_RSS_CACHE
    for src in RSS_SOURCES:
        if src.get("lang") != "tr" or src.get("tier", 2) not in (1, 2):
            continue
        try:
            feed = feedparser.parse(src["url"])
        except Exception as exc:
            print(f"RSS hatası ({src['source']}): {exc}")
            continue
        for entry in (getattr(feed, "entries", None) or [])[:40]:
            pt = entry.get("published_parsed") or entry.get("updated_parsed")
            try:
                pub_ts = time.mktime(pt) if pt else 0.0
            except Exception:
                pub_ts = 0.0
            _MATCH_RSS_CACHE.append({
                "title": clean_title(clean_html(entry.get("title", ""))),
                "summary": clean_html(entry.get("summary") or entry.get("description") or ""),
                "link": (entry.get("link") or "").strip(), "source": src["source"],
                "image_url": extract_rss_image_url(entry), "pub_ts": pub_ts})
    return _MATCH_RSS_CACHE


def find_match_articles(ev: dict, home_tr: str, away_tr: str, limit: int = 3) -> list:
    """Bu maçı anlatan güncel haberler: başlık/özette iki takım da geçer, maç başladıktan sonra (en çok 36 sa)
    yayımlanmış; beIN/Digiturk/DAZN ve MEDIA_BLOCKLIST_SOURCES kaynakları dışarıda. Yeniden eskiye."""
    toks = [_team_token(home_tr), _team_token(away_tr)]
    start = float(ev.get("start_ts") or 0)
    out = []
    for a in _match_rss_entries():
        text = ai_illustration._ascii(f"{a['title']} {a['summary']}")
        if not all(t and t in text for t in toks):
            continue
        if start and a["pub_ts"] and not (start <= a["pub_ts"] <= start + 36 * 3600):
            continue
        if _publisher_video_blocked(a["source"], a["link"], a["image_url"]) or _media_blocked_for_source(a):
            continue
        out.append(a)
    out.sort(key=lambda a: -a["pub_ts"])
    return out[:limit]


def collect_match_photos(ev: dict, home_tr: str, away_tr: str, work: Path, max_photos: int = 8) -> list:
    """Maç haberlerinin fotoğrafları (haber görseli + sayfadaki ek fotoğraflar), benzerleri elenmiş."""
    arts = find_match_articles(ev, home_tr, away_tr)
    print(f"Maç fotoğrafı için {len(arts)} haber bulundu: " + "; ".join(f"{a['source']}: {a['title'][:50]}" for a in arts))
    got, hashes = [], []
    for k, a in enumerate(arts):
        if len(got) >= max_photos:
            break
        for p in collect_article_photos(a, [], work / f"art_{k}", max_photos=4):
            if _publisher_video_blocked(str(p)):
                continue
            hh = _ahash(p)
            if hh is None or any(bin(hh ^ o).count("1") <= 6 for o in hashes):
                continue
            hashes.append(hh)
            got.append(p)
            if len(got) >= max_photos:
                break
    return got


def _dryrun_drawing_debug(pairs: list, audit_log: list, src_verdicts: list) -> None:
    """Deneme modunda önce/sonra karşılaştırmasını (onaylı ve reddedilen tüm çizimler, karar yazılı) ve denetçi
    kararlarını dryrun_out'a yazar (yayın yok)."""
    if not DRY_RUN:
        return
    try:
        out = Path("dryrun_out")
        out.mkdir(exist_ok=True)
        tag = time.strftime("%H%M%S")
        (out / f"cizim_denetcisi_{tag}.json").write_text(
            json.dumps({"kaynak_fotograflar": src_verdicts, "cizimler": audit_log}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        rows = [r for r in audit_log if r.get("src") and r.get("out") and Path(r["out"]).exists()]
        if not rows:
            rows = [{"src": str(s_), "out": str(d), "approve": True, "issues": []} for d, s_ in pairs]
        if not rows:
            return
        cw = 540
        sheet = Image.new("RGB", (cw * 2, (cw + 70) * len(rows)), (9, 14, 28))
        d = ImageDraw.Draw(sheet)
        f = ai_illustration._font(22)
        for i, r in enumerate(rows):
            y = i * (cw + 70)
            for j, path in enumerate((r["src"], r["out"])):
                with Image.open(path) as im:
                    sheet.paste(ImageOps.fit(im.convert("RGB"), (cw, cw), Image.LANCZOS), (j * cw, y))
            verdict = ("ONAY" if r.get("approve") else "RED: " + "; ".join(r.get("issues") or []))[:95]
            d.text((12, y + cw + 10), f"{Path(r['out']).name}  {verdict}", font=f,
                   fill=(120, 230, 140) if r.get("approve") else (255, 120, 120))
        sheet.save(out / f"cizim_once_sonra_{tag}.jpg", "JPEG", quality=85)
    except Exception as exc:
        print(f"Deneme çıktısı (önce/sonra) yazılamadı: {exc}")


def build_match_drawing_reel(ev: dict, home_tr: str, away_tr: str, goals: list, accent, data: dict,
                             final_card: Path | None = None, caps_override: list | None = None) -> bool:
    """Maç sonu Reels'i: maçın gerçek fotoğraflarındaki pozisyonlar çizime çevrilir (FLUX.2, yüzsüz figürler),
    her kare Çizim Denetçisi'nden (Gemini Vision) geçer, başlıklar maç verisinden (gol dakikası, atan oyuncu, skor).
    Son kare maç sonu kartıdır. Kaynak foto Defne'den geçmezse, onaylı çizim 2'den azsa ya da CF/Gemini anahtarı
    yoksa False (çağıran maç akışı videosuna döner). Onaylanmayan çizim asla Reels'e girmez."""
    try:
        if not ai_illustration.enabled() or not os.environ.get("GEMINI_API_KEY", "").strip():
            return False
        import cizim_denetcisi
        work = MATCH_DRAWING_WORK
        photos = collect_match_photos(ev, home_tr, away_tr, work)
        if len(photos) < 2:
            print(f"Maç sonu çizimi: yeterli maç fotoğrafı yok ({len(photos)}).")
            return False
        verdicts = cizim_denetcisi.review_source_photos(
            photos, f"{home_tr} {ev.get('home_score')}-{ev.get('away_score')} {away_tr}")
        src_log = [{"file": p.name, **v} for p, v in zip(photos, verdicts)]
        for row in src_log:
            print(f"Defne (kaynak foto): {row['file']} {'UYGUN' if row['ok'] else 'RED'} {row.get('reason', '')}")
        good = [p for p, v in zip(photos, verdicts) if v.get("ok")][:5]
        if len(good) < 2:
            _dryrun_drawing_debug([], [], src_log)
            print("Maç sonu çizimi: gerçek maç fotoğrafı 2'den az, maç akışı videosuna dönülüyor.")
            return False
        # caps_override: gol verisi olmayan Kupa maçında skor başlıkları (son başlıklar korunur)
        n_goal_caps = len(caps_override) if caps_override else \
            len(ai_illustration.match_captions(goals, ev.get("home_score"), ev.get("away_score"), 4))
        want = max(2, min(4, n_goal_caps))
        if ai_illustration.quota_remaining(data) < want:
            print("Yapay zekâ çizim günlük kotası yetersiz.")
            return False
        audit_log: list = []
        pairs = ai_illustration.generate_photo_drawings(good, f"{home_tr} {away_tr}", work, data,
                                                        audit_log=audit_log, max_out=want)
        _dryrun_drawing_debug(pairs, audit_log, src_log)
        caps = (caps_override[-len(pairs):] if pairs else []) if caps_override else \
            ai_illustration.match_captions(goals, ev.get("home_score"), ev.get("away_score"), len(pairs))
        if len(pairs) < 2 or len(caps) < 2:
            print(f"Maç sonu çizimi: denetçinin onayladığı çizim yetersiz ({len(pairs)}).")
            return False
        imgs = [d for d, _src in pairs][:len(caps)]
        generate_sports_music(BED_WAV, duration_sec=14.0)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(BED_WAV),
            "-af", "acompressor=threshold=-16dB:ratio=3,volume=0.95,afade=t=in:ss=0:d=0.4,afade=t=out:st=13.00:d=1.0",
            "-c:a", "aac", "-b:a", "128k", str(MUSIC_M4A),
        ], check=True)
        video_reels.real_music(MUSIC_M4A, 14.0, data, "sport")
        ai_illustration.build_grid_reel(imgs, caps, OUTPUT_REEL, 14.0, MUSIC_M4A,
                                        brand_text="MAÇ SONU", accent=accent, work_dir=work,
                                        final_image=final_card if final_card and Path(final_card).exists() else None,
                                        min_images=2, logos=takim_logo.pair(ev["home"], ev["away"]) or ())
        print(f"Maç sonu çizim Reels'i hazır: {len(imgs)} onaylı çizim + maç sonu kartı ({', '.join(caps)}).")
        return True
    except Exception as exc:
        print(f"Maç sonu çizim Reels'i üretilemedi, maç akışı videosuna dönülüyor: {ai_illustration._redact(exc)}")
        return False


def _match_reel_to_shorts(title: str, kind: str, key: str, home_tr: str = "", away_tr: str = "",
                          tespit: str = "") -> None:
    """Instagram'da yayınlanan maç sonu Reels'ini YouTube Shorts'a sıraya koyar (yükleme tur sonunda,
    youtube_mac_sonu.flush). YouTube kapalıysa ya da anahtar yoksa eski elle deneme: video Telegram'a gider."""
    head, sep, rest = _last_reel_caption.partition("\n\n")  # tespit cümlesi yalnız YouTube açıklamasına girer
    desc = f"{head}\n\n{tespit}{sep}{rest}" if tespit else _last_reel_caption
    if youtube_mac_sonu.queue(OUTPUT_REEL, title, desc, key, kind, tags=[home_tr, away_tr]):
        return
    shorts_telegram.send_reel_for_shorts(OUTPUT_REEL, title, kind)


def _goal_model_to_shorts(now_tr: datetime, res: dict, ev: dict) -> None:
    """Karışım denemesi haftasında (shorts_siralama) maket gol Reels'i YouTube Shorts'a da sıraya girer."""
    if not shorts_siralama.trial_active(now_tr):
        return
    youtube_mac_sonu.queue(OUTPUT_REEL, res["title"], _last_reel_caption,
                           f"maket|{ev.get('tr_date', '')}|{ev['home']}|{ev['away']}", "goal_model")


MATCH_STORY_VIDEO = Path("mac_sonu_story.mp4")
MATCH_STORY_FRAME = Path("mac_sonu_story.jpg")
_match_story_ready = False   # bu maçın videosu Story için de hazır


def _render_match_video(ev: dict, competition: str, home_tr: str, away_tr: str, goals: list, stats: list, accent,
                        day: str, data: dict) -> dict | None:
    """Animasyonlu maç sonu videosu (mac_sonu_video.py): gönderi için OUTPUT_REEL, aynı görüntüden açıklamasız
    Story için sentez müzikli eşi (atıf gerektiren müzik Story'ye konmaz). Üretilemezse None."""
    global _match_story_ready
    _match_story_ready = False
    try:
        import sports_cards
        cup = not ev.get("id")
        details = mackolik_details(ev) if cup else []
        duration = mac_sonu_video.duration_for(goals, stats, details)
        res = video_reels.render_data_reel(
            mac_sonu_hf.render, OUTPUT_REEL, data=data, profile="sport", synth_wav_fn=_video_synth_wav,
            duration=duration, home=home_tr, away=away_tr, home_score=ev["home_score"], away_score=ev["away_score"],
            competition=competition, goals=goals, brand=dict(SPORT_VIDEO_BRAND, accent=accent),
            home_color=ev.get("home_color") or None, away_color=ev.get("away_color") or None, date_str=day,
            source_note="Veri: Maçkolik, beIN" if cup else "Veri: ESPN", stats=stats,
            logos=takim_logo.pair(ev["home"], ev["away"]), details=details,
            verdict=sports_cards.result_verdict(home_tr, away_tr, int(ev["home_score"]), int(ev["away_score"]),
                                                ev.get("pen")),
            final_frame=MATCH_STORY_FRAME)
    except Exception as exc:
        print(f"::warning::Maç sonu videosu üretilemedi: {exc}")
        return None
    if res:
        try:
            wav = video_reels.WORK_DIR / "mac_sonu_sentez.wav"
            _video_synth_wav(wav, duration)
            video_reels.add_sfx(wav)
            video_reels.mux_music(video_reels.WORK_DIR / "data_silent.mp4", wav, MATCH_STORY_VIDEO, duration)
            _match_story_ready = True
        except Exception as exc:
            print(f"::warning::Maç sonu Story videosu hazırlanamadı, sabit görselle devam: {exc}")
    return res


def _publish_match_end_reel(ev: dict, lg: str, lg_label: str, home_tr: str, away_tr: str, goals: list, stats: list,
                            accent, date_str: str, caption: str, data: dict, caps_override: list | None = None):
    """Büyük kulüp maç sonucunu maç akışı videosu (Reels) olarak yayınlar. Dönen: yayın sonucu (truthy/False) ya da
    video üretilemediyse None (çağıran kart Post'una döner).
    Önce gerçek pozisyon çizimli Reels denenir (Çizim Denetçisi onaylı; kapalı), olmazsa animasyonlu maç sonu videosu
    (mac_sonu_video.py)."""
    key = f"{ev['tr_date']}|{lg}|{ev['home']}|{ev['away']}"
    tespit = shorts_tespit.match_end(home_tr, away_tr, ev.get("home_score"), ev.get("away_score"), goals)
    cover = {"title": f"{home_tr} {ev.get('home_score')}-{ev.get('away_score')} {away_tr}", "chip": "MAÇ SONU",
             "logos": takim_logo.pair(ev["home"], ev["away"])}
    if build_match_drawing_reel(ev, home_tr, away_tr, goals, accent, data, final_card=POST_IMAGE,
                                caps_override=caps_override):
        if key not in data.get("video_matches_done", []):
            data["video_matches_done"] = (data.get("video_matches_done", []) + [key])[-60:]
        ok = publish_reel(push_reel_to_github(), caption, cover=cover)
        if ok:
            _match_reel_to_shorts(
                f"{home_tr} {ev['home_score']}-{ev['away_score']} {away_tr} | Maç Sonu ({lg_label.title()})",
                "match_end", key, home_tr, away_tr, tespit)
        return ok
    lg_title = next((t for _s, l, _lab, t in VIDEO_MATCH_LEAGUES if l == lg), lg_label)
    res = _render_match_video(ev, lg_title, home_tr, away_tr, goals, stats, accent, date_str[:10], data)
    if not res:
        print("Maç sonu videosu üretilemedi, kart Post'una dönülüyor.")
        return None
    key = f"{ev['tr_date']}|{lg}|{ev['home']}|{ev['away']}"
    # Ayrı "maç akışı" özel videosu aynı maçı ikinci kez paylaşmasın
    if key not in data.get("video_matches_done", []):
        data["video_matches_done"] = (data.get("video_matches_done", []) + [key])[-60:]
    ok = publish_reel(push_reel_to_github(), video_reels.append_credit(caption, res.get("credit", "")), cover=cover)
    if ok:
        video_reels.record_licenses(data, res.get("records", []), f"maç sonu {home_tr}-{away_tr}")
        _match_reel_to_shorts(
            f"{home_tr} {ev['home_score']}-{ev['away_score']} {away_tr} | Maç Sonu ({lg_title})",
            "match_end", key, home_tr, away_tr, tespit)
    return ok


def _norm_key(key: str) -> str:
    """Takım adı yazımı değişse de (Genclerbirli/Gençlerbirliği, Besiktas/Beşiktaş) aynı anahtar çıkar."""
    return tr_names.norm_key(key)


def try_instant_big_club_score_card(now_tr: datetime, data: dict, date_str: str) -> bool:
    """Galatasaray, Fenerbahçe, Beşiktaş ve Trabzonspor'un yeni biten maçını gerçek istatistiklerle yayınlar.
    Diğer maçlar tek tek paylaşılmaz, "Gecenin Sonuçları"nda çıkar (kullanıcı isteği 22.12.2026)."""
    _ARMED_SPECIAL.clear()  # maç sonucu kartı rate-limitte "yapıldı" sayılmaz: soğuma sonrası yeniden denenir
    today_key = now_tr.strftime("%Y-%m-%d")
    today_espn = now_tr.strftime("%Y%m%d")
    yest_espn = (now_tr - timedelta(days=1)).strftime("%Y%m%d")
    posted_scores = {_norm_key(k) for k in data.get("posted_scores", [])}
    _orig_date_str = date_str
    target_leagues = [
        ("soccer", "tur.1", "SÜPER LİG"),
        ("soccer", "uefa.champions", "ŞAMPİYONLAR LİGİ"),
        ("soccer", "uefa.europa", "AVRUPA LİGİ"),
        ("soccer", "uefa.europa.conf", "KONFERANS LİGİ"),
        ("mackolik", "Türkiye Kupası", "ZİRAAT TÜRKİYE KUPASI"),
        ("mackolik", "TFF Süper Kupa", "TFF SÜPER KUPA"),
    ]
    cup_events = _cup_score_events(now_tr)
    for sport, lg, lg_base in target_leagues:
        # Bugün + dün: gece yarısını aşan ya da Meta soğuması/gece sessizliği yüzünden bekleyen sonuç kaybolmasın
        if sport == "mackolik":
            _evs = cup_events.get(lg, [])
        else:
            _evs = fetch_espn_scoreboard(sport, lg, today_espn)
            _seen_ids = {e.get("id") for e in _evs}
            _evs += [e for e in fetch_espn_scoreboard(sport, lg, yest_espn) if e.get("id") not in _seen_ids]
        for ev in _evs:
            if ev["state"] != "post" or not ev.get("tr_date"):
                continue
            if not _result_window_ok(ev, now_tr):
                continue
            if not gecenin_sonuclari.is_big4(f"{ev['home']} {ev['away']}"):
                continue
            score_key = f"{ev['tr_date']}|{lg}|{ev['home']}|{ev['away']}"  # maçın kendi günü: tek seferlik anahtar
            if _norm_key(score_key) in posted_scores:
                continue
            if sport == "mackolik":
                ev = bein_enrich_cup_event(ev)
            lg_label = lg_base + (f" • {ev['note']}" if ev.get("note") else "")
            date_str = _orig_date_str
            if ev["tr_date"] != today_key:  # ertesi sabah paylaşılan sonuç: kartta maçın tarihi yazar
                _d = datetime.strptime(ev["tr_date"], "%Y-%m-%d")
                date_str = f"{_d:%d.%m.%Y}" + date_str[10:]
            home_tr = normalize_tr_sports_name(ev["home"])
            away_tr = normalize_tr_sports_name(ev["away"])
            headline = f"{home_tr} {ev['home_score']} - {ev['away_score']} {away_tr}"
            accent = get_dynamic_accent(lg_base, headline)

            # Gerçek veri: gol dakikaları (scoreboard) + maç istatistikleri (ESPN summary, ev sahibi önce)
            goals = []
            for g in (ev.get("goals") or []):
                if not g.get("player"):
                    continue
                goals.append({"minute": g.get("minute", ""), "player": g["player"],
                              "side": "home" if g.get("team_id") == ev.get("home_id") else "away",
                              "tag": " (k.k.)" if g.get("own_goal") else (" (pen.)" if g.get("penalty") else "")})
            stats = fetch_match_stats(sport, lg, ev.get("id", ""), ev.get("home_id", ""))
            details = mackolik_details(ev) if sport == "mackolik" else []
            import sports_cards
            # Ayrıntı satırları penaltıyı da yazar: kart başlığında tekrar etmesin
            sports_cards.build_match_result_card(home_tr, away_tr, ev["home_score"], ev["away_score"],
                                                 lg_base if details else lg_label,
                                                 date_str, POST_IMAGE, goals=goals, stats=stats, accent=accent,
                                                 logos=takim_logo.pair(ev["home"], ev["away"]), pen=ev.get("pen"),
                                                 details=details)
            hashtag_lg = re.sub(r"[^a-zçğıöşü0-9]", "", tr_names.tr_lower(lg_base))
            goal_txt = ", ".join(f"{g['minute']} {g['player']}" for g in goals)
            detail_txt = "".join(f"{k}: {v}\n" for k, v in details if k not in ("Maç sonu", "Penaltılar"))  # penaltı başlıkta
            caption = sanitize_and_validate_caption(
                f"MS | {home_tr} {ev['home_score']}-{ev['away_score']} {away_tr} ({lg_label})\n\n"
                + (f"Goller: {goal_txt}\n\n" if goal_txt else "")
                + hat_trick_line(goals)
                + (detail_txt + "\n" if detail_txt else "")
                + "Maçın öne çıkan ismi ve kırılma anı sence neydi? Yorumlarda paylaş.\n\n"
                f"@mansetotesispor\n#maçsonucu #{hashtag_lg} #futbol #ManşetÖtesiSpor"
            )
            # Maç sonu artık videolu Reels (Reels daha çok etkileşim alıyor): skor sayacı gol dakikalarında artar,
            # golcüler ve istatistikler ekranda kalır. Tek paylaşım: video üretilemezse eski kart Post'u yayınlanır.
            # Sayaç "posts" (yerini aldığı paylaşım; tempo değişmez). Aynı maçın ayrı "maç akışı" videosu çıkmaz.
            # Kupa maçında gol verisi yok: akış videosu anlamsız kalır. Maç haberlerinin fotoğraflarından çizim Reels'i
            # (skor başlıklarıyla, Defne denetimli) denenir, olmazsa sonuç kartı Post'u çıkar
            # Acil ve normal tur aynı maçı aynı anda işleyebilir: kapı, diğer şeridin kaydını görünce durdurur
            acil.claim("posted_scores", score_key, _norm_key)
            if sport == "mackolik":
                post_ok = _publish_match_end_reel(ev, lg, lg_label, home_tr, away_tr, goals, stats, accent, date_str,
                                                  caption, data,
                                                  caps_override=None if goals else mackolik_drawing_caps(ev, lg_base))
            else:
                post_ok = _publish_match_end_reel(ev, lg, lg_label, home_tr, away_tr, goals, stats, accent, date_str,
                                                  caption, data)
            if post_ok is None:
                post_ok = publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
                if not post_ok and _feed_paused() and not acil.duplicate():
                    # Akış duraklatılmış ve kart yayınlanamadı: 'paylaşıldı' sayılmaz, sonra yeniden denenir
                    print(f"Akış duraklatıldı: maç sonucu bekletiliyor ({headline}).")
                    acil.claim()
                    continue
            # Kayıt diğer şeritten geldiyse Story de çıkmaz; bizim kartımız çıktıysa Story kendi eşidir
            taken = acil.duplicate()
            if post_ok or taken:
                acil.claim()
            if not post_ok and taken:  # aynı sonucu diğer şerit az önce paylaştı: Story'si de çıkmasın
                if score_key not in data.setdefault("posted_scores", []):
                    data["posted_scores"].append(score_key)
                save_posted(data)
                continue
            if post_ok:
                # Story adımı Instagram hatasıyla çıkış yapsa bile maç tekrar paylaşılmasın: hemen kaydet
                data.setdefault("posted_scores", []).append(score_key)
                (data.get("score_retries") or {}).pop(score_key, None)
                _quiz_score(data, home_tr, away_tr, ev, lg_label)
                data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
                save_posted(data)
            if _match_story_ready:  # Story de aynı animasyonlu video; sabit yedeği videonun son karesi
                shutil.copyfile(MATCH_STORY_FRAME, STORY_IMAGE)
                story_url = upload_to_imgbb(STORY_IMAGE)
                _STORY_CLIPS[story_url] = (MATCH_STORY_VIDEO, STORY_IMAGE)
            else:
                story_from_post(POST_IMAGE, STORY_IMAGE, post_live=bool(post_ok),
                                note="MAÇ SONUCU • YENİ PAYLAŞIM" if post_ok else "MAÇ SONUCU")
                story_url = upload_to_imgbb(STORY_IMAGE)
            story_ok = publish_story(story_url)
            acil.claim()
            if story_ok:
                data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            if not (post_ok or story_ok) and acil.duplicate():  # kart engellendi, sonucu diğer şerit Story'de gösterdi
                if score_key not in data.setdefault("posted_scores", []):
                    data["posted_scores"].append(score_key)
                save_posted(data)
                continue
            if not (post_ok or story_ok):
                # Kurul reddetti / yayınlanamadı: "paylaşıldı" sayma, sonraki turlarda en fazla 3 kez yeniden dene
                retries = data.setdefault("score_retries", {})
                retries[score_key] = retries.get(score_key, 0) + 1
                if retries[score_key] < 3:
                    print(f"::warning::Maç sonucu yayınlanamadı ({retries[score_key]}/3), sonraki turda tekrar denenecek: {headline}")
                    save_posted(data)
                    continue
                print(f"::warning::Maç sonucu 3 denemede yayınlanamadı, bırakılıyor: {headline}")
            if score_key not in data.setdefault("posted_scores", []):
                data["posted_scores"].append(score_key)
            if story_ok:
                (data.get("score_retries") or {}).pop(score_key, None)
            save_posted(data)
            write_step_summary("REELS/POST+STORY - ANLIK SKOR", headline, lg_label)
            return True
    return False



def fetch_article_image_with_backup(article: dict, out_img: Path, backup_articles: list | None = None) -> bool:
    """Ana haber görseli indirilemez veya reddedilirse aynı konudaki yedek haberlerin fotoğrafını dener."""
    if fetch_article_image(article, out_img):
        foto_buyut.prefer_large(out_img, kisi_foto.borrowable(article, foto_uygunluk.related_same_story(article, backup_articles or [])),
                                fetch_article_image)
        return True
    if not backup_articles:
        return _unsplash_fallback_image(article, out_img)
    for b in kisi_foto.borrowable(article, foto_uygunluk.related_same_story(article, backup_articles)):
        print(f"Yedek haber görseli deneniyor ({b.get('source', '')}): {b.get('title', '')[:60]}")
        if fetch_article_image(b, out_img):
            return True
    return _unsplash_fallback_image(article, out_img)


def _stock_photo_fits(article: dict, out_img: Path, rec: dict) -> bool:
    """Temsili stok fotoğraf da habere uymalı; uymazsa atfı silinir ve sıradaki yedeğe (tasarım) geçilir."""
    import video_reels as _vr
    ok, why = gorsel_secimi.check_photo(out_img, article, requests)
    if not ok:
        print(f"Temsili fotoğraf kullanılmadı ({why})")
        if rec in _vr.PENDING_LICENSES:
            _vr.PENDING_LICENSES.remove(rec)
    return ok


def _unsplash_fallback_image(article: dict, out_img: Path) -> bool:
    """Haberin ve yedek haberlerin fotoğrafı yoksa/kalitesizse Unsplash'ten konuya uygun yüksek çözünürlüklü
    temsili fotoğraf (UNSPLASH_ACCESS_KEY varsa). Ölüm/afet/suç gibi hassas haberde temsili fotoğraf yanıltıcı
    olur: kullanılmaz. Fotoğrafçı atfı açıklamada (Unsplash API kuralı)."""
    try:
        import video_reels as _vr
        text = f"{article.get('title', '')} {article.get('summary', '')}".lower()
        if _SPORT_STOCK_SENSITIVE_RE.search(text) or names_specific_subject(article):
            return False  # temsili foto belirli kişi/kulüp haberinde yanıltıcı
        rec = _vr.fetch_unsplash_photo(pick_pixabay_queries(article), out_img)
        return rec is not None and _stock_photo_fits(article, out_img, rec)
    except Exception as exc:
        print(f"Unsplash yedeği atlandı: {exc}")
        return False

def download_pixabay_video(article: dict, out_mp4: Path) -> bool:
    if not PIXABAY_API_KEY:
        return False
    queries = pick_pixabay_queries(article)
    for q in queries:
        try:
            r = requests.get(
                "https://pixabay.com/api/videos/",
                params={
                    "key": PIXABAY_API_KEY,
                    "q": q,
                    "category": "sports",
                    "per_page": 10,
                    "safesearch": "true",
                },
                timeout=20,
            )
            if r.status_code != 200:
                continue
            hits = r.json().get("hits", [])
            valid_hits = []
            for hit in hits:
                tags = (hit.get("tags") or "").lower()
                if any(bad in tags for bad in PIXABAY_FORBIDDEN_TAGS):
                    continue
                if any(good in tags for good in PIXABAY_SPORTS_TAGS):
                    valid_hits.append(hit)
            pool = valid_hits or [
                h for h in hits if not any(bad in (h.get("tags") or "").lower() for bad in PIXABAY_FORBIDDEN_TAGS)
            ]
            if not pool:
                continue
            hit = random.choice(pool)
            videos = hit.get("videos", {})
            vid_url = (videos.get("medium") or videos.get("small") or {}).get("url")
            if not vid_url:
                continue
            vid_resp = requests.get(vid_url, timeout=45)
            if vid_resp.status_code == 200 and len(vid_resp.content) > 50_000:
                out_mp4.write_bytes(vid_resp.content)
                return True
        except Exception as exc:
            print(f"Pixabay video indirme uyarısı ({q}): {exc}")
    return False


# ==========================================================
# 4 FARKLI DİNAMİK SPOR MÜZİĞİ STİLİ (DAVUL + BAS + RİTİM)
# ==========================================================
def generate_sports_music(out_wav: Path, duration_sec: float = REEL_DURATION_SEC, sample_rate: int = 22050):
    style = random.choice(["stadium_anthem", "electronic_pulse", "derby_tension", "trap_beat"])
    total_samples = int(duration_sec * sample_rate)
    rng = random.Random(int(time.time()))

    if style == "stadium_anthem":
        bpm, base_notes = 122.0, [146.83, 174.61, 196.00, 164.81]
    elif style == "electronic_pulse":
        bpm, base_notes = 128.0, [130.81, 155.56, 174.61, 196.00]
    elif style == "derby_tension":
        bpm, base_notes = 112.0, [110.00, 116.54, 130.81, 123.47]
    else:  # trap_beat
        bpm, base_notes = 136.0, [98.00, 116.54, 130.81, 110.00]

    beat_len = 60.0 / bpm
    sixteenth = beat_len / 4.0

    with wave.open(str(out_wav), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(total_samples):
            t = i / sample_rate
            beat_idx = int(t / beat_len)
            step_idx = int(t / sixteenth) % 16
            bar_idx = (beat_idx // 4) % len(base_notes)
            root = base_notes[bar_idx]

            # Kick drum (güçlü vuruşlar)
            in_beat = (t % beat_len)
            kick = 0.0
            if step_idx % 4 == 0 or (style == "trap_beat" and step_idx in (0, 6, 10)):
                step_t = t % sixteenth
                kick_freq = 135.0 * math.exp(-step_t * 28.0) + 48.0
                kick = math.sin(2 * math.pi * kick_freq * step_t) * math.exp(-step_t * 14.0) * 0.42

            # Snare / clap (2. ve 4. vuruşta)
            snare = 0.0
            if step_idx in (4, 12):
                step_t = t % sixteenth
                noise = rng.uniform(-1.0, 1.0)
                snare = noise * math.exp(-step_t * 24.0) * 0.25

            # Hi-hat ritmi
            hat = 0.0
            if step_idx % 2 == 1 or (style == "trap_beat" and step_idx in (13, 14, 15)):
                step_t = t % sixteenth
                hat = rng.uniform(-1.0, 1.0) * math.exp(-step_t * 55.0) * 0.10

            # Enerjik bas + arpej synth
            arp_mult = [1.0, 1.5, 2.0, 1.25][step_idx % 4]
            bass = math.sin(2 * math.pi * (root * 0.5) * t) * 0.20 + math.sin(2 * math.pi * root * t) * 0.10
            lead_env = math.exp(-((t % sixteenth) * 8.0))
            lead = (
                math.sin(2 * math.pi * (root * 2.0 * arp_mult) * t)
                + 0.4 * math.sin(2 * math.pi * (root * 4.0 * arp_mult) * t)
            ) * lead_env * 0.12

            val = max(-0.95, min(0.95, kick + snare + hat + bass + lead))
            frames.extend(struct.pack("<h", int(val * 16000)))
        wf.writeframes(bytes(frames))
    print(f"Reels müzik stili oluşturuldu: {style} ({bpm:.0f} BPM)")



def motion_crop(motion: str, frame_no: int, frames_cnt: int, fx: float = 0.5, fy: float = 0.5) -> tuple[float, float, float]:
    """zoompan ifadelerinin o karede gösterdiği bölge: (sol, üst, boyut), kaynağın 0-1 oranı. ffmpeg'e verilen
    zoom/pan formülleriyle birebir aynı tutulmalı (kare doğrulaması buna göre kıyaslar)."""
    n = max(0, frame_no)
    if motion == "zoom_out":
        z = max(1.16 - 0.0007 * max(0, n - 1), 1.0)
    elif motion in ("pan_left", "pan_right"):
        z = 1.12
    else:
        z = min(1.0 + 0.0008 * (n + 1), 1.12)
    size, room = 1.0 / z, 1.0 - 1.0 / z
    top = max(0.0, min(room, fy - size / 2))
    if motion == "pan_left":
        left = room * (1 - n / frames_cnt)
    elif motion == "pan_right":
        left = room * (n / frames_cnt)
    else:
        left = max(0.0, min(room, fx - size / 2))
    return max(0.0, left), top, size


def reel_video_matches_source(video_path: Path, bg_path: Path, times: tuple = (0.1, 1.0), max_diff: float = 28.0,
                              crop_fn=None) -> tuple[bool, str]:
    """Üretilen Reels mp4'ünden kare çıkarıp (1) temiz arka planla kıyaslar (ffmpeg kodlama hatası),
    (2) fotoğraf bölgesinde dijital kar/gürültü arar (kaynak çözme hatası). Yalnızca Pillow kullanır."""
    # Kamera hareketi (zoom/pan) kareyi kaynaktan kaydırır: crop_fn(kare_no) o karede görünmesi gereken bölgeyi verir ve
    # kaynak aynı bölgeden kırpılıp kıyaslanır. Eskiden kırpılmamış kaynakla kıyaslanıyor, sağlam hareketli Reels'lerin
    # çoğu (22.12.2026'da 15 turun 10'u) sahte "BOZUK" alarmıyla sabit fotoğrafa düşüyordu.
    try:
        from PIL import ImageChops, ImageStat, ImageFilter, ImageOps
        tmp = Path("reel_check_frame.png")
        with Image.open(bg_path) as ref_im:
            full_ref = ImageOps.fit(ref_im.convert("RGB"), (1080, 1920), method=Image.Resampling.BILINEAR)
        worst = 0.0
        for ts in times:
            ref_rgb = full_ref
            if crop_fn is not None:
                left, top, size = crop_fn(int(round(ts * 25)))
                ref_rgb = full_ref.resize((1080, 1920), Image.Resampling.BILINEAR,
                                          box=(left * 1080, top * 1920, (left + size) * 1080, (top + size) * 1920))
            ref = ref_rgb.resize((108, 192), Image.Resampling.BOX).crop((0, 35, 108, 90)).filter(ImageFilter.GaussianBlur(2))
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{ts}", "-i", str(video_path), "-frames:v", "1", str(tmp)],
                           check=True, timeout=60)
            with Image.open(tmp) as fr:
                frame = fr.convert("RGB")
            got = frame.resize((108, 192), Image.Resampling.BOX).crop((0, 35, 108, 90)).filter(ImageFilter.GaussianBlur(2))
            worst = max(worst, sum(ImageStat.Stat(ImageChops.difference(ref, got)).mean) / 3)
            _noisy, _nwhy = image_has_color_noise(frame.crop((0, 340, frame.width, 900)))
            if _noisy:
                # Sarı forma/neon gibi doğal olarak doygun fotoğraflar sahte alarm verir: aynı bölge kaynak arka planda
                # da aynı ölçüde "gürültülü" ise bu kodlama hatası değil fotoğrafın kendisidir.
                _ref_noisy, _ = image_has_color_noise(ref_rgb.crop((0, 340, ref_rgb.width, 900)))
                if _ref_noisy:
                    print(f"Reels kare doğrulaması: doygun fotoğraf (kaynak da aynı), gürültü sayılmadı ({_nwhy}).")
                else:
                    tmp.unlink(missing_ok=True)
                    return False, f"karede_{_nwhy}"
        tmp.unlink(missing_ok=True)
        return worst <= max_diff, f"kare_farki={worst:.1f}"
    except Exception as exc:
        print(f"Reels kare doğrulaması yapılamadı ({exc}); kontrol atlandı.")
        return True, "kontrol_yok"


def compose_framed_reel_bg(src_img_path: Path, out_bg_path: Path, accent: tuple = (214, 31, 38), check_noise: bool = True) -> bool:
    """Modern dergi/haber sayfası (BBC Türkçe / Bloomberg / Pusholder tarzı) tam genişlikli Reels/Story arka planı:
    üstte tam enli, yüz-duyarlı (üst odaklı) keskin fotoğraf, altta pürüzsüz geçişle koyu editoryal panel."""
    try:
        from PIL import ImageOps, ImageEnhance, ImageFilter
        W, H = 1080, 1920
        hero_h = 980  # Üst %51 temiz tam genişlik fotoğraf

        base = Image.new("RGBA", (W, H), (7, 11, 20, 255))

        # Kaynağın (iyileştirmeden önceki) aynı kırpımı: gürültü kontrolü buna göre GÖRELİ yapılır
        with Image.open(src_img_path) as raw0:
            im0 = ImageOps.exif_transpose(raw0).convert("RGB")
        ref_hero = ImageOps.fit(im0, (W, hero_h), method=Image.Resampling.BILINEAR, centering=(0.5, 0.25))
        enhance_image_to_hd(src_img_path, min_w=1280, min_h=720)
        with Image.open(src_img_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
        # Tam genişlikte, kafa/yüz kesmeyen üst-orta odaklı (0.5, 0.25) kırpma. Yatay fotoğrafı (ör. 1280x720)
        # 1080x980'e doldurmak ~1,4 kat büyütme ve yanları kesmek demek, sonuç bulanık/kırçıllı: o durumda fotoğraf
        # kendi oranında tam genişlikte (küçültülerek, keskin) gösterilir, üst/alt boşluğu aynı fotoğrafın bulanık fonu doldurur.
        fill_scale = max(W / max(im.width, 1), hero_h / max(im.height, 1))
        wide = im.width >= im.height * 1.6  # 16:9: doldurmak yanlardaki kişileri keser, büyük fotoğrafta da kırpılmaz
        framed = wide or (fill_scale > 1.15 and im.width > im.height)
        if framed:
            from PIL import ImageFilter as _IF
            amb = ImageOps.fit(im, (W // 4, hero_h // 4), method=Image.Resampling.BILINEAR)
            amb = amb.filter(_IF.GaussianBlur(9)).resize((W, hero_h), Image.Resampling.BICUBIC)
            amb = ImageEnhance.Brightness(amb).enhance(0.5)
            ph = int(round(im.height * W / im.width))
            photo = im.resize((W, ph), Image.Resampling.LANCZOS)
            top = max(0, min(330, hero_h - ph - 20))  # marka şeridinin altı; fotoğrafın altı panele değmeden
            # Fotoğrafın üst/alt kenarı bulanık fona yumuşak geçsin (sert çizgi olmasın)
            edge = Image.new("L", (W, ph), 255)
            ed = ImageDraw.Draw(edge)
            fe = max(1, min(48, ph // 10))
            for i in range(fe):
                a = int(255 * (i + 1) / fe)
                ed.line([(0, i), (W, i)], fill=a)
                ed.line([(0, ph - 1 - i), (W, ph - 1 - i)], fill=a)
            amb.paste(photo, (0, top), edge)
            hero = amb
            ref_hero = hero.copy()  # gürültü kıyası aynı kompozisyon üzerinden
            print(f"Reels fotoğrafı tam genişlikte (kırpmasız, {im.width}x{im.height} → {W}x{ph}) + bulanık fon")
        else:
            hero = ImageOps.fit(im, (W, hero_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.25))
        _hero_noisy, _hero_why = image_has_color_noise(hero) if check_noise else (False, "kontrol_kapali")
        if _hero_noisy:
            # Sarı forma/neon gibi doğal olarak doygun fotoğraflar sahte alarm verir (eski hâli fotoğrafı atıp
            # Reels'i fotoğrafsız yayınlıyordu). Kaynak kırpım da aynı ölçüde "gürültülü" ise fotoğrafın kendisidir.
            _ref_noisy, _ref_why = image_has_color_noise(ref_hero)
            if _ref_noisy:
                print(f"Reels fotoğrafı doygun ama kaynak da aynı, gürültü sayılmadı ({_hero_why} / kaynak {_ref_why})")
            else:
                print(f"Reels fotoğrafı gürültülü, kare reddedildi ({_hero_why}; kaynak temiz: {_ref_why})")
                return False
        # Ek keskinleştirme yok: fotoğraf zaten HD denetiminden geçti, ikinci kez keskinleştirmek hale yapıyordu
        base.paste(hero.convert("RGBA"), (0, 0))

        # Üstte hafif rozet okunurluk gölgesi + fotoğrafın altından koyu panele kusursuz yumuşak geçiş
        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for y in range(0, 290):
            a = int(175 * (1 - y / 290) ** 1.1)
            sd.line([(0, y), (W, y)], fill=(7, 11, 20, a))
        fade_start = 860 if framed else 600  # kırpmasız fotoğrafın altı kararmasın
        for y in range(fade_start, hero_h + 2):
            t = (y - fade_start) / max((hero_h - fade_start), 1)
            a = int(255 * (t ** 1.55))
            sd.line([(0, y), (W, y)], fill=(7, 11, 20, min(255, a)))
        base = Image.alpha_composite(base, scrim)

        # Alt panelde çok hafif renkli ambiyans parlaması (modern derinlik)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([(W - 480, H - 460), (W + 240, H + 260)], fill=(*accent, 38))
        gd.ellipse([(-260, 900), (360, 1480)], fill=(30, 58, 138, 28))
        glow = glow.filter(ImageFilter.GaussianBlur(105))
        base = Image.alpha_composite(base, glow)

        # Üstte ince marka vurgu şeridi
        ImageDraw.Draw(base).rectangle([(0, 0), (W, 9)], fill=(*accent, 255))

        base.convert("RGB").save(out_bg_path, format=("PNG" if str(out_bg_path).lower().endswith(".png") else "JPEG"), **({} if str(out_bg_path).lower().endswith(".png") else kalite.JPEG))
        return True
    except Exception as exc:
        print(f"compose_framed_reel_bg uyarısı: {exc}")
        return False


def draw_date_pill(img: Image.Image, xy: tuple, text: str, font, anchor: str = "lm", pad_x: int = 16, pad_y: int = 9):
    """Tarih yazısını fotoğraf üstünde bile okunur yapar: yarı saydam koyu hap + beyaz yazı + ince kontur.
    Post/Story/Reels'te aynı görünüm için tek yerden çizilir. RGB veya RGBA görsel kabul eder (yerinde çizer)."""
    probe = ImageDraw.Draw(img)
    l, t, r, b = probe.textbbox(xy, text, font=font, anchor=anchor, stroke_width=2)
    box = [(l - pad_x, t - pad_y), (r + pad_x, b + pad_y)]
    radius = (box[1][1] - box[0][1]) // 2
    if img.mode == "RGBA":
        layer_draw = ImageDraw.Draw(img)
        layer_draw.rounded_rectangle(box, radius=radius, fill=(7, 11, 20, 175))
        layer_draw.text(xy, text, font=font, fill=(255, 255, 255, 255), anchor=anchor, stroke_width=2, stroke_fill=(7, 11, 20, 255))
        return
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle(box, radius=radius, fill=(7, 11, 20, 175))
    base = Image.alpha_composite(img.convert("RGBA"), overlay)
    ImageDraw.Draw(base).text(xy, text, font=font, fill=(255, 255, 255, 255), anchor=anchor, stroke_width=2, stroke_fill=(7, 11, 20, 255))
    img.paste(base.convert("RGB"))


def create_reel_overlay_png(category: str, title: str, summary: str, source: str, date_str: str, out_png: Path, accent: tuple = ACCENT_EMERALD):
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Metin ve tarih her zaman koyu alan üzerinde net okunur (çerçeveli foto y=345..905)
    for y in range(0, 320):
        alpha = int(170 * (1 - y / 320))
        draw.line([(0, y), (W, y)], fill=(7, 11, 22, alpha))

    font_brand = load_font(34, bold=True)
    font_meta = load_font(28, bold=False)
    font_cat = load_font(32, bold=True)
    font_title = load_font(56, bold=True)
    font_sum = load_font(34, bold=False)

    # Kategori zaten başlığın üstünde yazıyor; rozette tekrarlanmaz (RESMİ TRANSFER iki kez çıkıyor ve kutudan taşıyordu)
    badge_lbl, badge_x2 = "MÖ SPOR", 320
    draw.rounded_rectangle([(70, 250), (badge_x2, 318)], radius=10, fill=(*accent, 255))
    draw.text(((70 + badge_x2) // 2, 284), badge_lbl, font=font_brand, fill=(*text_on(accent), 255), anchor="mm")
    # Tarih yazısı fotoğraf üstünde okunsun: yarı saydam koyu hap (Post/Story ile aynı)
    draw_date_pill(img, (badge_x2 + 40, 284), date_str, font_meta)

    y_cursor = 985
    # Kategori yazısı fotoğrafın alt kenarına denk gelebiliyor (parlak/yazılı fotoğrafta okunmuyordu): koyu zemin
    cat_r = draw.textbbox((100, y_cursor + 4), category, font=font_cat)[2]
    draw.rounded_rectangle([(70, y_cursor - 6), (cat_r + 18, y_cursor + 52)], radius=10, fill=(7, 11, 20, 215))
    draw.rectangle([(70, y_cursor), (82, y_cursor + 46)], fill=(*accent, 255))
    if takim_logo.paste_row(img, takim_logo.news_logos(title, summary), W - 70, y_cursor + 14, 96) != W - 70:
        draw = ImageDraw.Draw(img)
    draw.text((100, y_cursor + 4), category, font=font_cat, fill=(*readable_on_dark(accent), 255))
    y_cursor += 68

    title_lines, title_sz, title_lh = fit_title_lines(title, 25, 5)
    for line in title_lines:
        draw.text((70, y_cursor), line, font=load_font(title_sz, bold=True), fill=(*TEXT_WHITE, 255))
        y_cursor += title_lh

    clean_sum = build_direct_card_summary(title, summary, max_chars=210, wrap_width=42, max_lines=5)
    if clean_sum:
        y_cursor += 18
        for line in textwrap.wrap(clean_sum, width=42):
            draw.text((70, y_cursor), line, font=font_sum, fill=(*TEXT_MUTED, 255))
            y_cursor += 44

    # Sayfa adı yazılmaz: Reels'te Instagram kendi menüsünü ve profil adını bunun üstüne bindiriyor (27.12.2026)
    if source and "manset" not in source.lower() and "mö spor" not in source.lower() and should_show_source("news", {"source": source}):
        draw.text((70, y_cursor + 10), f"Kaynak: {source}", font=load_font(24, bold=False), fill=(180, 194, 214, 255))
    img.save(out_png, format="PNG")
    hf_kart.register(out_png, {"intro": dikey_kart.intro(title, panel=False)})  # video üstünde kanca


class ReelImageError(RuntimeError):
    """Reels'te kullanılabilir fotoğraf/video yok veya kare bozuk: görselsiz (üstü boş) Reels yayınlanmaz, tur atlanır."""


def _render_static_photo_reel(use_bg: Path, accent_hex: str) -> tuple[bool, str]:
    """Kamera hareketi olmadan (sabit fotoğraf) Reels üretir ve kareyi doğrular. Hareketli kodlama doğrulamadan
    geçemezse (pan/zoom kareyi kaynaktan kaydırdığı için sahte alarm dahil) fotoğrafı kaybetmemek için kullanılır."""
    subprocess.run([
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(use_bg),
        "-i", str(OVERLAY_PNG),
        "-i", str(MUSIC_M4A),
        "-f", "lavfi", "-i", f"color=c={accent_hex}:s=1080x10:d={REEL_DURATION_SEC:.2f}",
        "-t", f"{REEL_DURATION_SEC:.2f}",
        "-filter_complex",
        f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=25[bg];[bg][1:v]overlay=0:0[v1];[v1][3:v]overlay=x='-W+(W*t/{REEL_DURATION_SEC:.2f})':y=H-10:shortest=1[v]",
        "-map", "[v]", "-map", "2:a",
        *kalite.VIDEO,
        "-c:a", "aac", "-shortest", "-movflags", "+faststart",
        str(OUTPUT_REEL),
    ], check=True)
    ok, why = reel_video_matches_source(OUTPUT_REEL, use_bg)
    print(f"Reels sabit fotoğraf doğrulaması: {'OK' if ok else 'BOZUK'} ({why})")
    return ok, why


def _card_reel(article: dict, date_str: str, is_breaking: bool, photo: Path) -> bool:
    """Fotoğraflı haber Reels'i: 9:16 haber kartı HyperFrames ile hareketli. False: eski fotoğraflı Reels yapılır."""
    try:
        card = _build_dikey_haber(article, date_str, is_breaking, photo, ARTICLE_BG_IMG.with_name("reel_card.jpg"))
        return hf_kart.reel(card, MUSIC_M4A, OUTPUT_REEL, REEL_DURATION_SEC)
    except Exception as exc:
        print(f"::warning::Haber kartı Reels'i üretilemedi, eski sahne: {str(exc)[:200]}")
        return False


def build_reel_video(article: dict, date_str: str, backup_articles: list | None = None, data: dict | None = None):
    generate_sports_music(BED_WAV, duration_sec=REEL_DURATION_SEC)
    fade_out_start = max(1.0, REEL_DURATION_SEC - 1.0)
    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(BED_WAV),
        "-af", f"acompressor=threshold=-16dB:ratio=3,volume=0.95,afade=t=in:ss=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.0",
        "-c:a", "aac", "-b:a", "128k",
        str(MUSIC_M4A),
    ], check=True)
    video_reels.real_music(MUSIC_M4A, REEL_DURATION_SEC, data, "sport")

    accent = get_dynamic_accent(article["category"], article["title"])
    accent_hex = rgb_to_ffmpeg_hex(accent)
    create_reel_overlay_png(
        article["category"], article["title"], article["summary"], article["source"], date_str, OVERLAY_PNG, accent=accent
    )

    has_article_img = fetch_article_image_with_backup(article, ARTICLE_BG_IMG, backup_articles)
    if has_article_img and _card_reel(article, date_str, False, ARTICLE_BG_IMG):
        return
    if has_article_img:
        framed_bg = ARTICLE_BG_IMG.with_name("reel_framed_bg.png")  # PNG: ffmpeg mjpeg çözme hatasından kaçınır
        framed_ok = compose_framed_reel_bg(ARTICLE_BG_IMG, framed_bg, accent=accent)
        if not framed_ok:
            # Fotoğraf fetch aşamasında zaten bozuk/glitch denetiminden geçti; burada reddedilmesi çoğunlukla
            # doygun renkli (sarı forma, neon) gerçek fotoğrafın sahte alarmıdır. Fotoğrafsız Reels yerine kontrolsüz yeniden dene.
            print("::warning::Reels çerçeve arka planı gürültü kontrolünden geçmedi; fotoğraf yine de kullanılmak üzere kontrolsüz yeniden deneniyor.")
            framed_ok = compose_framed_reel_bg(ARTICLE_BG_IMG, framed_bg, accent=accent, check_noise=False)
        if not framed_ok:
            print("::warning::Reels çerçeve arka planı üretilemedi; ham fotoğraf tam ekrana yerleştirilecek.")
        use_bg = framed_bg if framed_ok else ARTICLE_BG_IMG
        # Kamera hareketi: önceki Reels'ten farklı bir stil seç (zoompan filtresi gerçekten kullanılır)
        last_motion = data.get("last_motion_style", "") if data is not None else ""
        motion = random.choice([m for m in MOTION_STYLES if m != last_motion] or MOTION_STYLES)
        if data is not None:
            data["last_motion_style"] = motion
        frames_cnt = int(REEL_DURATION_SEC * 25)
        # Yakınlaştırma odağı: oyuncunun yüzü (yoksa fotoğraf bölgesinin üst-ortası; eskiden kare ortası = bacaklar)
        fx, fy = video_reels.find_focus(use_bg, default=(0.5, 0.22))
        print(f"Reels yakınlaştırma odağı: ({fx:.2f}, {fy:.2f})")
        xf = f"max(0,min(iw-iw/zoom,{fx:.3f}*iw-iw/zoom/2))"
        yf = f"max(0,min(ih-ih/zoom,{fy:.3f}*ih-ih/zoom/2))"
        if motion == "zoom_out":
            zp = f"zoompan=z='if(lte(on,1),1.16,max(zoom-0.0007,1.0))':d={frames_cnt}:x='{xf}':y='{yf}':s=1080x1920:fps=25"
        elif motion == "pan_left":
            zp = f"zoompan=z='1.12':d={frames_cnt}:x='max(0,(iw-iw/zoom)*(1-on/{frames_cnt}))':y='{yf}':s=1080x1920:fps=25"
        elif motion == "pan_right":
            zp = f"zoompan=z='1.12':d={frames_cnt}:x='min(iw-iw/zoom,(iw-iw/zoom)*(on/{frames_cnt}))':y='{yf}':s=1080x1920:fps=25"
        else:
            zp = f"zoompan=z='min(zoom+0.0008,1.12)':d={frames_cnt}:x='{xf}':y='{yf}':s=1080x1920:fps=25"
        print(f"Reels kamera hareketi: {motion}")
        subprocess.run([
            "ffmpeg", "-y",
            "-i", str(use_bg),
            "-i", str(OVERLAY_PNG),
            "-i", str(MUSIC_M4A),
            "-f", "lavfi", "-i", f"color=c={accent_hex}:s=1080x10:d={REEL_DURATION_SEC:.2f}",
            "-t", f"{REEL_DURATION_SEC:.2f}",
            "-filter_complex",
            # 2x ölçekte zoompan: titremeyi azaltır; çıkış 1080x1920, 25 fps
            f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,setsar=1,{zp},setsar=1[bg];[bg][1:v]overlay=0:0[v1];[v1][3:v]overlay=x='-W+(W*t/{REEL_DURATION_SEC:.2f})':y=H-10:shortest=1[v]",
            "-map", "[v]", "-map", "2:a",
            *kalite.VIDEO,
            "-c:a", "aac", "-shortest", "-movflags", "+faststart",
            str(OUTPUT_REEL),
        ], check=True)
        _ok, _why = reel_video_matches_source(
            OUTPUT_REEL, use_bg, crop_fn=lambda n: motion_crop(motion, n, frames_cnt, fx, fy))
        print(f"Reels çıktı doğrulaması: {'OK' if _ok else 'BOZUK'} ({_why})")
        if not _ok:
            print("::warning::Hareketli Reels karesi doğrulamadan geçmedi; fotoğraf sabit olarak yeniden kodlanıyor.")
            if not _render_static_photo_reel(use_bg, accent_hex)[0]:
                raise ReelImageError("Reels fotoğrafı iki denemede de bozuk çıktı")
    else:
        # Görselsiz (üstü boş) Reels yayınlanmaz
        raise ReelImageError("Reels için kullanılabilir fotoğraf/video bulunamadı")


def _photo_base_layer(im, W: int, H: int, photo_window_end: float = 0.36) -> Image.Image:
    """Fotoğraf katmanı. Fotoğraf tam ekrana sığdırılırken çok büyütülecekse (yatay 620x350 haber fotoğrafını
    dikey Story'ye doldurmak ~5x büyütme demek, sonuç bulanık) bunun yerine fotoğrafı üstte kendi oranında tam
    genişlikte gösterir; arkasına aynı fotoğrafın bulanık ve koyulaştırılmış hâlini koyar (Reels düzeni)."""
    from PIL import ImageFilter, ImageEnhance
    rgb = ImageOps.exif_transpose(im).convert("RGB")
    w, h = rgb.size
    full_scale = max(W / max(w, 1), H / max(h, 1))
    # Yatay fotoğraf büyük olsa da dikey karta doldurulmaz: yarısından çoğu (yanlardaki kişiler) kesilirdi
    if full_scale <= 1.6 and w < h * 1.3:
        return ImageOps.fit(rgb, (W, H), method=Image.Resampling.LANCZOS)
    backdrop = ImageOps.fit(rgb, (W // 4, H // 4), method=Image.Resampling.BILINEAR)
    backdrop = backdrop.filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.Resampling.BICUBIC)
    backdrop = ImageEnhance.Brightness(backdrop).enhance(0.45)
    target_h = int(H * (photo_window_end + 0.08))
    native_h = int(W * h / max(w, 1))
    hero_h = max(int(H * 0.28), min(target_h, native_h))
    hero = ImageOps.fit(rgb, (W, hero_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.3))
    hero = ImageEnhance.Sharpness(hero).enhance(1.12)
    # Fotoğrafın alt kenarı bulanık fona yumuşak geçsin
    mask = Image.new("L", (W, hero_h), 255)
    fade = max(1, int(hero_h * 0.22))
    md = ImageDraw.Draw(mask)
    for i in range(fade):
        md.line([(0, hero_h - fade + i), (W, hero_h - fade + i)], fill=int(255 * (1 - (i + 1) / fade)))
    backdrop.paste(hero, (0, 0), mask)
    return backdrop


def compose_photo_background(W: int, H: int, bg_image: Path | None, photo_window_end: float = 0.36) -> Image.Image:
    """Haber fotoğrafını arka plana yerleştirir; üst ve alt yazı alanlarına okunaklı koyu degrade uygular."""
    if bg_image and bg_image.exists():
        try:
            with Image.open(bg_image) as im:
                base = _photo_base_layer(im, W, H, photo_window_end).convert("RGBA")
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ov_draw = ImageDraw.Draw(overlay)
            top_end = int(H * 0.18)
            grad_start = int(H * photo_window_end)
            grad_full = int(H * (photo_window_end + 0.18))
            for y in range(H):
                if y < top_end:
                    alpha = int(185 - (y / max(1, top_end)) * 135)
                elif y < grad_start:
                    alpha = 50
                elif y < grad_full:
                    t = (y - grad_start) / max(1, grad_full - grad_start)
                    alpha = int(50 + t * 195)
                else:
                    alpha = 245
                ov_draw.line([(0, y), (W, y)], fill=(15, 23, 42, alpha))
            return Image.alpha_composite(base, overlay).convert("RGB")
        except Exception as exc:
            print(f"Arka plan görsel uyarısı: {exc}")

    img = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(img)
    for x in range(0, W, 90):
        draw.line([(x, 0), (x, H)], fill=(24, 34, 54), width=1)
    for y in range(0, H, 90):
        draw.line([(0, y), (W, y)], fill=(24, 34, 54), width=1)
    return img


def _drawn_background(category: str, title: str, summary: str, accent: tuple, out: Path, size: tuple, cy: int,
                      max_box: int = 340) -> Path:
    """Fotoğrafı olmayan haber için sahalı, logolu çizim (spor_gorseli.py): kart görselsiz yayınlanmaz."""
    from video_reels import detect_sport
    sport = detect_sport(f"{title} {summary}", default=_CATEGORY_SPORT.get(category, ""))
    print("Haber fotoğrafı yok: kendi çizimimiz kullanılıyor.")
    return spor_gorseli.draw(out, sport, takim_logo.news_logos(title, summary), accent, size, cy, max_box)


def build_feed_post_image(category: str, title: str, summary: str, source: str, date_str: str, is_breaking: bool = False, bg_image: Path | None = None, standing: str = "", article: dict | None = None):
    W, H = 1080, 1350
    accent = get_dynamic_accent(category, title, is_breaking=is_breaking)
    photo, drawn = bg_image, not (bg_image and bg_image.exists())
    if drawn:
        photo = _drawn_background(category, title, summary, accent, POST_IMAGE.with_name("cizim_post.jpg"), (W, H), 284, max_box=210)  # üstte rozet, 415'te kategori
    img = compose_photo_background(W, H, photo, photo_window_end=0.28)
    draw = ImageDraw.Draw(img)

    font_brand = load_font(30, bold=True)
    font_meta = load_font(26, bold=False)
    font_cat = load_font(30, bold=True)
    font_title = load_font(56, bold=True)
    font_sum = load_font(32, bold=False)
    font_credit = load_font(26, bold=True)

    badge_text = "SON DAKİKA" if is_breaking else "MÖ SPOR"
    badge_fg = text_on(accent)
    badge_w = 340
    draw.rounded_rectangle([(80, 90), (badge_w, 152)], radius=8, fill=accent)
    draw.text(((80 + badge_w) // 2, 121), badge_text, font=font_brand, fill=badge_fg, anchor="mm")
    draw_date_pill(img, (badge_w + 41, 121), date_str, font_meta)
    draw = ImageDraw.Draw(img)

    y = 415
    draw.rectangle([(80, y), (92, y + 42)], fill=accent)
    if not drawn:  # çizimde logolar zaten büyük
        takim_logo.paste_row(img, takim_logo.news_logos(title, summary), W - 80, y + 12, 96)
    draw.text((110, y + 4), category, font=font_cat, fill=readable_on_dark(accent))
    y += 68

    title_lines, title_sz, title_lh = fit_title_lines(title, 25, 5)
    for line in title_lines:
        draw.text((80, y), line, font=load_font(title_sz, bold=True), fill=TEXT_WHITE)
        y += title_lh

    clean_sum = build_direct_card_summary(title, summary, max_chars=210, wrap_width=42, max_lines=5)
    if clean_sum:
        lines = pixel_wrap(draw, clean_sum, font_sum, W - 80 - 112 - 32)
        box_h = max(170, 56 + len(lines) * 46)
        y += 26
        # "PUAN DURUMU" bloğu: sığmazsa kesilmez, hiç çizilmez (alt çizgi y=1210, 24 px pay)
        _st_lines = pixel_wrap(draw, standing, load_font(29, bold=False), W - 80 - 112 - 32) if standing else []
        _st_h = (34 + 40 + len(_st_lines) * 40 + 6) if _st_lines else 0
        if _st_lines and (len(_st_lines) > 3 or y + box_h + _st_h > 1186):
            _st_lines, _st_h = [], 0
        draw.rounded_rectangle([(80, y), (W - 80, y + box_h + _st_h)], radius=14, fill=CARD_DARK)
        sy = y + 30
        for line in lines:
            draw.text((112, sy), line, font=font_sum, fill=TEXT_MUTED)
            sy += 46
        if _st_lines:
            _ly = y + box_h + 4
            draw.line([(112, _ly), (W - 112, _ly)], fill=(51, 65, 85), width=2)
            draw.text((112, _ly + 20), "PUAN DURUMU", font=load_font(25, bold=True), fill=readable_on_dark(accent))
            _wy = _ly + 20 + 40
            for line in _st_lines:
                draw.text((112, _wy), line, font=load_font(29, bold=False), fill=TEXT_WHITE)
                _wy += 40

    draw.line([(80, 1210), (W - 80, 1210)], fill=(51, 65, 85), width=2)
    draw.text((80, 1245), "@mansetotesispor", font=font_credit, fill=TEXT_WHITE)
    if source and "manset" not in source.lower() and "mö spor" not in source.lower() and should_show_source("news", {"source": source}):
        draw.text((80, 1292), f"Kaynak: {source}", font=load_font(22, bold=False), fill=TEXT_MUTED)
    draw_follow_pill(draw, W - 80, 1262, 80 + int(draw.textlength("@mansetotesispor", font=font_credit)))
    img.save(POST_IMAGE, format="JPEG", **kalite.JPEG)
    # Kart Reels'e çevrilirse küçülüp okunmuyordu: aynı haberin tam ekran dikey eşi (post_reels.py kullanır)
    dikey = _build_dikey_haber({**(article or {}), "category": category, "title": title, "summary": summary, "source": source},
                               date_str, is_breaking, bg_image, POST_IMAGE.with_name("latest_post_dikey.jpg"))
    post_reels.dikey_kaydet(POST_IMAGE, dikey)


def departure_card(article: dict, candidates: list | None, data: dict, out: Path, style: str = "") -> bool:
    """Kesinleşmiş ayrılık haberinde "YOLLAR AYRILDI" kartını `out`'a çizer (yollar_ayrildi.py). False: normal kart kullanılır."""
    def person_photo(info: dict) -> tuple:
        if "_kisi_foto" not in article:  # Story + Post aynı fotoğrafı kullanır
            article["_kisi_foto"] = kisi_foto.find(article, info["ad"], info["kulup"],
                                                   foto_uygunluk.related_same_story(article, candidates or []),
                                                   ARTICLE_BG_IMG.with_name("kisi_foto.jpg"), fetch_article_image, _page_photo_urls)
        return article["_kisi_foto"]

    try:
        return yollar_ayrildi.build(article, None, out, data, datetime.now(TR_TZ), focus_fn=lambda p: video_reels.find_focus(p, default=(0.5, 0.3)),
                                    rival_name=normalize_tr_sports_name, style=style, photo_fn=person_photo) is not None
    except Exception as exc:
        print(f"::warning::Yollar ayrıldı kartı atlandı: {type(exc).__name__}: {str(exc)[:160]}")
        return False


def departure_story(article: dict, candidates: list | None, data: dict) -> bool:
    """Ayrılık kartının Story hâli: kart kırpılmadan dikey zemine yerleşir."""
    card = ARTICLE_BG_IMG.with_name("ayrilik_kart.jpg")
    if not departure_card(article, candidates, data, card):
        return False
    tmp = post_reels.compose_frame(card, card.with_suffix(".png"))
    with Image.open(tmp) as im:
        im.convert("RGB").save(STORY_IMAGE, format="JPEG", **kalite.JPEG)
    return True


def departure_reel(article: dict, data: dict, candidates: list | None = None) -> dict | None:
    """Ayrılık kartından Reels (OUTPUT_REEL). None: normal Reels yapılır; aksi halde {"music": lisans kaydı ya da None}."""
    if not yollar_ayrildi.is_departure(article.get("title_orig") or article.get("title", ""), article.get("summary", "")):
        return None
    card = ARTICLE_BG_IMG.with_name("ayrilik_kart.jpg")
    try:
        if not departure_card(article, candidates, data, card):
            return None
        return {"music": post_reels.render([card], OUTPUT_REEL, data=data, profile="sport", synth_wav_fn=_video_synth_wav)}
    except Exception as exc:
        print(f"::warning::Ayrılık Reels'i üretilemedi, normal Reels yapılacak: {str(exc)[:200]}")
        return None


def _build_dikey_haber(article: dict, date_str: str, is_breaking: bool, bg_image: Path | None, out: Path) -> Path:
    """Haberin 9:16 kartı (Story ve karttan Reels; dikey_kart.py)."""
    accent = get_dynamic_accent(article["category"], article["title"], is_breaking=is_breaking)
    logos = takim_logo.news_logos(article["title"], article.get("summary", ""))
    if not (bg_image and bg_image.exists()):
        bg_image = _drawn_background(article["category"], article["title"], article.get("summary", ""), accent,
                                     out.with_name("cizim_dikey.jpg"), (dikey_kart.W, dikey_kart.HERO), 580)
        logos = []  # çizimde logolar zaten büyük
    return dikey_kart.draw_card(
        out, photo=bg_image, badge="SON DAKİKA" if is_breaking else "MÖ SPOR", badge_fill=accent,
        badge_text=text_on(accent), label_color=readable_on_dark(accent), category=article["category"], title=article["title"],
        summary=build_direct_card_summary(article["title"], article.get("summary", ""), max_chars=210, wrap_width=38, max_lines=5),
        date_str=date_str, date_pill=draw_date_pill, save_opts=kalite.JPEG,
        logos=lambda img, right, cy, size: takim_logo.paste_row(img, logos, right, cy, size),
        note=f"Kaynak: {article['source']}" if should_show_source("news", article) else "")


def build_single_story_image(article: dict, date_str: str, is_breaking: bool = False, bg_image: Path | None = None):
    _build_dikey_haber(article, date_str, is_breaking, bg_image, STORY_IMAGE)


def build_story_image(today_items: list, fallback_article: dict, date_str: str):
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(img)

    font_brand = load_font(36, bold=True)
    font_head = load_font(58, bold=True)
    font_item = load_font(38, bold=True)
    font_src = load_font(26, bold=False)

    draw.rounded_rectangle([(80, 140), (360, 212)], radius=12, fill=ACCENT_EMERALD)
    draw.text((220, 176), "MÖ SPOR", font=font_brand, fill=BG_DARK, anchor="mm")
    draw.text((80, 260), "GÜNÜN SPOR ÖZETİ", font=font_head, fill=TEXT_WHITE)
    draw.text((80, 340), date_str, font=font_src, fill=TEXT_MUTED)

    items = today_items[-4:] if today_items else [fallback_article]
    y = 440
    for idx, item in enumerate(items, start=1):
        draw.rounded_rectangle([(80, y), (1000, y + 260)], radius=18, fill=CARD_DARK)
        draw.text((115, y + 28), f"{idx}. {item['category']}", font=font_src, fill=ACCENT_EMERALD)
        takim_logo.paste_row(img, takim_logo.news_logos(item["title"], item.get("sum", "")), 975, y + 42, 64)
        line_y = y + 82
        item_lines, item_sz, item_lh = fit_title_lines(item["title"], 34, 3, size=38, line_h=50)
        for line in item_lines:
            draw.text((115, line_y), line, font=load_font(item_sz, bold=True), fill=TEXT_WHITE)
            line_y += item_lh
        y += 295

    img.save(STORY_IMAGE, format="JPEG", **kalite.JPEG)



def upload_image_to_github_raw(image_path: Path) -> str:
    """ImgBB reddedilirse (Instagram 2207052) görseli GitHub Raw üzerinden sunar.
    Dosya `main` dalına değil, geçmişsiz `media` dalına yayınlanır (bkz. media_host.py)."""
    if not GITHUB_REPOSITORY:
        raise RuntimeError("GITHUB_REPOSITORY tanimli degil")
    return publish_media(image_path, GITHUB_REPOSITORY)


def _is_media_fetch_error(resp) -> bool:
    if resp.status_code < 400:
        return False
    body = resp.text or ""
    return ("2207052" in body) or ('"code":9004' in body) or ("Only photo or video can be accepted" in body)


# Tur başına Meta'ya "yedek URL ile ikinci deneme" hakkı (2207052 / 9004): her ek deneme uygulama istek limitini yer
MAX_META_MEDIA_RETRIES = 1
_META_MEDIA_RETRIES_USED = 0


def _public_media_reachable(url: str, tries: int = 3, wait_sec: int = 4) -> bool:
    """Yedek URL bizden erişilebilir mi ve image/video content-type döndürüyor mu? (Meta'ya istek değildir.)"""
    for i in range(tries):
        time.sleep(3 if i == 0 else wait_sec)
        try:
            r = requests.get(url, timeout=15, stream=True)
            ct = (r.headers.get("Content-Type") or "").lower()
            ok = r.status_code == 200 and (ct.startswith("image/") or ct.startswith("video/"))
            try:
                r.close()
            except Exception:
                pass
            if ok:
                return True
        except Exception:
            pass
    return False


def _meta_media_fallback_url(local_path, label: str) -> str:
    """2207052/9004 sonrası yedek (GitHub Raw) URL'si. Boş dönerse Meta'ya ikinci deneme YAPILMAZ:
    yedek URL erişilemiyor ya da bu turda yedek deneme hakkı (MAX_META_MEDIA_RETRIES) bitti."""
    global _META_MEDIA_RETRIES_USED
    if _META_MEDIA_RETRIES_USED >= MAX_META_MEDIA_RETRIES:
        print(f"::warning::{label}: bu turda yedek URL ile Meta'ya ikinci deneme hakkı doldu; yeniden denenmiyor.")
        return ""
    try:
        url = upload_image_to_github_raw(Path(local_path))
    except Exception as exc:
        print(f"::warning::{label}: yedek URL hazırlanamadı ({exc}); Meta'ya ikinci deneme yapılmıyor.")
        return ""
    if not _public_media_reachable(url):
        print(f"::warning::{label}: yedek URL erişilemiyor / image-video döndürmüyor ({url}); Meta'ya ikinci deneme yapılmıyor.")
        return ""
    _META_MEDIA_RETRIES_USED += 1
    return url


def _ensure_public_image_ok(url: str, wait_sec: int = 3) -> bool:
    time.sleep(wait_sec)
    try:
        r = requests.get(url, timeout=15, stream=True)
        ct = (r.headers.get("Content-Type") or "").lower()
        return r.status_code == 200 and ct.startswith("image/")
    except Exception:
        return False


# ImgBB URL'si -> yerel dosya: Instagram ImgBB'den çekemezse (2207052) aynı dosya GitHub Raw'dan sunulur
_HOSTED_LOCAL_PATHS: dict = {}


def upload_to_imgbb(image_path: Path) -> str:
    if IMGBB_API_KEY:
        last_exc = None
        for attempt in range(1, 4):
            try:
                with image_path.open("rb") as f:
                    r = requests.post(
                        "https://api.imgbb.com/1/upload",
                        data={"key": IMGBB_API_KEY, "expiration": 3600},
                        files={"image": f},
                        timeout=60,
                    )
                r.raise_for_status()
                _url = r.json()["data"]["url"]
                _HOSTED_LOCAL_PATHS[_url] = Path(image_path)
                return _url
            except Exception as exc:
                last_exc = exc
                print(f"ImgBB yükleme denemesi {attempt}/3 başarısız: {exc}")
                time.sleep(5)
        print(f"ImgBB geçici olarak yanıt vermiyor, GitHub yedek barındırmaya geçiliyor: {last_exc}")

    if GITHUB_REPOSITORY:
        url = upload_image_to_github_raw(image_path)
        _HOSTED_LOCAL_PATHS[url] = Path(image_path)
        time.sleep(10)
        return url

    raise RuntimeError("IMGBB_API_KEY tanımlı değil ve ImgBB erişilemiyor.")


# --- YAYIN DOĞRULAMA (Meta hata döndü ama gönderi yayınlanmış olabilir) ---
# 20.12.2026: media_publish 403 / code 4 / 2207051 dönse de gönderi bazen yayınlanıyordu; bot başarısız sanıp özel
# paylaşımı işaretlemiyor ve sonraki turda yeniden paylaşıyordu (Maç Günü iki kez). Hata anında tek hafif GET ile bakılır.
VERIFY_WINDOW_SEC = 600
_PUBLISH_CTX: dict = {"caption": "", "started": 0.0}   # yayın fonksiyonları doldurur
_PUBLISHED_IDS: set = set()                            # bu turda yayınlandığını bildiğimiz medya id'leri
_ARMED_SPECIAL: dict = {}                              # yayın öncesi "denendi" işaretlenecek özel paylaşım (data, liste, anahtar)
_PUBLISH_HALTED = False                                # doğrulamayla yayın bulundu: tur içinde başka yayın yapılmaz


def _note_publish_attempt(caption: str = "") -> None:
    _PUBLISH_CTX["caption"] = caption or ""
    _PUBLISH_CTX["started"] = time.time()


def _all_cta_pool() -> list[str]:
    """Açıklamalarda kullanılan sabit CTA/takip satırları (art arda aynı CTA çıkmasın diye döndürülür)."""
    from original_content import FOLLOW_CTAS
    return list(dict.fromkeys(list(SHARE_CTAS) + list(REEL_FOLLOW_LINES) + list(FOLLOW_CTAS.get("sport", ()))))


def _guard_caption(caption: str, label: str) -> str | None:
    """Yayın öncesi otomasyon sinyali azaltma: hashtag <=5 ve karışık, CTA döngüsü, 24 saatte aynı gövde yok.
    None = bu açıklama zaten yakın zamanda paylaşıldı (yayın yapılmaz)."""
    if DRY_RUN:
        return caption
    try:
        c = account_guard.limit_hashtags(caption)
        c = account_guard.rotate_cta(c, _all_cta_pool())
        if account_guard.caption_is_repeat(c):
            print(f"::warning::{label}: aynı açıklama son 24 saatte paylaşıldı; tekrar paylaşılmıyor.")
            return None
        return c
    except Exception as e:
        print(f"Açıklama koruması atlandı ({e})")
        return caption


def _pre_publish_gate(label: str) -> bool:
    """Her yayından önce (konteyner oluşturmadan): ısınmada tur başına tek yayın; aynı turdaki ikinci yayından önce
    75-150 sn bekleme (Story konteyneri beklemeden SONRA oluşturulur). False = yayın yapma."""
    if DRY_RUN:
        return True
    if account_guard.warmup_blocks_publish():
        print(f"::warning::Hesap koruma (ısınma): soğuma sonrası {account_guard.WARMUP_HOURS} saat tur başına tek yayın; {label} sonraki tura kalır.")
        return False
    account_guard.pace_before_publish()
    return True


def _norm_caption(t: str) -> str:
    return re.sub(r"\s+", "", (t or "")).lower()[:60]


def _parse_ig_ts(ts: str) -> float:
    return datetime.strptime(ts.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S%z").timestamp()


def _verify_publish_after_limit(step: str) -> str:
    """Rate-limit/403 sonrası gönderi gerçekten yayınlandı mı? Yayınlandıysa medya id'sini, değilse (ya da emin
    olunamazsa / hata olursa) boş metin döner. Asla istisna fırlatmaz."""
    try:
        if DRY_RUN or not IG_USER_ID or not IG_ACCESS_TOKEN:
            return ""
        is_story = step.startswith("story")
        if is_story:
            url, fields = f"{GRAPH_BASE}/{IG_USER_ID}/stories", "id,timestamp"
        else:
            url, fields = f"{GRAPH_BASE}/{IG_USER_ID}/media", "id,caption,timestamp,media_product_type"
        r = requests.get(url, params={"fields": fields, "limit": 5, "access_token": IG_ACCESS_TOKEN}, timeout=15)
        if getattr(r, "status_code", 0) != 200:
            return ""
        now = time.time()
        floor = max(now - VERIFY_WINDOW_SEC, float(_PUBLISH_CTX.get("started") or 0) - 60)
        want = _norm_caption(_PUBLISH_CTX.get("caption", ""))
        for m in (r.json() or {}).get("data", []):
            mid = str(m.get("id", ""))
            if not mid or mid in _PUBLISHED_IDS or not m.get("timestamp"):
                continue
            try:
                ts = _parse_ig_ts(m["timestamp"])
            except Exception:
                continue
            if ts < floor:
                continue
            if not is_story:
                if not want or _norm_caption(m.get("caption", "")) != want:
                    continue
            return mid
    except Exception as exc:
        print(f"Yayın doğrulama çağrısı yapılamadı ({exc}); eski davranışa dönülüyor.")
    return ""


def _publish_despite_error(step: str, block_kind: str, status: str) -> dict | None:
    """Rate-limit hatası sonrası gönderi yayındaysa başarılı yayın gibi kaydeder, soğumayı başlatır ve
    {"id": ...} döner; değilse None."""
    global _PUBLISH_HALTED
    if not step.endswith("_publish"):
        return None
    mid = _verify_publish_after_limit(step)
    if not mid:
        return None
    print(f"::notice::Meta hata döndü ({status}) ama gönderi yayınlanmış (id={mid}, adım={step}); başarılı sayılıyor, hesap soğumaya alınıyor.")
    _PUBLISHED_IDS.add(mid)
    try:
        account_guard.record_publish("story" if step.startswith("story") else "feed")
        if block_kind == "app_block" and step in account_guard.FEED_PAUSE_STEPS:
            # code 4 + 2207051 yalnız akış yayınında ve gönderi doğrulandı: hesabı değil yalnız akışı duraklat (Story/Reels sürer)
            _cool_txt = account_guard.feed_pause_notice(account_guard.record_feed_pause(step))
        else:
            _cool_txt = f"Hesap koruma: {account_guard.record_block(block_kind or 'app', step):g} saat paylaşım yapılmayacak."
        send_ops_notification(
            "Instagram hata verdi ama gönderi yayınlandı",
            f"Adım: {step} | Gönderi yayında doğrulandı, tekrar paylaşılmayacak. {_cool_txt}",
            level="warn",
        )
    except Exception:
        pass
    _PUBLISH_HALTED = True
    return {"id": mid}


def _api_blocked_exit(step: str):
    """Meta uygulamanın API erişimini engelledi (code 200 / 5258005): doğrulama/kota dahil başka çağrı yapmadan
    24 saat soğuma kaydeder, günde en çok bir kez bildirir ve kırmızı hata vermeden çıkar."""
    print("::warning::Meta uygulamanın API erişimini engelledi (code 200 / 5258005). Bu tur atlanıyor, 24 saat deneme yapılmayacak.")
    account_guard.record_block("api_blocked", step)
    if account_guard.api_blocked_should_notify():
        try:
            send_ops_notification("Meta API erişimi engellendi", account_guard.API_BLOCKED_NOTICE, level="warn")
        except Exception:
            pass
    sys.exit(0)


def _notify_access_lost() -> None:
    """Hesap erişimi kesintisini (100/33 ya da 190) Telegram'a kesinti başına bir kez bildirir."""
    if account_guard.access_lost_should_notify():
        try:
            send_ops_notification("Instagram hesabına erişim yok", account_guard.ACCESS_LOST_NOTICE, level="warn")
        except Exception:
            pass


def _object_missing_exit(step: str, body: str):
    """code 100 / subcode 33 ya da code 190: hesap erişimi kesildiyse kaydeder ve bildirir; geçici medya nesnesiyse yalnız bu turu atlar.
    İki durumda da kırmızı hata vermeden çıkar."""
    if account_guard.account_access_lost_error(body, IG_USER_ID):
        print("::warning::Token Instagram hesabına erişemiyor (code 100/33 ya da 190). Bu tur atlanıyor; erişim dönene kadar paylaşım denenmeyecek.")
        account_guard.record_access_lost()
        _notify_access_lost()
    else:
        print("::warning::Instagram medya nesnesini bulamadı (code 100 / subcode 33). Bu tur güvenli şekilde atlanıyor.")
        try:
            send_ops_notification("Instagram medya nesnesini bulamadı (100/33)",
                                  f"Adım: {step} | Bu tur atlandı, sonraki turda devam eder.", level="warn")
        except Exception:
            pass
    sys.exit(0)


def _access_gate() -> bool:
    """Tur başında: önceki turda hesap erişimi kesildiyse içerik üretmeden önce yoklar. False ise tur atlanır."""
    if DRY_RUN or not account_guard.access_lost():
        return True
    # Elle çalıştırma hemen yoklar; zamanlanmış tur en sık saatte bir
    if (SKIP_JITTER or account_guard.access_probe_due()) and account_guard.access_restored(GRAPH_BASE, IG_USER_ID, IG_ACCESS_TOKEN, requests):
        print("Instagram hesap erişimi geri geldi; tur normal sürüyor.")
        try:
            send_ops_notification("Instagram erişimi geri geldi", "Bot paylaşıma kaldığı yerden devam ediyor.", level="info")
        except Exception:
            pass
        return True
    why = "Instagram hesabına erişim yok (code 100/33 ya da 190); erişim dönene kadar paylaşım yok"
    print(f"::warning::Hesap koruma: tur atlanıyor. {why}")
    write_step_summary("HESAP ERİŞİMİ YOK - ATLANDI", why)
    _notify_access_lost()
    return False


def ig_check_response(resp: requests.Response, step: str):
    if resp.status_code >= 400:
        body = resp.text or ""
        # Hesap düzeyi engel (368 / 2207051 spam şüphesi / 2207042 günlük kota) her HTTP kodunda yakalanır
        block_kind = account_guard.classify_error(body)
        if block_kind == "api_blocked":
            print(f"Instagram API Hatası [{step}] HTTP {resp.status_code}: {body}")
            _api_blocked_exit(step)
        if account_guard.object_missing_error(body) or account_guard.account_access_lost_error(body, IG_USER_ID):
            print(f"Instagram API Hatası [{step}] HTTP {resp.status_code}: {body}")
            _object_missing_exit(step, body)
        is_rate_limit = block_kind in ("account", "app_block") or (
            resp.status_code in (403, 429)
            and any(k in body for k in ("2207051", "Application request limit reached", '"code":4', '"code":17', '"code":32', '"code":613'))
        )
        print(f"Instagram API Hatası [{step}] HTTP {resp.status_code}: {body}")
        if is_rate_limit:
            _ok_payload = _publish_despite_error(step, block_kind, f"HTTP {resp.status_code}")
            if _ok_payload is not None:
                return _ok_payload
            print("::warning::Meta geçici istek/eylem sınırı (rate-limit). Kırmızı hata maili yerine bu tur güvenli şekilde atlanıyor.")
            _mark_armed_special_attempted(step)
            # Engel sürerken her turda yeniden denemek incelemeyi ağırlaştırır: hesabı soğumaya al
            _cool_h = account_guard.record_block(block_kind or "app", step)
            try:
                send_ops_notification(
                    "Instagram Rate Limit / Eylem Kısıtı",
                    f"Adım: {step} | HTTP {resp.status_code} | Bu tur güvenli olarak atlandı. "
                    f"Hesap koruma: {_cool_h:g} saat paylaşım yapılmayacak.",
                    level="warn",
                )
            except Exception:
                pass
            sys.exit(0)
        if resp.status_code == 400 and ("2207052" in body or '"code":9004' in body):
            # Meta medyayı barındırma adresinden (ImgBB vb.) indiremedi: hesap sorunu değil, botu kırmızıya düşürme
            print("::warning::Instagram medyayı barındırma adresinden indiremedi (9004/2207052). Bu tur güvenli şekilde atlanıyor.")
            try:
                send_ops_notification("Instagram medya indiremedi (9004)", f"Adım: {step} | Bu tur atlandı, sonraki turda devam eder.", level="warn")
            except Exception:
                pass
            sys.exit(0)
        if resp.status_code == 400 and ("2207027" in body or '"code":9007' in body):
            # Yeniden denemelere rağmen "Media ID is not available": Instagram tarafında geçici; botu kırmızıya düşürme
            print("::warning::Instagram medyayı yeniden denemelerden sonra da hazırlamadı (9007). Bu tur güvenli şekilde atlanıyor.")
            try:
                send_ops_notification("Instagram medya hazır değil (9007)", f"Adım: {step} | Bu tur atlandı, sonraki turda devam eder.", level="warn")
            except Exception:
                pass
            sys.exit(0)
        print("Güvenlik amacıyla işlem hemen durduruluyor (tekrar deneme yapılmayacak).")
        sys.exit(1)
    payload = resp.json()
    if "error" in payload:
        err = payload["error"]
        print(f"Instagram API Hatası [{step}]: {err}")
        _bk = account_guard.classify_error("", str(err.get("code", "")), str(err.get("error_subcode", "")))
        if _bk == "api_blocked":
            _api_blocked_exit(step)
        _err_body = json.dumps(payload)
        if account_guard.object_missing_error(_err_body) or account_guard.account_access_lost_error(_err_body, IG_USER_ID):
            _object_missing_exit(step, _err_body)
        if _bk:
            _ok_payload = _publish_despite_error(step, _bk, "yanıt gövdesinde hata")
            if _ok_payload is not None:
                return _ok_payload
            print("::warning::Meta geçici rate-limit tespit edildi; bu tur güvenli şekilde atlanıyor.")
            _mark_armed_special_attempted(step)
            _cool_h = account_guard.record_block(_bk, step)
            try:
                send_ops_notification("Instagram Rate Limit / Eylem Kısıtı",
                                      f"Adım: {step} | Hesap koruma: {_cool_h:g} saat paylaşım yapılmayacak.", level="warn")
            except Exception:
                pass
            sys.exit(0)
        sys.exit(1)
    return payload



def _post_media_publish(creation_id: str, max_attempts: int = 6, kind: str = "feed"):
    """media_publish çağrısı. Konteyner FINISHED görünse de Instagram bazen 'Media ID is not available'
    (code 9007 / subcode 2207027) döner; bu geçici durumda artan bekleme ile yeniden dener.
    kind: feed | story (hesap koruma yayın günlüğü için)."""
    if not son_denetim.consume_pass():
        # Yeni bir paylaşım türü denetimi atlamış: denetlenmemiş hiçbir şey yayınlanmaz
        raise RuntimeError("Son denetimden geçmemiş yayın engellendi: publish_* fonksiyonlarını ya da _final_gate'i kullan")
    if not DRY_RUN:
        account_guard.pace_before_publish()
    # Konteyner hazırlanırken (30-120 sn) acil tur başlamış olabilir: son bir kez bak
    _cap = _PUBLISH_CTX.get("caption", "") if kind != "story" else ""
    if not acil.is_urgent() and not _acil_gate(_cap):
        save_posted(acil.bound())
        sys.exit(0)
    resp = _post_media_publish_raw(creation_id, max_attempts)
    try:
        if resp is not None and resp.status_code < 400 and resp.json().get("id"):
            _PUBLISHED_IDS.add(str(resp.json().get("id")))
            acil.note_published(_cap)
            account_guard.record_publish(kind)
            silinen_esitle.note_publish(kind, resp.json().get("id"))
            son_denetim.published(resp.json().get("id"))
    except Exception:
        pass
    return resp


def _post_media_publish_raw(creation_id: str, max_attempts: int):
    resp = None
    for attempt in range(1, max_attempts + 1):
        resp = requests.post(
            f"{GRAPH_BASE}/{IG_USER_ID}/media_publish",
            data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        )
        body = resp.text or ""
        not_ready = resp.status_code == 400 and ("2207027" in body or '"code":9007' in body)
        if not not_ready or attempt == max_attempts:
            return resp
        wait = 8 * attempt
        print(f"Medya henüz yayına hazır değil (9007/2207027); {wait} sn sonra yeniden denenecek ({attempt}/{max_attempts - 1}).")
        time.sleep(wait)
    return resp


# Konteyner durum sorgusu bekleme aralıkları (sn). Her sorgu Meta uygulama istek limitinden yer; bu yüzden
# aralıklar geniş ve sorgu sayısı az: görsel en çok 7 sorgu / 110 sn (eski: 11 sorgu / 120 sn),
# video (Reels) en çok 6 sorgu / 150 sn. Görsel genelde ilk 5 sn'de hazır olur.
CONTAINER_POLL_SCHEDULE = (5, 10, 15, 20, 20, 20, 20)
CONTAINER_POLL_SCHEDULE_VIDEO = (15, 20, 25, 30, 30, 30)


def wait_for_container(creation_id: str, video: bool = False):
    url = f"{GRAPH_BASE}/{creation_id}"
    for _wait in (CONTAINER_POLL_SCHEDULE_VIDEO if video else CONTAINER_POLL_SCHEDULE):
        time.sleep(_wait)
        r = requests.get(url, params={"fields": "status_code", "access_token": IG_ACCESS_TOKEN}, timeout=20)
        data = ig_check_response(r, "status_check")
        status = data.get("status_code", "")
        print(f"Medya işleme durumu: {status}")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            print(f"Instagram medya işleme başarısız: {status}")
            sys.exit(1)
    print("Medya işleme zaman aşımına uğradı.")
    sys.exit(1)


TURKISH_NAME_MAP = [
    ("Istanbul Basaksehir", "Başakşehir"),
    ("İstanbul Başakşehir", "Başakşehir"),
    ("Fatih Karagumruk", "Fatih Karagümrük"),
    ("Karagumruk", "Karagümrük"),
    ("Istanbul BB", "Başakşehir"),
    ("İstanbul BB", "Başakşehir"),
    ("Caykur Rize", "Çaykur Rize"),
    ("Eyupspor", "Eyüpspor"),
    ("Besiktas", "Beşiktaş"),
    ("Fenerbahce", "Fenerbahçe"),
    ("Kasimpasa", "Kasımpaşa"),
    ("Gaziantep FK", "Gaziantep"),
    
    ("Fenerbahce", "Fenerbahçe"), ("Besiktas", "Beşiktaş"), ("Kasimpasa", "Kasımpaşa"),
    ("Basaksehir", "Başakşehir"), ("Goztepe", "Göztepe"), ("Eyupspor", "Eyüpspor"),
    ("Caykur Rizespor", "Çaykur Rizespor"), ("Rizespor", "Rizespor"),
    ("Adana Demirspor", "Adana Demirspor"), ("Genclerbirligi", "Gençlerbirliği"),
    ("Gaziantep FK", "Gaziantep FK"), ("Erdogan Stadium", "Erdoğan Stadyumu"),
    ("Ataturk Olympic Stadium", "Atatürk Olimpiyat Stadyumu"), ("Stadium", "Stadyumu"),
    ("Rams Park", "RAMS Park"), ("Sukru Saracoglu", "Şükrü Saracoğlu"),
    ("Tupras", "Tüpraş"), ("Papara Park", "Papara Park"),
]

CLUB_PRIMARY_HEX = [
    (("fenerbahçe", "fenerbahce"), (250, 204, 21), (15, 35, 95)),
    (("galatasaray",), (234, 179, 8), (153, 27, 27)),
    (("beşiktaş", "besiktas"), (226, 232, 240), (24, 24, 27)),
    (("trabzonspor",), (159, 18, 57), (30, 64, 175)),
    (("kasımpaşa", "kasimpasa"), (37, 99, 235), (15, 23, 66)),
    (("başakşehir", "basaksehir"), (234, 88, 12), (23, 37, 84)),
    (("anadolu efes",), (37, 99, 235), (15, 23, 42)),
]


# Boşlukta kesilince hangi takım olduğu anlaşılmayan adlar ("Manchester United" -> "Manchester")
_SHORT_TEAM_NAMES = {"Manchester United": "Man. United", "Borussia Dortmund": "Dortmund",
                     "Borussia Mönchengladbach": "Mönchengladbach", "Paris Saint-Germain": "PSG",
                     "Sheffield United": "Sheffield Utd", "Nottingham Forest": "Nott. Forest"}


def _short_team(name: str, n: int = 16) -> str:
    """Satır listesi için kısa takım adı; kelimeyi asla ortadan kesmez (uzunsa son boşlukta keser, tek kelimeyse bütün bırakır)."""
    name = (name or "").strip()
    if len(name) <= n:
        return name
    if name in _SHORT_TEAM_NAMES:
        return _SHORT_TEAM_NAMES[name]
    cut = name[:n].rsplit(" ", 1)[0]
    return cut if " " in name[:n] else name


def _card_team(name: str) -> str:
    """Kart satırındaki kısa takım adı; kısaltılmış ad da aynı logoyu bulur (takim_logo)."""
    full = normalize_tr_sports_name(name)
    short = _short_team(full)
    for n in (full, short):
        takim_logo.alias(n, name)
    return short


def normalize_tr_sports_name(name: str) -> str:
    out = tr_names.fix_team_name((name or "").strip())
    for src, dst in TURKISH_NAME_MAP:
        out = re.sub(re.escape(src), dst, out, flags=re.IGNORECASE)
    # Tekrar çağrıldığında 'Erzurumsporspor' oluşmasını engelle (idempotent)
    out = re.sub(r"\bErzurum(?!spor)\b", "Erzurumspor", out, flags=re.IGNORECASE)
    out = re.sub(r"\bErzurumspor(?:spor)+\b", "Erzurumspor", out, flags=re.IGNORECASE)
    return out


def get_club_poster_color(team_name: str, fallback: tuple = (30, 58, 138)) -> tuple:
    tl = (team_name or "").lower()
    for kws, primary, _ in CLUB_PRIMARY_HEX:
        if any(k in tl for k in kws):
            return primary
    return fallback


def _cached_team_logo(url: str):
    """Aynı turda (Post + Story, tekrar eden rakipler) her logo bir kez indirilir."""
    return takim_logo.fetch(url)


def _download_team_logo(url: str, size: int = 230) -> Image.Image | None:
    if not url or not url.startswith("http"):
        return None
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200 and len(r.content) > 1000:
            from io import BytesIO
            logo = Image.open(BytesIO(r.content)).convert("RGBA")
            logo.thumbnail((size, size), Image.Resampling.LANCZOS)
            return logo
    except Exception:
        pass
    return None


def build_matchday_poster_image(
    home_team: str,
    away_team: str,
    league_label: str,
    kickoff_tr: str,
    venue: str,
    date_str: str,
    out_path: Path,
    home_logo_url: str = "",
    away_logo_url: str = "",
    is_story: bool = False,
):
    """İki takımın renkli split arka planı, ESPN kulüp logoları ve modern VS tasarımıyla zengin Maç Günü kartı."""
    home_tr = normalize_tr_sports_name(home_team)
    away_tr = normalize_tr_sports_name(away_team)
    venue_tr = normalize_tr_sports_name(venue)

    W, H = (1080, 1920) if is_story else (1080, 1350)
    c_left = get_club_poster_color(home_tr, (30, 64, 175))
    c_right = get_club_poster_color(away_tr, (234, 179, 8))

    # Koyu sinematik taban
    base = Image.new("RGBA", (W, H), (10, 14, 26, 255))
    draw = ImageDraw.Draw(base)

    # Diagonal iki takım renkli split parıltı
    left_tint = (c_left[0], c_left[1], c_left[2], 95)
    right_tint = (c_right[0], c_right[1], c_right[2], 95)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.polygon([(0, 0), (int(W * 0.62), 0), (int(W * 0.38), H), (0, H)], fill=left_tint)
    od.polygon([(int(W * 0.62), 0), (W, 0), (W, H), (int(W * 0.38), H)], fill=right_tint)
    # Orta şerit ince ışık çizgisi
    od.line([(int(W * 0.62), 0), (int(W * 0.38), H)], fill=(255, 255, 255, 65), width=4)
    # İnce stadyum perspektif çizgileri
    for r_size in (260, 420, 600):
        od.ellipse([(W // 2 - r_size, int(H * 0.44) - r_size), (W // 2 + r_size, int(H * 0.44) + r_size)], outline=(255, 255, 255, 24), width=2)
    base = Image.alpha_composite(base, overlay)

    # Üst ve alt koyu vignette (okunaklılık)
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for y in range(260):
        vd.line([(0, y), (W, y)], fill=(8, 12, 24, int(190 * (1 - y / 260))))
    for y in range(H - 360, H):
        vd.line([(0, y), (W, y)], fill=(8, 12, 24, int(215 * ((y - (H - 360)) / 360))))
    base = Image.alpha_composite(base, vig)
    draw = ImageDraw.Draw(base)

    f_badge = load_font(30, bold=True)
    f_meta = load_font(26, bold=False)
    f_team = load_font(44, bold=True)
    f_vs = load_font(48, bold=True)
    f_time = load_font(56, bold=True)
    f_sub = load_font(30, bold=True)
    f_foot = load_font(26, bold=True)

    top_y = 140 if is_story else 78
    draw.rounded_rectangle([(80, top_y), (360, top_y + 62)], radius=12, fill=(255, 255, 255, 245))
    draw.text((220, top_y + 31), "MAÇ GÜNÜ", font=f_badge, fill=(10, 14, 26, 255), anchor="mm")
    draw.rounded_rectangle([(380, top_y), (710, top_y + 62)], radius=12, fill=(*c_right, 235))
    draw.text((545, top_y + 31), league_label[:18], font=f_badge, fill=(*text_on(c_right), 255), anchor="mm")
    draw.text((735, top_y + 18), date_str.split("•")[0].strip(), font=f_meta, fill=(220, 230, 245, 235))

    center_y = int(H * 0.43)
    lx, rx = 270, W - 270
    # Logo daire parıltıları
    for cx, col in ((lx, c_left), (rx, c_right)):
        draw.ellipse([(cx - 150, center_y - 150), (cx + 150, center_y + 150)], fill=(15, 23, 42, 225), outline=(*col, 245), width=6)

    h_logo = _download_team_logo(home_logo_url, size=210)
    a_logo = _download_team_logo(away_logo_url, size=210)
    if h_logo:
        base.alpha_composite(h_logo, (lx - h_logo.width // 2, center_y - h_logo.height // 2))
    else:
        draw.text((lx, center_y), home_tr[:3].upper(), font=load_font(76, bold=True), fill=(255, 255, 255, 255), anchor="mm")
    if a_logo:
        base.alpha_composite(a_logo, (rx - a_logo.width // 2, center_y - a_logo.height // 2))
    else:
        draw.text((rx, center_y), away_tr[:3].upper(), font=load_font(76, bold=True), fill=(255, 255, 255, 255), anchor="mm")

    draw = ImageDraw.Draw(base)
    # Orta VS rozeti
    draw.ellipse([(W // 2 - 58, center_y - 58), (W // 2 + 58, center_y + 58)], fill=(255, 255, 255, 255))
    draw.text((W // 2, center_y), "VS", font=f_vs, fill=(10, 14, 26, 255), anchor="mm")

    # Takım adları
    name_y = center_y + 205
    draw.text((lx, name_y), home_tr[:18], font=f_team, fill=(248, 250, 252, 255), anchor="mm")
    draw.text((rx, name_y), away_tr[:18], font=f_team, fill=(248, 250, 252, 255), anchor="mm")

    # Saat & Stat kutusu
    box_y = name_y + (135 if is_story else 100)
    box_h = 185
    draw.rounded_rectangle([(80, box_y), (W - 80, box_y + box_h)], radius=20, fill=(15, 23, 42, 225), outline=(255, 255, 255, 65), width=2)
    draw.text((W // 2, box_y + 62), f"{kickoff_tr} TSİ", font=f_time, fill=(250, 204, 21, 255), anchor="mm")
    if venue_tr:
        draw.text((W // 2, box_y + 132), venue_tr[:42], font=f_sub, fill=(226, 232, 240, 255), anchor="mm")

    cta_y = box_y + box_h + 44
    draw.text((W // 2, cta_y), "Skor tahmininizi yorumlarda paylaşın!", font=f_sub, fill=(248, 250, 252, 235), anchor="mm")

    fy = 1710 if is_story else 1235
    if not is_story:
        draw.line([(80, fy), (W - 80, fy)], fill=(255, 255, 255, 55), width=2)
        draw.text((W // 2, fy + 44), "@mansetotesispor", font=f_foot, fill=(248, 250, 252, 245), anchor="mm")
    base.convert("RGB").save(out_path, format="JPEG", **kalite.JPEG)


def build_matchday_image(ev: dict, home_tr: str, away_tr: str, lg_label: str, date_str: str, out_path: Path,
                         stats: dict, is_story: bool) -> None:
    """İstatistikli Maç Günü kartı; istatistik yoksa ya da çizim hata verirse sade postere düşer."""
    try:
        if match_day_card.build_card(
            ev, home_tr, away_tr, lg_label, ev.get("venue", ""), date_str, stats, out_path,
            home_logo=_cached_team_logo(ev.get("home_logo", "")), away_logo=_cached_team_logo(ev.get("away_logo", "")),
            logo_fn=_cached_team_logo,
            tv=match_preview.tv_channel(lg_label), is_story=is_story,
        ):
            return
    except Exception as exc:
        print(f"Detaylı maç günü kartı çizilemedi, sade karta dönülüyor: {exc}")
    build_matchday_poster_image(
        home_tr, away_tr, lg_label, ev["tr_time"], ev.get("venue", ""), date_str, out_path,
        ev.get("home_logo", ""), ev.get("away_logo", ""), is_story=is_story,
    )


def run_fixture_demo(now_tr: datetime, data: dict) -> bool:
    """Yalnız deneme modu (workflow: mode=fikstur + dry_run): önümüzdeki 7 günün fikstür kaynaklarını (Maçkolik futbol
    ve basketbol, ESPN, EuroLeague API) loga yazar; EuroLeague'li ilk gün için carousel'i (Süper Lig ayrı) ve Süper Lig'li
    ilk gün için Süper Lig fikstür Reels'ini dryrun_out/ klasörüne üretir. Yayın ve posted.json yok."""
    if not DRY_RUN:
        print("::error::fikstur modu yalnız deneme modunda (dry_run) çalışır.")
        return False
    out_dir = Path("dryrun_out")
    out_dir.mkdir(exist_ok=True)
    base = now_tr - timedelta(hours=4)
    guides = {"beIN": fetch_bein_guide(now_tr), "TRT": fetch_trt_guide(now_tr), "Hürriyet": fetch_hurriyet_guide(now_tr),
              "Live Soccer TV": fetch_lstv_guide(now_tr)}
    for src, g in guides.items():
        print(f"[KANAL] {src}: {len(g)} kayıt; " + "; ".join(f"{e[0]} {e[1] or e[3]} {e[2][:50]}" for e in g[:6]))
    el_day = sl_day = None
    for ahead in range(0, 7):
        day = base + timedelta(days=ahead)
        groups = collect_fixture_groups(day, now_tr)
        print(f"[FİKSTÜR] {day:%Y-%m-%d}: " + ", ".join(f"{k} {len(v)}" for k, v in groups.items()))
        if groups.get("EuroLeague") and el_day is None:
            el_day = (day, groups)
        if groups.get("Süper Lig") and sl_day is None:
            sl_day = (day, groups)
        if el_day and sl_day:
            break
    ok = False
    day, groups = el_day or (base, collect_fixture_groups(base, now_tr))
    groups = dict(groups)
    sl_rows = groups.pop("Süper Lig", [])
    selected_m, pages = plan_fixture_carousel(groups)
    if selected_m:
        rows = add_exact_channels([m[2] for m in selected_m], now_tr)
        pages = [(t, sub, add_exact_channels(r, now_tr)) for t, sub, r in pages]
        dstr = day.strftime("%d.%m.%Y")
        n_total = sum(len(v) for v in groups.values())
        build_table_card_image("GÜNÜN FİKSTÜRÜ", "BUGÜN HANGİ MAÇLAR VAR?",
                               f"Öne çıkanlar • {n_total} maç, kaydır" if pages else "Tüm başlama saatleri TSİ",
                               rows, "", dstr, out_dir / "fikstur_1_one_cikanlar.jpg", is_story=False, by_country=True)
        for i, (t, sub, r) in enumerate(pages, start=2):
            slug = re.sub(r"[^a-z0-9]+", "_", _fold_tr(t)).strip("_")[:20]
            build_table_card_image("GÜNÜN FİKSTÜRÜ", t, sub, r, "", dstr, out_dir / f"fikstur_{i}_{slug}.jpg", is_story=False)
        cap = (f"[GÜNÜN FİKSTÜRÜ] {dstr} Maç Programı\n\n" + country_caption(rows)
               + ("\n\nSüper Lig maçları ayrı Reels'te." if sl_rows else ""))
        (out_dir / "fikstur_aciklama.txt").write_text(cap, encoding="utf-8")
        print(f"[FİKSTÜR] Carousel {dstr}: {1 + len(pages)} slayt, {n_total} maç (Süper Lig ayrı: {len(sl_rows)} maç)")
        ok = True
    if not sl_day:  # Süper Lig arası: ilk Süper Lig gününü ESPN'den bul (Maçkolik'i art arda yormadan)
        for ahead in range(7, 46):
            day = base + timedelta(days=ahead)
            evs = [ev for ev in fetch_espn_scoreboard("soccer", "tur.1", day.strftime("%Y%m%d"))
                   if ev["tr_date"] == day.strftime("%Y-%m-%d") and ev["state"] == "pre"]
            if evs:
                sl_day = (day, {"Süper Lig": [(1, ev["tr_time"], f"{ev['tr_time']} | {_card_team(ev['home'])}-"
                                               f"{_card_team(ev['away'])} (Süper Lig)") for ev in evs]})
                print(f"[FİKSTÜR] İlk Süper Lig günü (ESPN): {day:%Y-%m-%d}, {len(evs)} maç")
                break
    if sl_day:
        day, g = sl_day
        rows = add_exact_channels([m[2] for m in g["Süper Lig"]], now_tr)
        res = build_superlig_fixture_reel(rows, day, data)
        if res and OUTPUT_REEL.exists():
            shutil.copyfile(OUTPUT_REEL, out_dir / "superlig_fikstur_reels.mp4")
            (out_dir / "superlig_fikstur_aciklama.txt").write_text(superlig_fixture_caption(rows, day), encoding="utf-8")
            print(f"[FİKSTÜR] Süper Lig Reels {day:%d.%m.%Y}: {len(rows)} maç")
            ok = True
    else:
        print("[FİKSTÜR] Önümüzdeki 7 günde Süper Lig maçı bulunamadı.")
    (out_dir / "fikstur_teshis.txt").write_text("\n".join(FIXTURE_DIAG), encoding="utf-8")
    print("\n".join(f"[TEŞHİS] {x}" for x in FIXTURE_DIAG))
    return ok


def run_matchday_card_demo(now_tr: datetime) -> bool:
    """Yalnız deneme modu (workflow: mode=mac_gunu_karti + dry_run): önümüzdeki 35 günün ilk 4 büyük kulüp Süper Lig
    maçı için Maç Günü kartını (Post + Story) dryrun_out/ klasörüne çizer. Yayın ve posted.json yok."""
    if not DRY_RUN:
        print("::error::mac_gunu_karti modu yalnız deneme modunda (dry_run) çalışır.")
        return False
    out_dir = Path("dryrun_out")
    out_dir.mkdir(exist_ok=True)
    n = 0
    for ahead in range(0, 36):
        for ev in fetch_espn_scoreboard("soccer", "tur.1", (now_tr + timedelta(days=ahead)).strftime("%Y%m%d")):
            if ev["state"] != "pre" or not match_preview._is_big(f"{ev['home']} {ev['away']}", "tur.1", ()):
                continue
            home_tr, away_tr = normalize_tr_sports_name(ev["home"]), normalize_tr_sports_name(ev["away"])
            stats = match_day_card.fetch_stats(ev, "tur.1")
            n += 1
            for story in (False, True):
                build_matchday_image(ev, home_tr, away_tr, "SÜPER LİG", datetime.strptime(ev["tr_date"], "%Y-%m-%d").strftime("%d.%m.%Y"),
                                     out_dir / f"mac_gunu_{n}_{'story' if story else 'post'}.jpg", stats, is_story=story)
            print(f"Maç günü kartı denemesi {n}: {home_tr} - {away_tr}")
            for kind in ("post", "story"):  # denetçi bu tasarımda yanlış alarm veriyor mu?
                son_denetim.gate("story", [out_dir / f"mac_gunu_{n}_{kind}.jpg"], "", "@mansetotesispor")
            if n >= 4:
                return True
    return n > 0


def try_big_club_matchday_card(now_tr: datetime, data: dict, date_str: str) -> bool:
    """Türk büyük kulüplerinin bugün oynanacak maçını Editör kontrolünde gün içinde Post + Story olarak paylaşır."""
    if not (9 <= now_tr.hour <= 19):
        return False
    today_key = now_tr.strftime("%Y-%m-%d")
    today_espn = now_tr.strftime("%Y%m%d")
    posted_md = {_norm_key(k) for k in data.get("posted_matchdays", [])}
    target_leagues = [
        ("soccer", "tur.1", "SÜPER LİG"),
        ("soccer", "uefa.champions", "ŞAMPİYONLAR LİGİ"),
        ("soccer", "uefa.europa", "AVRUPA LİGİ"),
        ("soccer", "uefa.europa.conf", "KONFERANS LİGİ"),
    ]
    big_kws = ("galatasaray", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas", "trabzonspor", "başakşehir", "basaksehir")
    for sport, lg, lg_label in target_leagues:
        for ev in fetch_espn_scoreboard(sport, lg, today_espn):
            if ev["state"] != "pre" or ev["tr_date"] != today_key:
                continue
            match_text = f"{ev['home']} {ev['away']}".lower()
            if not any(b in match_text for b in big_kws):
                continue
            md_key = f"{today_key}|{lg}|{ev['home']}|{ev['away']}"
            if _norm_key(md_key) in posted_md:
                continue
            home_tr = normalize_tr_sports_name(ev['home'])
            away_tr = normalize_tr_sports_name(ev['away'])
            headline = f"{home_tr} - {away_tr}"
            # Detaylı kart (puan grafiği, son 5 maç, karşılaştırma, aralarındaki maçlar); veri yoksa sade poster
            _md_stats = match_day_card.fetch_stats(ev, lg)
            build_matchday_image(ev, home_tr, away_tr, lg_label, date_str, POST_IMAGE, _md_stats, is_story=False)
            _md_lines = match_day_card.caption_lines(_md_stats, home_tr, away_tr)
            caption = sanitize_and_validate_caption(
                f"[MAÇ GÜNÜ] {headline} ({lg_label})\n\n"
                f"Bugün saat {ev['tr_time']} TSİ'de başlayacak karşılaşmada skor tahmininizi yorumlarda paylaşın.\n\n"
                + (f"{_md_lines}\n\n" if _md_lines else "")
                + f"@mansetotesispor\n#maçgünü #süperlig #futbol #ManşetÖtesiSpor"
            )
            _p_ok = publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
            if _p_ok:
                # Post çıktığı an kaydet: Story adımı Meta hatasıyla (sys.exit) biterse aynı maç tekrar paylaşılmasın
                data.setdefault("posted_matchdays", []).append(md_key)
                data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
                save_posted(data)
            build_matchday_image(ev, home_tr, away_tr, lg_label, date_str, STORY_IMAGE, _md_stats, is_story=True)
            _s_ok = publish_story(upload_to_imgbb(STORY_IMAGE))
            if md_key not in data.get("posted_matchdays", []):
                data.setdefault("posted_matchdays", []).append(md_key)
            if _s_ok:
                data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("EDİTÖR MAÇ GÜNÜ", headline, f"{lg_label} • {ev['tr_time']} TSİ (Post + Story)")
            return True
    return False


def editor_audit_published_post(media_id: str, expected_type: str, caption: str = ""):
    """Editör Yayın Sonrası Denetçi: gönderinin gerçekten yayında olduğunu API'den doğrular, hata/uyarıları bildirir."""
    warnings = []
    permalink = ""
    if media_id and not account_guard.nonessential_api_allowed():
        pass  # Meta API kısıtlı (soğuma/limit/yüksek kota): canlı doğrulama GET'i atlanır
    elif media_id:
        # Mert (run_post_publish_team) aynı gönderiyi az önce doğruladıysa verify_published_media önbellekten döner (ikinci GET yok)
        _ok, _info = verify_published_media(media_id, IG_ACCESS_TOKEN, requests_mod=requests)
        if _ok:
            permalink = _info if _info != "skipped" else ""
        else:
            warnings.append(f"Canlı doğrulama başarısız: {_info}")
    else:
        warnings.append("Yayın sonrası media_id alınamadı")

    if expected_type != "STORIES" and caption:
        if re.search(r"\s+['’](nin|nın|nun|nün|de|da|e|a)\b", caption, flags=re.IGNORECASE):
            warnings.append("Açıklamada kesme işareti boşluğu tespit edildi")
        if "@mansetotesispor" not in caption.lower():
            warnings.append("Açıklamada @mansetotesispor imzası eksik")
        tags = [w.lower() for w in re.findall(r"#[\wçğıöşüÇĞİÖŞÜ]+", caption)]
        if len(tags) != len(set(tags)):
            warnings.append("Tekrarlanan hashtag tespit edildi")
        if any(b in caption.lower() for b in ("haberi paylaş", "abonelik için lütfen", "okur temsilcimize", "has üzerinden")):
            warnings.append("Açıklamada ajans reklam/abonelik metni sızması tespit edildi")

    if warnings:
        msg = " | ".join(warnings)
        print(f"::warning::EDİTÖR YAYIN UYARISI [{expected_type}]: {msg}")
        write_step_summary("EDİTÖR YAYIN DENETİMİ ⚠️", f"{expected_type} UYARI", f"{msg}" + (f" • {permalink}" if permalink else ""))
    else:
        print(f"EDİTÖR YAYIN DENETİMİ ✅ [{expected_type}] sorunsuz yayında: {permalink}")
        write_step_summary("EDİTÖR YAYIN DENETİMİ ✅", f"{expected_type} TEMİZ", permalink or media_id)


def _feed_paused() -> bool:
    """Akış gönderisi duraklatması (doğrulanmış 2207051 sonrası): Post/Carousel yayınlanmaz, Story/Reels sürer."""
    return (not DRY_RUN) and account_guard.feed_paused()


def _latest_media() -> list:
    """Hesaptaki son gönderiler (açıklama + zaman): diğer şeridin az önce yayınladığını görmek için. Hata olursa boş."""
    try:
        r = requests.get(f"{GRAPH_BASE}/{IG_USER_ID}/media",
                         params={"fields": "caption,timestamp", "limit": 8, "access_token": IG_ACCESS_TOKEN}, timeout=20)
        return (r.json() or {}).get("data", []) if r.status_code < 400 else []
    except Exception as exc:
        print(f"Son gönderiler okunamadı: {type(exc).__name__}")
        return []


def _acil_gate(caption: str) -> bool:
    """Acil/normal şerit uyumu (acil.py). False: aynı içerik diğer şeritten az önce çıktı."""
    return DRY_RUN or acil.before_publish(caption, son_denetim.current_article, _latest_media, _is_duplicate_event_24h)


def _final_gate(kind: str, caption: str = "", urls: list | None = None, default: Path | None = None,
                cover: Path | None = None) -> str | None:
    """Her yayının zorunlu son kapısı (son_denetim.gate). None = denetim engelledi, yayın yapılmaz. Dönen açıklama düzeltilmiş
    olabilir. Yüklenen adreslerin yerel dosyaları denetlenir; bilinmiyorsa `default` (POST_IMAGE/STORY_IMAGE)."""
    if not _acil_gate("" if kind == "story" else caption):
        son_denetim.note_duplicate(kind, caption)
        return None
    images = [p for p in (_HOSTED_LOCAL_PATHS.get(u) or default for u in urls or []) if p]
    return son_denetim.gate(kind, images, caption, handle="@mansetotesispor", video=OUTPUT_REEL if kind == "reel" else None,
                            notify=send_ops_notification, cover=cover)


_x_cards: list = []  # yayınlanan Reels bir karttan üretildiyse o kartlar (X paylaşımı)


def _kart_reels(kind: str, image_urls: list, caption: str, default: Path | None = None) -> bool | None:
    """Tek görselli gönderiyi (akış duraklatılmışken carousel'ı da) Reels olarak yayınlar (post_reels.py).
    None: video üretilemedi (çağıran eski yola döner ya da atlar); aksi halde yayın sonucu. Sayaçlar ve kilitler
    çağıranda aynen işler (posts/originals artar, reels artmaz); hesap koruma bunu Reels yayını olarak görür."""
    images = [_HOSTED_LOCAL_PATHS.get(u) or default for u in image_urls]
    if not GITHUB_REPOSITORY or not images or not all(p and Path(p).exists() for p in images):
        return None
    reel_kart = (kind, image_urls, default)
    esi = post_reels.dikey(images[0]) if len(images) == 1 else None
    if esi:
        images, reel_kart = [esi], (kind, [str(esi)], esi)
    data = account_guard._bound["data"]
    data = {} if data is None else data
    try:
        music = post_reels.render(images, OUTPUT_REEL, data=data, profile="sport", synth_wav_fn=_video_synth_wav)
        video_url = push_reel_to_github()
        if not video_url:
            raise RuntimeError("video barındırılamadı")
    except Exception as exc:
        print(f"::warning::Kart Reels'e çevrilemedi: {str(exc)[:200]}")
        return None
    if music:
        caption = video_reels.append_credit(caption, video_reels.credit_line([music]))
    global _reel_has_publisher_video
    _reel_has_publisher_video = False
    global _x_cards
    _x_cards = [_HOSTED_LOCAL_PATHS.get(u) or default for u in image_urls]  # X'e video yerine kartın kendisi
    try:
        ok = publish_reel(video_url, caption, kart=reel_kart)
    finally:
        _x_cards = []
    if ok and music:
        video_reels.record_licenses(data, [music], "kart Reels")
    return bool(ok)


def _skip_feed_turn() -> None:
    """Akış duraklatılmış ve Reels de üretilemedi: bu tur atlanır. Başka yayın yapılmaz ve özel paylaşımın
    'yapıldı' işaretleri geri alınır (son_denetim.run_special), duraklama sonrası yeniden denenir."""
    global _PUBLISH_HALTED
    _PUBLISH_HALTED = True
    son_denetim.skip_turn()


def _tema_text(caption: str) -> str:
    """Özel gün çerçevesinin hassas haber denetimine bakacağı metin."""
    a = son_denetim.current_article or {}
    return f"{caption} {a.get('title', '')} {a.get('summary', '')}"


def _tema_url(url: str, caption: str = "", default: Path | None = None) -> str:
    """Özel gün teması (tema.py): görseli ve varsa 9:16 eşini temalayıp yeniden yükler. Tema yoksa adres aynen döner."""
    local = _HOSTED_LOCAL_PATHS.get(url) or default
    text = _tema_text(caption)
    if not local or not tema.current(text):
        return url
    twin = post_reels.dikey(local)
    sahne = hf_kart.scene(twin or local)  # çerçeve kartı yeniden yazar; sahne kaybolursa video kancasız ve sabit kalır
    if not tema.image(local, text) and not tema.done(local):
        return url
    if twin:
        tema.image(twin, text)
        post_reels.dikey_kaydet(local, twin)
    if sahne:
        hf_kart.register(twin or local, {**sahne, "theme": text})  # videoya çerçeveyi hf_kart.reel ekler
    try:
        return upload_to_imgbb(Path(local))
    except Exception as exc:  # tema yayını düşürmez
        print(f"::warning::Temalı görsel yüklenemedi, temasız adresle devam: {str(exc)[:160]}")
        return url


def publish_feed_post(image_url: str, caption: str):
    # --- 7 AJANLI YÖNETİM KURULU (YAYIN ÖNCESİ: DENİZ, KEREM, ECE, KAAN) ---
    try:
        _title_hint = (caption or "").splitlines()[0][:120]
        _board = run_management_board_review(
            image_path=POST_IMAGE if POST_IMAGE.exists() else "",
            title=_title_hint,
            caption=caption,
            page_handle="@mansetotesispor",
            use_ai=False,  # görsel ve metin okuması son denetimde (_final_gate)
        )
        print("Yönetim Kurulu (Post):", " | ".join(_board.get("log", [])))
        if not _board.get("approved", True):
            _why = ", ".join(_board.get("issues", [])) or _board.get("rejected_by", "RED")
            print(f"::warning::Post Yönetim Kurulu tarafından durduruldu: {_why}")
            send_ops_notification("Manşet Ötesi Spor • Post Durduruldu", f"Başlık: {_title_hint}\nSebep: {_why}", level="warn")
            return False
        if _board.get("caption"):
            caption = _board["caption"]
    except Exception as _be:
        print(f"Yönetim Kurulu (Post) yedek geçiş: {_be}")
    if _PUBLISH_HALTED:
        print("::warning::Bu turda yayın doğrulamasıyla Meta hatası görüldü; ek yayın yapılmıyor (Post).")
        return False
    image_url = _tema_url(image_url, caption, POST_IMAGE)
    _reels = _kart_reels("post", [image_url], caption, POST_IMAGE)  # her tek Post Reels olarak çıkar
    if _reels is not None:
        return _reels
    if _feed_paused():
        print("Akış gönderileri duraklatıldı (2207051 sonrası) ve Reels üretilemedi; Post atlanıyor.")
        _skip_feed_turn()
        return False
    caption = _guard_caption(caption, "Post")
    if caption is not None:
        caption = _final_gate("post", caption, [image_url], POST_IMAGE)
    if caption is None or not _pre_publish_gate("Post"):
        return False
    _note_publish_attempt(caption)
    c_resp = requests.post(
        f"{GRAPH_BASE}/{IG_USER_ID}/media",
        data={"image_url": image_url, "caption": caption, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    if _is_media_fetch_error(c_resp) and POST_IMAGE.exists() and GITHUB_REPOSITORY:
        print("Instagram 2207052 (Spor Post) — yedek URL kontrol ediliyor...")
        fb_url = _meta_media_fallback_url(POST_IMAGE, "Post")
        if fb_url:
            c_resp = requests.post(f"{GRAPH_BASE}/{IG_USER_ID}/media", data={"image_url": fb_url, "caption": caption, "access_token": IG_ACCESS_TOKEN}, timeout=30)
        # fb_url boşsa ilk yanıt ig_check_response'a gider: 2207052 turu güvenle atlar (haber işaretlenmez, sonraki tura kalır)
    creation_id = ig_check_response(c_resp, "post_create")["id"]
    wait_for_container(creation_id)
    p_resp = _post_media_publish(creation_id)
    pub_id = ig_check_response(p_resp, "post_publish").get("id", "")
    print("Spor gönderisi başarıyla yayınlandı.")
    x_paylasim.queue(caption, images=[POST_IMAGE])
    account_guard.note_caption(caption)
    try:
        _pp = run_post_publish_team(
            media_id=pub_id, access_token=IG_ACCESS_TOKEN,
            image_path=POST_IMAGE if POST_IMAGE.exists() else "",
            title=(caption or "").splitlines()[0][:120], caption=caption,
            bot_label="Manşet Ötesi Spor",
            hide_spam_fn=None,  # yeni yayınlanan gönderide yorum yoktur: boşuna Graph çağrısı yapma
            first_comment_fn=post_first_summary_comment if account_guard.first_comment_enabled() else None,  # varsayılan kapalı (ENABLE_FIRST_COMMENT=1)
            notify_fn=send_ops_notification,
            skip_graph=not account_guard.nonessential_api_allowed(),
        )
        print("Yayın Sonrası Ekip (Mert/Selin/Barış):", _pp.get("mert", {}).get("ok"), "kritik=", len(_pp.get("critical_issues", [])))
    except Exception as _ppe:
        print(f"Yayın sonrası ekip uyarısı: {_ppe}")
    editor_audit_published_post(pub_id, "IMAGE", caption)
    return True




def publish_carousel_post(image_urls: list[str], caption: str, review_image: Path | None = None):
    """Birden fazla görseli Instagram Carousel (çoklu fotoğraf) gönderisi olarak yayınlar.
    Sayfalar animasyonlu Reels olarak çıkar (carousel erişimi ~3); video üretilemezse ve akış açıksa carousel."""
    # Yönetim Kurulu carousel'ı da denetler (ilk slayt + açıklama); reddederse yayın yapılmaz
    try:
        _cboard = run_management_board_review(
            image_path=review_image if review_image and Path(review_image).exists() else "",
            title=(caption or "").splitlines()[0][:120],
            caption=caption,
            page_handle="@mansetotesispor",
            use_ai=False,  # görsel ve metin okuması son denetimde (_final_gate)
        )
        print("Yönetim Kurulu (Carousel):", " | ".join(_cboard.get("log", [])))
        if not _cboard.get("approved", True):
            _cwhy = ", ".join(_cboard.get("issues", [])) or _cboard.get("rejected_by", "RED")
            print(f"::warning::Carousel Yönetim Kurulu tarafından durduruldu: {_cwhy}")
            send_ops_notification("Manşet Ötesi Spor • Carousel Durduruldu", f"Sebep: {_cwhy}", level="warn")
            return ""
        if _cboard.get("caption"):
            caption = _cboard["caption"]
    except Exception as _cbe:
        print(f"Yönetim Kurulu (Carousel) yedek geçiş: {_cbe}")
    if _PUBLISH_HALTED:
        print("::warning::Bu turda yayın doğrulamasıyla Meta hatası görüldü; ek yayın yapılmıyor (Carousel).")
        return ""
    image_urls = [_tema_url(u, caption) for u in image_urls]
    _reels = _kart_reels("carousel", image_urls[:10], sanitize_and_validate_caption(caption))
    if _reels is not None:
        return "reels" if _reels else ""
    if _feed_paused():
        print("Akış duraklatıldı ve slayt videosu üretilemedi; carousel atlanıyor.")
        _skip_feed_turn()
        return ""
    caption = _guard_caption(sanitize_and_validate_caption(caption), "Carousel")
    if caption is not None:
        caption = _final_gate("carousel", caption, image_urls[:10], review_image)
    if caption is None or not _pre_publish_gate("Carousel"):
        return ""
    _note_publish_attempt(caption)
    child_ids = []
    for url in image_urls[:10]:
        c_resp = requests.post(
            f"{GRAPH_BASE}/{IG_USER_ID}/media",
            data={"image_url": url, "is_carousel_item": "true", "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        )
        if _is_media_fetch_error(c_resp):
            # Instagram ImgBB görselini indiremedi (2207052): aynı slaytı GitHub Raw (media dalı) ile yeniden dene
            _local = _HOSTED_LOCAL_PATHS.get(url)
            if _local is not None and Path(_local).exists() and GITHUB_REPOSITORY:
                print("Instagram 2207052 (Carousel slaytı) — yedek URL kontrol ediliyor...")
                _fb_url = _meta_media_fallback_url(_local, "Carousel slaytı")
                if _fb_url:
                    try:
                        c_resp = requests.post(
                            f"{GRAPH_BASE}/{IG_USER_ID}/media",
                            data={"image_url": _fb_url, "is_carousel_item": "true", "access_token": IG_ACCESS_TOKEN},
                            timeout=30,
                        )
                    except Exception as _fbe:
                        print(f"GitHub Raw yedek hatası (carousel): {_fbe}")
            if _is_media_fetch_error(c_resp):
                print(f"::warning::Carousel slaytı indirilemedi (2207052), bu tur güvenli şekilde atlanıyor: {c_resp.text[:220]}")
                try:
                    send_ops_notification("Manşet Ötesi Spor • Carousel Yayınlanamadı (2207052)", f"Instagram slayt görselini indiremedi: {url}", level="warn")
                except Exception:
                    pass
                return ""
        cid = ig_check_response(c_resp, "carousel_item")["id"]
        wait_for_container(cid)
        child_ids.append(cid)

    p_create = requests.post(
        f"{GRAPH_BASE}/{IG_USER_ID}/media",
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": caption,
            "access_token": IG_ACCESS_TOKEN,
        },
        timeout=30,
    )
    parent_id = ig_check_response(p_create, "carousel_create")["id"]
    wait_for_container(parent_id)
    p_pub = _post_media_publish(parent_id)
    pub_id = ig_check_response(p_pub, "carousel_publish").get("id", "")
    print(f"Carousel ({len(child_ids)} slayt) başarıyla yayınlandı.")
    slides = [_HOSTED_LOCAL_PATHS.get(u) for u in image_urls[:10]]
    x_paylasim.queue(caption, images=[s for s in (slides[1:] if len(slides) > 4 else slides) if s])  # kapak başlığı metinde var
    account_guard.note_caption(caption)
    editor_audit_published_post(pub_id, "CAROUSEL_ALBUM", caption)
    return pub_id


STORY_VIDEO = Path("story_video.mp4")
STORY_VIDEO_MAX_SEC = 58.0   # Instagram Story videosu en çok 60 sn
_STORY_PAGES: dict = {}      # Story görselinin adresi -> animasyonlu videonun sayfaları
_STORY_CLIPS: dict = {}      # Story görselinin adresi -> (hazır video, denetlenecek son kare)


def with_video(image_url: str, cards: list) -> str:
    """Maç/sonuç listesi Story'si (kullanıcı isteği 23.12.2026): publish_story bu kartları satır satır gelen, sayfa sayfa
    ilerleyen video olarak yayınlar. Video üretilemezse image_url'deki sabit görsel yayınlanır."""
    _STORY_PAGES[image_url] = list(cards)
    return image_url


def _story_video(cards: list | None) -> str:
    """Story videosunu üretip barındırır; "" = sabit görselle devam."""
    if not cards or not GITHUB_REPOSITORY or not all(Path(c).exists() for c in cards):
        return ""
    try:
        post_reels.render(cards, STORY_VIDEO, profile="sport", synth_wav_fn=_video_synth_wav,
                          max_total=STORY_VIDEO_MAX_SEC, own_music=True)
        url = publish_media(STORY_VIDEO, GITHUB_REPOSITORY)
        time.sleep(15)
        return url
    except Exception as exc:
        print(f"::warning::Story videosu üretilemedi, sabit görselle devam: {str(exc)[:200]}")
        return ""


def _story_clip(clip: Path) -> str:
    """Hazır Story videosunu barındırır; "" = sabit görselle devam."""
    if not GITHUB_REPOSITORY or not Path(clip).exists():
        return ""
    try:
        url = publish_media(Path(clip), GITHUB_REPOSITORY)
        time.sleep(15)
        return url
    except Exception as exc:
        print(f"::warning::Story videosu barındırılamadı, sabit görselle devam: {str(exc)[:200]}")
        return ""


def publish_story(image_url: str):
    cards = _STORY_PAGES.pop(image_url, None)
    clip = _STORY_CLIPS.pop(image_url, None)
    # --- 7 AJANLI YÖNETİM KURULU (STORY: DENİZ, KEREM, ECE, KAAN) ---
    try:
        _sboard = run_management_board_review(
            image_path=STORY_IMAGE if STORY_IMAGE.exists() else "",
            title="Story Paylaşımı",
            page_handle="@mansetotesispor",
            use_ai=False,  # görsel ve metin okuması son denetimde (_final_gate)
        )
        print("Yönetim Kurulu (Story):", " | ".join(_sboard.get("log", [])))
        if not _sboard.get("approved", True):
            _swhy = ", ".join(_sboard.get("issues", [])) or _sboard.get("rejected_by", "RED")
            print(f"::warning::Story Yönetim Kurulu tarafından durduruldu: {_swhy}")
            send_ops_notification("Manşet Ötesi Spor • Story Durduruldu", f"Sebep: {_swhy}", level="warn")
            return False
    except Exception as _sbe:
        print(f"Yönetim Kurulu (Story) yedek geçiş: {_sbe}")
    if _PUBLISH_HALTED:
        print("::warning::Bu turda yayın doğrulamasıyla Meta hatası görüldü; ek yayın yapılmıyor (Story).")
        return False
    image_url = _tema_url(image_url, "", STORY_IMAGE)
    for card in cards or []:
        tema.image(card, _tema_text(""))
    if clip:
        tema.video(clip[0], _tema_text(""))
        tema.image(clip[1], _tema_text(""))
    if not cards and not clip and hf_kart.scene(STORY_IMAGE):
        cards = [STORY_IMAGE]  # haber Story'si: kart HyperFrames ile hareketli video olur
    video_url = _story_clip(clip[0]) if clip else _story_video(cards)
    if video_url and clip:
        cards = [clip[1]]
    if video_url:  # videodaki bütün sayfalar denetlenir
        _HOSTED_LOCAL_PATHS.update({str(c): Path(c) for c in cards})
        gate_urls = [str(c) for c in cards]
    else:
        gate_urls = [image_url]
    if _final_gate("story", "", gate_urls, STORY_IMAGE) is None or not _pre_publish_gate("Story"):
        return False
    _note_publish_attempt("")
    if video_url:
        c_resp = requests.post(
            f"{GRAPH_BASE}/{IG_USER_ID}/media",
            data={"video_url": video_url, "media_type": "STORIES", "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        )
        creation_id = ig_check_response(c_resp, "story_create")["id"]
        wait_for_container(creation_id, video=True)
        p_resp = _post_media_publish(creation_id, kind="story")
        pub_id = ig_check_response(p_resp, "story_publish").get("id", "")
        print("Spor Story (video) başarıyla yayınlandı.")
        editor_audit_published_post(pub_id, "STORIES")
        return "video"
    target_url = image_url
    if not _ensure_public_image_ok(target_url, wait_sec=3) and STORY_IMAGE.exists() and GITHUB_REPOSITORY:
        print("ImgBB URL dogrulamasi basarisiz, GitHub Raw URL deneniyor...")
        target_url = upload_image_to_github_raw(STORY_IMAGE)
        time.sleep(4)

    c_resp = requests.post(
        f"{GRAPH_BASE}/{IG_USER_ID}/media",
        data={"image_url": target_url, "media_type": "STORIES", "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    if _is_media_fetch_error(c_resp) and STORY_IMAGE.exists() and GITHUB_REPOSITORY:
        print("Instagram 2207052 (ImgBB cekemedi) — yedek URL kontrol ediliyor...")
        fallback_url = _meta_media_fallback_url(STORY_IMAGE, "Story")
        if not fallback_url:
            # Yedek erişilemiyor / deneme hakkı bitti: Meta'ya ikinci istek yok, Story sonraki tura kalır
            print("::warning::Story yedek URL ile denenmedi (2207052); bu tur atlanıyor.")
            return False
        c_resp = requests.post(
            f"{GRAPH_BASE}/{IG_USER_ID}/media",
            data={"image_url": fallback_url, "media_type": "STORIES", "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        )
        if _is_media_fetch_error(c_resp):
            print(f"::warning::Spor Story medya indirme hatasi (2207052) tekrar denemede de surdu: {c_resp.text[:220]}")
            try:
                send_ops_notification("Spor Story Yayınlanamadı (2207052)", f"Instagram görseli indiremedi: {fallback_url}", level="warn")
            except Exception:
                pass
            return False
    creation_id = ig_check_response(c_resp, "story_create")["id"]
    wait_for_container(creation_id)
    p_resp = _post_media_publish(creation_id, kind="story")
    pub_id = ig_check_response(p_resp, "story_publish").get("id", "")
    print("Spor Story başarıyla yayınlandı.")
    editor_audit_published_post(pub_id, "STORIES")
    return True



_reel_has_publisher_video = False  # OUTPUT_REEL haber sitesinin videosundan mı üretildi (Facebook'a yüklenmez)
_last_reel_caption = ""  # son yayınlanan Reels'in Instagram'a giden (denetimden geçmiş) açıklaması


def publish_reel(video_url: str, caption: str, kart: tuple | None = None, cover: dict | str | None = None, trial: bool = False):
    """kart=(tür, görsel adresleri, yedek dosya): video bir karttan üretildiyse son denetim kartın kendisini okur.
    cover: kapak.build bilgileri (title, chip, photo, logos) ya da hazır JPEG yolu. trial: bir haftalık deneme Reels'i adayı (deneme_reels.py)."""
    if _PUBLISH_HALTED:
        print("::warning::Bu turda yayın doğrulamasıyla Meta hatası görüldü; ek yayın yapılmıyor (Reels).")
        return False
    caption = _guard_caption(caption, "Reels")
    if caption is not None:
        if kart:  # liste kartında kapak, satırların hepsi dolu kare (kart zaten son denetimden geçer)
            cover_file = post_reels.cover(_HOSTED_LOCAL_PATHS.get(kart[1][0]) or kart[2], REEL_COVER) if kart[1] else None
        elif isinstance(cover, str):  # oyun/quiz/sıralama: YouTube ile aynı renkli kapak (shorts_kanca)
            cover_file = cover or None
        else:
            cover_file = kapak.build(OUTPUT_REEL, REEL_COVER, profile="sport", **cover) if cover else None
        if not kart:  # özel gün çerçevesi; karttan üretilen videoda kartlar zaten temalı
            _text = _tema_text(caption or "")
            if caption is not None and GITHUB_REPOSITORY and (tema.video(OUTPUT_REEL, _text) or tema.done(OUTPUT_REEL)):
                video_url = publish_media(OUTPUT_REEL, GITHUB_REPOSITORY)
                time.sleep(15)
                if cover_file:
                    tema.image(cover_file, _text)
        caption = _final_gate(kart[0], caption, kart[1], kart[2]) if kart else _final_gate("reel", caption, **({"cover": cover_file} if cover_file else {}))
    if caption is None or not _pre_publish_gate("Reels"):
        return False
    _note_publish_attempt(caption)
    base = {"media_type": "REELS", "video_url": video_url, "caption": caption, "thumb_offset": "500",
            "access_token": IG_ACCESS_TOKEN}
    extra = {}
    if cover_file and GITHUB_REPOSITORY:
        try:
            extra["cover_url"] = publish_media(cover_file, GITHUB_REPOSITORY)
        except Exception as exc:
            print(f"Kapak yüklenemedi ({str(exc)[:120]}); videodan kare kullanılacak.")
    data = account_guard._bound["data"]
    trial_fields = deneme_reels.params(data) if trial and data is not None else {}

    def _create(fields: dict):
        return requests.post(f"{GRAPH_BASE}/{IG_USER_ID}/media", data={**base, **fields}, timeout=30)

    c_resp = _create({**extra, **(trial_fields or {"share_to_feed": "true"})})
    if (extra or trial_fields) and deneme_reels.refused(c_resp):
        # Meta ek alanı reddetti: aynı video sade hâliyle paylaşılır, tur boşa gitmez
        print(f"::warning::Reels ek alanları reddedildi, sade paylaşılıyor: {c_resp.text[:220]}")
        if trial_fields:
            deneme_reels.note_refused(data, c_resp.text)
            trial_fields = {}
        c_resp = _create({"share_to_feed": "true"})
    creation_id = ig_check_response(c_resp, "reel_create")["id"]
    try:
        wait_for_container(creation_id, video=True)
        p_resp = _post_media_publish(creation_id)
        pub_id = ig_check_response(p_resp, "reel_publish").get("id", "")
    except SystemExit as exc:
        if trial_fields and exc.code:  # deneme Reels'i işlenemedi/yayınlanamadı: sonraki turlar normal paylaşsın
            deneme_reels.note_refused(data, "konteyner ya da yayın hatası")
            save_posted(data)
        raise
    print("Spor Reels başarıyla yayınlandı.")
    if trial_fields:
        deneme_reels.record(data, pub_id)
        print("Deneme Reels'i: önce takipçi olmayanlara gösterilecek.")
    global _last_reel_caption
    _last_reel_caption = caption
    account_guard.note_caption(caption)
    if _x_cards and len(_x_cards) <= x_paylasim.MAX_IMAGES:
        x_paylasim.queue(caption, images=_x_cards)
    elif _reel_has_publisher_video:  # telif: X'e yalnız kapak
        x_paylasim.queue(caption, images=[cover_file] if cover_file else [])
    else:
        x_paylasim.queue(caption, video=OUTPUT_REEL)
    if cover_file and not _reel_has_publisher_video:  # X kendi kopyasını yukarıda aldı (kullanıcı isteği: X'e kapak yok)
        kapak.stamp(OUTPUT_REEL, cover_file)
    if not _PUBLISH_HALTED:  # Instagram bu turda kısıt bildirdiyse aynı uygulamayla ek yükleme yapma
        facebook_reels.queue_reel(OUTPUT_REEL, caption, publisher_video=_reel_has_publisher_video,
                                  news=bool((son_denetim.current_article or {}).get("link")))
    editor_audit_published_post(pub_id, "REELS", caption)
    return True


def push_reel_to_github() -> str:
    """Reels videosunu `media` dalına yayınlar ve Instagram'ın indireceği raw URL'yi döner."""
    # Tüm Reels türleri (fotoğraflı, stok video, liste, veri animasyonları) buradan geçer: takip kapanışı tek noktada eklenir.
    # Hata/aşırı süre olursa orijinal video kullanılır (Reels düşmez).
    follow_outro.append_follow_outro(OUTPUT_REEL, "sport")
    url = publish_media(OUTPUT_REEL, GITHUB_REPOSITORY)
    time.sleep(15)
    return url



DAILY_EXPECTED_SPECIALS = ("nba_results", "daily_fixture_noon")


def maybe_send_daily_report(data: dict, now_tr: datetime) -> None:
    """Her sabah (07:00 sonrası ilk tur) dünün özetini Telegram/Discord'a yollar: paylaşım sayıları, yapılan ve
    kaçan özel paylaşımlar, yayınlanamayıp tekrar denenen maç sonuçları. Günde bir kez."""
    if now_tr.hour < 7:
        return
    y_key = (now_tr - timedelta(days=1)).strftime("%Y-%m-%d")
    if data.get("daily_report_sent") == y_key:
        return
    counts = (data.get("daily_counts") or {}).get(y_key)
    if not counts:
        data["daily_report_sent"] = y_key
        return
    done = (data.get("special_days") or {}).get(y_key, [])
    missed = [s for s in DAILY_EXPECTED_SPECIALS if s not in done]
    lines = [
        f"Tarih: {y_key}",
        f"Reels: {counts.get('reels', 0)} • Post: {counts.get('posts', 0)} • Story: {counts.get('stories', 0)} • Son dakika: {counts.get('breaking', 0)}",
        "Özel paylaşımlar: " + (", ".join(done) if done else "yok"),
    ]
    if "daily_scores" not in done:
        lines.append("Gecenin sonuçları: gönderi gece çıkmadı, maç varsa bu sabah denenecek")
    if missed:
        lines.append("Kaçan özel paylaşımlar: " + ", ".join(missed))
    try:
        lines.append(account_guard.api_report_line(data, now_tr))
    except Exception:
        pass
    try:
        fb_line = facebook_reels.report_line(data, now_tr)
        if fb_line:
            lines.append(fb_line)
    except Exception:
        pass
    try:
        yt_line = youtube_mac_sonu.report_line(data, now_tr)
        if yt_line:
            lines.append(yt_line)
    except Exception:
        pass
    denetim = son_denetim.report_line(data, now_tr)
    if denetim:
        lines.append(denetim)
    retries = {k: v for k, v in (data.get("score_retries") or {}).items() if k.startswith(y_key)}
    if retries:
        lines.append("Yayınlanamayan maç sonuçları: " + ", ".join(k.split("|", 2)[-1].replace("|", " - ") for k in retries))
    try:
        send_ops_notification("Manşet Ötesi Spor • Günlük Rapor", "\n".join(lines), level="warn" if missed else "info")
    except Exception as exc:
        print(f"Günlük rapor gönderilemedi: {exc}")
    data["daily_report_sent"] = y_key


RUN_SLOT = os.environ.get("RUN_SLOT", "").strip()
SLOT_LOCK_HOURS = 12


def claim_run_slot(data: dict, mode: str) -> bool:
    """cron-job.org ve GitHub cron'u aynı slotu tetikleyebilir (GitHub saatlerce gecikebiliyor). Slot son 12 saatte
    çalıştıysa False döner. 'auto' (2 saatlik son dakika taraması) için anahtar mod + UTC saattir.
    Deneme modunda (DRY_RUN) ve elle çalıştırmada (RUN_SLOT boş) kilit yoktur."""
    if not RUN_SLOT or DRY_RUN:
        return True
    key = f"{mode}-{datetime.now(timezone.utc):%H}" if RUN_SLOT == "auto" else RUN_SLOT
    slots = data.setdefault("run_slots", {})
    now_ts = time.time()
    for k in [k for k, v in slots.items() if now_ts - float(v) > 2 * 86400]:
        slots.pop(k, None)
    last = slots.get(key)
    if last and now_ts - float(last) < SLOT_LOCK_HOURS * 3600:
        print(f"Slot {key} {(now_ts - float(last)) / 60:.0f} dk önce çalıştı; bu tur atlanıyor (çift paylaşım önlemi).")
        return False
    slots[key] = now_ts
    save_posted(data)
    return True


# Hesap koruma: yığılmayı önlemek için bir turun en çok bekleyebileceği süre (workflow timeout'una göre)
GUARD_MAX_WAIT_SEC = 10 * 60


def account_guard_gate(mode: str, now_tr: datetime) -> tuple[bool, int]:
    """Zamanlanmış turda bot/spam incelemesine karşı kontrol (account_guard.py). (devam_et, en_az_bekleme_sn)."""
    if not _access_gate():
        return False, 0
    if SKIP_JITTER:  # elle çalıştırma / deneme modu: kullanıcı bilerek tetikledi
        # Tempo ve gece kuralları elle çalıştırmaya uygulanmaz, ama Meta engeli sonrası soğuma uygulanır:
        # engel sürerken yapılan her yeni deneme engeli uzatıyor (20.12.2026'da 3 saatlik soğuma 12 saate çıktı).
        cool = "" if DRY_RUN else (account_guard.cooldown_message() or account_guard.warmup_gate_message())
        if cool:
            print(f"::warning::Hesap koruma (elle çalıştırma): tur atlanıyor. {cool}")
            write_step_summary("HESAP KORUMA - ATLANDI", cool)
            return False, 0
        return True, 0
    # Kota sorgusu saatte en çok bir kez (önbellek posted.json > account_guard > quota_cache)
    quota = account_guard.cached_quota()
    if quota:
        print(f"Meta yayın kotası (önbellek, son 24 saat): {quota[0]}/{quota[1]}")
    else:
        quota = account_guard.fetch_meta_quota(GRAPH_BASE, IG_USER_ID, IG_ACCESS_TOKEN, requests)
        if quota:
            print(f"Meta yayın kotası (son 24 saat): {quota[0]}/{quota[1]}")
            account_guard.store_quota(quota[0], quota[1])
    if quota:
        account_guard.note_quota(quota[0], quota[1])
    if not _access_gate():  # kota sorgusu hesaba erişilemediğini gösterdi
        return False, 0
    ok, wait, why = account_guard.check_turn(mode, now_tr, quota)
    if ok and wait > GUARD_MAX_WAIT_SEC:
        ok, why = False, why + f" (en çok {GUARD_MAX_WAIT_SEC // 60} dk beklenebilir)"
    if not ok:
        print(f"Hesap koruma: tur atlanıyor. {why}")
        write_step_summary("HESAP KORUMA - ATLANDI", why)
        return False, 0
    if wait:
        print(f"Hesap koruma: {why}")
    return True, wait


def fetch_recent_captions(limit: int = 30) -> list[str]:
    """Hesaptaki son gönderilerin açıklamaları (özgün kart tekrar kontrolü için). Hata olursa boş liste."""
    if not account_guard.nonessential_api_allowed():
        print("Son gönderi açıklamaları atlandı: Meta API kısıtlı (soğuma/limit/yüksek kota).")
        return []
    try:
        r = requests.get(
            f"{GRAPH_BASE}/{IG_USER_ID}/media",
            params={"fields": "caption", "limit": limit, "access_token": IG_ACCESS_TOKEN},
            timeout=20,
        )
        if r.status_code >= 400:
            return []
        return [m.get("caption", "") or "" for m in (r.json() or {}).get("data", [])]
    except Exception as exc:
        print(f"Son gönderi açıklamaları alınamadı: {exc}")
        return []


def run_original_mode(data: dict, now_tr: datetime, guard_wait: int = 0) -> None:
    """Telifsiz özgün bilgi carousel'ı (original_content.py + content_bank/). Günde en çok 2 (sabah/akşam)."""
    from original_content import run_original_carousel, original_slot_key
    # Geciken GitHub cron kopyası (ör. 09:20 slotu akşam 18:32'de gelirse) akşam hakkını kullanmasın:
    # slotun planlandığı yarım gün ile şu anki yarım gün farklıysa tur atlanır.
    if RUN_SLOT.isdigit() and len(RUN_SLOT) == 4:
        planned_tr = now_tr.replace(hour=(int(RUN_SLOT[:2]) + 3) % 24, minute=int(RUN_SLOT[2:]))
        if original_slot_key(planned_tr) != original_slot_key(now_tr):
            msg = f"slot {RUN_SLOT} {original_slot_key(planned_tr)} içindi, {now_tr:%H:%M} TSİ'de geldi; geciken tur atlandı"
            print("Özgün carousel yayınlanmadı: " + msg)
            write_step_summary("ÖZGÜN İÇERİK ATLANDI", msg)
            return
    if not SKIP_JITTER:
        delay = max(random.randint(60, 240), guard_wait)
        print(f"Doğal zamanlama gecikmesi: {delay} saniye bekleniyor...")
        time.sleep(delay)
    def _run_original():
        return run_original_carousel(
            "sport", data, now_tr,
            upload_fn=upload_to_imgbb,
            publish_carousel_fn=publish_carousel_post,
            publish_story_fn=publish_story,
            sanitize_fn=sanitize_and_validate_caption,
            max_daily_stories=MAX_DAILY_STORIES,
            force=SKIP_JITTER,
            recent_captions=fetch_recent_captions(),
            save_fn=save_posted,
            fix_fn=fix_mojibake,
        )

    son_denetim.begin()
    _day_marks = {k: list(v) for k, v in (data.get("special_days") or {}).items()}
    _marks = copy.deepcopy({k: data[k] for k in ("special_days", "original_content", "weekly_quiz") if k in data})
    ok, msg = _run_original()
    if not ok and son_denetim.turn_lost():
        print("Son denetim özgün carousel'i engelledi; sıradaki kartla yeniden deneniyor.")
        data["special_days"] = _day_marks  # slot kilidi geri alınır, engellenen kart 'kullanıldı' kalır
        son_denetim.begin()
        ok, msg = _run_original()
    if not ok and son_denetim.turn_skipped():
        for k in ("special_days", "original_content", "weekly_quiz"):
            data.pop(k, None)
        data.update(_marks)
    print(("Özgün carousel yayınlandı: " if ok else "Özgün carousel yayınlanmadı: ") + msg)
    write_step_summary("CAROUSEL - ÖZGÜN BİLGİ" if ok else "ÖZGÜN İÇERİK ATLANDI", msg)
    if not ok and ("kurul" in msg or "çizilemedi" in msg or "yükleme" in msg):
        try:
            send_ops_notification("Özgün carousel yayınlanmadı", msg, level="warn")
        except Exception:
            pass
    save_posted(data)


# ==========================================================
# TELİFSİZ GERÇEK VİDEO REELS (video_reels.py + data_reels.py)
# Stok klipler: Pexels / Pixabay (spor kategorisi, konser/müzik filtreli). TV/kulüp/yayıncı videosu YOK.
# Veri animasyonları: büyük kulüp maç akışı (gol dakikaları), Süper Lig puan durumu, günün spor manşetleri.
# Bunlar mevcut Reels slotlarının yerine geçer; günlük Reels sayısı ve tempo değişmez.
# ==========================================================
import video_reels
import data_reels
import gol_maket
import gunluk_seri
import oyun_reels
import quiz_reels
import sahne_reels
import yarin
import yil_ozeti
import ilk11
import iddia_karnesi
import transfer_panosu
import shorts_oyun_ek
import deger_siralamasi
import haftalik_siralama
from neutral_headline import apply_neutral_title
import foto_uygunluk
import kisi_foto
import cizim_denetcisi

SPORT_VIDEO_BRAND = {"label": "MANŞET ÖTESİ SPOR", "handle": "@mansetotesispor"}
_SPORT_STOCK_SENSITIVE_RE = re.compile(r"\b(?:hayatını kaybetti|öldü|vefat|kalp krizi|yaralandı|kavga|saldırı|olaylı|şiddet|tutuklandı|gözaltı|bahis soruşturması)")
MAX_DAILY_VIDEO_SPECIALS = 3
VIDEO_MATCH_LEAGUES = (
    ("soccer", "tur.1", "SÜPER LİG", "Süper Lig"),
    ("soccer", "uefa.champions", "ŞAMPİYONLAR LİGİ", "Şampiyonlar Ligi"),
    ("soccer", "uefa.europa", "AVRUPA LİGİ", "Avrupa Ligi"),
    ("soccer", "uefa.europa.conf", "KONFERANS LİGİ", "Konferans Ligi"),
)
_VIDEO_BIG_FOOTBALL = gecenin_sonuclari.BIG4  # tek maçlık sonuç/akış videosu yalnız dört büyüklere (kullanıcı isteği 22.12.2026)


def _video_synth_wav(out_wav: Path, duration: float) -> None:
    generate_sports_music(out_wav, duration_sec=duration)


# Büyük harfle başlasa da belirli bir kişi/kulübü işaret etmeyen sözcükler (ay/gün adları, genel unvanlar)
_GENERIC_CAPITALIZED = {
    "ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık",
    "pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar", "son", "dakika", "flaş", "resmi",
    "tsi", "video", "foto", "galeri", "i̇şte", "işte",
}
_SENTENCE_START_RE = re.compile(r"(?:^|[.!?:;\n\"“'‘(\-–—|]\s*)$")


def names_specific_subject(article: dict) -> bool:
    """Haber belirli bir sporcu/kulüp/kişi hakkında mı? Türkçe başlık ve özetler cümle düzeninde yazılır:
    cümle başı dışında büyük harfle başlayan sözcük (Güler, Ronaldo'nun, NBA) özel isimdir. Büyük kulüp adı
    cümle başında da yakalanır. Böyle haberde stok video/foto haberle ilgisiz görünür: haberin kendi fotoğrafı."""
    title = article.get("title_orig") or article.get("title", "")
    text = f"{title}. {article.get('summary', '')}"
    if any(b in text.lower() for b in _VIDEO_BIG_FOOTBALL):
        return True
    for m in re.finditer(r"[A-Za-zÇĞİÖŞÜçğıöşüâîû][\wÇĞİÖŞÜçğıöşüâîû'’.]*", text):
        w = m.group(0)
        if not w[0].isupper():
            continue
        base = re.split(r"['’]", w)[0].rstrip(".")
        # Cümle başında: yalnız kesme işaretli (Türkçede yalnız özel isim alır: NBA'de) ya da kısaltma (UEFA) sayılır
        if _SENTENCE_START_RE.search(text[:m.start()]) and not (re.search(r"['’]", w) or (len(base) >= 2 and base.isupper())):
            continue
        base = base.lower()
        if len(base) < 2 or base in _GENERIC_CAPITALIZED:
            continue
        return True
    return False


def _list_item_photo(it: dict, out_img: Path):
    """Gece listesi videosunda madde belirli kişi/kulüp hakkındaysa haberin kendi fotoğrafı (True/False);
    genel konuysa None (stok klip denenir)."""
    art = {"title": it.get("title_orig") or it.get("title", ""), "summary": it.get("sum", ""),
           "source": it.get("source", ""), "link": it.get("link", ""), "image_url": it.get("img", "")}
    if not names_specific_subject(art):
        return None
    if not (art["link"] or art["image_url"]):
        return False
    try:
        return bool(fetch_article_image(art, out_img))
    except Exception as exc:
        print(f"Liste maddesi fotoğrafı alınamadı: {exc}")
        return False


_MONTAGE_BAD_IMG_RE = re.compile(
    r"logo|icon|avatar|sprite|favicon|placeholder|default|banner|reklam|\badv|\bads?\b|pixel|tracking|emoji|"
    r"button|share|social|author|profile|thumb-?small|\.svg|\.gif|\.ico|data:image", re.I)


def _page_photo_urls(article: dict, limit: int = 8) -> list:
    """Haber sayfasındaki ek fotoğraf adayları: og:image, twitter:image, makale gövdesindeki <img> (src/data-src).
    Logo/ikon/avatar/sprite/svg/gif/reklam adlı ve (belirtilmişse) küçük boyutlu olanlar elenir."""
    from urllib.parse import urljoin
    link = article.get("link", "")
    if not link:
        return []
    try:
        r = requests.get(link, timeout=8, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"})
        if r.status_code != 200:
            return []
        page = r.text
    except Exception:
        return []
    urls = []

    def _add(u):
        u = html.unescape((u or "").strip())
        if not u or u.startswith("data:"):
            return
        u = urljoin(link, u.split(" ")[0] if " " in u and not u.startswith("http") else u)
        if u.startswith("http") and u not in urls and not _MONTAGE_BAD_IMG_RE.search(u):
            urls.append(u)

    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:image|og:image:secure_url|twitter:image)["\'][^>]+content=["\'](.*?)["\']',
                r'<meta[^>]+content=["\'](.*?)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']'):
        for m in re.finditer(pat, page, flags=re.I | re.S):
            _add(m.group(1))
    body = page
    am = re.search(r"<article\b.*?</article>", page, flags=re.I | re.S)
    if am:
        body = am.group(0)
    for m in re.finditer(r"<img\b[^>]*>", body, flags=re.I | re.S):
        tag = m.group(0)
        if foto_uygunluk.links_to_other_page(body, m.start(), link):
            continue  # "ilgili haber" kutusundaki başka haberin fotoğrafı
        wm = re.search(r'\bwidth=["\']?(\d+)', tag, flags=re.I)
        hm = re.search(r'\bheight=["\']?(\d+)', tag, flags=re.I)
        if (wm and int(wm.group(1)) < 300) or (hm and int(hm.group(1)) < 170):
            continue
        sm = (re.search(r'\bdata-(?:src|original|lazy-src)=["\'](.*?)["\']', tag, flags=re.I | re.S)
              or re.search(r'\bsrc=["\'](.*?)["\']', tag, flags=re.I | re.S))
        if sm:
            _add(sm.group(1))
    return urls[:limit]


def _ahash(path: Path):
    """8x8 ortalama hash (64 bit tamsayı); açılamazsa None."""
    try:
        with Image.open(path) as im:
            g = ImageOps.exif_transpose(im).convert("L").resize((8, 8), Image.Resampling.LANCZOS)
        px = list(g.getdata())
        avg = sum(px) / 64.0
        return sum((1 << i) for i, v in enumerate(px) if v >= avg)
    except Exception:
        return None


def collect_article_photos(article: dict, candidates: list, work_dir: Path, max_photos: int = 5) -> list:
    """Hızlı kurgu için haberin farklı fotoğraflarını toplar: haberin kendi fotoğrafı, haber sayfasındaki ek
    fotoğraflar, aynı konudaki yedek haberlerin fotoğrafları (en çok 3). Aynı/benzer fotoğraf (aHash Hamming
    mesafesi <= 6) tekrar sayılır. Stok/Unsplash kullanılmaz. Dönen: kalıcı dosya yolları (0-max_photos)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    got, hashes = [], []

    def _take(src_article: dict) -> bool:
        if len(got) >= max_photos:
            return False
        tmp = work_dir / f"cand_{len(got)}.jpg"
        try:
            if not fetch_article_image(src_article, tmp):
                return False
            with Image.open(tmp) as im:
                w, h = im.size
            if w < 600 or h < 340:
                return False
            hh = _ahash(tmp)
            if hh is None or any(bin(hh ^ o).count("1") <= 6 for o in hashes):
                print("Montaj: aynı/benzer fotoğraf elendi.")
                return False
            hashes.append(hh)
            got.append(tmp)
            return True
        except Exception as exc:
            print(f"Montaj fotoğrafı atlandı: {exc}")
            return False

    if _media_blocked_for_source(article):
        return []
    _take(article)
    for u in _page_photo_urls(article):
        if len(got) >= max_photos:
            break
        _take({"title": article.get("title", ""), "source": article.get("source", ""), "link": "", "image_url": u})
    for b in kisi_foto.borrowable(article, foto_uygunluk.related_same_story(article, candidates)):
        if len(got) >= max_photos:
            break
        print(f"Montaj: yedek haber fotoğrafı deneniyor ({b.get('source', '')}): {b.get('title', '')[:60]}")
        _take(b)
    return got


ARTICLE_VIDEO_MP4 = Path("article_video.mp4")


def _publisher_video_blocked(*texts: str) -> bool:
    low = " ".join(t or "" for t in texts).lower()
    return any(b in low for b in PUBLISHER_VIDEO_BLOCK)


def _publisher_video_fits(article: dict, path: Path, portrait_crop: bool) -> bool:
    """Yayıncı videosu da net ve habere uygun olmalı (gorsel_secimi.check_videos); değilse fotoğraflı Reels."""
    import video_reels as _vr
    duration = (_vr.probe_media(path) or {}).get("duration", 0)
    ok, why = gorsel_secimi.check_videos([(path, duration)], article, portrait_crop=portrait_crop)[0]
    if not ok:
        print(f"Yayıncı videosu kullanılmadı: {why}")
    return ok


def fetch_publisher_video(article: dict, out_mp4: Path) -> bool:
    """Haber sayfasında yayıncının doğrudan verdiği .mp4 videoyu indirir (m3u8/canlı yayın atlanır).
    beIN (ve Digiturk/DAZN) görüntüsü kullanılmaz: kaynak, link, video adresi ya da sayfada videonun çevresinde
    bu adlar geçiyorsa video atlanır. En az 4 sn ve 480 piksel genişlik; ses sonradan atılır."""
    if not ALLOW_PUBLISHER_VIDEO or _media_blocked_for_source(article):
        return False
    link = article.get("link", "")
    if not link or _publisher_video_blocked(article.get("source", ""), link):
        return False
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
        r = requests.get(link, timeout=8, headers=headers)
        if r.status_code != 200:
            return False
        page = r.text or ""
        seen = set()
        for m in re.finditer(r'https?:(?:\\?/){2}[^"\'\s<>]+?\.mp4(?:\?[^"\'\s<>]*)?', page, flags=re.IGNORECASE):
            v_url = m.group(0).replace("\\/", "/")
            if v_url in seen:
                continue
            seen.add(v_url)
            if len(seen) > 4:
                break
            near = page[max(0, m.start() - 400): m.end() + 400]
            if _publisher_video_blocked(v_url, near):
                print(f"Yayıncı videosu atlandı (beIN/engelli yayıncı): {v_url[:90]}")
                continue
            if any(b in v_url.lower() for b in ("reklam", "promo", "/ads", "advert", "logo", "intro", "preroll", "m3u8")):
                continue
            vr = requests.get(v_url, timeout=20, headers=headers, stream=True)
            if vr.status_code != 200:
                continue
            buf = bytearray()
            for chunk in vr.iter_content(chunk_size=65536):
                buf.extend(chunk)
                if len(buf) > 25_000_000:
                    break
            if not (150_000 <= len(buf) <= 25_000_000):
                continue
            out_mp4.write_bytes(bytes(buf))
            info = video_reels.probe_media(out_mp4)
            v = info.get("video") or {}
            if info.get("duration", 0) >= 4.0 and v.get("w", 0) >= 480 and _publisher_video_fits(article, out_mp4, portrait_crop=False):
                print(f"Haberin yayıncı videosu bulundu ({len(buf)//1024} KB, {info['duration']:.1f} sn): {v_url[:90]}")
                return True
    except Exception as exc:
        print(f"Yayıncı videosu alınamadı: {exc}")
    return False


def build_publisher_video_reel(article: dict, date_str: str, candidates: list, data: dict) -> bool:
    """Kişi/kulüp haberinde haberin (ya da aynı konudaki yedek haberin) yayıncı videosuyla Reels: video üstte,
    başlık katmanı sabit, kendi müziğimiz (orijinal ses atılır). Video yoksa/üretilemezse False."""
    global _reel_has_publisher_video
    _reel_has_publisher_video = False
    pool = [article] + foto_uygunluk.related_same_story(article, candidates, limit=2)
    found = any(fetch_publisher_video(a, ARTICLE_VIDEO_MP4) for a in pool)
    if not found:
        return False
    try:
        work = Path("montage_work")
        work.mkdir(exist_ok=True)
        accent = get_dynamic_accent(article["category"], article["title"])
        framed = video_reels.video_to_framed_clip(ARTICLE_VIDEO_MP4, work / "publisher_framed.mp4", REEL_DURATION_SEC + 0.5)
        if not framed:
            return False
        generate_sports_music(BED_WAV, duration_sec=REEL_DURATION_SEC)
        fade_out_start = max(1.0, REEL_DURATION_SEC - 1.0)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(BED_WAV),
            "-af", f"acompressor=threshold=-16dB:ratio=3,volume=0.95,afade=t=in:ss=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.0",
            "-c:a", "aac", "-b:a", "128k", str(MUSIC_M4A),
        ], check=True)
        video_reels.real_music(MUSIC_M4A, REEL_DURATION_SEC, data, "sport")
        create_reel_overlay_png(article["category"], article["title"], article["summary"], article["source"],
                                date_str, OVERLAY_PNG, accent=accent)
        video_reels.compose_segments_reel([{"clip": framed, "probe_duration": REEL_DURATION_SEC + 0.5}], OUTPUT_REEL,
                                          MUSIC_M4A, REEL_DURATION_SEC, rgb_to_ffmpeg_hex(accent), global_png=OVERLAY_PNG)
        ok, why = video_reels.verify_reel(OUTPUT_REEL, REEL_DURATION_SEC)
        print(f"Yayıncı videolu Reels doğrulaması: {'OK' if ok else 'BOZUK'} ({why})")
        _reel_has_publisher_video = bool(ok)
        return ok
    except Exception as exc:
        print(f"Yayıncı videolu Reels üretilemedi, fotoğraflara dönülüyor: {exc}")
        return False


def build_photo_montage_reel(article: dict, date_str: str, candidates: list, data: dict) -> bool:
    """Belirli kişi/kulüp haberinde 2-5 farklı haber fotoğrafıyla hızlı kurgu Reels (zoom/kaydırma + geçişler).
    Başlık/özet katmanı tüm videoda sabit (global_png). Üretilemez/doğrulanamazsa False (tek fotoğrafa düşülür)."""
    try:
        work = Path("montage_work")
        photos = collect_article_photos(article, candidates, work, max_photos=5)
        if len(photos) >= 2:
            photos = cizim_denetcisi.keep_related_photos(photos, article)
        if len(photos) < 2:
            print(f"Montaj için yeterli farklı fotoğraf yok ({len(photos)}); tek fotoğraflı Reels.")
            return False
        accent = get_dynamic_accent(article["category"], article["title"])
        accent_hex = rgb_to_ffmpeg_hex(accent)
        n = len(photos)
        seg_len = (REEL_DURATION_SEC + (n - 1) * 0.35) / n
        last_motion = data.get("last_motion_style", "") if data is not None else ""
        motions = MOTION_STYLES[:]
        random.shuffle(motions)
        if motions[0] == last_motion:
            motions.append(motions.pop(0))
        segs = []
        for i, ph in enumerate(photos):
            framed = work / f"framed_{i}.png"
            if not (compose_framed_reel_bg(ph, framed, accent=accent) or
                    compose_framed_reel_bg(ph, framed, accent=accent, check_noise=False)):
                print(f"Montaj: fotoğraf {i} çerçevelenemedi, atlandı.")
                continue
            motion = motions[i % len(motions)]
            clip = video_reels.photo_to_clip(framed, work / f"seg_{i}.mp4", seg_len + 0.5, motion=motion, framed=True)
            if clip:
                segs.append({"clip": clip, "probe_duration": seg_len + 0.5})
                last_motion = motion
        if len(segs) < 2:
            return False
        generate_sports_music(BED_WAV, duration_sec=REEL_DURATION_SEC)
        fade_out_start = max(1.0, REEL_DURATION_SEC - 1.0)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(BED_WAV),
            "-af", f"acompressor=threshold=-16dB:ratio=3,volume=0.95,afade=t=in:ss=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.0",
            "-c:a", "aac", "-b:a", "128k", str(MUSIC_M4A),
        ], check=True)
        video_reels.real_music(MUSIC_M4A, REEL_DURATION_SEC, data, "sport")
        create_reel_overlay_png(article["category"], article["title"], article["summary"], article["source"],
                                date_str, OVERLAY_PNG, accent=accent)
        video_reels.compose_segments_reel(segs, OUTPUT_REEL, MUSIC_M4A, REEL_DURATION_SEC, accent_hex,
                                          global_png=OVERLAY_PNG)
        ok, why = video_reels.verify_reel(OUTPUT_REEL, REEL_DURATION_SEC)
        print(f"Fotoğraf montajı Reels doğrulaması: {'OK' if ok else 'BOZUK'} ({why}), {len(segs)} fotoğraf")
        if not ok:
            return False
        if data is not None:
            data["last_motion_style"] = last_motion
        return True
    except Exception as exc:
        print(f"Fotoğraf montajı üretilemedi, tek fotoğrafa dönülüyor: {exc}")
        return False


def build_illustration_reel(article: dict, date_str: str, data: dict) -> bool:
    """Kişi/kulüp haberinde görsel anlatıma uygun olay (gol, VAR, transfer, sakatlık...) varsa Cloudflare Workers AI
    (FLUX) ile çizim/illüstrasyon panelleri üretip Reels yapar: her panel tek tek, sonda 2x2 ızgara. Gerçek kişi adı
    prompta girmez (yüzsüz manken figürler). CF anahtarı yok/kota dolu/hassas haber/üretilemezse False."""
    try:
        if not ai_illustration.enabled():
            return False
        text = f"{article.get('title', '')} {article.get('summary', '')}"
        if _SPORT_STOCK_SENSITIVE_RE.search(text.lower()):
            return False
        scenes = ai_illustration.classify_news_scenes(article.get("title", ""), article.get("summary", ""))
        if len(scenes) < 3 or ai_illustration.quota_remaining(data) < len(scenes):
            return False
        work = Path("ill_work")
        imgs, caps = ai_illustration.generate_scene_images(scenes, text, work, data)
        if len(imgs) < 3:
            print(f"Çizim Reels için yeterli görsel üretilemedi ({len(imgs)}).")
            return False
        generate_sports_music(BED_WAV, duration_sec=REEL_DURATION_SEC)
        fade_out_start = max(1.0, REEL_DURATION_SEC - 1.0)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(BED_WAV),
            "-af", f"acompressor=threshold=-16dB:ratio=3,volume=0.95,afade=t=in:ss=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.0",
            "-c:a", "aac", "-b:a", "128k", str(MUSIC_M4A),
        ], check=True)
        video_reels.real_music(MUSIC_M4A, REEL_DURATION_SEC, data, "sport")
        accent = get_dynamic_accent(article["category"], article["title"])
        brand = str(article.get("category", "") or "")
        ai_illustration.build_grid_reel(imgs, caps, OUTPUT_REEL, REEL_DURATION_SEC, MUSIC_M4A,
                                        brand_text=brand, accent=accent, work_dir=work,
                                        logos=takim_logo.news_logos(article.get("title", ""), article.get("summary", "")))
        print(f"Yapay zekâ çizimi (FLUX, Cloudflare): {len(imgs)} panel + ızgara Reels hazır.")
        return True
    except Exception as exc:
        print(f"Çizim Reels üretilemedi, fotoğraf montajına dönülüyor: {ai_illustration._redact(exc)}")
        return False


def build_reel_with_stock_video(article: dict, date_str: str, candidates: list, data: dict) -> dict | None:
    """Önce telifsiz spor stok klipleriyle Reels üretir; olmazsa eski fotoğraflı Reels'e döner.
    Ölüm/şiddet/soruşturma haberinde stok görüntü yanıltıcı olur: haber fotoğrafı kullanılır.
    Belirli bir sporcu/kulüp haberinde (Arda Güler, Beşiktaş...) stok görüntü alakasız durur: yalnız haberin
    (ya da aynı konudaki yedek haberin) güncel fotoğrafı kullanılır; o da yoksa Reels atlanır (ReelImageError).
    Dönen: {"credit", "records"} (stok video) veya None (fotoğraflı Reels)."""
    text = f"{article.get('title', '')} {article.get('summary', '')}".lower()
    res = None
    if names_specific_subject(article):
        print("Haber belirli bir kişi/kulüp hakkında: stok video yerine haberin kendi fotoğraflarıyla Reels.")
        if build_publisher_video_reel(article, date_str, candidates, data):
            return None  # haberin kendi videosu (beIN hariç)
        if build_illustration_reel(article, date_str, data):
            return None  # yapay zekâ çizimi (stok kaydı/atıf yok)
        if build_photo_montage_reel(article, date_str, candidates, data):
            return None  # fotoğraf montajı hazır (stok kaydı/atıf yok)
    elif not _SPORT_STOCK_SENSITIVE_RE.search(text):
        accent = get_dynamic_accent(article["category"], article["title"])
        res = video_reels.build_stock_news_reel(
            article, OUTPUT_REEL,
            text_overlay_fn=lambda p: create_reel_overlay_png(article["category"], article["title"], article["summary"],
                                                              article["source"], date_str, p, accent=accent),
            queries=pick_pixabay_queries(article), duration=REEL_DURATION_SEC, accent_hex=rgb_to_ffmpeg_hex(accent),
            data=data, profile="sport", synth_wav_fn=_video_synth_wav,
            forbidden_tags=tuple(PIXABAY_FORBIDDEN_TAGS) + video_reels.DEFAULT_FORBIDDEN,
            prefer_tags=PIXABAY_SPORTS_TAGS, pixabay_category="sports",
        )
    if res is None:
        build_reel_video(article, date_str, backup_articles=candidates, data=data)
    return res


def _publish_video_special(data: dict, now_tr: datetime, caption: str, res: dict, context: str, cover: str = "") -> bool:
    """Üretilmiş özel Reels'i yayınlar; yalnızca yayın başarılıysa sayaç ve lisans kaydı."""
    caption = video_reels.append_credit(sanitize_and_validate_caption(put_reel_follow_line(caption)), res.get("credit", ""))
    video_url = push_reel_to_github()
    ok = publish_reel(video_url, caption, cover=cover)
    today_key = now_tr.strftime("%Y-%m-%d")
    if ok:
        video_reels.record_licenses(data, res.get("records", []), context)
        counts = data["daily_counts"].setdefault(today_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
        counts["reels"] = counts.get("reels", 0) + 1
        data["last_post_iso"] = now_tr.isoformat()
    else:
        print(f"Özel video Reels yayınlanamadı (kurul reddi): {context}")
    save_posted(data)
    return bool(ok)


def _series_logos(it: dict) -> list:
    """Serinin maddesindeki takımların logoları: maçta iki takım, haberde başlıkta geçen kulüpler."""
    if it.get("teams"):
        return list(takim_logo.pair(*it["teams"]) or ())
    return takim_logo.news_logos(it.get("head") or it.get("t", ""), f"{it.get('t', '')} {it.get('detail', '')}", limit=2)


def _publish_daily_series(kind: str, items: list, now_tr: datetime, data: dict, brand: dict) -> bool:
    """Bölümü çizer ve yayınlar; bölüm numarası ve kilit yalnız yayın başarılıysa ilerler."""
    if not items:
        print("[SERİ] Bugün 3 sağlam madde çıkmadı; tur normal akışla sürüyor.")
        save_posted(data)
        return False
    no = gunluk_seri.next_no(data)
    res = video_reels.render_data_reel(
        gunluk_seri.render_series_reel, OUTPUT_REEL, data=data, profile=kind, synth_wav_fn=_video_synth_wav,
        duration=gunluk_seri.DURATION, kind=kind, items=items, no=no, date_str=gunluk_seri.date_tr(now_tr), brand=brand,
        logos=[_series_logos(it) for it in items])
    if not res:
        save_posted(data)
        return False
    cfg = gunluk_seri.SERIES[kind]
    follow_outro.set_next_reason(cfg["outro"])
    cap = gunluk_seri.build_caption(kind, items, no, now_tr, cfg["follow"][no % len(cfg["follow"])])
    if not _publish_video_special(data, now_tr, cap, res, f"seri {no}"):
        return False
    gunluk_seri.mark_done(data, now_tr, items)
    save_posted(data)
    write_step_summary("REEL - GÜNLÜK SERİ", f"{cfg['caption']} (Bölüm {no})", " | ".join(i["head"] for i in items))
    return True


def _series_matches(now_tr: datetime) -> list:
    """Bu akşam biten büyük kulüp maçları (ESPN; Türkiye Kupası ve Süper Kupa Maçkolik + beIN, en çok 2): serinin ilk maddeleri."""
    out = []

    def add(ev, title):
        goals = [dict(g, player=g["player"] + (" (k.k.)" if g.get("own_goal") else " (pen.)" if g.get("penalty") else ""))
                 for g in (ev.get("goals") or []) if g.get("player")]
        out.append(gunluk_seri.match_item(normalize_tr_sports_name(ev["home"]), normalize_tr_sports_name(ev["away"]),
                                          ev["home_score"], ev["away_score"], title, goals))
    for sport, lg, _lbl, lg_title in VIDEO_MATCH_LEAGUES:
        days = [now_tr] + ([now_tr - timedelta(days=1)] if now_tr.hour < 4 else [])
        for ev in [e for d in days for e in fetch_espn_scoreboard(sport, lg, d.strftime("%Y%m%d"))]:
            if ev["state"] != "post" or not 0 < now_tr.timestamp() - float(ev.get("start_ts") or 0) < 14 * 3600:
                continue
            if any(b in f"{ev['home']} {ev['away']}".lower() for b in _VIDEO_BIG_FOOTBALL):
                add(ev, lg_title)
    for lbl, evs in _cup_score_events(now_tr).items():
        for ev in evs:
            if gecenin_sonuclari.is_big4(f"{ev['home']} {ev['away']}") and 0 < now_tr.timestamp() - ev["start_ts"] < 14 * 3600:
                add(bein_enrich_cup_event(ev), FIXTURE_TITLES.get(lbl, lbl))
    uniq = {m["t"]: m for m in out}
    return list(uniq.values())[:2]


_RESULT_WORDS = re.compile(r"\d\s?-\s?\d|yendi|yenil|mağlup|mağlub|kaybet|kazan|galib|galip|berabere|puan kayb|devirdi|geçti")


def _series_stale(now_tr: datetime):
    """Bir önceki gün oynanmış maçın sonucu "gecenin olayı" olmasın (22.12.2026: pazartesi maçı salı bölümüne girdi).
    Kulüp dün oynadı, bugün oynamadıysa sonuç anlatan futbol haberi bayattır."""
    day = datetime.strptime(gunluk_seri.series_day(now_tr), "%Y-%m-%d")
    played = {}

    def clubs(d):
        key = d.strftime("%Y-%m-%d")
        if key not in played:
            names = tr_names.tr_lower(" ".join(f"{m['home']} {m['away']}" for m in fetch_mackolik_fixtures(key) or []
                                               if mackolik_finished(m, key)))
            played[key] = {c for c in gecenin_sonuclari.BIG4 if c in names}
        return played[key]

    def check(it: dict) -> bool:
        title = tr_names.tr_lower(it.get("t", ""))
        named = {c for c in gecenin_sonuclari.BIG4 if c in title}
        if not named or not _RESULT_WORDS.search(title) or gunluk_seri.topic_of(title, "sport")[0] in ("BASKETBOL", "VOLEYBOL", "NBA"):
            return False
        return bool(named & clubs(day - timedelta(days=1))) and not named & clubs(day)

    return check


def _series_kickoff(now_tr: datetime):
    """Serideki haber henüz oynanmamış bir maçı anlatıyorsa 'gün saat • kanal' bulan işlev (kullanıcı isteği 22.12.2026).
    Önce maç programı (futbol: Maçkolik, basketbol: EuroLeague); programda yoksa yalnız metin 'yarın ... saat 20.00' diyorsa.
    Kanal: haberin yazdığı kanal > beIN akışındaki tam kanal > ligin yayıncısı; bilinmiyorsa yalnız saat."""
    games = {}

    def _load():
        ft, bb = [], []
        for ahead in range(3):
            for ev in fetch_mackolik_fixtures((now_tr + timedelta(days=ahead)).strftime("%Y-%m-%d")) or []:
                if ev["state"] == "pre" and ev["substate"] not in MACKOLIK_SKIP_SUBSTATES:
                    ft.append(ev)
        for ev in fetch_euroleague_games(now_tr):
            if ev["tr_date"] and not ev["played"]:
                bb.append(dict(ev, label="EuroLeague"))
        for lst in (ft, bb):
            for ev in lst:
                ev["when"] = datetime.strptime(f"{ev['tr_date']} {ev['tr_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=TR_TZ)
        games.update(football=ft, basketball=bb)

    def _in_text(name: str, words: set) -> bool:
        toks = _team_tokens(name)
        # Kısa ad ("Muş Spor") başka sözcüğün başı olabilir ("Mustafa"): tam ya da "Muşspor" biçiminde geçmeli
        short = {t for t in toks if re.search(rf"\b{t}\.", _tr_lower(name))}  # "Man. City", "Atl. Madrid"
        return bool(toks) and all(any(w == t or w.startswith(t if len(t) >= 5 or t in short else t + "spor") for w in words) for t in toks)

    def find(it: dict) -> str:
        text = f"{it.get('t', '')}. {it.get('s', '')}"
        low = _tr_lower(text)
        words = set(re.findall(r"[a-z0-9]+", low.translate(str.maketrans("çğıöşüâî", "cgiosuai"))))
        said = gunluk_seri.text_channel(text)
        branch = gunluk_seri.topic_of(text, "sport")[0]
        if not re.search(r"kadın|u\d\d|gençler ligi|akademi", low) and branch not in ("VOLEYBOL", "NBA"):
            if not games:
                _load()
            for ev in games["basketball" if branch == "BASKETBOL" else "football"]:
                if now_tr < ev["when"] < now_tr + timedelta(days=3) and _in_text(ev["home"], words) and _in_text(ev["away"], words):
                    ch = said
                    if not ch and get_league_tv_channel(ev["label"]) == "beIN Sports":
                        ch = find_bein_channel(ev["home"], ev["away"], ev["tr_time"], fetch_bein_guide(ev["when"]))
                    return gunluk_seri.kickoff_label(ev["when"], ch or get_league_tv_channel(ev["label"]))
        tm = re.search(r"saat (\d{1,2})[.:](\d{2})", low)
        if tm and re.search(r"\byarın\b", low) and int(tm.group(1)) < 24 and int(tm.group(2)) < 60:
            if it.get("fresh"):
                written = now_tr - timedelta(minutes=float((it.get("_art") or {}).get("age_minutes") or 0))
            elif it.get("d"):
                written = datetime.strptime(str(it["d"])[:10], "%Y-%m-%d").replace(tzinfo=TR_TZ)
            else:
                return ""
            when = (written + timedelta(days=1)).replace(hour=int(tm.group(1)), minute=int(tm.group(2)), second=0, microsecond=0)
            if when > now_tr:
                return gunluk_seri.kickoff_label(when, said)
        return ""

    return find


def try_daily_series_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """Günlük seri "GECENİN 3 OLAYI" (gunluk_seri.py): gece bir Reels turunun yerine geçer (eski "günün spor gündemi" listesi).
    3 sağlam madde yoksa ya da üretim/kurul başarısızsa False: tur normal akışla sürer."""
    if not demo and not gunluk_seri.due(data, now_tr, "sport"):
        return False
    gunluk_seri.note_try(data, now_tr)

    def _prepare(art):
        if _is_duplicate_event_24h(art["title"], art.get("summary", ""), data.get("today_items", [])):
            return False  # aynı olay zaten paylaşıldı; paylaşılan sürümü havuzda var
        art["summary"] = enrich_summary_from_url(art["link"], art["summary"], title=art.get("title", ""))
        if not verify_sports_relevance(art) or not isimsiz.apply(art, generate_content):
            return False
        apply_neutral_title(art)
        return True

    items = gunluk_seri.pick_episode(
        "sport", data, now_tr, matches=_series_matches(now_tr),
        fetch_fresh=lambda: fetch_candidate_news(set()), prepare=_prepare,
        enrich=lambda link, summ, title: enrich_summary_from_url(link, summ, title=title), generate=generate_content,
        kickoff=_series_kickoff(now_tr), stale=_series_stale(now_tr))
    return _publish_daily_series("sport", items, now_tr, data, dict(SPORT_VIDEO_BRAND, accent=ACCENT_EMERALD))


def try_game_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """Derbi haftasında derbi simülasyonu, yoksa kariyerden tahmin (oyun_reels.py): iki günde bir, akşam bir Reels turunun yerine.
    Üretim ya da yayın başarısızsa False: tur normal haber Reels'iyle sürer."""
    if not demo and not oyun_reels.due(data, now_tr):
        return False
    oyun_reels.note_try(data, now_tr)
    try:
        item = oyun_reels.pick(data, now_tr, oyun_reels.upcoming_derbies(now_tr, fetch_espn_scoreboard, fetch_mackolik_fixtures))
        if not item:
            print("[OYUN] Yeni içerik kalmadı; tur normal akışla sürüyor.")
            return False
        oyun_reels.shorts_oyun.build(item, OUTPUT_REEL, comment_cta=False)
        shorts_kanca.add_hook(OUTPUT_REEL, "game", item)
        ok, why = video_reels.verify_reel(OUTPUT_REEL, video_reels.probe_media(OUTPUT_REEL)["duration"])
        print(f"[OYUN] {item['title']} ({why})")
        if not ok:
            return False
    except Exception as exc:
        print(f"::warning::[OYUN] Video üretilemedi, normal akış sürüyor: {str(exc)[:160]}")
        return False
    follow_outro.set_next_reason(oyun_reels.OUTRO)
    if not _publish_video_special(data, now_tr, oyun_reels.caption(item), {"credit": "", "records": []}, item["key"],
                                  cover=shorts_kanca.cover(REEL_COVER, "game", item)):
        return False
    oyun_reels.mark_done(data, now_tr, item)
    save_posted(data)
    write_step_summary("REEL - OYUN", item["title"], item["type"])
    return True


def _trial_item(kind: str, data: dict, now_tr: datetime) -> dict | None:
    """Deneme haftası: istenen türün hiç kullanılmamış içeriği; yoksa None."""
    if kind == "quiz":
        return quiz_reels.pick(data, now_tr)
    hist = (data.get(oyun_reels.STATE_KEY) or {}).get("history") or []
    games = oyun_reels.shorts_oyun
    if kind == "sim":
        return games.pick_derby_sim(hist, now_tr, oyun_reels.upcoming_derbies(now_tr, fetch_espn_scoreboard, fetch_mackolik_fixtures))
    if kind == "career":
        return games.pick_career(hist)
    if kind == "race":
        return games.pick_race(hist, now_tr)
    return shorts_oyun_ek.pick_logoquiz(hist, now_tr)


def try_trial_game_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """Deneme haftası (oyun_reels.TRIAL_FIRST-TRIAL_LAST): her akşam bir oyun videosu, bir Reels turunun yerine.
    İçeriği olmayan ya da üretilemeyen tür atlanıp sıradakine geçilir. Hiçbiri olmazsa ya da yayın başarısızsa False:
    tur normal akışla sürer (yayın denendiyse aynı akşam ikinci kez denenmez)."""
    race = oyun_reels.race_due(data, now_tr)
    if not demo and not race and not oyun_reels.trial_due(data, now_tr):
        return False
    for kind in ["race"] if race and not demo else oyun_reels.trial_order(data, now_tr):
        try:
            item = _trial_item(kind, data, now_tr)
            if not item:
                print(f"[OYUN] {kind}: içerik yok, sıradaki tür.")
                continue
            if kind == "quiz":
                quiz_reels.build(item, OUTPUT_REEL)
            elif oyun_reels.logos_ok(item):
                oyun_reels.shorts_oyun.build(item, OUTPUT_REEL, comment_cta=False)
            else:
                print(f"[OYUN] {kind}: takım logosu inmedi, sıradaki tür.")
                continue
            if not item.get("hooked"):
                shorts_kanca.add_hook(OUTPUT_REEL, "quiz" if kind == "quiz" else "game", item)
            ok, why = video_reels.verify_reel(OUTPUT_REEL, video_reels.probe_media(OUTPUT_REEL)["duration"])
            print(f"[OYUN] {kind}: {item['title']} ({why})")
        except Exception as exc:
            print(f"::warning::[OYUN] {kind} üretilemedi, sıradaki tür: {str(exc)[:160]}")
            continue
        if ok:
            break
    else:
        print("[OYUN] Hiçbir oyun türü üretilemedi; tur normal akışla sürüyor.")
        return False
    mod = quiz_reels if kind == "quiz" else oyun_reels
    oyun_reels.note_try(data, now_tr)
    follow_outro.set_next_reason(mod.OUTRO)
    if not _publish_video_special(data, now_tr, mod.caption(item), {"credit": "", "records": []}, item["key"],
                                  cover=shorts_kanca.cover(REEL_COVER, "quiz" if kind == "quiz" else "game", item)):
        return False
    mod.mark_done(data, now_tr, item)
    oyun_reels.mark_kind(data, now_tr, kind)
    save_posted(data)
    write_step_summary("REEL - OYUN", item["title"], kind)
    return True


def try_ranking_series_reel(now_tr: datetime, data: dict, kind: str) -> bool:
    """Haftalık animasyonlu seri (haftalik_siralama.py). kind: 'puan' ya da 'gol'. Üretim ya da yayın başarısızsa False:
    tur normal akışla sürer, aynı gün bir kez daha denenir."""
    haftalik_siralama.note_try(data, now_tr, kind)
    try:
        ep = haftalik_siralama.pick(data, kind, now_tr)
        if not ep:
            print("[SIRALAMA] Yayınlanacak lig yok; tur normal akışla sürüyor.")
            save_posted(data)
            return False
        ok, why = video_reels.verify_reel(OUTPUT_REEL, haftalik_siralama.render(ep, OUTPUT_REEL))
        print(f"[SIRALAMA] {haftalik_siralama.title(ep)} ({why})")
        if not ok:
            save_posted(data)
            return False
    except Exception as exc:
        print(f"::warning::[SIRALAMA] Video üretilemedi, normal akış sürüyor: {str(exc)[:200]}")
        save_posted(data)
        return False
    follow_outro.set_next_reason(haftalik_siralama.OUTRO[kind])
    cap = haftalik_siralama.caption(kind, ep["label"], ep["rows"], ep["when"])
    before = json.loads(json.dumps(data[haftalik_siralama.STATE_KEY]))
    haftalik_siralama.mark_done(data, now_tr, ep)  # önce işaretle: sonucu belirsiz yayın ikinci kez çıkmasın
    save_posted(data)
    if not _publish_video_special(data, now_tr, cap, {"credit": "", "records": []}, f"siralama {kind} {ep['league']}",
                                  cover=shorts_kanca.cover(REEL_COVER, "ranking", {"board": kind}, haftalik_siralama.title(ep))):
        data[haftalik_siralama.STATE_KEY] = before
        save_posted(data)
        return False
    write_step_summary("REEL - HAFTALIK SIRALAMA", haftalik_siralama.title(ep), f"{len(ep['rows'])} satır")
    shorts_telegram.send_reel_for_shorts(OUTPUT_REEL, haftalik_siralama.title(ep), "standings")
    return True


def try_quiz_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """3 soruluk quiz (quiz_reels.py): oyun Reels'i çıkmayan akşamlarda, en az 3 günde bir, pazar hariç; bir Reels turunun yerine.
    Üretim ya da yayın başarısızsa False: tur normal haber Reels'iyle sürer."""
    if not demo and not quiz_reels.due(data, now_tr):
        return False
    quiz_reels.note_try(data, now_tr)
    try:
        item = quiz_reels.pick(data, now_tr)
        if not item:
            print("[QUIZ] Yeni soru kalmadı; tur normal akışla sürüyor.")
            return False
        quiz_reels.build(item, OUTPUT_REEL)
        if not item.get("hooked"):
            shorts_kanca.add_hook(OUTPUT_REEL, "quiz", item)
        ok, why = video_reels.verify_reel(OUTPUT_REEL, video_reels.probe_media(OUTPUT_REEL)["duration"])
        print(f"[QUIZ] {item['key']} ({why})")
        if not ok:
            return False
    except Exception as exc:
        print(f"::warning::[QUIZ] Video üretilemedi, normal akış sürüyor: {str(exc)[:160]}")
        return False
    follow_outro.set_next_reason(quiz_reels.OUTRO)
    if not _publish_video_special(data, now_tr, quiz_reels.caption(item), {"credit": "", "records": []}, item["key"],
                                  cover=shorts_kanca.cover(REEL_COVER, "quiz", item)):
        return False
    quiz_reels.mark_done(data, now_tr, item)
    save_posted(data)
    write_step_summary("REEL - QUIZ", item["title"], item["key"])
    return True


def run_value_ranking(now_tr: datetime, data: dict) -> bool:
    """Yalnız elle (mode=en_degerli): en değerli 20 takım animasyonu (deger_siralamasi.py). Aynı liste ikinci kez paylaşılmaz."""
    try:
        d = deger_siralamasi.load()
        if deger_siralamasi.posted(data, d["key"]) and not DRY_RUN:
            print(f"::warning::[DEĞER] Bu liste zaten paylaşıldı: {d['key']}")
            return False
        deger_siralamasi.build(d, OUTPUT_REEL)
        ok, why = video_reels.verify_reel(OUTPUT_REEL, deger_siralamasi.clock()[2])
        print(f"[DEĞER] {d['key']} ({why})")
        if not ok:
            return False
    except Exception as exc:
        print(f"::warning::[DEĞER] Video üretilemedi: {str(exc)[:200]}")
        return False
    follow_outro.set_next_reason(deger_siralamasi.OUTRO)
    if not _publish_video_special(data, now_tr, deger_siralamasi.caption(d), {"credit": "", "records": []}, d["key"]):
        return False
    deger_siralamasi.mark_done(data, now_tr, d["key"])
    save_posted(data)
    write_step_summary("REEL - EN DEĞERLİ TAKIMLAR", "En değerli 20 takım", d["key"])
    return True


# Elle çalıştırmada verilen resmi gol videoları (workflow girdisi video_url; yalnız mode=gol_maket)
GOAL_VIDEO_URLS = [u.strip() for u in os.getenv("GOAL_VIDEO_URL", "").split(",") if u.strip()][:4]


def try_goal_model_cup(now_tr: datetime, data: dict) -> bool:
    """Dört büyüklerin biten Türkiye Kupası / Süper Kupa maçından maket gol. ESPN'de kupa yok: skor Maçkolik,
    golcüler beIN, golün gelişimi maç yazısından. Yazıda gol anlatımı yoksa hiçbir şey uydurulmaz, video çıkmaz."""
    for label, events in _cup_score_events(now_tr).items():
        for ev in events:
            if not gecenin_sonuclari.is_big4(f"{ev['home']} {ev['away']}") or not gol_maket.open_match(data, ev):
                continue
            ev = bein_enrich_cup_event(ev)
            if not ev.get("goals") or ev.get("pen"):
                print(f"[MAKET] {ev['home']}-{ev['away']}: golcü verisi yok ya da penaltılarla bitti, video yapılmadı.")
                continue
            home, away = normalize_tr_sports_name(ev["home"]), normalize_tr_sports_name(ev["away"])
            day_text = f"{int(ev['tr_date'][8:])} {TR_MONTHS[int(ev['tr_date'][5:7]) - 1]} {ev['tr_date'][:4]}"
            report = None
            if not GOAL_VIDEO_URLS:
                links = [a["link"] for a in find_match_articles(ev, home, away, limit=5)]
                report = gol_maket.veri.find_cup_report(home, away, day_text, links)
            if not report and not GOAL_VIDEO_URLS:
                print(f"[MAKET] {home}-{away}: gol anlatımı olan maç yazısı henüz yok.")
                continue
            try:
                res = gol_maket.build(ev, home, away, gecenin_sonuclari.is_big4, OUTPUT_REEL, label, report=report,
                                      videos=GOAL_VIDEO_URLS)
                if res:
                    ok, why = video_reels.verify_reel(OUTPUT_REEL, video_reels.probe_media(OUTPUT_REEL)["duration"])
                    print(f"[MAKET] {res['title']} ({why})")
                    res = res if ok else None
            except Exception as exc:
                print(f"::warning::[MAKET] Video üretilemedi, normal akış sürüyor: {str(exc)[:900]}", flush=True)
                res = None
            gol_maket.note_try(data, ev)
            save_posted(data)
            if not res:
                continue
            follow_outro.set_next_reason(gol_maket.OUTRO)
            if _publish_video_special(data, now_tr, res["caption"], {"credit": "", "records": []}, f"gol_maket {res['title']}"):
                gol_maket.mark_done(data, now_tr, ev)
                save_posted(data)
                _goal_model_to_shorts(now_tr, res, ev)
                write_step_summary("REEL - OYUNCAK MAKET GOL", res["title"], label)
                return True
    return False


def try_goal_model_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """Oyuncak maket golü (gol_maket.py): dört büyüklerin her maçından bir gol (maç başına bir video), bir Reels turunun
    yerine.
    Maç yazısı henüz yoksa ya da üretim/yayın başarısızsa False: tur normal akışla sürer, sonraki turda yeniden denenir."""
    if not demo and not gol_maket.due(data, now_tr):
        return False
    if try_goal_model_cup(now_tr, data):
        return True
    shown = 0
    for back in range(8 if demo else 2):
        day = now_tr - timedelta(days=back)
        for sport, lg, _label, lg_title in VIDEO_MATCH_LEAGUES:
            for ev in fetch_espn_scoreboard(sport, lg, day.strftime("%Y%m%d")):
                if ev["state"] != "post" or not gecenin_sonuclari.is_big4(f"{ev['home']} {ev['away']}"):
                    continue
                if not demo and not gol_maket.open_match(data, ev):
                    continue
                home, away = normalize_tr_sports_name(ev["home"]), normalize_tr_sports_name(ev["away"])
                try:
                    res = gol_maket.build(ev, home, away, gecenin_sonuclari.is_big4, OUTPUT_REEL, lg_title,
                                          videos=GOAL_VIDEO_URLS if demo else ())
                    if res:
                        ok, why = video_reels.verify_reel(OUTPUT_REEL, video_reels.probe_media(OUTPUT_REEL)["duration"])
                        print(f"[MAKET] {res['title']} ({why})")
                        res = res if ok else None
                except Exception as exc:
                    print(f"::warning::[MAKET] Video üretilemedi, normal akış sürüyor: {str(exc)[:900]}", flush=True)
                    gol_maket.note_try(data, ev)
                    save_posted(data)
                    return False  # çizim dakikalar sürer: aynı turda ikinci maç denenmez (tur süresi 20 dk)
                gol_maket.note_try(data, ev)
                if not res:
                    save_posted(data)
                    continue
                follow_outro.set_next_reason(gol_maket.OUTRO)
                if not _publish_video_special(data, now_tr, res["caption"], {"credit": "", "records": []}, f"gol_maket {res['title']}"):
                    if demo:
                        continue
                    return False
                gol_maket.mark_done(data, now_tr, ev)
                save_posted(data)
                _goal_model_to_shorts(now_tr, res, ev)
                write_step_summary("REEL - OYUNCAK MAKET GOL", res["title"], lg_title)
                shown += 1
                if not demo or shown >= 1:
                    return True
    return shown > 0


def _publish_scene_reel(content: dict, now_tr: datetime, data: dict, context: str) -> bool:
    """Sahne sahne bilgi Reels'i (sahne_reels.py): üret, kapıdan geçir, yayınla. Yalnız yayın başarılıysa True."""
    res = video_reels.render_data_reel(
        sahne_reels.render_reel, OUTPUT_REEL, data=data, profile="sport", synth_wav_fn=_video_synth_wav,
        duration=sahne_reels.duration_of(content), content=content, brand=dict(SPORT_VIDEO_BRAND, accent=ACCENT_EMERALD))
    if not res:
        save_posted(data)
        return False
    follow_outro.set_next_reason(content["outro"])
    return _publish_video_special(data, now_tr, content["caption"], res, context)


def try_year_summary_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """"2026'da takımın" (yil_ozeti.py): yıl bitmeden bir gündüz Reels turunun yerine, bir kez."""
    if not demo and not yil_ozeti.due(data, now_tr):
        return False
    content = yil_ozeti.content(lambda team, size: takim_logo.ready(takim_logo.get(team), size))
    if not content:
        print("[YIL ÖZETİ] Takım logosu alınamadı; sonraki turda denenecek.")
        return False
    yil_ozeti.note_try(data)
    if not _publish_scene_reel(content, now_tr, data, "yil_ozeti 2026"):
        save_posted(data)
        return False
    yil_ozeti.mark_done(data, now_tr)
    save_posted(data)
    write_step_summary("REEL - 2026'DA TAKIMIN", "Dört büyüklerin yıl özeti", "yil_ozeti")
    return True


def _tomorrow_channels(matches: list, now_tr: datetime) -> dict:
    """{(ev, dep): kanal}: lig yayıncısı, bulunursa maçın tam kanalı (yarının yayın akışından)."""
    out = {(m["home"], m["away"]): get_league_tv_channel(m["label"]) for m in matches}
    rows = [f"{m['tr_time']} | {m['home']}-{m['away']} ({m['label']})" for m in matches]
    try:
        for m, row in zip(matches, add_exact_channels(rows, now_tr + timedelta(days=1))):
            exact = re.search(r"•\s*([^()]+)\)\s*$", row)
            if exact:
                out[(m["home"], m["away"])] = exact.group(1).strip()
    except Exception as exc:
        print(f"[YARIN] Tam kanal bulunamadı: {str(exc)[:80]}")
    return out


def try_tomorrow_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """"Yarın ne var?" (yarin.py): akşam bir Reels turunun yerine. Kayda değer maç yoksa False."""
    if not demo and not yarin.due(data, now_tr):
        return False
    for _ahead in range(14 if demo else 1):  # deneme modunda maçsız günlerde sıradaki maç gününe bakılır
        events = fetch_mackolik_fixtures(yarin.tomorrow(now_tr))
        matches = yarin.pick(events or [], yarin.tomorrow(now_tr))
        if matches or not demo:
            break
        now_tr += timedelta(days=1)
    if not matches:
        print("[YARIN] Yarın için yeterli maç yok; video yapılmıyor.")
        return False
    yarin.note_try(data, now_tr)
    channels = _tomorrow_channels(matches, now_tr)
    content = yarin.content(now_tr, events, lambda m: channels.get((m["home"], m["away"]), ""),
                            lambda h, a: takim_logo.match_crests(h, a, 58))
    if not _publish_scene_reel(content, now_tr, data, "yarın"):
        save_posted(data)
        return False
    yarin.mark_done(data, now_tr)
    save_posted(data)
    write_step_summary("REEL - YARIN NE VAR", f"{len(matches)} maç", "yarin")
    return True


def try_lineup_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """"İlk 11'ini sen kur" (ilk11.py): dört büyüklerin maçından önce bir Reels turunun yerine."""
    if not demo and not ilk11.due(data, now_tr):
        return False
    def _fixtures(day):  # Maçkolik kupayı da verir ama GitHub'a ara sıra 403 döner: ESPN lig ve Avrupa maçları eklenir
        return (fetch_mackolik_fixtures(day, tries=1) or []) + [
            ev for sport, lg, _a, _b in VIDEO_MATCH_LEAGUES for ev in fetch_espn_scoreboard(sport, lg, day.replace("-", ""))
            if "postpon" not in str(ev.get("status_detail", "")).lower()]

    match = ilk11.next_match(data, now_tr, _fixtures, ahead_hours=24 * 30 if demo else 36)
    if not match:
        return False
    players = ilk11.squad(match["team"])
    logo = takim_logo.ready(takim_logo.get(match["team"]), 150)
    if not players or logo is None:
        print(f"[İLK 11] {match['team']} kadrosu ya da logosu alınamadı; video yapılmıyor.")
        return False
    ilk11.note_try(data, now_tr)
    if not _publish_scene_reel(ilk11.content(match, players, logo), now_tr, data, "ilk 11"):
        save_posted(data)
        return False
    ilk11.mark_done(data, now_tr, match)
    save_posted(data)
    write_step_summary("REEL - İLK 11'İNİ SEN KUR", f"{match['home']} - {match['away']}", "ilk11")
    return True


def try_claim_report_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """"İddia karnesi" (iddia_karnesi.py): pazar bir Reels turunun yerine, haftada bir."""
    if not demo and not iddia_karnesi.due(data, now_tr):
        return False
    iddia_karnesi.harvest(data, now_tr)
    iddia_karnesi.extract(data, generate_content)
    rows, open_count = iddia_karnesi.resolved(data)
    content = iddia_karnesi.content(rows, open_count, lambda club: takim_logo.ready(takim_logo.get(club), 58))
    if not content:
        print(f"[İDDİA KARNESİ] Kanıtlı {len(rows)} sonuç, {open_count} açık iddia; video yapılmıyor.")
        save_posted(data)
        return False
    iddia_karnesi.note_try(data, now_tr)
    if not _publish_scene_reel(content, now_tr, data, "iddia karnesi"):
        save_posted(data)
        return False
    iddia_karnesi.mark_done(data, now_tr, rows)
    save_posted(data)
    write_step_summary("REEL - İDDİA KARNESİ", f"{len(rows)} sonuç", "iddia_karnesi")
    return True


def try_transfer_board_reel(now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """Devre arası transfer panosu (transfer_panosu.py): yeni resmi hareket varsa bir Reels turunun yerine, günde bir."""
    if not demo and not transfer_panosu.due(data, now_tr):
        return False
    fetch_candidate_news(set())  # kanıt toplar (transfer_panosu.see); paylaşılmış haberler de sayılır
    transfer_panosu.see_official(data, now_tr)
    transfer_panosu.harvest(data, now_tr)
    transfer_panosu.extract(data, generate_content)
    rows = transfer_panosu.moves(data)
    content = None
    if demo or transfer_panosu.new_moves(data, rows):
        content = transfer_panosu.content(rows, lambda club, size: takim_logo.ready(takim_logo.get(club), size))
    if not content:
        print(f"[TRANSFER PANOSU] Yeni resmi hareket yok ya da pano kurulamadı ({len(rows)} kayıt).")
        save_posted(data)
        return False
    transfer_panosu.note_try(data, now_tr)
    if not _publish_scene_reel(content, now_tr, data, "transfer panosu"):
        save_posted(data)
        return False
    transfer_panosu.mark_done(data, now_tr, rows)
    save_posted(data)
    write_step_summary("REEL - TRANSFER PANOSU", f"{len(rows)} resmi hareket", "transfer_panosu")
    return True


def try_video_special_reel(now_tr: datetime, data: dict, date_str: str) -> bool:
    """Reels turunda sırayla: bugün biten büyük kulüp maçının akış animasyonu (gol dakikaları) > haftalık
    puan durumu / gol krallığı serisi > gece günün spor manşetleri geri sayımı. Toplam günde en çok 3."""
    day = now_tr.strftime("%Y-%m-%d")
    vs = data.setdefault("video_specials", {})
    for k in [k for k in vs if k < (now_tr - timedelta(days=8)).strftime("%Y-%m-%d")]:
        vs.pop(k, None)
    done = vs.setdefault(day, [])
    if try_transfer_board_reel(now_tr, data):
        return True
    if try_year_summary_reel(now_tr, data) or try_claim_report_reel(now_tr, data) or try_lineup_reel(now_tr, data):
        return True
    # Deneme haftası: akşam oyun videosu maç akışından, maket golden ve günlük özel video sınırından önce gelir
    if try_trial_game_reel(now_tr, data):
        return True
    if len(done) >= MAX_DAILY_VIDEO_SPECIALS:
        # seri ve "yarın ne var" günlük özel video sınırına takılmaz
        return try_tomorrow_reel(now_tr, data) or try_daily_series_reel(now_tr, data)
    h = now_tr.hour
    brand = dict(SPORT_VIDEO_BRAND, accent=ACCENT_EMERALD)

    # 1. Maç akışı: skor sayacı gol dakikasında artar (ESPN gerçek verisi)
    matches_done = set(data.get("video_matches_done", []))
    # Avrupa maçları gece yarısından sonra biter; sabah turları dünün maçlarını da yakalar
    match_days = [now_tr] + ([now_tr - timedelta(days=1)] if h < 12 else [])
    for sport, lg, lg_label, lg_title in VIDEO_MATCH_LEAGUES:
        events = [ev for d in match_days for ev in fetch_espn_scoreboard(sport, lg, d.strftime("%Y%m%d"))
                  if ev.get("tr_date") == d.strftime("%Y-%m-%d")]
        for ev in events:
            if ev["state"] != "post":
                continue
            match_text = f"{ev['home']} {ev['away']}".lower()
            if not any(b in match_text for b in _VIDEO_BIG_FOOTBALL):
                continue
            key = f"{ev['tr_date']}|{lg}|{ev['home']}|{ev['away']}"
            if key in matches_done or key in data.get("posted_scores", []):
                continue  # maç sonu zaten Reels/kart olarak paylaşıldı
            data["video_matches_done"] = (data.get("video_matches_done", []) + [key])[-60:]
            home_tr, away_tr = normalize_tr_sports_name(ev["home"]), normalize_tr_sports_name(ev["away"])
            goals = [{"minute": g.get("minute", ""), "player": g["player"],
                      "side": "home" if g.get("team_id") == ev.get("home_id") else "away",
                      "tag": " (k.k.)" if g.get("own_goal") else (" (pen.)" if g.get("penalty") else "")}
                     for g in (ev.get("goals") or []) if g.get("player")]
            res = _render_match_video(ev, lg_title, home_tr, away_tr, goals,
                                      fetch_match_stats(sport, lg, ev.get("id", ""), ev.get("home_id", "")),
                                      get_dynamic_accent(lg_label, ""), now_tr.strftime("%d.%m.%Y"), data)
            done.append("match_flow")
            if res:
                headline = f"{home_tr} {ev['home_score']}-{ev['away_score']} {away_tr}"
                goal_txt = "\n".join(f"⚽ {g['minute']} {g['player']}{g['tag']} ({home_tr if g['side'] == 'home' else away_tr})" for g in goals)
                tag_lg = re.sub(r"[^a-zçğıöşü0-9]", "", lg_label.lower())
                cap = (f"MAÇIN AKIŞI | {headline} ({lg_label})\n\n" + (goal_txt + "\n\n" if goal_txt else "Golsüz bitti.\n\n")
                       + "Maçın kırılma anı hangi goldü? Yorumlarda yaz.\n\n"
                       f"@mansetotesispor\n#maçsonucu #{tag_lg} #futbol #ManşetÖtesiSpor")
                if _publish_video_special(data, now_tr, cap, res, f"match_flow {headline}"):
                    write_step_summary("REEL - MAÇ AKIŞI", headline, lg_label)
                    _match_reel_to_shorts(f"{headline} | Maçın Akışı ({lg_title})", "match_flow", key, home_tr, away_tr,
                                         shorts_tespit.match_end(home_tr, away_tr, ev["home_score"], ev["away_score"], goals))
                return True
            save_posted(data)

    # Oyuncak maket golü: maç akışı çıktıktan sonraki turlarda, maç yazısı yayımlanınca
    if try_goal_model_reel(now_tr, data):
        return True

    # 2. Haftalık animasyonlu seri: salı puan durumu, perşembe gol krallığı (17-18, olmazsa 22)
    kind = haftalik_siralama.due(data, now_tr)
    if kind and try_ranking_series_reel(now_tr, data, kind):
        done.append("siralama_" + kind)
        save_posted(data)
        return True

    # 3. Derbi simülasyonu / kariyerden tahmin (19-21, iki günde bir). Deneme haftasında yerine try_trial_game_reel (üstte)
    old_games = not oyun_reels.trial_active(now_tr)
    if old_games and try_game_reel(now_tr, data):
        return True

    # Quiz: oyun Reels'i çıkmayan akşamlarda (19-21, en az 3 günde bir, pazar hariç)
    if old_games and try_quiz_reel(now_tr, data):
        return True

    # "Yarın ne var?" (20-23, günde bir)
    if try_tomorrow_reel(now_tr, data):
        return True

    # Günlük seri "Gecenin 3 olayı"
    if try_daily_series_reel(now_tr, data):
        return True

    # 4. Yedek (seri iki denemede de çıkamadıysa) günün spor manşetleri: hızlı geçişli geri sayım (her madde ayrı telifsiz spor klibi)
    series_state = data.get(gunluk_seri.STATE_KEY) or {}
    series_failed = int((series_state.get("tries") or {}).get(gunluk_seri.series_day(now_tr), 0)) > 0 \
        and series_state.get("last") != gunluk_seri.series_day(now_tr)
    if (h >= 23 or h <= 2) and series_failed and "day_list" not in done:
        items = [it for it in data.get("today_items", [])[-8:] if it.get("title")]
        items = list({it["title"]: it for it in items}.values())[-5:][::-1]
        if len(items) >= 4:
            done.append("day_list")
            res = video_reels.build_list_reel(
                items, OUTPUT_REEL, header="GÜNÜN SPOR GÜNDEMİ", brand=SPORT_VIDEO_BRAND, accent=ACCENT_EMERALD,
                accent_hex=rgb_to_ffmpeg_hex(ACCENT_EMERALD), data=data, profile="sport", synth_wav_fn=_video_synth_wav,
                queries_for=lambda it: pick_pixabay_queries({"title": it.get("title", ""), "summary": it.get("sum", ""),
                                                             "category": it.get("category", "")}),
                forbidden_tags=tuple(PIXABAY_FORBIDDEN_TAGS) + video_reels.DEFAULT_FORBIDDEN, pixabay_category="sports",
                photo_for=_list_item_photo,
                logos_for=lambda it: takim_logo.news_logos(it.get("title", ""), it.get("sum", "")))
            if res:
                lines = [ozet_satiri.content_line(it["title"], it.get("sum") or it.get("summary", "")) for it in items]   # başlık tek başına yetmez
                cap = ("[GÜNÜN SPOR GÜNDEMİ]\n\n" + "\n\n".join(f"{n}. {it['title']}" + (f"\n{line}" if line else "")
                                                              for n, (it, line) in enumerate(zip(items, lines), 1))
                       + "\n\nBugünün en büyük spor haberi hangisiydi?\n\n"
                       "@mansetotesispor\n#spor #futbol #günözeti #ManşetÖtesiSpor")
                if _publish_video_special(data, now_tr, cap, res, "day_list"):
                    write_step_summary("REEL - GÜNÜN LİSTESİ", f"{len(items)} manşet", "Telifsiz stok video")
                return True
            save_posted(data)
    return False


def _spor_metin_hazirla(article: dict, data: dict, now_tr: datetime) -> bool:
    """Tarafsız başlık + kapalı ifade açıcı + skorsuz maç başlığı + puan durumu satırı (spor_metin.py).
    False: haber bu tur basılmaz; link işaretlenir (her turda takılmasın), sayaç artmaz. Hata olursa yayını bozmaz (True)."""
    try:
        if not isimsiz.apply(article, generate_content):
            return _haber_atla(article, data, f"başlık kim/ne olduğunu söylemiyor: {article.get('title', '')[:80]}")
        res = spor_metin.prepare_article(
            article, data=data, now=now_tr, fetch_scoreboard=fetch_espn_scoreboard,
            fetch_standings=fetch_superlig_standings, generate=generate_content)
    except Exception as exc:
        print(f"[SPOR-METIN] hata, haber olduğu gibi kullanılıyor: {str(exc)[:120]}")
        return True
    for _n in res.notes:
        print(f"[SPOR-METIN] {_n}")
    if res.ok:
        return True
    return _haber_atla(article, data, res.reason)


def _haber_atla(article: dict, data: dict, reason: str) -> bool:
    print(f"[SPOR-METIN] Haber atlandı: {reason}")
    if article.get("link") and not isimsiz.temporary():  # yapay zekâ yokken bekletilen haber sonra yeniden denenir
        data["urls"].append(article["link"])
    save_posted(data)
    write_step_summary("ATLANDI", "Kapalı/eksik başlık", reason[:120])
    return False


def _pick_prepared(pool: list, data: dict, now_tr: datetime, tried: set | None = None, first: dict | None = None, attempts: int = 3) -> dict | None:
    """pick_verified_article + desk_review + metin hazırlığı; hazırlanamayan haber işaretlenip sıradaki denenir."""
    tried = tried if tried is not None else set()
    art = first
    for _i in range(attempts):
        if art is None:
            nxt = [c for c in pool if c.get("link") not in tried]
            if not nxt:
                return None
            art = pick_verified_article(nxt, data.get("last_source", ""), data.get("last_category", ""), data.get("today_items", []), data.get("recent_topics", []))
            if not art:
                return None
            for _n in desk_review(art):
                print(f"[KATEGORİ MASASI] {_n}")
        tried.add(art.get("link"))
        if _spor_metin_hazirla(art, data, now_tr):
            if art.get("score_enriched") and _is_duplicate_event_24h(art.get("title", ""), art.get("summary", ""), data.get("today_items", [])):
                print(f"[SPOR-METIN] Skorlu başlık bugün paylaşılanla aynı olay, atlandı: {art.get('title','')[:70]}")
                data["urls"].append(art["link"])
                save_posted(data)
                art = None
                continue
            listed = ayni_olay.shared_result(art.get("title", ""), [m for m in data.get("shared_results", []) if m["ts"] > time.time() - 86400])
            if listed:
                print(f"[AYNI OLAY] Bu sonuç gecenin sonuçlarında paylaşıldı, atlandı: {listed}")
                data["urls"].append(art["link"])
                save_posted(data)
                art = None
                continue
            return art
        art = None
    return None


def run_match_drawing_demo(now_tr: datetime, date_str: str, data: dict) -> bool:
    """Yalnız deneme modu (workflow: mode=mac_sonu_cizim + dry_run): son 3 günün biten büyük kulüp maçının maç sonu
    videosunu (gönderi + Story) üretir.
    yeniden eskiye, maç sonu çizim Reels'ini üretir ve sahte yayına verir. posted.json'a hiçbir şey yazılmaz."""
    if not DRY_RUN:
        print("::error::mac_sonu_cizim modu yalnız deneme modunda (dry_run) çalışır.")
        return False
    evs = []
    for sport, lg, lg_label, _t in VIDEO_MATCH_LEAGUES:
        for back in range(0, 4):
            d = (now_tr - timedelta(days=back)).strftime("%Y%m%d")
            for ev in fetch_espn_scoreboard(sport, lg, d):
                txt = f"{ev['home']} {ev['away']}".lower()
                if ev.get("state") == "post" and any(b in txt for b in _VIDEO_BIG_FOOTBALL):
                    if all(e["id"] != ev["id"] for e, _l, _ll in evs):
                        evs.append((ev, lg, lg_label))
    for ev in _cup_score_events(now_tr).get("Türkiye Kupası", []):  # devre arasında ESPN'de büyük kulüp maçı yok
        if ev.get("state") == "post" and gecenin_sonuclari.is_big4(f"{ev['home']} {ev['away']}"):
            evs.append((bein_enrich_cup_event(ev), "Türkiye Kupası", "ZİRAAT TÜRKİYE KUPASI"))
    evs.sort(key=lambda x: -float(x[0].get("start_ts") or 0))
    print(f"Deneme: {len(evs)} biten büyük kulüp maçı bulundu.")
    for ev, lg, lg_label in evs[:3]:
        home_tr, away_tr = normalize_tr_sports_name(ev["home"]), normalize_tr_sports_name(ev["away"])
        headline = f"{home_tr} {ev['home_score']} - {ev['away_score']} {away_tr}"
        print(f"Deneme maçı: {headline} ({lg_label}, {ev.get('tr_date')})")
        accent = get_dynamic_accent(lg_label, headline)
        goals = [{"minute": g.get("minute", ""), "player": g["player"],
                  "side": "home" if g.get("team_id") == ev.get("home_id") else "away",
                  "tag": " (k.k.)" if g.get("own_goal") else (" (pen.)" if g.get("penalty") else "")}
                 for g in (ev.get("goals") or []) if g.get("player")]
        stats = fetch_match_stats("soccer", lg, ev.get("id", ""), ev.get("home_id", "")) if ev.get("id") else []
        import sports_cards
        _d = datetime.strptime(ev["tr_date"], "%Y-%m-%d")
        sports_cards.build_match_result_card(home_tr, away_tr, ev["home_score"], ev["away_score"], lg_label,
                                             f"{_d:%d.%m.%Y}" + date_str[10:], POST_IMAGE, goals=goals, stats=stats,
                                             accent=accent, logos=takim_logo.pair(ev["home"], ev["away"]))
        goal_txt = ", ".join(f"{g['minute']} {g['player']}" for g in goals)
        caption = sanitize_and_validate_caption(
            f"MS | {home_tr} {ev['home_score']}-{ev['away_score']} {away_tr} ({lg_label})\n\n"
            + (f"Goller: {goal_txt}\n\n" if goal_txt else "")
            + hat_trick_line(goals)
            + "Maçın öne çıkan ismi ve kırılma anı sence neydi? Yorumlarda paylaş.\n\n"
            "@mansetotesispor\n#maçsonucu #futbol #ManşetÖtesiSpor")
        day = f"{_d:%d.%m.%Y}" + date_str[10:]  # kartta ve videoda maçın günü
        if _publish_match_end_reel(ev, lg, lg_label, home_tr, away_tr, goals, stats, accent, day, caption, data):
            if _match_story_ready:
                shutil.copyfile(MATCH_STORY_FRAME, STORY_IMAGE)
                story_url = upload_to_imgbb(STORY_IMAGE)
                _STORY_CLIPS[story_url] = (MATCH_STORY_VIDEO, STORY_IMAGE)
                publish_story(story_url)
            write_step_summary("DENEME - MAÇ SONU VİDEOSU", headline, lg_label)
            return True
    print("Deneme: hiçbir maç için maç sonu videosu üretilemedi (ayrıntı yukarıda).")
    write_step_summary("DENEME - MAÇ SONU VİDEOSU", "Üretilemedi", "Ayrıntı logda")
    return False


def run_logo_demo(now_tr: datetime, date_str: str) -> None:
    """Yalnız deneme modu (mode=logolar): takım logolu kartları gerçek veriyle dryrun_out/ klasörüne çizer, logosu
    bulunamayan takımları loga yazar. Yayın ve posted.json yok."""
    if not DRY_RUN:
        print("::error::logolar modu yalnız deneme modunda (dry_run) çalışır.")
        return
    import sports_cards
    out = Path("dryrun_out")
    out.mkdir(exist_ok=True)
    n_rows, missing, best = 0, set(), []
    for ahead in range(0, 3):
        groups = {}
        for ev in fetch_mackolik_fixtures((now_tr + timedelta(days=ahead)).strftime("%Y-%m-%d")) or []:
            for n in (ev["home"], ev["away"]):
                if takim_logo.get(n) is None:
                    missing.add(n)
            line = f"{ev['tr_time']} | {_card_team(ev['home'])}-{_card_team(ev['away'])} ({ev['label']})"
            groups.setdefault(ev["label"], []).append((0 if any(b in line.lower() for b in TURKISH_BIG_CLUBS) else 1, ev["tr_time"], line))
            n_rows += 1
        picked, pages = plan_fixture_carousel(groups)
        rows = [m[2] for m in picked]
        if len(group_rows_by_country(rows)) > len(group_rows_by_country(best)):
            best = rows
        for i, (title, sub, pg) in enumerate([("BUGÜN HANGİ MAÇLAR VAR?", "Deneme", rows)] * bool(rows) + pages):
            build_table_card_image("GÜNÜN FİKSTÜRÜ", title, sub, pg, "", date_str, out / f"logo_fikstur_{ahead}_{i}.jpg", by_country=i == 0)
        if rows:
            print(f"--- {ahead} gün sonrası açıklaması ---\n{country_caption(rows)}")
    if best:
        build_table_card_image("MAÇ GÜNÜ", "GÜNÜN ÖNE ÇIKAN MAÇLARI", "Deneme", best, "", date_str, out / "logo_fikstur_story.jpg",
                               is_story=True, by_country=True)
        hf_sahne.render_fixture(
            out / "logo_fikstur_reels.mp4", _fixture_rows_to_dicts([r for _h, g in group_rows_by_country(best) for r in g]),
            title="GÜNÜN FİKSTÜRÜ", subtitle="Bugün hangi maçlar var?", date_str=now_tr.strftime("%d.%m.%Y"),
            source_note="Saatler TSİ", brand=dict(SPORT_VIDEO_BRAND, accent=(234, 179, 8)), crest_fn=takim_logo.match_crests)
    print(f"Logo denemesi: {n_rows} maç, logosu bulunamayan takımlar: {', '.join(sorted(missing)) or 'yok'}")
    st = fetch_superlig_standings(limit=None)
    for r in st:
        r["team"] = normalize_tr_sports_name(r["team"])
    if st:
        sports_cards.build_standings_card(st, out / "logo_puan.jpg", date_str, "Deneme", logo_fn=takim_logo.get)
    nba = [e for d in (0, 1) for e in fetch_espn_scoreboard("basketball", "nba", (now_tr - timedelta(days=d)).strftime("%Y%m%d"))]
    pre, post = [e for e in nba if e["state"] == "pre"], [e for e in nba if e["state"] == "post"]
    if pre:
        sports_cards.build_nba_fixture_card(pre, out / "logo_nba_fikstur.jpg", date_str, "Deneme", logo_fn=takim_logo.get_nba)
    if post:
        sports_cards.build_nba_results_story(_nba_card_games(post), out / "logo_nba_sonuc.jpg", date_str, "Deneme",
                                             logo_fn=takim_logo.get_nba)
    for i, (h_, a_) in enumerate((("Galatasaray", "Fenerbahçe"), ("Beşiktaş", "Trabzonspor"))):
        sports_cards.build_match_result_card(h_, a_, 0, 0, "DENEME KARTI", date_str, out / f"logo_mac_{i}.jpg",
                                             logos=takim_logo.pair(h_, a_))
    print("Logo denemesi bitti.")


DEPARTURE_DEMO = (  # gerçek haberler: maç karneli hoca, basketbol koçu (başlık, bağlantı, fotoğraf, yayın zamanı)
    ("Çorum FK'de Burak Yılmaz ile yollar ayrıldı!", "https://www.fanatik.com.tr/son-dakika/son-dakika-corum-fkde-burak-yilmaz-ile-yollar-ayrildi-super-lig-ekibi-resmen-duyurdu-2648360",
     "", 1797420000),
    ("Galatasaray'da Frederic Dusart ile yollar ayrıldı", "https://www.aspor.com.tr/basketbol/2026/12/23/galatasaray-cagdas-faktoringde-frederic-dusart-ile-yollar-ayrildi",
     "https://iaaspr.tmgrup.com.tr/b6cb9c/1200/1200/273/0/948/675?u=https://iaspr.tmgrup.com.tr/2026/12/23/galatasaray-cagdas-faktoringde-frederic-dusart-ile-yollar-ayrildi-1798022981622.jpg", 0),
    # 24.12.2026: aynı haberin Sözcü'deki fotoğrafı başka bir kişiydi ve karta girmişti
    ("Galatasaray'da istifa kararı KAP'a bildirildi", "https://www.ntvspor.net/futbol/galeri-son-dakika-galatasarayda-flas-istifa-kapa-bildirildi-435322",
     "https://images.ntvspor.net/images/galatasaray-logo-170912.jpg", 0),
)


def run_departure_demo(now_tr: datetime, data: dict) -> None:
    """Yalnız deneme modu (mode=yollar_ayrildi): gerçek ayrılık haberleriyle uygun bütün tasarımları dryrun_out/ klasörüne çizer."""
    if not DRY_RUN:
        print("::error::yollar_ayrildi modu yalnız deneme modunda (dry_run) çalışır.")
        return
    out = Path("dryrun_out")
    out.mkdir(exist_ok=True)
    arts = [{"title": t, "link": u, "image_url": img, "pub_ts": ts, "category": "SÜPER LİG", "source": "Deneme", "summary": ""}
            for t, u, img, ts in DEPARTURE_DEMO]
    live = fetch_candidate_news(set())  # bugünkü akıştan tanınan ayrılık haberleri
    found = [c for c in live if yollar_ayrildi.is_departure(c.get("title_orig") or c["title"], c.get("summary", ""))]
    print(f"Akışta {len(live)} haber, ayrılık sayılan: {[c['title'] for c in found]}")
    print(f"Ayrılık sözü geçip sayılmayan: {[c['title'] for c in live if c not in found and yollar_ayrildi._TITLE_RE.search(yollar_ayrildi._low(c['title']))]}")
    for i, art in enumerate(arts + [f for f in found if f["link"] not in {a["link"] for a in arts}][:3]):
        title, link = art["title"], art["link"]
        art["summary"] = enrich_summary_from_url(link, art.get("summary", ""), title=title)
        print(f"--- {title}\nayrılık haberi: {yollar_ayrildi.is_departure(title, art['summary'])} | {art['summary'][:500]}")
        for style in yollar_ayrildi.STYLES:
            if style == "karne" and not (art.get("_ayrilik") or {}).get("maclar"):
                continue
            print(style, departure_card(art, live, data, out / f"ayrilik_{i}_{style}.jpg", style=style))
        print(f"bilgi: {art.get('_ayrilik')}")
        if i == 0:
            print("story", departure_story(art, live, data), "reels", bool(departure_reel(art, data, live)))


def _publish_spor_breaking(b_article: dict, is_major: bool, data: dict, now_tr: datetime, date_str: str, candidates: list) -> bool:
    """Seçilmiş son dakika haberini yayınlar: her zaman Story, çok büyükse ayrıca Post. Yayınlandıysa True."""
    today_key = now_tr.strftime("%Y-%m-%d")
    b_bg = ARTICLE_BG_IMG if fetch_article_image_with_backup(b_article, ARTICLE_BG_IMG, candidates) else None
    if not departure_story(b_article, candidates, data):
        build_single_story_image(b_article, date_str, is_breaking=True, bg_image=b_bg)
    s_url = upload_to_imgbb(STORY_IMAGE)
    son_denetim.current_article = b_article
    b_ok = publish_story(s_url)

    if is_major:
        build_feed_post_image(
            b_article["category"], b_article["title"], b_article["summary"], b_article["source"], date_str, is_breaking=True, bg_image=b_bg,
            standing=b_article.get("standing_line", "")
        )
        departure_card(b_article, candidates, data, POST_IMAGE)
        p_url = upload_to_imgbb(POST_IMAGE)
        b_ok = publish_feed_post(p_url, build_caption(b_article, is_breaking=True)) or b_ok

    # Kurul reddetse de link işaretlenir (her turda aynı habere takılmasın); sayaç yalnızca yayında artar
    if not b_ok and not acil.duplicate() and son_denetim.turn_lost() and son_denetim.retry_later(b_article["link"]):
        print("Son dakika son denetime takıldı; haber işaretlenmedi, sıradaki turda yeniden denenecek.")
        save_posted(data)
        return False
    if not b_ok and son_denetim.turn_skipped():  # denetlenemedi: haber işaretlenmez, sonraki turda yeniden denenir
        save_posted(data)
        return False
    data["urls"].append(b_article["link"])
    if not b_ok:
        print("Son dakika yayınlanamadı (kurul reddi); sayaçlar artırılmadı.")
        save_posted(data)
        return False
    record_recent_topic(data, b_article.get("title_orig") or b_article["title"])
    data["today_items"].append({
        "category": b_article["category"],
        "source": b_article["source"],
        "title": b_article["title"],
        **({"title_orig": b_article["title_orig"]} if b_article.get("title_orig") else {}),
        "sum": str(b_article.get("summary", ""))[:240],
        "link": b_article.get("link", ""),
        **({"img": b_article["image_url"]} if b_article.get("image_url") else {}),
    })
    data["daily_counts"][today_key]["breaking"] = data["daily_counts"][today_key].get("breaking", 0) + 1
    data["last_breaking_iso"] = now_tr.isoformat()
    data["last_source"] = b_article["source"]
    data["last_category"] = b_article["category"]
    save_posted(data)
    write_step_summary("SON DAKİKA", b_article["title"], f"{b_article['category']} • {b_article['source']}")
    return True


BREAKING_MAX_TRIES = 6


def try_club_announcement(mode: str, now_tr: datetime, data: dict, demo: bool = False) -> bool:
    """Kulübün resmi sitesindeki açıklamayı bu haber turunun YERİNE paylaşır (kulup_duyuru.py). demo: yalnız deneme modu,
    yaş ve sıklık sınırı olmadan en yeni 3 açıklama."""
    if not demo and (os.getenv("ACIL_HABER") or not kulup_duyuru.quota_ok(data, now_tr)):
        return False
    items = kulup_duyuru.fetch_items(data, None if demo else now_tr)
    items = sorted(items, key=lambda x: x["published"], reverse=True)
    if demo:
        items = [i for i in items if kulup_duyuru.wanted(i["title"], i["body"])][:3]
    else:
        items = kulup_duyuru.pick(items, data, now_tr)
    done = False
    for item in items:
        print(f"[KULÜP DUYURUSU] {item['club']}: {item['title']} ({item['published']:%d.%m %H:%M})")
        if not demo and _is_duplicate_event_24h(item["title"], item["body"], data.get("today_items", [])):
            print("[KULÜP DUYURUSU] aynı olay haber olarak paylaşılmış, atlanıyor.")
            kulup_duyuru.mark(data, item)
            save_posted(data)
            continue
        if not kulup_duyuru.build_card(item, POST_IMAGE):
            print("[KULÜP DUYURUSU] kart kurulamadı (logo yok ya da metin sığmıyor).")
            continue
        caption = kulup_duyuru.caption(item)
        if demo:
            print(caption)
        son_denetim.current_article = {"title": item["title"], "summary": item["body"], "link": item["url"],
                                       "source": item["club"], "category": kulup_duyuru.branch(item)}
        ok = publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
        if demo:
            done = done or bool(ok)
            continue
        if not ok:
            if not son_denetim.turn_skipped():
                kulup_duyuru.mark(data, item)  # reddedilen duyuru her turda yeniden denenmesin
                save_posted(data)
            return False
        kulup_duyuru.mark(data, item, now_tr)
        title = f"{item['club']}: {item['title']}"
        data["urls"].append(item["url"])
        record_recent_topic(data, title)
        data["today_items"].append({"category": kulup_duyuru.branch(item), "source": item["club"], "title": title,
                                    "sum": item["body"][:240], "link": item["url"]})
        counts = data["daily_counts"].setdefault(now_tr.strftime("%Y-%m-%d"), {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})
        key = "breaking" if mode == "breaking" else "posts"
        counts[key] = counts.get(key, 0) + 1
        data["last_post_iso"] = now_tr.isoformat()
        save_posted(data)
        write_step_summary("KULÜP DUYURUSU", item["title"], item["club"])
        return True
    return done


def _run_breaking(candidates: list, data: dict, now_tr: datetime, date_str: str) -> bool:
    """Son dakika turu. Seçilen aday elenirse (tekrar, metin/uygunluk denetimi, son denetim) tur boşa gitmez: sıradaki aday
    denenir; tarayıcının bulduğu haberde bu, aynı olayın başka kaynaktaki hâlidir. Yayınlandıysa True."""
    pool, reasons, started = list(candidates), [], time.time()
    for _attempt in range(BREAKING_MAX_TRIES):
        if time.time() - started - acil.waited_sec() > NEWS_RETRY_MAX_SEC:
            break
        son_denetim.begin()
        art, is_major = pick_breaking_article(pool, max_age_minutes=BREAKING_SCAN_MAX_AGE_MINUTES)
        if not art:
            break
        link = art.get("link")
        pool = [c for c in pool if c is not art and c.get("link") != link]
        if _is_duplicate_event_24h(art["title"], art.get("summary", ""), data.get("today_items", [])):
            print(f"Son dakika adayı bugün zaten paylaşıldı (24s olay kilidi): {art['title']}")
            reasons.append(f"{art['source']}: bugün zaten paylaşılmış sayıldı")
            data["urls"].append(link)
            save_posted(data)
            continue
        for _n in desk_review(art):
            print(f"[KATEGORİ MASASI] {_n}")
        art["summary"] = enrich_summary_from_url(link, art["summary"], title=art.get("title", ""))
        if not _spor_metin_hazirla(art, data, now_tr) or not verify_sports_relevance(art):
            reasons.append(f"{art['source']}: içerik doğrulaması reddetti")
            continue
        if _publish_spor_breaking(art, is_major, data, now_tr, date_str, candidates):
            return True
        if acil.duplicate() or son_denetim.turn_skipped():
            return False
        # Son denetim engellediyse hatalı cümle çıkarılıp aynı haber hemen yeniden denenir (15 dk sonraki tur beklenmez)
        if son_denetim.turn_lost() and son_denetim.repair_article(art, "FUTBOL" if art.get("category") in _FOOTBALL_CATEGORIES else ""):
            print("Son denetim sonrası yeniden deneme: aynı haber, hatası düzeltildi")
            son_denetim.begin()
            if _publish_spor_breaking(art, is_major, data, now_tr, date_str, candidates):
                return True
        reasons.append(f"{art['source']}: yayın denetimi engelledi")
    print(f"Son {BREAKING_SCAN_MAX_AGE_MINUTES} dakikada kritik Son Dakika spor haberi yok. Sessizce çıkılıyor.")
    write_step_summary("SON DAKİKA YOK", f"Son {BREAKING_SCAN_MAX_AGE_MINUTES} dakikada kritik spor haberi yok")
    _report_unshared_urgent(reasons)
    return False


def _report_unshared_urgent(reasons: list) -> None:
    """Tarayıcının başlattığı tur paylaşamadıysa nedeni Telegram'a yazılır (sessiz gecikme olmasın)."""
    try:
        title = json.loads(os.environ.get("ACIL_HABER") or "{}").get("titles", [""])[0]
    except (ValueError, IndexError, AttributeError):
        return
    if title:
        why = "; ".join(reasons) or "haber botun adayları arasında yok (saat, tazelik ya da başlık filtresi)"
        send_ops_notification("Acil haber paylaşılamadı", f"{title}\nNeden: {why}", level="warn")


def run_clarity_demo(data: dict) -> None:
    """Yalnız deneme modu: paylaşılmış ve akıştaki gerçek başlıkları "kim ve ne" ölçütünden geçirir (isimsiz.py)."""
    seen, items = set(), []
    pool = [{"title": x.get("title") or x.get("t", ""), "summary": x.get("sum") or x.get("s", ""), "link": x.get("link", "")}
            for x in list(reversed(data.get("today_items", [])))[:25] + list(reversed(data.get("weekly_pool", [])))[:25]]
    live = sorted(fetch_candidate_news(set()), key=lambda c: -float(c.get("pub_ts") or 0))
    for art in pool + [dict(c) for c in live]:
        key = re.sub(r"\W+", "", str(art.get("title", "")).lower())[:60]
        if key and key not in seen:
            seen.add(key)
            items.append(art)
    report = isimsiz.measure(items[:CLARITY_DEMO_MAX], generate_content)
    print(report)
    out = Path("dryrun_out")
    out.mkdir(exist_ok=True)
    (out / "anlasilirlik.txt").write_text(report, encoding="utf-8")


CLARITY_DEMO_MAX = 16


def main():
    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        print("IG_USER_ID veya IG_ACCESS_TOKEN eksik.")
        sys.exit(1)

    now_tr = datetime.now(TR_TZ)
    date_str = now_tr.strftime("%d.%m.%Y • %H:%M TSİ")
    if FORCE_MODE in ("reel", "post", "story", "breaking", "original"):
        mode = FORCE_MODE
    elif now_tr.hour in (8, 10, 12, 16, 21, 0):
        mode = "story"
    elif now_tr.hour in (1, 9, 13, 15, 17, 20, 23):
        mode = "post"
    else:
        mode = "reel"

    data = load_posted()
    account_guard.bind(data, POSTED_FILE)
    son_denetim.bind(data, save_posted)
    acil.bind(data)
    if FORCE_MODE == "oyun":  # yalnız deneme modu
        if not DRY_RUN:
            print("::error::oyun modu yalnız deneme modunda (dry_run) çalışır.")
        elif not (try_trial_game_reel if oyun_reels.trial_active(now_tr) else try_game_reel)(now_tr, data, demo=True):
            print("::warning::Deneme: oyun Reels'i üretilemedi.")
        return
    if FORCE_MODE == "quiz":  # yalnız deneme modu
        if not DRY_RUN:
            print("::error::quiz modu yalnız deneme modunda (dry_run) çalışır.")
        elif not try_quiz_reel(now_tr, data, demo=True):
            print("::warning::Deneme: quiz Reels'i üretilemedi.")
        return
    if FORCE_MODE == "gol_maket":  # yalnız deneme modu: son 8 günün maçlarından bir gol videosu
        if not DRY_RUN:  # canlıda yalnız kullanıcının istediği kupa maçı elle paylaşılabilir
            if not try_goal_model_cup(now_tr, data):
                print("::warning::Maket gol: istenen kupa maçından video çıkmadı.")
        elif os.getenv("GOAL_VIDEO_URL", "").startswith("oku:"):  # yalnız videodan okuma denemesi (çizim yok)
            gol_maket.gol_maket_video.read_only(os.environ["GOAL_VIDEO_URL"])
        elif not try_goal_model_reel(now_tr, data, demo=True):
            print("::warning::Deneme: maket gol Reels'i üretilemedi.")
        return
    if FORCE_MODE == "anlasilirlik":  # yalnız deneme modu
        if DRY_RUN:
            run_clarity_demo(data)
        else:
            print("::error::anlasilirlik modu yalnız deneme modunda (dry_run) çalışır.")
        return
    if FORCE_MODE == "seri":  # yalnız deneme modu: günün seri bölümünü saatten bağımsız üretir
        if not DRY_RUN:
            print("::error::seri modu yalnız deneme modunda (dry_run) çalışır; canlıda seri akşam Reels turunda kendiliğinden çıkar.")
        elif not try_daily_series_reel(now_tr, data, demo=True):
            print("::warning::Deneme: seri bölümü üretilemedi.")
        return
    if FORCE_MODE in ("ilk11", "iddia_karnesi"):  # yalnız deneme modu
        if not DRY_RUN:
            print(f"::error::{FORCE_MODE} modu yalnız deneme modunda (dry_run) çalışır.")
            return
        if FORCE_MODE == "iddia_karnesi":
            fetch_candidate_news(set())
        if not (try_lineup_reel if FORCE_MODE == "ilk11" else try_claim_report_reel)(now_tr, data, demo=True):
            print(f"::warning::Deneme: {FORCE_MODE} videosu üretilemedi.")
        return
    if FORCE_MODE in ("yil_ozeti", "yarin"):  # yalnız deneme modu
        if not DRY_RUN:
            print(f"::error::{FORCE_MODE} modu yalnız deneme modunda (dry_run) çalışır.")
        elif not (try_year_summary_reel if FORCE_MODE == "yil_ozeti" else try_tomorrow_reel)(now_tr, data, demo=True):
            print(f"::warning::Deneme: {FORCE_MODE} videosu üretilemedi.")
        return
    if FORCE_MODE == "transfer_panosu":  # yalnız deneme modu
        if not DRY_RUN:
            print("::error::transfer_panosu modu yalnız deneme modunda (dry_run) çalışır.")
        elif not try_transfer_board_reel(now_tr, data, demo=True):
            print("::warning::Deneme: transfer panosu üretilemedi (resmi hareket yok olabilir).")
        return
    if FORCE_MODE == "kulup_duyuru":  # yalnız deneme modu
        if not DRY_RUN:
            print("::error::kulup_duyuru modu yalnız deneme modunda (dry_run) çalışır.")
        elif not try_club_announcement("post", now_tr, data, demo=True):
            print("::warning::Deneme: kulüp duyurusu paylaşılabilir bulunamadı.")
        return
    if FORCE_MODE == "yollar_ayrildi":
        run_departure_demo(now_tr, data)
        return
    if FORCE_MODE == "logolar":
        run_logo_demo(now_tr, date_str)
        return
    if FORCE_MODE == "mac_gunu_karti":
        run_matchday_card_demo(now_tr)
        return
    if FORCE_MODE == "fikstur":
        run_fixture_demo(now_tr, data)
        return
    if FORCE_MODE == "gecenin_sonuclari":
        run_football_results_demo(now_tr, data)
        return
    if FORCE_MODE == "mac_sonu_cizim":
        run_match_drawing_demo(now_tr, date_str, data)
        return
    try:
        account_guard.note_token(IG_ACCESS_TOKEN, unknown_means_changed=True)
    except Exception as e:
        print(f"Token parmak izi kontrolü atlandı: {e}")
    # Tur sonunda (sys.exit dahil) Meta API çağrı sayısını logla ve posted.json > meta_api_calls'a işle
    atexit.register(lambda: account_guard.log_api_summary(persist=not DRY_RUN))
    _report_before = data.get("daily_report_sent")
    maybe_send_daily_report(data, now_tr)
    if data.get("daily_report_sent") != _report_before:
        save_posted(data)

    # Haftalık etkileşim raporu (Pazartesi, en çok 3 Graph çağrısı) ve yayın kanalı hazır metni (gün sonu, Gemini yok)
    if insights_weekly.maybe_run_weekly(data, now_tr, requests, IG_USER_ID, IG_ACCESS_TOKEN, GRAPH_BASE, send_ops_notification, DRY_RUN) \
            | insights_weekly.maybe_send_channel_summary(data, now_tr, send_ops_notification, strip_ui_junk, sports=True, dry_run=DRY_RUN):
        save_posted(data)

    # Instagram token süresi: günde bir kez kontrol, <=7 gün kaldıysa Telegram/Discord bildirimi.
    try:
        _tok_day = now_tr.strftime("%Y-%m-%d")
        if data.get("token_check_date") != _tok_day and not account_guard.nonessential_api_allowed():
            print("Token kontrolü ertelendi: Meta API kısıtlı (soğuma/limit/yüksek kota).")
        elif data.get("token_check_date") != _tok_day:
            _rem, _tmsg = check_token_expiry_warning(IG_ACCESS_TOKEN, requests_mod=requests)
            print(_tmsg)
            data["token_check_date"] = _tok_day
            if _rem is not None and 0 <= _rem <= 7:
                send_ops_notification(
                    "Instagram token bitiyor",
                    f"Kalan süre: {_rem} gün. IG_ACCESS_TOKEN secret'ını yenile, aksi halde paylaşımlar durur.",
                    level="warn",
                )
            save_posted(data)
    except Exception as _te:
        print(f"Token kontrolü atlandı: {_te}")

    # Hesap koruma (soğuma, gece sessiz saatleri, Meta kotası, yığılma). Slot kilidinden önce: yığılma yüzünden
    # atlanan slotu, aynı slotun geç gelen kopyası (cron-job.org / GitHub) daha sonra doldurabilir.
    guard_ok, guard_wait = account_guard_gate(mode, now_tr)
    if not guard_ok:
        return

    if FORCE_MODE in ("puan_durumu", "gol_kralligi"):  # elle: haftalık serinin sıradaki bölümü
        if not try_ranking_series_reel(now_tr, data, "puan" if FORCE_MODE == "puan_durumu" else "gol"):
            print("::warning::Haftalık sıralama Reels'i paylaşılmadı.")
        return
    if FORCE_MODE == "en_degerli":  # yalnız elle; canlıda da çalışır
        if not run_value_ranking(now_tr, data):
            print("::warning::En değerli takımlar Reels'i paylaşılmadı.")
        return

    # Özgün kart en fazla 3 günde bir; sırası değilse slot boş kalmasın, normal gönderi turu olsun
    if mode == "original" and not SKIP_JITTER and not original_content.card_due(data, now_tr):
        print("Özgün kart son günlerde çıktı; bu tur normal gönderi olarak sürüyor.")
        mode = "post"

    # Zamanlı tur kilidi: aynı slot hem cron-job.org hem GitHub cron'u ile tetiklenirse ikinci tur hiçbir şey yapmaz
    if not claim_run_slot(data, mode):
        write_step_summary("ATLANDI", f"{RUN_SLOT} slotu zaten çalıştı")
        return

    if mode == "original":
        run_original_mode(data, now_tr, guard_wait)
        return

    # Günlük gönderi sınırı dolsa da "Gecenin Sonuçları" çıkar (19.12.2026'da sınır yüzünden atlanmıştı); başka gönderi çıkmaz
    limit_ok = SKIP_JITTER or check_safety_limits(data, mode, now_tr)
    results_only = not limit_ok and mode == "post" and football_results_due(data, now_tr)
    if not limit_ok and not results_only:
        write_step_summary("ATLANDI", f"{mode.upper()} günlük limiti doldu")
        return

    if guard_wait and mode == "breaking":
        print(f"Hesap koruma: son dakika yayını {guard_wait} sn erteleniyor...")
        time.sleep(guard_wait)

    if not SKIP_JITTER and mode != "breaking":
        delay = max(random.randint(45, 150), guard_wait)
        print(f"Doğal zamanlama gecikmesi: {delay} saniye bekleniyor...")
        time.sleep(delay)

    today_key = now_tr.strftime("%Y-%m-%d")
    data["daily_counts"].setdefault(today_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})

    if results_only:
        try_football_results(mode, now_tr, data)
        return

    # Maç önü "Kim kazanır?" Story'si: normal Story'nin yerine geçer, sayı artmaz (match_preview.py)
    if mode == "story" and data["daily_counts"][today_key].get("stories", 0) < MAX_DAILY_STORIES:
        if son_denetim.run_special(match_preview.try_publish, now_tr, data, date_str, STORY_IMAGE, big_clubs=TURKISH_BIG_CLUBS,
                                     upload=upload_to_imgbb, publish=publish_story,
                                     standings_fn=fetch_superlig_standings, color_fn=get_club_poster_color,
                                     logo_fn=takim_logo.get):
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("MAÇ ÖNÜ STORY", "Kim kazanır?", "Maç önü Story yayınlandı")
            return

    # Kaçan ya da gece bitmeyen "Gecenin Sonuçları" Story turunda önce gelir (sonuç eskimeden çıksın)
    if mode == "story" and son_denetim.run_special(try_football_results, mode, now_tr, data):
        return

    # Özel spor kartları (Tarihte Bugün, Hafta Sonu Rehberi, Maç Günü, Puan Durumu, NBA)
    if mode in ("post", "story"):
        if son_denetim.run_special(try_special_post_or_story, mode, now_tr, data, date_str):
            return
    if mode in ("breaking", "post", "story"):
        if son_denetim.run_special(try_instant_big_club_score_card, now_tr, data, date_str):
            return
        if mode in ("post", "breaking") and son_denetim.run_special(try_football_results, mode, now_tr, data):
            return
        if son_denetim.run_special(try_big_club_matchday_card, now_tr, data, date_str):
            return
        if mode in ("post", "breaking") and son_denetim.run_special(try_club_announcement, mode, now_tr, data):
            return
    elif mode == "reel":
        if son_denetim.run_special(try_night_results_reel_turn, now_tr, data):
            return
        # Gecenin son Reels turunda seri önce gelir (biten maçın skoru zaten ilk maddesi); skor kartı sonraki turda çıkar
        if (now_tr.hour == 23 or now_tr.hour <= 2) and try_daily_series_reel(now_tr, data):
            return
        # Deneme haftası: akşamın son Reels turunda (20:39) oyun videosu hâlâ çıkmadıysa skor kartından önce gelir
        # (skor kartı 21:27 Story turunda da denenir)
        if now_tr.hour >= 20 and son_denetim.run_special(try_trial_game_reel, now_tr, data):
            return
        # Akşam en sık Reels turları var: dört büyüklerden birinin maçı yeni bittiyse sonucu bekletme
        if son_denetim.run_special(try_instant_big_club_score_card, now_tr, data, date_str):
            return
        # Günün Süper Lig fikstürü, kendi animasyonlu Reels'i (09-14 TSİ, günde bir; diğer ligler carousel'de)
        if son_denetim.run_special(try_superlig_fixture_reel, now_tr, data):
            return
        # Telifsiz veri animasyonu / liste Reels'i (maç akışı, puan durumu, günün listesi)
        if son_denetim.run_special(try_video_special_reel, now_tr, data, date_str):
            return

    candidates = fetch_candidate_news(set(data["urls"]))
    if not candidates:
        print("Paylaşılacak yeni ve doğrulanmış spor haberi bulunamadı.")
        write_step_summary("BOŞ", "Yeni spor haberi bulunamadı")
        return

    if mode == "breaking":
        _run_breaking(candidates, data, now_tr, date_str)
        return

    # Haber turu: son denetim engellerse önce hatalı cümle çıkarılıp aynı haber, olmazsa sıradaki haber denenir (tur boşa gitmesin)
    forced, started = None, time.time()
    for _attempt in range(1, 4):
        son_denetim.begin()
        _publish_news_turn(mode, candidates, data, now_tr, today_key, date_str, forced=forced)
        if not son_denetim.turn_lost() or time.time() - started - acil.waited_sec() > NEWS_RETRY_MAX_SEC:
            return
        _art = son_denetim.current_article
        forced = _art if _attempt == 1 and son_denetim.repair_article(_art, "FUTBOL" if _art and _art.get("category") in _FOOTBALL_CATEGORIES else "") else None
        candidates = [c for c in candidates if c.get("link") not in set(data["urls"])]
        if not forced and not candidates:
            return
        print("Son denetim sonrası yeniden deneme: " + ("aynı haber, hatası düzeltildi" if forced else "sıradaki haber"))


_FOOTBALL_CATEGORIES = ("SÜPER LİG", "TÜRKİYE KUPASI", "1. LİG", "AVRUPA", "MİLLİ TAKIM", "TRANSFER", "RESMİ TRANSFER")
NEWS_RETRY_MAX_SEC = 5 * 60  # yeniden deneme bu süreden sonra başlamaz (workflow zaman sınırı)


def _publish_news_turn(mode, candidates, data, now_tr, today_key, date_str, forced: dict | None = None) -> None:
    """Haber turunun Post/Story/Reels yayını. forced: son denetim sonrası düzeltilmiş aynı haber (yeniden seçilmez)."""
    article, pool = forced, candidates
    for pool in [] if forced else deneme_haftasi.order(mode, candidates, now_tr):
        article = pick_verified_article(pool, data.get("last_source", ""), data.get("last_category", ""), data.get("today_items", []), data.get("recent_topics", []))
        if article:
            break
    if not article:
        print("Doğrulamadan geçen uygun spor haberi bulunamadı.")
        write_step_summary("BOŞ", "Doğrulamadan geçen spor haberi bulunamadı")
        return
    if forced:
        article["_ayrilik"] = {}  # son denetim özel kartı ya da metni engelledi: ikinci deneme normal kartla
    for _n in desk_review(article):
        print(f"[KATEGORİ MASASI] {_n}")
        write_step_summary("KATEGORİ MASASI", article.get("title", "")[:60], _n)
    if not forced:
        tried: set = set()
        article = _pick_prepared(pool, data, now_tr, tried=tried, first=article)
        if not article and pool is not candidates:
            article = _pick_prepared(candidates, data, now_tr, tried=tried)
    if not article:
        print("Metin hazırlığından geçen uygun spor haberi bulunamadı.")
        write_step_summary("BOŞ", "Kapalı/eksik başlık nedeniyle haber atlandı")
        return

    # Deneme haftası: video sırası dolduysa ya da konu zayıfsa bu Reels/Post turu Story olur
    route = deneme_haftasi.decide(mode, article, data, now_tr, data["daily_counts"][today_key].get("stories", 0))
    if route != "video":
        print(f"[DENEME HAFTASI] {mode} turu {'Story oldu' if route == 'story' else 'boş geçildi'} "
              f"(bugün {deneme_haftasi.videos_today(data, now_tr)} video): {article['title'][:80]}")
        if route == "skip":
            write_step_summary("ATLANDI", "Deneme haftası: video ve Story sırası dolu", article["title"])
            return
        mode = "story"

    if mode == "story":
        summary_done = set(data.get("daily_summary_posted_dates", []))
        # Yayın günü 04:00 TSİ'de başlar (try_special_post_or_story ile aynı kural): 23:xx ve 00:xx turları aynı
        # güne aittir. Takvim günü anahtarı kullanılınca özet iki kez (23:15 ve 00:14) paylaşılıyordu.
        summary_day_key = (now_tr - timedelta(hours=4)).strftime("%Y-%m-%d")
        if route == "video" and now_tr.hour in (0, 23) and data["today_items"] and summary_day_key not in summary_done:
            build_story_image(data["today_items"], article, date_str)
            summary_title = "GÜNÜN SPOR ÖZETİ"
            is_summary = True
        else:
            is_summary = False
            art_bg = ARTICLE_BG_IMG if fetch_article_image_with_backup(article, ARTICLE_BG_IMG, candidates) else None
            if not departure_story(article, candidates, data):
                build_single_story_image(article, date_str, bg_image=art_bg)
            summary_title = article["title"]
            # Kurul reddetse de link işaretlenir (her turda takılmasın); "paylaşıldı" kaydı yalnız yayında tutulur
            data["urls"].append(article["link"])
        img_url = upload_to_imgbb(STORY_IMAGE)
        son_denetim.current_article = article
        if is_summary:  # özet kartı tek habere değil günün başlıklarına göre denetlenir
            son_denetim.current_article = {"title": "Günün özeti", "summary": " | ".join(str(i.get("title", "")) for i in data["today_items"][-10:])}
        story_ok = publish_story(img_url)
        if not story_ok and son_denetim.turn_skipped():  # denetlenemedi: haber sonraki turda yeniden denenir
            data["urls"] = [u for u in data["urls"] if u != article["link"]]
        if story_ok:
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            if is_summary:
                data["daily_summary_posted_dates"] = (data.get("daily_summary_posted_dates", []) + [summary_day_key])[-14:]
            else:
                record_recent_topic(data, article.get("title_orig") or article["title"])
                data["today_items"].append({
                    "category": article["category"],
                    "source": article["source"],
                    "title": article["title"],
                    **({"title_orig": article["title_orig"]} if article.get("title_orig") else {}),
                    "sum": str(article.get("summary", ""))[:240],
                    "link": article.get("link", ""),
                    **({"img": article["image_url"]} if article.get("image_url") else {}),
                })
                data["last_source"] = article["source"]
                data["last_category"] = article["category"]
        save_posted(data)
        write_step_summary("STORY", summary_title, f"{article['category']} • {article['source']}")
        return

    if mode == "post":
        chosen_post = article
        caption = ""
        ok_ed = False
        ed_reason = ""
        tried_links = set()
        for _ in range(5):
            if not chosen_post:
                break
            tried_links.add(chosen_post.get("link"))
            caption = build_caption(chosen_post)
            ok_ed, caption, ed_reason = editorial_review_before_publish(chosen_post, caption, is_breaking=False, content_kind="news")
            if ok_ed:
                article = chosen_post
                break
            print(f"Editör yönlendirmesi [POST] reddetti ({ed_reason}), sıradaki haber deneniyor: {chosen_post.get('title','')[:60]}")
            next_pool = [c for c in deneme_haftasi.video_pool(candidates, now_tr) if c.get("link") not in tried_links]
            chosen_post = _pick_prepared(next_pool, data, now_tr, tried=tried_links) if next_pool else None
        if not ok_ed:
            write_step_summary("EDİTÖR REDDİ", "Uygun haber bulunamadı", ed_reason)
            return
        art_bg = ARTICLE_BG_IMG if fetch_article_image_with_backup(article, ARTICLE_BG_IMG, candidates) else None
        build_feed_post_image(article["category"], article["title"], article["summary"], article["source"], date_str, bg_image=art_bg, standing=article.get("standing_line", ""))
        departure_card(article, candidates, data, POST_IMAGE)  # ayrılık haberiyse özel kart, değilse normal kart kalır
        img_url = upload_to_imgbb(POST_IMAGE)
        print(f"Kontrol editörü onayı [POST]: {ed_reason}")
        son_denetim.current_article = article
        post_ok = publish_feed_post(img_url, caption)
        if not post_ok and son_denetim.turn_skipped():
            return  # akış duraklatılmış ve Reels üretilemedi: haber işaretlenmez, sonra denenir
        data["urls"].append(article["link"])
        if not post_ok:
            print("Post yayınlanamadı (kurul reddi); link işaretlendi, sayaç artırılmadı.")
            save_posted(data)
            return
        record_recent_topic(data, article.get("title_orig") or article["title"])
        data["today_items"].append({
            "category": article["category"],
            "source": article["source"],
            "title": article["title"],
            **({"title_orig": article["title_orig"]} if article.get("title_orig") else {}),
            "sum": str(article.get("summary", ""))[:240],
            "link": article.get("link", ""),
            **({"img": article["image_url"]} if article.get("image_url") else {}),
        })
        data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
        data["last_post_iso"] = now_tr.isoformat()
        data["last_source"] = article["source"]
        data["last_category"] = article["category"]
        save_posted(data)
        write_step_summary("POST", article["title"], f"{article['category']} • {article['source']}")
        return

    if not GITHUB_REPOSITORY:
        print("GITHUB_REPOSITORY tanımlı değil.")
        sys.exit(1)

    chosen_reel = article
    caption = ""
    ok_ed = False
    ed_reason = ""
    tried_reel_links = set()
    for _ in range(5):
        if not chosen_reel:
            break
        tried_reel_links.add(chosen_reel.get("link"))
        caption = build_caption(chosen_reel, reel=True)
        ok_ed, caption, ed_reason = editorial_review_before_publish(chosen_reel, caption, is_breaking=False, content_kind="news")
        if ok_ed:
            article = chosen_reel
            break
        print(f"Editör yönlendirmesi [REEL] reddetti ({ed_reason}), sıradaki haber deneniyor: {chosen_reel.get('title','')[:60]}")
        next_pool = [c for c in deneme_haftasi.video_pool(candidates, now_tr) if c.get("link") not in tried_reel_links]
        chosen_reel = _pick_prepared(next_pool, data, now_tr, tried=tried_reel_links) if next_pool else None
    if not ok_ed:
        write_step_summary("EDİTÖR REDDİ", "Uygun haber bulunamadı", ed_reason)
        return

    for img_try in range(3):
        try:
            ARTICLE_BG_IMG.unlink(missing_ok=True)  # kapağa yalnız bu haberin fotoğrafı girsin
            departure = departure_reel(article, data, candidates)
            stock_video = None if departure else build_reel_with_stock_video(article, date_str, candidates, data)
            break
        except ReelImageError as _rie:
            # Görselsiz (üstü boş) Reels yayınlanmaz: haber işaretlenir (her turda takılmasın), sayaç artmaz
            print(f"::warning::Reels atlandı, görselsiz paylaşılmayacak: {_rie} | {article['title'][:70]}")
            data["urls"].append(article["link"])
            save_posted(data)
            write_step_summary("ATLANDI", "Görselsiz Reels engellendi", article["title"])
            # Turu boşa harcama: sıradaki haber
            tried_reel_links.add(article.get("link"))
            next_pool = [c for c in deneme_haftasi.video_pool(candidates, now_tr) if c.get("link") not in tried_reel_links]
            article = _pick_prepared(next_pool, data, now_tr, tried=tried_reel_links) if next_pool and img_try < 2 else None
            if not article:
                return
            tried_reel_links.add(article.get("link"))
            caption = build_caption(article, reel=True)
            ok_ed, caption, ed_reason = editorial_review_before_publish(article, caption, is_breaking=False, content_kind="news")
            if not ok_ed:
                write_step_summary("EDİTÖR REDDİ", "Uygun haber bulunamadı", ed_reason)
                return
    if departure:
        global _reel_has_publisher_video
        _reel_has_publisher_video = False
        if departure["music"]:
            caption = video_reels.append_credit(caption, video_reels.credit_line([departure["music"]]))
    elif stock_video:
        caption = video_reels.append_credit(caption, stock_video["credit"])
    elif video_reels.pending_credit():
        caption = video_reels.append_credit(caption, video_reels.pending_credit())
    video_url = push_reel_to_github()

    print(f"Kontrol editörü onayı [REEL]: {ed_reason}")

    son_denetim.current_article = article
    # Ayrılık kartı kendi tasarımıdır: ona ayrıca kapak basılmaz
    cover = None if departure else {"title": article["title"], "chip": article["category"],
                                    "photo": None if stock_video else ARTICLE_BG_IMG,
                                    "logos": takim_logo.news_logos(article["title"], str(article.get("summary", "")))}
    reel_ok = publish_reel(video_url, caption, cover=cover, trial=True)
    if not reel_ok and son_denetim.turn_skipped():
        return  # denetlenemedi ya da akış duraklatılmış: haber işaretlenmez, sonra denenir
    if not reel_ok:
        # Kurul reddi: link işaretlenir (her turda takılmasın) ama sayaç artmaz
        data["urls"].append(article["link"])
        print("Reels yayınlanamadı (kurul reddi); link işaretlendi, sayaç artırılmadı.")
        save_posted(data)
        return

    if departure and departure["music"]:
        video_reels.record_licenses(data, [departure["music"]], article["title"])
    if stock_video:
        video_reels.record_licenses(data, stock_video["records"], article["title"])
    data["urls"].append(article["link"])
    record_recent_topic(data, article.get("title_orig") or article["title"])
    data["today_items"].append({
        "category": article["category"],
        "source": article["source"],
        "title": article["title"],
        **({"title_orig": article["title_orig"]} if article.get("title_orig") else {}),
        "sum": str(article.get("summary", ""))[:240],
        "link": article.get("link", ""),
        **({"img": article["image_url"]} if article.get("image_url") else {}),
    })
    data["daily_counts"][today_key]["reels"] = data["daily_counts"][today_key].get("reels", 0) + 1
    data["last_post_iso"] = now_tr.isoformat()
    data["last_source"] = article["source"]
    data["last_category"] = article["category"]
    save_posted(data)
    write_step_summary("REEL", article["title"], f"{article['category']} • {article['source']}")



# ==========================================================
# HD GÖRSEL DENETİMİ & OTOMATİK KALİTE ARTIRICI (MIN HD)
# ==========================================================
def measure_image_sharpness(img_path: Path) -> float:
    """Görselin kenar netliğini (0-100+) ölçer; bulanık/çamur görselleri ayırır."""
    try:
        from PIL import ImageFilter, ImageStat
        with Image.open(img_path) as im:
            gray = im.convert("L").resize((640, 360), Image.Resampling.BILINEAR)
            edges = gray.filter(ImageFilter.FIND_EDGES)
            return float(ImageStat.Stat(edges).stddev[0])
    except Exception:
        return 0.0


_HD_PROCESSED: dict = {}


def enhance_image_to_hd(img_path: Path, min_w: int = 1280, min_h: int = 720) -> tuple[bool, str]:
    """Görsel 1280x720 HD altındaysa Lanczos büyütme + ölçülü UnsharpMask netleştirme uygular; zaten HD ise
    yalnızca denetler, dokunmaz. Çok düşük çözünürlüklü (< 800x450) veya aşırı bulanık görselleri reddeder.
    Aynı dosya bir turda birkaç kez denetlenir (indirme, kurul, Reels): her seferinde yeniden keskinleştirip
    JPEG'i tekrar kaydetmek fotoğrafı "kırçıllı" ve haleli yapıyordu; işlenmiş dosya ikinci kez işlenmez."""
    try:
        from PIL import ImageFilter, ImageEnhance, ImageOps, ImageStat
        if not img_path or not img_path.exists():
            return False, "Görsel dosyası yok"
        _key = str(Path(img_path).resolve())
        _st = Path(img_path).stat()
        _prev = _HD_PROCESSED.get(_key)
        if _prev and _prev[0] == (_st.st_mtime_ns, _st.st_size):
            return _prev[1]
        with Image.open(img_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
            w, h = im.size
            if w < 800 or h < 450:
                return False, f"Çözünürlük çok düşük ({w}x{h} < 800x450)"
            ratio = w / max(h, 1)
            if ratio < 0.50 or ratio > 2.60:
                return False, f"Oran uygunsuz ({ratio:.2f})"
            lum_std = ImageStat.Stat(im.convert("L")).stddev[0]
            if lum_std < 16.0:
                return False, f"Düz/boş görsel (std={lum_std:.1f})"

            upgraded = False
            if w < min_w or h < min_h:
                scale = max(min_w / max(w, 1), min_h / max(h, 1))
                nw, nh = int(round(w * scale)), int(round(h * scale))
                im = im.resize((nw, nh), Image.Resampling.LANCZOS)
                upgraded = True
            else:
                nw, nh = w, h

            if upgraded:
                # Yalnızca büyütülen görsele ölçülü netlik (kaynak JPEG gürültüsünü büyütmemek için eşik yüksek)
                im = im.filter(ImageFilter.UnsharpMask(radius=1.1, percent=70, threshold=4))
                im.save(img_path, format="JPEG", **kalite.JPEG)

        sharp = measure_image_sharpness(img_path)
        if sharp < 8.5:
            return False, f"Aşırı bulanık görsel (netlik={sharp:.1f})"
        status = f"HD İYİLEŞTİRİLDİ ({w}x{h}→{nw}x{nh}, netlik={sharp:.1f})" if upgraded else f"HD ONAY ({nw}x{nh}, netlik={sharp:.1f})"
        _st = Path(img_path).stat()
        _HD_PROCESSED[_key] = ((_st.st_mtime_ns, _st.st_size), (True, status))
        return True, status
    except Exception as exc:
        return False, f"Görsel işleme hatası: {exc}"


# ==========================================================
# 5 EDİTÖR/ASİSTAN + PAYLAŞIM UZMANI (TAM OTONOM EKİP)
# ==========================================================
def assistant_1_research(article: dict, is_breaking: bool, is_sports_bot: bool) -> tuple[bool, list[str], str]:
    """1. Araştırma Asistanı: kaynak teyidi, kategori doğruluğu, son dakika eşiği ve sayfa sınırı."""
    notes = []
    title = str(article.get("title", "")).strip()
    summary = str(article.get("summary", "")).strip()
    full_l = f"{title} {summary}".lower()
    if not is_sports_bot and "SPORTS_EXCLUDE_KEYWORDS" in globals():
        if any(k in full_l for k in SPORTS_EXCLUDE_KEYWORDS):
            return False, notes, "Araştırma RED: Spor haberi @manset.otesi sayfasında yasak"
    if is_breaking and article.get("desk_major_event"):
        notes.append(f"Son dakika Afet Masası onayı: {article['desk_major_event']}")
    elif is_breaking:
        corr = article.get("corroborations", 1)
        trusted = article.get("trusted_corroborations", 0)
        if corr < 2 or trusted < 1:
            return False, notes, f"Araştırma RED: Son dakika yetersiz teyit (çapraz={corr}, güvenilir={trusted})"
        notes.append(f"Son dakika teyit OK ({corr} kaynak, {trusted} güvenilir)")
    else:
        notes.append("Kaynak/kategori sınırı OK")
    return True, notes, "OK"


def assistant_2_language_editor(article: dict, caption: str, rows: list[str] | None, is_sports_bot: bool) -> tuple[bool, dict, list[str], str]:
    """2. Dil & İçerik Editörü: çift HTML çözme, Hürriyet/AA UI temizliği ve Türkçe takım/metin normalizasyonu."""
    fixes = []
    def _clean(txt: str) -> str:
        out = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(txt or ""))).strip()
        if is_sports_bot and "normalize_tr_sports_name" in globals():
            out = normalize_tr_sports_name(out)
        return out

    raw_t, raw_s, raw_c = article.get("title", ""), article.get("summary", ""), caption or ""
    t, s, c = _clean(raw_t), _clean(raw_s), _clean(raw_c)
    if t != raw_t:
        fixes.append("başlık temizlendi/normalize edildi")
    if s != raw_s:
        fixes.append("özet temizlendi")
    if c != raw_c:
        fixes.append("caption temizlendi")

    clean_rows = None
    if rows is not None:
        clean_rows = [_clean(str(r)) for r in rows]
        if clean_rows != list(rows):
            fixes.append("satır metinleri/Türkçe adlar düzeltildi")

    article["title"] = t
    article["summary"] = s
    if len(t) < 18:
        return False, {}, fixes, "Dil Editörü RED: Başlık çok kısa"
    return True, {"title": t, "summary": s, "caption": c, "rows": clean_rows}, fixes, "OK"


def assistant_3_visual_hd(image_path: Path | None) -> tuple[bool, list[str], str]:
    """3. Görsel & HD Kalite Asistanı: min HD çözünürlük, bulanıklık filtresi ve otomatik kalite artırma."""
    if image_path is None:
        return True, ["Grafik/metin kartı (fotoğraf gerekmiyor)"], "OK"
    ok, detail = enhance_image_to_hd(image_path, min_w=1280, min_h=720)
    if not ok:
        return False, [detail], f"Görsel HD RED: {detail}"
    return True, [detail], "OK"


def assistant_4_layout_and_order(
    caption: str,
    rows: list[str] | None,
    footer_note: str,
    is_house_card: bool,
    is_sports_bot: bool,
) -> tuple[bool, dict, list[str], str]:
    """4. Tasarım & Sıralama Editörü: Cmt→Paz kronolojik sıra, yayıncı kanalı ve özgün kart kaynak temizliği."""
    fixes = []
    c = caption or ""
    f = (footer_note or "").strip()
    out_rows = rows

    if is_house_card:
        if any(k in f.lower() for k in ("fikstür:", "espn", "kaynak:", "veri:")):
            f = ""
            fixes.append("özgün kart altındaki kaynak/ESPN satırı silindi")
        lines = [ln for ln in c.splitlines() if not ln.strip().lower().startswith(("kaynak:", "fikstür:"))]
        if len(lines) != len(c.splitlines()):
            c = "\n".join(lines).strip()
            fixes.append("özgün kart caption Kaynak satırı temizlendi")

    if is_sports_bot and out_rows is not None and "sort_and_validate_schedule_rows" in globals():
        out_rows, r_fixes = sort_and_validate_schedule_rows(out_rows)
        fixes.extend(r_fixes)

    return True, {"caption": c, "rows": out_rows, "footer_note": f}, fixes, "OK"


def assistant_5_cross_checker(
    title: str,
    summary: str,
    caption: str,
    rows: list[str] | None,
    is_sports_bot: bool,
) -> tuple[bool, list[str], str]:
    """5. Çapraz Kontrol Asistanı: ilk 4 asistanın çıktısında kalan herhangi bir UI, HTML veya imza eksiğini yakalar."""
    issues = []
    blob = " ".join([title, summary, caption, " ".join(rows or [])]).lower()
    bad_art = next((a for a in FORBIDDEN_CARD_ARTIFACTS if a in blob), None)
    if bad_art:
        return False, issues, f"Çapraz Kontrol RED: artık kalıntı ({bad_art})"
    if re.search(r"&(?:#\d+|#x[0-9a-fA-F]+|amp|apos|quot);", blob):
        return False, issues, "Çapraz Kontrol RED: HTML entity kalıntısı"
    handle = "@mansetotesispor" if is_sports_bot else "@manset.otesi"
    if handle not in (caption or "").lower():
        issues.append(f"eksik {handle} imzası işaretlendi")
    return True, issues, "OK"


def publishing_specialist_gate(
    context_label: str,
    article: dict,
    caption: str,
    image_path: Path | None = None,
    rows: list[str] | None = None,
    footer_note: str = "",
    is_breaking: bool = False,
    is_house_card: bool = False,
) -> tuple[bool, dict, str]:
    """PAYLAŞIM UZMANI (Son Onay & Yeniden Düzenleme Kapısı):
    5 asistanı sırayla çalıştırır; hata/eksik bulursa 2 tura kadar otomatik yeniden düzenler, kritik hatayı reddeder."""
    is_sports_bot = ("SPORTS_EXCLUDE_KEYWORDS" not in globals())
    handle = "@mansetotesispor" if is_sports_bot else "@manset.otesi"
    all_notes = []
    cur_cap = caption or ""
    cur_rows = rows
    cur_footer = footer_note

    for attempt in range(1, 3):
        # 1. Araştırma
        ok1, n1, r1 = assistant_1_research(article, is_breaking=is_breaking, is_sports_bot=is_sports_bot)
        if not ok1:
            write_step_summary("PAYLAŞIM UZMANI - RED", context_label, r1)
            return False, {}, r1

        # 2. Dil & İçerik Editörü
        ok2, d2, f2, r2 = assistant_2_language_editor(article, cur_cap, cur_rows, is_sports_bot=is_sports_bot)
        if not ok2:
            write_step_summary("PAYLAŞIM UZMANI - RED", context_label, r2)
            return False, {}, r2
        cur_cap, cur_rows = d2["caption"], d2["rows"]

        # 3. Görsel & HD Kalite Asistanı
        ok3, n3, r3 = assistant_3_visual_hd(image_path)
        if not ok3:
            write_step_summary("PAYLAŞIM UZMANI - RED", context_label, r3)
            return False, {}, r3

        # 4. Tasarım & Sıralama Editörü
        ok4, d4, f4, r4 = assistant_4_layout_and_order(cur_cap, cur_rows, cur_footer, is_house_card=is_house_card, is_sports_bot=is_sports_bot)
        cur_cap, cur_rows, cur_footer = d4["caption"], d4["rows"], d4["footer_note"]

        # 5. Çapraz Kontrol Asistanı
        ok5, i5, r5 = assistant_5_cross_checker(article.get("title", ""), article.get("summary", ""), cur_cap, cur_rows, is_sports_bot=is_sports_bot)
        if not ok5:
            if attempt == 1:
                # 1. turda yakalandıysa yeniden temizleyip 2. tura sok
                cur_cap = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(cur_cap)))
                all_notes.append(f"Yeniden düzenleme turu #2 ({r5})")
                continue
            write_step_summary("PAYLAŞIM UZMANI - RED", context_label, r5)
            return False, {}, r5

        # Paylaşım Uzmanı eksik marka imzasını veya hashtagleri son kez tamamlar
        if handle not in cur_cap.lower():
            cur_cap = cur_cap.rstrip() + f"\n{handle}"
            all_notes.append(f"{handle} imzası eklendi")

        all_notes.extend(n1 + f2 + n3 + f4 + i5)
        summary_note = f"6/6 ONAY (tur={attempt}): " + ", ".join(dict.fromkeys(all_notes))[:180]
        write_step_summary("PAYLAŞIM UZMANI - ONAY", context_label, summary_note)
        return True, {
            "title": article["title"],
            "summary": article["summary"],
            "caption": cur_cap,
            "rows": cur_rows,
            "footer_note": cur_footer,
        }, summary_note

    write_step_summary("PAYLAŞIM UZMANI - RED", context_label, "Yeniden düzenleme sonrası onaylanamadı")
    return False, {}, "PAYLAŞIM UZMANI RED"


if __name__ == "__main__":
    try:
        main()
    finally:
        # Instagram akışı ve posted.json kaydı bittikten sonra: Facebook/YouTube hatası Instagram'ı etkileyemez
        try:
            facebook_reels.flush(POSTED_FILE, IG_USER_ID, send_ops_notification)
            x_paylasim.flush(POSTED_FILE, send_ops_notification)
        finally:
            youtube_mac_sonu.flush(POSTED_FILE, shorts_telegram.send_reel_for_shorts)
