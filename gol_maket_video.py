"""Maket gol için ikinci kaynak: golün resmi YouTube videosu (kullanıcı isteği 22.12.2026, maç yazısı yoksa).

Gemini videoyu bağlantıdan üç kez ayrı izler; yalnız en az iki izlemede aynı çıkan ayrıntı kullanılır. Golcü ve asist
beIN/ESPN maç verisiyle tutmalı. Video indirilmez, görüntüsü ya da sesi paylaşıma girmez: yalnız golün gelişimi okunur.
Yalnız resmi hesapların videosu kabul edilir (CHANNELS, YouTube oEmbed ile doğrulanır).
"""
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gol_maket_veri as veri

CHANNELS = {"a spor", "atv", "ziraat turkiye kupasi", "bein sports turkiye", "trt spor", "fenerbahce sk", "galatasaray",
            "besiktas jk", "trabzonspor"}
# Yalnız güçlü model: flash-lite modelleri bilinen iki golü yanlış okudu (22.12.2026 denemesi). Yoğunsa yeniden denenir.
MODELS = ("gemini-3.8-flash",)
TOTAL_SEC = 270          # izlemelerin toplam süresi; tur 20 dk, çizim ve yayına en az 10 dk kalmalı
LOOKS = 3
BUSY_WAIT = 30
# Önceden okunmuş videolar {video kimliği: [izleme adımları]}: deneme ve canlı tur aynı veriyi kullansın, kota harcanmasın
READ_FILE = Path(__file__).resolve().parent / "assets" / "gol_maket" / "videodan.json"
_PASS = ("orta", "pas", "ara_pas", "indirme")


def info(url: str, requests_mod=None) -> dict | None:
    """Resmi hesabın videosuysa {"url","title","channel"}; değilse None."""
    import requests
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url or "")
    if not m:
        return None
    url = f"https://www.youtube.com/watch?v={m.group(1)}"
    try:
        r = (requests_mod or requests).get("https://www.youtube.com/oembed", params={"url": url, "format": "json"}, timeout=15)
        d = r.json() if r.status_code == 200 else {}
    except Exception as exc:
        print(f"[MAKET] video bilgisi alınamadı: {str(exc)[:80]}")
        return None
    channel = str(d.get("author_name", ""))
    if veri._fold(channel).strip() not in CHANNELS:
        print(f"[MAKET] resmi hesap değil, video kullanılmadı: {channel or '?'}")
        return None
    return {"url": url, "title": str(d.get("title", "")), "channel": channel}


def goal_of_title(title: str, rows: list) -> dict | None:
    """Tek gollük videonun ('GOL | Nene | Fenerbahçe 2-1 Erzincanspor') maç verisindeki golü: soyadı ve (yazıyorsa) skor."""
    words = veri._text_words(title)
    hits = [g for g in rows if veri._words(g["player"]) and veri._words(g["player"])[-1] in words]
    m = re.search(r"\b(\d{1,2})\s*-\s*(\d{1,2})\b", title)
    if m:
        hits = [g for g in hits if tuple(g["score"]) == (int(m.group(1)), int(m.group(2)))]
    return hits[0] if len(hits) == 1 else None


