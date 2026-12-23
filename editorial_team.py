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
    r"(?<!\S)[×+<>‹›]+(?!\S)"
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
        if is_breaking and not article.get("desk_major_event") and (article.get("corroborations", 1) < 2 or article.get("trusted_corroborations", 0) < 1):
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


# ---------------------------------------------------------------------------
# ÇAPRAZ KONTROL & YETKİ SEVİYESİ (KÜÇÜK DÜZELTME = OTO, BÜYÜK = TELEGRAM ONAY)
# ---------------------------------------------------------------------------

AUTO_FIX_RULES = frozenset({
    "html_entity_unescape",
    "ui_boilerplate_strip",
    "agency_boilerplate_strip",
    "turkish_club_spelling",
    "chronological_match_sort",
    "redundant_datetime_row_strip",
    "espn_house_footer_strip",
    "hd_auto_upscale",
    "tv_channel_badge_append",
    "live_match_auto_reject",
})

MAJOR_APPROVAL_RULES = frozenset({
    "schedule_change",
    "daily_limit_change",
    "source_add_or_remove",
    "league_add_or_remove",
    "template_redesign",
    "unverified_breaking_override",
    "policy_or_tone_change",
    "token_or_workflow_change",
})


def classify_change_severity(change_key: str) -> str:
    """
    'AUTO_FIX' -> Editör/asistan sormadan kendi düzeltir.
    'ASK_USER' -> Kritik değişiklik; Telegram'dan kullanıcıya sorulur.
    """
    key = (change_key or "").strip().lower()
    if key in MAJOR_APPROVAL_RULES:
        return "ASK_USER"
    if key in AUTO_FIX_RULES:
        return "AUTO_FIX"
    return "ASK_USER" if any(k in key for k in ("limit", "cron", "schedule", "template", "breaking", "source", "league", "workflow")) else "AUTO_FIX"


def request_editor_approval_if_major(
    change_key: str,
    summary: str,
    bot_label: str = "Manşet Ötesi",
    notify_fn=None,
) -> dict:
    """Önemli bir güncelleme varsa Telegram üzerinden onay ister; ufak düzeltmelerde sormadan devam eder."""
    severity = classify_change_severity(change_key)
    if severity == "AUTO_FIX":
        return {"approved": True, "severity": "AUTO_FIX", "asked_user": False, "action": "auto_applied"}

    msg = (
        f"[{bot_label}] Editör Onayı Gerekiyor\n"
        f"Tür: {change_key}\n"
        f"Özet: {summary}\n"
        f"Not: Onayın gelmeden bu büyük değişiklik uygulanmadı."
    )
    notified = False
    if callable(notify_fn):
        try:
            res = notify_fn(f"{bot_label} • Editör Onayı", msg, level="warn")
            notified = bool(res.get("sent")) if isinstance(res, dict) else bool(res)
        except Exception:
            notified = False
    return {
        "approved": False,
        "severity": "ASK_USER",
        "asked_user": notified,
        "action": "held_for_user_approval",
        "message": msg,
    }


