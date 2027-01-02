"""Zamanlı Shorts turlarının tür planı ve sıralama videosu.

Plan (SLOT_PLAN) kalıcıdır ve gün gün dönüşür. Maç sonu videosu (youtube_mac_sonu) maç oldukça ayrıca gider.

Sıralama videosu: puan durumu, gol krallığı (haftalik_siralama) ya da en değerli takımlar (deger_siralamasi) kule
animasyonu. Haftalık Instagram serisinden bağımsız: yeni hafta şartı yok, aynı tablo YouTube'a iki kez çıkmaz.
"""
from __future__ import annotations

from datetime import date, datetime

import requests

import deger_siralamasi as kule
import haftalik_siralama as hs
import takim_logo

TRIAL_FIRST, TRIAL_LAST = date(2026, 12, 25), date(2026, 12, 31)
# (tablo türü, lig): hiç çıkmayan önce bu sırayla, sonra en uzun süredir çıkmayan
BOARDS = (("puan", "tur.1"), ("gol", "tur.1"), ("deger", "dunya"), ("puan", "eng.1"), ("gol", "esp.1"), ("puan", "ita.1"),
          ("gol", "eng.1"), ("puan", "esp.1"), ("gol", "ger.1"), ("puan", "ger.1"), ("gol", "ita.1"))
# Kalıcı karışım (furkan 29.12.2026: "sürekli benzeri içerik"): zamanlı turun UTC slotu → gün gün dönüşen türler
# (13:07, 15:23, 17:37, 19:23, 21:07 TSİ). Aynı gün iki tur aynı türü istemez; "oyun_turu" en uzun süredir çıkmayan oyundur.
# 2.01.2027 ölçümü (65 video): kural anlatımı 203 ve 19 izlendi, çıktı; yerine "zirve" (büyük kulüp haberi > lig zirve yarışı > sıralama)
SLOT_PLAN = {"1007": ("zirve", "siralama"), "1223": ("memory", "quiz"), "1437": ("blind", "oyun_turu"),
             "1623": ("kariyer",), "1807": ("yildiz",)}


def trial_active(now_tr: datetime) -> bool:
    """25-31.12.2026: maket gol videosu da YouTube'a gider."""
    return TRIAL_FIRST <= now_tr.date() <= TRIAL_LAST


def slot_mode(mode: str, slot_key: str) -> str:
    """Zamanlı turda (slot_key 'slot:GÜN:HHMM') planın türü; elle çalıştırmada verilen tür aynen kalır."""
    parts = (slot_key or "").split(":")
    if len(parts) != 3:
        return mode
    try:
        day = date.fromisoformat(parts[1])  # gece yarısını aşan gecikmede de slotun kendi günü sayılır
    except ValueError:
        return mode
    plan = SLOT_PLAN.get(parts[2])
    return plan[day.toordinal() % len(plan)] if plan else mode


def _order(history) -> list:
    last = {}
    for i, key in enumerate(history or ()):
        p = str(key).split(":")
        if p[0] == "ranking" and len(p) == 5:
            last[(p[2], p[3])] = i
    return sorted(BOARDS, key=lambda b: last.get(b, -1))


def _item(board: str, league: str, label: str, total, when: str, rows: list, names: list, now_tr: datetime,
          title: str, description: str, cta: str, hashtags: list) -> dict:
    return {"type": "ranking", "board": board, "label": label, "when": when, "rows": rows, "teams": names,
            "key": f"ranking:{now_tr:%Y-%m-%d}:{board}:{league}:{total}", "title": title, "description": description,
            "cta": cta, "hashtags": hashtags}


def _value_item(history, now_tr: datetime) -> dict | None:
    d = kule.load()
    if any(str(k).split(":")[2:] == ["deger", "dunya", d["key"]] for k in history or ()):
        return None
    names = [t["ad"] for t in d["takimlar"]]
    if any(takim_logo.get(n) is None for n in names):
        return None
    head = kule.caption(d).split("\n\n#")[0]
    return _item("deger", "dunya", "Dünya", d["key"], "", d["takimlar"], names, now_tr,
                 "Dünyanın en değerli 20 takımı: Zirvede kim var?", head, "Takımın listede mi?",
                 ["#Futbol", "#TransferHaberleri", "#PremierLig", "#LaLiga"])


def _league_item(board: str, league: str, history, now_tr: datetime, posted: dict, get) -> dict | None:
    label = dict(hs.LEAGUES)[league]
    table = hs.fetch_table(league, get)
    total = sum(r["mac"] for r in table)
    if min(r["mac"] for r in table) < hs.MIN_ROUNDS:
        return None
    if any(str(k).split(":")[2:] == [board, league, str(total)] for k in history or ()):
        return None  # son videodan beri maç oynanmadı
    when = hs.round_label(table, now_tr)
    rows = table if board == "puan" else hs.fetch_scorers(league, table, get, (posted.get(hs.STATE_KEY) or {}).get("kulup"))
    names = [r["ad"] if board == "puan" else r["takim"] for r in rows]
    if any(takim_logo.get(n) is None for n in names):
        return None
    name = "Puan Durumu" if board == "puan" else "Gol Krallığı"
    head = hs.caption(board, label, rows, when).split("\n\n@")[0]
    return _item(board, league, label, total, when, rows, names, now_tr,
                 f"{label} {name.lower()}: {'zirvede kim var?' if board == 'puan' else 'en golcü kim?'}", head,
                 "Sezonu kim zirvede bitirir?" if board == "puan" else "Gol kralı kim olur?",
                 ["#" + label.replace(" ", ""), "#PuanDurumu" if board == "puan" else "#GolKrallığı", "#Futbol"])


def pick(history, now_tr: datetime, posted: dict | None = None, get=requests.get) -> dict | None:
    for board, league in _order(history):
        try:
            item = (_value_item(history, now_tr) if board == "deger"
                    else _league_item(board, league, history, now_tr, posted or {}, get))
        except Exception as exc:
            print(f"Sıralama videosu ({board} {league}) atlandı: {type(exc).__name__} {str(exc)[:100]}")
            item = None
        if item:
            return item
    return None


def facts(item: dict) -> list:
    """Denetçiye verilecek kısa tablo: videodaki her satır tek dize."""
    if item["board"] == "deger":
        return [f"{i}. {r['ad']} ({r['lig']}) {r['deger']} milyon €" for i, r in enumerate(item["rows"], 1)]
    if item["board"] == "puan":
        return [f"{r['sira']}. {r['ad']} {r['puan']} puan, {r['mac']} maç, averaj {r['av']}, attığı gol {r['attigi']}" for r in item["rows"]]
    return [f"{r['sira']}. {r['ad']} ({r['takim']}) {r['gol']} gol, {r['mac']} maç" for r in item["rows"]]


def render(item: dict, out_path) -> str:
    logos = [takim_logo.get(n) for n in item["teams"]]
    if item["board"] == "deger":
        kule.build(kule.load(), out_path)
        return str(out_path)
    rows = [{**r, "renk": tuple(tuple(c) for c in r["renk"])} for r in item["rows"]]
    spec = (hs.table_spec if item["board"] == "puan" else hs.scorer_spec)(item["label"], rows, item["when"])
    kule.render(spec, logos, out_path)
    return str(out_path)
