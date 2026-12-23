# -*- coding: utf-8 -*-
"""
ai_editor_agent.py — Gerçek Gemini Vision AI Yayın Ajanı + 15 Büyüme/Estetik/Optimizasyon Özelliği

İçerik:
- Ajan (Gemini 2.5 Flash Vision REST API, GEMINI_API_KEY Secret ile):
    * Gerçek görseli (JPEG) inceler: mor/pembe glitch, kesik yüz, taşan/okunmayan yazı, kötü kontrast
    * Son 10 başlıkla karşılaştırıp farklı siteden gelen AYNI HABERİ (çift konu) yakalar
    * Açıklamayı denetler: gereksiz Tarih/Saat, CANLI MAÇ, ESPN, HTML/UI çöpü
    * API kota/ağ hatasında botu durdurmaz; alttaki Python kurallarına güvenli geri dönüş yapar.
- Görsel / Büyüme / Optimizasyon yardımcıları (15 madde):
    1. Grid renk ritmi (arka arkaya aynı rengi önleme)
    2. Takım renklerine göre çift tonlu maç vurgusu
    3. Satır sonu tek kelime (orphan word) dengeleme
    4. Hafif film grain / mikro vinyet dokusu
    5. Highlight kapak görseli üretici (GÜNDEM, EKONOMİ, DEV MAÇ, SKOR, PUAN, KAP)
    6. Haftalık "kaydetmelik" rehber şablonu
    7. Karşılıklı son 5 maç (H2H) derbi kartı
    8. Tek cümlelik analiz ("Neden oldu? / Bundan sonra ne?")
    9. Aylık en çok kaydedilenler / etkileşim özeti
   10. Dinamik hashtag seti rotasyonu
   11. Yayın sonrası (post-publish) doğrulama
   12. Haber <-> Spor 48 saatlik çapraz kilit
   13. RSS kaynak sağlık puanı tablosu
   14. Arşiv / eski tarihli haber çelişki filtresi
   15. Gece 00:15 günlük sağlık & GitHub Actions dakika özeti
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont, ImageFilter
from graph_config import GRAPH_BASE
from gemini_client import generate_content
import kalite

try:
    import requests as _default_requests
except Exception:  # pragma: no cover
    _default_requests = None


# ---------------------------------------------------------------------------
# 1. GERÇEK GEMINI VISION AI YAYIN AJANI
# ---------------------------------------------------------------------------

def gemini_vision_review(
    image_path: Path | str,
    title: str,
    caption: str = "",
    recent_titles: Optional[list[str]] = None,
    page_handle: str = "@manset.otesi",
    model: Optional[str] = None,
    requests_mod=None,
) -> dict:
    """
    Yayınlanacak gerçek görseli ve metni Gemini Vision API'ye göndererek denetler.
    GEMINI_API_KEY yoksa veya ağ hatası olursa {"approve": True, "fallback": True} döner.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    req = requests_mod or _default_requests
    if not api_key or req is None:
        return {"approve": True, "fallback": True, "reason": "no_api_key", "issues": []}

    img_b64 = ""
    mime = "image/jpeg"
    p = Path(image_path) if image_path else None
    if p and p.exists():
        ext = p.suffix.lower()
        mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
        img_b64 = base64.b64encode(p.read_bytes()).decode("ascii")

    recent_block = "\n".join(f"- {t}" for t in (recent_titles or [])[-10:]) or "- (kayıt yok)"
    prompt = (
        f"Sen {page_handle} Instagram sayfasının baş yayın editörü ve kalite kontrol ajanısın.\n"
        f"Görseli, başlığı ve açıklamayı titizlikle incele. Sadece geçerli JSON döndür:\n"
        f'{{"approve": true/false, "has_visual_defect": true/false, "is_duplicate": true/false, '
        f'"issues": ["kısa Türkçe açıklama"], "fix_caption": "gerekirse düzeltilmiş açıklama veya boş string"}}\n\n'
        f"KESİN RET KURALLARI:\n"
        f"1. Görselde mor/pembe/yeşil piksel bozulması (glitch), yırtılma, aşırı bulanıklık veya yüz kesilmesi varsa RED.\n"
        f"2. Metin taşmış, üst üste binmiş veya okunmaz durumdaysa RED.\n"
        f"3. Başlık/açıklamada 'CANLI MAÇ', 'CANLI ANLATIM', 'Font Boyutu', '&#039;' gibi çöp varsa RED.\n"
        f"4. Aşağıdaki son paylaşımlarla AYNI OLAY/HABER (farklı siteden, farklı fotoğrafla olsa bile) ise is_duplicate=true ve RED.\n"
        f"5. Kart SATIRLARININ içinde 'Tarih: ... Saat: ...' veya 'Skor: ESPN' gibi etiket kalıntısı varsa RED.\n"
        f"TASARIM NOTU (RET SEBEBİ DEĞİLDİR): Kartın üst köşesindeki marka rozeti ve yanındaki yayın tarihi/saati "
        f"(ör. '19.12.2026 • 21:19 TSİ') sayfanın standart tasarımıdır. Maç sonucu kartında ev sahibi/deplasman ve skor "
        f"satırları gerçek veridir, şablon kalıntısı sayılmaz. Yalnızca gerçek hata, başlık-açıklama-görsel arasındaki çelişki veya bozuk görsel için RED ver.\n"
        f"GÜNCELLİK NOTU: Haberler bugüne aittir ve senin eğitim verinden yenidir. Transfer, kulüp, görev, skor gibi bilgileri "
        f"kendi bilginle doğrulamaya çalışma; bildiğinden farklı olması RED sebebi DEĞİLDİR.\n\n"
        f"BAŞLIK: {title}\n"
        f"AÇIKLAMA: {caption}\n"
        f"SON PAYLAŞIMLAR:\n{recent_block}"
    )

    parts: list[dict] = [{"text": prompt}]
    if img_b64:
        parts.append({"inline_data": {"mime_type": mime, "data": img_b64}})

    try:
        r, _used_model = generate_content(
            {
                "contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            },
            timeout=25,
            requests_mod=req,
            models=[model] if model else None,
        )
        if r is None or getattr(r, "status_code", 0) != 200:
            return {"approve": True, "fallback": True, "reason": f"http_{getattr(r, 'status_code', 0)}", "issues": []}
        data = r.json()
        raw = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        # Strip accidental markdown fences
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
        parsed = json.loads(raw)
        return {
            "approve": bool(parsed.get("approve", True)),
            "has_visual_defect": bool(parsed.get("has_visual_defect", False)),
            "is_duplicate": bool(parsed.get("is_duplicate", False)),
            "issues": list(parsed.get("issues", [])),
            "fix_caption": str(parsed.get("fix_caption", "") or "").strip(),
            "fallback": False,
        }
    except Exception as e:
        return {"approve": True, "fallback": True, "reason": str(e)[:100], "issues": []}


# ---------------------------------------------------------------------------
# 2. 15 YENİ BÜYÜME, ESTETİK VE OPTİMİZASYON YARDIMCISI
# ---------------------------------------------------------------------------

def _load_font(size: int, bold: bool = False):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


# Madde 1: Profil ızgarası renk ritmi
GRID_PALETTE = {
    "NAVY": (14, 28, 56),
    "RED": (220, 38, 38),
    "GOLD": (245, 197, 66),
    "CYAN": (56, 189, 248),
    "EMERALD": (16, 185, 129),
}


def pick_grid_rhythm_accent(preferred_key: str, last_accent_key: str = "") -> tuple[str, tuple[int, int, int]]:
    """Arka arkaya aynı renkte 2 gönderi gelmemesi için ızgara ritmini dengeler."""
    pk = (preferred_key or "CYAN").upper()
    lk = (last_accent_key or "").upper()
    if pk in GRID_PALETTE and pk != lk:
        return pk, GRID_PALETTE[pk]
    alternatives = [k for k in ("NAVY", "GOLD", "CYAN", "EMERALD", "RED") if k != lk]
    chosen = alternatives[0]
    return chosen, GRID_PALETTE[chosen]


# Madde 2: Takım renklerine göre çift tonlu maç vurgusu
TEAM_COLORS = {
    "fenerbahçe": ((250, 204, 21), (30, 58, 138)),
    "galatasaray": ((239, 68, 68), (245, 158, 11)),
    "beşiktaş": ((226, 232, 240), (30, 41, 59)),
    "trabzonspor": ((153, 27, 27), (56, 189, 248)),
    "başakşehir": ((249, 115, 22), (30, 58, 138)),
}


def get_match_dual_accent(home: str, away: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    def _pick(name: str, fallback):
        low = (name or "").lower()
        for k, pair in TEAM_COLORS.items():
            if k in low:
                return pair[0]
        return fallback
    return _pick(home, (56, 189, 248)), _pick(away, (16, 185, 129))


# Madde 3: Satır sonu tek kelime (orphan word) engelleme
def balance_headline_lines(lines: list[str]) -> list[str]:
    """Son satırda tek kelime kalmasını azaltmak için önceki satırdan bir kelime kaydırır."""
    out = [l.strip() for l in (lines or []) if l.strip()]
    if len(out) >= 2:
        last_words = out[-1].split()
        prev_words = out[-2].split()
        if len(last_words) == 1 and len(prev_words) >= 3:
            moved = prev_words.pop()
            out[-2] = " ".join(prev_words)
            out[-1] = f"{moved} {out[-1]}"
    return out


# Madde 4: Hafif mikro vinyet / doku
def apply_subtle_vignette(img: Image.Image, strength: float = 0.28) -> Image.Image:
    base = img.convert("RGBA")
    w, h = base.size
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([int(-w * 0.12), int(-h * 0.08), int(w * 1.12), int(h * 1.08)], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(40, w // 10)))
    dark = Image.new("RGBA", (w, h), (0, 0, 0, int(255 * max(0.05, min(0.6, strength)))))
    inv = Image.eval(mask, lambda p: 255 - p)
    return Image.composite(dark, base, inv).convert("RGB")


# Madde 5: Sabit Story Highlights kapağı üretici
def build_highlight_cover(label: str, out_path: Path | str, accent=(56, 189, 248)) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    size = 1080
    img = Image.new("RGB", (size, size), (8, 13, 25))
    draw = ImageDraw.Draw(img)
    draw.ellipse([190, 190, 890, 890], outline=accent, width=16)
    f_mo = _load_font(120, bold=True)
    mb = draw.textbbox((0, 0), "MÖ", font=f_mo)
    draw.text(((size - (mb[2] - mb[0])) // 2, 395), "MÖ", font=f_mo, fill=accent)
    f_lbl = _load_font(54, bold=True)
    txt = label.upper()[:14]
    lb = draw.textbbox((0, 0), txt, font=f_lbl)
    draw.text(((size - (lb[2] - lb[0])) // 2, 575), txt, font=f_lbl, fill=(248, 250, 252))
    img = apply_subtle_vignette(img, 0.25)
    img.save(out, "JPEG", **kalite.JPEG)
    return out


# Madde 6: Kaydetmelik haftalık rehber spec
def build_saveable_weekly_guide_spec(items: list[str], title: str = "BU HAFTA İZLENECEK 5 MAÇ") -> dict:
    return {"kind": "saveable_guide", "title": title, "items": list(items)[:5], "cta": "Kaydet, hafta boyu elinin altında olsun."}


# Madde 7: H2H (Son 5 maç) derbi kartı
def build_h2h_derby_card(
    home: str,
    away: str,
    scores: list[str],
    home_wins: int,
    draws: int,
    away_wins: int,
    out_path: Path | str,
    handle: str = "@mansetotesispor",
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1350
    c_home, c_away = get_match_dual_accent(home, away)
    img = Image.new("RGB", (w, h), (8, 13, 25))
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, w // 2, 16], fill=c_home)
    draw.rectangle([w // 2, 0, w, 16], fill=c_away)
    draw.text((72, 76), "DERBİ REKABETİ • SON 5 MAÇ", font=_load_font(30, bold=True), fill=(245, 197, 66))
    draw.text((72, 134), f"{home} vs {away}"[:28], font=_load_font(54, bold=True), fill=(250, 252, 255))

    total = max(1, home_wins + draws + away_wins)
    bx0, by0, bw = 72, 250, w - 144
    w_h = int(bw * (home_wins / total))
    w_d = int(bw * (draws / total))
    draw.rectangle([bx0, by0, bx0 + w_h, by0 + 34], fill=c_home)
    draw.rectangle([bx0 + w_h, by0, bx0 + w_h + w_d, by0 + 34], fill=(100, 116, 139))
    draw.rectangle([bx0 + w_h + w_d, by0, bx0 + bw, by0 + 34], fill=c_away)
    draw.text((72, 304), f"{home_wins} Galibiyet  •  {draws} Beraberlik  •  {away_wins} Galibiyet", font=_load_font(30, bold=True), fill=(226, 232, 240))

    y = 400
    for sc in (scores or [])[:5]:
        draw.rounded_rectangle([72, y, w - 72, y + 124], radius=22, fill=(18, 26, 44))
        draw.text((112, y + 40), str(sc)[:36], font=_load_font(38, bold=True), fill=(248, 250, 252))
        y += 148

    draw.line([(72, 1240), (w - 72, 1240)], fill=(45, 58, 82), width=2)
    draw.text((72, 1266), "MÖ", font=_load_font(30, bold=True), fill=(56, 189, 248))
    draw.text((138, 1268), handle, font=_load_font(28, bold=False), fill=(205, 215, 230))
    apply_subtle_vignette(img, 0.22).save(out, "JPEG", **kalite.JPEG)
    return out


# Madde 8: Kısa analiz şablonu ("Neden oldu? / Bundan sonra ne?")
def build_short_analysis_slides(headline: str, why_text: str, next_text: str) -> list[dict]:
    return [
        {"slide": 1, "heading": "GELİŞME", "body": headline},
        {"slide": 2, "heading": "NEDEN OLDU?", "body": why_text},
        {"slide": 3, "heading": "BUNDAN SONRA NE?", "body": next_text},
    ]


# Madde 9: Aylık en çok etkileşim alanlar özeti
def pick_monthly_top_saved(posts: list[dict], limit: int = 5) -> list[dict]:
    return sorted(
        posts or [],
        key=lambda p: int(p.get("saves", 0)) * 2 + int(p.get("engagement", 0)),
        reverse=True,
    )[:limit]


# Madde 10: Dinamik hashtag rotasyonu
HASHTAG_POOLS = {
    "EKONOMİ": ["#ekonomi", "#piyasalar", "#finans", "#döviz", "#altın", "#bist100", "#para"],
    "GÜNDEM": ["#gündem", "#türkiye", "#sondakika", "#haber", "#güncel", "#analiz"],
    "TEKNOLOJİ": ["#teknoloji", "#yapayzeka", "#bilim", "#dijital", "#inovasyon"],
    "DÜNYA": ["#dünya", "#dışhaber", "#uluslararası", "#diplomasi", "#global"],
    "SPOR": ["#spor", "#futbol", "#süperlig", "#maç", "#derbi", "#euroleague", "#basketbol"],
}


def rotate_hashtags(category: str, extra: Optional[list[str]] = None, count: int = 5, base_tag: str = "#ManşetÖtesi") -> str:
    pool = list(HASHTAG_POOLS.get((category or "GÜNDEM").upper(), HASHTAG_POOLS["GÜNDEM"]))
    random.shuffle(pool)
    tags = [base_tag]
    for t in (extra or []):
        tag = t if str(t).startswith("#") else f"#{t}"
        if tag not in tags:
            tags.append(tag)
    for t in pool:
        if len(tags) >= count + 1:
            break
        if t not in tags:
            tags.append(t)
    return " ".join(tags)


# Madde 11: Yayın sonrası (post-publish) doğrulama
_VERIFIED_MEDIA: dict = {}  # aynı turda aynı gönderi için ikinci GET atılmasın (media_id -> permalink)


def verify_published_media(media_id: str, access_token: str, requests_mod=None) -> tuple[bool, str]:
    req = requests_mod or _default_requests
    if not media_id or not access_token or req is None:
        return True, "skipped"
    if media_id in _VERIFIED_MEDIA:
        return True, _VERIFIED_MEDIA[media_id]
    try:
        r = req.get(
            f"{GRAPH_BASE}/{media_id}",
            params={"fields": "id,media_type,permalink", "access_token": access_token},
            timeout=15,
        )
        if getattr(r, "status_code", 0) == 200 and r.json().get("id"):
            _VERIFIED_MEDIA[media_id] = r.json().get("permalink", "OK")
            return True, _VERIFIED_MEDIA[media_id]
        return False, f"HTTP {getattr(r, 'status_code', 0)}"
    except Exception as e:
        return False, str(e)[:100]


# Madde 12: Haber <-> Spor 48 saatlik çapraz kilit
def is_cross_page_duplicate(title: str, other_page_titles: list[str], min_overlap: int = 3) -> bool:
    stop = {"ve", "ile", "bir", "bu", "da", "de", "için", "olan", "çok", "son", "dakika", "yeni", "ile", "ama"}
    def _tokens(s: str) -> set[str]:
        return {w for w in re.findall(r"[a-zçğıöşü0-9]{4,}", (s or "").lower()) if w not in stop}
    t_tok = _tokens(title)
    if len(t_tok) < min_overlap:
        return False
    for ot in other_page_titles or []:
        if len(t_tok & _tokens(ot)) >= min_overlap:
            return True
    return False


# Madde 13: RSS kaynak sağlık puanı
def update_rss_source_health(health: dict, source_name: str, ok: bool) -> tuple[dict, bool]:
    """Dönüş: (güncel_tablo, aktif_mi). 5 ardışık hatada kaynağı geçici olarak kapatır."""
    rec = health.setdefault(source_name, {"fail_streak": 0, "ok_count": 0, "disabled": False})
    if ok:
        rec["fail_streak"] = 0
        rec["ok_count"] += 1
        rec["disabled"] = False
    else:
        rec["fail_streak"] += 1
        if rec["fail_streak"] >= 5:
            rec["disabled"] = True
    return health, not rec["disabled"]


# Madde 14: Eski tarihli / arşivden hortlamış haber filtresi
def is_stale_archive_article(title: str, summary: str = "", current_year: Optional[int] = None) -> bool:
    cy = current_year or datetime.now(timezone.utc).year
    years = [int(y) for y in re.findall(r"\b(201\d|202\d)\b", f"{title} {summary}")]
    if not years:
        return False
    # Eğer başlıkta geçmiş bir yıl açıkça ana tarih gibi geçiyor ve güncel yıl yoksa reddet
    if max(years) <= cy - 2:
        return True
    return False


# Madde 15: Gece 00:15 günlük sağlık & Actions özeti
def format_daily_ops_digest(stats: dict, date_str: str) -> str:
    return (
        f"📊 {date_str} Günlük Sağlık Özeti\n"
        f"• Yayınlanan: {stats.get('published', 0)}\n"
        f"• Bozuk/glitch görsel reddi: {stats.get('glitch_rejected', 0)}\n"
        f"• Çift konu engeli: {stats.get('dup_blocked', 0)}\n"
        f"• CANLI MAÇ reddi: {stats.get('live_blocked', 0)}\n"
        f"• Hata: {stats.get('errors', 0)}\n"
        f"• Tahmini Actions: ~{stats.get('actions_min', 0)} dk"
    )


# ---------------------------------------------------------------------------
# 3. YÖNETİM KURULU (DENİZ, KEREM, ECE, KAAN) & 15 TOPLANTI ÖNERİSİ
# ---------------------------------------------------------------------------

BOARD_MEMBERS = {
    "DENIZ": {"name": "Deniz", "title": "Görsel ve Estetik Direktörü"},
    "KEREM": {"name": "Kerem", "title": "İçerik ve Teyit Şefi"},
    "ECE": {"name": "Ece", "title": "Dil ve Açıklama Editörü"},
    "KAAN": {"name": "Kaan", "title": "Yayın Kurulu Başkanı"},
    # Yapay zekâ çizimlerini yayından önce denetler (cizim_denetcisi.py); onaylamadığı çizim paylaşılmaz
    "DEFNE": {"name": "Defne", "title": "Çizim Denetçisi"},
}

# --- Ece (Dil & Açıklama Editörü) ---
_CLICKBAIT_RE = re.compile(r"(?i)^\s*(?:şok|flaş|son\s*dakika|bomba|flas|sok|bakın\s*ne\s*oldu)[!:|\s\-]+")
_SPECULATION_RE = re.compile(r"(?i)\b(iddiaya göre|kulis bilgisi|sürpriz iddia|öne sürüldü|sızan bilgilere göre)\b")

_DYNAMIC_QUESTIONS = {
    "EKONOMİ": [
        "Bu gelişme piyasalara ve fiyatlara nasıl yansır?",
        "Sence bu kararın tüketiciye etkisi ne olur?",
        "Önümüzdeki hafta beklentin ne yönde?",
    ],
    "SPOR": [
        "Maçın kırılma anı ve öne çıkan ismi sence kimdi?",
        "Bu sonuç yarışta dengeleri nasıl değiştirir?",
        "Sence teknik direktörün kararı doğru muydu?",
    ],
    "GÜNDEM": [
        "Bu karar hakkında senin görüşün ne?",
        "Sence bu gelişme önümüzdeki günlerde nasıl şekillenir?",
        "En kritik detay sence hangisiydi?",
    ],
}


def normalize_tr_numbers_and_currency(text: str) -> str:
    """51.42 TL / ₺51,42 / 51,42 lira -> 51,42 TL; % 2.94 -> %2,94 standardına getirir."""
    out = text or ""
    out = re.sub(r"₺\s*(\d+(?:[.,]\d+)?)", r"\1 TL", out)
    out = re.sub(r"(\d+)\.(\d{1,2})\s*(?:TL|lira)", r"\1,\2 TL", out, flags=re.IGNORECASE)
    out = re.sub(r"(\d+,\d{1,2})\s*lira\b", r"\1 TL", out, flags=re.IGNORECASE)
    out = re.sub(r"%\s*(\d+)\.(\d+)", r"%\1,\2", out)
    return out


def neutralize_clickbait(title: str) -> str:
    """'Şok! / Flaş!' gibi ucuz başlık öneklerini temizler."""
    return _CLICKBAIT_RE.sub("", (title or "").strip()).strip()


def build_hook_first_line(title: str, summary: str = "", limit: int = 125) -> str:
    """Instagram 'devamını oku' katlamasından önce en vurucu bilgiyi ilk 125 karaktere alır."""
    base = normalize_tr_numbers_and_currency(neutralize_clickbait(title))
    if len(base) >= limit:
        return base[: limit - 1].rstrip() + "…"
    first_sent = re.split(r"(?<=[.!?])\s+", (summary or "").strip())[0]
    first_sent = normalize_tr_numbers_and_currency(first_sent)
    combined = f"{base} — {first_sent}" if first_sent else base
    return combined if len(combined) <= limit else base


def pick_contextual_question(category: str, idx: int = 0) -> str:
    opts = _DYNAMIC_QUESTIONS.get((category or "GÜNDEM").upper(), _DYNAMIC_QUESTIONS["GÜNDEM"])
    return opts[idx % len(opts)]


# --- Kerem (İçerik & Teyit Şefi) ---
def is_speculation_low_trust(title: str, summary: str = "") -> bool:
    return bool(_SPECULATION_RE.search(f"{title or ''} {summary or ''}"))


def tag_followup_update(title: str, recent_titles: list[str]) -> str:
    """Aynı gün büyük bir konunun yeni gelişmesini GÜNCELLEME: etiketiyle bağlar."""
    t = (title or "").strip()
    if t.upper().startswith("GÜNCELLEME"):
        return t
    if is_cross_page_duplicate(t, recent_titles, min_overlap=3):
        return f"GÜNCELLEME: {t}"
    return t


def check_subject_diversity(candidate_tags: list[str], recent_tag_history: list[list[str]], max_consecutive: int = 2) -> bool:
    """Peş peşe 3 gönderide aynı takım/bakanlık yığılmasını engeller."""
    cand = {x.lower() for x in (candidate_tags or []) if x}
    if not cand or len(recent_tag_history or []) < max_consecutive:
        return True
    last = [{x.lower() for x in h} for h in recent_tag_history[-max_consecutive:]]
    for tag in cand:
        if all(tag in h for h in last):
            return False
    return True


def build_sunday_deep_dive_spec(topic: str, points: list[str]) -> dict:
    return {
        "kind": "sunday_big_story",
        "title": f"HAFTANIN DOSYASI: {topic}",
        "slides": [{"slide": i, "text": p} for i, p in enumerate(list(points)[:5], 1)],
    }


# --- Deniz (Görsel & Estetik Direktörü) ---
def draw_carousel_progress(draw: ImageDraw.ImageDraw, width: int, slide_idx: int, total_slides: int, accent=(56, 189, 248)) -> None:
    """Carousel slaytlarının üst kenarına ince ilerleme çubuğu çizer."""
    total = max(1, int(total_slides))
    idx = max(1, min(total, int(slide_idx)))
    bar_w = width - 144
    fill_w = int(bar_w * (idx / total))
    draw.rounded_rectangle([72, 34, 72 + bar_w, 44], radius=5, fill=(38, 50, 74))
    draw.rounded_rectangle([72, 34, 72 + fill_w, 44], radius=5, fill=accent)


def build_quote_card(quote_text: str, speaker: str, role: str, out_path: Path | str, accent=(245, 197, 66), handle: str = "@manset.otesi") -> Path:
    """Büyük tırnaklı, yüksek kontrastlı dergi alıntı kartı (1080x1350) üretir."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1350
    img = Image.new("RGB", (w, h), (8, 13, 25))
    draw = ImageDraw.Draw(img)
    draw.text((76, 140), "“", font=_load_font(220, bold=True), fill=accent)

    words = (quote_text or "").strip().split()
    lines, cur = [], ""
    f_q = _load_font(56, bold=True)
    for wd in words:
        test = f"{cur} {wd}".strip()
        if draw.textbbox((0, 0), test, font=f_q)[2] <= w - 160:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    lines = balance_headline_lines(lines[:6])

    y = 350
    for ln in lines:
        draw.text((80, y), ln, font=f_q, fill=(248, 250, 252))
        y += 78

    draw.line([(80, 1020), (260, 1020)], fill=accent, width=6)
    draw.text((80, 1052), speaker[:32], font=_load_font(42, bold=True), fill=(255, 255, 255))
    draw.text((80, 1110), role[:42], font=_load_font(28, bold=False), fill=(175, 190, 212))

    draw.line([(80, 1240), (w - 80, 1240)], fill=(45, 58, 82), width=2)
    draw.text((80, 1266), "MÖ", font=_load_font(30, bold=True), fill=accent)
    draw.text((146, 1268), handle, font=_load_font(28, bold=False), fill=(205, 215, 230))
    apply_subtle_vignette(img, 0.24).save(out, "JPEG", **kalite.JPEG)
    return out


# --- Kaan (Yayın Kurulu Başkanı) ---
def format_board_scorecard(stats: dict) -> str:
    """Haftalık ajan performans karnesini Telegram için özetler."""
    return (
        "📋 Haftalık Yönetim Kurulu Karnesi\n"
        f"• Deniz (Görsel & Estetik): {stats.get('deniz_fixes', 0)} görsel engelledi/iyileştirdi\n"
        f"• Kerem (İçerik & Teyit): {stats.get('kerem_blocks', 0)} çift/canlı/arşiv engelledi\n"
        f"• Ece (Dil & Açıklama): {stats.get('ece_edits', 0)} başlık/açıklama düzeltti\n"
        f"• Kaan (Kurul Başkanı): {stats.get('kaan_approved', 0)} onay • {stats.get('kaan_asked', 0)} size soruldu"
    )


def run_management_board_review(
    image_path: Path | str,
    title: str,
    summary: str = "",
    caption: str = "",
    category: str = "GÜNDEM",
    recent_titles: Optional[list[str]] = None,
    page_handle: str = "@manset.otesi",
    requests_mod=None,
    use_ai: bool = True,
) -> dict:
    """
    Sıralı 4 Ajanlı Yönetim Kurulu:
      1. Deniz (Görsel ve Estetik Direktörü)
      2. Kerem (İçerik ve Teyit Şefi)
      3. Ece (Dil ve Açıklama Editörü)
      4. Kaan (Yayın Kurulu Başkanı) — Gemini Vision + Son Onay
    """
    log: list[str] = []
    issues: list[str] = []

    # 1. Deniz — görsel varlığı ve boyut kontrolü
    p = Path(image_path) if image_path else None
    if p and p.exists():
        try:
            with Image.open(p) as im:
                iw, ih = im.size
            if iw < 600 or ih < 400:
                log.append(f"Deniz (Görsel): RED ({iw}x{ih})")
                return {"approved": False, "rejected_by": "Deniz", "issues": [f"Küçük görsel: {iw}x{ih}"], "log": log}
            log.append(f"Deniz (Görsel): OK ({iw}x{ih})")
        except Exception as e:
            log.append(f"Deniz (Görsel): RED ({e})")
            return {"approved": False, "rejected_by": "Deniz", "issues": [f"Görsel açılamadı: {e}"], "log": log}
    else:
        log.append("Deniz (Görsel): Kart/Görsel yok (atlandı)")

    # 2. Kerem — arşiv & spekülasyon denetimi
    if is_stale_archive_article(title, summary):
        log.append("Kerem (İçerik): RED (eski arşiv haberi)")
        return {"approved": False, "rejected_by": "Kerem", "issues": ["Eski arşiv haberi"], "log": log}
    if is_speculation_low_trust(title, summary):
        issues.append("spekulasyon_uyarisi")
    log.append("Kerem (İçerik): OK")

    # 3. Ece — clickbait nötrleştirme, sayı standardı ve hook
    fixed_title = normalize_tr_numbers_and_currency(neutralize_clickbait(title))
    fixed_caption = normalize_tr_numbers_and_currency(caption or "")
    hook = build_hook_first_line(fixed_title, summary)
    if fixed_title != (title or "").strip():
        issues.append("baslik_duzeltildi")
    log.append("Ece (Dil & Açıklama): OK")

    # 4. Kaan — Gemini Vision AI son incelemesi (varsa GEMINI_API_KEY ile)
    ai_res = {"approve": True, "fallback": True} if not use_ai else gemini_vision_review(
        image_path=image_path,
        title=fixed_title,
        caption=fixed_caption,
        recent_titles=recent_titles,
        page_handle=page_handle,
        requests_mod=requests_mod,
    )
    if not ai_res.get("approve", True):
        log.append(f"Kaan (Başkan): RED ({ai_res.get('issues')})")
        return {
            "approved": False,
            "rejected_by": "Kaan",
            "issues": ai_res.get("issues", []),
            "ai_fallback": ai_res.get("fallback", True),
            "log": log,
        }
    if ai_res.get("fix_caption"):
        fixed_caption = ai_res["fix_caption"]
    log.append("Kaan (Başkan): ONAYLANDI (4/4)")

    return {
        "approved": True,
        "title": fixed_title,
        "caption": fixed_caption,
        "hook": hook,
        "question": pick_contextual_question(category),
        "issues": issues,
        "ai_fallback": ai_res.get("fallback", True),
        "log": log,
    }


# ---------------------------------------------------------------------------
# 4. YAYIN SONRASI (POST-PUBLISH) 3 AJAN: MERT, SELİN, BARIŞ
# ---------------------------------------------------------------------------

POST_PUBLISH_AGENTS = {
    "MERT": {"name": "Mert", "title": "Canlı Yayın Denetçisi"},
    "SELIN": {"name": "Selin", "title": "Kalite ve Düzeltme Uzmanı"},
    "BARIS": {"name": "Barış", "title": "Kriz ve Yeniden Yayın Koordinatörü"},
}


def mert_verify_live_post(
    media_id: str,
    access_token: str,
    expected_type: str = "",
    requests_mod=None,
) -> dict:
    """5. Ajan — Mert: Yayınlanan gönderinin canlıda açıldığını ve medya tipinin doğru olduğunu doğrular."""
    ok, info = verify_published_media(media_id, access_token, requests_mod=requests_mod)
    return {
        "agent": "Mert",
        "ok": ok,
        "media_id": media_id,
        "permalink": info if ok else "",
        "issue": "" if ok else f"Canlı yayın doğrulaması başarısız: {info}",
    }


def selin_post_publish_quality_and_comments(
    media_id: str,
    access_token: str,
    image_path: Path | str = "",
    title: str = "",
    caption: str = "",
    recent_titles: Optional[list[str]] = None,
    correction_note: str = "",
    hide_spam_fn=None,
    first_comment_fn=None,
    requests_mod=None,
) -> dict:
    """
    6. Ajan — Selin:
    - Spam/hakaret yorumları gizler (hide_spam_fn)
    - Ufak eksik varsa düzeltme/özet yorumu ekler (first_comment_fn)
    - Gemini Vision ile yayındaki son halini değerlendirir
    """
    hidden_count = 0
    if callable(hide_spam_fn) and media_id and access_token:
        try:
            res = hide_spam_fn(media_id, access_token, requests_mod=requests_mod)
            hidden_count = int(res.get("hidden", 0)) if isinstance(res, dict) else 0
        except Exception:
            hidden_count = 0

    comment_posted = False
    if correction_note and callable(first_comment_fn) and media_id and access_token:
        try:
            cr = first_comment_fn(media_id, f"Düzeltme / Detay: {correction_note}", access_token, requests_mod=requests_mod)
            comment_posted = bool(cr.get("posted")) if isinstance(cr, dict) else False
        except Exception:
            comment_posted = False

    ai_check = {"approve": True, "issues": [], "fallback": True}
    if image_path:
        ai_check = gemini_vision_review(
            image_path=image_path,
            title=title,
            caption=caption,
            recent_titles=recent_titles,
            requests_mod=requests_mod,
        )

    return {
        "agent": "Selin",
        "hidden_spam": hidden_count,
        "correction_comment_posted": comment_posted,
        "approve": ai_check.get("approve", True),
        "has_visual_defect": ai_check.get("has_visual_defect", False),
        "is_duplicate": ai_check.get("is_duplicate", False),
        "issues": ai_check.get("issues", []),
    }


def baris_coordinate_crisis_and_repost(
    media_id: str,
    permalink: str,
    title: str,
    severity_issues: list[str],
    bot_label: str = "Manşet Ötesi",
    notify_fn=None,
) -> dict:
    """
    7. Ajan — Barış:
    Ağır hata (bozuk görsel, çift paylaşım, yanlış skor) tespitinde Instagram 2207051 spam
    riskine girmemek için otomatik sil->yeniden paylaş YAPMAZ; Telegram'dan link + aksiyon
    önerisiyle kullanıcıdan onay ister.
    """
    if not severity_issues:
        return {"agent": "Barış", "escalated": False, "action": "none"}

    msg = (
        f"🚨 [{bot_label}] Yayın Sonrası Kritik Uyarı (Barış)\n"
        f"Başlık: {title}\n"
        f"Link: {permalink or media_id}\n"
        f"Sorunlar: {', '.join(severity_issues)}\n"
        f"Öneri: Güvenli silme + düzeltilmiş yeniden yayın için onay verin."
    )
    notified = False
    if callable(notify_fn):
        try:
            r = notify_fn(f"{bot_label} • Kritik Yayın Uyarısı", msg, level="error")
            notified = bool(r.get("sent")) if isinstance(r, dict) else bool(r)
        except Exception:
            notified = False

    return {
        "agent": "Barış",
        "escalated": True,
        "notified_telegram": notified,
        "action": "awaiting_user_repost_approval",
        "message": msg,
    }


def run_post_publish_team(
    media_id: str,
    access_token: str,
    image_path: Path | str = "",
    title: str = "",
    caption: str = "",
    recent_titles: Optional[list[str]] = None,
    correction_note: str = "",
    bot_label: str = "Manşet Ötesi",
    hide_spam_fn=None,
    first_comment_fn=None,
    notify_fn=None,
    requests_mod=None,
    skip_graph: bool = False,
) -> dict:
    """Yayın sonrası 3 ajanı sırayla çalıştırır: Mert -> Selin -> Barış.
    skip_graph=True: Meta soğuması/limit/yüksek kota durumunda yayın dışı Graph çağrıları (canlı doğrulama,
    yorum temizliği, ilk yorum) yapılmaz; yalnızca Gemini görsel denetimi çalışır."""
    if skip_graph:
        print("Yayın sonrası ekip: Meta API kısıtlı, canlı doğrulama ve yorum çağrıları atlandı.")
        mert = {"agent": "Mert", "ok": True, "media_id": media_id, "permalink": "", "issue": "", "skipped": True}
        hide_spam_fn = None
        first_comment_fn = None
    else:
        mert = mert_verify_live_post(media_id, access_token, requests_mod=requests_mod)
    selin = selin_post_publish_quality_and_comments(
        media_id=media_id,
        access_token=access_token,
        image_path=image_path,
        title=title,
        caption=caption,
        recent_titles=recent_titles,
        correction_note=correction_note,
        hide_spam_fn=hide_spam_fn,
        first_comment_fn=first_comment_fn,
        requests_mod=requests_mod,
    )
    critical = []
    if not mert["ok"]:
        critical.append(mert["issue"])
    if not selin["approve"]:
        critical.extend(selin["issues"] or ["Yayın sonrası kalite reddi"])

    baris = baris_coordinate_crisis_and_repost(
        media_id=media_id,
        permalink=mert.get("permalink", ""),
        title=title,
        severity_issues=critical,
        bot_label=bot_label,
        notify_fn=notify_fn,
    )
    return {"mert": mert, "selin": selin, "baris": baris, "critical_issues": critical}
