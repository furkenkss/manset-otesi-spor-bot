# -*- coding: utf-8 -*-
"""
Manşet Ötesi 7-Ajan Büyüme Paketi v2 (28 Yeni Büyüme Özelliği)
- Deniz: kaydetmelik 5'li özet kart, carousel kanca/kaydır etiketi, DM paylaşım kartı şablonu, 3'lü ızgara ritmi
- Kerem: trend önceliklendirme skoru, dün-bugün/kıyas metni, maç önü 3 kritik istatistik, Avrupa'daki Türk yıldızlar filtresi
- Ece: 2 seçenekli yorum tetikleyici, paylaşım/etiketleme kancası, Reels ilk 2sn kanca, bio & sabit gönderi metinleri
- Kaan: cross-promo Story metni, Collab paylaşım adayı tespiti, altın saat format eşleştirici, haftalık top-5 özeti
- Mert: ilk 30 dk ivme alarmı, izlenme-takipçi dönüşüm oranı, sektör gündem boşluğu kontrolü, sabit gönderi yenileme uyarısı
- Selin: yorum mini anket sorusu, kardeş sayfa yönlendirme yanıtı, Highlight albüm önerici, okunabilirlik skoru
- Barış: breaking burst planı, 403 sonrası önemli haber kaydırma kuyruğu, etkileşim düşüşü erken uyarısı, haftalık büyüme panosu
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TR_TZ = timezone(timedelta(hours=3))

# ==========================================================
# 1. DENİZ — GÖRSEL VE ESTETİK BÜYÜME
# ==========================================================
GRID_RHYTHM_SEQUENCE = ("photo_lead", "data_card", "clean_headline")


def build_saveable_five_point_card(title: str, points: list[str]) -> dict[str, Any]:
    clean_pts = [re.sub(r"\s+", " ", p).strip() for p in (points or []) if p and p.strip()][:5]
    return {
        "kind": "saveable_infographic",
        "title": (title or "").strip(),
        "badge": "KAYDETMELİK ÖZET",
        "points": clean_pts,
        "footer": "Kaydet ve arkadaşına gönder",
    }


def format_carousel_hook_slide(slide_index: int, total_slides: int, hook_text: str) -> dict[str, Any]:
    idx = max(1, int(slide_index))
    tot = max(idx, int(total_slides))
    return {
        "badge": f"{idx}/{tot} • Kaydır →" if idx < tot else f"{idx}/{tot} • Son",
        "headline": (hook_text or "").strip(),
    }


def is_dm_shareable_topic(title: str, summary: str = "") -> bool:
    low = f"{title} {summary}".lower()
    return any(
        k in low
        for k in (
            "rekor", "zirve", "zam", "indirim", "tatil", "hava durumu",
            "kar", "yağış", "asgari ücret", "altın", "dolar", "derbi", "şok", "farklı",
        )
    )


def next_grid_rhythm_slot(post_count: int) -> str:
    return GRID_RHYTHM_SEQUENCE[int(post_count) % len(GRID_RHYTHM_SEQUENCE)]


# ==========================================================
# 2. KEREM — İÇERİK VE TEYİT BÜYÜME
# ==========================================================
TURKISH_STARS_EU = (
    "arda güler", "hakan çalhanoğlu", "kenan yıldız", "alperen şengün",
    "kerem aktürkoğlu", "orkun kökçü", "ferdi kadıoğlu", "barış alper",
    "merih demiral", "çağlar söyüncü", "semih kılıçsoy", "can uzun",
)


def compute_trend_priority_bonus(title: str, trend_terms: list[str] | None = None) -> int:
    if not trend_terms:
        return 0
    low = (title or "").lower()
    hits = sum(1 for t in trend_terms if t and t.lower() in low)
    return min(hits * 4, 12)


def build_delta_comparison_line(label: str, prev_val: float, curr_val: float, unit: str = "TL") -> str:
    if prev_val <= 0:
        return ""
    pct = ((curr_val - prev_val) / prev_val) * 100.0
    sign = "+" if pct >= 0 else ""
    return f"{label}: önceki {prev_val:.2f} {unit} → bugün {curr_val:.2f} {unit} ({sign}%{pct:.1f})"


def build_pre_match_three_stats(home: str, away: str, stats: list[str]) -> dict[str, Any]:
    clean = [s.strip() for s in (stats or []) if s and s.strip()][:3]
    return {
        "kind": "pre_match_stats",
        "title": f"{home} - {away} | Maç Önü 3 Kritik İstatistik",
        "bullets": clean,
    }


def is_turkish_star_abroad(title: str, summary: str = "") -> bool:
    low = f"{title} {summary}".lower()
    return any(name in low for name in TURKISH_STARS_EU)


# ==========================================================
# 3. ECE — DİL VE AÇIKLAMA BÜYÜME
# ==========================================================
def build_binary_comment_prompt(category: str, title: str, summary: str = "") -> str:
    low = f"{category} {title} {summary}".lower()
    if any(k in low for k in ("eleştiri", "eleştirdi", "yorumcu", "açıkladı", "dedi", "tepki")):
        return "Sizce haklı mı?\nA) Haklı  B) Abarttı"
    if any(k in low for k in ("transfer", "imza", "bonservis")):
        return "Bu hamle doğru mu?\nA) Çok iyi hamle  B) Riskli"
    if any(k in low for k in ("zam", "faiz", "ekonomi", "altın", "dolar")):
        return "Piyasa sizce nasıl devam eder?\nA) Yükseliş  B) Denge/Düşüş"
    if any(k in low for k in ("maç", "galip", "yenildi", "derbi", "mağlup")):
        return "Sonuç sizce sürpriz mi?\nA) Sürpriz  B) Beklenen sonuç"
    return "Sizce bu karar doğru mu?\nA) Evet  B) Hayır"


def build_share_tag_hook(title: str, summary: str = "") -> str:
    low = f"{title} {summary}".lower()
    if any(k in low for k in ("derbi", "maç", "saat kaçta", "hangi kanal")):
        return "Maçı izleyeceğin arkadaşına gönder."
    if any(k in low for k in ("hava durumu", "kar", "fırtına", "tatil", "zam")):
        return "Haberdar olması gereken arkadaşına gönder."
    return ""


def build_reel_two_second_hook(title: str, summary: str = "") -> str:
    txt = f"{title or ''} {summary or ''}"
    m_score = re.search(r"\b(\d{1,3}\s*[-:]\s*\d{1,3})\b", txt)
    if m_score:
        clean_t = re.sub(r"\s+", " ", (title or "").strip())[:58]
        return f"Skor {m_score.group(1)}: {clean_t}"
    words = (title or "").split()
    return " ".join(words[:9]).strip()


def get_optimized_profile_bios() -> dict[str, str]:
    return {
        "news": "Türkiye & dünya gündemi, ekonomi ve teknoloji — gürültüsüz, net özet.\nSpor haberleri ve skorlar: @mansetotesispor",
        "sport": "Süper Lig, Avrupa futbolu, EuroLeague ve NBA — net skor, hızlı özet.\nGenel gündem ve ekonomi: @manset.otesi",
    }


# ==========================================================
# 4. KAAN — YAYIN KURULU BÜYÜME
# ==========================================================
def build_cross_promo_story_text(from_page: str, highlight_title: str) -> str:
    if from_page == "news":
        return f"Günün öne çıkan spor gelişmesi @mansetotesispor'da:\n{highlight_title[:90]}"
    return f"Günün kritik gündem ve ekonomi özeti @manset.otesi'de:\n{highlight_title[:90]}"


def is_collab_candidate(title: str, summary: str = "") -> bool:
    low = f"{title} {summary}".lower()
    return any(k in low for k in ("milli takım", "olimpiyat", "stadyum", "uluslararası", "avrupa şampiyonu", "dünya kupası"))


def select_format_for_peak_hour(hour_tr: int | None = None) -> str:
    h = datetime.now(TR_TZ).hour if hour_tr is None else int(hour_tr)
    if h in (12, 13, 18, 19, 20, 21, 22):
        return "reel_or_carousel"
    return "post_or_story"


def build_weekly_top_five_digest(items: list[dict]) -> dict[str, Any]:
    ranked = sorted(items or [], key=lambda x: int(x.get("engagement", 0)), reverse=True)[:5]
    return {
        "kind": "weekly_top_5",
        "title": "Haftanın En Çok İlgi Gören 5 Başlığı",
        "items": [str(x.get("title", "")).strip() for x in ranked if x.get("title")],
    }


# ==========================================================
# 5. MERT — CANLI YAYIN BÜYÜME
# ==========================================================
def check_first_30min_momentum(reach_30m: int, avg_reach_30m: float, saves_30m: int = 0) -> tuple[bool, str]:
    baseline = max(1.0, float(avg_reach_30m or 1.0))
    if reach_30m >= baseline * 1.4 or saves_30m >= 10:
        return True, f"Bu gönderi ivme kazandı ({reach_30m} erişim / {saves_30m} kayıt) → Story'ye al!"
    return False, ""


def compute_follower_conversion_rate(new_follows: int, reach: int) -> float:
    return round((int(new_follows) / max(1, int(reach))) * 100.0, 2)


def find_missing_trending_topics(trend_terms: list[str], posted_titles: list[str]) -> list[str]:
    joined = " ".join((t or "").lower() for t in (posted_titles or []))
    return [tr for tr in (trend_terms or []) if tr and tr.lower() not in joined][:5]


def should_refresh_pinned_post(age_days: int, current_score: float, best_candidate_score: float) -> bool:
    return age_days >= 14 and best_candidate_score >= current_score * 1.25


# ==========================================================
# 6. SELİN — KALİTE VE ETKİLEŞİM BÜYÜME
# ==========================================================
HIGHLIGHT_ALBUMS = {
    "news": ("Son Dakika", "Ekonomi", "Teknoloji", "Dünya"),
    "sport": ("Skorlar", "Fikstür", "Süper Lig", "EuroLeague", "Transfer"),
}


def build_pinned_poll_comment(category: str, title: str, summary: str = "") -> str:
    return build_binary_comment_prompt(category, title, summary)


def suggest_sister_page_reply(comment_text: str, page_kind: str) -> str:
    low = (comment_text or "").lower()
    if page_kind == "news" and any(k in low for k in ("maç", "skor", "fenerbahçe", "galatasaray", "beşiktaş", "euroleague")):
        return "Spor skorları ve maç özetleri için kardeş sayfamız @mansetotesispor'a göz atabilirsiniz."
    if page_kind == "sport" and any(k in low for k in ("dolar", "altın", "ekonomi", "enflasyon", "siyaset", "faiz")):
        return "Ekonomi ve genel gündem özetleri için @manset.otesi sayfamızı takip edebilirsiniz."
    return ""


def suggest_highlight_album(page_kind: str, category: str) -> str:
    cat = (category or "").lower()
    if page_kind == "sport":
        if "fikstür" in cat or "program" in cat:
            return "Fikstür"
        if "transfer" in cat:
            return "Transfer"
        if "basket" in cat or "euroleague" in cat:
            return "EuroLeague"
        if "süper lig" in cat:
            return "Süper Lig"
        return "Skorlar"
    if "ekonom" in cat:
        return "Ekonomi"
    if "tekno" in cat:
        return "Teknoloji"
    if "dünya" in cat:
        return "Dünya"
    return "Son Dakika"


def compute_readability_score(text: str) -> int:
    """0-100 arası mobil okunabilirlik skoru (kısa cümle + kısa kelime = yüksek skor)."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return 0
    sentences = [s for s in re.split(r"[.!?]+", clean) if s.strip()]
    words = clean.split()
    avg_sent_len = len(words) / max(1, len(sentences))
    score = 100 - max(0, (avg_sent_len - 12) * 3)
    return int(max(10, min(100, round(score))))


