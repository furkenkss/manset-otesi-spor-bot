"""Büyüme, Operasyon ve Gelişmiş İçerik Modülü (Token Uyarı, Görsel Tekrar Engeli dHash, Insights, Özel Seriler)."""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image


# ==========================================================
# 1. TOKEN BİTİŞ UYARISI (60 GÜNLÜK / KISA ÖMÜRLÜ TAKİP)
# ==========================================================
def check_token_expiry_warning(access_token: str, requests_mod=None, summary_cb=None) -> tuple[int | None, str]:
    """Meta Graph API debug_token ile kalan günü kontrol eder; <= 7 gün ise GitHub ::warning:: basar."""
    if not access_token or requests_mod is None:
        return None, "Token kontrolü atlandı"
    try:
        resp = requests_mod.get(
            "https://graph.facebook.com/v21.0/debug_token",
            params={"input_token": access_token, "access_token": access_token},
            timeout=15,
        )
        if getattr(resp, "status_code", 0) != 200:
            return None, f"Token kontrol HTTP {getattr(resp, 'status_code', '?')}"
        data = resp.json().get("data", {})
        exp = data.get("expires_at") or data.get("data_access_expires_at") or 0
        if not exp or exp == 0:
            return -1, "Token süresiz (long-lived / system user)"
        rem_days = (datetime.fromtimestamp(exp, tz=timezone.utc) - datetime.now(timezone.utc)).days
        msg = f"Token kalan süre: {rem_days} gün"
        if rem_days <= 7:
            print(f"::warning::Instagram access token bitmesine {rem_days} gün kaldı! Yenilemeyi unutma.")
        if callable(summary_cb):
            summary_cb("TOKEN KONTROLÜ", msg, "YENİLE!" if rem_days <= 7 else "OK")
        return rem_days, msg
    except Exception as exc:
        return None, f"Token kontrol uyarısı: {exc}"


# ==========================================================
# 2. GÖRSEL TEKRAR ENGELİ (64-BIT ALGISAL dHash)
# ==========================================================
def compute_image_dhash(img_path: Path, hash_size: int = 8) -> str:
    """Görselin 64-bit algısal parmak izini (dhash hex) üretir; boyut değişse bile aynı fotoğrafı tanır."""
    with Image.open(img_path) as im:
        small = im.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
        px = list(small.getdata())
        bits = 0
        for row in range(hash_size):
            row_off = row * (hash_size + 1)
            for col in range(hash_size):
                bits = (bits << 1) | (1 if px[row_off + col] > px[row_off + col + 1] else 0)
        return f"{bits:0{(hash_size * hash_size) // 4}x}"


def _hamming_hex(h1: str, h2: str) -> int:
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except Exception:
        return 64


def is_duplicate_image_dhash(img_path: Path, posted_data: dict, max_dist: int = 6, hours: int = 24) -> tuple[bool, str]:
    """Son 24 saat içinde benzer bir fotoğraf paylaşıldıysa True döner."""
    try:
        cur_hash = compute_image_dhash(img_path)
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        recent = [x for x in posted_data.get("recent_dhashes", []) if x.get("ts", "") >= cutoff]
        for entry in recent:
            if _hamming_hex(cur_hash, entry.get("hash", "")) <= max_dist:
                return True, cur_hash
        return False, cur_hash
    except Exception:
        return False, ""


def record_image_dhash(dhash_hex: str, posted_data: dict, max_keep: int = 120):
    if not dhash_hex:
        return
    lst = posted_data.setdefault("recent_dhashes", [])
    lst.append({"hash": dhash_hex, "ts": datetime.now(timezone.utc).isoformat()})
    if len(lst) > max_keep:
        posted_data["recent_dhashes"] = lst[-max_keep:]


# ==========================================================
# 3. HAFTALIK OTOMATİK INSIGHTS RAPORU
# ==========================================================
def fetch_weekly_insights_summary(ig_user_id: str, access_token: str, requests_mod=None) -> list[dict]:
    """Son 7 günde en yüksek etkileşim/kaydetme alan ilk 3 gönderiyi getirir."""
    if not ig_user_id or not access_token or requests_mod is None:
        return []
    try:
        r = requests_mod.get(
            f"https://graph.facebook.com/v21.0/{ig_user_id}/media",
            params={
                "fields": "id,caption,like_count,comments_count,timestamp,permalink",
                "limit": 25,
                "access_token": access_token,
            },
            timeout=20,
        )
        if getattr(r, "status_code", 0) != 200:
            return []
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        items = [m for m in r.json().get("data", []) if m.get("timestamp", "") >= cutoff]
        for it in items:
            it["engagement"] = int(it.get("like_count", 0)) + int(it.get("comments_count", 0)) * 3
        items.sort(key=lambda x: x["engagement"], reverse=True)
        return items[:3]
    except Exception:
        return []


# ==========================================================
# 4. HABER SAYFASI (@manset.otesi) EKSTRA MODÜLLERİ
# ==========================================================
OFFICIAL_DECISION_KEYWORDS = ("tcmb", "merkez bankası", "bddk", "tüik", "spk", "resmî gazete", "resmi gazete")


def format_official_decision_summary(title: str, summary: str) -> str:
    """TCMB/BDDK/TÜİK kararlarını 'Ne oldu / Kim etkilendi' biçiminde netleştirir."""
    blob = f"{title} {summary}".lower()
    if not any(k in blob for k in OFFICIAL_DECISION_KEYWORDS):
        return summary
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (summary or "").strip()) if len(s.strip()) > 15]
    if not sentences:
        return summary
    first = sentences[0]
    second = sentences[1] if len(sentences) > 1 else ""
    if second:
        return f"Karar: {first}\nDetay: {second}"
    return f"Karar: {first}"


