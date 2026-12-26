# -*- coding: utf-8 -*-
"""
Manşet Ötesi 7-Ajan Yönetim Kurulu Paketi (28 Onaylı Özellik)
- Deniz (Görsel): güvenli alt alan sabiti, skor rozeti tespiti/metni, kategori/derbi renk kilidi, yedek görsel havuz seçici
- Kerem (İçerik & Teyit): 2 kaynak çapraz teyit, bayat pubDate filtresi, kategori/kulüp denge kotası, rakam/skor tutarlılık denetimi
- Ece (Dil & Açıklama): clickbait başlık açıcı, tek satır 'Neden Önemli?', isim/kurum standart sözlüğü, dinamik 5'li hashtag seçici
- Kaan (Yayın Kurulu): iki sayfa arası konu sınırı, haftalık performans raporu, 09:00 editör ajandası, 'GELİŞME' devam haberi etiketi
- Mert (Canlı Yayın): 5. dk sağlık kontrolü, Reels kapak oranı/boş kare kontrolü, hashtag görünürlük doğrulaması, gece sıfır erişim anomali kontrolü
- Selin (Kalite): düzeltme/ek bilgi ilk yorum şablonu, sık sorulan soru yanıtlayıcı, tekrarlı spam kara listesi, haftalık hata günlüğü
- Barış (Kriz): kaynak bazlı 6 saatlik geçici susturma, 15 dk güvenli yeniden deneme kuyruğu, Telegram hızlı komut rehberi, 24s 403 ısı göstergesi
"""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import takim_logo

TR_TZ = timezone(timedelta(hours=3))

# ==========================================================
# 1. DENİZ — GÖRSEL VE ESTETİK
# ==========================================================
GRID_SAFE_BOTTOM_MARGIN_PX = 165  # İzlenme/beğeni ikonlarının 'Kaynak' yazısına binmemesi için güvenli alt boşluk

CATEGORY_COLOR_LOCK: dict[str, tuple[int, int, int]] = {
    "SON DAKİKA": (220, 38, 38),
    "GÜNDEM": (220, 38, 38),
    "EKONOMİ": (16, 185, 129),
    "TEKNOLOJİ": (59, 130, 246),
    "DÜNYA": (139, 92, 246),
    "FUTBOL": (16, 185, 129),
    "BASKETBOL": (245, 158, 11),
    "SÜPER LİG": (16, 185, 129),
    "1. LİG": (249, 115, 22),
    "EUROLEAGUE": (245, 158, 11),
    "RESMİ TRANSFER": (234, 179, 8),
}

TEAM_COLORS: dict[str, tuple[int, int, int]] = {
    "galatasaray": (234, 179, 8),
    "fenerbahçe": (59, 130, 246),
    "fenerbahce": (59, 130, 246),
    "beşiktaş": (226, 232, 240),
    "besiktas": (226, 232, 240),
    "trabzonspor": (153, 27, 27),
    "başakşehir": (249, 115, 22),
    "inter": (37, 99, 235),
    "milan": (220, 38, 38),
    "real madrid": (241, 245, 249),
    "barcelona": (185, 28, 28),
    "liverpool": (220, 38, 38),
    "bayern": (220, 38, 38),
}


def get_safe_bottom_y(height: int = 1350) -> int:
    """Profil ızgarasındaki alt ikonların 'Kaynak' satırını kapatmaması için güvenli y koordinatı."""
    return max(200, int(height - GRID_SAFE_BOTTOM_MARGIN_PX))


def extract_score_badge_text(title: str, summary: str = "") -> str:
    """Maç sonucu haberlerinde fotoğraf üstüne basılacak net skor rozeti (ör. 'LECCE 1 - 5 INTER')."""
    txt = f"{title or ''} {summary or ''}"
    m = re.search(
        r"\b([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ\s]{2,18})\s+(\d{1,3})\s*[-:]\s*(\d{1,3})\s+([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ\s]{2,18})\b",
        txt,
    )
    if m:
        t1, s1, s2, t2 = m.group(1).strip(), m.group(2), m.group(3), m.group(4).strip()
        return f"{t1.upper()} {s1} - {s2} {t2.upper()}"
    return ""


