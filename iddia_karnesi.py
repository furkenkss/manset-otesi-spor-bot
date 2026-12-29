""""İddia karnesi" Reels'i: haftanın transfer iddialarından hangisi gerçekleşti (furkan 30.12.2026).

İddia: sayfanın paylaştığı "İddia:" başlıklı, dört büyüklere oyuncu gelmesi haberi. Sonuç yalnız kanıtla yazılır:
tamamlanmış transferi söyleyen başlık, en az 2 farklı kaynak. Aynı kulüpse "gerçekleşti", oyuncu başka yere
imza attıysa "olmadı"; kanıt yoksa iddia açık kalır. Yeni 2 sonuç yoksa video çıkmaz.
Oyuncu adını Gemini iddia metninden ayırır; ad metinde birebir geçmiyorsa kullanılmaz.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from takim_logo import fold

STATE_KEY = "iddia_karnesi"
HOURS = range(11, 19)
MAX_TRIES = 2
MIN_RESOLVED = 2
PER_SCENE, MAX_ROWS = 4, 12
CLAIM_DAYS, PROOF_DAYS = 45, 30
BIG4 = ("Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor")
SEED = Path(__file__).resolve().parent / "assets" / "iddia_tohum.json"
_seen: list = []

_PROMPT = """Aşağıda transfer iddiası haberleri var. Her biri için, haber BİR OYUNCUNUN Galatasaray, Fenerbahçe, Beşiktaş ya da
Trabzonspor'a GELMESİ iddiasıysa oyuncunun metinde geçen adını ve o kulübü ver. Ayrılık, sözleşme yenileme, teknik
direktör, yorum ya da birden çok oyuncu haberlerini ATLA. Metinde olmayan hiçbir şey yazma.
Yalnız JSON: {{"iddialar": [{{"i": 0, "oyuncu": "...", "kulup": "..."}}]}}

