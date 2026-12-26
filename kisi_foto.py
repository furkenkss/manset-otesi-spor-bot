# -*- coding: utf-8 -*-
"""Kişi adı yazılan kartta yalnız o kişiye ait olduğu KAYNAKLA doğrulanan fotoğraf (furkan 24.12.2026).

24.12.2026: "Emin İmanov istifa etti" kartının altında Fatih Terim'in fotoğrafı vardı. Haberin kendi görseli logoydu;
bot aynı olayı veren Sözcü'nün habere koyduğu ilgisiz arşiv fotoğrafını almıştı. Yüz tanımaya güvenilmez.
Kabul edilen kanıtlar:
- fotoğrafın dosya adı yalnız kişinin adı (ör. barisgokturk.jpg, baris-gokturk-995580.jpg); haber başlığından
  üretilen uzun adlar kanıt sayılmaz,
- haber sayfasında fotoğrafın altındaki yazıda (figcaption) kişinin adı,
- Vikipedi'de aynı adlı ve kulübü anan maddenin serbest lisanslı (CC0, kamu malı, CC BY) Commons fotoğrafı.
Hiçbiri yoksa kart fotoğrafsız çizilir.
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests

import sports_history
import takim_logo

_NOISE = {"jpg", "jpeg", "png", "webp", "cover", "thumb", "big", "large", "small", "foto", "web"}


def _tokens(s: str) -> list:
    return re.findall(r"[a-z]+", takim_logo.fold(s))


def _basename(url: str) -> str:
    return unquote(urlsplit(url or "").path).rsplit("/", 1)[-1]


def file_matches(url: str, name: str) -> bool:
    """Dosya adı (uzantı ve rakamlar dışında) yalnız kişinin adı mı?"""
    want = _tokens(name)
    stem = re.sub(r"\.\w{2,5}$", "", _basename(url))
    got = [t for t in _tokens(stem) if t not in _NOISE and len(t) > 1]
    return len(want) >= 2 and "".join(got) == "".join(want)


def captioned(page: str, url: str, name: str) -> bool:
    """Bu görseli saran <figure> içindeki <figcaption> kişinin adını yazıyor mu?"""
    base, want = _basename(url), " ".join(_tokens(name))
    if len(base) < 8 or len(_tokens(name)) < 2:
        return False
    for fig in re.findall(r"(?is)<figure\b.*?</figure>", page or ""):
        cap = re.search(r"(?is)<figcaption\b[^>]*>(.*?)</figcaption>", fig)
        if cap and base in unquote(fig) and want in " ".join(_tokens(html.unescape(re.sub(r"<[^>]+>", " ", cap.group(1))))):
            return True
    return False


def wikimedia(name: str, club: str, out: Path, get=None) -> str | None:
    """Vikipedi maddesi kişiyle aynı adlı ve kulübü anıyorsa, serbest lisanslı fotoğrafını `out`'a yazar.
    Dönen: kartta yazılacak atıf ('' = atıf gerekmez); bulunamazsa None."""
    get = get or requests.get
    head = {"User-Agent": sports_history.UA}
    try:
        for lang in ("tr", "en"):
            r = get(f"https://{lang}.wikipedia.org/w/api.php", headers=head, timeout=15, params={
                "action": "query", "format": "json", "titles": name, "redirects": 1, "prop": "extracts|pageimages",
                "exintro": 1, "explaintext": 1, "piprop": "name"})
            page = next(iter((r.json().get("query") or {}).get("pages", {}).values()), {})
            file = page.get("pageimage")
            # Adaş koruması: başlık aynı ad olmalı ve giriş paragrafı haberdeki kulübü anmalı
            if not file or _tokens(re.sub(r"\(.*?\)", "", page.get("title", ""))) != _tokens(name) \
                    or takim_logo.key(club) not in takim_logo.key(page.get("extract", "")):
                continue
            r = get("https://commons.wikimedia.org/w/api.php", headers=head, timeout=15, params={
                "action": "query", "format": "json", "titles": f"File:{file}", "prop": "imageinfo",
                "iiprop": "url|extmetadata", "iiurlwidth": 1600})
            info = next(iter((r.json().get("query") or {}).get("pages", {}).values()), {}).get("imageinfo") or []
            if not info:
                continue  # yerel (serbest olmayan) dosya Commons'ta yoktur
            meta = info[0].get("extmetadata") or {}
            lic = sports_history._strip_html((meta.get("LicenseShortName") or {}).get("value", "")).strip()
            if not sports_history._WIKI_OK_RE.match(lic):
                continue
            img = sports_history._download_image(info[0].get("thumburl") or info[0].get("url"))
            if img is None:
                continue
            img.save(out, format="JPEG", quality=95)
            who = sports_history._strip_html((meta.get("Artist") or {}).get("value", ""))[:40]
            return f"Foto: {who} / Wikimedia, {lic}" if "by" in lic.lower() else ""
    except Exception as exc:
        print(f"[KİŞİ FOTOĞRAFI] Wikimedia aranamadı: {type(exc).__name__}: {str(exc)[:80]}")
    return None


def find(article: dict, name: str, club: str, others: list, out: Path, fetch, page_urls, get=None) -> tuple:
    """(doğrulanmış fotoğraf yolu ya da None, atıf). others: aynı olayın diğer haberleri.
    fetch(haber, yol): botun kalite denetimli indirmesi. page_urls(haber): sayfadaki görsel adresleri."""
    for src in [article] + list(others or []):
        try:
            urls = [src.get("image_url", "")] + list(page_urls(src) if src.get("link") else [])
            page = None
            for u in dict.fromkeys(u for u in urls if u):
                if not file_matches(u, name):
                    if page is None:
                        link = src.get("link", "")
                        r = (get or requests.get)(link, timeout=8, headers={"User-Agent": "Mozilla/5.0"}) if link.startswith("http") else None
                        page = r.text if r is not None and r.status_code == 200 else ""
                    if not captioned(page, u, name):
                        continue
                if fetch({**src, "link": "", "image_url": u}, out):
                    print(f"[KİŞİ FOTOĞRAFI] doğrulandı ({name}): {u[:110]}")
                    return out, ""
        except Exception as exc:
            print(f"[KİŞİ FOTOĞRAFI] kaynak atlandı: {type(exc).__name__}: {str(exc)[:80]}")
    credit = wikimedia(name, club, out, get)
    if credit is not None:
        print(f"[KİŞİ FOTOĞRAFI] Wikimedia'dan: {name}")
        return out, credit
    print(f"[KİŞİ FOTOĞRAFI] doğrulanmış fotoğraf yok: {name}; kart fotoğrafsız")
    return None, ""


# ---------------------------------------------------------------- başka haberden fotoğraf ödünç alma

_UP, _LO = "A-ZÇĞİÖŞÜÀ-ÖØ-Þ", "a-zçğıöşüà-öø-ÿćčđłńšśžź"
_NAME_RE = re.compile(rf"\b[{_UP}][{_LO}]+(?: [{_UP}][{_LO}]+){{1,2}}\b")
_NOT_NAME = set(("super lig ligi kupasi kupa turkiye ziraat trendyol sampiyonlar avrupa konferans milli takim takimi "
                 "spor kulubu kulup yonetim kurulu teknik direktor basketbol futbol voleybol erkek kadin dunya").split())


def person_names(article: dict) -> list:
    """Başlık ve özette adı geçen kişiler. Kuşkulu durum kişi sayılır ("Flaş İstifa"): yanlış alarmın bedeli yalnız
    ödünç fotoğraf kullanmamaktır. Başlıkta ad geçmeyebilir ("Galatasaray'da istifa"), o yüzden özet de taranır."""
    title = article.get("title_orig") or article.get("title", "")
    out = []
    for m in _NAME_RE.finditer(f"{title}. {article.get('summary', '')}"):
        words = m.group(0).split()
        while words and (set(_tokens(words[0])) & _NOT_NAME or takim_logo.teams_in(" ".join(words[:2]), 1)):
            words = words[1:]
        name = " ".join(words)
        if len(words) >= 2 and not set(_tokens(name)) & _NOT_NAME and not takim_logo.teams_in(name, 1) and name not in out:
            out.append(name)
    return out


def borrowable(article: dict, others: list) -> list:
    """Başka haberin fotoğrafı: haber bir kişiden söz ediyorsa yalnız dosya adı o kişiyi gösteren fotoğraf alınır."""
    names = person_names(article)
    if not names:
        return list(others or [])
    return [o for o in others or [] if any(file_matches(o.get("image_url", ""), n) for n in names)]
