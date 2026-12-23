"""Acil haber tarayıcısı (iki repoda aynı dosya, 22.12.2026): 5 dakikada bir hafif tarama, bot.py import edilmez.

Haber reposu: `econ_flash.py` taraması bittikten sonra `scan_news("haber")` ile büyük gündem olayı (büyük deprem, okul
tatili, bina çökmesi, ateşkes, OHAL) aranır.
Spor reposu (`acil_tarama.yml`): önce dört büyüklerin yeni biten maçı (ESPN + Maçkolik; `posted_scores`'ta yoksa), sonra
istifa / görevden alma / KAP / imza / şampiyonluk haberi.
Bulunca ana botu `mode=breaking` ile ACİL şeritte (slot boş) başlatır; seçimi, doğrulamayı, tekrar kilidini ve son denetimi
yine ana bot yapar. Elle başlatılmış sayılan turda günlük sınır uygulanmadığı için sınırlar burada denetlenir.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
TR_TZ = timezone(timedelta(hours=3))
FRESH_MINUTES = 60
FUTURE_MINUTES = 190         # CNN Türk RSS saati TSİ'yi UTC diye yazıyor (fix_clock düzeltir)
CLOCK_SHIFT_SEC = 3 * 3600
NEWS_GAP_MIN = 60            # bot.MIN_MINUTES_BETWEEN_BREAKING
NEWS_RETRY_MIN = 15          # acil tur paylaşamadan bittiyse aynı haber için yeniden deneme arası
MAX_NEWS_TRIES = 3           # 75 dk içinde
MATCH_GAP_MIN = 20
MAX_NEWS_DAY = 4             # bot.MAX_DAILY_BREAKING
MAX_DISPATCH_6H = 6
MAX_TOTAL_PER_HOUR, DAILY_SOFT_CAP = 6, 60  # account_guard ile aynı
TITLE_BREAKING = "ACİL • breaking"
WORKFLOW = {"haber": "instagram_news_bot.yml", "spor": "spor_bot.yml"}

_SOFT_RE = re.compile(r"\?|\bm[ıiuü]\b|iddia|tahmin|senaryo|kulis|olabilir|bekleniyor|beklenen|uzman|uyar[ıd]|yıl ?dönümü|"
                      r"yıl önce|anma|tatbikat|ne zaman|ne dedi|yorum|gündeminde|görüşme|istedi|çağrı|yalanla|ihtimal|gerekçe|dava|neden\b")
_NEWS_RE = re.compile(r"okullar(?:da)? tatil|eğitime ara verildi|ateşkes (?:ilan edildi|sağlandı|anlaşması imzalandı|yürürlüğe girdi|başladı)|"
                      r"olağanüstü hal ilan|savaş ilan|bina(?:da)? (?:kısmen )?çök(?:tü|me)")
_SPORT_RE = re.compile(r"görevden alındı|istifa etti|istifasını|kap bildirimi|kap'a bildir|resmen açıkla|resmi açıklama|imzayı attı|"
                       r"şampiyon oldu|şampiyonluğunu ilan")
_ROUTINE_RE = re.compile(r"antrenman|idman|hazırlık|kamp|muhtemel 11|hangi kanalda|saat kaçta|hakem")
_STOP = {"son", "dakika", "haberi", "haber", "oldu", "için", "yeni", "resmi", "açıklama", "açıkladı", "geldi", "sonra", "ile", "bir"}

BIG4 = ("galatasaray", "fenerbahce", "besiktas", "trabzonspor")  # fold() ile karşılaştırılır (ESPN "Fenerbahce" yazıyor)
ESPN_LEAGUES = ("tur.1", "uefa.champions", "uefa.europa", "uefa.europa.conf")
MACKOLIK_CUPS = ("Türkiye Kupası", "Süper Kupa")
ESPN_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard"
MACKOLIK_URL = "https://www.mackolik.com/perform/p0/ajax/components/competition/livescores/json"
MATCH_MAX_AGE_H = 5          # başlama saatinden bu yana; daha eskisi ertesi gün turlarının işi


def low(s: str) -> str:
    return (s or "").replace("İ", "i").replace("I", "ı").replace("’", "'").lower()


def fold(s: str) -> str:
    return low(s).translate(str.maketrans("çğıöşü", "cgiosu"))


def fix_clock(stamps: list[float], now_ts: float) -> list[float]:
    """Akış saati TSİ'yi UTC diye yazıyorsa (CNN Türk) taze haber ~3 saat "gelecekte" görünür: ana bot onu yok sayıyor,
    çapraz doğrulamada kaynak eksik kalıyordu (23.12.2026, Richarlison). 30 dakikadan çok ileri damga 3 saat geri alınır;
    akışta en az iki böyle haber varsa saat bütün akışta yanlıştır, hepsi geri alınır."""
    ahead = [bool(t) and 30 * 60 < t - now_ts <= FUTURE_MINUTES * 60 for t in stamps]
    whole = sum(ahead) >= 2
    return [t - CLOCK_SHIFT_SEC if t and (whole or a) else t for t, a in zip(stamps, ahead)]


def _stems(title: str) -> set:
    return {w[:5] for w in re.findall(r"\w{3,}", low(title)) if w not in _STOP}


# ---------------------------------------------------------------- haber
def quake_reason(title: str, summary: str) -> str:
    import category_desks
    return category_desks.major_earthquake_reason(f"{title} {summary}", title=title)


def find_big_news(items: list[dict], now_ts: float, kind: str, skip=None) -> dict | None:
    """Kesin dilli büyük haber: en az 2 farklı kaynak (biri 1. kademe) aynı olayı yazıyorsa. Büyük depremde 1. kademe tek
    kaynak yeter (ana botun Afet Masası da öyle). items: {source, tier, title, summary, pub_ts}.
    skip(başlıklar): zaten paylaşılmış olay atlanır, arkasındaki başka büyük haber gölgede kalmaz."""
    skip = skip or (lambda titles: False)
    rx = _NEWS_RE if kind == "haber" else _SPORT_RE
    fresh = []
    for it in items:
        age = (now_ts - it["pub_ts"]) / 60 if it.get("pub_ts") else None
        if age is None or not -FUTURE_MINUTES <= age <= FRESH_MINUTES or it.get("lang", "tr") != "tr":
            continue
        t = low(it["title"])
        if _SOFT_RE.search(t):
            continue
        if kind == "haber" and it.get("tier") == 1 and quake_reason(it["title"], it.get("summary", "")) and not skip([it["title"]]):
            return {"titles": [it["title"]], "sources": [it["source"]]}
        if rx.search(t) and not (kind == "spor" and _ROUTINE_RE.search(t)):
            fresh.append(it)
    for it in fresh:
        same = [o for o in fresh if len(_stems(it["title"]) & _stems(o["title"])) >= 3]
        if len({o["source"] for o in same}) >= 2 and any(o.get("tier") == 1 for o in same) and not skip([o["title"] for o in same][:3]):
            return {"titles": [o["title"] for o in same][:3], "sources": sorted({o["source"] for o in same})}
    return None


def pick_found(candidates: list[dict], max_age_min: float) -> dict | None:
    """Ana botta: bu turu başlatan haber (`ACIL_HABER`, tarayıcı doldurur). Tarayıcı en az iki kaynağı zaten gördüğü için
    bot aynı doğrulamayı yeniden aramaz; adaylardan aynı olayı anlatan en üst kademe, en taze haber döner."""
    try:
        found = json.loads(os.environ.get("ACIL_HABER") or "{}")
        titles, sources = [str(t) for t in found["titles"]], {str(s) for s in found["sources"]}
    except (ValueError, KeyError, TypeError):
        return None
    if len(sources) < 2:
        return None
    ok = [c for c in candidates if c.get("tier", 2) in (1, 2) and c.get("lang", "tr") == "tr" and c.get("age_minutes", 999) <= max_age_min
          and not _SOFT_RE.search(low(c["title"])) and any(len(_stems(c["title"]) & _stems(t)) >= 3 for t in titles)]
    if not ok:
        print(f"Tarayıcının bulduğu haber botun adayları arasında yok: {titles[0]}")
        return None
    best = min(ok, key=lambda c: (c.get("tier", 2), c.get("age_minutes", 999)))
    best["corroborations"] = max(best.get("corroborations", 1), len(sources))
    best["trusted_corroborations"] = max(best.get("trusted_corroborations", 0), 1)
    print(f"ACİL HABER (tarayıcı doğruladı: {', '.join(sorted(sources))}): {best['title']}")
    return best


def already_shared(posted: dict, titles: list[str]) -> bool:
    for it in posted.get("today_items", []):
        old = _stems(f"{it.get('title_orig') or it.get('title', '')} {it.get('sum', '')}")
        if any(len(_stems(t) & old) >= max(3, 0.6 * len(_stems(t))) for t in titles):
            return True
    return False


def news_limit(posted: dict, now_tr: datetime) -> str:
    """Ana botun son dakika sınırları (elle tetiklenen turda uygulanmıyor). Boş: paylaşılabilir."""
    if ((posted.get("daily_counts") or {}).get(f"{now_tr:%Y-%m-%d}") or {}).get("breaking", 0) >= MAX_NEWS_DAY:
        return "günlük son dakika sınırı doldu"
    try:
        gap = (now_tr - datetime.fromisoformat(posted["last_breaking_iso"])).total_seconds() / 60
        if gap < NEWS_GAP_MIN:
            return f"son dakika paylaşımı {gap:.0f} dk önce yapıldı"
    except (KeyError, TypeError, ValueError):
        pass
    return ""


def blocked_reason(posted: dict, now_tr: datetime) -> str:
    """Bot şu an zaten paylaşamıyorsa boşuna tur başlatma."""
    ag = posted.get("account_guard") or {}
    if float(ag.get("cooldown_until", 0) or 0) > now_tr.timestamp():
        return "hesap soğumada"
    if (ag.get("access_lost") or {}).get("active"):
        return "Instagram erişimi kesik"
    if (2, 30) <= (now_tr.hour, now_tr.minute) < (7, 0):
        return "gece sessiz saatleri"
    ages = [now_tr.timestamp() - float(e[0]) for e in ag.get("log", [])]
    if sum(a < 3600 for a in ages) >= MAX_TOTAL_PER_HOUR or sum(a < 86400 for a in ages) >= DAILY_SOFT_CAP:
        return "paylaşım yoğunluğu sınırda, hesap koruma"
    return ""


# ---------------------------------------------------------------- biten maç (spor)
def finished_matches(now_tr: datetime, get=requests.get) -> list[dict]:
    """Dört büyüklerin son MATCH_MAX_AGE_H saatte başlayıp biten maçları: {league, home, away, day}."""
    out, now_ts = [], now_tr.timestamp()
    days = sorted({now_tr.date(), (now_tr - timedelta(hours=MATCH_MAX_AGE_H)).date()})

    def add(league, home, away, ts):
        if any(c in fold(f"{home} {away}") for c in BIG4) and 0 < now_ts - ts < MATCH_MAX_AGE_H * 3600:
            out.append({"league": league, "home": home, "away": away, "day": f"{datetime.fromtimestamp(ts, TR_TZ):%Y-%m-%d}"})

    for lg in ESPN_LEAGUES:
        for d in days:
            try:
                events = get(ESPN_URL.format(lg), params={"dates": f"{d:%Y%m%d}"}, timeout=8).json().get("events", [])
                for ev in events:
                    comp = ev["competitions"][0]
                    if comp["status"]["type"].get("state") != "post" or not comp["status"]["type"].get("completed"):
                        continue
                    side = {c["homeAway"]: c["team"]["displayName"] for c in comp["competitors"]}
                    add(lg, side["home"], side["away"], datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).timestamp())
            except Exception as exc:  # noqa: BLE001
                print(f"ESPN {lg} okunamadı: {str(exc)[:80]}")
    for d in days:
        try:
            data = get(MACKOLIK_URL, params={"sports[]": "Soccer", "matchDate": f"{d:%Y-%m-%d}"}, timeout=10,
                       headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
                                "Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}).json().get("data") or {}
            cups = {c.get("id"): c.get("name", "") for c in (data.get("competitions") or {}).values()
                    if any(n in str(c.get("name", "")) for n in MACKOLIK_CUPS) and (c.get("country") or {}).get("name") == "Türkiye"}
            for m in (data.get("matches") or {}).values():
                if m.get("competitionId") in cups and m.get("state") == "post" and m.get("mstUtc"):
                    add(cups[m["competitionId"]], m["homeTeam"]["name"], m["awayTeam"]["name"], int(m["mstUtc"]) / 1000)
        except Exception as exc:  # noqa: BLE001
            print(f"Maçkolik {d} okunamadı: {str(exc)[:80]}")
    return out


def match_shared(posted: dict, m: dict) -> bool:
    """posted_scores anahtarı 'gün|lig|ev|deplasman'. Takım yazımı değişebildiği için o gün aynı büyük kulübün kaydı aranır."""
    clubs = [c for c in BIG4 if c in fold(f"{m['home']} {m['away']}")]
    return any(k.startswith(m["day"]) and any(c in fold(k) for c in clubs) for k in posted.get("posted_scores", []))


# ---------------------------------------------------------------- GitHub
def _gh(method: str, url: str, token: str, **kw):
    return requests.request(method, url, headers={"Authorization": f"Bearer {token}",
                                                  "Accept": "application/vnd.github+json"}, timeout=20, **kw)


def recent_breaking_runs(repo: str, workflow: str, token: str, now_ts: float) -> list[float]:
    r = _gh("GET", f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/runs?event=workflow_dispatch&per_page=60", token)
    r.raise_for_status()
    ts = [datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")).timestamp()
          for x in r.json().get("workflow_runs", []) if x.get("display_title") == TITLE_BREAKING]
    return [t for t in ts if now_ts - t < 6 * 3600]


def start_bot(kind: str, reason: str, gap_min: int, dry: bool, now_ts: float, found: dict | None = None) -> bool:
    if dry:
        print(f"DENEME: acil tur başlatılacaktı ({reason})")
        return True
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    recent = recent_breaking_runs(repo, WORKFLOW[kind], token, now_ts)
    if any(now_ts - t < gap_min * 60 for t in recent) or len(recent) >= MAX_DISPATCH_6H:
        print(f"Acil tur yakın zamanda başlatıldı (6 saatte {len(recent)}); yeniden başlatılmıyor.")
        return False
    tries = sum(now_ts - t < 75 * 60 for t in recent)
    if found and tries >= MAX_NEWS_TRIES:
        print(f"Bu haber için {tries} acil tur denendi, paylaşılamadı; yeniden başlatılmıyor.")
        return False
    inputs = {"mode": "breaking"}
    if found:
        inputs["acil_haber"] = json.dumps(found, ensure_ascii=False)
    r = _gh("POST", f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW[kind]}/dispatches", token,
            json={"ref": os.environ.get("DISPATCH_REF", "main"), "inputs": inputs})
    if r.status_code not in (200, 204):
        raise RuntimeError(f"workflow_dispatch başarısız: {r.status_code} {r.text[:200]}")
    if found and tries:
        reason += f" • {tries + 1}. deneme"
    print(f"Acil tur başlatıldı: {reason}")
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=15,
                          json={"chat_id": chat, "text": f"Acil paylaşım başlatıldı: {reason}"})
        except Exception as exc:  # noqa: BLE001
            print(f"Telegram bildirimi gönderilemedi: {type(exc).__name__}")
    return True


def scan_news(kind: str, items: list[dict], posted: dict, dry: bool) -> bool:
    now_ts, now_tr = time.time(), datetime.now(TR_TZ)
    hit = find_big_news(items, now_ts, kind, skip=lambda titles: already_shared(posted, titles))
    if not hit:
        print("Acil büyük haber yok.")
        return False
    print(f"BULUNDU: {hit['sources']}: {hit['titles']}")
    why = blocked_reason(posted, now_tr) or news_limit(posted, now_tr)
    if why:
        print(f"Tur başlatılmadı: {why}.")
        return False
    return start_bot(kind, f"{hit['titles'][0]} ({', '.join(hit['sources'][:4])})", NEWS_RETRY_MIN, dry, now_ts, hit)


# ---------------------------------------------------------------- spor taraması
def read_const(path: Path, name: str):
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(name)


def fetch_items(sources: list[dict], limit: int = 15) -> list[dict]:
    import calendar
    import html
    import socket
    from concurrent.futures import ThreadPoolExecutor

    import feedparser
    socket.setdefaulttimeout(12)  # feedparser'ın kendi zaman aşımı yok

    def one(src):
        try:
            try:
                body = requests.get(src["url"], timeout=10, headers={"User-Agent": "Mozilla/5.0"}).content
            except requests.ConnectionError:  # AA bu istemci adıyla bağlantıyı kesiyor; feedparser kendi adıyla okur (bot gibi)
                body = src["url"]
            feed = feedparser.parse(body)
            if not feed.entries and feed.get("bozo"):
                raise feed.bozo_exception
        except Exception as exc:  # noqa: BLE001
            print(f"RSS hatası ({src['source']}): {type(exc).__name__}")
            return []
        out = []
        stamps = [e.get("published_parsed") or e.get("updated_parsed") for e in feed.entries]
        stamps = fix_clock([float(calendar.timegm(p)) if p else 0.0 for p in stamps], time.time())
        for e, ts in zip(feed.entries[:limit], stamps):
            clean = lambda s: html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()  # noqa: E731
            out.append({"source": src["source"], "tier": src.get("tier", 2), "lang": src.get("lang", "tr"), "title": clean(e.get("title")),
                        "summary": clean(e.get("summary"))[:600], "pub_ts": ts})
        return out

    with ThreadPoolExecutor(8) as ex:
        return [i for lst in ex.map(one, sources) for i in lst if i["title"]]


def main_spor(dry: bool) -> int:
    posted = json.loads((ROOT / "posted.json").read_text(encoding="utf-8"))
    now_tr = datetime.now(TR_TZ)
    todo = [m for m in finished_matches(now_tr) if not match_shared(posted, m)]
    if todo:
        m = todo[0]
        why = blocked_reason(posted, now_tr)
        print(f"BİTTİ, paylaşılmadı: {m}" + (f" • tur başlatılmadı: {why}" if why else ""))
        if not why and start_bot("spor", f"{m['home']} - {m['away']} maçı bitti", MATCH_GAP_MIN, dry, time.time()):
            return 0
    else:
        print("Dört büyüklerin yeni biten maçı yok.")
    scan_news("spor", fetch_items(read_const(ROOT / "bot.py", "RSS_SOURCES")), posted, dry)
    return 0


if __name__ == "__main__":
    sys.exit(main_spor(dry="--dry" in sys.argv or os.environ.get("DRY_RUN") == "1"))
