"""Yapay zekâ çizim/illüstrasyon görselleri (Cloudflare Workers AI, FLUX.1 schnell, ücretsiz katman).

Maç anlarını gerçek yayın karesi yerine çizim olarak anlatır: 2x2 ızgara + her karede kalın, yoğun (condensed)
beyaz başlık. Figürler kasıtlı olarak yüzsüz manken gibidir; gerçek kişi adı ASLA prompta girmez (yalnız kulüp
forma renkleri). Anahtarlar: CF_ACCOUNT_ID, CF_API_TOKEN (değerler asla loglanmaz).
Kota: günde en çok DAILY_CAP görsel, sayaç `posted.json` > `ai_illustrations[YYYY-MM-DD]`.
"""
import base64
import io
import os
import random
import re
import subprocess
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

import takim_logo
from contrast import text_on

CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_URL = "https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/" + CF_MODEL
DAILY_CAP = 40  # FLUX.1 schnell ~80, FLUX.2 klein 4B ~110 nöron/görsel: 40 görsel < 4.500 nöron (ücretsiz günlük 10.000)
GOLD = (232, 185, 60)

STYLE = ("flat vector sports illustration, bold clean comic style, cel shading, stylized faceless mannequin "
         "footballers with smooth featureless heads, no facial features, no text, no letters, no numbers, no logos, "
         "no stars, no crests, no badges, no emblems, no watermark, dramatic stadium floodlights, vertical composition")

# Fotoğraftan çizim (img2img): FLUX.2 [klein] 4B, girdi görselli düzenleme (ücretsiz katmanda ~110 nöron/görsel).
# Girdi görseli 512x512'den küçük olmalı (Workers AI sınırı). Model adı CF_IMG2IMG_MODEL ile değiştirilebilir.
CF_EDIT_MODEL = os.environ.get("CF_IMG2IMG_MODEL", "").strip() or "@cf/black-forest-labs/flux-2-klein-4b"
CF_EDIT_URL = "https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{model}"
EDIT_PROMPT = (
    "Turn image 0 into a clean flat 2D vector illustration, bold comic style with simple cel shading. "
    "Keep the same composition, camera angle, player poses and positions, the ball and the goal. "
    "Draw every person with simple correct anatomy (one head, two arms, two hands, two legs) and a smooth blank "
    "head without eyes, nose or mouth. Shirts and shorts are plain solid colours ({kits}) with no numbers, no "
    "letters, no crests, no badges, no stars and no sponsor logos. Replace advertising boards, scoreboards and "
    "crowds with simple blurred colour shapes. No text anywhere, no watermark, not photorealistic.")


def enabled() -> bool:
    """Kapalı (kullanıcı isteği 23.12.2026: manken figürlü çizim videoları paylaşılmasın). Yalnız AI_ILLUSTRATION=1
    ve CF anahtarları tanımlıyken açılır; kapalıyken haber fotoğraf montajına, maç sonu maç akışı videosuna döner."""
    if os.environ.get("AI_ILLUSTRATION", "").strip() != "1":
        return False
    return bool(os.environ.get("CF_ACCOUNT_ID", "").strip() and os.environ.get("CF_API_TOKEN", "").strip())


# ==========================================================
# Cloudflare Workers AI
# ==========================================================
def _redact(msg: str) -> str:
    """Hata metninden token/hesap kimliğini ayıklar."""
    s = str(msg)
    for k in ("CF_API_TOKEN", "CF_ACCOUNT_ID"):
        v = os.environ.get(k, "").strip()
        if v:
            s = s.replace(v, "***")
    return s[:300]


def _decode_image(js) -> bytes | None:
    if not isinstance(js, dict):
        return None
    res = js.get("result") if isinstance(js.get("result"), dict) else js
    b64 = res.get("image") if isinstance(res, dict) else None
    if not b64 or not isinstance(b64, str):
        return None
    try:
        return base64.b64decode(b64)
    except Exception:
        return None


def _image_ok(raw: bytes) -> Image.Image | None:
    """Açılıyor, en az 512 px ve neredeyse tek renk/boş değil."""
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        im = im.convert("RGB")
    except Exception:
        return None
    if min(im.size) < 512:
        return None
    sd = ImageStat.Stat(im.resize((64, 64))).stddev
    if sum(sd) / 3.0 < 6.0:
        return None
    return im


