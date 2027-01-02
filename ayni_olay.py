# -*- coding: utf-8 -*-
"""Aynı olay denetimi (kural tabanlı, ağ yok): farklı kaynak, farklı başlıkla gelen aynı haber iki kez paylaşılmasın.

23.12.2026: "Galatasaray'da ayrılık: Resmen açıklandı" 14.27'de, aynı olay "Galatasaray Çağdaş Faktoring'de Frederic
Dusart ile yollar ayrıldı" başlığıyla 15.13'te yeniden çıktı. Paylaşılan haberin özeti kayıtta "sum" alanında durduğu
halde denetim "summary" okuyordu, yani yalnız başlıkları karşılaştırıyordu; iki başlığın tek ortak sözcüğü kulüp adıydı.

Kural: kulüp/sponsor adları ve genel sözcükler sayılmaz. Haberlerden birinin BAŞLIĞINDAKİ en az 3 ayırt edici sözcük
ötekinin başlık + özetinde geçiyorsa (bütün metinlerde de en az 4 ortak sözcük) olay aynıdır. Yalnız özetlerin benzemesi
yetmez: aynı kulübün farklı haberleri elenir ve paylaşılacak haber azalırdı.
"""
from __future__ import annotations

import re

from foto_uygunluk import _low, _story_words, clubs

_SPONSOR_RE = re.compile(r"\b(?:çağdaş faktoring|faktoring|chobani|rams park|tüpraş stad\w*|papara park|zeren spor|opet|medicana|daikin)\b")
_EXTRA = {w[:5] for w in (
    "sarı", "kırmızılı", "lacivertli", "siyah", "beyazlı", "bordo", "mavili", "kulüp", "kulüpten", "yapılan", "yaptı", "için",
    "olarak", "olan", "göre", "kadar", "daha", "tarafından", "edilen", "ettiği", "etti", "dedi", "arasında", "kendi", "birlikte",
    "ziraat", "stadı", "sahasında", "karşı", "karşısında", "maçta", "maçında", "turunda", "haftasında", "mücadele",
    "milyon", "euro", "dönem", "döneminde", "bugün", "yarın", "başantrenör", "antrenör", "oynanacak", "oynanan", "kazandı",
    "ayında", "şekilde", "devam", "ederken", "aralık", "ocak", "2026", "2027",
)}
SUMMARY_CHARS = 400


def _words(text: str) -> set:
    return _story_words(_SPONSOR_RE.sub(" ", _low(text).replace("’", "'"))) - _EXTRA


def _scores(text: str) -> set:
    """Maç skorları; saat (20:45) sayılmaz."""
    return {re.sub(r"\s+", "", m).replace("–", "-") for m in re.findall(r"(?<![\d.:-])\d{1,3}\s*[-–]\s*\d{1,3}(?![\d.:-])", text or "")}


def same_event(title_a: str, summary_a: str, title_b: str, summary_b: str) -> bool:
    full_a, full_b = (f"{t or ''} {(s or '')[:SUMMARY_CHARS]}" for t, s in ((title_a, summary_a), (title_b, summary_b)))
    # Aynı maçın skoru: en az bir başlıkta yazmalı (skor yalnız özetlerdeyse teknik direktör yorumu gibi ayrı haber olabilir)
    score = _scores(full_a) & _scores(full_b) & (_scores(title_a) | _scores(title_b))
    if score and len(clubs(full_a) & clubs(full_b)) >= 2:
        return True
    wa, wb = _words(full_a), _words(full_b)
    in_title = max(len(_words(title_a) & wb), len(_words(title_b) & wa))
    return in_title >= 3 and len(wa & wb) >= 4


def find_shared(title: str, summary: str, today_items: list | None) -> str:
    """Bu olayı anlatan, daha önce paylaşılmış haberin başlığı; yoksa boş."""
    for it in today_items or []:
        if not isinstance(it, dict):
            continue
        old = str(it.get("title_orig") or it.get("title") or "")
        if old and same_event(title, summary, old, str(it.get("summary") or it.get("sum") or "")):
            return old
    return ""


_GENERIC_TEAM = {"united", "city", "real", "club", "town", "sporting", "athletic", "racing", "county", "spor", "kulübü"}


def _has_team(low_title: str, team: str) -> bool:
    name = _low(team)
    return name in low_title or any(w in low_title for w in re.findall(r"\w{4,}", name) if w not in _GENERIC_TEAM)


def shared_result(title: str, results: list | None) -> str:
    """Skorlu başlık, "Gecenin sonuçları" gönderisinde zaten verilen maçın aynısıysa o maç; yoksa boş.
    2.01.2027: Leeds United 3-1 Everton 01.26'da listede, 08.48'de ayrı haber olarak iki Reels çıktı."""
    low, scores = _low(title), _scores(title)
    for r in results or []:
        h, a = str(r.get("hs")), str(r.get("as"))
        if {f"{h}-{a}", f"{a}-{h}"} & scores and _has_team(low, r["home"]) and _has_team(low, r["away"]):
            return f"{r['home']} {h}-{a} {r['away']}"
    return ""