def _prompt(g: dict, home: str, away: str) -> str:
    team = home if g["side"] == "home" else away
    return f"""Bu videoda {home} - {away} maçında {team} oyuncusu {g['player']}'in {g['minute']}. dakikadaki golü var.
Golün gelişimini görüntüden izle (canlı oynanışı ve tekrarları birlikte değerlendir) ve golle biten hücumun SON en çok 4 adımını JSON yaz.

KURALLAR:
- Yalnız görüntüde gördüğünü yaz; emin değilsen "bilinmiyor" ya da "" yaz. Tahmin etme.
- Adımlar oluş sırasıyla; son adım her zaman golcünün bitirişi, tip'i "sut" ya da "kafa". Doğrudan serbest vuruş golü tek adım
  "serbest_vurus", penaltı golü tek adım "penalti".
- "tip": {", ".join(veri.TIPS)}
  (orta=kanattan ceza sahasına orta, ara_pas=savunma arkasına pas, indirme=tek dokunuşla aktarma, calim=topla sürme,
  top_kapma=rakipten top kazanma, kurtarilan_sut=kalecinin/direğin döndürdüğü şut, savunmadan_seken=rakipten sekip düşen top)
- "oyuncu": topu oynayanın soyadı; yalnız ekrandaki yazıdan, formadaki isimden ya da spikerden kesin biliyorsan, yoksa "bilinmiyor".
- "bolge": oyuncunun yeri, hücum eden takımın gözünden (kaleye bakarken sol/sağ): {", ".join(veri.ZONE_PATTERNS)}, bilinmiyor
- Yalnız son adıma "ayak": "sol" | "sag" | "" ve "kose": "kaleci_sol" (kalecinin solu) | "kaleci_sag" | "yakin" | "uzak" | "".
- "gol_var": videoda bu gol gerçekten görünüyor mu (true/false).

YANIT yalnız JSON: {{"gol_var": true, "adimlar": [{{"tip": "...", "oyuncu": "...", "bolge": "...", "ayak": "", "kose": ""}}]}}"""


def _look(url: str, prompt: str, generate, n: int) -> list | None:
    t0 = time.monotonic()
    payload = {"contents": [{"parts": [{"file_data": {"file_uri": url}}, {"text": prompt}]}],
                         "generationConfig": {"temperature": 0.2 * n, "responseMimeType": "application/json"}}
    r, model = None, ""
    while not model:
        left = TOTAL_SEC - (time.monotonic() - t0)
        if left < 30:
            break
        r, model = generate(payload, timeout=min(180, int(left)), models=list(MODELS))
        if not model and getattr(r, "status_code", 503) not in (429, 500, 502, 503, 504):
            break
        if not model:
            time.sleep(BUSY_WAIT)
    if not model or r is None:
        print(f"[MAKET] video izlenemedi: {str(getattr(r, 'text', ''))[:200]}")
        return None
    try:
        parts = r.json()["candidates"][0]["content"]["parts"]
        obj = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", "".join(p.get("text", "") for p in parts).strip()))
        obj = obj[0] if isinstance(obj, list) else obj
        print(f"[MAKET] izleme {n + 1} ({model}, {time.monotonic() - t0:.0f} sn): {json.dumps(obj, ensure_ascii=False)[:700]}")
        steps = obj.get("adimlar")
        ok = obj.get("gol_var") is True and isinstance(steps, list) and steps and all(
            isinstance(s, dict) and s.get("tip") in veri.TIPS for s in steps) and steps[-1]["tip"] in veri.FINISH_TIPS
        if not ok:
            return None
        # Korneri kullanan aynı zamanda 'orta' diye ikinci kez yazılabiliyor: tek vuruştur
        steps = [s for i, s in enumerate(steps) if not (i and steps[i - 1]["tip"] in ("korner", "serbest_vurus", "tac") and _kind(s["tip"]) == "pas"
                                                        and i < len(steps) - 1 and s.get("oyuncu") == steps[i - 1].get("oyuncu"))]
        return steps[-4:]
    except Exception as exc:
        print(f"[MAKET] video yanıtı okunamadı: {str(exc)[:80]}")
        return None


def _stored(url: str) -> list:
    try:
        return json.loads(READ_FILE.read_text(encoding="utf-8")).get(url[-11:]) or []
    except (OSError, ValueError):
        return []


def _kind(tip: str) -> str:
    return "pas" if tip in _PASS else tip


def _vote(values: list, default: str) -> str:
    val, n = Counter(v for v in values if v).most_common(1)[0] if any(values) else (default, 0)
    return val if n >= 2 else default


