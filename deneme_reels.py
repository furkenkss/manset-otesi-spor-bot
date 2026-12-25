# -*- coding: utf-8 -*-
"""Deneme (trial) Reels'i: bir haftalık deneme (kullanıcı onayı 24.12.2026; iki repoda aynı dosya).

Instagram deneme Reels'ini önce takipçi olmayanlara gösterir; iyi izlenirse (SS_PERFORMANCE) profile ve takipçilere de
açar. Günde en çok 2 sıradan haber Reels'i (biri 11:00, biri 17:00 TSİ sonrası) böyle çıkar; son dakika ve maç sonucu
asla. Hesap desteklemiyorsa (Meta reddederse) aynı video normal Reels olarak paylaşılır: yayın sayısı değişmez.
KAPALI (25.12.2026): Instagram deneme Reels'i için takipçi şartı arıyor (code 10 / 2207081), iki hesap da karşılamıyor;
her deneme turu paylaşımsız bitti. Takipçi artınca repoda TRIAL_REELS=1 ile ve tarihleri güncelleyerek açılır.
Kayıt: posted.json > deneme_reels = {"ids": {gün: [medya kimliği]}, "refused_at": zaman, "refused": sebep}.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone

FIRST, LAST = date(2026, 12, 25), date(2026, 12, 31)
SLOT_HOURS = (11, 17)       # günün n. deneme Reels'i en erken bu saatte
REFUSED_WAIT_H = 24
TSI = timezone(timedelta(hours=3))


def params(data: dict, now: datetime | None = None) -> dict:
    """Bu Reels deneme olarak çıkacaksa konteynere eklenecek alanlar, yoksa {}."""
    now = (now or datetime.now(TSI)).astimezone(TSI)
    if os.environ.get("TRIAL_REELS", "0").strip() != "1" or not FIRST <= now.date() <= LAST:
        return {}
    st = data.get("deneme_reels") or {}
    if now.timestamp() - float(st.get("refused_at", 0) or 0) < REFUSED_WAIT_H * 3600:
        return {}
    done = len((st.get("ids") or {}).get(now.date().isoformat(), []))
    if done >= len(SLOT_HOURS) or now.hour < SLOT_HOURS[done]:
        return {}
    return {"trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"})}


def record(data: dict, media_id: str, now: datetime | None = None) -> None:
    day = (now or datetime.now(TSI)).astimezone(TSI).date().isoformat()
    ids = data.setdefault("deneme_reels", {}).setdefault("ids", {})
    ids.setdefault(day, []).append(str(media_id))


def note_refused(data: dict, why: str) -> None:
    st = data.setdefault("deneme_reels", {})
    st["refused_at"] = round(time.time(), 1)
    st["refused"] = str(why)[:200]


def refused(resp) -> bool:
    """Meta isteği parametre/izin yüzünden mi reddetti (ek alanlar çıkarılıp bir kez daha denenebilir mi)?
    Limit, engel, token, medya indirme ve sunucu hataları buraya girmez: onlar eski yoldan işlenir."""
    if getattr(resp, "status_code", 0) not in (400, 403):
        return False
    body = resp.text or ""
    import account_guard
    if account_guard.classify_error(body) or account_guard.object_missing_error(body):
        return False
    code = re.search(r'"code"\s*:\s*(\d+)', body)
    sub = re.search(r'"error_subcode"\s*:\s*(\d+)', body)
    if not code:
        return False
    n = int(code.group(1))
    if n == 10 or 200 <= n <= 299:  # izin reddi: alt kod ne olursa olsun (deneme Reels'inde 2207081, takipçi şartı)
        return True
    return n == 100 and not (sub and sub.group(1).startswith("2207"))  # 2207xxx + 100: medya sorunu, eski yoldan
