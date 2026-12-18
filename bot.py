import html
import json
import math
import os
import random
import re
import struct
import subprocess
import sys
import textwrap
import time
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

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
REEL_DURATION_SEC = 10.0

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

QUESTION_CLICKBAIT_RE = re.compile(
    r"(\?\s*$|\b(mi|mı|mu|mü)\s+(oldu|oluyor|gelecek|gidecek|oynayacak|açıklandı|belli)\b|ne\s+zaman|hangi\s+kanalda|saat\s+kaçta|kimdir|kaç\s+yaşında)",
    re.IGNORECASE,
)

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

LEGENDS_DATA = [
    {
        "name": "Alex de Souza",
        "era": "2004 – 2012 • Fenerbahçe",
        "title": "Kadıköy'ün Heykeli Dikilen Efsanesi: Alex de Souza",
        "summary": "Fenerbahçe formasıyla 344 resmi maçta 171 gol ve 146 asist üretti. 3 Süper Lig şampiyonluğu ve 2 gol krallığı yaşadı.",
        "stats": ["344 Maç • 171 Gol • 146 Asist", "3 Süper Lig Şampiyonluğu", "2 Kez Süper Lig Gol Kralı (2007, 2011)"],
    },
    {
        "name": "Gheorghe Hagi",
        "era": "1996 – 2001 • Galatasaray",
        "title": "Karpatların Maradonası: Gheorghe Hagi",
        "summary": "Galatasaray ile üst üste 4 Süper Lig şampiyonluğu, UEFA Kupası ve UEFA Süper Kupa zaferleri yaşadı.",
        "stats": ["192 Maç • 72 Gol • 64 Asist", "4 Üst Üste Süper Lig Şampiyonluğu", "UEFA Kupası & Süper Kupa (2000)"],
    },
    {
        "name": "Metin Oktay",
        "era": "1955 – 1969 • Galatasaray",
        "title": "Taçsız Kral: Metin Oktay",
        "summary": "Türk futbol tarihinin en büyük golcülerinden Metin Oktay, 6 kez lig gol kralı olarak kırılması zor bir rekora imza attı.",
        "stats": ["6 Kez Lig Gol Kralı", "1962-63 Sezonunda 38 Gol", "A Milli Takım'da 36 Maçta 19 Gol"],
    },
    {
        "name": "Lefter Küçükandonyadis",
        "era": "1947 – 1964 • Fenerbahçe",
        "title": "Ordinaryüs: Lefter Küçükandonyadis",
        "summary": "Fenerbahçe formasıyla 615 maçta 423 gol atan Lefter, A Milli Takım'ın 50. maçında altın şeref madalyası alan ilk futbolcu oldu.",
        "stats": ["615 Maçta 423 Gol (Fenerbahçe)", "50 Kez A Milli Forma", "3 Türkiye Ligi Şampiyonluğu"],
    },
    {
        "name": "Sergen Yalçın",
        "era": "1991 – 2006 • Beşiktaş & Süper Lig",
        "title": "Türk Futbolunun En Büyük Sol Ayağı: Sergen Yalçın",
        "summary": "Beşiktaş ile hem futbolcu hem teknik direktör olarak Süper Lig şampiyonluğu yaşayan özel isimlerden biri oldu.",
        "stats": ["4 Büyüklerin Tamamında Oynadı", "Futbolcu & Teknik Direktör Şampiyonluğu", "100. Yıl Şampiyonluğunun Mimarı"],
    },
    {
        "name": "Tugay Kerimoğlu",
        "era": "1987 – 2009 • Galatasaray & Premier Lig",
        "title": "Avrupa'nın Saygı Duyduğu Maestro: Tugay Kerimoğlu",
        "summary": "Galatasaray'da UEFA Kupası'nı kazandıktan sonra Blackburn Rovers formasıyla Premier Lig'de 8 sezon efsaneleşti.",
        "stats": ["94 Kez A Milli Takım Forması", "2002 Dünya Kupası 3.'lüğü", "Blackburn Rovers'da Yılın Oyuncusu"],
    },
]

CATEGORY_PIXABAY_QUERIES = {
    "SÜPER LİG": ["soccer stadium", "football match", "soccer ball"],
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
    "RESMİ TRANSFER": ["#transfer", "#resmitransfer", "#süperlig", "#futbol"],
    "TRANSFER": ["#transfer", "#futbol", "#süperlig", "#spor"],
    "AVRUPA": ["#avrupa", "#futbol", "#şampiyonlarligi", "#spor"],
    "MİLLİ TAKIM": ["#millitakım", "#bizimçocuklar", "#futbol", "#spor"],
    "BASKETBOL": ["#basketbol", "#euroleague", "#nba", "#spor"],
    "VOLEYBOL": ["#voleybol", "#fileninsultanları", "#spor", "#türkiye"],
    "FORMULA 1": ["#formula1", "#f1", "#motorspor", "#spor"],
    "FUTBOL": ["#futbol", "#spor", "#süperlig", "#haber"],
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
    "Bu haberi görmesi gereken arkadaşına gönder.",
    "Spor gündemini kaçırmamak için gönderiyi kaydet ve @mansetotesispor'u takip et.",
    "Maç sonuçları ve resmi haberler için kaydetmeyi unutma.",
]

BREAKING_KEYWORDS = [
    "son dakika", "resmi açıklama", "kap bildirimi", "imzayı attı",
    "kadrodan çıkarıldı", "sakatlık", "görevden alındı", "istifa",
    "pfdk", "ceza", "iptal", "ertelendi", "acil",
]

MAJOR_BREAKING_KEYWORDS = [
    "resmi açıklama", "kap bildirimi", "imzayı attı", "şampiyon",
    "görevden alındı", "istifa", "derbi",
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

IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IMGBB_API_KEY = os.environ.get("IMGBB_API_KEY", "").strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "").strip()
FORCE_MODE = os.environ.get("FORCE_MODE", "auto").strip().lower()
SKIP_JITTER = os.environ.get("SKIP_JITTER", "0").strip() == "1"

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
    "AVRUPA": (56, 189, 248),          # UEFA Açık Mavi
    "MİLLİ TAKIM": (225, 29, 46),      # Milli Kırmızı
    "BASKETBOL": (249, 115, 22),       # Parke Turuncu
    "VOLEYBOL": (168, 85, 247),        # Mor
    "FORMULA 1": (239, 68, 68),        # F1 Kırmızı
    "TRANSFER": (245, 158, 11),        # Altın
    "FUTBOL": (16, 185, 129),          # Zümrüt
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


def detect_official_transfer(article: dict) -> bool:
    if not article:
        return False
    if article.get("tier", 2) != 1 and article.get("trusted_corroborations", 0) < 1:
        return False
    text_l = f"{article.get('title', '')} {article.get('summary', '')}".lower()
    official_kws = ("kap bildirimi", "kap'a bildirdi", "resmi açıklama", "imzayı attı", "kadrosuna kattı", "anlaşma sağladı", "sözleşme imzaladı", "resmen açıkladı")
    transfer_kws = ("transfer", "bonservis", "kiralık", "sözleşme", "imza", "kadrosuna")
    return any(k in text_l for k in official_kws) and any(k in text_l for k in transfer_kws)


SPORTS_HISTORY_BY_DATE = {
    (12, 17): [
        ("1997", "Galatasaray, UEFA Kupası yolunda unutulmaz kadrosunu oluşturdu."),
        ("2011", "Süper Lig tarihinde derbilerde oynanan yüksek tempolu maçlar iz bıraktı."),
        ("2022", "Dünya Kupası finalleri öncesinde futbol gündemi zirveye çıktı."),
    ],
    (5, 17): [("2000", "Galatasaray, Arsenal'i penaltılarla yenerek UEFA Kupası'nı kazandı.")],
    (8, 25): [("2000", "Galatasaray, Real Madrid'i yenerek UEFA Süper Kupa'nın sahibi oldu.")],
    (5, 19): [("1919", "Türk sporunun ve gençliğinin simgesi 19 Mayıs tarihi."),],
    (5, 29): [("2009", "İstanbul'da Avrupa kupası finalleri futbol tarihine geçti.")],
}

SPORTS_HISTORY_FALLBACK = [
    ("2000", "UEFA Kupası & Süper Kupa zaferleri Türk futbolunun Avrupa zirvesi oldu."),
    ("2002", "A Milli Takım, Dünya Kupası'nda dünya 3.'sü olarak tarih yazdı."),
    ("2008", "Ay-Yıldızlılar, EURO 2008'de son dakika dönüşleriyle yarı finale yükseldi."),
    ("2017", "Fenerbahçe Basketbol, EuroLeague şampiyonluğunu kazanan ilk Türk takımı oldu."),
    ("2021", "Anadolu Efes, üst üste iki kez EuroLeague şampiyonu olarak tarihe geçti."),
    ("2023", "Filenin Sultanları, Milletler Ligi ve Avrupa Şampiyonluğu'nu kazandı."),
]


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


def classify_sport_category(title: str, summary: str) -> str:
    text = f"{title} {summary}".lower()
    if any(k in text for k in ("kap bildirimi", "resmi açıklama", "imzayı attı", "kadrosuna kattı", "anlaşma sağladı")) and any(
        k in text for k in ("transfer", "bonservis", "kiralık", "sözleşme", "imza")
    ):
        return "RESMİ TRANSFER"
    if any(k in text for k in ("a milli", "milli takım", "montella", "uluslar ligi", "dünya kupası", "ay-yıldızlı", "euro 202")):
        return "MİLLİ TAKIM"
    if any(k in text for k in ("basketbol", "euroleague", "nba", "alperen şengün", "adem bona", "anadolu efes", "fenerbahçe beko")):
        return "BASKETBOL"
    if any(k in text for k in ("voleybol", "filenin sultanları", "sultanlar ligi", "efeler ligi")):
        return "VOLEYBOL"
    if any(k in text for k in ("formula 1", "f1", "verstappen", "hamilton", "leclerc", "grand prix")):
        return "FORMULA 1"
    if any(k in text for k in ("transfer", "bonservis", "kiralık", "sözleşme", "kadro dışı")):
        return "TRANSFER"
    if any(k in text for k in ("şampiyonlar ligi", "avrupa ligi", "konferans ligi", "uefa", "premier lig", "la liga", "serie a", "bundesliga", "real madrid", "barcelona", "arda güler", "kenan yıldız", "hakan çalhanoğlu", "orkun kökçü", "ferdi kadıoğlu")):
        return "AVRUPA"
    if any(k in text for k in ("süper lig", "galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor", "başakşehir", "samsunspor", "göztepe", "eyüpspor", "konyaspor", "antalyaspor", "alanyaspor", "kasımpaşa", "rizespor", "sivasspor", "kayserispor", "gaziantep", "hatayspor", "adana demirspor", "bodrum", "tff", "pfdk", "derbi", "türkiye kupası", "1. lig")):
        return "SÜPER LİG"
    return "FUTBOL"


