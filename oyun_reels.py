"""Spor Instagram sayfasında oyun Reels'i: derbi top simülasyonu ve kariyerden futbolcu tahmini.

Üretim `shorts_oyun.py`'dedir (YouTube Shorts ile ortak); burada yalnız ne zaman ve hangisinin çıkacağı var.
Mevcut bir akşam Reels turunun yerine geçer, günlük sayı artmaz. Sürekli tekrar olmasın (kullanıcı isteği 22.12.2026):
en az GAP_DAYS günde bir video; aynı futbolcu bir kez, aynı derbi 40 günde bir (shorts_oyun kilidi).
Derbi simülasyonu yalnız o derbi DERBY_DAYS gün içinde oynanacaksa çıkar, diğer akşamlar kariyerden tahmin (kullanıcı
onayı 22.12.2026: derbi yokken çıkan video "bugün derbi mi var" dedirtti). Kural yalnız Instagram içindir.
"""
from __future__ import annotations

from datetime import datetime, timedelta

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


def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    today = now_tr.strftime("%Y-%m-%d")
    if now_tr.hour not in HOURS or st.get("tried") == today:
        return False
    try:
        return (now_tr.date() - datetime.strptime(st["last"], "%Y-%m-%d").date()).days >= GAP_DAYS
    except (KeyError, TypeError, ValueError):
        return True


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