def cf_generate(prompt: str, out_path, seed: int | None = None, steps: int = 6) -> bool:
    """FLUX schnell ile tek görsel üretir ve out_path'e JPEG yazar. Başarısızlıkta False."""
    acc = os.environ.get("CF_ACCOUNT_ID", "").strip()
    tok = os.environ.get("CF_API_TOKEN", "").strip()
    if not acc or not tok:
        return False
    # Not: flux-1-schnell REST şeması "seed" kabul etmiyor (400 "Additional properties '/seed' not allowed")
    body = {"prompt": prompt, "steps": max(1, min(int(steps), 8))}
    headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    for attempt in range(2):
        try:
            r = requests.post(CF_URL.format(acc=acc), headers=headers, json=body, timeout=60)
            code = getattr(r, "status_code", 0)
            if code == 429 or code >= 500:
                print(f"Workers AI geçici hata ({code}); {'yeniden denenecek' if attempt == 0 else 'vazgeçildi'}.")
                if attempt == 0:
                    time.sleep(5)
                    continue
                return False
            if code != 200:
                print(f"Workers AI yanıt vermedi ({code}): {_redact(str(getattr(r, 'text', ''))[:300])}")
                return False
            raw = _decode_image(r.json())
            im = _image_ok(raw) if raw else None
            if im is None:
                print("Workers AI görseli geçersiz/boş; atlandı.")
                return False
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            im.save(out_path, "JPEG", quality=92)
            return True
        except Exception as exc:
            print(f"Workers AI hatası: {_redact(exc)}")
            if attempt == 0:
                time.sleep(5)
                continue
            return False
    return False


# ==========================================================
# Günlük kota
# ==========================================================
def _today() -> str:
    return time.strftime("%Y-%m-%d")


def quota_remaining(data: dict | None, day: str | None = None) -> int:
    if data is None:
        return DAILY_CAP
    day = day or _today()
    used = int((data.get("ai_illustrations") or {}).get(day, 0) or 0)
    return max(0, DAILY_CAP - used)


def consume_quota(data: dict | None, n: int = 1, day: str | None = None) -> bool:
    """n görsellik kotayı düşer; yetmiyorsa hiçbir şey düşmeden False. 7 günden eski anahtarları siler."""
    if data is None:
        return True
    day = day or _today()
    box = data.setdefault("ai_illustrations", {})
    cut = time.strftime("%Y-%m-%d", time.localtime(time.mktime(time.strptime(day, "%Y-%m-%d")) - 7 * 86400))
    for k in [k for k in box if k < cut]:
        box.pop(k, None)
    used = int(box.get(day, 0) or 0)
    if used + n > DAILY_CAP:
        return False
    box[day] = used + n
    return True


# ==========================================================
# Kulüp renkleri ve sahne istemleri
# ==========================================================
_TR_MAP = str.maketrans({"İ": "i", "I": "ı", "Ş": "ş", "Ğ": "ğ", "Ü": "ü", "Ö": "ö", "Ç": "ç"})
_ASCII_MAP = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})


def _lower(s: str) -> str:
    return (s or "").translate(_TR_MAP).lower()


def _ascii(s: str) -> str:
    return _lower(s).translate(_ASCII_MAP)


DEFAULT_KIT = "white and blue"
CLUB_KITS = [
    (("galatasaray", "gs "), "red and yellow halves"),
    (("fenerbahce", "fener "), "yellow and navy stripes"),
    (("besiktas", "bjk"), "black and white"),
    (("trabzonspor",), "claret and sky blue"),
    (("basaksehir",), "orange and navy"),
    (("a milli", "milli takim", "turkiye milli", "ay-yildizlilar", "ay yildizlilar"), "red"),
]


def club_positions(text: str) -> list[tuple[int, str]]:
    """Metinde geçen kulüplerin (konum, forma rengi) listesi, konuma göre sıralı."""
    t = _ascii(text) + " "
    found = []
    for keys, kit in CLUB_KITS:
        pos = [t.find(k) for k in keys if t.find(k) >= 0]
        if pos:
            found.append((min(pos), kit))
    return sorted(found)


def kits_for(text: str) -> tuple[str, str]:
    """(ev sahibi, rakip) forma renkleri; bulunamayana genel varsayılan."""
    pos = club_positions(text)
    home = pos[0][1] if pos else DEFAULT_KIT
    away = pos[1][1] if len(pos) > 1 else ("white and blue" if home != "white and blue" else "dark green")
    return home, away


