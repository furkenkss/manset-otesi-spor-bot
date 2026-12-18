"""Metin/UI Temizliği, Türkçe Yayıncı Bilgileri ve 6 Kişilik Otonom Editör + Paylaşım Uzmanı Modülü."""
import html
import re
from pathlib import Path
from media_hd import enhance_image_to_hd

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
    r"(?<!\S)[×+\-<>‹›]+(?!\S)"
    r")",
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

LEAGUE_TV_CHANNELS_TR = {
    "süper lig": "beIN Sports",
    "pl": "beIN Sports",
    "premier lig": "beIN Sports",
    "ligue 1": "beIN Sports",
    "la liga": "S Sport",
    "bundesliga": "S Sport",
    "serie a": "S Sport",
    "şamp. ligi": "TRT / tabii",
    "avrupa ligi": "TRT / tabii",
    "konf. ligi": "TRT / tabii",
    "euroleague": "S Sport",
    "nba": "S Sport",
}


def get_league_tv_channel(league_label: str) -> str:
    return LEAGUE_TV_CHANNELS_TR.get((league_label or "").strip().lower(), "")


def append_tv_channel_to_row(row: str) -> str:
    m = re.search(r"\(([^)]+)\)", row or "")
    if m:
        ch = get_league_tv_channel(m.group(1))
        if ch and ch.lower() not in row.lower():
            return f"{row} • {ch}"
    return row


def deep_unescape_html(text: str) -> str:
    """Çift/üç kat kodlanmış HTML entity karakterlerini (&#039;, &amp;, &apos;, \xa0) tamamen çözer."""
    out = str(text or "")
    for _ in range(4):
        nxt = html.unescape(out)
        if nxt == out:
            break
        out = nxt
    out = out.replace("&#039;", "'").replace("&#39;", "'").replace("&apos;", "'").replace("\xa0", " ")
    return out


def strip_agency_boilerplate(text: str) -> str:
    if not text:
        return ""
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
    return re.sub(r"[ \t]+", " ", out).strip()


