# -*- coding: utf-8 -*-
"""Dört büyüklerin kendi resmi sitelerindeki duyurular (kullanıcı isteği 24.12.2026: "Fenerbahçe'nin paylaşımı diye paylaş").

- Metin kulübün kendi başlığı ve cümleleridir: yeniden yazılmaz, cümle ortasından kesilmez (anlam kaymasın).
- Kart kendi tasarımımız (kulüp rengi ve logosu, kaynak adresi); sitelerin fotoğrafı kullanılmaz.
- Yalnız açıklama niteliğindeki duyurular (`IMPORTANT_RE`); bilet, mağaza, sponsor, kampanya gibi reklamlar elenir.
- Sıklık artmaz: bir haber turunun YERİNE geçer. Günde en çok `DAILY_MAX`, kulüp başına `CLUB_DAILY_MAX`, arada en az
  `MIN_GAP_MIN` dakika. Yalnız `MAX_AGE_H` saatten yeni duyurular.
Durum: posted.json > kulup_duyuru {seen, log}.

Kaynak yalnız Galatasaray'ın kendi RSS'i ve haber sayfası. fenerbahce.org, bjk.com.tr ve trabzonspor.org.tr bot korumasıyla
(Cloudflare) GitHub Actions'a 403 veriyor (24.12.2026 denendi); koruma AŞILMAZ. Açılırsa `FEEDS`'e okuyucu eklenir.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import kalite
import requests

import isimsiz
import takim_logo
import yollar_ayrildi

TR_TZ = timezone(timedelta(hours=3))
FONTS = Path(__file__).resolve().parent / "assets" / "fonts"
W, H = 1080, 1350

FEEDS = {"Galatasaray": "https://www.galatasaray.org/xml/gs.rss"}
# Amatör şubeler, yüzme dereceleri vb. hesabın konusu değil
SECTION_RE = re.compile(r"/haber/(?:kulup|futbol|basketbol|voleybol)/")

DAILY_MAX = 4
CLUB_DAILY_MAX = 2
MIN_GAP_MIN = 60
MAX_AGE_H = 20

TAGS = {"SÜPER LİG": " #SüperLig", "BASKETBOL": " #Basketbol", "VOLEYBOL": " #Voleybol"}

CLUBS = {
    "Galatasaray": {"iyelik": "Galatasaray'ın", "site": "galatasaray.org", "etiket": "#Galatasaray"},
    "Fenerbahçe": {"iyelik": "Fenerbahçe'nin", "site": "fenerbahce.org", "etiket": "#Fenerbahçe"},
    "Beşiktaş": {"iyelik": "Beşiktaş'ın", "site": "bjk.com.tr", "etiket": "#Beşiktaş"},
    "Trabzonspor": {"iyelik": "Trabzonspor'un", "site": "trabzonspor.org.tr", "etiket": "#Trabzonspor"},
}

# Reklam/satış duyurusu: başlıkta ya da ilk cümlelerde geçerse elenir
AD_RE = re.compile(
    r"bilet|kombine|loca\b|satışta|satışa|ön satış|mağaza|store|koleksiyon|ürün|indirim|kampanya|sponsor|iş birliği|işbirliği|"
    r"isim hakkı|reklam|üyelik|üye ol|taraftar kart|fan token|çekiliş|hediye|mobil uygulama|dergi|yayın akışı|"
    r"yaz okulu|kış okulu|futbol okul|spor okul|kayıtları|sigorta|tarife|bankacılık|kredi kart|nft|müze gezi|stat turu")
# Yalnız açıklama niteliğindeki duyurular: rutin antrenman, kutlama, anma haberi akışı doldurmasın
IMPORTANT_RE = re.compile(
    r"açıklama|duyuru|kamuoyu|kamuya|transfer|sözleşme|imzala|anlaşma sağlan|yollar|ayrılı|istifa|fesih|feshed|kiralık|kiralan|"
    r"sakatlı|sağlık durumu|ameliyat|tedavi|teknik direktör|başantrenör|görevine|atama|disiplin|pfdk|tahkim|tff|uefa|mhk|"
    r"hakem|\bdava|\bceza(?!yir)|kongre|seçim|\bkap\b|bildirim|yalanla|asılsız|hoş ?geldin|sağlık raporu")
SKIP_RE = re.compile(r"antrenman|idman|bayram|kutlu olsun|yıl ?dönümü|anıyoruz|anma|başsağlığı|vefat|geçmiş olsun ziyaret|basın toplantısı saati|akreditasyon|:\s*[\"“]")  # sondaki: röportaj başlığı (Okan Buruk: "...")


GENERIC_RE = re.compile(r"^(?:(?:kamuoyuna|kamuya|basına|ve|önemli|resmi)\s+)*(?:duyuru\w*|açıklama\w*|saygıyla duyurulur)\W*$")


def _low(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").lower().replace("’", "'")


def wanted(title: str, body: str) -> bool:
    """Paylaşılacak duyuru mu? Reklam ve rutin haber elenir."""
    t, lead = _low(title), _low(body)[:300]
    if AD_RE.search(t) or AD_RE.search(lead) or SKIP_RE.search(t):
        return False
    return bool(IMPORTANT_RE.search(t))


_SENT_RE = re.compile(r"(?<=[.!?…])(?<!\b[A-ZÇĞİÖŞÜ]\.)(?<!\d\.)\s+(?=[\"“'A-ZÇĞİÖŞÜ0-9])")


def excerpt(body: str, limit: int = 420) -> str:
    """Kulübün metninin başından bütün cümleler (kesme yok). Sığan cümle yoksa boş."""
    out = ""
    for s in _SENT_RE.split(re.sub(r"\s+", " ", body or "").strip()):
        s = s.strip()
        if len(out) + len(s) + 1 > limit or not s.endswith((".", "!", "?", "…", '"', "”")):
            break
        out = f"{out} {s}".strip()
    return out


def parse_feed(xml: str) -> list:
    """RSS -> [{title, url, published}]. galatasaray.org saati Türkiye saati yazıp "GMT" diye etiketliyor (sayfadaki
    saatle aynı; 24.12.2026'da doğrulandı), bu yüzden etiket yok sayılır."""
    out = []
    for it in ET.fromstring(xml.encode("utf-8")).iter("item"):
        url = (it.findtext("link") or "").strip().replace("http://", "https://")
        title = re.sub(r"\s+", " ", it.findtext("title") or "").strip()
        try:
            when = datetime.strptime((it.findtext("pubDate") or "")[5:25], "%d %b %Y %H:%M:%S").replace(tzinfo=TR_TZ)
        except ValueError:
            continue
        if title and url:
            out.append({"title": title, "url": url, "published": when})
    return out


def parse_body(page: str) -> str:
    """Haber sayfasındaki metin paragrafları; tarih, başlık, imza (noktasız satır) ve ilgili haberler alınmaz."""
    start = page.find("single_content_full")
    if start < 0:
        return ""
    block = page[start:].split("related_news", 1)[0].split("İLGİLİ HABERLER", 1)[0]
    out = []
    for p in re.findall(r"(?s)<p\b[^>]*>(.*?)</p>", block):
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()
        if text.endswith((".", "!", "?", "…", '"', "”", ":")) and not text.startswith("Kamuoyunun bilgisine"):
            out.append(text)
    return " ".join(out)


def _get(url: str, get=None) -> str:
    try:
        r = (get or requests.get)(url, timeout=15, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "tr-TR"})
        if r.status_code != 200:
            print(f"[KULÜP DUYURUSU] {url} HTTP {r.status_code}")
            return ""
        r.encoding = "utf-8"
        return r.text
    except Exception as exc:
        print(f"[KULÜP DUYURUSU] {url} okunamadı: {type(exc).__name__}")
        return ""