def club_label(text: str) -> str:
    t = _ascii(text)
    for keys, label in ((("galatasaray",), "GALATASARAY"), (("fenerbahce",), "FENERBAHÇE"), (("besiktas",), "BEŞİKTAŞ"),
                        (("trabzonspor",), "TRABZONSPOR"), (("basaksehir",), "BAŞAKŞEHİR"), (("milli",), "A MİLLİ TAKIM")):
        if any(k in t for k in keys):
            return label
    return ""


_SCENES = {
    "goal": "a faceless mannequin striker in a {home} kit striking the ball into the net past a diving goalkeeper in a {away} kit, ball flying, net rippling",
    "celebration": "faceless mannequin footballers in {home} kits celebrating together arms raised in the middle of the pitch, confetti and floodlights",
    "header": "a faceless mannequin footballer in a {home} kit leaping for a powerful header against a defender in a {away} kit",
    "penalty": "a faceless mannequin footballer in a {home} kit about to take a penalty kick, goalkeeper in a {away} kit crouching on the line, penalty spot in front",
    "var_check": "a faceless mannequin referee in black raising a hand toward a pitchside VAR monitor screen showing a blank pitch diagram, players in {home} and {away} kits waiting",
    "tackle": "a hard sliding tackle between a faceless mannequin player in a {home} kit and one in a {away} kit, grass flying, referee running in",
    "save": "a faceless mannequin goalkeeper diving full stretch to tip the ball over the bar, defenders in {home} kits behind",
    "crowd": "a roaring stadium crowd with scarves and flares in {home} colours, floodlights above, wide dramatic view",
    "transfer_signing": "a faceless mannequin figure wearing a suit jacket holding up a {home} football shirt at a signing table with a pen and contract",
    "training": "faceless mannequin footballers in {home} training bibs running drills with cones on a training pitch at sunrise",
    "coach_sideline": "a faceless mannequin coach in a dark coat gesturing on the touchline beside the dugout, players in {home} kits on the pitch behind",
    "injury": "a faceless mannequin footballer in a {home} kit sitting on the grass holding his knee, medical staff running onto the pitch with a stretcher",
}


def scene_prompt(kind: str, home_kit: str = DEFAULT_KIT, away_kit: str = "white and blue", number=None) -> str:
    """İngilizce sahne cümlesi + STYLE. Gerçek kişi adı yok; forma numarası isteğe bağlı."""
    base = _SCENES.get(kind) or _SCENES["crowd"]
    s = base.format(home=home_kit, away=away_kit)
    if number is not None and str(number).strip().isdigit():
        s += f", number {int(number)} on the back of the {home_kit} shirt"
    return f"{s}. {STYLE}"


# ==========================================================
# Haber metninden sahne seçimi (kural tabanlı)
# ==========================================================
_NUM_MIN_RE = re.compile(r"\b(\d{1,3})\s*[.']?\s*(?:dakika|dk)\b")
_SCORE_RE = re.compile(r"\b(\d{1,2})\s*[-–]\s*(\d{1,2})\b")

# (kind, regex, caption) — ilk eşleşenler öncelikli; tüm regex'ler _lower()'lanmış metne uygulanır
_RULES = [
    ("penalty", re.compile(r"\bpenalt[ıi]"), "PENALTİ"),
    ("tackle", re.compile(r"kırmızı kart|kirmizi kart|\bkart gördü|ceza aldı"), "KIRMIZI KART"),
    ("var_check", re.compile(r"\bvar\b(?= (?:inceleme|karar|kayd|hakem|odas)|['’]|,| sonras| ile)|ofsayt|inceleme|hakem|yarı otomatik"), "VAR İNCELEMESİ"),
    ("goal", re.compile(r"\bgol(?!f)|fileleri havalandırdı"), "GOL"),
    ("save", re.compile(r"kurtarış|kurtardı|kaleci"), "KURTARIŞ"),
    ("transfer_signing", re.compile(r"transfer|imza|anlaşma|sözleşme|kiralık|bonservis"), "TRANSFER"),
    ("injury", re.compile(r"sakatlık|sakatlan|sakat\b|ameliyat|çapraz bağ|kas yırtığı"), "SAKATLIK"),
    ("training", re.compile(r"antrenman|idman|kamp\b|hazırlık"), "ANTRENMAN"),
    ("coach_sideline", re.compile(r"teknik direktör|hoca|başkan(?:ı|ın)?\b.*(?:açıkla)|yönetim"), "TEKNİK DİREKTÖR"),
    ("celebration", re.compile(r"rekor|şampiyon|galibiyet|kazandı|zafer|kupa|yenerek|turladı"), "GALİBİYET"),
    ("crowd", re.compile(r"taraftar|tribün|derbi|stat\b|statlar"), "TRİBÜNLER"),
    ("header", re.compile(r"kafa vuruşu|kafayla|kafa golü"), "KAFA GOLÜ"),
]