def strip_ui_junk(text: str) -> str:
    t = deep_unescape_html(text or "")
    t = re.sub(
        r"^.*?(?:Linki\s+Kopyala|Bağlantıyı\s+Kopyala|Flipboard|NSosyal)\s*(?:(?:AA|İHA|DHA)\b)?\s*"
        r"(?:Oluşturulma\s+Tarihi\s*:\s*[^\n]{0,36}?\d{1,2}:\d{2})?\s*",
        "",
        t,
        flags=re.IGNORECASE,
    )
    t = UI_JUNK_RE.sub(" ", t)
    t = re.sub(r"^(?:AA|İHA|DHA)\s+(?=\S)", "", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def run_publishing_specialist(
    context_label: str,
    article: dict,
    caption: str,
    image_path: Path | None = None,
    rows: list[str] | None = None,
    footer_note: str = "",
    is_breaking: bool = False,
    is_house_card: bool = False,
    is_sports_bot: bool = False,
    sports_exclude_keywords: tuple = (),
    normalize_fn=None,
    sort_rows_fn=None,
    summary_cb=None,
) -> tuple[bool, dict, str]:
    """5 Editör/Asistan + Paylaşım Uzmanı boru hattı (bağımsız modüler sürüm)."""
    handle = "@mansetotesispor" if is_sports_bot else "@manset.otesi"
    cur_cap = caption or ""
    cur_rows = rows
    cur_footer = footer_note
    notes = []

    def _log(stage: str, msg: str):
        if callable(summary_cb):
            summary_cb(stage, context_label, msg)

    def _clean(txt: str) -> str:
        out = strip_agency_boilerplate(strip_ui_junk(deep_unescape_html(txt or ""))).strip()
        if callable(normalize_fn):
            out = normalize_fn(out)
        return out

    for attempt in range(1, 3):
        # 1. Araştırma Asistanı
        full_l = f"{article.get('title', '')} {article.get('summary', '')}".lower()
        if not is_sports_bot and sports_exclude_keywords and any(k in full_l for k in sports_exclude_keywords):
            _log("PAYLAŞIM UZMANI - RED", "Araştırma RED: spor haberi engellendi")
            return False, {}, "Araştırma RED: spor haberi engellendi"
        if is_breaking and (article.get("corroborations", 1) < 2 or article.get("trusted_corroborations", 0) < 1):
            _log("PAYLAŞIM UZMANI - RED", "Araştırma RED: son dakika yetersiz teyit")
            return False, {}, "Araştırma RED: son dakika yetersiz teyit"
        notes.append("Araştırma OK")

        # 2. Dil & İçerik Editörü
        article["title"] = _clean(article.get("title", ""))
        article["summary"] = _clean(article.get("summary", ""))
        cur_cap = _clean(cur_cap)
        if cur_rows is not None:
            cur_rows = [_clean(str(r)) for r in cur_rows]
        if len(article["title"]) < 18:
            _log("PAYLAŞIM UZMANI - RED", "Dil Editörü RED: başlık çok kısa")
            return False, {}, "Dil Editörü RED: başlık çok kısa"
        notes.append("Dil OK")

        # 3. Görsel & HD Kalite Asistanı
        if image_path is not None:
            ok_img, img_msg = enhance_image_to_hd(image_path, min_w=1280, min_h=720)
            if not ok_img:
                _log("PAYLAŞIM UZMANI - RED", f"Görsel HD RED: {img_msg}")
                return False, {}, f"Görsel HD RED: {img_msg}"
            notes.append(img_msg)

        # 4. Tasarım & Sıralama Editörü
        if is_house_card:
            if any(k in (cur_footer or "").lower() for k in ("fikstür:", "espn", "kaynak:", "veri:")):
                cur_footer = ""
            cur_cap = "\n".join(ln for ln in cur_cap.splitlines() if not ln.strip().lower().startswith(("kaynak:", "fikstür:"))).strip()
        if is_sports_bot and cur_rows is not None and callable(sort_rows_fn):
            cur_rows, r_fixes = sort_rows_fn(cur_rows)
            notes.extend(r_fixes)

        # 5. Çapraz Kontrol Asistanı
        blob = " ".join([article["title"], article["summary"], cur_cap, " ".join(cur_rows or [])]).lower()
        bad_art = next((a for a in FORBIDDEN_CARD_ARTIFACTS if a in blob), None)
        if bad_art or re.search(r"&(?:#\d+|#x[0-9a-fA-F]+|amp|apos|quot);", blob):
            if attempt == 1:
                cur_cap = _clean(cur_cap)
                notes.append("Yeniden düzenleme #2")
                continue
            reason = f"Çapraz Kontrol RED: {bad_art or 'HTML entity'}"
            _log("PAYLAŞIM UZMANI - RED", reason)
            return False, {}, reason

        # 6. Paylaşım Uzmanı son imza kontrolü
        if handle not in cur_cap.lower():
            cur_cap = cur_cap.rstrip() + f"\n{handle}"
        summary_msg = f"6/6 ONAY (tur={attempt}): " + ", ".join(dict.fromkeys(notes))[:180]
        _log("PAYLAŞIM UZMANI - ONAY", summary_msg)
        return True, {
            "title": article["title"],
            "summary": article["summary"],
            "caption": cur_cap,
            "rows": cur_rows,
            "footer_note": cur_footer,
        }, summary_msg

    return False, {}, "PAYLAŞIM UZMANI RED"


# --- EK SERT KURALLAR (CANLI MAÇ, ESPN, GEREKSİZ TARİH/SAAT YASAĞI) ---
LIVE_MATCH_BLOCKLIST_RE = re.compile(
    r"(?i)(\bcanlı\s*maç\b|\bmaç\s*canlı\b|\bcanlı\s*anlatım\b|\bcanlı\s*skor\b|"
    r"\bcanlı\s*izle\b|\bcanlı\s*yayın\b|\bdakika\s*dakika\b|\bcanlı:\b|"
    r"\bsaat\s*kaçta\b.*\bhangi\s*kanalda\b|\bmuhtemel\s*11\b)"
)

REDUNDANT_DATE_TIME_ROW_RE = re.compile(
    r"(?i)\btarih:\s*\d{2}\.\d{2}\.\d{4}\s*[•\-|]?\s*saat:"
)

FORBIDDEN_HOUSE_FOOTER_RE = re.compile(
    r"(?i)\b(skor|fikstür|fikstur|kaynak)\s*:\s*espn\b"
)


def is_live_match_junk(title: str, summary: str = "") -> bool:
    """Canlı maç anlatımı / canlı skor / saat kaçta türü içerikleri kesin olarak engeller."""
    return bool(LIVE_MATCH_BLOCKLIST_RE.search(f"{title or ''} {summary or ''}"))


def sanitize_match_result_rows(headline: str, rows: list[str]) -> list[str]:
    """Maç sonucu kartında başlık tekrarı, gereksiz Tarih/Saat ve jenerik satırları temizler."""
    hl_norm = re.sub(r"\s+", " ", (headline or "").strip().lower())
    clean: list[str] = []
    for r in rows or []:
        rr = re.sub(r"\s+", " ", str(r or "").strip())
        if not rr:
            continue
        if rr.lower() == hl_norm:
            continue
        if REDUNDANT_DATE_TIME_ROW_RE.search(rr):
            continue
        if re.fullmatch(r"(?i)[a-zçğıöşü0-9\s]+•\s*maç\s*sonucu", rr):
            continue
        if FORBIDDEN_HOUSE_FOOTER_RE.search(rr):
            continue
        clean.append(rr)
    return clean


def strict_pre_publish_audit(
    title: str,
    summary: str = "",
    rows: list[str] | None = None,
    footer_source: str = "",
    is_house_card: bool = False,
) -> tuple[bool, list[str], dict]:
    """
    Paylaşım Uzmanı son sert denetim kapısı:
    - Canlı maç / canlı anlatım haberlerini REDDEDER
    - House card içinde Kaynak/Skor/Fikstür: ESPN kalıntısını TEMİZLER
    - Maç sonucu satırlarında tekrar başlık ve 'Tarih: ... Saat: ...' bilgisini SİLER
    """
    reasons: list[str] = []
    if is_live_match_junk(title, summary):
        reasons.append("CANLI_MAC_YASAK")
        return False, reasons, {
            "title": title, "summary": summary, "rows": rows or [], "footer_source": footer_source
        }

    fixed_rows = sanitize_match_result_rows(title, rows or [])
    if rows and len(fixed_rows) != len(rows):
        reasons.append("GEREKSIZ_SATIR_TEMIZLENDI")

    fixed_footer = footer_source or ""
    if is_house_card or FORBIDDEN_HOUSE_FOOTER_RE.search(fixed_footer):
        if fixed_footer:
            reasons.append("ESPN_OR_SOURCE_FOOTER_KALDIRILDI")
        fixed_footer = ""

    return True, reasons, {
        "title": title,
        "summary": summary,
        "rows": fixed_rows,
        "footer_source": fixed_footer,
    }
