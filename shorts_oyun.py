"""Haber dışı oyun videoları (1080x1920, sıfır maliyet): kariyerden futbolcu tahmini, top simülasyonu, zirve yarışı.
Dördüncü tür (logodan takımı bil) shorts_oyun_ek.py'dedir; pick_game/build hepsini kapsar.

YouTube Shorts ve Instagram Reels aynı kodu kullanır. pick_* içerik sözlüğü (ya da None), build(item, yol) sesli mp4 üretir.
Tekrar kilidi `history` listesiyledir (sıralı anahtarlar; Shorts'ta .shorts_history.json): futbolcu bir kez, eşleşme
PAIR_DAYS, aynı ligin yarışı RACE_DAYS günden önce tekrar çıkmaz; hepsi yeniyse None döner, eski video yeniden yapılmaz.
Kulüpler orijinal logosuyla gösterilir (furkan 22.12.2026), logo inmezse ya da logos_off() içindeyse (TikTok) renkleriyle. Maç görüntüsü, fotoğraf ve hazır
müzik yoktur; sesleri kod üretir. Seslendirme olmadığından TTS gerekmez.
"""
from __future__ import annotations

import io
import json
import math
import random
import re
import subprocess
import tempfile
import wave
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import tr_names

ROOT = Path(__file__).resolve().parent
CAREER_PATH = ROOT / "content_bank" / "shorts_kariyer.json"
W, H, FPS, SR = 1080, 1920, 30, 44100
SAFE_BOTTOM = 1560  # altı Shorts/Reels arayüzü kapatır
PAIR_DAYS, RACE_DAYS, RACE_MIN_ROUNDS, RACE_NEW_ROUNDS = 40, 14, 8, 2
API = "https://site.api.espn.com/apis"
WHITE, YELLOW, MUTED, DARK = (255, 255, 255), (255, 214, 80), (150, 166, 205), (15, 18, 40)


# ---------------------------------------------------------------- tekrar kilidi
def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).translate(str.maketrans("çğıöşüâîûéÇĞİÖŞÜI", "cgiosuaiuecgiosui")).lower())


def _days_since(history, prefix: str, suffix: str, now_tr: datetime) -> float:
    """'prefix:YYYY-MM-DD:suffix[:...]' anahtarının en yenisinden bu yana geçen gün; hiç yoksa sonsuz."""
    best = math.inf
    for key in history or ():
        p = str(key).split(":")
        if len(p) >= 3 and p[0] == prefix and p[2] == suffix:
            try:
                best = min(best, (now_tr.date() - datetime.strptime(p[1], "%Y-%m-%d").date()).days)
            except ValueError:
                continue
    return best


# "value" (hangisi daha pahalı) rotasyondan çıktı: TikTok'ta 130-180 izlenmede kaldı (furkan 29.12.2026)
GAMES = ("career", "common", "sim", "logoquiz", "race", "rules", "blind", "memory")


def game_order(history) -> list:
    """Oyunların sırası: en uzun süredir yapılmayan önce."""
    last = {k: -1 for k in GAMES}
    for i, key in enumerate(history or ()):
        kind = str(key).split(":")[0]
        if kind in last:
            last[kind] = i
    return sorted(last, key=last.get)


