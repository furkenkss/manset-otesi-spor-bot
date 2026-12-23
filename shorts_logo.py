"""YouTube Shorts için takım adı -> orijinal logo (kullanıcı isteği 23.12.2026: takımlı hiçbir Shorts logosuz çıkmasın).

Futbol kulübü ESPN'den (shorts_oyun.ESPN_IDS, takim_logo listesi), milli takım ülke bayrağıyla, NBA takım listesinden,
basketbol kulübü ("Anadolu Efes basket") EuroLeague API armasından gelir. Yalnız tam ad eşleşir, tahmin yok.
Logo yoksa None: çağıran ya logosu tam olan başka içeriğe geçer ya da logo alanını hiç çizmez.
"""
from __future__ import annotations

import re

import requests
from PIL import Image

import shorts_oyun
import takim_logo

COUNTRY_URL = "https://a.espncdn.com/i/teamlogos/countries/500/{}.png"
COUNTRIES = {
    "Türkiye": "tur", "Almanya": "ger", "Batı Almanya": "ger", "Arjantin": "arg", "Avusturya": "aut", "Belçika": "bel",
    "Brezilya": "bra", "Çekya": "cze", "Çin": "chn", "Danimarka": "den", "Fransa": "fra", "Güney Kore": "kor",
    "Gürcistan": "geo", "Hırvatistan": "cro", "Hollanda": "ned", "İngiltere": "eng", "İspanya": "esp", "İsveç": "swe",
    "İsviçre": "sui", "İtalya": "ita", "Japonya": "jpn", "Litvanya": "ltu", "Polonya": "pol", "Portekiz": "por",
    "Rusya": "rus", "Senegal": "sen", "Sırbistan": "srb", "Uruguay": "uru", "Yunanistan": "gre", "ABD": "usa",
    "Fas": "mar", "Gana": "gha", "Kamerun": "cmr", "Cezayir": "alg", "Tunus": "tun", "Mısır": "egy", "Nijerya": "nga",
    "Fildişi Sahili": "civ", "Meksika": "mex", "Kolombiya": "col", "Şili": "chi", "Peru": "per", "Paraguay": "par",
    "Macaristan": "hun",
}
NBA = {"Jazz": "Utah Jazz", "Bulls": "Chicago Bulls", "Lakers": "Los Angeles Lakers", "Raptors": "Toronto Raptors",
       "Warriors": "Golden State Warriors", "Knicks": "New York Knicks",
       "76ers": "Philadelphia 76ers", "Bucks": "Milwaukee Bucks", "Cavaliers": "Cleveland Cavaliers",
       "Celtics": "Boston Celtics", "Grizzlies": "Memphis Grizzlies", "Hawks": "Atlanta Hawks", "Heat": "Miami Heat",
       "Kings": "Sacramento Kings", "Magic": "Orlando Magic", "Mavericks": "Dallas Mavericks", "Nets": "Brooklyn Nets",
       "Nuggets": "Denver Nuggets", "Pistons": "Detroit Pistons", "Rockets": "Houston Rockets",
       "Spurs": "San Antonio Spurs", "Suns": "Phoenix Suns", "Thunder": "Oklahoma City Thunder",
       "Timberwolves": "Minnesota Timberwolves"}
EURO_GAMES = "https://api-live.euroleague.net/v2/competitions/E/seasons/E{year}/games"
# EuroLeague'deki resmi adın içinde geçen parça -> bizim yazdığımız ad
EURO_NAMES = {"fenerbahce": "Fenerbahçe", "besiktas": "Beşiktaş", "anadoluefes": "Anadolu Efes", "cskamoscow": "CSKA Moskova",
              "olympiacos": "Olympiacos", "realmadrid": "Real Madrid", "barcelona": "Barcelona", "monaco": "Monaco",
              "milan": "Milano"}
BASKET_URLS = {"fenerbahce": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/r87giT7SeOZykACt1o0Ikg_500x500.png",
               "besiktas": "https://ssl.gstatic.com/onebox/media/sports/logos/optimized/9dDdu7cSJbwRV54uAUh4OA_500x500.png"}
EURO_YEARS = (2021, 2020)  # quizlerdeki eski sezonlarda oynayan kulüpler (CSKA gibi) güncel listede yok

_urls: dict = {}
_euro_loaded = False


def _basket(name: str) -> tuple[str, bool]:
    base = re.sub(r"\s+basket$", "", str(name or "").strip())
    return base, base != str(name or "").strip()


def is_country(name: str) -> bool:
    return takim_logo.key(name) in {takim_logo.key(n) for n in COUNTRIES}


def register(name: str, link: str) -> None:
    """Maç verisiyle gelen kesin logo adresi."""
    if name and str(link or "").startswith("http"):
        _urls[takim_logo.key(name)] = link


def register_euro_games(games) -> None:
    for g in games if isinstance(games, list) else []:
        for side in (g.get("local") or g.get("home") or {}, g.get("road") or g.get("away") or {}):
            club = side.get("club") or {}
            link = (club.get("images") or {}).get("crest", "")
            full = club.get("name") or ""
            tr = next((v for k, v in EURO_NAMES.items() if k in takim_logo.key(full)), "")
            for n in filter(None, (tr, full, club.get("abbreviatedName"))):
                if takim_logo.key(f"{n} basket") not in _urls:
                    register(f"{n} basket", link)


def _load_euro() -> None:
    global _euro_loaded
    if _euro_loaded:
        return
    _euro_loaded = True
    for year in EURO_YEARS:
        try:
            r = requests.get(EURO_GAMES.format(year=year), timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            data = r.json()
            register_euro_games(data.get("data", data) if isinstance(data, dict) else data)
        except Exception as exc:
            print(f"EuroLeague logoları alınamadı ({year}): {type(exc).__name__}")


def url(name: str) -> str:
    key = takim_logo.key(name)
    base, basket = _basket(name)
    slug = takim_logo.key(base)
    if key in _urls and not (basket and slug in BASKET_URLS):
        return _urls[key]
    code = next((c for n, c in COUNTRIES.items() if takim_logo.key(n) == slug), "")
    if code:
        return COUNTRY_URL.format(code)
    if basket:
        if base in NBA:
            return takim_logo.url(NBA[base], "nba")
        if slug in BASKET_URLS:
            return BASKET_URLS[slug]
        _load_euro()
        return _urls.get(key, "")
    tid = next((i for n, i in shorts_oyun.ESPN_IDS.items() if takim_logo.key(n) == slug), None)
    return shorts_oyun.LOGO_URL.format(tid) if tid else takim_logo.url(base)


def find(name: str) -> Image.Image | None:
    return takim_logo.fetch(url(name))


def all_found(names) -> bool:
    """Adların hepsinin orijinal logosu iniyor mu (boş liste: hayır)."""
    names = list(names)
    return bool(names) and all(find(n) is not None for n in names)


def match_teams(score: str, basket: bool) -> list:
    """'Galatasaray 0–0 Arsenal' -> iki takım adı; skor yoksa boş."""
    m = re.fullmatch(r"\s*(.+?)\s+\d+\s*[–-]\s*\d+\s+(.+?)\s*", str(score or ""))
    return [t + (" basket" if basket else "") for t in m.groups()] if m else []
