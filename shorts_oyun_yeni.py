"""Geri sayımlı tahmin kalıbından farklı üç video (furkan 29.12.2026: "sürekli benzeri içerik paylaşılıyor").

rules  : 30 saniyede futbol/basketbol kuralı ve taktik anlatımı (content_bank/sport.json, kendi yazdığımız metin)
blind  : kör sıralama, 5 takım tek tek gelir, izleyici yerini sıradakini görmeden seçer (ESPN puan durumu)
memory : hafıza oyunu, gösterilen logolardan hangisi kayboldu

Üçü de kendini yeniler: puan durumu haftadan haftaya değişir, hafıza oyununun eşleşmeleri rastgeledir, anlatım
bankası bitince en eskiden başlar. Sahneler HyperFrames ile çizilir (assets/mac_sonu_hf/); çizilemezse istisna
verilir, çağıran başka içerik seçer. Sözleşme shorts_oyun ile aynı: pick_X(history, now_tr) -> sözlük ya da None.
"""
from __future__ import annotations

import json
import random
import tempfile
from datetime import datetime
from pathlib import Path

import requests

import haftalik_siralama as hs
import hf_sahne
import shorts_oyun as o
import shorts_oyun_ek as ek

BANK = o.ROOT / "content_bank" / "sport.json"
HOOK = 2.0  # kanca kutusu; içerik ilk kareden görünür (2.01.2027, izleyicinin yarısı açılışta kaydırıyor)


def _last_use(history, prefix: str) -> dict:
    """'prefix:GÜN:ad:...' anahtarlarında her ad'ın son sıra numarası."""
    out = {}
    for i, key in enumerate(history or ()):
        p = str(key).split(":")
        if len(p) >= 3 and p[0] == prefix:
            out[p[2]] = i
    return out


# ---------------------------------------------------------------- içerik
def pick_rules(history, now_tr: datetime, path=BANK) -> dict | None:
    bank = json.loads(Path(path).read_text(encoding="utf-8"))["items"]
    used = _last_use(history, "rules")
    rng = random.Random(f"rules:{now_tr:%Y-%m-%d}:{len(history or ())}")
    fresh = [x for x in bank if x["id"] not in used]
    x = rng.choice(fresh) if fresh else min(bank, key=lambda x: used[x["id"]])
    return {"type": "rules", "heading": x["title"], "hook": x["hook"], "sport": x["category"], "series": x["series"],
            "slides": x["slides"], "takeaway": x["takeaway"], "key": f"rules:{now_tr:%Y-%m-%d}:{x['id']}",
            "title": f"{x['hook']} | {x['title']}"[:100], "description": f"{x['title']}: {x['takeaway']}",
            "cta": x["question"], "hashtags": [h.title() if h.islower() else h for h in x["hashtags"]]}


def pick_blind(history, now_tr: datetime, get=requests.get) -> dict | None:
    used = _last_use(history, "blind")
    seen = {str(k).split(":", 2)[2] for k in history or () if str(k).startswith("blind:")}
    rng = random.Random(f"blind:{now_tr:%Y-%m-%d}:{len(history or ())}")
    for league, label in sorted(hs.LEAGUES, key=lambda x: used.get(x[0], -1)):
        try:
            table = hs.fetch_table(league, get)
        except Exception as exc:
            print(f"Kör sıralama ({league}) atlandı: {type(exc).__name__}")
            continue
        if min(r["mac"] for r in table) < hs.MIN_ROUNDS:
            continue
        for _ in range(40):
            five = rng.sample(table[:12], 5)
            if len({r["puan"] for r in five}) < 5:  # eşit puanda "doğru sıra" tartışmalı olur
                continue
            names = [r["ad"] for r in five]
            tail = f"{league}:" + "+".join(sorted(o._slug(n) for n in names))
            if tail in seen:
                continue
            teams = [{"ad": r["ad"], "puan": r["puan"], "sira": r["sira"]} for r in five]
            return {"type": "blind", "league": label, "teams": teams, "key": f"blind:{now_tr:%Y-%m-%d}:{tail}",
                    "title": f"Kör sıralama: {label} takımlarını doğru dizebilir misin?",
                    "description": f"5 takım tek tek geliyor, sıradakini görmeden yerini seç. {label} puan durumu.",
                    "cta": "Kaçını doğru yere koydun?",
                    "hashtags": ["#KörSıralama", "#" + label.replace(" ", ""), "#Futbol"]}
    return None


