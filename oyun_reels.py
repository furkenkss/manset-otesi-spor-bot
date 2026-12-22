"""Spor Instagram sayfasında oyun Reels'i: derbi top simülasyonu ve kariyerden futbolcu tahmini.

Üretim `shorts_oyun.py`'dedir (YouTube Shorts ile ortak); burada yalnız ne zaman ve hangisinin çıkacağı var.
Mevcut bir akşam Reels turunun yerine geçer, günlük sayı artmaz. Sürekli tekrar olmasın (kullanıcı isteği 22.12.2026):
en az GAP_DAYS günde bir video, iki tür dönüşümlü; aynı futbolcu bir kez, aynı derbi 40 günde bir (shorts_oyun kilidi).
"""
from __future__ import annotations

from datetime import datetime

import shorts_oyun

STATE_KEY = "oyun_reels"
GAP_DAYS = 2
HOURS = (19, 20, 21)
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


def pick(data: dict, now_tr: datetime) -> dict | None:
    """En uzun süredir çıkmayan tür önce (ilk video simülasyon); o türde yeni içerik kalmadıysa diğeri; o da yoksa None."""
    hist = (data.get(STATE_KEY) or {}).get("history") or []
    last = next((k.split(":")[0] for k in reversed(hist)), "career")
    order = ("career", "sim") if last == "sim" else ("sim", "career")
    for kind in order:
        item = shorts_oyun.pick_career(hist) if kind == "career" else shorts_oyun.pick_sim(hist, now_tr)
        if item:
            return item
    return None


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