def _caption_for(kind: str, base_cap: str, low: str, raw: str) -> str:
    """Caption haber metninden türer; uydurma bilgi yok (yalnız metinde geçen sayı kullanılır)."""
    m = _NUM_MIN_RE.search(low)
    if kind == "goal":
        if m:
            return f"{m.group(1)}. DAKİKADA GOL"
        s = _SCORE_RE.search(raw)
        if s:
            return f"GOL: {s.group(1)}-{s.group(2)}"
        return "GOL"
    if kind == "var_check":
        if "ofsayt" in low:
            return "OFSAYT İNCELEMESİ"
        if "hakem" in low and "var" not in low:
            return "HAKEM KARARI"
        if "iptal" in low:
            return "GOL İPTAL"
        return "VAR İNCELEMESİ"
    if kind == "transfer_signing":
        if "imza" in low:
            return "İMZA ATILDI" if re.search(r"imza(?:yı)? at|imzaladı|imza tören", low) else "İMZA GÜNDEMDE"
        if "kiralık" in low:
            return "KİRALIK"
        return "TRANSFER"
    if kind == "celebration":
        if "rekor" in low:
            return "YENİ REKOR"
        if "şampiyon" in low:
            return "ŞAMPİYONLUK"
        if "kupa" in low:
            return "KUPA"
        s = _SCORE_RE.search(raw)
        return f"SKOR {s.group(1)}-{s.group(2)}" if s else "GALİBİYET"
    if kind == "penalty":
        return f"{m.group(1)}. DK PENALTİ" if m else "PENALTİ"
    return base_cap


def upper_tr(s: str) -> str:
    return (s or "").replace("i", "İ").replace("ı", "I").upper()


def classify_news_scenes(title: str, summary: str = "") -> list[tuple[str, str]]:
    """Haberden en çok 4 (sahne türü, kısa BÜYÜK HARF caption) döndürür. Birincil eşleşme yoksa boş liste.
    Eksik kalan sahneler tribün/kulüp adı gibi nötr kareyle tamamlanır (olmayan olay uydurulmaz)."""
    raw = f"{title or ''}. {summary or ''}"
    low = _lower(raw)
    scenes: list[tuple[str, str]] = []
    seen = set()
    for kind, rx, cap in _RULES:
        if kind in seen or not rx.search(low):
            continue
        seen.add(kind)
        scenes.append((kind, upper_tr(_caption_for(kind, cap, low, raw))[:22]))
        if len(scenes) == 4:
            break
    if not scenes:
        return []
    club = club_label(raw)
    pads = [("crowd", club or "TRİBÜNLER"), ("coach_sideline", "SAHA KENARI")]
    for kind, cap in pads:
        if len(scenes) >= 4:
            break
        if kind in seen:
            continue
        seen.add(kind)
        scenes.append((kind, cap))
    return scenes[:4]


def generate_scene_images(scenes: list, text: str, work_dir, data: dict | None = None,
                          audit_log: list | None = None) -> tuple[list, list]:
    """Sahneler için görsel üretir (kota içinde). (görsel yolları, caption'lar) döner; başarısızlar atlanır.
    Üretilen her çizim Çizim Denetçisi'nden (Gemini Vision) geçer; onaylanmayan atılır."""
    import cizim_denetcisi
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    home, away = kits_for(text)
    paths, caps, expected = [], [], []
    for i, (kind, cap) in enumerate(scenes):
        if not consume_quota(data, 1):
            print("Yapay zekâ çizim günlük kotası doldu.")
            break
        p = work / f"ill_{i}.jpg"
        if cf_generate(scene_prompt(kind, home, away), p):
            paths.append(p)
            caps.append(cap)
            expected.append((_SCENES.get(kind) or _SCENES["crowd"]).format(home=home, away=away))
    return cizim_denetcisi.audit_drawings(paths, caps, expected, data=data, log=audit_log)