def get_locked_palette(category: str, title: str = "") -> tuple[tuple[int, int, int], tuple[int, int, int] | None]:
    """Sabit kategori rengi + derbi/büyük maçta ikinci takım mikro çerçeve rengi."""
    low = takim_logo.without_person_names(title).lower()
    matched = [col for name, col in TEAM_COLORS.items() if name in low]
    if len(matched) >= 2:
        return matched[0], matched[1]
    base = CATEGORY_COLOR_LOCK.get((category or "").upper().strip(), (16, 185, 129))
    return base, (matched[0] if matched else None)


def select_clean_fallback_theme(category: str, page_kind: str = "news") -> str:
    """Kaynak foto bozuksa seçilecek temiz HD arka plan tema anahtarı."""
    cat = (category or "").upper()
    if page_kind == "sport":
        if "BASKET" in cat or "EUROLEAGUE" in cat or "NBA" in cat:
            return "court_dark"
        if "TRANSFER" in cat:
            return "transfer_gold"
        return "stadium_night"
    if "EKONOM" in cat:
        return "finance_dark"
    if "TEKNO" in cat:
        return "tech_blue"
    if "DÜNYA" in cat:
        return "world_slate"
    return "breaking_dark"


# ==========================================================
# 2. KEREM — İÇERİK VE TEYİT
# ==========================================================
CRITICAL_CLAIM_WORDS = (
    "istifa", "görevden alındı", "kap'a bildir", "resmi açıklama", "imzaladı",
    "zam geldi", "asgari ücret", "faiz kararı", "atandı", "tutuklandı",
)


def _norm_tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zçğıöşü0-9]{4,}", (text or "").lower()) if w not in {"icin", "gibi", "daha", "sonra", "olarak", "kadar", "büyük", "yeni"}}


def cross_check_two_sources(candidate: dict, pool: list[dict], window_hours: int = 2) -> tuple[bool, str]:
    """Kritik iddialarda son 2 saatteki başka bir kaynaktan teyit arar."""
    title = str(candidate.get("title", ""))
    low = title.lower()
    if not any(k in low for k in CRITICAL_CLAIM_WORDS):
        return True, "standart_haber"
    src_a = str(candidate.get("source", "")).lower().strip()
    toks_a = _norm_tokens(f"{title} {candidate.get('summary', '')}")
    now_ts = time.time()
    for other in pool or []:
        src_b = str(other.get("source", "")).lower().strip()
        if not src_b or src_b == src_a:
            continue
        ts_b = float(other.get("ts", now_ts))
        if abs(now_ts - ts_b) > window_hours * 3600:
            continue
        toks_b = _norm_tokens(f"{other.get('title', '')} {other.get('summary', '')}")
        if len(toks_a & toks_b) >= 3:
            return True, f"2_kaynak_teyitli:{src_b}"
    return False, "tek_kaynak_kritik_iddia"


def is_stale_article(pub_dt: datetime | None, max_age_hours: int = 18) -> bool:
    """Bayat / dünün haberi kontrolü."""
    if not pub_dt:
        return False
    now = datetime.now(TR_TZ)
    dt = pub_dt if pub_dt.tzinfo else pub_dt.replace(tzinfo=TR_TZ)
    return (now - dt).total_seconds() > max_age_hours * 3600


def should_balance_club_or_category(candidate: dict, recent_items: list[dict], max_consecutive: int = 2) -> bool:
    """Art arda aynı kulüp veya kategori yoğunluğunu dengeler."""
    if not recent_items:
        return True
    last_n = recent_items[-max_consecutive:]
    cat = str(candidate.get("category", "")).upper()
    if len(last_n) == max_consecutive and all(str(x.get("category", "")).upper() == cat for x in last_n):
        return False
    title_l = str(candidate.get("title", "")).lower()
    for club in ("fenerbahçe", "galatasaray", "beşiktaş", "trabzonspor"):
        if club in title_l and len(last_n) == max_consecutive and all(club in str(x.get("title", "")).lower() for x in last_n):
            return False
    return True


def verify_score_diff_consistency(title: str, summary: str = "") -> tuple[bool, str]:
    """Başlık/özetteki skor farkı ile 'X sayılık galibiyet/yenilgi' ifadesini kontrol eder."""
    txt = f"{title or ''} {summary or ''}"
    m_score = re.search(r"\b(\d{1,3})\s*[-:]\s*(\d{1,3})\b", txt)
    m_diff = re.search(r"\b(\d{1,2})\s+sayılık\s+(?:fark|yenilgi|galibiyet)", txt, re.IGNORECASE)
    if m_score and m_diff:
        real_diff = abs(int(m_score.group(1)) - int(m_score.group(2)))
        claimed = int(m_diff.group(1))
        if real_diff != claimed:
            return False, f"skor_fark_uyumsuz: gercek={real_diff}, yazilan={claimed}"
    return True, "ok"