def build_dynamic_hashtags(category: str, title: str, is_breaking: bool = False) -> str:
    lower_title = title.lower()
    tags = ["#sondakika"] if is_breaking else []
    for kw, tag in TOPIC_HASHTAGS.items():
        if kw in lower_title and tag not in tags:
            tags.append(tag)
        if len(tags) >= 3:
            break
    for base_tag in CATEGORY_HASHTAGS.get(category, ["#spor", "#futbol"]):
        if base_tag not in tags:
            tags.append(base_tag)
    return " ".join(tags[:7])



UI_JUNK_RE = re.compile(
    r"(?:Bunlar da İlginizi Çekebilir|İlginizi Çekebilir|İçerikten Görseller|Bunlar da|İlgili Haberler|Okumak için tıklayın|Abone ol(?:mak)?|Yorum yap(?:mak)?|Fotoğraf:\s*[^.]+|Haberin devamı[^.]+|(?<!\S)[×+\-<>‹›]+(?!\S))",
    re.IGNORECASE,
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
    t = UI_JUNK_RE.sub(" ", text or "")
    t = re.sub(r"[ \t]+", " ", t).strip()
    return t

CAPTION_BOILERPLATE_RE = re.compile(
    r"(?:Abone ol(?:mak)?|İlginizi çekebilir|Okumak için tıklayın|Yorum yap(?:mak)?|Fotoğraf:\s*[^.]+|Haberin devamı[^.]+)\.?",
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
    if len(cleaned) > 2100:
        cleaned = cleaned[:2100].rsplit("\n", 1)[0].strip()
    return cleaned



# ==========================================================
# YAYIN ÖNCESİ KONTROL EDİTÖRÜ & TON SINIFLANDIRMASI
# ==========================================================
SENSITIVE_TONE_KEYWORDS = (
    "saygı duruşu", "vefat", "hayatını kaybetti", "başsağlığı", "taziye",
    "cenaze", "şehit", "ölüm", "öldü", "deprem", "felaket", "yas", "anma",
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
    if any(k in text_l for k in SENSITIVE_TONE_KEYWORDS):
        return "sensitive"
    if any(k in text_l for k in INJURY_PENALTY_KEYWORDS):
        return "injury_penalty"
    if any(k in text_l for k in TRANSFER_TONE_KEYWORDS):
        return "transfer"
    if any(k in text_l for k in MATCH_RACE_KEYWORDS):
        return "match_race"
    return "general"

def build_contextual_cta(article: dict, tone: str) -> str:
    if tone == "sensitive":
        return ""
    if tone == "injury_penalty":
        return "Geçmiş olsun / gelişmeyi nasıl değerlendiriyorsunuz?" if any(k in f"{article.get('title','')} {article.get('summary','')}".lower() for k in ("sakat", "ameliyat")) else "Bu kararı nasıl değerlendiriyorsunuz?"
    if tone == "transfer":
        return "Bu hamleyi nasıl değerlendiriyorsunuz? Yorumlarda paylaşın."
    if tone == "match_race":
        if any(k in article.get("title", "").lower() for k in ("maç sonucu", "yendi", "mağlup", "berabere", "kazandı")):
            return "Sizce maçın öne çıkan ismi kimdi? Yorumlarda paylaşın."
        return "Sizce bu sonuç zirve yarışını nasıl etkiler? Yorumlarda paylaşın."
    if any(k in article.get("title", "").lower() for k in ("dedi", "açıkladı", "konuştu")):
        return "Bu açıklamaya katılıyor musunuz?"
    return ""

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

def should_show_source(content_kind: str = "news", article: dict | None = None) -> bool:
    """Özgün/marka kartlarında (fikstür, skor, efsaneler, tarihte bugün) gereksiz 'Kaynak:' kalabalığını kaldırır;
    üçüncü taraf haber/alıntı içeriklerinde temiz kaynak atfı bırakır."""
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
        auto_tags = build_dynamic_hashtags(article.get("category", "FUTBOL"), article.get("title", ""), is_breaking=is_breaking)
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
    title = article.get("title", "").strip()
    summary = article.get("summary", "").strip()
    if len(title) < 20 or not summary:
        return False, caption, "Başlık veya özet eksik"
    if QUESTION_CLICKBAIT_RE.search(title):
        return False, caption, "Soru/tıklama tuzağı başlık"
    if article.get("tier", 2) == 2 and article.get("corroborations", 1) < 2:
        return False, caption, "2. kademe tek kaynak"
    if is_breaking and (article.get("corroborations", 1) < 2 or article.get("trusted_corroborations", 0) < 1):
        return False, caption, "Son dakika yetersiz teyit"

    cleaned, fixes = editor_assistant_fix_caption(article, caption, is_breaking=is_breaking, content_kind=content_kind)
    fix_note = f", düzeltmeler: {', '.join(fixes)}" if fixes else ""
    if fixes:
        write_step_summary("EDİTÖR DÜZELTMESİ", title[:60], ", ".join(fixes))
    return True, cleaned, f"OK (ton={tone}{fix_note})"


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

def build_caption(article: dict, is_breaking: bool = False) -> str:
    prefix = "SON DAKİKA" if is_breaking else article["category"]
    tone = detect_article_tone(article)
    question = build_contextual_cta(article, tone)
    hashtags = build_dynamic_hashtags(article["category"], article["title"], is_breaking=is_breaking)
    # Hashtagleri en fazla 7 alakalı etiketle sınırla
    tags_list = [t for t in hashtags.split() if t.startswith("#")][:7]
    hashtags_clean = " ".join(tags_list)
    body_summary = fit_clean_summary(article["summary"], max_chars=1100, wrap_width=120, max_lines=20)
    parts = [f"[{prefix}] {article['title']}", body_summary]
    if question:
        parts.append(question)
    if should_show_source("news", article):
        parts.append(f"Kaynak: {article['source']} • @mansetotesispor\n{hashtags_clean}")
    else:
        parts.append(f"@mansetotesispor\n{hashtags_clean}")
    raw = "\n\n".join(parts)
    return sanitize_and_validate_caption(raw)


def load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def deep_unescape_html(raw: str) -> str:
    text = raw or ""
    for _ in range(4):
        new_t = html.unescape(text)
        if new_t == text:
            break
        text = new_t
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
    parts = re.split(r"(?<=[.!?])\s+", protected)
    return [p.replace("__DOT__", ".").strip() for p in parts if p.strip()]


def enrich_summary_from_url(link: str, current_summary: str, min_target: int = 900) -> str:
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
            art_match = re.search(r"<article[^>]*>(.*?)</article>", r.text, flags=re.IGNORECASE | re.DOTALL)
            scan_html = art_match.group(1) if art_match else r.text
            paras = re.findall(r"<p[^>]*>(.*?)</p>", scan_html, flags=re.IGNORECASE | re.DOTALL)
            collected = []
            for raw_p in paras:
                txt = strip_agency_boilerplate(strip_ui_junk(clean_html(raw_p)))
                if len(txt) >= 45 and not any(x in txt.lower() for x in ("abone ol", "çerez", "cookie", "reklam", "gizlilik", "tüm hakları", "ilginizi çekebilir", "içerikten görseller")):
                    collected.append(txt)
                    if len(" ".join(collected)) >= min_target:
                        break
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


def fit_clean_summary(text: str, max_chars: int = 240, wrap_width: int = 42, max_lines: int = 5) -> str:
    """Özeti asla kelime/cümle ortasında '...' ile kesmez; her zaman tam cümle ile bitirir."""
    if not text:
        return ""
    cleaned = re.sub(r"\s+", " ", deep_unescape_html(text)).strip()
    if cleaned.endswith(("...", "…")):
        m = re.match(r"^(.*[.!?])\s+[^.!?]+(?:\.{3}|…)$", cleaned)
        if m:
            cleaned = m.group(1).strip()

    raw_sentences = split_turkish_sentences(cleaned)
    complete_sentences = [
        s for s in raw_sentences
        if len(s) >= 20 and s[-1] in ".!?" and not s.endswith(("...", "…"))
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
    data["urls"] = data["urls"][-500:]
    data["today_items"] = data["today_items"][-20:]
    dates = sorted(data.get("daily_counts", {}).keys())[-14:]
    data["daily_counts"] = {d: data["daily_counts"][d] for d in dates}
    s_days = sorted(data.get("special_days", {}).keys())[-14:]
    data["special_days"] = {d: data["special_days"][d] for d in s_days}
    cutoff_ts = time.time() - 86400
    data["recent_topics"] = [t for t in data.get("recent_topics", []) if t.get("ts", 0) >= cutoff_ts][-60:]
    data["posted_scores"] = data.get("posted_scores", [])[-120:]
    data["posted_matchdays"] = data.get("posted_matchdays", [])[-120:]
    POSTED_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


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
    "AVRUPA": 22,
    "MİLLİ TAKIM": 20,
    "BASKETBOL": 16,
    "TRANSFER": 15,
    "VOLEYBOL": 12,
    "FORMULA 1": 10,
    "FUTBOL": 8,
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

    low_hits = sum(1 for kw in LOW_INTEREST_KEYWORDS if kw in text)
    score -= low_hits * 28

    return score


def fetch_candidate_news(posted_urls: set):
    raw_items = []
    now_ts = time.time()

    for src in RSS_SOURCES:
        try:
            feed = feedparser.parse(src["url"])
            for idx, entry in enumerate(feed.entries[:12]):
                link = (entry.get("link") or "").strip()
                title = clean_html(entry.get("title", ""))
                summary = clean_html(entry.get("summary") or entry.get("description") or "")
                if not link or not title or link in posted_urls:
                    continue
                lower_text = f"{title} {summary}".lower()

                # Spor dışı konuları, niş branşları, takvim duyurularını ve tıklama tuzağını kesin reddet
                if _has_blocklist_hit(lower_text, NON_SPORTS_BLOCKLIST):
                    continue
                if any(kw in lower_text for kw in NICHE_SPORTS_BLOCKLIST):
                    continue
                if any(kw in lower_text for kw in SKIP_KEYWORDS):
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

                pub_ts = 0.0
                parsed_time = entry.get("published_parsed") or entry.get("updated_parsed")
                if parsed_time:
                    try:
                        pub_ts = time.mktime(parsed_time)
                    except Exception:
                        pub_ts = 0.0
                if not pub_ts:
                    continue
                age_hours = (now_ts - pub_ts) / 3600.0
                if age_hours > MAX_ARTICLE_AGE_HOURS or age_hours < -0.5:
                    continue

                category = classify_sport_category(title, summary)
                raw_items.append({
                    "source": src["source"],
                    "tier": src.get("tier", 2),
                    "lang": src.get("lang", "tr"),
                    "category": category,
                    "title": title,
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


def _has_blocklist_hit(text_l: str, words: list) -> bool:
    for kw in words:
        if len(kw) <= 4 and " " not in kw:
            if re.search(r"(?<![a-zçğıöşü])" + re.escape(kw) + r"(?![a-zçğıöşü])", text_l):
                return True
        elif kw in text_l:
            return True
    return False

def verify_sports_relevance(article: dict) -> bool:
    """Paylaşımdan hemen önce haberin tam metniyle spor sayfasına uygunluğunu doğrular."""
    title_l = article["title"].lower()
    full_l = f"{article['title']} {article.get('summary', '')}".lower()
    if _has_blocklist_hit(full_l, NON_SPORTS_BLOCKLIST):
        print(f"Doğrulama reddi [Spor Dışı]: {article['title']}")
        return False
    if any(kw in full_l for kw in NICHE_SPORTS_BLOCKLIST):
        print(f"Doğrulama reddi [Niş Branş]: {article['title']}")
        return False
    if any(kw in full_l for kw in SKIP_KEYWORDS) or QUESTION_CLICKBAIT_RE.search(article["title"]):
        print(f"Doğrulama reddi [Tıklama Tuzağı / Soru Başlık]: {article['title']}")
        return False
    if article.get("tier", 2) == 3 or article.get("lang", "tr") != "tr":
        print(f"Doğrulama reddi [Global Doğrulama Kaynağı]: {article['title']}")
        return False
    if article.get("tier", 2) == 2:
        if article.get("corroborations", 1) < 2:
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
    print(f"Doğrulama reddi [Yetersiz Spor Bağlamı]: {article['title']}")
    return False


def record_recent_topic(data: dict, title: str):
    kws = sorted(extract_keywords(title))
    data.setdefault("recent_topics", []).append({"ts": time.time(), "kw": kws, "title": title})


def pick_verified_article(candidates: list, last_source: str, last_category: str, today_items: list | None = None, recent_topics: list | None = None) -> dict | None:
    cutoff_ts = time.time() - 86400
    posted_kws = [extract_keywords(it.get("title", "")) for it in (today_items or [])]
    for rt in (recent_topics or []):
        if rt.get("ts", 0) >= cutoff_ts and rt.get("kw"):
            posted_kws.append(set(rt["kw"]))
    remaining = [
        c for c in candidates
        if not any(len(c.get("kw", set()) & pk) >= 2 for pk in posted_kws if pk)
    ] or list(candidates)
    while remaining:
        chosen = pick_next_article(remaining, last_source, last_category)
        remaining.remove(chosen)
        chosen["summary"] = enrich_summary_from_url(chosen["link"], chosen["summary"])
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


def pick_breaking_article(candidates: list) -> tuple[dict | None, bool]:
    fresh = [c for c in candidates if c.get("age_minutes", 999) <= BREAKING_MAX_AGE_MINUTES]
    for c in fresh:
        if c.get("tier", 2) not in (1, 2) or c.get("lang", "tr") != "tr":
            continue
        title = c.get("title", "")
        text = f"{title} {c.get('summary', '')}".lower()
        if QUESTION_CLICKBAIT_RE.search(title) or any(kw in text for kw in SKIP_KEYWORDS):
            continue
        has_major_kw = any(kw in text for kw in MAJOR_BREAKING_KEYWORDS)
        has_break_kw = any(kw in text for kw in BREAKING_KEYWORDS)
        corr = c.get("corroborations", 1)
        trusted = c.get("trusted_corroborations", 0)

        # SON DAKİKA İÇİN SIKI KURAL: En az 2 farklı kaynak + en az 1 adet 1./3. kademe teyidi zorunlu
        if corr < 2 or trusted < 1:
            continue

        if has_major_kw or c["score"] >= 130:
            print(f"DOĞRULANMIŞ BÜYÜK SON DAKİKA ({corr} kaynak, {trusted} üst kademe): {title}")
            c["summary"] = enrich_summary_from_url(c.get("link", ""), c.get("summary", ""))
            return c, True

        if has_break_kw or c["score"] >= 100:
            print(f"DOĞRULANMIŞ SON DAKİKA ({corr} kaynak, {trusted} üst kademe): {title}")
            c["summary"] = enrich_summary_from_url(c.get("link", ""), c.get("summary", ""))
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
            if dt_str:
                try:
                    dt_utc = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                    dt_tr = dt_utc.astimezone(TR_TZ)
                    tr_time = dt_tr.strftime("%H:%M")
                    tr_date = dt_tr.strftime("%Y-%m-%d")
                except Exception:
                    pass
            parsed.append({
                "home": home.get("team", {}).get("shortDisplayName") or home.get("team", {}).get("displayName", ""),
                "away": away.get("team", {}).get("shortDisplayName") or away.get("team", {}).get("displayName", ""),
                "home_score": str(home.get("score", "")),
                "away_score": str(away.get("score", "")),
                "state": state,  # pre, in, post
                "tr_time": tr_time,
                "tr_date": tr_date,
                "venue": comp.get("venue", {}).get("fullName", ""),
                "home_logo": home.get("team", {}).get("logo", ""),
                "away_logo": away.get("team", {}).get("logo", ""),
            })
        return parsed
    except Exception as exc:
        print(f"ESPN skor hatası ({league}): {exc}")
        return []


def fetch_euroleague_games(now_tr: datetime) -> list:
    """EuroLeague v2 API üzerinden son maçları ve bugünkü programı çeker."""
    season_year = now_tr.year if now_tr.month >= 9 else now_tr.year - 1
    url = f"https://api-live.euroleague.net/v2/competitions/E/seasons/E{season_year}/games"
    results = []
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            return []
        payload = r.json()
        games = payload.get("data", payload) if isinstance(payload, dict) else payload
        if not isinstance(games, list):
            return []
        for g in games:
            raw_date = g.get("date") or g.get("utcDate") or ""
            tr_date = ""
            tr_time = ""
            if raw_date:
                try:
                    dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00")).astimezone(TR_TZ)
                    tr_date = dt.strftime("%Y-%m-%d")
                    tr_time = dt.strftime("%H:%M")
                except Exception:
                    pass
            home_obj = g.get("local") or g.get("home") or {}
            away_obj = g.get("road") or g.get("away") or {}
            home_club = home_obj.get("club", {}) if isinstance(home_obj, dict) else {}
            away_club = away_obj.get("club", {}) if isinstance(away_obj, dict) else {}
            home_name = (home_club.get("abbreviatedName") or home_club.get("name") or home_obj.get("name") or "")[:18]
            away_name = (away_club.get("abbreviatedName") or away_club.get("name") or away_obj.get("name") or "")[:18]
            h_score = home_obj.get("score") if isinstance(home_obj, dict) else None
            a_score = away_obj.get("score") if isinstance(away_obj, dict) else None
            played = bool(g.get("played")) or (h_score is not None and a_score is not None and (int(h_score) > 0 or int(a_score) > 0))
            if home_name and away_name:
                results.append({
                    "home": home_name,
                    "away": away_name,
                    "home_score": str(h_score) if h_score is not None else "",
                    "away_score": str(a_score) if a_score is not None else "",
                    "played": played,
                    "tr_date": tr_date,
                    "tr_time": tr_time,
                })
    except Exception as exc:
        print(f"EuroLeague API uyarısı: {exc}")
    return results


def fetch_superlig_standings() -> list:
    url = "https://site.api.espn.com/apis/v2/sports/soccer/tur.1/standings"
    try:
        r = requests.get(url, timeout=12)
        if r.status_code != 200:
            return []
        children = r.json().get("children", [])
        if not children:
            return []
        entries = children[0].get("standings", {}).get("entries", [])
        rows = []
        for idx, ent in enumerate(entries[:6], start=1):
            team_name = ent.get("team", {}).get("shortDisplayName") or ent.get("team", {}).get("displayName", "")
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
):
    W, H = (1080, 1920) if is_story else (1080, 1350)
    img = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(img)

    for x in range(0, W, 90):
        draw.line([(x, 0), (x, H)], fill=(24, 34, 54), width=1)
    for y in range(0, H, 90):
        draw.line([(0, y), (W, y)], fill=(24, 34, 54), width=1)

    font_brand = load_font(30, bold=True)
    font_meta = load_font(26, bold=False)
    font_title = load_font(52, bold=True)
    font_sub = load_font(30, bold=True)
    font_row = load_font(32, bold=True)
    font_credit = load_font(26, bold=True)

    top_y = 140 if is_story else 85
    draw.rounded_rectangle([(80, top_y), (400, top_y + 64)], radius=10, fill=accent)
    draw.text((240, top_y + 32), badge, font=font_brand, fill=BG_DARK, anchor="mm")
    draw.text((425, top_y + 18), date_str, font=font_meta, fill=TEXT_MUTED)

    y = top_y + 125
    draw.text((80, y), title, font=font_title, fill=TEXT_WHITE)
    y += 70
    draw.text((80, y), subtitle, font=font_sub, fill=accent)
    y += 70

    card_h = 104 if is_story else 88
    gap = 18 if is_story else 14
    for row_text in rows[:8]:
        draw.rounded_rectangle([(80, y), (W - 80, y + card_h)], radius=14, fill=CARD_DARK)
        draw.rectangle([(80, y + 14), (90, y + card_h - 14)], fill=accent)
        draw.text((116, y + card_h // 2), row_text, font=font_row, fill=TEXT_WHITE, anchor="lm")
        y += card_h + gap

    footer_y = 1700 if is_story else 1210
    draw.line([(80, footer_y), (W - 80, footer_y)], fill=(51, 65, 85), width=2)
    footer_line = f"{footer_note}  •  @mansetotesispor" if (footer_note and "arşivi" not in footer_note.lower() and "veri:" not in footer_note.lower()) else "@mansetotesispor"
    draw.text((80, footer_y + 35), footer_line, font=font_credit, fill=TEXT_WHITE)
    img.save(out_path, format="JPEG", quality=94)


def try_special_post_or_story(mode: str, now_tr: datetime, data: dict, date_str: str) -> bool:
    """Maç Günü, Maç Sonuçları, Puan Durumu veya Efsaneler özel kartını üretip yayınlar. Başarılıysa True döner."""
    today_key = now_tr.strftime("%Y-%m-%d")
    done_specials = data.setdefault("special_days", {}).setdefault(today_key, [])
    yesterday_key = (now_tr - timedelta(days=1)).strftime("%Y-%m-%d")
    today_espn = now_tr.strftime("%Y%m%d")
    yest_espn = (now_tr - timedelta(days=1)).strftime("%Y%m%d")

    # 0A. GECE NBA FİKSTÜRÜ POST + STORY AYNA (01 TSİ, maçlar başlamadan önce)
    if mode == "post" and now_tr.hour == 1 and "nba_fixture_night" not in done_specials:
        nba_games = fetch_espn_scoreboard("basketball", "nba", today_espn)
        upcoming = [ev for ev in nba_games if ev["state"] == "pre"]
        if upcoming:
            upcoming.sort(key=lambda e: (0 if any(b in f"{e['home']} {e['away']}".lower() for b in ("houston", "rockets", "76ers", "philadelphia")) else 1, e["tr_time"]))
            rows = [f"{ev['tr_time']} | {ev['home'][:14]} - {ev['away'][:14]}" for ev in upcoming[:8]]
            build_table_card_image(
                "NBA GECE FİKSTÜRÜ", "BU GECE PARKEDE KİMLER VAR?", "Tüm maç saatleri TSİ",
                rows, "Fikstür: ESPN", date_str, POST_IMAGE, is_story=False
            )
            caption = (
                f"[NBA FİKSTÜR] Bu Geceki NBA Maç Programı ({date_str})\n\n"
                + "\n".join(rows)
                + "\n\nBu gece en çok hangi maçı bekliyorsunuz?\n\n"
                "Kaynak: ESPN\n#NBA #Basketbol #NBATürkiye #AlperenŞengün #ManşetÖtesiSpor"
            )
            p_url = upload_to_imgbb(POST_IMAGE)
            publish_feed_post(p_url, sanitize_and_validate_caption(caption))
            build_table_card_image(
                "NBA GECE FİKSTÜRÜ", "BU GECE PARKEDE KİMLER VAR?", "Yeni post yayında • Saatler TSİ",
                rows, "Fikstür: ESPN", date_str, STORY_IMAGE, is_story=True
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            done_specials.append("nba_fixture_night")
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("POST+STORY - NBA FİKSTÜR", "Gece NBA Fikstürü", f"{len(rows)} maç")
            return True

    # 0B. SABAH NBA SONUÇLARI POST/STORY AYNA (09 TSİ, maçlar bittikten sonra)
    if mode == "post" and now_tr.hour == 9 and "nba_results_morning" not in done_specials:
        nba_yest = [ev for ev in fetch_espn_scoreboard("basketball", "nba", yest_espn) if ev["state"] == "post"]
        if nba_yest:
            rows = [f"{ev['home'][:14]} {ev['home_score']} - {ev['away_score']} {ev['away'][:14]}" for ev in nba_yest[:8]]
            build_table_card_image(
                "NBA SONUÇLARI", "GECE PARKEDE ALINAN SONUÇLAR", "Tamamlanan tüm NBA maçları",
                rows, "Sonuçlar: ESPN", date_str, POST_IMAGE, is_story=False
            )
            caption = (
                f"[NBA SONUÇLARI] Gece Oynanan NBA Maç Sonuçları\n\n"
                + "\n".join(rows)
                + "\n\nGecenin en dikkat çeken performansı hangisiydi?\n\n"
                "Kaynak: ESPN\n#NBA #NBASonuçları #Basketbol #NBATürkiye #ManşetÖtesiSpor"
            )
            publish_feed_post(upload_to_imgbb(POST_IMAGE), sanitize_and_validate_caption(caption))
            build_table_card_image(
                "NBA SONUÇLARI", "GECE PARKEDE ALINAN SONUÇLAR", "Yeni post yayında",
                rows, "Sonuçlar: ESPN", date_str, STORY_IMAGE, is_story=True
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            done_specials.append("nba_results_morning")
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("POST+STORY - NBA SONUÇLARI", "Gece NBA Sonuçları", f"{len(rows)} maç")
            return True

    # 0C. ÖĞLEN GÜNLÜK MAÇ FİKSTÜRÜ POST + STORY AYNA (13 TSİ)
    if mode == "post" and now_tr.hour == 13 and "daily_fixture_noon" not in done_specials:
        matches = []
        for sport, lg, label in [
            ("soccer", "tur.1", "Süper Lig"),
            ("soccer", "eng.1", "Premier Lig"),
            ("soccer", "esp.1", "La Liga"),
            ("soccer", "uefa.champions", "Şamp. Ligi"),
            ("soccer", "uefa.europa", "Avrupa Ligi"),
            ("soccer", "uefa.europa.conf", "Konf. Ligi"),
        ]:
            for ev in fetch_espn_scoreboard(sport, lg, today_espn):
                if ev["tr_date"] == today_key or ev["state"] == "pre":
                    line = f"{ev['tr_time']} | {ev['home'][:13]} - {ev['away'][:13]} ({label})"
                    is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                    matches.append((0 if is_big else 1, ev["tr_time"], line))
        try:
            for ev in fetch_euroleague_games(now_tr):
                if ev.get("tr_date") == today_key and not ev.get("played"):
                    line = f"{ev['tr_time']} | {ev['home'][:13]} - {ev['away'][:13]} (EuroLeague)"
                    is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                    matches.append((0 if is_big else 1, ev["tr_time"], line))
        except Exception:
            pass
        matches.sort(key=lambda x: (x[0], x[1]))
        if matches:
            rows = [m[2][:50] for m in matches[:9]]
            build_table_card_image(
                "GÜNÜN FİKSTÜRÜ", "BUGÜN HANGİ MAÇLAR VAR?", "Tüm başlama saatleri TSİ",
                rows, "Fikstür: ESPN & EuroLeague", date_str, POST_IMAGE, is_story=False
            )
            caption = (
                f"[GÜNÜN FİKSTÜRÜ] {now_tr.strftime('%d.%m.%Y')} Maç Programı\n\n"
                + "\n".join(rows)
                + "\n\nBugün en çok hangi maçı takip edeceksiniz?\n\n"
                "Kaynak: ESPN & EuroLeague\n#GününFikstürü #MaçProgramı #SüperLig #Futbol #EuroLeague #ManşetÖtesiSpor"
            )
            publish_feed_post(upload_to_imgbb(POST_IMAGE), sanitize_and_validate_caption(caption))
            build_table_card_image(
                "GÜNÜN FİKSTÜRÜ", "BUGÜN HANGİ MAÇLAR VAR?", "Yeni post yayında • Saatler TSİ",
                rows, "Fikstür: ESPN & EuroLeague", date_str, STORY_IMAGE, is_story=True
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            done_specials.append("daily_fixture_noon")
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("POST+STORY - GÜNÜN FİKSTÜRÜ", "Öğlen Günlük Maç Fikstürü", f"{len(rows)} maç")
            return True

    # 1. SABAH MAÇ GÜNÜ STORY (10 TSİ)
    if mode == "story" and now_tr.hour == 10 and "matchday" not in done_specials:
        matches = []
        for sport, lg, label in [
            ("soccer", "tur.1", "Süper Lig"),
            ("soccer", "uefa.champions", "Şamp. Ligi"),
            ("soccer", "uefa.europa", "Avrupa Ligi"),
            ("soccer", "uefa.europa.conf", "Konf. Ligi"),
        ]:
            for ev in fetch_espn_scoreboard(sport, lg, today_espn):
                if ev["tr_date"] == today_key or ev["state"] == "pre":
                    line = f"{ev['tr_time']} | {ev['home']} - {ev['away']} ({label})"
                    is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                    matches.append((0 if is_big else 1, line))
        matches.sort(key=lambda x: x[0])
        if matches:
            rows = [m[1][:46] for m in matches[:7]]
            build_table_card_image(
                "MAÇ GÜNÜ", "GÜNÜN ÖNE ÇIKAN MAÇLARI", "Saatler TSİ • Skor tahminini paylaş!",
                rows, "Fikstür: ESPN", date_str, STORY_IMAGE, is_story=True
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            done_specials.append("matchday")
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("STORY - MAÇ GÜNÜ", "Günün Öne Çıkan Maçları", f"{len(rows)} maç listelendi")
            return True

    # 0D. SABAH SPORDA TARİHTE BUGÜN STORY (08 TSİ)
    if mode == "story" and now_tr.hour == 8 and "history_today" not in done_specials:
        key_md = (now_tr.month, now_tr.day)
        hist_items = SPORTS_HISTORY_BY_DATE.get(key_md)
        if not hist_items:
            day_idx = now_tr.timetuple().tm_yday % len(SPORTS_HISTORY_FALLBACK)
            hist_items = [SPORTS_HISTORY_FALLBACK[(day_idx + k) % len(SPORTS_HISTORY_FALLBACK)] for k in range(3)]
        rows = [f"{yr} • {txt}"[:46] for yr, txt in hist_items]
        build_table_card_image(
            "TARİHTE BUGÜN", "SPORDA UNUTULMAYAN ANLAR", now_tr.strftime("%d.%m ARŞİVİ"),
            rows, "MÖ Spor Arşivi", date_str, STORY_IMAGE, is_story=True, accent=ACCENT_GOLD
        )
        publish_story(upload_to_imgbb(STORY_IMAGE))
        done_specials.append("history_today")
        data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
        save_posted(data)
        write_step_summary("STORY - TARİHTE BUGÜN", "Sporda Tarihte Bugün", f"{len(rows)} kayıt")
        return True

    # 2A. CUMA AKŞAMI HAFTA SONU MAÇ REHBERİ POST + STORY AYNA (20 TSİ)
    if mode == "post" and now_tr.weekday() == 4 and now_tr.hour == 20 and "weekend_guide" not in done_specials:
        sat_dt = now_tr + timedelta(days=1)
        sun_dt = now_tr + timedelta(days=2)
        sat_espn, sun_espn = sat_dt.strftime("%Y%m%d"), sun_dt.strftime("%Y%m%d")
        sat_key, sun_key = sat_dt.strftime("%Y-%m-%d"), sun_dt.strftime("%Y-%m-%d")
        wk_matches = []
        for d_espn, d_key, d_lbl in ((sat_espn, sat_key, "Cmt"), (sun_espn, sun_key, "Paz")):
            for sport, lg, l_lbl in [
                ("soccer", "tur.1", "Süper Lig"),
                ("soccer", "eng.1", "PL"),
                ("soccer", "esp.1", "La Liga"),
            ]:
                for ev in fetch_espn_scoreboard(sport, lg, d_espn):
                    if ev["tr_date"] == d_key or ev["state"] == "pre":
                        line = f"{d_lbl} {ev['tr_time']} | {ev['home'][:11]}-{ev['away'][:11]} ({l_lbl})"
                        is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                        wk_matches.append((0 if is_big else 1, d_key, ev["tr_time"], line))
        wk_matches.sort(key=lambda x: (x[0], x[1], x[2]))
        if wk_matches:
            rows = [m[3][:50] for m in wk_matches[:9]]
            build_table_card_image(
                "HAFTA SONU REHBERİ", "HAFTA SONU HANGİ MAÇLAR VAR?", "Cumartesi & Pazar • Saatler TSİ",
                rows, "Fikstür: ESPN", date_str, POST_IMAGE, is_story=False, accent=(56, 189, 248)
            )
            caption = (
                f"[HAFTA SONU REHBERİ] {sat_dt.strftime('%d.%m')} - {sun_dt.strftime('%d.%m')} Maç Programı\n\n"
                + "\n".join(rows)
                + "\n\nHafta sonunun en çok beklediğiniz maçı hangisi?\n\n"
                "Kaynak: ESPN\n#HaftaSonuRehberi #SüperLig #MaçProgramı #Futbol #ManşetÖtesiSpor"
            )
            publish_feed_post(upload_to_imgbb(POST_IMAGE), sanitize_and_validate_caption(caption))
            build_table_card_image(
                "HAFTA SONU REHBERİ", "HAFTA SONUNUN DEV MAÇLARI", "Yeni post yayında • Saatler TSİ",
                rows, "Fikstür: ESPN", date_str, STORY_IMAGE, is_story=True, accent=(56, 189, 248)
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            done_specials.append("weekend_guide")
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("POST+STORY - HAFTA SONU REHBERİ", "Hafta Sonu Maç Rehberi", f"{len(rows)} maç")
            return True

    # 2. PAZARTESİ AKŞAM SÜPER LİG PUAN DURUMU POST (20 TSİ) — Sıralama okları ▲/▼/— ile
    if mode == "post" and now_tr.weekday() == 0 and now_tr.hour == 20 and "standings" not in done_specials:
        st_rows = fetch_superlig_standings()
        if st_rows:
            prev_st = data.get("prev_standings", {})
            lines = []
            new_prev = {}
            for r in st_rows:
                cur_pos = int(r["pos"])
                t_name = r["team"]
                old_pos = prev_st.get(t_name)
                if old_pos is None or cur_pos == old_pos:
                    arrow = "—"
                elif cur_pos < old_pos:
                    arrow = "▲"
                else:
                    arrow = "▼"
                new_prev[t_name] = cur_pos
                lines.append(f"{r['pos']}. {arrow} {t_name:<14} {r['p']}O {r['w']}G {r['d']}B {r['l']}M {r['pts']}P")
            data["prev_standings"] = new_prev
            build_table_card_image(
                "PUAN DURUMU", "SÜPER LİG İLK 6 SIRALAMASI", "Haftanın Kapanış Tablosu (▲/▼/—)",
                lines, "Veri: Süper Lig", date_str, POST_IMAGE, is_story=False, accent=LEAGUE_ACCENT_COLORS["SÜPER LİG"]
            )
            caption = (
                f"[SÜPER LİG] Haftanın Kapanışında İlk 6 Puan Durumu!\n\n"
                + "\n".join(lines)
                + "\n\nSizce sezon sonunda şampiyon kim olur? Yorumlarda paylaşın.\n"
                + random.choice(SHARE_CTAS)
                + "\n#süperlig #puandurumu #futbol #galatasaray #fenerbahçe #beşiktaş #trabzonspor"
            )
            publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
            done_specials.append("standings")
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            save_posted(data)
            write_step_summary("POST - PUAN DURUMU", "Süper Lig İlk 6 Sıralaması", "Pazartesi haftalık tablo")
            return True

    # 3. PAZAR ÖĞLE EFSANELER SERİSİ POST (14 TSİ)
    if mode == "post" and now_tr.weekday() == 6 and now_tr.hour == 14 and "legends" not in done_specials:
        used = set(data.get("used_legends", []))
        avail = [lg for lg in LEGENDS_DATA if lg["name"] not in used] or LEGENDS_DATA
        leg = avail[0]
        rows = [leg["era"]] + leg["stats"]
        build_table_card_image(
            "EFSANELER", leg["name"].upper(), "Unutulmayan Kariyer & Resmi Rekorlar",
            rows, "MÖ Spor Arşivi", date_str, POST_IMAGE, is_story=False, accent=ACCENT_GOLD
        )
        caption = (
            f"[EFSANELER] {leg['title']}\n\n"
            f"{leg['summary']}\n\n"
            f"Sizin izlediğiniz en özel anısı hangisiydi? Yorumlarda buluşalım.\n"
            + random.choice(SHARE_CTAS)
            + "\n#efsaneler #futbol #süperlig #nostalji #spor"
        )
        publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
        done_specials.append("legends")
        data["used_legends"] = (data.get("used_legends", []) + [leg["name"]])[-len(LEGENDS_DATA):]
        data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
        save_posted(data)
        write_step_summary("POST - EFSANELER", leg["title"], leg["era"])
        return True

    # 4. NBA GECENİN SONUÇLARI STORY (16 TSİ - Alperen Şengün öncelikli)
    if mode == "story" and now_tr.hour == 16 and "nba_results" not in done_specials:
        nba_games = fetch_espn_scoreboard("basketball", "nba", yest_espn) + fetch_espn_scoreboard("basketball", "nba", today_espn)
        finished = [g for g in nba_games if g["state"] == "post"]
        if finished:
            finished.sort(key=lambda g: 0 if ("rockets" in f"{g['home']} {g['away']}".lower()) else 1)
            rows = [f"{g['away']} {g['away_score']} - {g['home_score']} {g['home']}"[:44] for g in finished[:7]]
            build_table_card_image(
                "NBA SONUÇLARI", "NBA'DE GECENİN SKORLARI", "Alperen Şengün & Gecenin Öne Çıkanları",
                rows, "Skorlar: ESPN NBA", date_str, STORY_IMAGE, is_story=True
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            done_specials.append("nba_results")
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("STORY - NBA", "NBA'de Gecenin Skorları", f"{len(rows)} maç")
            return True

    # 5. GÜN SONU ÇOKLU LİG MAÇ SONUÇLARI POST / CAROUSEL + STORY EŞLEŞTİRME (23 TSİ)
    if mode == "post" and now_tr.hour == 23 and "daily_scores" not in done_specials:
        league_slides = []

        # Futbol ligleri: Süper Lig, Premier Lig, La Liga, Şampiyonlar/Avrupa/Konferans Ligi
        for lg_slug, lg_name in [
            ("tur.1", "TÜRKİYE SÜPER LİG"),
            ("eng.1", "PREMIER LEAGUE"),
            ("esp.1", "LA LIGA"),
            ("uefa.champions", "ŞAMPİYONLAR LİGİ"),
            ("uefa.europa", "AVRUPA LİGİ"),
            ("uefa.europa.conf", "KONFERANS LİGİ"),
        ]:
            lg_rows = []
            for ev in fetch_espn_scoreboard("soccer", lg_slug, today_espn):
                if ev["state"] == "post" and ev["tr_date"] == today_key:
                    line = f"{ev['home']} {ev['home_score']} - {ev['away_score']} {ev['away']}"
                    is_big = any(b in line.lower() for b in TURKISH_BIG_CLUBS)
                    lg_rows.append((0 if is_big else 1, line[:44]))
            lg_rows.sort(key=lambda x: x[0])
            if lg_rows:
                league_slides.append((lg_name, [r[1] for r in lg_rows[:7]], "Skorlar: ESPN"))

        # EuroLeague (yalnızca bugün tamamlanan maçlar; Efes & Fenerbahçe aynı gün oynadıysa aynı slaytta)
        el_games = fetch_euroleague_games(now_tr)
        el_today = [g for g in el_games if g["played"] and g["tr_date"] == today_key]
        if el_today:
            el_today.sort(key=lambda g: 0 if any(k in f"{g['home']} {g['away']}".lower() for k in ("efes", "fenerbah")) else 1)
            el_rows = [f"{g['home']} {g['home_score']} - {g['away_score']} {g['away']}"[:44] for g in el_today[:7]]
            league_slides.append(("EUROLEAGUE", el_rows, "Skorlar: EuroLeague"))

        if league_slides:
            slide_urls = []
            caption_sections = []
            for idx_s, (lg_title, rows, src_note) in enumerate(league_slides):
                slide_path = Path(f"carousel_slide_{idx_s}.jpg")
                build_table_card_image(
                    "MAÇ SONUÇLARI", lg_title, "Günün Tamamlanan Karşılaşmaları",
                    rows, src_note, date_str, slide_path, is_story=False
                )
                slide_urls.append(upload_to_imgbb(slide_path))
                caption_sections.append(f"{lg_title}:\n" + "\n".join(rows))

            caption = sanitize_and_validate_caption(
                f"[MAÇ SONUÇLARI] {now_tr.strftime('%d.%m.%Y')} Günün Skorları\n\n"
                + "\n\n".join(caption_sections)
                + "\n\nGünün en dikkat çeken sonucu hangisiydi? Yorumlarda paylaşın.\n"
                + random.choice(SHARE_CTAS)
                + "\n#maçsonuçları #süperlig #premierleague #laliga #euroleague #spor"
            )

            if len(slide_urls) >= 2:
                publish_carousel_post(slide_urls, caption)
                summary_label = f"CAROUSEL ({len(slide_urls)} Lig)"
            else:
                publish_feed_post(slide_urls[0], caption)
                summary_label = "POST - MAÇ SONUÇLARI"

            # Aynı günün Story kotası müsaitse gönderilen Post'un özetini Story'ye ekle
            if data["daily_counts"][today_key].get("stories", 0) < MAX_DAILY_STORIES:
                story_rows = [f"{lg}: {rows[0]}"[:44] for lg, rows, _ in league_slides[:6]]
                build_table_card_image(
                    "YENİ POST YAYINDA", "GÜNÜN MAÇ SONUÇLARI", "Tüm skorlar son gönderimizde!",
                    story_rows, "Detaylar profildeki son gönderide", date_str, STORY_IMAGE, is_story=True
                )
                publish_story(upload_to_imgbb(STORY_IMAGE))
                data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1

            done_specials.append("daily_scores")
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            save_posted(data)
            write_step_summary(summary_label, "Günün Maç Sonuçları", f"{len(league_slides)} lig")
            return True

    return False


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


def pick_pixabay_queries(article: dict) -> list:
    cat = article.get("category", "FUTBOL")
    return CATEGORY_PIXABAY_QUERIES.get(cat, ["soccer stadium", "football match", "sports arena"])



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


def fetch_article_image(article: dict, out_img: Path) -> bool:
    """Haberin kendi fotoğrafını (RSS veya og:image) indirir ve çözünürlüğünü doğrular."""
    candidates = []
    if article.get("image_url"):
        candidates.append(article["image_url"])

    link = article.get("link", "")
    if link:
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
            }
            r = requests.get(link, timeout=8, headers=headers)
            if r.status_code == 200:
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
        try:
            resp = requests.get(img_url, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200 and len(resp.content) > 20_000:
                out_img.write_bytes(resp.content)
                with Image.open(out_img) as im:
                    w, h = im.size
                    if w >= 500 and h >= 280 and is_valid_article_photo(out_img):
                        im.convert("RGB").save(out_img, format="JPEG", quality=92)
                        print(f"Haberin kendi görseli kullanılıyor ({w}x{h}): {img_url}")
                        return True
        except Exception:
            pass
    return False


def try_instant_big_club_score_card(now_tr: datetime, data: dict, date_str: str) -> bool:
    """Türk büyük kulüplerinin yeni biten maçını tespit edip anlık Post + Story ayna kartı olarak yayınlar."""
    today_key = now_tr.strftime("%Y-%m-%d")
    today_espn = now_tr.strftime("%Y%m%d")
    posted_scores = set(data.get("posted_scores", []))
    target_leagues = [
        ("soccer", "tur.1", "SÜPER LİG"),
        ("soccer", "uefa.champions", "ŞAMPİYONLAR LİGİ"),
        ("soccer", "uefa.europa", "AVRUPA LİGİ"),
        ("soccer", "uefa.europa.conf", "KONFERANS LİGİ"),
    ]
    for sport, lg, lg_label in target_leagues:
        for ev in fetch_espn_scoreboard(sport, lg, today_espn):
            if ev["state"] != "post" or ev["tr_date"] != today_key:
                continue
            match_text = f"{ev['home']} {ev['away']}".lower()
            if not any(b in match_text for b in ("galatasaray", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas", "trabzonspor", "başakşehir", "basaksehir")):
                continue
            score_key = f"{today_key}|{lg}|{ev['home']}|{ev['away']}"
            if score_key in posted_scores:
                continue
            headline = f"{ev['home']} {ev['home_score']} - {ev['away_score']} {ev['away']}"
            accent = get_dynamic_accent(lg_label, headline)
            rows = [
                f"{lg_label} • MAÇ SONUCU",
                headline,
                f"Tarih: {now_tr.strftime('%d.%m.%Y')} • Saat: {ev['tr_time']} TSİ",
            ]
            build_table_card_image(
                "MAÇ SONUCU", headline, f"{lg_label} • Karşılaşma Tamamlandı",
                rows, "Skor: ESPN", date_str, POST_IMAGE, is_story=False, accent=accent
            )
            caption = sanitize_and_validate_caption(
                f"[MAÇ SONUCU] {headline} ({lg_label})\n\n"
                f"Sizce maçın öne çıkan ismi kimdi? Yorumlarda paylaşın.\n\n"
                f"Kaynak: ESPN\n#maçsonucu #süperlig #futbol #ManşetÖtesiSpor"
            )
            publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
            build_table_card_image(
                "MAÇ SONUCU", headline, f"Yeni post yayında • {lg_label}",
                rows, "Skor: ESPN", date_str, STORY_IMAGE, is_story=True, accent=accent
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            data.setdefault("posted_scores", []).append(score_key)
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("POST+STORY - ANLIK SKOR", headline, lg_label)
            return True
    return False


def fetch_article_image_with_backup(article: dict, out_img: Path, backup_articles: list | None = None) -> bool:
    """Ana haber görseli indirilemez veya reddedilirse aynı konudaki yedek haberlerin fotoğrafını dener."""
    if fetch_article_image(article, out_img):
        return True
    if not backup_articles:
        return False
    art_kw = article.get("kw") or extract_keywords(article.get("title", ""))
    related = [
        b for b in backup_articles
        if b.get("link") != article.get("link") and len((b.get("kw") or set()) & art_kw) >= 2
    ]
    for b in related[:3]:
        print(f"Yedek haber görseli deneniyor ({b.get('source', '')}): {b.get('title', '')[:60]}")
        if fetch_article_image(b, out_img):
            return True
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


def create_reel_overlay_png(category: str, title: str, summary: str, source: str, date_str: str, out_png: Path, accent: tuple = ACCENT_EMERALD):
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    for y in range(0, 420):
        alpha = int(210 * (1 - y / 420))
        draw.line([(0, y), (W, y)], fill=(15, 23, 42, alpha))
    for y in range(780, H):
        alpha = min(240, int(245 * ((y - 780) / (H - 780)) ** 0.75))
        draw.line([(0, y), (W, y)], fill=(15, 23, 42, alpha))

    font_brand = load_font(34, bold=True)
    font_meta = load_font(28, bold=False)
    font_cat = load_font(32, bold=True)
    font_title = load_font(56, bold=True)
    font_sum = load_font(34, bold=False)
    font_credit = load_font(28, bold=True)

    badge_lbl = "RESMİ TRANSFER" if category == "RESMİ TRANSFER" else "MÖ SPOR"
    badge_x2 = 385 if category == "RESMİ TRANSFER" else 320
    draw.rounded_rectangle([(70, 250), (badge_x2, 318)], radius=10, fill=(*accent, 255))
    draw.text(((70 + badge_x2) // 2, 284), badge_lbl, font=font_brand, fill=(*BG_DARK, 255), anchor="mm")
    draw.text((badge_x2 + 25, 270), date_str, font=font_meta, fill=(*TEXT_MUTED, 255))

    y_cursor = 890
    draw.rectangle([(70, y_cursor), (82, y_cursor + 46)], fill=(*accent, 255))
    draw.text((100, y_cursor + 4), category, font=font_cat, fill=(*accent, 255))
    y_cursor += 68

    for line in textwrap.wrap(title, width=25)[:5]:
        draw.text((70, y_cursor), line, font=font_title, fill=(*TEXT_WHITE, 255))
        y_cursor += 68

    clean_sum = fit_clean_summary(summary, max_chars=180, wrap_width=42, max_lines=5)
    if clean_sum:
        y_cursor += 18
        for line in textwrap.wrap(clean_sum, width=42):
            draw.text((70, y_cursor), line, font=font_sum, fill=(*TEXT_MUTED, 255))
            y_cursor += 44

    reel_footer = f"Kaynak: {source}  •  @mansetotesispor" if (source and "manset" not in source.lower() and "mö spor" not in source.lower()) else "@mansetotesispor"
    draw.text((70, 1720), reel_footer, font=font_credit, fill=(*TEXT_WHITE, 235))
    img.save(out_png, format="PNG")


def build_reel_video(article: dict, date_str: str, backup_articles: list | None = None):
    generate_sports_music(BED_WAV, duration_sec=REEL_DURATION_SEC)
    fade_out_start = max(1.0, REEL_DURATION_SEC - 1.0)
    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(BED_WAV),
        "-af", f"acompressor=threshold=-16dB:ratio=3,volume=0.95,afade=t=in:ss=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.0",
        "-c:a", "aac", "-b:a", "128k",
        str(MUSIC_M4A),
    ], check=True)

    accent = get_dynamic_accent(article["category"], article["title"])
    accent_hex = rgb_to_ffmpeg_hex(accent)
    create_reel_overlay_png(
        article["category"], article["title"], article["summary"], article["source"], date_str, OVERLAY_PNG, accent=accent
    )

    has_article_img = fetch_article_image_with_backup(article, ARTICLE_BG_IMG, backup_articles)
    if has_article_img:
        frames_cnt = int(REEL_DURATION_SEC * 25)
        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-i", str(ARTICLE_BG_IMG),
            "-i", str(OVERLAY_PNG),
            "-i", str(MUSIC_M4A),
            "-f", "lavfi", "-i", f"color=c={accent_hex}:s=1080x10:d={REEL_DURATION_SEC:.2f}",
            "-t", f"{REEL_DURATION_SEC:.2f}",
            "-filter_complex",
            f"[0:v]scale=1280:2276:force_original_aspect_ratio=increase,crop=1280:2276,zoompan=z='min(zoom+0.0012,1.12)':d={frames_cnt}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=25,setsar=1[bg];[bg][1:v]overlay=0:0[v1];[v1][3:v]overlay=x='-W+(W*t/{REEL_DURATION_SEC:.2f})':y=H-10:shortest=1[v]",
            "-map", "[v]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", "-movflags", "+faststart",
            str(OUTPUT_REEL),
        ], check=True)
    elif False:
        subprocess.run([
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", str(STOCK_MP4),
            "-i", str(OVERLAY_PNG),
            "-i", str(MUSIC_M4A),
            "-f", "lavfi", "-i", f"color=c={accent_hex}:s=1080x10:d={REEL_DURATION_SEC:.2f}",
            "-t", f"{REEL_DURATION_SEC:.2f}",
            "-filter_complex",
            f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1[bg];[bg][1:v]overlay=0:0[v1];[v1][3:v]overlay=x='-W+(W*t/{REEL_DURATION_SEC:.2f})':y=H-10:shortest=1[v]",
            "-map", "[v]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", "-movflags", "+faststart",
            str(OUTPUT_REEL),
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"color=c=0x0F172A:s=1080x1920:d={REEL_DURATION_SEC:.2f}",
            "-i", str(OVERLAY_PNG),
            "-i", str(MUSIC_M4A),
            "-f", "lavfi", "-i", f"color=c={accent_hex}:s=1080x10:d={REEL_DURATION_SEC:.2f}",
            "-filter_complex",
            f"[0:v][1:v]overlay=0:0[v1];[v1][3:v]overlay=x='-W+(W*t/{REEL_DURATION_SEC:.2f})':y=H-10:shortest=1[v]",
            "-map", "[v]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", "-movflags", "+faststart",
            str(OUTPUT_REEL),
        ], check=True)



def compose_photo_background(W: int, H: int, bg_image: Path | None, photo_window_end: float = 0.36) -> Image.Image:
    """Haber fotoğrafını arka plana yerleştirir; üst ve alt yazı alanlarına okunaklı koyu degrade uygular."""
    if bg_image and bg_image.exists():
        try:
            with Image.open(bg_image) as im:
                base = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS).convert("RGBA")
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


def build_feed_post_image(category: str, title: str, summary: str, source: str, date_str: str, is_breaking: bool = False, bg_image: Path | None = None):
    W, H = 1080, 1350
    img = compose_photo_background(W, H, bg_image, photo_window_end=0.28)
    draw = ImageDraw.Draw(img)

    font_brand = load_font(30, bold=True)
    font_meta = load_font(26, bold=False)
    font_cat = load_font(30, bold=True)
    font_title = load_font(56, bold=True)
    font_sum = load_font(32, bold=False)
    font_credit = load_font(26, bold=True)

    accent = get_dynamic_accent(category, title, is_breaking=is_breaking)
    badge_text = "SON DAKİKA" if is_breaking else ("RESMİ TRANSFER" if category == "RESMİ TRANSFER" else "MÖ SPOR")
    badge_fg = TEXT_WHITE if is_breaking else BG_DARK
    badge_w = 400 if category == "RESMİ TRANSFER" and not is_breaking else 340
    draw.rounded_rectangle([(80, 90), (badge_w, 152)], radius=8, fill=accent)
    draw.text(((80 + badge_w) // 2, 121), badge_text, font=font_brand, fill=badge_fg, anchor="mm")
    draw.text((badge_w + 25, 108), date_str, font=font_meta, fill=TEXT_MUTED)

    y = 415 if (bg_image and bg_image.exists()) else 240
    draw.rectangle([(80, y), (92, y + 42)], fill=accent)
    draw.text((110, y + 4), category, font=font_cat, fill=accent)
    y += 68

    for line in textwrap.wrap(title, width=25)[:5]:
        draw.text((80, y), line, font=font_title, fill=TEXT_WHITE)
        y += 68

    clean_sum = fit_clean_summary(summary, max_chars=180, wrap_width=42, max_lines=5)
    if clean_sum:
        lines = textwrap.wrap(clean_sum, width=42)
        box_h = max(170, 56 + len(lines) * 46)
        y += 26
        draw.rounded_rectangle([(80, y), (W - 80, y + box_h)], radius=14, fill=CARD_DARK)
        sy = y + 30
        for line in lines:
            draw.text((112, sy), line, font=font_sum, fill=TEXT_MUTED)
            sy += 46

    draw.line([(80, 1210), (W - 80, 1210)], fill=(51, 65, 85), width=2)
    post_footer = f"Kaynak: {source}  •  @mansetotesispor" if (source and "manset" not in source.lower() and "mö spor" not in source.lower()) else "@mansetotesispor"
    draw.text((80, 1245), post_footer, font=font_credit, fill=TEXT_WHITE)
    img.save(POST_IMAGE, format="JPEG", quality=94)


def build_single_story_image(article: dict, date_str: str, is_breaking: bool = False, bg_image: Path | None = None):
    W, H = 1080, 1920
    img = compose_photo_background(W, H, bg_image, photo_window_end=0.35)
    draw = ImageDraw.Draw(img)

    font_brand = load_font(34, bold=True)
    font_meta = load_font(28, bold=False)
    font_cat = load_font(34, bold=True)
    font_title = load_font(62, bold=True)
    font_sum = load_font(36, bold=False)
    font_credit = load_font(28, bold=True)

    accent = get_dynamic_accent(article["category"], article["title"], is_breaking=is_breaking)
    badge_text = "SON DAKİKA" if is_breaking else ("RESMİ TRANSFER" if article["category"] == "RESMİ TRANSFER" else "MÖ SPOR")
    badge_fg = TEXT_WHITE if is_breaking else BG_DARK
    draw.rounded_rectangle([(80, 140), (360, 212)], radius=10, fill=accent)
    draw.text((220, 176), badge_text, font=font_brand, fill=badge_fg, anchor="mm")
    draw.text((80, 245), date_str, font=font_meta, fill=TEXT_MUTED)

    y = 740 if (bg_image and bg_image.exists()) else 480
    draw.rectangle([(80, y), (94, y + 48)], fill=accent)
    draw.text((116, y + 4), article["category"], font=font_cat, fill=accent)
    y += 80

    for line in textwrap.wrap(article["title"], width=23)[:6]:
        draw.text((80, y), line, font=font_title, fill=TEXT_WHITE)
        y += 78

    clean_sum = fit_clean_summary(article["summary"], max_chars=180, wrap_width=38, max_lines=5)
    if clean_sum:
        lines = textwrap.wrap(clean_sum, width=38)
        box_h = max(240, 68 + len(lines) * 52)
        y += 32
        draw.rounded_rectangle([(80, y), (W - 80, y + box_h)], radius=16, fill=CARD_DARK)
        sy = y + 34
        for line in lines:
            draw.text((116, sy), line, font=font_sum, fill=TEXT_MUTED)
            sy += 52

    draw.line([(80, 1700), (W - 80, 1700)], fill=(51, 65, 85), width=2)
    st_footer = f"Kaynak: {article['source']}  •  @mansetotesispor" if should_show_source("news", article) else "@mansetotesispor"
    draw.text((80, 1740), st_footer, font=font_credit, fill=TEXT_WHITE)
    img.save(STORY_IMAGE, format="JPEG", quality=92)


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
        draw.text((115, y + 28), f"{idx}. {item['category']}  •  {item['source']}", font=font_src, fill=ACCENT_EMERALD)
        line_y = y + 76
        for line in textwrap.wrap(item["title"], width=34)[:3]:
            draw.text((115, line_y), line, font=font_item, fill=TEXT_WHITE)
            line_y += 50
        y += 295

    draw.text((80, 1760), "@mansetotesispor  •  Manşet Ötesi Spor Ağı", font=font_src, fill=TEXT_MUTED)
    img.save(STORY_IMAGE, format="JPEG", quality=92)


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
                return r.json()["data"]["url"]
            except Exception as exc:
                last_exc = exc
                print(f"ImgBB yükleme denemesi {attempt}/3 başarısız: {exc}")
                time.sleep(5)
        print(f"ImgBB geçici olarak yanıt vermiyor, GitHub yedek barındırmaya geçiliyor: {last_exc}")

    if GITHUB_REPOSITORY:
        subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
        subprocess.run(["git", "config", "user.email", "github-actions[bot]@users.noreply.github.com"], check=True)
        subprocess.run(["git", "add", str(image_path)], check=True)
        diff = subprocess.run(["git", "diff", "--staged", "--quiet"])
        if diff.returncode != 0:
            subprocess.run(["git", "commit", "-m", f"chore: update {image_path.name}"], check=True)
            subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], check=False)
            subprocess.run(["git", "push"], check=True)
            time.sleep(10)
        return f"https://raw.githubusercontent.com/{GITHUB_REPOSITORY}/main/{image_path.name}?t={int(time.time())}"

    raise RuntimeError("IMGBB_API_KEY tanımlı değil ve ImgBB erişilemiyor.")


def ig_check_response(resp: requests.Response, step: str):
    if resp.status_code >= 400:
        err_msg = f"Instagram API Hatası [{step}] HTTP {resp.status_code}: {resp.text}"
        print(f"::error::{err_msg}")
        write_step_summary("EDİTÖR UYARI - API HATASI", step, f"HTTP {resp.status_code}: token veya API hatası olabilir (code 190/463 ise IG_ACCESS_TOKEN yenileyin).")
        sys.exit(1)
    payload = resp.json()
    if "error" in payload:
        print(f"Instagram API Hatası [{step}]: {payload['error']}")
        sys.exit(1)
    return payload


def wait_for_container(creation_id: str):
    url = f"https://graph.facebook.com/v21.0/{creation_id}"
    for _ in range(24):
        r = requests.get(url, params={"fields": "status_code", "access_token": IG_ACCESS_TOKEN}, timeout=20)
        data = ig_check_response(r, "status_check")
        status = data.get("status_code", "")
        print(f"Medya işleme durumu: {status}")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            print(f"Instagram medya işleme başarısız: {status}")
            sys.exit(1)
        time.sleep(5)
    print("Medya işleme zaman aşımına uğradı.")
    sys.exit(1)


TURKISH_NAME_MAP = [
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


def normalize_tr_sports_name(name: str) -> str:
    out = (name or "").strip()
    for src, dst in TURKISH_NAME_MAP:
        out = re.sub(re.escape(src), dst, out, flags=re.IGNORECASE)
    return out


def get_club_poster_color(team_name: str, fallback: tuple = (30, 58, 138)) -> tuple:
    tl = (team_name or "").lower()
    for kws, primary, _ in CLUB_PRIMARY_HEX:
        if any(k in tl for k in kws):
            return primary
    return fallback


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
    draw.text((545, top_y + 31), league_label[:18], font=f_badge, fill=(10, 14, 26, 255), anchor="mm")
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
    draw.line([(80, fy), (W - 80, fy)], fill=(255, 255, 255, 55), width=2)
    draw.text((W // 2, fy + 44), "@mansetotesispor", font=f_foot, fill=(248, 250, 252, 245), anchor="mm")
    base.convert("RGB").save(out_path, format="JPEG", quality=95)


def try_big_club_matchday_card(now_tr: datetime, data: dict, date_str: str) -> bool:
    """Türk büyük kulüplerinin bugün oynanacak maçını Editör kontrolünde gün içinde Post + Story olarak paylaşır."""
    if not (9 <= now_tr.hour <= 19):
        return False
    today_key = now_tr.strftime("%Y-%m-%d")
    today_espn = now_tr.strftime("%Y%m%d")
    posted_md = set(data.get("posted_matchdays", []))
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
            if md_key in posted_md:
                continue
            home_tr = normalize_tr_sports_name(ev['home'])
            away_tr = normalize_tr_sports_name(ev['away'])
            headline = f"{home_tr} - {away_tr}"
            build_matchday_poster_image(
                home_tr, away_tr, lg_label, ev['tr_time'], ev.get('venue', ''),
                date_str, POST_IMAGE, ev.get('home_logo', ''), ev.get('away_logo', ''), is_story=False
            )
            caption = sanitize_and_validate_caption(
                f"[MAÇ GÜNÜ] {headline} ({lg_label})\n\n"
                f"Bugün saat {ev['tr_time']} TSİ'de başlayacak karşılaşmada skor tahmininizi yorumlarda paylaşın.\n\n"
                f"@mansetotesispor\n#maçgünü #süperlig #futbol #ManşetÖtesiSpor"
            )
            publish_feed_post(upload_to_imgbb(POST_IMAGE), caption)
            build_matchday_poster_image(
                home_tr, away_tr, lg_label, ev['tr_time'], ev.get('venue', ''),
                date_str, STORY_IMAGE, ev.get('home_logo', ''), ev.get('away_logo', ''), is_story=True
            )
            publish_story(upload_to_imgbb(STORY_IMAGE))
            data.setdefault("posted_matchdays", []).append(md_key)
            data["daily_counts"][today_key]["posts"] = data["daily_counts"][today_key].get("posts", 0) + 1
            data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
            save_posted(data)
            write_step_summary("EDİTÖR MAÇ GÜNÜ", headline, f"{lg_label} • {ev['tr_time']} TSİ (Post + Story)")
            return True
    return False


def editor_audit_published_post(media_id: str, expected_type: str, caption: str = ""):
    """Editör Yayın Sonrası Denetçi: gönderinin gerçekten yayında olduğunu API'den doğrular, hata/uyarıları bildirir."""
    warnings = []
    permalink = ""
    if media_id:
        try:
            r = requests.get(
                f"https://graph.facebook.com/v21.0/{media_id}",
                params={"fields": "id,permalink,media_type,timestamp", "access_token": IG_ACCESS_TOKEN},
                timeout=15,
            )
            if r.status_code == 200:
                info = r.json()
                permalink = info.get("permalink", "")
                if not info.get("id"):
                    warnings.append("API yanıtında media_id eksik")
            else:
                warnings.append(f"Canlı doğrulama HTTP {r.status_code}")
        except Exception as exc:
            warnings.append(f"Doğrulama bağlantı hatası: {exc}")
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


def publish_feed_post(image_url: str, caption: str):
    c_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media",
        data={"image_url": image_url, "caption": caption, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    creation_id = ig_check_response(c_resp, "post_create")["id"]
    wait_for_container(creation_id)
    p_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish",
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    pub_id = ig_check_response(p_resp, "post_publish").get("id", "")
    print("Spor gönderisi başarıyla yayınlandı.")
    editor_audit_published_post(pub_id, "IMAGE", caption)




def publish_carousel_post(image_urls: list[str], caption: str):
    """Birden fazla görseli Instagram Carousel (çoklu fotoğraf) gönderisi olarak yayınlar."""
    child_ids = []
    for url in image_urls[:10]:
        c_resp = requests.post(
            f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media",
            data={"image_url": url, "is_carousel_item": "true", "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        )
        cid = ig_check_response(c_resp, "carousel_item")["id"]
        wait_for_container(cid)
        child_ids.append(cid)

    p_create = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media",
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": sanitize_and_validate_caption(caption),
            "access_token": IG_ACCESS_TOKEN,
        },
        timeout=30,
    )
    parent_id = ig_check_response(p_create, "carousel_create")["id"]
    wait_for_container(parent_id)
    p_pub = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish",
        data={"creation_id": parent_id, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    pub_id = ig_check_response(p_pub, "carousel_publish").get("id", "")
    print(f"Carousel ({len(child_ids)} slayt) başarıyla yayınlandı.")
    editor_audit_published_post(pub_id, "CAROUSEL_ALBUM", caption)


def publish_story(image_url: str):
    c_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media",
        data={"image_url": image_url, "media_type": "STORIES", "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    creation_id = ig_check_response(c_resp, "story_create")["id"]
    wait_for_container(creation_id)
    p_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish",
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    pub_id = ig_check_response(p_resp, "story_publish").get("id", "")
    print("Spor Story başarıyla yayınlandı.")
    editor_audit_published_post(pub_id, "STORIES")


def publish_reel(video_url: str, caption: str):
    c_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "thumb_offset": "500",
            "access_token": IG_ACCESS_TOKEN,
        },
        timeout=30,
    )
    creation_id = ig_check_response(c_resp, "reel_create")["id"]
    wait_for_container(creation_id)
    p_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish",
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    pub_id = ig_check_response(p_resp, "reel_publish").get("id", "")
    print("Spor Reels başarıyla yayınlandı.")
    editor_audit_published_post(pub_id, "REELS", caption)


def push_reel_to_github():
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "github-actions[bot]@users.noreply.github.com"], check=True)
    subprocess.run(["git", "add", str(OUTPUT_REEL)], check=True)
    diff = subprocess.run(["git", "diff", "--staged", "--quiet"])
    if diff.returncode != 0:
        subprocess.run(["git", "commit", "-m", "chore: update latest sports reel video"], check=True)
        subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], check=False)
        subprocess.run(["git", "push"], check=True)
        time.sleep(15)


def main():
    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        print("IG_USER_ID veya IG_ACCESS_TOKEN eksik.")
        sys.exit(1)

    now_tr = datetime.now(TR_TZ)
    date_str = now_tr.strftime("%d.%m.%Y • %H:%M TSİ")
    if FORCE_MODE in ("reel", "post", "story", "breaking"):
        mode = FORCE_MODE
    elif now_tr.hour in (8, 10, 12, 16, 21, 0):
        mode = "story"
    elif now_tr.hour in (1, 9, 13, 15, 17, 20, 23):
        mode = "post"
    else:
        mode = "reel"

    data = load_posted()
    if not SKIP_JITTER and not check_safety_limits(data, mode, now_tr):
        write_step_summary("ATLANDI", f"{mode.upper()} günlük limiti doldu")
        return

    if not SKIP_JITTER and mode != "breaking":
        delay = random.randint(45, 150)
        print(f"Doğal zamanlama gecikmesi: {delay} saniye bekleniyor...")
        time.sleep(delay)

    today_key = now_tr.strftime("%Y-%m-%d")
    data["daily_counts"].setdefault(today_key, {"reels": 0, "posts": 0, "stories": 0, "breaking": 0})

    # Özel spor kartları (Tarihte Bugün, Hafta Sonu Rehberi, Maç Günü, Puan Durumu, Efsaneler, NBA, Gün Sonu Skorları)
    if mode in ("post", "story"):
        if try_special_post_or_story(mode, now_tr, data, date_str):
            return
    if mode in ("breaking", "post", "story"):
        if try_instant_big_club_score_card(now_tr, data, date_str):
            return
        if try_big_club_matchday_card(now_tr, data, date_str):
            return

    candidates = fetch_candidate_news(set(data["urls"]))
    if not candidates:
        print("Paylaşılacak yeni ve doğrulanmış spor haberi bulunamadı.")
        write_step_summary("BOŞ", "Yeni spor haberi bulunamadı")
        return

    if mode == "breaking":
        b_article, is_major = pick_breaking_article(candidates)
        if b_article:
            b_article["summary"] = enrich_summary_from_url(b_article["link"], b_article["summary"])
            if not verify_sports_relevance(b_article):
                b_article = None
        if not b_article:
            print("Son 25 dakikada kritik Son Dakika spor haberi yok. Sessizce çıkılıyor.")
            write_step_summary("SON DAKİKA YOK", "Son 25 dakikada kritik spor haberi yok")
            return

        b_bg = ARTICLE_BG_IMG if fetch_article_image_with_backup(b_article, ARTICLE_BG_IMG, candidates) else None
        build_single_story_image(b_article, date_str, is_breaking=True, bg_image=b_bg)
        s_url = upload_to_imgbb(STORY_IMAGE)
        publish_story(s_url)

        if is_major:
            build_feed_post_image(
                b_article["category"], b_article["title"], b_article["summary"], b_article["source"], date_str, is_breaking=True, bg_image=b_bg
            )
            p_url = upload_to_imgbb(POST_IMAGE)
            publish_feed_post(p_url, build_caption(b_article, is_breaking=True))

        data["urls"].append(b_article["link"])
        record_recent_topic(data, b_article["title"])
        data["today_items"].append({
            "category": b_article["category"],
            "source": b_article["source"],
            "title": b_article["title"],
        })
        data["daily_counts"][today_key]["breaking"] = data["daily_counts"][today_key].get("breaking", 0) + 1
        data["last_breaking_iso"] = now_tr.isoformat()
        data["last_source"] = b_article["source"]
        data["last_category"] = b_article["category"]
        save_posted(data)
        write_step_summary("SON DAKİKA", b_article["title"], f"{b_article['category']} • {b_article['source']}")
        return

    article = pick_verified_article(candidates, data.get("last_source", ""), data.get("last_category", ""), data.get("today_items", []), data.get("recent_topics", []))
    if not article:
        print("Doğrulamadan geçen uygun spor haberi bulunamadı.")
        write_step_summary("BOŞ", "Doğrulamadan geçen spor haberi bulunamadı")
        return

    if mode == "story":
        if now_tr.hour in (0, 23) and data["today_items"]:
            build_story_image(data["today_items"], article, date_str)
            summary_title = "GÜNÜN SPOR ÖZETİ"
        else:
            art_bg = ARTICLE_BG_IMG if fetch_article_image_with_backup(article, ARTICLE_BG_IMG, candidates) else None
            build_single_story_image(article, date_str, bg_image=art_bg)
            summary_title = article["title"]
            data["urls"].append(article["link"])
            record_recent_topic(data, article["title"])
            data["today_items"].append({
                "category": article["category"],
                "source": article["source"],
                "title": article["title"],
            })
            data["last_source"] = article["source"]
            data["last_category"] = article["category"]
        img_url = upload_to_imgbb(STORY_IMAGE)
        publish_story(img_url)
        data["daily_counts"][today_key]["stories"] = data["daily_counts"][today_key].get("stories", 0) + 1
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
            next_pool = [c for c in candidates if c.get("link") not in tried_links]
            chosen_post = pick_verified_article(next_pool, data.get("last_source", ""), data.get("last_category", ""), data.get("today_items", []), data.get("recent_topics", [])) if next_pool else None
        if not ok_ed:
            write_step_summary("EDİTÖR REDDİ", "Uygun haber bulunamadı", ed_reason)
            return
        art_bg = ARTICLE_BG_IMG if fetch_article_image_with_backup(article, ARTICLE_BG_IMG, candidates) else None
        build_feed_post_image(article["category"], article["title"], article["summary"], article["source"], date_str, bg_image=art_bg)
        img_url = upload_to_imgbb(POST_IMAGE)
        print(f"Kontrol editörü onayı [POST]: {ed_reason}")
        publish_feed_post(img_url, caption)
        data["urls"].append(article["link"])
        record_recent_topic(data, article["title"])
        data["today_items"].append({
            "category": article["category"],
            "source": article["source"],
            "title": article["title"],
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
        caption = build_caption(chosen_reel)
        ok_ed, caption, ed_reason = editorial_review_before_publish(chosen_reel, caption, is_breaking=False, content_kind="news")
        if ok_ed:
            article = chosen_reel
            break
        print(f"Editör yönlendirmesi [REEL] reddetti ({ed_reason}), sıradaki haber deneniyor: {chosen_reel.get('title','')[:60]}")
        next_pool = [c for c in candidates if c.get("link") not in tried_reel_links]
        chosen_reel = pick_verified_article(next_pool, data.get("last_source", ""), data.get("last_category", ""), data.get("today_items", []), data.get("recent_topics", [])) if next_pool else None
    if not ok_ed:
        write_step_summary("EDİTÖR REDDİ", "Uygun haber bulunamadı", ed_reason)
        return

    build_reel_video(article, date_str, backup_articles=candidates)
    push_reel_to_github()

    video_url = f"https://raw.githubusercontent.com/{GITHUB_REPOSITORY}/main/{OUTPUT_REEL.name}?t={int(time.time())}"
    print(f"Kontrol editörü onayı [REEL]: {ed_reason}")

    publish_reel(video_url, caption)

    data["urls"].append(article["link"])
    record_recent_topic(data, article["title"])
    data["today_items"].append({
        "category": article["category"],
        "source": article["source"],
        "title": article["title"],
    })
    data["daily_counts"][today_key]["reels"] = data["daily_counts"][today_key].get("reels", 0) + 1
    data["last_post_iso"] = now_tr.isoformat()
    data["last_source"] = article["source"]
    data["last_category"] = article["category"]
    save_posted(data)
    write_step_summary("REEL", article["title"], f"{article['category']} • {article['source']}")


if __name__ == "__main__":
    main()