# ==========================================================
# 7. BARIŞ — KRİZ VE BÜYÜME SÜREKLİLİĞİ
# ==========================================================
def build_breaking_burst_plan(title: str) -> list[dict[str, Any]]:
    """Büyük son dakikada 3 aşamalı hızlı yayın planı."""
    return [
        {"step": 1, "format": "breaking_post", "delay_min": 0, "title": title},
        {"step": 2, "format": "summary_card", "delay_min": 12, "title": f"Özet: {title}"},
        {"step": 3, "format": "story_poll", "delay_min": 25, "title": f"Sizce? {title[:60]}"},
    ]


class GrowthQueueTracker:
    """403'e takılan önemli haberleri bir sonraki pencereye taşır ve düşüş alarmı üretir."""

    def __init__(self, state_path: Path | None = None):
        self.state_path = state_path
        self.state: dict[str, Any] = {
            "deferred_important": [],
            "recent_reach": [],
            "weekly_stats": {"followers_gained": 0, "top_reel": "", "top_saved": "", "cross_promo_clicks": 0},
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

    def defer_important_on_403(self, item: dict) -> None:
        self.state["deferred_important"].append({"ts": time.time(), "item": item})
        self.state["deferred_important"] = self.state["deferred_important"][-10:]
        self._save()

    def pop_next_deferred(self) -> dict | None:
        arr = self.state.get("deferred_important", [])
        if not arr:
            return None
        entry = arr.pop(0)
        self._save()
        return entry.get("item")

    def check_reach_drop_alert(self, latest_reach: int, baseline_avg: float) -> tuple[bool, str]:
        arr = self.state.setdefault("recent_reach", [])
        arr.append(int(latest_reach))
        self.state["recent_reach"] = arr[-10:]
        self._save()
        if len(arr) >= 5 and baseline_avg > 0:
            last5_avg = sum(arr[-5:]) / 5.0
            if last5_avg < baseline_avg * 0.65:
                return True, "⚠️ Son 5 gönderide erişim düştü: format/kapak/hashtag rotasyonu öneriliyor."
        return False, ""

    def format_weekly_growth_dashboard(self, page_name: str) -> str:
        ws = self.state.get("weekly_stats", {})
        return (
            f"📈 {page_name} • Haftalık Büyüme Panosu\n"
            f"• Takipçi artışı: +{ws.get('followers_gained', 0)}\n"
            f"• En iyi Reels: {ws.get('top_reel', 'Henüz veri yok')}\n"
            f"• En çok kaydedilen: {ws.get('top_saved', 'Henüz veri yok')}\n"
            f"• Çapraz yönlendirme: {ws.get('cross_promo_clicks', 0)}"
        )