_ROUNDS = (4, 6, 9)


def pick_memory(history, now_tr: datetime) -> dict | None:
    pool = [n for tier in ek.LOGO_TIERS for n in tier]
    rng = random.Random(f"memory:{now_tr:%Y-%m-%d}:{len(history or ())}")
    rng.shuffle(pool)
    if not o._NO_LOGOS:  # logolu videoda arması inmeyen kulüp girmez
        found = []
        for name in pool:
            if ek._crest(name, 200) is not None:
                found.append(name)
            if len(found) == sum(_ROUNDS) + 12:  # aynı baş harfliler elenince de yetsin
                break
        pool = found
    if len(pool) < sum(_ROUNDS):
        return None
    rounds = []
    for n in _ROUNDS:
        teams, marks = [], set()
        for name in list(pool):  # TikTok'ta logo yok: aynı turda iki "FE" rozeti cevabı belirsiz bırakır
            if len(teams) < n and ek._initials(name) not in marks:
                teams.append(name)
                marks.add(ek._initials(name))
                pool.remove(name)
        if len(teams) < n:
            return None
        gone = rng.randrange(n)
        after = [i for i in range(n)]
        if n == _ROUNDS[-1]:  # son turda yerler de karışır
            rng.shuffle(after)
        rounds.append({"teams": teams, "gone": gone, "after": after})
    key = f"memory:{now_tr:%Y-%m-%d}:" + "+".join(o._slug(r["teams"][r["gone"]]) for r in rounds)
    return {"type": "memory", "rounds": rounds, "key": key,
            "title": "Hafıza testi: Hangi takım kayboldu?",
            "description": "Logoları aklında tut, biri kaybolacak. 3 tur, her turda daha zor. Cevaplar videoda.",
            "cta": "3'te kaç yaptın?", "hashtags": ["#HafızaTesti", "#Futbol", "#FutbolBilmece"]}


# ---------------------------------------------------------------- zamanlama (TikTok yorumu da buradan okur)
def rules_times(item: dict) -> list:
    """Her adımın başlangıcı ve son kartın başlangıcı; okuma süresi metin uzunluğuna göre."""
    out = [HOOK]
    for slide in item["slides"]:
        out.append(round(out[-1] + min(8.5, max(4.5, len(slide["body"]) / 24)), 2))
    scale = min(1.0, (52 - HOOK) / (out[-1] - HOOK))  # Shorts denetimi 60 sn üstünü reddeder
    return [round(HOOK + (t - HOOK) * scale, 2) for t in out]


BLIND_START, BLIND_EACH, BLIND_THINK = 1.4, 3.6, 3.0


def blind_reveal() -> float:
    return BLIND_START + 5 * BLIND_EACH


MEMORY_LOOK, MEMORY_HIDE, MEMORY_ASK, MEMORY_SHOW = (3.0, 4.0, 5.0), .8, 3.0, 1.8


def memory_times() -> list:
    """Her turun (başlangıç, kapanış, soru, cevap) anları."""
    out, t = [], 0.0
    for look in MEMORY_LOOK:
        out.append((t, t + look, t + look + MEMORY_HIDE, t + look + MEMORY_HIDE + MEMORY_ASK))
        t += look + MEMORY_HIDE + MEMORY_ASK + MEMORY_SHOW
    return out


def audit_times(item: dict) -> list | None:
    """Denetçinin bakacağı 6 an: geçiş ortasına denk gelen kare "kesik/üst üste yazı" diye yanlış reddediliyor."""
    kind = item.get("type")
    if kind == "rules":
        t = rules_times(item)
        mids = [(a + b) / 2 for a, b in zip(t, t[1:])]
        return [.6, *(mids + mids[-1:] * 4)[:4], t[-1] + 2.5]
    if kind == "blind":
        return [.6, *(BLIND_START + i * BLIND_EACH + 1.8 for i in (0, 1, 2, 4)), blind_reveal() + 4.0]
    if kind == "memory":
        a, b, c = memory_times()
        return [.6, a[2] + 1.0, a[3] + 1.0, b[2] + 1.0, c[0] + 2.0, c[3] + 1.2]
    return None


