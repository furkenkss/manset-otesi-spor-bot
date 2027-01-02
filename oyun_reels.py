"""Spor Instagram sayfasında oyun Reels'i: derbi top simülasyonu ve kariyerden futbolcu tahmini.

Üretim `shorts_oyun.py`'dedir (YouTube Shorts ile ortak); burada yalnız ne zaman ve hangisinin çıkacağı var.
Mevcut bir akşam Reels turunun yerine geçer, günlük sayı artmaz. Sürekli tekrar olmasın (kullanıcı isteği 22.12.2026):
en az GAP_DAYS günde bir video; aynı futbolcu bir kez, aynı derbi 40 günde bir (shorts_oyun kilidi).
Derbi simülasyonu yalnız o derbi DERBY_DAYS gün içinde oynanacaksa çıkar, diğer akşamlar kariyerden tahmin (kullanıcı
onayı 22.12.2026: derbi yokken çıkan video "bugün derbi mi var" dedirtti). Aynı kural TikTok ve YouTube Shorts'ta da
geçerli (furkan 22.12.2026: TikTok'a derbi yokken derbi videosu geldi): `shorts_oyun.pick_game` derbiyi
`game_derbies` ile buradan sorar. O iş akışlarında bot.py yüklü değil, bu yüzden hafif ESPN/Maçkolik okuyucuları burada.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import requests

import shorts_oyun

STATE_KEY = "oyun_reels"
GAP_DAYS = 2
HOURS = (19, 20, 21)
DERBY_DAYS = 6
TR_CLUBS = ("Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor")
# shorts_oyun.PAIRS kulüplerinin ligleri ve karşılaşabilecekleri kupalar (ESPN)
DERBY_LEAGUES = ("tur.1", "esp.1", "ita.1", "eng.1", "ger.1", "fra.1", "arg.1", "sco.1", "ned.1", "por.1",
                 "esp.copa_del_rey", "esp.super_cup", "ita.coppa_italia", "ita.super_cup", "eng.fa", "eng.league_cup",
                 "ger.dfb_pokal", "fra.coupe_de_france", "uefa.champions", "uefa.europa")
OUTRO = "Maç sonuçları, transferler ve futbol oyunları burada"

# 1 haftalık deneme (kullanıcı onayı 24.12.2026): bu TSİ tarihleri arasında HER akşam bir oyun videosu, türler dönüşümlü.
# Tarih dışında aşağıdaki deneme kuralları hiç işlemez, eski kurallar (due, quiz_reels.due) kendiliğinden döner.
TRIAL_FIRST, TRIAL_LAST = date(2026, 12, 24), date(2026, 12, 31)
RACE_FIRST, RACE_WEEKDAY = date(2027, 1, 4), 0  # haftalık zirve yarışı: her pazartesi
TRIAL_KINDS = ("career", "logoquiz", "quiz", "race")  # hiç çıkmamış türler arasında bu sıra


def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    today = now_tr.strftime("%Y-%m-%d")
    if now_tr.hour not in HOURS or st.get("tried") == today:
        return False
    try:
        return (now_tr.date() - datetime.strptime(st["last"], "%Y-%m-%d").date()).days >= GAP_DAYS
    except (KeyError, TypeError, ValueError):
        return True


# ---------------------------------------------------------------- deneme haftası
def trial_active(now_tr: datetime) -> bool:
    return TRIAL_FIRST <= now_tr.date() <= TRIAL_LAST


def _last_days(data: dict) -> dict:
    """Tür -> Instagram'da en son çıktığı gün (YYYY-MM-DD)."""
    st = data.get(STATE_KEY) or {}
    days = dict(st.get("kinds") or {})
    seen = [(st.get("last"), str((st.get("history") or [""])[-1]).split(":")[0]),  # deneme öncesi kayıtlar
            ((data.get("quiz_reels") or {}).get("last"), "quiz")]
    for day, kind in seen:
        if day and kind:
            days[kind] = max(day, days.get(kind, ""))
    return days


def trial_due(data: dict, now_tr: datetime) -> bool:
    """Deneme haftasının akşamı ve bugün henüz oyun videosu çıkmadı, yayını da denenmedi."""
    today = now_tr.strftime("%Y-%m-%d")
    if not trial_active(now_tr) or now_tr.hour not in HOURS or (data.get(STATE_KEY) or {}).get("tried") == today:
        return False
    return today not in _last_days(data).values()