def fetch_items(data: dict, now: datetime | None = None, get=None) -> list:
    """Aday duyurular metniyle. now verilirse yalnız yeni ve görülmemişlerin sayfası indirilir."""
    seen = set(state(data).get("seen", []))
    out = []
    for club, feed in FEEDS.items():
        xml = _get(feed, get)
        try:
            items = parse_feed(xml) if xml else []
        except ET.ParseError:
            print(f"[KULÜP DUYURUSU] {club} RSS çözülemedi")
            continue
        for it in items:
            t = _low(it["title"])
            if not SECTION_RE.search(it["url"]) or AD_RE.search(t) or SKIP_RE.search(t) or not IMPORTANT_RE.search(t):
                continue
            if now is not None and (it["url"] in seen or now - it["published"] > timedelta(hours=MAX_AGE_H)):
                continue
            body = parse_body(_get(it["url"], get))
            if body.startswith(it["title"]):  # sayfa başlığı ilk cümlede yineliyor
                body = body[len(it["title"]):].strip()
            if body:
                out.append({**it, "club": club, "body": body})
    return out


def branch(item: dict) -> str:
    """Adresteki bölümden branş."""
    part = item["url"].split("/haber/", 1)[-1].split("/", 1)[0]
    return {"basketbol": "BASKETBOL", "voleybol": "VOLEYBOL", "futbol": "SÜPER LİG"}.get(part, "KULÜP")


def state(data: dict) -> dict:
    return data.setdefault("kulup_duyuru", {"seen": [], "log": []})


def quota_ok(data: dict, now: datetime, club: str = "") -> bool:
    log = state(data).get("log", [])
    today = now.astimezone(TR_TZ).strftime("%Y-%m-%d")
    todays = [e for e in log if str(e.get("t", "")).startswith(today)]
    if len(todays) >= DAILY_MAX:
        return False
    if club and sum(e.get("club") == club for e in todays) >= CLUB_DAILY_MAX:
        return False
    if log:
        last = datetime.fromisoformat(log[-1]["t"])
        if now - last < timedelta(minutes=MIN_GAP_MIN):
            return False
    return True