def cross_check_team_pipeline(
    title: str,
    summary: str = "",
    rows: list[str] | None = None,
    footer_source: str = "",
    is_house_card: bool = False,
    img_width: int = 1280,
    img_height: int = 720,
    img_sharpness: float = 25.0,
    pending_major_changes: list[dict] | None = None,
    bot_label: str = "Manşet Ötesi",
    notify_fn=None,
) -> dict:
    """
    5 Editör/Asistan + Paylaşım Uzmanı birbirini çapraz kontrol eder:
    1. Araştırma Asistanı -> Canlı maç / spam kontrolü
    2. Dil & İçerik Editörü -> HTML entity + UI/ajans çöpü temizliği (oto düzeltme)
    3. Görsel & HD Kalite Asistanı -> Minimum HD (800x450+) & netlik (>=8.5)
    4. Tasarım & Sıralama Editörü -> House card footer + gereksiz Tarih/Saat temizliği (oto düzeltme)
    5. Çapraz Kontrol Asistanı -> Tüm 4 aşamanın tutarlılık kontrolü + büyük değişiklik denetimi
    6. Paylaşım Uzmanı -> Son onay / ret veya Telegram onay bekleme
    """
    audit_log: list[str] = []
    auto_fixes: list[str] = []
    held_major: list[dict] = []

    # 1. Araştırma Asistanı
    if is_live_match_junk(title, summary):
        audit_log.append("1_Arastirma: RED (CANLI_MAC_YASAK)")
        return {"approved": False, "stage": "Arastirma Asistani", "reason": "CANLI_MAC_YASAK", "audit_log": audit_log}
    audit_log.append("1_Arastirma: OK")

    # 2. Dil & İçerik Editörü (ufak düzeltmeleri kendi yapar)
    t_clean = strip_ui_junk(strip_agency_boilerplate(deep_unescape_html(title or "")))
    s_clean = strip_ui_junk(strip_agency_boilerplate(deep_unescape_html(summary or "")))
    if t_clean != (title or "") or s_clean != (summary or ""):
        auto_fixes.append("ui_or_html_cleanup")
    audit_log.append("2_Dil_Editoru: OK")

    # 3. Görsel & HD Kalite Asistanı
    if img_width < 800 or img_height < 450 or img_sharpness < 8.5:
        audit_log.append(f"3_Gorsel_HD: RED ({img_width}x{img_height}, netlik={img_sharpness:.1f})")
        return {"approved": False, "stage": "Gorsel HD Asistani", "reason": "DUSUK_KALITE_GORSEL", "audit_log": audit_log}
    audit_log.append(f"3_Gorsel_HD: OK ({img_width}x{img_height}, netlik={img_sharpness:.1f})")

    # 4. Tasarım & Sıralama Editörü
    ok_audit, reasons, cleaned = strict_pre_publish_audit(
        t_clean, s_clean, rows=rows, footer_source=footer_source, is_house_card=is_house_card
    )
    if not ok_audit:
        audit_log.append(f"4_Tasarim_Siralama: RED ({reasons})")
        return {"approved": False, "stage": "Tasarim Editörü", "reason": ",".join(reasons), "audit_log": audit_log}
    if reasons:
        auto_fixes.extend(reasons)
    audit_log.append("4_Tasarim_Siralama: OK")

    # 5. Çapraz Kontrol Asistanı (büyük değişiklik varsa Telegram'dan kullanıcıya sor)
    for ch in pending_major_changes or []:
        res = request_editor_approval_if_major(
            ch.get("key", ""), ch.get("summary", ""), bot_label=bot_label, notify_fn=notify_fn
        )
        if not res["approved"]:
            held_major.append(res)
    if held_major:
        audit_log.append(f"5_Capraz_Kontrol: ONAY_BEKLIYOR ({len(held_major)} buyuk degisiklik)")
    else:
        audit_log.append("5_Capraz_Kontrol: OK")

    # 6. Paylaşım Uzmanı (son kapı)
    if held_major:
        audit_log.append("6_Paylasim_Uzmani: BEKLEMEDE (Kullanici onayi bekleniyor)")
        return {
            "approved": False,
            "stage": "Paylasim Uzmani",
            "reason": "KULLANICI_ONAYI_GEREKLI",
            "auto_fixes": auto_fixes,
            "held_major": held_major,
            "cleaned": cleaned,
            "audit_log": audit_log,
        }

    audit_log.append("6_Paylasim_Uzmani: ONAYLANDI (6/6)")
    return {
        "approved": True,
        "stage": "Paylasim Uzmani",
        "auto_fixes": auto_fixes,
        "held_major": [],
        "cleaned": cleaned,
        "audit_log": audit_log,
    }


# --- 24 SAATLİK KONU / KİŞİ TEKRAR KİLİDİ (FARKLI SİTEDEN AYNI HABERİ ENGELLER) ---
_TOPIC_STOPWORDS = frozenset({
    "ve", "ile", "bir", "bu", "da", "de", "için", "olan", "çok", "son", "dakika",
    "yeni", "açıklama", "uyarı", "uyarısı", "mesaj", "mesajı", "dedi", "söyledi",
    "oldu", "olabilir", "göre", "kadar", "daha", "sonra", "önce", "olarak", "haber",
})


# Tek başına olay kanıtı olmayan sözcükler: yalnız bunlar ortaksa iki haber aynı sayılmaz (23.12.2026: Göktürk istifası,
# "istifa / tek / açıkladı" yüzünden TFF Başkanı haberiyle karıştı ve atlandı)
_TOPIC_GENERIC = frozenset({
    "tek", "açıkladı", "açıklandı", "duyurdu", "istifa", "etti", "resmen", "resmi", "karar", "belli", "şartını",
})


def extract_topic_signature(title: str) -> set[str]:
    """Başlıktan anlamlı konu/kişi kelimelerini çıkarır."""
    words = re.findall(r"[a-zçğıöşü0-9]{3,}", (title or "").lower())
    return {w for w in words if w not in _TOPIC_STOPWORDS}


def is_same_topic_within_24h(title: str, recent_titles: list[str], min_overlap: int = 3) -> tuple[bool, str]:
    """
    Farklı haber sitesinden, farklı fotoğraf ve farklı linkle gelse bile
    aynı olayı (ör: 'Bakan Bolat AB Made in EU') yakalar.
    """
    sig = extract_topic_signature(title)
    if len(sig) < min_overlap:
        return False, ""
    for prev in recent_titles or []:
        prev_sig = extract_topic_signature(prev)
        shared = sig & prev_sig
        if not shared - _TOPIC_GENERIC:
            continue
        if len(shared) >= min_overlap:
            return True, f"eslesen_konu={sorted(shared)[:5]}"
        if len(sig) >= 4 and len(prev_sig) >= 4:
            jaccard = len(shared) / max(1, len(sig | prev_sig))
            if jaccard >= 0.45:
                return True, f"benzerlik={jaccard:.2f}"
    return False, ""