def agree(looks: list, scorer: str, assist: str = "") -> tuple:
    """İzlemelerin ortak golü: (adımlar, "") ya da (None, neden). Tek izlemede görünen ayrıntı atılır.
    Uzun gelişimde anlaşılamazsa yalnız son 3, sonra son 2 adım (top sürme sayılmadan) karşılaştırılır."""
    looks = [l for l in looks if l]
    if len(looks) < 2:
        return None, "video en az iki kez okunamadı"
    group = None
    for size, drop in ((4, ()), (4, ("calim",)), (3, ("calim",)), (2, ("calim",))):
        cut = [[s for i, s in enumerate(l) if s["tip"] not in drop or i == len(l) - 1][-size:] for l in looks]
        kinds, n = Counter(tuple(_kind(s["tip"]) for s in l) for l in cut).most_common(1)[0]
        if n >= 2:
            group = [l for l in cut if tuple(_kind(s["tip"]) for s in l) == kinds]
            break
    if not group:
        return None, "izlemeler birbirini tutmuyor"
    out = []
    for i in range(len(group[0])):
        col, last = [l[i] for l in group], i == len(group[0]) - 1
        kind = _kind(col[0]["tip"])
        zone = _vote([s.get("bolge") if s.get("bolge") in veri.ZONE_PATTERNS else "" for s in col], "bilinmiyor")
        # Golcünün kendi top sürüşü: en az iki izlemede onun adı yazıyorsa
        own = sum(veri._words(scorer)[-1:] == veri._words(str(s.get("oyuncu") or ""))[-1:] for s in col) >= 2
        step = {"tip": _vote([s["tip"] for s in col], kind), "oyuncu": scorer if own else "bilinmiyor", "bolge": zone, "alinti": "video"}
        if last:
            step.update(oyuncu=scorer, ayak=_vote([s.get("ayak") if s.get("ayak") in veri.AYAKLAR else "" for s in col], ""),
                        kose=_vote([s.get("kose") if s.get("kose") in veri.KOSELER else "" for s in col], ""))
        out.append(step)
    # Ad yalnız maç verisinden: asist, golden hemen önceki pasa yazılır; veride asist yoksa ad yazılmaz
    prev = [s for s in out[:-1] if _kind(s["tip"]) in ("pas", "korner", "serbest_vurus", "tac")]
    if assist:
        if not prev or any(s["tip"] in ("savunmadan_seken", "kurtarilan_sut", "top_kapma") for s in out[out.index(prev[-1]):-1]):
            return None, f"maç verisindeki asist ({assist}) videodan okunan gelişimle tutmuyor"
        prev[-1]["oyuncu"] = assist
    return out, ""


def read_goal(video: dict, g: dict, home: str, away: str, generate=None) -> tuple:
    """(gol, "") ya da (None, neden). `g`: match_goals biçiminde gol + "assist"."""
    if generate is None:
        from gemini_client import generate_content as generate
    prompt = _prompt(g, home, away)
    looks = _stored(video["url"])
    if not looks:
        with ThreadPoolExecutor(LOOKS) as pool:  # aynı anda: tur süresi 20 dk, çizime en az 8 dk kalmalı
            looks = list(pool.map(lambda n: _look(video["url"], prompt, generate, n), range(LOOKS)))
    steps, why = agree(looks, g["player"], g.get("assist") or "")
    if not steps:
        return None, why
    return {"golcu": g["player"], "takim": "ev" if g["side"] == "home" else "dep", "kaleci": "", "adimlar": steps, "kaynak": "video"}, ""


def read_only(spec: str) -> None:
    """Deneme: 'oku:URL|golcü|dakika|ev|deplasman|home/away|asist;...' Çizim yapmadan okunan gelişimi loga yazar."""
    for one in spec.removeprefix("oku:").split(";"):
        url, player, minute, home, away, side, assist = (one.split("|") + [""] * 7)[:7]
        video = info(url)
        if video:
            goal, why = read_goal(video, dict(player=player, minute=minute, side=side or "home", assist=assist), home, away)
            print(f"[MAKET] OKUMA {player} {minute}': " + (json.dumps(goal["adimlar"], ensure_ascii=False) if goal else why), flush=True)