# ==========================================================
# Fotoğraftan çizim (gerçek maç pozisyonu -> çizim)
# ==========================================================
def _edit_input_jpeg(src_path, max_side: int = 511) -> bytes:
    """Workers AI girdi sınırı (<512x512) için küçültülmüş JPEG baytları."""
    with Image.open(src_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def cf_photo_to_drawing(src_path, out_path, kits: str = "", size: int = 1024, seed: int | None = None) -> bool:
    """Gerçek fotoğrafı (pozisyon/duruş korunarak) yüzsüz çizime çevirir (FLUX.2, multipart). Başarısızlıkta False."""
    acc = os.environ.get("CF_ACCOUNT_ID", "").strip()
    tok = os.environ.get("CF_API_TOKEN", "").strip()
    if not acc or not tok:
        return False
    try:
        img = _edit_input_jpeg(src_path)
    except Exception as exc:
        print(f"Çizime çevrilecek fotoğraf açılamadı: {exc}")
        return False
    fields = {"prompt": (None, EDIT_PROMPT.format(kits=kits or "the original kit colours")),
              "width": (None, str(size)), "height": (None, str(size)),
              "input_image_0": ("input.jpg", img, "image/jpeg")}
    if seed is not None:
        fields["seed"] = (None, str(int(seed)))
    url = CF_EDIT_URL.format(acc=acc, model=CF_EDIT_MODEL)
    for attempt in range(2):
        try:
            r = requests.post(url, headers={"Authorization": f"Bearer {tok}"}, files=fields, timeout=90)
            code = getattr(r, "status_code", 0)
            if code == 429 or code >= 500:
                print(f"Workers AI (çizime çevirme) geçici hata ({code}); "
                      f"{'yeniden denenecek' if attempt == 0 else 'vazgeçildi'}.")
                if attempt == 0:
                    time.sleep(5)
                    continue
                return False
            if code != 200:
                print(f"Workers AI (çizime çevirme) yanıt vermedi ({code}): {_redact(str(getattr(r, 'text', ''))[:300])}")
                return False
            raw = _decode_image(r.json())
            im = _image_ok(raw) if raw else None
            if im is None:
                print("Workers AI çizimi geçersiz/boş; atlandı.")
                return False
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            im.save(out_path, "JPEG", quality=92)
            return True
        except Exception as exc:
            print(f"Workers AI (çizime çevirme) hatası: {_redact(exc)}")
            if attempt == 0:
                time.sleep(5)
                continue
            return False
    return False


def generate_photo_drawings(photo_paths: list, text: str, work_dir, data: dict | None = None,
                            audit_log: list | None = None, max_out: int = 4, tries: int = 3) -> list:
    """Onaylı gerçek maç fotoğraflarını çizime çevirir; yalnız Çizim Denetçisi'nin onayladıkları döner.
    Denetçi reddederse aynı fotoğraf farklı tohumla bir kez daha denenir (tries). Her deneme kotadan düşer.
    Dönen: [(çizim yolu, kaynak foto yolu)], en çok max_out."""
    import cizim_denetcisi
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    # Forma renkleri fotoğraftan korunur: kulüp tablosundan renk dayatmak (ör. bilinmeyen rakibe varsayılan mavi)
    # modelin Beşiktaş'ı gri/mavi boyamasına yol açtı (21.12.2026 denemesi)
    kits = "exactly the same shirt and shorts colours and stripes as in the photo"
    made = []
    for i, src in enumerate(photo_paths):
        if len(made) >= max_out:
            break
        for t in range(max(1, tries)):
            if not consume_quota(data, 1):
                print("Yapay zekâ çizim günlük kotası doldu.")
                return made
            out = work / f"pos_{i}_{t}.jpg"
            if not cf_photo_to_drawing(src, out, kits, seed=random.randint(1, 2_000_000_000)):
                break  # model hatası/içerik bayrağı: bu fotoğrafı bırak
            n_before = len(audit_log) if audit_log is not None else 0
            ok, _ = cizim_denetcisi.audit_drawings(
                [out], [""], ["a football scene drawn from a real match photo (one or more players, a goalkeeper, "
                              "a celebration or a coach on the touchline)"],
                data=data, log=audit_log, sources=[src])
            if audit_log is not None:
                for row in audit_log[n_before:]:
                    row["src"] = str(src)
                    row["out"] = str(out)
            if ok:
                made.append((out, Path(src)))
                break
    return made


def _surname(player: str) -> str:
    """'A. Rafa Silva' -> 'RAFA SILVA' gibi kısa ad: baştaki tek harfli kısaltmalar atılır."""
    parts = [p for p in re.split(r"\s+", (player or "").strip()) if p]
    while len(parts) > 1 and re.fullmatch(r"\w\.?", parts[0]):
        parts.pop(0)
    return upper_tr(" ".join(parts[-2:]) if len(" ".join(parts)) > 16 else " ".join(parts))


def _minute_num(m: str) -> float:
    mm = re.match(r"\s*(\d+)(?:\s*\+\s*(\d+))?", str(m or ""))
    if not mm:
        return 999.0
    return int(mm.group(1)) + (int(mm.group(2)) / 100.0 if mm.group(2) else 0.0)


def match_captions(goals: list, home_score, away_score, n_panels: int) -> list:
    """Maç verisinden panel başlıkları (uydurma yok): gol dakikası + atan oyuncu, son panel maç sonu skoru.
    goals: [{minute, player, tag}] (ESPN). n_panels kadar başlık döner; goller panelden fazlaysa ilkleri
    gösterilir (tüm goller son karttaki maç sonu kartında yazar)."""
    try:
        final = f"MAÇ SONU {int(home_score)}-{int(away_score)}"
    except (TypeError, ValueError):
        final = "MAÇ SONU"
    if n_panels <= 0:
        return []
    caps = []
    for g in sorted([g for g in (goals or []) if g.get("player")], key=lambda g: _minute_num(g.get("minute"))):
        minute = re.sub(r"[^0-9+']", "", str(g.get("minute") or "")).strip()
        if minute and not minute.endswith("'"):
            minute += "'"
        tag = str(g.get("tag") or "")
        kind = "PENALTI" if "pen" in tag else ("KENDİ KALESİNE" if "k.k" in tag else "GOL")
        caps.append(upper_tr(f"{minute} {kind} {_surname(g['player'])}".strip()))
    if not caps:
        caps = ["GOLSÜZ BİTTİ"] if final.endswith("0-0") else []
    caps = caps[:max(0, n_panels - 1)]
    caps.append(final)
    return caps[:n_panels]


# ==========================================================
# Izgara ve yazı
# ==========================================================
def _font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _line_layer(text: str, size: int, squeeze: float = 0.8) -> Image.Image:
    """Tek satır beyaz kalın yazı (siyah kontur); condensed font yoksa genişlik %80'e sıkıştırılır."""
    f = _font(size)
    stroke = max(2, size // 14)
    tmp = ImageDraw.Draw(Image.new("L", (4, 4)))
    x0, y0, x1, y1 = tmp.textbbox((0, 0), text, font=f, stroke_width=stroke)
    w, h = x1 - x0 + 2 * stroke, y1 - y0 + 2 * stroke
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((stroke - x0, stroke - y0), text, font=f, fill=(255, 255, 255, 255),
                               stroke_width=stroke, stroke_fill=(5, 8, 16, 255))
    return layer.resize((max(1, int(w * squeeze)), h), Image.LANCZOS)


def _fit_text_layer(text: str, max_w: int, max_h: int, max_size: int = 150, min_size: int = 14) -> Image.Image:
    """En büyük puntoda kutuya sığan (1 ya da 2 satır) yazı katmanı. Metin asla kesilmez; punto küçülür."""
    text = text.strip()
    words = text.split()
    best = None
    for size in range(max_size, min_size - 1, -4):
        cands = [[text]]
        if len(words) > 1:
            k = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
            cands.append([" ".join(words[:k]), " ".join(words[k:])])
        for lines in cands:
            layers = [_line_layer(t, size) for t in lines]
            gap = max(2, size // 12)
            w = max(l.width for l in layers)
            h = sum(l.height for l in layers) + gap * (len(layers) - 1)
            if w <= max_w and h <= max_h and (best is None or size > best[0]):
                best = (size, layers, w, h, gap)
        if best:
            break
    if best is None:  # çok uzun: son çare en küçük punto (yine kesmeden, kutuya ölçekle)
        layers = [_line_layer(text, min_size)]
        w, h, gap = layers[0].width, layers[0].height, 0
        best = (min_size, layers, w, h, gap)
    _, layers, w, h, gap = best
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for l in layers:
        out.alpha_composite(l, ((w - l.width) // 2, y))
        y += l.height + gap
    if out.width > max_w or out.height > max_h:
        r = min(max_w / out.width, max_h / out.height)
        out = out.resize((max(1, int(out.width * r)), max(1, int(out.height * r))), Image.LANCZOS)
    return out


def _bottom_gradient(w: int, h: int, start: float = 0.55, peak: int = 215) -> Image.Image:
    g = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    y0 = int(h * start)
    for y in range(y0, h):
        d.line([(0, y), (w, y)], fill=(5, 8, 16, int(peak * ((y - y0) / max(1, h - y0)) ** 0.9)))
    return g


def _cell(img_path, w: int, h: int, caption: str, size_cap: int = 120) -> Image.Image:
    with Image.open(img_path) as im:
        cell = ImageOps.fit(im.convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.45)).convert("RGBA")
    cell.alpha_composite(_bottom_gradient(w, h, start=0.6))
    if caption:
        txt = _fit_text_layer(caption, w - 48, int(h * 0.26), max_size=size_cap)
        cell.alpha_composite(txt, ((w - txt.width) // 2, h - txt.height - int(h * 0.05)))
    return cell


def draw_badge(canvas: Image.Image, accent=GOLD, margin: int = 18, text: str = "MÖ") -> None:
    """Sağ üstte küçük marka rozeti (yazı rengi zeminden okunur seçilir)."""
    d = ImageDraw.Draw(canvas)
    f = _font(30)
    x0, y0, x1, y1 = d.textbbox((0, 0), text, font=f)
    w, h = x1 - x0 + 28, y1 - y0 + 20
    x = canvas.width - margin - w
    d.rounded_rectangle([x, margin, x + w, margin + h], radius=10, fill=tuple(accent[:3]))
    d.text((x + 14 - x0, margin + 10 - y0), text, font=f, fill=tuple(text_on(accent)))


def build_grid(images: list, captions: list, out_path, size=(1080, 1350), accent=GOLD, line: int = 3) -> Path:
    """2x2 ızgara (3 görselde dördüncü kare marka karesi), kareler arası ince accent çizgi, kare altında büyük başlık."""
    W, H = size
    cw, ch = (W - line) // 2, (H - line) // 2
    canvas = Image.new("RGBA", (W, H), tuple(accent[:3]) + (255,))
    caps = list(captions) + [""] * 4
    for i in range(4):
        x, y = (i % 2) * (cw + line), (i // 2) * (ch + line)
        if i < len(images):
            canvas.paste(_cell(images[i], cw, ch, caps[i]), (x, y))
        else:
            blank = Image.new("RGBA", (cw, ch), (9, 14, 28, 255))
            t = _fit_text_layer("MANŞET ÖTESİ SPOR", cw - 80, int(ch * 0.4), max_size=110)
            blank.alpha_composite(t, ((cw - t.width) // 2, (ch - t.height) // 2))
            canvas.paste(blank, (x, y))
    draw_badge(canvas, accent)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, "JPEG", quality=93)
    return Path(out_path)


# ==========================================================
# Reels
# ==========================================================
def _blur_bg(src_path, W: int, H: int) -> Image.Image:
    with Image.open(src_path) as im:
        bg = ImageOps.fit(im.convert("RGB"), (W // 6, H // 6), Image.LANCZOS).filter(ImageFilter.GaussianBlur(6))
    bg = bg.resize((W, H), Image.LANCZOS)
    return Image.eval(bg, lambda v: int(v * 0.45)).convert("RGBA")


def _brand_band(W: int, H: int, text: str) -> Image.Image:
    """Alt kısımda küçük "@mansetotesispor • KATEGORİ" bandı (şeffaf katman)."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if text:
        t = _fit_text_layer(text, W - 160, 70, max_size=44)
        d = ImageDraw.Draw(lay)
        y = H - 190
        d.rounded_rectangle([W // 2 - t.width // 2 - 26, y - 12, W // 2 + t.width // 2 + 26, y + t.height + 12],
                            radius=14, fill=(5, 8, 16, 200))
        lay.alpha_composite(t, ((W - t.width) // 2, y))
    return lay


def build_grid_reel(images: list, captions: list, out_mp4, duration: float = 10.0, music_m4a=None,
                    brand_text: str = "@mansetotesispor", accent=GOLD, work_dir=None, final_image=None,
                    min_images: int = 3, logos=()) -> Path:
    """Dikey 1080x1920 Reels: her panel (Ken Burns, alt kısımda caption) sırayla, en sonda 2x2 ızgara.
    Segmentler eşit uzunlukta (n panel + 1 ızgara); 4 panelde ızgara ≈ son 2 sn. Doğrulama başarısızsa RuntimeError."""
    import video_reels as vr
    W, H = vr.W, vr.H
    n = len(images)
    if n < min_images:
        raise ValueError(f"En az {min_images} görsel gerekli")
    work = Path(work_dir or "ill_work")
    work.mkdir(parents=True, exist_ok=True)
    seg_len = (duration + n * 0.35) / (n + 1)
    motions = ["zoom_in", "pan_left", "zoom_out", "pan_right"]
    hexcol = "0x%02X%02X%02X" % tuple(accent[:3])
    band = _brand_band(W, H, brand_text)
    segs = []

    def _add(frame: Image.Image, overlay: Image.Image, idx: int, motion: str):
        fp, op = work / f"frame_{idx}.png", work / f"over_{idx}.png"
        frame.convert("RGB").save(fp)
        overlay.save(op)
        clip = vr.photo_to_clip(fp, work / f"seg_{idx}.mp4", seg_len + 0.5, motion=motion, framed=True)
        if not clip:
            raise RuntimeError("panel klibi üretilemedi")
        segs.append({"clip": clip, "probe_duration": seg_len + 0.5, "overlay": op})

    S = W  # kare görsel genişlik
    for i, (p, cap) in enumerate(zip(images, captions)):
        frame = _blur_bg(p, W, H)
        with Image.open(p) as im:
            sq = ImageOps.fit(im.convert("RGB"), (S, S), Image.LANCZOS).convert("RGBA")
        y0 = 330
        frame.alpha_composite(sq, (0, y0))
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ov.alpha_composite(_bottom_gradient(W, 480, start=0.0, peak=230), (0, y0 + S - 480))
        t = _fit_text_layer(cap, W - 90, 300, max_size=230)
        ov.alpha_composite(t, ((W - t.width) // 2, y0 + S - t.height - 60))
        draw_badge(ov, accent, margin=40)
        for j, lg in enumerate(logos):
            takim_logo.paste(ov, lg, 100 + j * 134, y0 + 80, 120)
        ov.alpha_composite(band)
        _add(frame, ov, i, motions[i % len(motions)])

    # Son kare: 2x2 ızgara ya da verilmişse hazır kart (maç sonu: skor + goller + istatistik kartı)
    gpath = Path(final_image) if final_image else build_grid(images, captions, work / "grid.jpg", accent=accent)
    # Izgara overlay olarak konur (zoom/kaydırma kenarları kırpıp yazıyı kesmesin); zemin yalnız bulanık
    gframe = _blur_bg(images[0], W, H)
    gov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    with Image.open(gpath) as g:
        gh = int(W * g.height / g.width)
        gov.alpha_composite(g.convert("RGBA").resize((W, gh), Image.LANCZOS), (0, (H - gh) // 2 - 60))
    if not final_image:  # hazır maç sonu kartının logoları zaten üstünde
        for j, lg in enumerate(logos):
            takim_logo.paste(gov, lg, 90 + j * 114, 160, 100)
    gov.alpha_composite(band)
    _add(gframe, gov, n, "zoom_in")

    out = Path(out_mp4)
    if music_m4a is None:
        music_m4a = work / "silence.m4a"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                        "-t", f"{duration + 1:.1f}", "-c:a", "aac", "-b:a", "96k", str(music_m4a)], check=True)
    vr.compose_segments_reel(segs, out, Path(music_m4a), duration, hexcol)
    ok, why = vr.verify_reel(out, duration)
    print(f"Yapay zekâ çizimli Reels doğrulaması: {'OK' if ok else 'BOZUK'} ({why})")
    if not ok:
        raise RuntimeError(f"çizim Reels doğrulanamadı: {why}")
    return out