# ==========================================================
# 3. ECE — DİL VE AÇIKLAMA
# ==========================================================
ENTITY_NORMALIZE_MAP = {
    r"\bRal (?=Betis\b|Madrid\b)": "Real ",
    r"\bİnter\b": "Inter",
    r"\bEuroleague\b": "EuroLeague",
    r"\beuroleague\b": "EuroLeague",
    r"\bFenerbahce\b": "Fenerbahçe",
    r"\bBesiktas\b": "Beşiktaş",
    r"\bKasimpasa\b": "Kasımpaşa",
    r"\bBasaksehir\b": "Başakşehir",
}

CLICKBAIT_HEADLINE_PREFIXES = (
    r"^['\"“]?[A-ZÇĞİÖŞÜa-zçğıöşü\s]{3,32}!['\"”]?\s*",
    r"^(?:Görenler\s+şaşırdı|İşte\s+o\s+isim|Böylesini\s+görmedim|Şok\s+gelişme|Flaş\s+karar)\s*[:!\-]\s*",
)


def normalize_turkish_entities(text: str) -> str:
    t = text or ""
    for pat, rep in ENTITY_NORMALIZE_MAP.items():
        t = re.sub(pat, rep, t)
    return t


def declutter_clickbait_title(title: str) -> str:
    t = normalize_turkish_entities((title or "").strip())
    for pat in CLICKBAIT_HEADLINE_PREFIXES:
        new_t = re.sub(pat, "", t, flags=re.IGNORECASE).strip()
        if len(new_t) >= 24:
            t = new_t
    return t


def build_why_it_matters_line(category: str, title: str, summary: str = "") -> str:
    low = f"{category} {title} {summary}".lower()
    if any(k in low for k in ("faiz", "tcmb", "enflasyon", "dolar", "altın", "euro", "kredi")):
        return "Neden önemli? Borçlanma maliyetleri, mevduat getirileri ve piyasa fiyatlamaları doğrudan etkilenebilir."
    if any(k in low for k in ("asgari ücret", "zam", "vergi", "fatura", "maaş", "emekli")):
        return "Neden önemli? Hanehalkı bütçesi ve yıl içi alım gücü açısından belirleyici olabilir."
    if any(k in low for k in ("yapay zeka", "apple", "google", "samsung", "siber", "güncelleme")):
        return "Neden önemli? Günlük cihaz kullanımı ve sektördeki rekabet dengesi açısından kritik bir gelişme."
    return ""


def build_dynamic_hashtags(category: str, title: str, summary: str = "", page_kind: str = "sport", limit: int = 5) -> list[str]:
    """Serie A maçına #süperlig koymayan, habere özel 5'li etiket seçici."""
    low = f"{category} {title} {summary}".lower()
    tags: list[str] = []
    kw_tags = [
        ("fenerbahçe", "#fenerbahçe"), ("galatasaray", "#galatasaray"), ("beşiktaş", "#beşiktaş"),
        ("trabzonspor", "#trabzonspor"), ("euroleague", "#euroleague"), ("kızılyıldız", "#kızılyıldız"),
        ("nba", "#nba"), ("inter", "#inter"), ("lecce", "#lecce"), ("serie a", "#seriea"),
        ("premier lig", "#premierlig"), ("la liga", "#laliga"), ("bundesliga", "#bundesliga"),
        ("süper lig", "#süperlig"), ("şampiyonlar ligi", "#şampiyonlarligi"),
        ("transfer", "#transfer"), ("ekonomi", "#ekonomi"), ("altın", "#altın"),
        ("dolar", "#dolar"), ("teknoloji", "#teknoloji"), ("yapay zeka", "#yapayzeka"),
        ("türkiye", "#türkiye"),
    ]
    for kw, tag in kw_tags:
        if kw in low and tag not in tags:
            tags.append(tag)
    if page_kind == "sport":
        for fallback in ("#spor", "#gündem", "#maçözeti"):
            if len(tags) < limit and fallback not in tags:
                tags.append(fallback)
    else:
        for fallback in ("#gündem", "#haber", "#sondakika"):
            if len(tags) < limit and fallback not in tags:
                tags.append(fallback)
    return tags[:limit]