def build_daily_top5_carousel_spec(today_articles: list[dict], date_str: str) -> dict:
    """Akşam 21:00 TSİ 'Günün 5'i' kaydırmalı Carousel içeriğini derler."""
    top5 = today_articles[:5]
    slides = [
        {"badge": f"GÜNÜN 5'İ • {i}/5", "title": a.get("title", ""), "summary": a.get("summary", ""), "category": a.get("category", "GÜNDEM")}
        for i, a in enumerate(top5, start=1)
    ]
    caption_lines = [f"{i}. {a.get('title', '')}" for i, a in enumerate(top5, start=1)]
    caption = (
        f"[GÜNÜN 5'İ] {date_str} — Bugün En Çok Konuşulan 5 Gelişme\n\n"
        + "\n".join(caption_lines)
        + "\n\nSence bugünün en önemli başlığı hangisi?\n@manset.otesi\n#Günün5i #Gündem #Haber #Türkiye #ManşetÖtesi"
    )
    return {"slides": slides, "caption": caption}


def build_weekly_economy_card_spec(rows: list[str], date_str: str) -> dict:
    """Cuma kapanışında 'Rakamlarla Ekonomi' haftalık özet kart verisi."""
    return {
        "badge": "RAKAMLARLA EKONOMİ",
        "title": "HAFTANIN PİYASA ÖZETİ",
        "subtitle": f"Haftalık kapanış verileri • {date_str}",
        "rows": rows[:6],
        "caption": (
            f"[RAKAMLARLA EKONOMİ] Haftanın Piyasa Özeti ({date_str})\n\n"
            + "\n".join(rows[:6])
            + "\n\nÖnümüzdeki hafta beklentin ne?\n@manset.otesi\n#Ekonomi #Dolar #Euro #Altın #Borsa #ManşetÖtesi"
        ),
    }


# ==========================================================
# 5. SPOR SAYFASI (@mansetotesispor) EKSTRA MODÜLLERİ
# ==========================================================
TURKISH_STARS_KEYWORDS = (
    "arda güler", "kenan yıldız", "alperen şengün", "hakan çalhanoğlu",
    "yusuf dikeç", "semih kılıçsoy", "ferdi kadıoğlu", "barış alper",
    "orkun kökçü", "çağlar söyüncü", "merih demiral", "adem bona",
)


def detect_turkish_star_series(title: str, summary: str = "") -> tuple[bool, str, tuple]:
    """Milli yıldızların geçtiği haberlerde otomatik altın/kırmızı seri etiketi döndürür."""
    low = f"{title} {summary}".lower()
    hit = next((nm for nm in TURKISH_STARS_KEYWORDS if nm in low), None)
    if hit:
        return True, "TÜRK YILDIZLARI", (234, 179, 8)
    return False, "", ()


def fetch_espn_match_stats_rows(sport: str, league: str, event_id: str, requests_mod=None) -> list[str]:
    """ESPN summary endpoint'ten maç sonu istatistik satırlarını (topla oynama, şut, isabetli şut) çeker."""
    if not event_id or requests_mod is None:
        return []
    try:
        r = requests_mod.get(
            f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary",
            params={"event": event_id},
            timeout=15,
        )
        if getattr(r, "status_code", 0) != 200:
            return []
        teams = r.json().get("boxscore", {}).get("teams", [])
        if len(teams) < 2:
            return []
        t0, t1 = teams[0], teams[1]
        def _stat(team, key):
            for st in team.get("statistics", []):
                if st.get("name") == key:
                    return st.get("displayValue", "-")
            return "-"
        rows = [
            f"Topla Oynama: %{_stat(t0, 'possessionPct')}  —  %{_stat(t1, 'possessionPct')}",
            f"Toplam Şut: {_stat(t0, 'totalShots')}  —  {_stat(t1, 'totalShots')}",
            f"İsabetli Şut: {_stat(t0, 'shotsOnTarget')}  —  {_stat(t1, 'shotsOnTarget')}",
            f"Korner: {_stat(t0, 'wonCorners')}  —  {_stat(t1, 'wonCorners')}",
        ]
        return rows
    except Exception:
        return []


def check_3h_match_reminder(events: list[dict], now_tr: datetime, big_clubs: tuple, tv_fn=None) -> list[dict]:
    """Büyük kulüp maçlarına ~3 saat (150-210 dk) kala hatırlatma Story adaylarını döndürür."""
    reminders = []
    for ev in events or []:
        if ev.get("state") != "pre":
            continue
        teams_l = f"{ev.get('home', '')} {ev.get('away', '')}".lower()
        if not any(b in teams_l for b in big_clubs):
            continue
        t_str = ev.get("tr_time", "")
        if not re.match(r"^\d{1,2}:\d{2}$", t_str):
            continue
        hh, mm = map(int, t_str.split(":"))
        kick = now_tr.replace(hour=hh, minute=mm, second=0, microsecond=0)
        diff_min = (kick - now_tr).total_seconds() / 60.0
        if 150 <= diff_min <= 210:
            tv = tv_fn(ev.get("league_label", "")) if callable(tv_fn) else ""
            reminders.append({
                "match": f"{ev.get('home')} – {ev.get('away')}",
                "time": t_str,
                "venue": ev.get("venue", ""),
                "tv": tv,
                "minutes_left": int(diff_min),
            })
    return reminders