def race_due(data: dict, now_tr: datetime) -> bool:
    """Haftalık zirve yarışı (furkan onayı 2.01.2027): pazartesi akşamı, hafta sonu maçları bittikten sonra. TikTok'ta 2395
    izlenmeyle en iyi videoydu. Başka oyun videosu çıkan ya da denenen akşam çıkmaz."""
    today = now_tr.strftime("%Y-%m-%d")
    return (now_tr.date() >= RACE_FIRST and now_tr.weekday() == RACE_WEEKDAY and now_tr.hour in HOURS
            and (data.get(STATE_KEY) or {}).get("tried") != today and today not in _last_days(data).values())


def trial_order(data: dict, now_tr: datetime) -> list:
    """Bu akşam denenecek türler: önce derbi simülasyonu (yalnız derbi haftasında içerik verir), sonra en uzun
    süredir çıkmayan. Dün çıkan tür yok; pazar quiz yok (haftalık test günü)."""
    days = _last_days(data)
    yesterday = (now_tr - timedelta(days=1)).strftime("%Y-%m-%d")
    order = ["sim"] + sorted(TRIAL_KINDS, key=lambda k: days.get(k, ""))
    return [k for k in order if days.get(k) != yesterday and not (k == "quiz" and now_tr.weekday() == 6)]


def logos_ok(item: dict) -> bool:
    """Takım logoları zorunlu: videoda görünecek armalardan biri inmiyorsa o tür bu akşam atlanır.
    Logo bilmecesi armasız zaten üretilmez; quiz'in logo kuralı quiz_reels'tedir."""
    if item["type"] == "career":
        clubs = [(club, None) for _, club, _ in item["stops"]]
    elif item["type"] == "sim":
        clubs = [(item["home"], None), (item["away"], None)]
    elif item["type"] == "race":
        clubs = [(name, t.get("id")) for name, t in item["teams"].items()]
    else:
        return True
    return all(shorts_oyun.crest(name, 98, team_id=tid) is not None for name, tid in clubs)


def mark_kind(data: dict, now_tr: datetime, kind: str) -> None:
    """Yalnız yayın başarılıysa."""
    data.setdefault(STATE_KEY, {}).setdefault("kinds", {})[kind] = now_tr.strftime("%Y-%m-%d")