# ---------------------------------------------------------------- içerik: kariyer
def _valid_career(c) -> bool:
    try:
        return (bool(re.fullmatch(r"[a-z0-9_]+", c["id"])) and 0 < len(c["name"]) <= 24 and 4 <= len(c["stops"]) <= 6
                and all(re.fullmatch(r"\d{4}(-\d{4})?", y) and 0 < len(club) <= 18 and land for y, club, land in c["stops"])
                and len(c["after"]) <= 55 and len(c["fact"]) == 2 and all(0 < len(f) <= 40 for f in c["fact"])
                and c["source"].startswith("https://"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def load_careers(path=CAREER_PATH) -> list:
    try:
        return [c for c in json.loads(Path(path).read_text(encoding="utf-8")) if _valid_career(c)]
    except (OSError, ValueError) as exc:
        print(f"Kariyer bankası okunamadı: {str(exc)[:80]}")
        return []


def pick_career(history, path=CAREER_PATH) -> dict | None:
    used = set(history or ())
    fresh = [c for c in load_careers(path) if "career:" + c["id"] not in used]
    if not fresh:
        return None
    # Önce bütün kulüplerinin orijinal logosu olan futbolcular (kullanıcı isteği 23.12.2026: logosuz video olmasın)
    c = random.choice([c for c in fresh if all(s[1] in ESPN_IDS for s in c["stops"])] or fresh)
    clubs = [s[1] for s in c["stops"]]
    return {**c, "type": "career", "key": "career:" + c["id"],
            # Başlık her videoda kulüplerle değişir ve cevabı vermez
            "title": f"{clubs[0]}, {clubs[1]}, {clubs[2]}... Bu futbolcu kim?",
            "description": "Kulüp yolundan futbolcuyu tahmin et, cevap videonun sonunda.",
            "cta": "Kaçıncı kulüpte bildin?", "hashtags": ["#Futbol", "#FutbolQuiz", "#KimBuFutbolcu"]}


# ---------------------------------------------------------------- içerik: top simülasyonu
CLUBS = {  # ana renk, ikinci renk
    "Galatasaray": ((169, 4, 50), (253, 185, 18)), "Fenerbahçe": ((14, 28, 92), (255, 214, 0)),
    "Beşiktaş": ((20, 20, 20), (240, 240, 240)), "Trabzonspor": ((128, 20, 50), (90, 180, 235)),
    "Real Madrid": ((90, 70, 150), (245, 245, 245)), "Barcelona": ((0, 60, 140), (165, 0, 68)),
    "Milan": ((190, 10, 30), (20, 20, 20)), "Inter": ((0, 90, 180), (20, 20, 20)),
    "Liverpool": ((200, 16, 46), (0, 150, 135)), "Manchester United": ((218, 41, 28), (255, 225, 60)),
    "Manchester City": ((70, 140, 200), (240, 240, 240)), "Arsenal": ((219, 0, 7), (245, 245, 245)),
    "Tottenham": ((19, 34, 87), (240, 240, 240)), "Bayern Münih": ((220, 5, 45), (0, 102, 178)),
    "Dortmund": ((25, 25, 25), (253, 225, 0)), "Juventus": ((20, 20, 20), (245, 245, 245)),
    "PSG": ((0, 65, 112), (218, 41, 28)), "Marsilya": ((47, 174, 224), (245, 245, 245)),
    "Ajax": ((210, 18, 46), (245, 245, 245)), "Feyenoord": ((20, 20, 20), (225, 30, 40)),
    "Atlético Madrid": ((39, 46, 97), (203, 53, 36)), "Roma": ((142, 31, 47), (240, 188, 66)),
    "Lazio": ((100, 170, 215), (245, 245, 245)), "Benfica": ((225, 20, 30), (245, 245, 245)),
    "Porto": ((0, 66, 140), (245, 245, 245)), "Celtic": ((1, 135, 73), (245, 245, 245)),
    "Rangers": ((27, 69, 143), (215, 30, 45)), "Everton": ((0, 51, 160), (245, 245, 245)),
    "Boca Juniors": ((0, 50, 120), (250, 190, 0)), "River Plate": ((215, 25, 32), (245, 245, 245)),
}
PAIRS = [  # yerli ve önemli yabancı derbiler dönüşümlü (furkan 22.12.2026: diğer liglerden yalnız önemliler)
    ("Galatasaray", "Fenerbahçe"), ("Real Madrid", "Barcelona"), ("Beşiktaş", "Trabzonspor"), ("Milan", "Inter"),
    ("Liverpool", "Manchester United"), ("Fenerbahçe", "Beşiktaş"), ("Bayern Münih", "Dortmund"),
    ("Manchester City", "Manchester United"), ("Trabzonspor", "Galatasaray"), ("Boca Juniors", "River Plate"),
    ("Arsenal", "Tottenham"), ("Beşiktaş", "Galatasaray"), ("Roma", "Lazio"), ("PSG", "Marsilya"),
    ("Real Madrid", "Atlético Madrid"), ("Fenerbahçe", "Trabzonspor"), ("Celtic", "Rangers"), ("Juventus", "Inter"),
    ("Liverpool", "Everton"), ("Ajax", "Feyenoord"), ("Benfica", "Porto"),
]


def pick_sim(history, now_tr: datetime, pairs=None) -> dict | None:
    """pairs verilirse yalnız o eşleşmelerden seçer (Instagram: bu hafta oynanacak derbiler)."""
    ages = [(_days_since(history, "sim", _slug(a) + "-" + _slug(b), now_tr), -i) for i, (a, b) in enumerate(PAIRS)
            if pairs is None or (a, b) in pairs]
    age, neg = max(ages, default=(0, 0))
    if age < PAIR_DAYS:
        return None
    a, b = PAIRS[-neg]
    key = f"sim:{now_tr:%Y-%m-%d}:{_slug(a)}-{_slug(b)}"
    return {"type": "sim", "home": a, "away": b, "seed": key, "key": key,
            "title": f"{a} - {b}: Top simülasyonunda kim kazanır?",
            "description": f"{a} ile {b} topları dönen çemberde. Boşluktan çıkan golü yazar.\n"
                           "Eğlence amaçlı simülasyondur; gerçek maç sonucu ya da tahmini değildir.",
            "cta": "Sıradaki eşleşme ne olsun?",
            "hashtags": ["#" + re.sub(r"\W", "", a), "#" + re.sub(r"\W", "", b), "#Simülasyon"]}


# ---------------------------------------------------------------- içerik: zirve yarışı
RACE_LEAGUES = (("tur.1", "Süper Lig"), ("eng.1", "Premier Lig"), ("esp.1", "La Liga"))
_RACE_COLORS = {
    "Amed SFK": ((0, 140, 70), (220, 30, 40)), "Kocaelispor": ((0, 150, 70), (20, 20, 20)),
    "Kasımpaşa": ((30, 60, 150), WHITE), "Başakşehir": ((240, 100, 20), (20, 40, 100)),
    "Çaykur Rizespor": ((0, 150, 90), (30, 90, 190)), "Göztepe": ((225, 30, 40), (255, 205, 0)),
    "Gençlerbirliği": ((215, 25, 35), (20, 20, 20)), "Konyaspor": ((0, 140, 70), WHITE),
    "Çorum FK": ((210, 30, 35), (20, 20, 20)), "Erzurumspor": ((40, 110, 200), WHITE),
    "Alanyaspor": ((245, 130, 20), (0, 130, 70)), "Samsunspor": ((225, 25, 35), WHITE),
    "Gaziantep FK": ((200, 20, 35), (20, 20, 20)), "Eyüpspor": ((120, 70, 160), (250, 205, 40)),
    "Beşiktaş": ((235, 235, 235), (20, 20, 20)), "Fenerbahçe": ((255, 214, 0), (14, 28, 92)),
}
_RACE_NAMES = {"Erzurum BB": "Erzurumspor"}
_SPARE = ((70, 110, 200), (200, 80, 60), (60, 150, 110), (150, 90, 180), (200, 140, 40))


def _hex(value) -> tuple | None:
    if not re.fullmatch(r"[0-9a-fA-F]{6}", str(value or "")):
        return None
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _race_colors(name: str, team: dict) -> tuple:
    if name in _RACE_COLORS or name in CLUBS:
        return _RACE_COLORS.get(name) or CLUBS[name]
    a, b = _hex(team.get("color")), _hex(team.get("alternateColor"))
    if not a or sum(a) < 120:  # siyah çubuk koyu zeminde kaybolur (ESPN bazı takımlarda renk yerine 000000 verir)
        a, b = (b, a) if b and sum(b) >= 120 else (_SPARE[sum(map(ord, name)) % len(_SPARE)], WHITE)
    return a, b or WHITE


def _league_race(league: str, get) -> dict | None:
    """Takım maç listelerinden her maç sonrası (puan, averaj, atılan). Puan durumuyla tutmuyorsa None."""
    def fetch(path):
        r = get(f"{API}{path}", timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        return r.json() if r.status_code == 200 else {}
    children = fetch(f"/v2/sports/soccer/{league}/standings").get("children") or []
    if len(children) != 1:
        return None
    entries = children[0]["standings"]["entries"]
    teams = {}
    for ent in entries:
        tid = str(ent["team"]["id"])
        stats = {s.get("name"): s.get("value") for s in ent["stats"]}
        payload = fetch(f"/site/v2/sports/soccer/{league}/teams/{tid}/schedule")
        rows, total = [(0, 0, 0)], [0, 0, 0]
        for ev in sorted(payload.get("events") or [], key=lambda e: e["date"]):
            comp = ev["competitions"][0]
            if not comp["status"]["type"].get("completed"):
                continue
            me = next(c for c in comp["competitors"] if str(c["team"]["id"]) == tid)
            op = next(c for c in comp["competitors"] if str(c["team"]["id"]) != tid)
            gf, ga = int(float(me["score"]["value"])), int(float(op["score"]["value"]))
            total = [total[0] + 3 * (gf > ga) + (gf == ga), total[1] + gf - ga, total[2] + gf]
            rows.append(tuple(total))
        if len(rows) - 1 != int(stats["gamesPlayed"]) or total[0] != int(stats["points"]):
            print(f"Zirve yarışı ({league}): {ent['team'].get('displayName')} maç listesi tabloyla tutmuyor, atlandı.")
            return None
        name = tr_names.pick_team_name(ent["team"])
        name = _RACE_NAMES.get(name, name)
        teams[name] = {"id": tid, "rows": rows, "colors": _race_colors(name, payload.get("team") or {})}
    played = [len(t["rows"]) - 1 for t in teams.values()]
    if len(teams) < 10 or max(played) - min(played) > 3:
        return None
    return {"teams": teams, "rounds": min(played)}


def pick_race(history, now_tr: datetime, get=requests.get) -> dict | None:
    for league, label in sorted(RACE_LEAGUES, key=lambda x: -_days_since(history, "race", x[0], now_tr)):
        if _days_since(history, "race", league, now_tr) < RACE_DAYS:
            continue
        try:
            data = _league_race(league, get)
        except Exception as exc:
            print(f"Zirve yarışı ({league}) atlandı: {type(exc).__name__} {str(exc)[:80]}")
            continue
        n = data["rounds"] if data else 0
        last = max([int(k.split(":")[3]) for k in history or () if re.fullmatch(rf"race:[\d-]+:{re.escape(league)}:\d+", str(k))
                    and _days_since([k], "race", league, now_tr) < 200] or [0])
        if n < RACE_MIN_ROUNDS or 0 <= n - last < RACE_NEW_ROUNDS:
            continue
        return {"type": "race", "league": label, "rounds": n, "teams": data["teams"],
                "key": f"race:{now_tr:%Y-%m-%d}:{league}:{n}",
                "title": f"{label} zirve yarışı: İlk {n} maçta kim öne geçti?",
                "description": f"{label} takımlarının ilk {n} maçındaki puan yarışı, gerçek maç sonuçlarıyla.",
                "cta": "Sezonu kim şampiyon bitirir?",
                "hashtags": ["#" + label.replace(" ", ""), "#PuanDurumu", "#Futbol"]}
    return None


def pick_derby_sim(history, now_tr: datetime, derbies) -> dict | None:
    """Yalnız önümüzdeki günlerde gerçekten oynanacak derbinin simülasyonu (furkan 22.12.2026: derbi yokken
    derbi videosu gelmesin). Derbi yoksa ya da program okunamadıysa None, sıradaki oyun türüne geçilir."""
    for pair in derbies or ():
        item = pick_sim(history, now_tr, pairs=[tuple(pair)])
        if item:
            item["description"] = f"{pair[0]} - {pair[1]} maçına az kaldı.\n" + item["description"]
            return item
    return None


def pick_game(history, now_tr: datetime, get=requests.get, derbies=None, kinds=None) -> dict | None:
    """Sıradaki oyun; içeriği kalmayan tür atlanır, hiçbiri yoksa None.
    derbies: önümüzdeki günlerin derbileri; verilmezse sıra simülasyona gelince oyun_reels.game_derbies okur.
    kinds: yalnız bu türler (TikTok logo bilmecesini kullanmaz); verilmezse hepsi."""
    import shorts_oyun_ek  # o modül bunu içe aktarıyor
    import shorts_oyun_yeni

    def sim():
        if derbies is None:
            import oyun_reels  # oyun_reels bu modülü içe aktarıyor
            return pick_derby_sim(history, now_tr, oyun_reels.game_derbies(now_tr, get))
        return pick_derby_sim(history, now_tr, derbies)
    pickers = {k: (lambda f=f: f(history, now_tr)) for k, f in shorts_oyun_ek.PICKERS.items()}
    pickers |= {k: (lambda f=f: f(history, now_tr)) for k, f in shorts_oyun_yeni.PICKERS.items()}
    pickers |= {"career": lambda: pick_career(history), "sim": sim, "race": lambda: pick_race(history, now_tr, get),
                "blind": lambda: shorts_oyun_yeni.pick_blind(history, now_tr, get)}
    for kind in game_order(history):
        if kinds is not None and kind not in kinds:
            continue
        try:
            item = pickers[kind]()
        except Exception as exc:
            print(f"Oyun videosu ({kind}) atlandı: {str(exc)[:80]}")
            item = None
        if item:
            return item
    return None


# ---------------------------------------------------------------- kulüp logoları
LOGO_URL = "https://a.espncdn.com/i/teamlogos/soccer/500/{}.png"
ESPN_IDS = {  # yalnız ESPN takım listelerinden doğrulanan kimlikler
    "Galatasaray": 432, "Fenerbahçe": 436, "Beşiktaş": 1895, "Trabzonspor": 997, "Real Madrid": 86, "Barcelona": 83,
    "Atlético Madrid": 1068, "Milan": 103, "Inter": 110, "Juventus": 111, "Roma": 104, "Lazio": 112, "Fiorentina": 109,
    "Sampdoria": 2734, "Padova": 3952, "Brescia": 108, "Reggina": 117, "Liverpool": 364, "Everton": 368, "Arsenal": 359,
    "Tottenham": 367, "Chelsea": 363, "Aston Villa": 362, "Portsmouth": 385, "Manchester United": 360, "Manchester City": 382,
    "Bayern Münih": 132, "Dortmund": 124, "Schalke 04": 133, "Stuttgart": 134, "Wolfsburg": 138, "Darmstadt 98": 3812,
    "PSG": 160, "Marsilya": 176, "Lyon": 167, "Monaco": 174, "Le Mans": 2697, "Guingamp": 171, "Bordeaux": 159,
    "Ajax": 139, "Feyenoord": 142, "PSV": 148, "Benfica": 1929, "Porto": 437, "Sporting": 2250, "Celtic": 256, "Rangers": 257,
    "Boca Juniors": 5, "River Plate": 16, "Botafogo": 6086, "Cruzeiro": 2022, "Dinamo Kiev": 440, "Malmö FF": 2720,
    "Başakşehir": 7914, "Samsunspor": 11429, "Göztepe": 789, "Konyaspor": 7648, "Kasımpaşa": 6870, "Kocaelispor": 995,
    "Çaykur Rizespor": 7656, "Gençlerbirliği": 996, "Alanyaspor": 9078, "Gaziantep FK": 20070, "Eyüpspor": 20729,
    "Amed SFK": 132335, "Çorum FK": 132334, "Erzurumspor": 19267, "Rizespor": 7656, "Gaziantep": 20070,
    "Napoli": 114, "Parma": 115, "Atalanta": 105, "Como": 2572, "Torino": 239, "Pisa": 3956, "Venezia": 17530, "Valencia": 94,
    "Málaga": 99, "Sporting Gijón": 3788, "Lille": 166, "Nice": 2502, "Metz": 177, "Brest": 6997, "Boulogne": 7869,
    "Newcastle": 361, "West Ham": 371, "Stoke City": 336, "Preston": 394, "Leverkusen": 131, "Hamburg": 127,
    "Werder Bremen": 137, "Kaiserslautern": 130, "Groningen": 145, "Heerenveen": 146, "Sparta Prag": 433, "São Paulo": 2026,
    "Corinthians": 874, "Palmeiras": 2029, "Atlético Mineiro": 7632, "Newell's Old Boys": 14, "LA Galaxy": 187,
    "Orlando City": 12011, "New York City FC": 17606,
    "Antalyaspor": 3794, "Basel": 989, "Real Zaragoza": 91, "Den Bosch": 271,
    "New York Red Bulls": 190, "Shanghai Shenhua": 977, "Sydney FC": 5327, "Sagan Tosu": 6911,
    "Marítimo": 552, "Utrecht": 153, "Espanyol": 88, "Leeds United": 357, "Melbourne Victory": 5328, "Osasuna": 97,
    "Getafe": 2922, "Villarreal": 102, "Leganés": 17534, "Mallorca": 84, "Hoffenheim": 7911, "Vålerenga": 2791,
    "Rosenborg": 438, "Hertha Berlin": 129, "Genoa": 3263, "Sevilla": 243, "Wolverhampton": 380,
    "Leicester City": 375, "Nagoya Grampus": 7108, "Zwolle": 2565, "CSKA Sofya": 10834, "Peñarol": 2683,
    "Coventry City": 388, "DC United": 193, "Derby County": 374, "Middlesbrough": 369, "Fulham": 370,
    "Bristol City": 333, "Blackburn": 365, "Crystal Palace": 384, "Bournemouth": 349, "QPR": 334, "Norwich City": 381,
    "Nantes": 165, "Celta Vigo": 85, "Reims": 3243, "Auxerre": 172, "Sunderland": 366, "Panathinaikos": 443,
    "Grenoble": 6994, "Strasbourg": 180, "Argentinos Juniors": 3, "Vicenza": 120, "Bologna": 107, "Independiente": 11,
    "Internacional": 1936, "Estudiantes": 8, "Real Sociedad": 89, "Eibar": 3752, "Albacete": 2737, "Racing Club": 15,
    "Olympiacos": 435, "Valladolid": 95, "Cambuur": 3736, "Willem II": 156, "Real Betis": 244,
}
_LOGOS: dict = {}
_NO_LOGOS = False


@contextmanager
def logos_off():
    """Bu blokta kulüp logosu kullanılmaz; kulüpler renkleri ve baş harfleriyle çizilir. TikTok başkasına ait logo ya da
    filigran taşıyan videoyu Sana Özel akışına almıyor (Topluluk Kuralları, Bütünlük ve Özgünlük, 22.12.2026)."""
    global _NO_LOGOS
    import shorts_oyun_ek
    old, _NO_LOGOS = _NO_LOGOS, True
    shorts_oyun_ek.badge.cache_clear()
    try:
        yield
    finally:
        _NO_LOGOS = old
        shorts_oyun_ek.badge.cache_clear()


def crest(name: str, size: int, team_id=None) -> Image.Image | None:
    """Kulüp logosu (saydam, size kutusuna sığar). Kimlik yoksa, logo kapalıysa ya da inmezse None; her logo bir kez indirilir."""
    tid = team_id or ESPN_IDS.get(name)
    if not tid or _NO_LOGOS:
        return None
    if tid not in _LOGOS:
        _LOGOS[tid] = None
        try:
            r = requests.get(LOGO_URL.format(tid), timeout=5, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200:
                img = Image.open(io.BytesIO(r.content)).convert("RGBA")
                _LOGOS[tid] = img.crop(img.getchannel("A").getbbox())
        except Exception as exc:
            print(f"Logo inmedi ({name}): {str(exc)[:80]}")
    if _LOGOS[tid] is None:
        return None
    logo = _LOGOS[tid].copy()
    logo.thumbnail((size, size), Image.Resampling.LANCZOS)
    return logo


def badge(name: str, diameter: int, colors=None, team_id=None, ring: int = 0) -> Image.Image | None:
    """Beyaz disk üstünde logo; koyu ve açık logolar her zeminde okunur. ring: takım renginde halka kalınlığı."""
    n, k = diameter * 3, 3
    logo = crest(name, int((diameter - 2 * ring) * .74) * k, team_id)
    if logo is None:
        return None
    img = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(img)
    if ring:
        d.pieslice([0, 0, n - 1, n - 1], 90, 270, fill=colors[0])
        d.pieslice([0, 0, n - 1, n - 1], -90, 90, fill=colors[1])
    d.ellipse([ring * k, ring * k, n - 1 - ring * k, n - 1 - ring * k], fill=WHITE)
    img.alpha_composite(logo, ((n - logo.width) // 2, (n - logo.height) // 2))
    return img.resize((diameter, diameter), Image.Resampling.LANCZOS)


# ---------------------------------------------------------------- çizim yardımcıları
_FONTS: dict = {}


def _font(size: int, weight: str = "Black") -> ImageFont.FreeTypeFont:
    if (size, weight) not in _FONTS:
        _FONTS[size, weight] = ImageFont.truetype(str(ROOT / "assets" / "fonts" / f"InterDisplay-{weight}.otf"), size)
    return _FONTS[size, weight]


def _text(d, x, y, text, size, fill=WHITE, weight="Black", maxw=960, anchor="mm", **kw) -> None:
    while size > 12 and _font(size, weight).getlength(text) > maxw:
        size -= 2
    d.text((x, y), text, font=_font(size, weight), fill=fill, anchor=anchor, **kw)


def _tespit(d, y: int, item: dict, fill=MUTED) -> bool:
    """Shorts/TikTok tespit cümlesi (item["tespit"]; Instagram'da boş). Okunur boyda tek satıra sığmazsa çizilmez."""
    text = item.get("tespit") or ""
    size = next((s for s in (36, 34, 32, 30, 28) if text and _font(s, "Bold").getlength(text) <= 940), 0)
    if size:
        d.text((540, y), text, font=_font(size, "Bold"), fill=fill, anchor="mm")
    return bool(size)


def _background(top, bottom, glows=()) -> Image.Image:
    y = np.linspace(0, 1, H)[:, None, None]
    img = Image.fromarray(((np.array(top) * (1 - y) + np.array(bottom) * y) * np.ones((1, W, 1))).astype("uint8"))
    for x, cy, r, color in glows:
        mask = Image.new("L", (W // 4, H // 4))
        ImageDraw.Draw(mask).ellipse([(x - r) / 4, (cy - r) / 4, (x + r) / 4, (cy + r) / 4], fill=110)
        mask = mask.filter(ImageFilter.GaussianBlur(r / 9)).resize((W, H))
        img.paste(Image.new("RGB", (W, H), color), (0, 0), mask)
    return img


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _back(x: float) -> float:
    """Hafif taşıp yerine oturan geçiş."""
    x = max(0.0, min(1.0, x))
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def _mix(a, b, k: float) -> tuple:
    return tuple(int(x * k + y * (1 - k)) for x, y in zip(a, b))


class _Audio:
    """Tamamen sentez ses: telif talebi çıkmaz."""

    def __init__(self, dur: float):
        self.dur, self.buf = dur, np.zeros(int((dur + 1) * SR), "float32")

    def _add(self, t, x):
        i = int(t * SR)
        n = min(len(x), len(self.buf) - i)
        if n > 0:
            self.buf[i:i + n] += x[:n]

    def tone(self, t, freq, length=.25, vol=.2, decay=8, harm=.3):
        x = np.arange(int(length * SR)) / SR
        self._add(t, (np.sin(2 * np.pi * freq * x) + harm * np.sin(4 * np.pi * freq * x)) * np.exp(-decay * x)
                  * np.minimum(1, x * 400) * vol)

    def kick(self, t, vol=.35):
        x = np.arange(int(.25 * SR)) / SR
        self._add(t, np.sin(2 * np.pi * (48 * x + 9 * (1 - np.exp(-28 * x)))) * np.exp(-13 * x) * vol)

    def whoosh(self, t, length=.45, vol=.12):
        n = int(length * SR)
        x = np.convolve(np.random.default_rng(3).normal(size=n), np.ones(24) / 24, "same")
        self._add(max(0, t), x * np.sin(np.pi * np.arange(n) / n) ** 2 * vol * 4)

    def fanfare(self, t, vol=.16):
        for i, f in enumerate((523, 659, 784, 1047)):
            self.tone(t + i * .09, f, .7, vol, 4)

    def beat(self, t0, t1, bpm=112, vol=1.0, notes=(110, 110, 131, 98)):
        step, t, i = 60 / bpm, t0, 0
        hat = np.diff(np.random.default_rng(5).normal(size=int(.05 * SR)), prepend=0) * np.exp(-60 * np.arange(int(.05 * SR)) / SR)
        while t < t1:
            self.kick(t, .28 * vol)
            self._add(t + step / 2, hat * .035 * vol)
            self.tone(t + step / 2, notes[(i // 4) % 4], step * .45, .10 * vol, 5, .5)
            t, i = t + step, i + 1

    def save(self, path):
        x = self.buf[:int(self.dur * SR)]
        n = int(.15 * SR)
        x[-n:] *= np.linspace(1, 0, n)
        x = np.tanh(x * 1.3)
        x = x / max(float(abs(x).max()), 1e-6) * .85
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((x * 32767).astype("<i2").tobytes())


def _encode(frame, audio: _Audio, out_path) -> str:
    with tempfile.TemporaryDirectory(prefix="oyun_") as tmp:
        wav, log = Path(tmp) / "a.wav", Path(tmp) / "err.txt"
        audio.save(wav)
        with open(log, "wb") as err:
            p = subprocess.Popen(
                ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                 "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(out_path)],
                stdin=subprocess.PIPE, stderr=err)
            try:
                for i in range(int(audio.dur * FPS)):
                    p.stdin.write(frame(i / FPS).tobytes())
                p.stdin.close()
            except BrokenPipeError:
                pass
            except BaseException:
                p.kill()
                p.wait()
                raise
            code = p.wait()
        if code != 0:
            raise RuntimeError(f"ffmpeg hatası: {log.read_text(errors='replace')[-300:]}")
    return str(out_path)


# ---------------------------------------------------------------- video: kariyerden tahmin
_STOP_COLORS = ((200, 45, 60), (225, 120, 30), (40, 150, 110), (45, 95, 205), (130, 70, 190), (200, 30, 100))


def career_scene(item: dict) -> tuple:
    # İlk kulüp ilk karede hazır, sonrası hızlı akar (furkan 1.01.2027: 900-1000 izlenmenin üstü için)
    stops, hook, step, wait = item["stops"], -.4, 1.5, 3.0
    t1 = hook + step * len(stops)
    t2 = t1 + wait
    base = _background((30, 12, 60), (8, 16, 44), [(540, 300, 420, (120, 50, 190)), (900, 1500, 400, (20, 90, 160))])
    y0 = 560 + (6 - len(stops)) * 40
    logos = [badge(club, 98) for _, club, _ in stops]
    if _NO_LOGOS:  # logo yerine kulüp renginde baş harfli rozet: satır düzeni bozulmaz
        import shorts_oyun_ek
        logos = [shorts_oyun_ek.badge(club, 98) for _, club, _ in stops]

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        if t < t2:
            _text(d, 540, 185, "KİM BU FUTBOLCU?", 84)
            _text(d, 540, 262, "Kariyer yolundan tahmin et", 44, YELLOW, "Bold")
        if t < t1:
            z = 1.05 * (1 + .03 * math.sin(t * 5))
            d.ellipse([540 - 46 * z, 418 - 105 * z, 540 + 46 * z, 418 - 13 * z], fill=YELLOW)
            d.pieslice([540 - 95 * z, 418, 540 + 95 * z, 418 + 190 * z], 180, 360, fill=YELLOW)
            _text(d, 540, 468, "?", 84, (30, 12, 60))
        elif t < t2:
            left = t2 - t
            d.ellipse([440, 305, 640, 505], fill=YELLOW)
            d.arc([424, 289, 656, 521], -90, -90 + 360 * left / wait, fill=WHITE, width=14)
            _text(d, 540, 405, str(min(3, int(left) + 1)), int(110 + 40 * (left % 1)), (30, 12, 60))
        else:
            _text(d, 540, 190, item["name"], max(13, int(112 * _back((t - t2) / .35))), YELLOW)
            _text(d, 540, 300, item["fact"][0], 48)
            _text(d, 540, 362, item["fact"][1], 48)
            if item["after"]:
                _text(d, 540, 440, item["after"], 36, (180, 185, 225), "SemiBold")
        for i, (years, club, country) in enumerate(stops):
            start, y = hook + i * step, y0 + i * 152
            u = (t - start) / .4
            if i and t > start - .3:
                d.line([132, y - 26, 132, y - 26 + 26 * _ease((t - start + .3) / .4)], fill=YELLOW, width=8)
            if u <= 0:
                d.rounded_rectangle([60, y, 1020, y + 126], 28, outline=(70, 70, 130), width=3)
                _text(d, 132, y + 63, str(i + 1), 50, (90, 90, 150))
                continue
            x = 60 + int(700 * (1 - _ease(u)))
            d.rounded_rectangle([x, y, x + 960, y + 126], 28, fill=(58, 60, 140) if t < min(t1, start + step) else (36, 40, 92))
            d.rounded_rectangle([x, y, x + 144, y + 126], 28, fill=_STOP_COLORS[i])
            _text(d, x + 72, y + 63, str(i + 1), 62)
            if logos[i]:
                img.paste(logos[i], (x + 158, y + 14), logos[i])
            left = x + 274
            _text(d, left, y + 44, club, 54, anchor="lm", maxw=430)
            _text(d, left, y + 96, country, 34, (180, 190, 230), "SemiBold", anchor="lm")
            _text(d, x + 936, y + 63, years, 40, YELLOW, "ExtraBold", anchor="rm")
        low = y0 + len(stops) * 152 + 43
        both = low + 72 <= SAFE_BOTTOM - 35  # altı duraklı yolda ikisine birden yer yok: cümle geri sayımda görünür
        cta_on = t > t2 + .8 and item.get("comment_cta", True)
        drawn = t >= t1 and (both or not cta_on) and _tespit(d, low, item, YELLOW)
        if cta_on:
            _text(d, 540, low + 72 if drawn and both else low, f"{item['cta']} Yoruma yaz", 50)
        return img

    a = _Audio(t2 + 3.0)
    a.whoosh(0)
    a.beat(0, t1, 104, .8)
    for i in range(len(stops)):
        a.whoosh(hook + i * step - .1)
        a.tone(max(0, hook + i * step + .15), 392 * 2 ** (i / 6), .5, .18, 6)
    for i in range(3):
        a.kick(t1 + i, .4)
        a.tone(t1 + i, 880, .15, .15, 15)
    a.fanfare(t2, .22)
    a.beat(t2 + .3, a.dur - .8, 104, .8)
    return frame, a


# ---------------------------------------------------------------- video: top simülasyonu
CX, CY, RING, BALL, SIM_SEC = 540, 930, 410, 58, 25.0
_GAP, _SUB = math.radians(21), 8


def simulate(seed) -> tuple:
    """İki top yer çekimiyle dönen çemberde; boşluktan çıkan gol yazar. (kareler, olaylar, skor)"""
    rng = random.Random(str(seed))
    dt, spin, angle0 = 1 / FPS / _SUB, rng.choice((-1, 1)) * rng.uniform(.95, 1.35), rng.uniform(0, 6.28)

    def spawn(i):
        a = rng.uniform(0, 2 * math.pi)
        return [CX + (-90 if i == 0 else 90), CY, 640 * math.cos(a), 640 * math.sin(a)]
    balls, score, out, frames, events = [spawn(0), spawn(1)], [0, 0], [0.0, 0.0], [], []
    for k in range(int(SIM_SEC * FPS)):
        for s in range(_SUB):
            t = (k + s / _SUB) / FPS
            gap = angle0 + spin * t
            for i in (0, 1):
                p = balls[i]
                if out[i] <= 0:
                    p[3] += 520 * dt
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                if out[i] > 0:  # gol sonrası dışarı uçuyor
                    out[i] -= dt
                    if out[i] <= 0:
                        balls[i] = spawn(i)
                    continue
                dx, dy = p[0] - CX, p[1] - CY
                dist = math.hypot(dx, dy)
                if dist <= RING - BALL:
                    continue
                if abs((math.atan2(dy, dx) - gap + math.pi) % (2 * math.pi) - math.pi) < _GAP - .03:
                    if dist > RING + 8:
                        score[i] += 1
                        out[i] = .55
                        events.append((t, "gol", i))
                    continue
                nx, ny = dx / dist, dy / dist
                v = p[2] * nx + p[3] * ny
                if v > 0:
                    vx, vy, turn = p[2] - 2 * v * nx, p[3] - 2 * v * ny, rng.uniform(-.22, .22)
                    c, q = math.cos(turn), math.sin(turn)
                    vx, vy = vx * c - vy * q, vx * q + vy * c
                    speed = math.hypot(vx, vy)
                    z = min(1080, max(720, speed)) / speed
                    p[2], p[3] = vx * z, vy * z
                    events.append((t, "duvar", i))
                p[0], p[1] = CX + nx * (RING - BALL), CY + ny * (RING - BALL)
            if out[0] <= 0 and out[1] <= 0:
                p, q = balls
                dx, dy = q[0] - p[0], q[1] - p[1]
                dist = math.hypot(dx, dy)
                if 0 < dist < 2 * BALL:
                    nx, ny, push = dx / dist, dy / dist, (2 * BALL - dist) / 2
                    v = (q[2] - p[2]) * nx + (q[3] - p[3]) * ny
                    p[0], p[1], q[0], q[1] = p[0] - nx * push, p[1] - ny * push, q[0] + nx * push, q[1] + ny * push
                    if v < 0:
                        p[2], p[3], q[2], q[3] = p[2] + v * nx, p[3] + v * ny, q[2] - v * nx, q[3] - v * ny
                        events.append((t, "top", 0))
        frames.append((gap, tuple((b[0], b[1]) for b in balls), tuple(score), tuple(out)))
    return frames, events, score


def good_match(seed: str) -> tuple:
    """Kazananı seçmez; yalnız izlenir maç arar: erken ve geç gol, 2-6 gol, en çok 2 fark."""
    for n in range(3000):
        frames, events, score = simulate(f"{seed}#{n}")
        goals = [t for t, kind, _ in events if kind == "gol"]
        if (2 <= len(goals) <= 6 and abs(score[0] - score[1]) <= 2 and 1.5 < goals[0] < 8
                and SIM_SEC - 7 < goals[-1] < SIM_SEC - .9):
            return frames, events, score
    raise RuntimeError("Uygun simülasyon bulunamadı")


def _ball_sprites(c1, c2) -> list:
    n = BALL * 6
    mask, face = Image.new("L", (n, n)), Image.new("RGB", (n, n), c1)
    ImageDraw.Draw(mask).ellipse([0, 0, n - 1, n - 1], fill=255)
    ImageDraw.Draw(face).rectangle([n // 2, 0, n, n], fill=c2)
    ball = Image.new("RGBA", (n, n))
    ball.paste(face, (0, 0), mask)
    ImageDraw.Draw(ball).ellipse([4, 4, n - 5, n - 5], outline=WHITE, width=15)
    return [ball.rotate(k * 6, resample=Image.Resampling.BICUBIC).resize((2 * BALL, 2 * BALL), Image.Resampling.LANCZOS)
            for k in range(60)]


def sim_scene(item: dict) -> tuple:
    names = (item["home"], item["away"])
    colors = [CLUBS[n] for n in names]
    frames, events, _ = good_match(item["seed"])
    goals = [(t, i) for t, kind, i in events if kind == "gol"]
    logos = [badge(n, 2 * BALL, c, ring=7) for n, c in zip(names, colors)]
    # İki logo da inmişse toplar dik duran logolu diskler, değilse ikisi de iki renkli top
    sprites = [[b] for b in logos] if all(logos) else [_ball_sprites(*c) for c in colors]
    small = [badge(n, 92) if all(logos) else None for n in names]
    # Zemin rengi eşleşmeye göre değişir: videolar birbirinin kopyası gibi durmasın
    tint = random.Random("-".join(sorted(names))).choice(((20, 120, 80), (30, 90, 170), (110, 50, 150), (150, 80, 30), (20, 120, 140)))
    floor = _mix(tint, (8, 16, 36), .22)
    line = _mix(tint, floor, .55)
    base = _background(_mix(tint, (6, 12, 30), .25), (8, 16, 36), [(CX, CY, 560, tint)])
    d = ImageDraw.Draw(base)
    d.line([CX - RING, CY, CX + RING, CY], fill=line, width=4)
    d.ellipse([CX - 120, CY - 120, CX + 120, CY + 120], outline=line, width=4)
    _text(d, 540, 175, "Çemberden çıkan golü yazar!", 50, YELLOW)
    _text(d, 540, 1420, "Bu bir top simülasyonudur, gerçek maç sonucu değildir", 32, (185, 200, 215), "SemiBold")

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        k = min(int(t * FPS), len(frames) - 1)
        gap, balls, score, out = frames[k]
        pop = [max([0.0] + [1 - (t - g) / .4 for g, i in goals if i == j and 0 <= t - g < .4]) for j in (0, 1)]
        for i, x in enumerate((60, 560)):
            d.rounded_rectangle([x, 232, x + 460, 372], 28, fill=colors[i][0], outline=_mix(WHITE, colors[i][0], .3), width=3)
            d.rectangle([x + 30, 360, x + 430, 370], fill=colors[i][1])
            if small[i]:
                img.paste(small[i], (x + 20, 250), small[i])
            left = 126 if small[i] else 28
            _text(d, x + left, 300, names[i], 48, weight="ExtraBold", maxw=336 - left, anchor="lm")
            _text(d, x + 400, 300, str(score[i]), 96 + int(50 * pop[i]))
        minute = min(90, int(90 * t / SIM_SEC))
        _text(d, 540, 428, f"{minute}'", 60, WHITE if minute < 80 else (255, 110, 90))
        ring = Image.new("L", (2 * (RING + 24),) * 2)
        ImageDraw.Draw(ring).arc([4, 4, 2 * (RING + 20), 2 * (RING + 20)], math.degrees(gap + _GAP),
                                 math.degrees(gap - _GAP) + 360, fill=255, width=20)
        img.paste(Image.new("RGB", ring.size, _mix(YELLOW, (235, 235, 235), max(pop))), (CX - RING - 24, CY - RING - 24), ring)
        for a in (gap - _GAP, gap + _GAP):
            x, y = CX + (RING + 10) * math.cos(a), CY + (RING + 10) * math.sin(a)
            d.ellipse([x - 17, y - 17, x + 17, y + 17], fill=(255, 90, 80))
        if t < SIM_SEC:
            for i in (0, 1):
                for q in range(9, 0, -1):  # iz; yeniden doğduğu andan öncesi çizilmez
                    if out[i] <= 0 and k >= q and all(frames[k - m][3][i] <= 0 for m in range(q + 1)):
                        x, y = frames[k - q][1][i]
                        z = BALL * (1 - q / 11)
                        d.ellipse([x - z, y - z, x + z, y + z], fill=_mix(colors[i][1], floor, .08 + .025 * (9 - q)))
            for i in (0, 1):
                x, y = balls[i]
                sprite = sprites[i][int((k * (7 if i else -7)) % 360 / 6) % len(sprites[i])]
                img.paste(sprite, (int(x - BALL), int(y - BALL)), sprite)
            for g, i in goals:
                u = t - g
                if 0 <= u < .9:
                    rng = random.Random(int(g * 99))
                    for _ in range(46):
                        a, v, z = rng.uniform(0, 6.28), rng.uniform(250, 1000), 12 * (1 - u)
                        x, y = CX + v * u * math.cos(a), CY + v * u * math.sin(a) + 500 * u * u
                        d.rectangle([x - z, y - z, x + z, y + z], fill=colors[i][rng.randrange(2)])
                    _text(d, 540, CY, "GOOOL!", max(13, int(170 * _back(u / .3))), stroke_width=8, stroke_fill=colors[i][0])
        else:
            z = _back((t - SIM_SEC) / .35)
            low = 230 if item.get("comment_cta", True) else 90  # yorum satırları yoksa kutu kısalır
            d.rounded_rectangle([110, CY - max(1, int(230 * z)), 970, CY + max(1, int(low * z))], 44, fill=YELLOW)
            if z > .8:
                win = "Berabere" if score[0] == score[1] else f"Kazanan: {names[score[1] > score[0]]}"
                _text(d, 540, 780, win, 56, (90, 70, 10), maxw=800)
                _text(d, 540, 910, f"{score[0]} - {score[1]}", 170, DARK)
                if item.get("comment_cta", True):
                    _text(d, 540, 1040, item["cta"], 56, DARK, maxw=800)
                    _text(d, 540, 1104, "Yoruma yaz, onu da yapalım", 38, (70, 55, 10), "Bold")
                _tespit(d, 1488, item, WHITE)
        return img

    a = _Audio(SIM_SEC + 3.8)
    a.whoosh(0)
    scale, n, last = (523, 587, 659, 784, 880, 1047, 1175, 1319), 0, -1.0
    for t, kind, _ in events:
        if kind == "gol":
            a.fanfare(t)
            a.whoosh(t, .9, .25)
            n = 0
        elif t - last > .04:
            a.tone(t, scale[n % 8] * (1 if kind == "duvar" else .5), .28, .13, 11)
            n, last = n + 1, t
    a.beat(0, SIM_SEC, 122, .55)
    a.tone(SIM_SEC, 2300, .35, .10, 2)
    a.tone(SIM_SEC + .4, 2300, .6, .10, 2)
    a.fanfare(SIM_SEC + .9, .1)
    return frame, a


# ---------------------------------------------------------------- video: zirve yarışı
def race_ranks(teams: dict, rounds: int) -> list:
    """Her maç sonrası {takım: sıra (0 = lider)}."""
    return [{t: i for i, t in enumerate(sorted(teams, key=lambda t: (tuple(-x for x in teams[t]["rows"][n]), t)))}
            for n in range(rounds + 1)]


def race_clock(rounds: int) -> tuple:
    """(açılış süresi, maç başına süre)"""
    return 1.3, max(.5, min(1.05, 17 / rounds))


def audit_times(item: dict, count: int, duration: float) -> list | None:
    """Denetçinin bakacağı anlar: puan yarışında sollamanın ortası değil, sıralamanın durulduğu anlar (diğer türlerde None).
    Sıralama kulelerinde sayılar büyürken ara değer görünür: açılış karesi ve tam liste denetlenir."""
    if item.get("type") == "ranking":
        return [1.2] + [duration - 1.9 + .35 * i for i in range(count - 1)]
    if item.get("type") in ("rules", "blind", "memory"):
        import shorts_oyun_yeni  # o modül bunu içe aktarıyor
        return shorts_oyun_yeni.audit_times(item)
    if item.get("type") != "race":
        return None
    rounds = item["rounds"]
    hook, step = race_clock(rounds)
    return [hook + (round(rounds * i / (count - 1)) - .15) * step for i in range(count - 1)] + [duration]


def race_scene(item: dict) -> tuple:
    teams, rounds = item["teams"], item["rounds"]
    ranks = race_ranks(teams, rounds)
    leaders = [""] + [min(r, key=r.get) for r in ranks[1:]]
    hook, step = race_clock(rounds)
    done = hook + rounds * step
    logos = {name: badge(name, 62, team_id=t.get("id")) for name, t in teams.items()}
    top_pts = max(t["rows"][rounds][0] for t in teams.values())
    y0, row_h, show = 496, 92, 10
    base = _background((9, 14, 34), (20, 26, 66), [(150, 300, 420, (60, 40, 140)), (950, 1500, 460, (20, 90, 150))])
    d = ImageDraw.Draw(base)
    _text(d, 540, 190, tr_names.tr_upper(item["league"]) + " ZİRVE YARIŞI", 66)
    _text(d, 540, 262, f"İlk {rounds} maçta kim yükseldi, kim düştü?", 42, YELLOW, "Bold")
    _text(d, 1020, 366, "LİDER", 30, MUTED, "Bold", anchor="rm")

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        q = max(0.0, min(rounds, (t - hook) / step))
        n = int(q)
        n2, e = min(n + 1, rounds), _ease((q - n) / .5)
        shown = min(rounds, n + (q - n > .3))
        _text(d, 60, 392, f"{shown}. MAÇ" if shown else "BAŞLIYOR", 92, anchor="lm", maxw=560)
        _text(d, 1020, 412, leaders[shown] or "?", 48, YELLOW, maxw=430, anchor="rm")
        d.rectangle([60, 452, 1020, 458], fill=(45, 55, 100))
        d.rectangle([60, 452, 60 + 960 * q / rounds, 458], fill=YELLOW)
        rows = []
        for name, team in teams.items():
            r = ranks[n][name] * (1 - e) + ranks[n2][name] * e if n else ranks[1][name]
            rows.append((r, team["rows"][n][0] * (1 - e) + team["rows"][n2][0] * e, name))
        for r, pts, name in sorted(rows, reverse=True):
            if r > show - .5:
                continue
            fade, y = min(1, (show - .5 - r) * 2), y0 + r * row_h
            width = 500 + 440 * pts / max(1, top_pts)
            if t < hook:
                width *= _back((t + .3 - r * .03) / .6)
            width = max(width, 60)
            a, b = (_mix(c, (16, 22, 52), fade) for c in teams[name]["colors"])
            d.rounded_rectangle([60, y, 60 + width, y + 76], 18, fill=a)
            d.rounded_rectangle([60, y, 84, y + 76], 8, fill=b)
            logo = logos[name]
            if logo and width > 170:
                img.paste(logo, (94, int(y) + 7), logo)
            left = 168 if logo else 104
            if width > 260:
                ink = DARK if .3 * a[0] + .59 * a[1] + .11 * a[2] > 150 else WHITE
                _text(d, left, y + 38, name, 42, ink, "ExtraBold", maxw=min(width - 40 - left, 330), anchor="lm")
            if width > 400:  # puan çubuğun içinde: sollamada öndeki arkadakini temiz örter
                _text(d, 42 + width, y + 38, str(int(pts + .5)), 50, ink, anchor="rm")
        if t > done:  # sıralama durulunca, başlık ile maç sayacı arasında
            _tespit(d, 318, item, WHITE)
        if t > done + .5 and item.get("comment_cta", True):
            z = _back((t - done - .5) / .4)
            h = max(1, int(74 * z))
            d.rounded_rectangle([90, 1500 - h, 990, 1500 + h], 30, fill=YELLOW)
            if z > .8:
                _text(d, 540, 1476, item["cta"], 54, DARK, maxw=840)
                _text(d, 540, 1537, "Yorumlara yaz", 38, (60, 50, 20), "Bold")
        return img

    a = _Audio(done + 3.6)
    a.beat(0, a.dur - 1.2, 114)
    a.whoosh(0)
    for i in range(1, rounds + 1):
        t = hook + (i - 1) * step + .3
        a.tone(t, 440 * 2 ** (min(i, 24) / 24), .2, .10, 14)
        if i > 1 and leaders[i] != leaders[i - 1]:
            a.tone(t + .1, 880, .5, .16, 5)
            a.tone(t + .2, 1175, .5, .16, 5)
    a.fanfare(done + .4)
    return frame, a


SCENES = {"career": career_scene, "sim": sim_scene, "race": race_scene}


def build(item: dict, out_path, comment_cta: bool = True) -> str:
    """pick_* çıktısından sesli mp4 üretir, yolu döner. comment_cta=False yorum çağrısını kaldırır (Instagram)."""
    import shorts_oyun_ek
    import shorts_oyun_yeni
    if item["type"] in shorts_oyun_yeni.TYPES:  # HyperFrames sahnesi
        return shorts_oyun_yeni.render({**item, "comment_cta": comment_cta}, out_path)
    frame, audio = (SCENES | shorts_oyun_ek.SCENES)[item["type"]]({**item, "comment_cta": comment_cta})
    return _encode(frame, audio, out_path)