# ---------------------------------------------------------------- sahne
def _rules_scene(item: dict) -> tuple:
    times = rules_times(item)
    duration = times[-1] + 5.0
    a = o._Audio(duration)
    a.fanfare(0, .12)
    for t in times[:-1]:
        a.whoosh(t - .2, .4)
        a.tone(t, 523, .35, .16, 8)
    a.beat(HOOK, times[-1], bpm=92, vol=.45)
    a.fanfare(times[-1], .16)
    data = {"duration": round(duration, 2), "hookOut": HOOK, "times": times, "hook": item["hook"],
            "title": item["heading"], "series": item["series"], "basket": item["sport"] != "FUTBOL",
            "slides": item["slides"], "takeaway": item["takeaway"], "question": item["cta"]}
    return data, {}, a


def _blind_scene(item: dict) -> tuple:
    teams, reveal = item["teams"], blind_reveal()
    duration = reveal + 6.5
    images = {f"t{i}.png": ek._value_badge(t, 220) for i, t in enumerate(teams)}
    order = sorted(range(5), key=lambda i: -teams[i]["puan"])
    a = o._Audio(duration)
    a.fanfare(0, .12)
    for i in range(5):
        t0 = BLIND_START + i * BLIND_EACH
        a.whoosh(t0 - .2, .4)
        for n in range(int(BLIND_THINK)):
            a.tone(t0 + .3 + n, 880, .1, .18, 24, 0)
        a.tone(t0 + BLIND_THINK + .2, 392, .3, .2, 9)
    for n in range(5):
        a.tone(reveal + .5 + n * .35, 523 * 2 ** (n * 2 / 12), .5, .16, 6)
    a.beat(0, reveal, bpm=104, vol=.5)
    a.fanfare(reveal + 2.6, .18)
    data = {"duration": round(duration, 2), "hookSec": BLIND_START, "hookOut": 1.7, "each": BLIND_EACH, "think": BLIND_THINK, "reveal": reveal,
            "league": item["league"], "teams": teams, "order": order}
    return data, images, a


def _memory_scene(item: dict) -> tuple:
    times = memory_times()
    duration = times[-1][3] + MEMORY_SHOW + 3.0
    images, rounds = {}, []
    for r, round_ in enumerate(item["rounds"]):
        for i, name in enumerate(round_["teams"]):
            images[f"r{r}_{i}.png"] = ek._value_badge({"ad": name}, 250)
        rounds.append({"teams": round_["teams"], "gone": round_["gone"], "after": round_["after"], "t": times[r]})
    a = o._Audio(duration)
    a.fanfare(0, .12)
    for t0, hide, ask, answer in times:
        a.whoosh(max(0, t0 - .2), .4)
        a.whoosh(hide, .5, .16)
        for n in range(int(MEMORY_ASK)):
            a.tone(ask + n, 1175, .12, .2, 22, 0)
        for i, semi in enumerate((0, 4, 7, 12)):
            a.tone(answer + i * .06, 587 * 2 ** (semi / 12), .7, .13, 5)
    a.beat(0, duration - 3.0, bpm=100, vol=.45)
    a.fanfare(duration - 2.9, .18)
    return {"duration": round(duration, 2), "hookOut": times[0][1], "rounds": rounds}, images, a


PICKERS = {"rules": pick_rules, "blind": pick_blind, "memory": pick_memory}
_SCENES = {"rules": _rules_scene, "blind": _blind_scene, "memory": _memory_scene}
TYPES = tuple(PICKERS)


def render(item: dict, out_path) -> str:
    kind = item["type"]
    data, images, audio = _SCENES[kind](item)
    data["cta"] = item.get("comment_cta", True)
    with tempfile.TemporaryDirectory(prefix="yeni_") as tmp:
        silent, wav = Path(tmp) / "v.mp4", Path(tmp) / "a.wav"
        hf_sahne._render(f"{kind}.html", data, images, silent)
        audio.save(wav)
        hf_sahne.hf._run(["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a",
                          "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest",
                          Path(out_path).resolve()], o.ROOT, 120)
    return str(out_path)