def upcoming_derbies(now_tr: datetime, fetch_espn, fetch_mackolik=None) -> list:
    """Önümüzdeki DERBY_DAYS gün içinde gerçekten oynanacak PAIRS eşleşmeleri; önce yerli, sonra yakın olan.
    Program okunamazsa boş liste: derbi videosu çıkmaz, kariyerden tahmin çıkar."""
    ids = {frozenset((str(shorts_oyun.ESPN_IDS[a]), str(shorts_oyun.ESPN_IDS[b]))): (a, b) for a, b in shorts_oyun.PAIRS}
    names = {frozenset(p): p for p in shorts_oyun.PAIRS}
    start, end = now_tr.timestamp(), (now_tr + timedelta(days=DERBY_DAYS)).timestamp()
    # ESPN tarih aralığını (20261222-20261228) 400 ile reddediyor, ay (202612) çalışıyor (22.12.2026'da denendi)
    months = sorted({f"{now_tr:%Y%m}", f"{now_tr + timedelta(days=DERBY_DAYS):%Y%m}"})
    found = {}
    for lg in DERBY_LEAGUES:
        for ev in [e for m in months for e in fetch_espn("soccer", lg, m)]:
            pair = ids.get(frozenset((ev["home_id"], ev["away_id"])))
            ts = float(ev.get("start_ts") or 0)
            if pair and ev["state"] == "pre" and start < ts <= end and "postpon" not in str(ev.get("status_detail", "")).lower():
                found[pair] = min(ts, found.get(pair, ts))
    for i in range(DERBY_DAYS + 1 if fetch_mackolik else 0):  # Türkiye Kupası ve Süper Kupa ESPN'de yok
        day = (now_tr + timedelta(days=i)).strftime("%Y-%m-%d")
        for ev in fetch_mackolik(day) or []:
            pair = names.get(frozenset((ev["home"], ev["away"])))
            if pair and ev["state"] == "pre" and not ev.get("substate"):
                ts = datetime.strptime(f"{ev['tr_date']} {ev['tr_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=now_tr.tzinfo).timestamp()
                if start < ts <= end:
                    found[pair] = min(ts, found.get(pair, ts))
    # Aynı hafta birden çok derbi varsa yerli derbi sıranın sonuna kalıp kaçmasın
    return sorted(found, key=lambda p: (p[0] not in TR_CLUBS, found[p]))


ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/{}/{}/scoreboard"
MACKOLIK_URL = "https://www.mackolik.com/perform/p0/ajax/components/competition/livescores/json"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
_GAME_CACHE: dict = {}


def espn_reader(get=requests.get):
    """bot.fetch_espn_scoreboard'un upcoming_derbies'e yeten hafif hâli (yalnız requests). Hata: boş liste."""
    def fetch(sport, league, month):
        try:
            r = get(ESPN_SCOREBOARD.format(sport, league), params={"dates": month}, timeout=8)
            events = r.json().get("events", []) if r.status_code == 200 else []
        except Exception as exc:
            print(f"Derbi programı (ESPN {league}) okunamadı: {str(exc)[:80]}")
            return []
        out = []
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            cs = comp.get("competitors") or []
            if len(cs) < 2:
                continue
            home = next((c for c in cs if c.get("homeAway") == "home"), cs[0])
            away = next((c for c in cs if c.get("homeAway") == "away"), cs[1])
            st = (comp.get("status") or {}).get("type") or {}
            try:
                ts = datetime.fromisoformat(str(ev.get("date", "")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                ts = 0.0
            out.append({"home_id": str((home.get("team") or {}).get("id", "")),
                        "away_id": str((away.get("team") or {}).get("id", "")),
                        "state": st.get("state", "pre"), "status_detail": st.get("shortDetail") or st.get("detail", ""),
                        "start_ts": ts})
        return out
    return fetch


def mackolik_reader(tz, get=requests.get):
    """bot.fetch_mackolik_fixtures'ın hafif hâli: yalnız takım adları, durum ve TSİ tarih/saat. Hata: None."""
    def fetch(day):
        try:
            r = get(MACKOLIK_URL, params={"sports[]": "Soccer", "matchDate": day}, timeout=10,
                    headers={"User-Agent": _UA, "Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
            payload = r.json() if r.status_code == 200 else None
            if not payload or payload.get("status") != "success":
                return None
            out = []
            for m in ((payload.get("data") or {}).get("matches") or {}).values():
                if not m.get("mstUtc"):
                    continue
                dt = datetime.fromtimestamp(int(m["mstUtc"]) / 1000, tz=timezone.utc).astimezone(tz)
                out.append({"home": str((m.get("homeTeam") or {}).get("name", "")).strip(),
                            "away": str((m.get("awayTeam") or {}).get("name", "")).strip(),
                            "state": str(m.get("state", "")), "substate": str(m.get("substate") or ""),
                            "tr_date": dt.strftime("%Y-%m-%d"), "tr_time": dt.strftime("%H:%M")})
            return out
        except Exception as exc:
            print(f"Derbi programı (Maçkolik {day}) okunamadı: {str(exc)[:80]}")
            return None
    return fetch


def game_derbies(now_tr: datetime, get=requests.get) -> list:
    """TikTok/Shorts oyun videoları için upcoming_derbies (saat başına bir kez okunur). Okunamazsa boş: derbi videosu yok."""
    key = now_tr.strftime("%Y-%m-%d %H")
    if key not in _GAME_CACHE:
        try:
            _GAME_CACHE[key] = upcoming_derbies(now_tr, espn_reader(get), mackolik_reader(now_tr.tzinfo, get))
        except Exception as exc:
            print(f"Derbi programı okunamadı, derbi simülasyonu yok: {str(exc)[:80]}")
            _GAME_CACHE[key] = []
        print(f"Bu hafta oynanacak derbiler: {_GAME_CACHE[key] or 'yok'}")
    return _GAME_CACHE[key]


def pick(data: dict, now_tr: datetime, derbies=()) -> dict | None:
    """Bu hafta oynanacak derbi varsa (önce yerli, sonra yakın olan) onun simülasyonu, yoksa kariyerden tahmin; içerik kalmadıysa None."""
    hist = (data.get(STATE_KEY) or {}).get("history") or []
    for pair in derbies:
        item = shorts_oyun.pick_sim(hist, now_tr, pairs=[pair])
        if item:
            item["description"] = f"{pair[0]} - {pair[1]} maçına az kaldı.\n" + item["description"]
            return item
    return shorts_oyun.pick_career(hist)


def note_try(data: dict, now_tr: datetime) -> None:
    data.setdefault(STATE_KEY, {})["tried"] = now_tr.strftime("%Y-%m-%d")


def mark_done(data: dict, now_tr: datetime, item: dict) -> None:
    """Yalnız yayın başarılıysa."""
    st = data.setdefault(STATE_KEY, {})
    st["last"] = now_tr.strftime("%Y-%m-%d")
    st["history"] = ((st.get("history") or []) + [item["key"]])[-200:]


def caption(item: dict) -> str:
    """Yorum/etiket çağrısı yok (Instagram etkileşim yemi saydığı içeriği önermiyor). Takip satırını bot ekler."""
    return f"{item['title']}\n\n{item['description']}\n\n@mansetotesispor\n{' '.join(item['hashtags'])} #ManşetÖtesiSpor"