{items}"""


def see(title: str, summary: str, source: str) -> None:
    """RSS okunurken, tamamlanmış transfer başlıkları için çağrılır (yalnız bellek)."""
    _seen.append((title, summary, source))


def _cid(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(title))[:80]


def harvest(data: dict, now_tr: datetime) -> None:
    """Paylaşılan "İddia:" haberlerini ve tamamlanmış transfer başlıklarını havuza yazar."""
    today = now_tr.strftime("%Y-%m-%d")
    st = data.setdefault(STATE_KEY, {})
    claims = st.setdefault("iddialar", [])
    have = {c["id"] for c in claims}
    fresh = [(it.get("title", ""), it.get("sum", ""), it.get("d") or today) for it in data.get("today_items", [])]
    if not st.get("tohum") and SEED.exists():
        fresh += [(x["t"], x.get("s", ""), x["d"]) for x in json.loads(SEED.read_text(encoding="utf-8"))]
        st["tohum"] = True
    for title, summary, day in fresh:
        if title.startswith("İddia:") and any(c in f"{title} {summary}" for c in BIG4) and _cid(title) not in have:
            have.add(_cid(title))
            claims.append({"id": _cid(title), "t": title, "s": summary[:240], "d": day})
    proofs = st.setdefault("resmi", [])
    while _seen:
        title, summary, source = _seen.pop(0)
        if "iddia" in fold(title) or any(p["t"] == title and p["src"] == source for p in proofs):
            continue
        proofs.append({"t": title, "s": summary[:160], "src": source, "d": today})
    cut = lambda days: (now_tr - timedelta(days=days)).strftime("%Y-%m-%d")  # noqa: E731
    st["iddialar"] = [c for c in claims if c["d"] >= cut(CLAIM_DAYS)][-200:]
    st["resmi"] = [p for p in proofs if p["d"] >= cut(PROOF_DAYS)][-300:]


def extract(data: dict, generate) -> None:
    """Adı henüz ayrılmamış iddialar için tek Gemini isteği. Ulaşılamazsa sonraki sefere kalır."""
    todo = [c for c in (data.get(STATE_KEY) or {}).get("iddialar", []) if "oyuncu" not in c][-60:]
    if not todo:
        return
    items = "\n".join(f"{i}. {c['t']} | {c.get('s', '')}" for i, c in enumerate(todo))
    try:
        resp, _model = generate({"contents": [{"parts": [{"text": _PROMPT.format(items=items)}]}],
                                 "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}, timeout=40)
        parts = resp.json()["candidates"][0]["content"]["parts"]
        found = json.loads("".join(p.get("text", "") for p in parts))["iddialar"]
    except Exception as exc:  # noqa: BLE001
        print(f"[İDDİA KARNESİ] Oyuncu adları okunamadı: {str(exc)[:80]}")
        return
    for c in todo:
        c["oyuncu"] = ""  # incelendi
    for f in found:
        try:
            c, name, club = todo[int(f["i"])], str(f["oyuncu"]).strip(), str(f["kulup"]).strip()
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        text = fold(f"{c['t']} {c.get('s', '')}")
        if club in BIG4 and len(name) >= 4 and fold(name) in text and fold(club) in text:
            c["oyuncu"], c["kulup"] = name, club


def _word(needle: str, text: str) -> bool:
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", text))


def outcome(claim: dict, proofs: list) -> tuple | None:
    """(gerçekleşti_mi, kaynaklar) ya da kanıt yetmiyorsa None."""
    name, club = fold(claim.get("oyuncu", "")), fold(claim.get("kulup", ""))
    if not name:
        return None
    surname = name.split()[-1]
    yes, no = set(), set()
    for p in proofs:
        if p["d"] < claim["d"]:
            continue
        title, both = fold(p["t"]), fold(f"{p['t']} {p.get('s', '')}")
        joined = _word(club, title) and not re.search(club + r"['’](?:dan|den|tan|ten)\b", title)
        if joined and (_word(name, title) or (len(surname) >= 5 and _word(surname, title))):
            yes.add(p["src"])
        elif _word(name, title) and club not in both:
            no.add(p["src"])
    if len(yes) >= 2:
        return True, sorted(yes)
    if len(no) >= 2 and not yes:
        return False, sorted(no)
    return None


def resolved(data: dict) -> tuple[list, int]:
    """(daha önce videoya girmemiş sonuçlanan iddialar, açık iddia sayısı). Aynı oyuncu+kulüp bir kez."""
    st = data.get(STATE_KEY) or {}
    shown = set(st.get("gosterilen") or [])
    out, seen, open_ = [], set(), set()
    for c in st.get("iddialar", []):
        if not c.get("oyuncu"):
            continue
        key = f"{fold(c['oyuncu'])}|{c['kulup']}"
        if key in shown or key in seen or key in open_:
            continue
        res = outcome(c, st.get("resmi", []))
        if res:
            seen.add(key)
            out.append({"key": key, "oyuncu": c["oyuncu"], "kulup": c["kulup"], "oldu": res[0], "kaynak": res[1]})
        else:
            open_.add(key)
    out.sort(key=lambda r: not r["oldu"])
    return out[:MAX_ROWS], len(open_ - seen)


def week(now_tr: datetime) -> str:
    return "%d-W%02d" % now_tr.isocalendar()[:2]


def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    return (now_tr.weekday() == 6 and now_tr.hour in HOURS and st.get("last") != week(now_tr)
            and (st.get("tries") or {}).get(week(now_tr), 0) < MAX_TRIES)


def note_try(data: dict, now_tr: datetime) -> None:
    st = data.setdefault(STATE_KEY, {})
    st["tries"] = {week(now_tr): (st.get("tries") or {}).get(week(now_tr), 0) + 1}


def mark_done(data: dict, now_tr: datetime, rows: list) -> None:
    st = data.setdefault(STATE_KEY, {})
    st["last"] = week(now_tr)
    st["gosterilen"] = ((st.get("gosterilen") or []) + [r["key"] for r in rows])[-300:]


def content(rows: list, open_count: int, crest_fn=lambda club: None) -> dict | None:
    if len(rows) < MIN_RESOLVED:
        return None
    hit = sum(r["oldu"] for r in rows)
    scenes = [{"kicker": "İDDİA KARNESİ", "big": f"{hit} / {len(rows)}", "head": "Sonuçlanan transfer iddialarından kaçı gerçek oldu?",
               "rows": [("Gerçekleşen", str(hit)), ("Olmayan", str(len(rows) - hit)), ("Hâlâ açık", str(open_count))]}]
    pages = [rows[i:i + PER_SCENE] for i in range(0, len(rows), PER_SCENE)]
    for i, page in enumerate(pages):
        scenes.append({"kicker": "İDDİA KARNESİ", "big": "SONUÇ", "head": "Oldu mu, olmadı mı?" + (f" ({i + 1}/{len(pages)})" if len(pages) > 1 else ""),
                       "rows": [(r["oyuncu"], "OLDU" if r["oldu"] else "OLMADI", (crest_fn(r["kulup"]), None)) for r in page]})
    lines = [("✅" if r["oldu"] else "❌") + f" {r['oyuncu']} → {r['kulup']}: " + ("gerçekleşti" if r["oldu"] else "başka kulübe imza attı")
             + f" ({', '.join(r['kaynak'][:2])})" for r in rows]
    caption = (f"Transfer iddia karnesi: sonuçlanan {len(rows)} iddiadan {hit} tanesi gerçek oldu.\n\n" + "\n".join(lines) +
               f"\n\nHâlâ açık iddia: {open_count}\n\nSıradaki hangisi olur?\n\n@mansetotesispor\n#transfer #iddia #futbol")
    return {"scenes": scenes, "caption": caption, "outro": "İddiaların sonu her pazar burada"}