# ==========================================================
# 4. KAAN — YAYIN KURULU
# ==========================================================
SPORTS_ONLY_RE = re.compile(
    r"\b(?:süper lig|euroleague|nba|maç sonucu|derbi|fenerbahçe|galatasaray|beşiktaş|trabzonspor|serie a|la liga|bundesliga|premier lig)\b",
    re.IGNORECASE,
)


def check_page_boundary(page_kind: str, title: str, summary: str = "") -> tuple[bool, str]:
    """İki sayfa arası konu sınırı (çapraz kaçak kilidi)."""
    txt = f"{title or ''} {summary or ''}"
    is_sport = bool(SPORTS_ONLY_RE.search(txt))
    if page_kind == "news" and is_sport:
        return False, "spor_haberi_haber_sayfasina_sizdi->mansetotesispor"
    return True, "ok"


def detect_followup_development(title: str, recent_titles: list[str]) -> str:
    """Aynı gün sabah paylaşılan konunun akşam yeni gelişmesini 'GELİŞME' etiketiyle işaretler."""
    low = (title or "").lower()
    if not any(k in low for k in ("yeni gelişme", "açıkladı", "karar çıktı", "resmileşti", "son durum", "güncellendi")):
        return ""
    toks = _norm_tokens(title)
    for prev in recent_titles or []:
        if len(toks & _norm_tokens(prev)) >= 2:
            return "GELİŞME"
    return ""


def build_morning_agenda_message(page_name: str, items: list[str]) -> str:
    lines = [f"🗓️ {page_name} • Sabah Editör Ajandası (09:00 TSİ)"]
    for i, it in enumerate((items or [])[:6], 1):
        lines.append(f"{i}. {it}")
    return "\n".join(lines)


def build_weekly_performance_report(metrics: list[dict]) -> str:
    if not metrics:
        return "📊 Haftalık Performans: Henüz yeterli veri birikmedi."
    by_hour: Counter[int] = Counter()
    for m in metrics:
        by_hour[int(m.get("hour", 12))] += int(m.get("score", 1))
    top_hours = ", ".join(f"{h:02d}:00" for h, _ in by_hour.most_common(3))
    return f"📊 Haftalık Performans Özeti\n• En verimli saatler: {top_hours}\n• İncelenen gönderi: {len(metrics)}"


# ==========================================================
# 5. MERT — CANLI YAYIN DENETİMİ
# ==========================================================
def build_post_publish_check_state(media_id: str, caption: str, is_reel: bool = False) -> dict[str, Any]:
    return {
        "media_id": str(media_id or ""),
        "published_ts": time.time(),
        "check_after_ts": time.time() + 300,  # 5. dakika sağlık kontrolü
        "is_reel": bool(is_reel),
        "hashtag_ok": "#" in (caption or "") and "\n#" in f"\n{caption or ''}",
        "checked": False,
    }


def check_reel_cover_dimensions(width: int, height: int) -> tuple[bool, str]:
    if width < 720 or height < 720:
        return False, f"dusuk_kapak_boyutu={width}x{height}"
    return True, "ok"


def detect_night_zero_reach(published_hour: int, reach: int, age_hours: float) -> bool:
    return (0 <= published_hour <= 6) and age_hours >= 2.0 and int(reach or 0) == 0


# ==========================================================
# 6. SELİN — KALİTE VE DÜZELTME
# ==========================================================
SPAM_BLACKLIST_WORDS = ("bahis", "iddaa kupon", "kazanç linki", "dm atın", "t.me/", "bit.ly/", "casino", "bonus ver")


def build_correction_comment(note: str) -> str:
    clean = (note or "").strip()
    return f"📌 Ek Bilgi / Düzeltme: {clean}" if clean else ""


