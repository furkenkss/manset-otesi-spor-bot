# -*- coding: utf-8 -*-
"""
ops_plus.py — Gelişmiş Büyüme, Bildirim, Moderasyon ve Özel Görsel Şablon Modülü
Manşet Ötesi (@manset.otesi) & Manşet Ötesi Spor (@mansetotesispor)

İçerik:
1. Anlık Telegram / Discord bildirim hattı (token uyarısı, hata, düşük kalite reddi, haftalık özet)
2. Etkileşimli ikinci Story şablonu ("Sence kim kazanır?" / "Bu karar doğru mu?")
3. Resmî kurum önceliği (TCMB, BDDK, TÜİK, AFAD, Resmî Gazete)
4. Transfer dönemi özel "BİTTİ / KAP" kartı (Spor)
5. Reels kapak (thumbnail) optimizasyonu (4:5 ve 1:1 grid güvenli orta şerit)
6. Haftalık şampiyonluk ve düşme hattı puan farkı grafiği (Spor)
7. Otomatik yorum moderasyonu (spam/hakaret/link gizleme) ve ilk özet yorum
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont, ImageFilter
from graph_config import GRAPH_BASE

try:
    import requests as _default_requests
except Exception:  # pragma: no cover
    _default_requests = None


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int = 3) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines


def _gradient_bg(size: tuple[int, int], top=(7, 11, 20), bottom=(15, 23, 42)) -> Image.Image:
    w, h = size
    img = Image.new("RGB", (w, h), top)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return img


# ---------------------------------------------------------------------------
# 1. Anlık Telegram / Discord Bildirim Hattı
# ---------------------------------------------------------------------------

def send_ops_notification(
    title: str,
    body: str,
    level: str = "info",
    requests_mod=None,
) -> dict:
    req = requests_mod or _default_requests
    if req is None:
        return {"sent": False, "reason": "requests_unavailable"}

    emoji = {"info": "ℹ️", "warn": "⚠️", "error": "🚨", "success": "✅"}.get(level, "ℹ️")
    text = f"{emoji} **{title}**\n{body}".strip()
    plain_text = f"{emoji} {title}\n{body}".strip()

    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    discord_url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()

    results: dict = {"sent": False, "channels": []}

    if tg_token and tg_chat:
        try:
            r = req.post(
                f"https://api.telegram.org/bot{tg_token}/sendMessage",
                json={"chat_id": tg_chat, "text": plain_text, "disable_web_page_preview": True},
                timeout=12,
            )
            ok = getattr(r, "status_code", 0) in (200, 201, 204)
            results["channels"].append({"channel": "telegram", "ok": ok})
            if ok:
                results["sent"] = True
        except Exception as e:
            results["channels"].append({"channel": "telegram", "ok": False, "error": str(e)[:120]})

    if discord_url:
        try:
            r = req.post(discord_url, json={"content": text[:1900]}, timeout=12)
            ok = getattr(r, "status_code", 0) in (200, 201, 204)
            results["channels"].append({"channel": "discord", "ok": ok})
            if ok:
                results["sent"] = True
        except Exception as e:
            results["channels"].append({"channel": "discord", "ok": False, "error": str(e)[:120]})

    if not results["channels"]:
        results["reason"] = "not_configured"
    return results


def notify_weekly_top3(top_posts: list[dict], handle: str, requests_mod=None) -> dict:
    if not top_posts:
        return {"sent": False, "reason": "empty"}
    lines = []
    for i, p in enumerate(top_posts[:3], 1):
        cap = str(p.get("caption", "")).splitlines()[0][:70]
        eng = p.get("engagement", 0)
        lines.append(f"{i}. {cap} ({eng} etkileşim)")
    return send_ops_notification(
        f"{handle} Haftalık En İyi 3 Paylaşım",
        "\n".join(lines),
        level="success",
        requests_mod=requests_mod,
    )


# ---------------------------------------------------------------------------
# 2. Etkileşimli İkinci Story Şablonu
# ---------------------------------------------------------------------------

def build_interactive_poll_story_spec(
    question: str,
    option_a: str,
    option_b: str,
    category: str = "ANKET",
    handle: str = "@mansetotesispor",
    accent: tuple[int, int, int] = (56, 189, 248),
) -> dict:
    return {
        "kind": "interactive_poll_story",
        "category": category.upper(),
        "question": question.strip(),
        "options": [option_a.strip(), option_b.strip()],
        "cta": "Cevabını DM veya son gönderide yorumla paylaş 👇",
        "handle": handle,
        "accent": accent,
    }


def render_interactive_poll_story(spec: dict, out_path: Path | str) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1920
    img = _gradient_bg((w, h), top=(8, 13, 25), bottom=(5, 8, 16))
    accent = tuple(spec.get("accent", (56, 189, 248)))

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([180, 320, 900, 1040], fill=(*accent, 34))
    glow = glow.filter(ImageFilter.GaussianBlur(110))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    draw = ImageDraw.Draw(img)

    f_badge = _load_font(34, bold=True)
    cat = spec.get("category", "ANKET")
    bb = draw.textbbox((0, 0), cat, font=f_badge)
    bw = bb[2] - bb[0] + 64
    bx, by = 80, 180
    draw.rounded_rectangle([bx, by, bx + bw, by + 68], radius=34, fill=accent)
    lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
    btext_col = (10, 14, 24) if lum > 155 else (255, 255, 255)
    draw.text((bx + 32, by + 15), cat, font=f_badge, fill=btext_col)

    f_q = _load_font(68, bold=True)
    q_lines = _wrap_text(draw, spec.get("question", "Sence kim kazanır?"), f_q, w - 160, max_lines=4)
    y = 420
    for line in q_lines:
        draw.text((80, y), line, font=f_q, fill=(248, 250, 252))
        y += 88

    f_opt = _load_font(46, bold=True)
    f_tag = _load_font(36, bold=True)
    y += 90
    for label, opt_text in zip(["A", "B"], spec.get("options", ["Ev sahibi", "Deplasman"])[:2]):
        box = [80, y, w - 80, y + 170]
        draw.rounded_rectangle(box, radius=28, fill=(20, 29, 48), outline=accent, width=3)
        draw.rounded_rectangle([110, y + 40, 200, y + 130], radius=22, fill=accent)
        draw.text((140, y + 60), label, font=f_tag, fill=btext_col)
        draw.text((235, y + 58), opt_text[:28], font=f_opt, fill=(245, 247, 250))
        y += 220

    f_cta = _load_font(34, bold=False)
    cta_lines = _wrap_text(draw, spec.get("cta", "Cevabını yorumda veya DM'de paylaş."), f_cta, w - 160, max_lines=2)
    cy = 1480
    for line in cta_lines:
        draw.text((80, cy), line, font=f_cta, fill=(186, 198, 218))
        cy += 48

    draw.line([(80, 1740), (w - 80, 1740)], fill=(45, 58, 82), width=2)
    f_foot = _load_font(32, bold=True)
    draw.text((80, 1768), "MÖ", font=f_foot, fill=accent)
    draw.text((150, 1768), spec.get("handle", "@mansetotesispor"), font=_load_font(30, bold=False), fill=(210, 219, 232))

    img.save(out, "JPEG", quality=95)
    return out


# ---------------------------------------------------------------------------
# 3. Resmî Kurum Önceliği
# ---------------------------------------------------------------------------

OFFICIAL_INSTITUTIONS = {
    "TCMB": ("tcmb", "merkez bankası", "para politikası kurulu", "ppk", "faiz kararı"),
    "BDDK": ("bddk", "bankacılık düzenleme"),
    "TÜİK": ("tüik", "tuik", "türkiye istatistik kurumu", "enflasyon açıklandı", "işsizlik oranı"),
    "AFAD": ("afad", "deprem", "sondakika deprem", "tsunami uyarısı"),
    "RESMÎ GAZETE": ("resmi gazete", "resmî gazete", "cumhurbaşkanı kararı"),
    "SPK": ("spk", "sermaye piyasası kurulu"),
}


def detect_official_priority_source(title: str, summary: str = "", source_name: str = "") -> tuple[bool, str, int]:
    blob = f"{title} {summary} {source_name}".lower()
    for inst, kws in OFFICIAL_INSTITUTIONS.items():
        if any(kw in blob for kw in kws):
            boost = 40 if inst in ("AFAD", "TCMB", "RESMÎ GAZETE") else 30
            return True, inst, boost
    return False, "", 0


# ---------------------------------------------------------------------------
# 4. Transfer Dönemi Özel "BİTTİ / KAP" Kartı
# ---------------------------------------------------------------------------

_TRANSFER_DONE_RE = re.compile(
    r"(?i)\b(resmen|anlaşma sağlandı|sözleşme imzaladı|transferi? bitti|kap'?a bildir(?:di|ildi)|kadrosuna kattı|imzayı attı)\b"
)
_FEE_RE = re.compile(r"(?i)(\d+[.,]?\d*\s*(?:milyon\s*(?:euro|€|dolar|\$|tl)|bin\s*(?:euro|€)))")
_TERM_RE = re.compile(r"(?i)(\d+(?:\+\d+)?\s*yıllık)")


def detect_transfer_kap_card(title: str, summary: str = "", trusted_count: int = 0) -> Optional[dict]:
    blob = f"{title} {summary}"
    if not _TRANSFER_DONE_RE.search(blob):
        return None
    is_kap = bool(re.search(r"(?i)\bkap'?a\b|\bkap bildirimi\b|\bresmen\b", blob))
    if not is_kap and trusted_count < 2:
        return None

    fee_m = _FEE_RE.search(blob)
    term_m = _TERM_RE.search(blob)
    return {
        "kind": "transfer_kap",
        "badge": "BİTTİ / KAP" if is_kap else "TRANSFER BİTTİ",
        "accent": (16, 185, 129),
        "headline": title.strip()[:120],
        "fee": fee_m.group(1) if fee_m else "",
        "term": term_m.group(1) if term_m else "",
        "is_official_kap": is_kap,
    }


# ---------------------------------------------------------------------------
# 5. Reels Kapak (Thumbnail) Optimizasyonu
# ---------------------------------------------------------------------------

def generate_reels_cover_image(
    bg_path: Path | str,
    title: str,
    badge: str,
    out_path: Path | str,
    handle: str = "@mansetotesispor",
    accent: tuple[int, int, int] = (56, 189, 248),
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1920

    base = _gradient_bg((w, h), top=(7, 11, 20), bottom=(7, 11, 20))
    if bg_path and Path(bg_path).exists():
        try:
            with Image.open(bg_path) as src:
                src = src.convert("RGB")
                sw, sh = src.size
                scale = max(w / sw, (h * 0.65) / sh)
                nw, nh = int(sw * scale), int(sh * scale)
                resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
                left = max(0, (nw - w) // 2)
                top = max(0, int((nh - min(nh, int(h * 0.65))) * 0.25))
                crop = resized.crop((left, top, left + w, top + min(nh, int(h * 0.65))))
                base.paste(crop, (0, 0))
        except Exception:
            pass

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(h):
        if y < 380:
            alpha = int(60 + (y / 380) * 90)
        elif y < 1420:
            alpha = 185
        else:
            alpha = 235
        od.line([(0, y), (w, y)], fill=(7, 11, 20, alpha))
    img = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")
    draw = ImageDraw.Draw(img)

    f_badge = _load_font(34, bold=True)
    btxt = badge.upper()[:22]
    bb = draw.textbbox((0, 0), btxt, font=f_badge)
    bw = bb[2] - bb[0] + 56
    bx = (w - bw) // 2
    by = 700
    draw.rounded_rectangle([bx, by, bx + bw, by + 64], radius=32, fill=accent)
    lum = 0.299 * accent[0] + 0.587 * accent[1] + 0.114 * accent[2]
    bcol = (10, 14, 24) if lum > 155 else (255, 255, 255)
    draw.text((bx + 28, by + 13), btxt, font=f_badge, fill=bcol)

    f_title = _load_font(62, bold=True)
    lines = _wrap_text(draw, title, f_title, w - 160, max_lines=4)
    ty = 810
    for line in lines:
        lb = draw.textbbox((0, 0), line, font=f_title)
        lw = lb[2] - lb[0]
        draw.text(((w - lw) // 2, ty), line, font=f_title, fill=(255, 255, 255))
        ty += 80

    f_foot = _load_font(30, bold=True)
    ft = f"MÖ  •  {handle}"
    fb = draw.textbbox((0, 0), ft, font=f_foot)
    draw.text(((w - (fb[2] - fb[0])) // 2, 1265), ft, font=f_foot, fill=(215, 224, 238))

    img.save(out, "JPEG", quality=95)
    return out


# ---------------------------------------------------------------------------
# 6. Haftalık Şampiyonluk ve Düşme Hattı Grafiği
# ---------------------------------------------------------------------------

def build_title_and_relegation_chart(
    standings: list[dict],
    out_path: Path | str,
    league_title: str = "SÜPER LİG PUAN FARKI",
    handle: str = "@mansetotesispor",
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1350
    img = _gradient_bg((w, h), top=(8, 13, 25), bottom=(6, 9, 18))
    draw = ImageDraw.Draw(img)

    ordered = sorted(standings, key=lambda x: int(x.get("points", 0)), reverse=True)
    top5 = ordered[:5]
    bot4 = ordered[-4:] if len(ordered) >= 9 else ordered[5:]

    draw.rounded_rectangle([72, 68, 360, 122], radius=27, fill=(56, 189, 248))
    draw.text((100, 80), "HAFTALIK ÖZET", font=_load_font(28, bold=True), fill=(8, 12, 22))
    draw.text((72, 148), league_title.upper()[:28], font=_load_font(54, bold=True), fill=(250, 252, 255))

    def _draw_group(title_lbl: str, rows: list[dict], start_y: int, bar_color: tuple[int, int, int]):
        draw.text((72, start_y), title_lbl, font=_load_font(30, bold=True), fill=bar_color)
        y = start_y + 52
        max_pts = max((int(r.get("points", 0)) for r in rows), default=1) or 1
        bar_max_w = 500
        for r in rows:
            team = str(r.get("team", ""))[:18]
            pts = int(r.get("points", 0))
            draw.rounded_rectangle([72, y, w - 72, y + 72], radius=16, fill=(18, 26, 44))
            draw.text((100, y + 18), team, font=_load_font(30, bold=True), fill=(242, 246, 252))
            bw = max(24, int((pts / max_pts) * bar_max_w))
            draw.rounded_rectangle([440, y + 20, 440 + bw, y + 52], radius=12, fill=bar_color)
            draw.text((w - 145, y + 18), f"{pts} P", font=_load_font(30, bold=True), fill=(255, 255, 255))
            y += 88
        return y

    y_after_top = _draw_group("ŞAMPİYONLUK YARIŞI (İLK 5)", top5, 260, (16, 185, 129))
    _draw_group("DÜŞME HATTI (SON 4)", bot4, y_after_top + 48, (239, 68, 68))

    draw.line([(72, 1240), (w - 72, 1240)], fill=(45, 58, 82), width=2)
    draw.text((72, 1266), "MÖ", font=_load_font(30, bold=True), fill=(56, 189, 248))
    draw.text((138, 1268), handle, font=_load_font(28, bold=False), fill=(205, 215, 230))

    img.save(out, "JPEG", quality=95)
    return out


# ---------------------------------------------------------------------------
# 7. Otomatik Yorum Moderasyonu ve İlk Özet Yorum
# ---------------------------------------------------------------------------

_SPAM_LINK_RE = re.compile(r"(?i)(https?://|www\.|t\.me/|bit\.ly/|tinyurl\.com|whatsapp\s*grubu|dm\s*at\s*kazan|bedava\s*bonus|bahis|casino)")
_PROFANITY_RE = re.compile(r"(?i)\b(orospu|piç|siktir|amk|aq|yarrak|pezevenk|gavat)\b")


def filter_toxic_or_spam_comment(text: str) -> tuple[bool, str]:
    t = (text or "").strip()
    if not t:
        return False, ""
    if _SPAM_LINK_RE.search(t):
        return True, "spam_or_link"
    if _PROFANITY_RE.search(t):
        return True, "profanity"
    return False, ""


def hide_spam_comments_via_api(
    media_id: str,
    access_token: str,
    requests_mod=None,
) -> dict:
    req = requests_mod or _default_requests
    if req is None or not media_id or not access_token:
        return {"checked": 0, "hidden": 0}
    try:
        import account_guard
        if not account_guard.comment_cleanup_allowed():  # en sık 6 saatte bir, son yayından 30 dk sonra
            return {"checked": 0, "hidden": 0, "skipped": True}
        account_guard.note_comment_cleanup()
    except ImportError:
        pass
    checked = 0
    hidden = 0
    try:
        r = req.get(
            f"{GRAPH_BASE}/{media_id}/comments",
            params={"fields": "id,text", "access_token": access_token, "limit": 25},
            timeout=15,
        )
        data = r.json().get("data", []) if getattr(r, "status_code", 0) == 200 else []
        for c in data:
            checked += 1
            bad, _ = filter_toxic_or_spam_comment(c.get("text", ""))
            if bad and c.get("id"):
                hr = req.post(
                    f"{GRAPH_BASE}/{c['id']}",
                    params={"hide": "true", "access_token": access_token},
                    timeout=15,
                )
                if getattr(hr, "status_code", 0) == 200:
                    hidden += 1
    except Exception:
        pass
    return {"checked": checked, "hidden": hidden}


def post_first_summary_comment(
    media_id: str,
    summary_text: str,
    access_token: str,
    requests_mod=None,
) -> dict:
    req = requests_mod or _default_requests
    if req is None or not media_id or not access_token or not summary_text:
        return {"posted": False}
    try:
        import account_guard
        if not account_guard.first_comment_enabled():  # kendi gönderiye otomatik yorum spam sinyali: varsayılan kapalı
            return {"posted": False, "disabled": True}
    except ImportError:
        pass
    message = f"Detaylar ve kaynak özeti 👇\n{summary_text.strip()}"[:1800]
    try:
        r = req.post(
            f"{GRAPH_BASE}/{media_id}/comments",
            params={"message": message, "access_token": access_token},
            timeout=15,
        )
        ok = getattr(r, "status_code", 0) in (200, 201)
        return {"posted": ok, "id": r.json().get("id") if ok else None}
    except Exception as e:
        return {"posted": False, "error": str(e)[:120]}


# ---------------------------------------------------------------------------
# 8. Haftalık Ekonomi % Değişim Kartı (Haber)
# ---------------------------------------------------------------------------

def build_weekly_economy_delta_card(
    items: list[dict],
    out_path: Path | str,
    title: str = "HAFTALIK EKONOMİ ÖZETİ",
    subtitle: str = "Geçen haftaya göre % değişim",
    handle: str = "@manset.otesi",
) -> Path:
    """
    items: [{"label": "USD/TRY", "value": "51,42", "pct": 0.85}, ...]
    1080x1350 koyu dergi estetiğinde haftalık % değişim kartı üretir.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1350
    img = _gradient_bg((w, h), top=(8, 13, 25), bottom=(6, 9, 18))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([72, 68, 340, 122], radius=27, fill=(245, 197, 66))
    draw.text((102, 80), "EKONOMİ", font=_load_font(28, bold=True), fill=(10, 14, 24))
    draw.text((72, 152), title.upper()[:28], font=_load_font(52, bold=True), fill=(250, 252, 255))
    draw.text((72, 224), subtitle[:44], font=_load_font(30, bold=False), fill=(175, 190, 212))

    y = 320
    for it in (items or [])[:6]:
        label = str(it.get("label", ""))[:20]
        val = str(it.get("value", ""))[:16]
        pct = float(it.get("pct", 0.0))
        is_up = pct > 0
        is_down = pct < 0
        col = (16, 185, 129) if is_up else ((239, 68, 68) if is_down else (148, 163, 184))
        sign = "+" if is_up else ""
        pct_txt = f"{sign}{pct:.2f}%".replace(".", ",")

        draw.rounded_rectangle([72, y, w - 72, y + 122], radius=22, fill=(18, 26, 44))
        draw.rounded_rectangle([72, y, 86, y + 122], radius=7, fill=col)
        draw.text((112, y + 36), label, font=_load_font(38, bold=True), fill=(245, 248, 252))
        draw.text((530, y + 36), val, font=_load_font(38, bold=True), fill=(255, 255, 255))

        draw.rounded_rectangle([790, y + 30, w - 98, y + 92], radius=31, fill=col)
        lum = 0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]
        tcol = (10, 14, 24) if lum > 155 else (255, 255, 255)
        pb = draw.textbbox((0, 0), pct_txt, font=_load_font(30, bold=True))
        pw = pb[2] - pb[0]
        draw.text((790 + ((w - 98 - 790) - pw) // 2, y + 43), pct_txt, font=_load_font(30, bold=True), fill=tcol)
        y += 146

    draw.line([(72, 1240), (w - 72, 1240)], fill=(45, 58, 82), width=2)
    draw.text((72, 1266), "MÖ", font=_load_font(30, bold=True), fill=(245, 197, 66))
    draw.text((138, 1268), handle, font=_load_font(28, bold=False), fill=(205, 215, 230))

    img.save(out, "JPEG", quality=95)
    return out


# ---------------------------------------------------------------------------
# 9. Gol Krallığı ve Asist Liderliği Kartı (Spor)
# ---------------------------------------------------------------------------

def build_top_scorers_card(
    leaders: list[dict],
    out_path: Path | str,
    title: str = "GOL VE ASİST KRALLIĞI",
    badge: str = "LİDERLER",
    handle: str = "@mansetotesispor",
) -> Path:
    """
    leaders: [{"player": "Ad Soyad", "team": "Kulüp", "goals": 12, "assists": 4}, ...]
    1080x1350 koyu yayın estetiğinde haftalık gol/asist sıralama kartı üretir.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1350
    img = _gradient_bg((w, h), top=(8, 13, 25), bottom=(6, 9, 18))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([72, 68, 300, 122], radius=27, fill=(56, 189, 248))
    draw.text((102, 80), badge.upper()[:14], font=_load_font(28, bold=True), fill=(10, 14, 24))
    draw.text((72, 152), title.upper()[:28], font=_load_font(52, bold=True), fill=(250, 252, 255))

    y = 265
    for idx, row in enumerate((leaders or [])[:7], 1):
        player = str(row.get("player", ""))[:22]
        team = str(row.get("team", ""))[:18]
        goals = int(row.get("goals", 0))
        assists = int(row.get("assists", 0))

        draw.rounded_rectangle([72, y, w - 72, y + 114], radius=20, fill=(18, 26, 44))
        rank_col = (245, 197, 66) if idx == 1 else (56, 189, 248)
        draw.rounded_rectangle([96, y + 26, 158, y + 88], radius=16, fill=rank_col)
        draw.text((118, y + 39), str(idx), font=_load_font(32, bold=True), fill=(10, 14, 24))

        draw.text((184, y + 22), player, font=_load_font(34, bold=True), fill=(248, 250, 252))
        draw.text((184, y + 66), team, font=_load_font(24, bold=False), fill=(165, 180, 202))

        stat_txt = f"{goals} G  •  {assists} A"
        draw.text((w - 285, y + 38), stat_txt, font=_load_font(30, bold=True), fill=(16, 185, 129))
        y += 132

    draw.line([(72, 1240), (w - 72, 1240)], fill=(45, 58, 82), width=2)
    draw.text((72, 1266), "MÖ", font=_load_font(30, bold=True), fill=(56, 189, 248))
    draw.text((138, 1268), handle, font=_load_font(28, bold=False), fill=(205, 215, 230))

    img.save(out, "JPEG", quality=95)
    return out


# ---------------------------------------------------------------------------
# 10. Resmî Kulüp / Kurum Önceliği (Dört Büyükler + Devlet Kurumları)
# ---------------------------------------------------------------------------

OFFICIAL_CLUB_KEYWORDS = {
    "FENERBAHÇE RESMÎ": ("fenerbahce.org", "fenerbahçe sk", "kulübümüzden açıklama", "fenerbahçe kulübü"),
    "GALATASARAY RESMÎ": ("galatasaray.org", "galatasaray sk", "galatasaray kulübü"),
    "BEŞİKTAŞ RESMÎ": ("bjk.com.tr", "beşiktaş jk", "beşiktaş kulübü"),
    "TRABZONSPOR RESMÎ": ("trabzonspor.org.tr", "trabzonspor kulübü"),
}


def detect_official_club_or_agency_priority(
    title: str,
    summary: str = "",
    source_name: str = "",
    url: str = "",
) -> tuple[bool, str, int]:
    """Resmî devlet kurumları veya Dört Büyükler resmî açıklamalarına üst öncelik puanı verir."""
    is_ag, label, boost = detect_official_priority_source(title, summary, source_name)
    if is_ag:
        return True, label, boost

    blob = f"{title} {summary} {source_name} {url}".lower()
    for club_lbl, kws in OFFICIAL_CLUB_KEYWORDS.items():
        if any(k in blob for k in kws):
            return True, club_lbl, 35
    return False, "", 0


# ---------------------------------------------------------------------------
# 11. Otomatik posted.json Arşiv Budama (30 Günlük Temizlik)
# ---------------------------------------------------------------------------

def prune_posted_json_state(data: dict, keep_days: int = 30, max_list_items: int = 600) -> dict:
    """
    posted.json şişmesini önlemek için eski kayıtları 30 gün / güvenli üst sınıra göre budar.
    """
    from datetime import datetime, timezone, timedelta

    if not isinstance(data, dict):
        return {}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).strftime("%Y-%m-%d")

    # daily_counts: {"YYYY-MM-DD": {...}}
    dc = data.get("daily_counts")
    if isinstance(dc, dict):
        data["daily_counts"] = {k: v for k, v in dc.items() if str(k) >= cutoff}

    # daily_summary_posted_dates: ["YYYY-MM-DD", ...]
    ds = data.get("daily_summary_posted_dates")
    if isinstance(ds, list):
        data["daily_summary_posted_dates"] = sorted({str(d) for d in ds if str(d) >= cutoff})[-keep_days:]

    # posted_scores: ["YYYY-MM-DD|...", ...]
    ps = data.get("posted_scores")
    if isinstance(ps, list):
        data["posted_scores"] = [s for s in ps if str(s)[:10] >= cutoff][-max_list_items:]

    # urls & recent_topics safe cap
    for k in ("urls", "recent_topics"):
        if isinstance(data.get(k), list) and len(data[k]) > max_list_items:
            data[k] = data[k][-max_list_items:]

    return data