def pick(items: list, data: dict, now: datetime) -> list:
    """Paylaşılabilecek duyurular, en yeniden eskiye. item: club, title, body, url, published (datetime)."""
    seen = set(state(data).get("seen", []))
    out = []
    for it in items:
        when = it.get("published")
        if it["url"] in seen or when is None or not timedelta(0) <= now - when <= timedelta(hours=MAX_AGE_H):
            continue
        if not wanted(it["title"], it["body"]) or not excerpt(it["body"]) or not quota_ok(data, now, it["club"]):
            continue
        out.append(it)
    return sorted(out, key=lambda x: x["published"], reverse=True)


def mark(data: dict, item: dict, now: datetime | None = None) -> None:
    """now verilirse yayın günlüğüne de yazılır; verilmezse yalnız 'görüldü' (reddedilen her turda takılmasın)."""
    st = state(data)
    st["seen"] = (st.get("seen", []) + [item["url"]])[-300:]
    if now is not None:
        st["log"] = (st.get("log", []) + [{"t": now.astimezone(TR_TZ).isoformat(), "club": item["club"]}])[-40:]


def caption(item: dict) -> str:
    c = CLUBS[item["club"]]
    title, text = item["title"].strip(), excerpt(item["body"], 900)
    # İlk satır kim/ne olduğunu söylemeli (isimsiz.py): "Kamuoyuna duyuru" gibi genel başlıkta kulübün ilk cümlesi yazılır
    if GENERIC_RE.search(_low(title)) or not isimsiz.has_name(title):
        title = _SENT_RE.split(text)[0]
    return (f"{c['iyelik']} açıklaması: {title}\n\n“{text}”\n\n"
            f"Kaynak: {c['site']}\n\n{c['etiket']}{TAGS.get(branch(item), '')} #SporHaberleri")


def _font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"InterDisplay-{weight}.otf"), size)


def _wrap(text: str, font, width: int) -> list:
    lines, cur = [], ""
    for word in text.split():
        cand = f"{cur} {word}".strip()
        if font.getlength(cand) <= width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = word
    lines = lines + [cur] if cur else lines
    return [] if any(font.getlength(x) > width for x in lines) else lines


def _layout(title: str, body: str) -> tuple | None:
    """Başlık ve metin 1080x1350'ye sığacak puntolar; metin cümle cümle azaltılır, hiç sığmıyorsa None."""
    for limit in (420, 320, 240, 170):
        text = excerpt(body, limit)
        if not text:
            continue
        for ts, bs in ((68, 40), (60, 38), (52, 36), (46, 34)):
            tf, bf = _font("Black", ts), _font("SemiBold", bs)
            tl, bl = _wrap(title, tf, W - 160), _wrap(text, bf, W - 160)
            if tl and bl and len(tl) * ts * 1.16 + len(bl) * bs * 1.38 <= 700:
                return tf, tl, bf, bl
    return None


def build_card(item: dict, out: Path) -> bool:
    """Kulüp renginde açıklama kartı. Logo yoksa ya da metin sığmıyorsa False (paylaşılmaz)."""
    club = item["club"]
    logo = takim_logo.get(club)
    layout = _layout(item["title"].strip(), item["body"])
    if logo is None or layout is None:
        return False
    tf, tl, bf, bl = layout
    dark, accent = yollar_ayrildi.club_colors(club, logo)
    img = Image.new("RGB", (W, H), dark)
    d = ImageDraw.Draw(img)
    for y in range(H):  # aşağı doğru koyulaşan zemin
        f = 1.0 - 0.7 * y / H
        d.line([(0, y), (W, y)], fill=tuple(int(int(dark[i:i + 2], 16) * f) for i in (1, 3, 5)))
    d.ellipse([W // 2 - 140, 60, W // 2 + 140, 340], fill="#eef1f6")
    takim_logo.paste(img, logo, W // 2, 200, 200)
    head = f"{yollar_ayrildi._upper(CLUBS[club]['iyelik'])} AÇIKLAMASI"
    hf = _font("Black", 50)
    d.text((W // 2, 420), head, font=hf, fill=accent, anchor="mm")
    d.rectangle([W // 2 - 90, 466, W // 2 + 90, 474], fill=accent)
    y = 520
    for line in tl:
        d.text((80, y), line, font=tf, fill="#ffffff")
        y += int(tf.size * 1.16)
    y += 34
    for line in bl:
        d.text((80, y), line, font=bf, fill="#dfe5ef")
        y += int(bf.size * 1.38)
    d.line([(80, 1240), (W - 80, 1240)], fill="#ffffff", width=2)
    d.text((80, 1268), f"Kaynak: {CLUBS[club]['site']}", font=_font("Bold", 32), fill="#ffffff")
    d.text((W - 80, 1268), "@mansetotesispor", font=_font("Bold", 32), fill="#ffffff", anchor="ra")
    img.save(out, "JPEG", **kalite.JPEG)
    return True