def answer_follower_question(comment_text: str, title: str, summary: str = "") -> str:
    low = (comment_text or "").lower()
    if any(k in low for k in ("kaç kaç", "skor ne", "maç sonucu")):
        badge = extract_score_badge_text(title, summary)
        if badge:
            return f"Maç sonucu: {badge}"
    if "hangi kanal" in low:
        m = re.search(r"(beIN Sports|S Sport|TRT Spor|TRT 1|tabii|Exxen|A Spor|TV8)", f"{title} {summary}", re.IGNORECASE)
        if m:
            return f"Yayın kanalı: {m.group(1)}"
    return ""


def is_blacklisted_spam_comment(comment_text: str, extra_blacklist: set[str] | None = None) -> bool:
    low = (comment_text or "").lower()
    words = set(SPAM_BLACKLIST_WORDS) | {w.lower() for w in (extra_blacklist or set())}
    return any(w in low for w in words)


def summarize_weekly_error_log(events: list[dict]) -> str:
    if not events:
        return "✅ Haftalık Hata Günlüğü: Kaydedilen kritik hata yok."
    by_src = Counter(str(e.get("source", "bilinmiyor")) for e in events)
    top = ", ".join(f"{k} ({v})" for k, v in by_src.most_common(3))
    return f"🛠️ Haftalık Hata Günlüğü ({len(events)} kayıt)\n• En çok sorun üreten kaynaklar: {top}"


# ==========================================================
# 7. BARIŞ — KRİZ VE YENİDEN YAYIN
# ==========================================================
class OpsHealthTracker:
    """Kaynak bazlı geçici susturma, 15 dk güvenli kuyruk ve 24s 403 ısı göstergesi."""

    def __init__(self, state_path: Path | None = None):
        self.state_path = state_path
        self.state: dict[str, Any] = {
            "source_strikes": {},
            "muted_until": {},
            "retry_queue": [],
            "rate_limit_403_ts": [],
            "error_log": [],
        }
        if state_path and state_path.exists():
            try:
                loaded = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.state.update(loaded)
            except Exception:
                pass

    def _save(self) -> None:
        if not self.state_path:
            return
        try:
            self.state_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def record_source_error(self, source: str, reason: str = "") -> bool:
        """Üst üste 3 hatada kaynağı 6 saat susturur."""
        key = (source or "").strip().lower()
        if not key:
            return False
        strikes = self.state["source_strikes"].get(key, 0) + 1
        self.state["source_strikes"][key] = strikes
        self.state["error_log"].append({"ts": time.time(), "source": source, "reason": reason})
        self.state["error_log"] = self.state["error_log"][-200:]
        muted = False
        if strikes >= 3:
            self.state["muted_until"][key] = time.time() + 6 * 3600
            self.state["source_strikes"][key] = 0
            muted = True
        self._save()
        return muted

    def is_source_muted(self, source: str) -> bool:
        key = (source or "").strip().lower()
        until = float(self.state["muted_until"].get(key, 0))
        return time.time() < until

    def enqueue_retry(self, item: dict, delay_minutes: int = 15) -> None:
        self.state["retry_queue"].append({
            "due_ts": time.time() + delay_minutes * 60,
            "item": item,
            "attempts": int(item.get("_retry_attempts", 0)) + 1,
        })
        self.state["retry_queue"] = self.state["retry_queue"][-20:]
        self._save()

    def pop_due_retries(self) -> list[dict]:
        now = time.time()
        due, pending = [], []
        for entry in self.state.get("retry_queue", []):
            if float(entry.get("due_ts", 0)) <= now and int(entry.get("attempts", 1)) <= 1:
                due.append(entry["item"])
            elif float(entry.get("due_ts", 0)) > now:
                pending.append(entry)
        self.state["retry_queue"] = pending
        self._save()
        return due

    def record_403(self) -> int:
        cutoff = time.time() - 86400
        arr = [t for t in self.state.get("rate_limit_403_ts", []) if t >= cutoff]
        arr.append(time.time())
        self.state["rate_limit_403_ts"] = arr
        self._save()
        return len(arr)

    def count_403_24h(self) -> int:
        cutoff = time.time() - 86400
        return sum(1 for t in self.state.get("rate_limit_403_ts", []) if t >= cutoff)


def format_telegram_quick_alert(message: str, page_kind: str = "spor", count_403_24h: int = 0) -> str:
    cmd = f"/calistir {page_kind} post"
    return (
        f"{message}\n"
        f"• Son 24s 403 sayacı: {count_403_24h}\n"
        f"• Hızlı komutlar: /durum | /son | {cmd}"
    )
