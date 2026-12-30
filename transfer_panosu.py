"""Devre arası transfer panosu (kullanıcı onayı 30.12.2026): dört büyüklerde KİM GELDİ, KİM GİTTİ; yalnız RESMİ hareket.

Kanıt: galatasaray.org duyurusu (tek başına yeter) ya da en az 2 farklı yayın grubundan (biri 1. kademe) "resmen
açıkladı" diyen haber. İddia/görüşme/"yakın" dili elenir. Gemini yalnız oyuncunun ADINI ayırır; kulüp ve yön (geldi/
gitti) kuralla başlıktan okunur, okunamıyorsa kayıt girmez. Her hareketin kaynak bağlantıları `posted.json` >
`transfer_panosu.hareketler` içinde tutulur.

FB/BJK/TS siteleri Actions'a 403 veriyor (aşılmaz), KAP okunmuyor: bu kulüplerde yalnız iki kaynak kuralı işler.
Pano yalnız yeni hareket varsa, günde en çok bir kez, bir Reels turunun yerine çıkar.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone

import kulup_duyuru
from takim_logo import fold

STATE_KEY = "transfer_panosu"
TR_TZ = timezone(timedelta(hours=3))
# TFF Yönetim Kurulu 14.05.2026: ikinci tescil dönemi 1.01-5.02.2027 (tff.org pageID=285&ftxtID=50633).
# Repo değişkeni/ortam ile değişir (TRANSFER_PANO_START / TRANSFER_PANO_END, YYYY-AA-GG).
START, END = "2027-01-01", "2027-02-05"
PRE_DAYS = 17          # dönem öncesi açıklanan hareketin ocakta yeniden haber olması tanınsın
HOURS = range(11, 24)
MAX_TRIES = 2          # günde yayın denemesi
PER_PAGE = 5
BIG4 = ("Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor")
OFFICIAL = "galatasaray.org"
# Aynı yayın grubu tek kaynak sayılır
GROUPS = {"NTV Spor": "NTV", "Hürriyet Spor": "Demirören", "CNN Türk Spor": "Demirören", "Fanatik": "Demirören",
          "A Spor": "Turkuvaz", "Sabah Spor": "Turkuvaz", "Fotomaç": "Turkuvaz"}
_seen: list = []

_PROMPT = """Aşağıda futbol transfer haberleri var. Her biri için metinde ADI GEÇEN ve bu haberde takımı değişen (gelen,
giden, kiralanan) FUTBOLCULARIN adlarını metindeki yazımıyla ver. Teknik direktör, başkan, eski oyuncu ya da yalnız
anılan kişileri VERME. Metinde olmayan hiçbir ad yazma; emin değilsen haberi atla.
Yalnız JSON: {{"haberler": [{{"i": 0, "oyuncular": ["..."]}}]}}

{items}"""


def window() -> tuple[str, str]:
    out = []
    for env, default in (("TRANSFER_PANO_START", START), ("TRANSFER_PANO_END", END)):
        value = (os.getenv(env) or "").strip()
        try:
            out.append(date.fromisoformat(value).isoformat())
        except ValueError:
            out.append(default)
    return out[0], out[1]


def _low(text: str) -> str:
    return re.sub(r"\s+", " ", fold(text).replace("’", "'").replace("‘", "'"))


# ---------------------------------------------------------------- kural: branş, kesinlik, yön
_OTHER_SPORT = re.compile(r"basket|voleybol|euroleague|\bnba\b|\bguard\b|\bpivot\b|\bpasor|smacor|\blibero\b|hentbol|sultanlar"
                          r"|efeler|\bkadin|e-?spor|\bbeko\b|su topu|\batlet")
_FOOTBALL = re.compile(r"futbol|forvet|orta saha|stoper|\bbek\b|\bbeki\b|kaleci|\bkanat\b|santrfor|golcu|super lig"
                       r"|savunma oyuncu|hucum oyuncu|/haber/futbol/")
_HEDGE = re.compile(r"iddia|yalanla|gorusme|anlasmaya yakin|bekleniyor|aciklanacak|an meselesi|imza(?:yi)? atacak"
                    r"|aciklamisti|duyurmustu|yaz transfer|gecen sezon|gectigimiz")
_HEDGE_TITLE = re.compile(r"\?|istiyor|istedigi|gundem|\byakin\b|teklif|ilgilen|pesinde|takibinde|takipte|harekete|masada"
                          r"|olabilir|planliyor|onerildi|hazirlan|\buzat|sozlesme(?:si)?(?:ni)? yenile|sponsor"
                          r"|teknik direktor|antrenor|hocasi|baskan|kiralik\w*(?:tan)? (?:geri )?dondu|kiraligi (?:sona|bitti)"
                          r"|\beski\b|hedef|listesin|aday")
_OFFICIAL_WORDS = re.compile(r"resmen|resmi (?:olarak|aciklama|site|internet sitesi)|resmi internet|kap'?a bildir|kap bildirimi"
                             r"|kap aciklama|kulupten (?:yapilan )?aciklama|(?:kulubu|kulup)\b[^.]{0,40}(?:acikladi|duyurdu)"
                             r"|transferi(?:ni)? (?:resmen )?(?:acikladi|duyurdu)")
_OUT = re.compile(r"yollar\w* (?:resmen )?ayril|yollari(?:ni)? (?:resmen )?ayir|\bayrildi\b|\bayrilik\b|ayriligi (?:resmen )?acikla"
                  r"|feshe|\bfesih|\bveda\b|gonderildi|gonderdi|satildi|\bsatti\b")
# "Rizespor'a resmen kiraladı": yönelme ekli ad fiilin hemen önünde ("Milan'a 10 milyon ödeyip transfer etti" sayılmaz)
_MOVE_AWAY = re.compile(r"'(?:a|e|ya|ye|na|ne) (?:(?:resmen|bonservisiyle|kiralik|olarak) )*"
                        r"(?:kirala|kiraya ver|gonder|satildi|satti|transfer (?:oldu|etti)|imza)")
_IN = re.compile(r"kadrosuna (?:resmen )?katti\b|renklerine bagladi|transfer etti\b|transferi(?:ni)? (?:resmen )?(?:acikladi|duyurdu"
                 r"|bitirdi|tamamladi)|imza(?:yi)? (?:att?i)\b|imzaladi\b|kiraladi\b|yeni transferi|kap'?a bildirdi")
_LEAD = re.compile(r"^(?:(?:resmen|ve|iste|son dakika|transferde|transfer|flas)\b[\s:!|,-]*)*")
_ANNOUNCE = re.compile(r"^\s*(?:(?:resmi|yeni|transfer)\s+)*(?:aciklama|duyuru|acikladi)")


def is_hedged(title: str, summary: str = "") -> bool:
    t = _low(title)
    return bool(_HEDGE.search(f"{t} {_low(summary)[:250]}") or _HEDGE_TITLE.search(t))


def direction(club: str, title: str) -> str | None:
    """Başlığa göre `club` için "geldi" / "gitti"; kesin okunamıyorsa None."""
    t, c = _low(title), _low(club)
    hits = list(re.finditer(rf"(?<![a-z0-9]){c}(?:'([a-z]+))?(?![a-z0-9'])", t))
    if not hits:
        return None
    out_verb, in_verb = bool(_OUT.search(t)), bool(_IN.search(t))
    found = set()
    for m in hits:
        suf, rest = m.group(1) or "", t[m.end():]
        if suf in ("dan", "den", "tan", "ten"):
            if not _ANNOUNCE.search(rest):
                found.add("gitti")
        elif suf in ("a", "e", "ya", "ye"):
            found.add("gitti" if re.search(r"\bveda\b", t) else "geldi")
    if not found:
        # Yalın/iyelik/bulunma: başka kulübe yönelme ekli ad varsa ("Rizespor'a kiraladı") yön odur
        other = any(o.group(1) != c for o in re.finditer(r"\b([a-z]{3,})'(?:a|e|ya|ye|na|ne)\b", t))
        lead = t[_LEAD.match(t).end():]
        subject = any(lead.startswith(c + s) for s in ("", "'da", "'de", "'ta", "'te", "'in", "'un", "'nin", "'nun"))
        subject = subject and not lead[len(c):].startswith(" ile ")
        locative = any((m.group(1) or "") in ("da", "de", "ta", "te") for m in hits)
        if other:
            if (subject or locative) and _MOVE_AWAY.search(t):
                found.add("gitti")
        elif out_verb and not in_verb and (subject or locative):
            found.add("gitti")
        elif in_verb and not out_verb and subject:
            found.add("geldi")
        elif locative and not out_verb and re.search(rf"resmen {c}'(?:de|da|te|ta)\b|{c}'(?:de|da|te|ta)\b.*resmen (?:acikla|duyur)|^resmen\b.*{c}'(?:de|da|te|ta)[.!]?$", t):
            found.add("geldi")
    return found.pop() if len(found) == 1 else None


def official_direction(sentence: str) -> str | None:
    """galatasaray.org cümlesi (kulüp kendisi konuşuyor)."""
    s = _low(sentence)
    out = bool(re.search(r"kulubu'?n[ae]\b|yollar\w* ayril|yollarimizi ayir|feshedil|\bveda\b", s))
    inn = bool(re.search(r"kulubu'?nden\b|sozlesme(?:si)? imzalan|kadromuza kat|galatasaray'imiz(?:a|da)\b", s))
    if out and inn:
        return None  # "X Kulübü'nden ... Y Kulübü'ne" belirsiz
    return "gitti" if out else "geldi" if inn else None


def _official_rejected(text: str) -> bool:
    return bool(re.search(r"gorusmelere baslan|uzatil|yenilen|teknik direktor|antrenor|\bkadin", _low(text)))


# ---------------------------------------------------------------- kanıt
def see(title: str, summary: str, source: str, pub_ts: float, link: str, tier: int = 2) -> None:
    """RSS okunurken her haber için (yalnız bellek). Kesin transfer dili olmayan haber alınmaz."""
    both = f"{_low(title)} {_low(summary)}"
    if tier not in (1, 2) or not any(_low(c) in _low(title) for c in BIG4):
        return
    if is_hedged(title, summary) or _OTHER_SPORT.search(both) or not _OFFICIAL_WORDS.search(both):
        return
    if not any(direction(c, title) for c in BIG4):
        return
    _seen.append({"t": title, "s": summary[:300], "src": source, "tier": tier, "url": link,
                  "d": datetime.fromtimestamp(pub_ts, TR_TZ).date().isoformat()})


def see_official(data: dict, now_tr: datetime, get=None) -> None:
    """galatasaray.org akışındaki futbol transfer/ayrılık duyuruları (metniyle)."""
    xml = kulup_duyuru._get(kulup_duyuru.FEEDS["Galatasaray"], get)
    try:
        items = kulup_duyuru.parse_feed(xml) if xml else []
    except Exception as exc:
        print(f"[TRANSFER PANOSU] galatasaray.org akışı çözülemedi: {type(exc).__name__}")
        return
    have = {e["url"] for e in (data.get(STATE_KEY) or {}).get("kanit", [])}
    first = date.fromisoformat(window()[0]) - timedelta(days=PRE_DAYS)
    for it in items:
        if it["url"] in have or "/haber/futbol/" not in it["url"] or it["published"].date() < first:
            continue
        if not re.search(r"transfer|sozlesme|ayril|fesih|kiral|hos ?geldin|galatasaray'imiz|kamuoyu|aciklama", _low(it["title"])):
            continue
        body = kulup_duyuru.parse_body(kulup_duyuru._get(it["url"], get))
        text = f"{it['title']}. {body}"[:900]
        if body and not _official_rejected(text):
            _seen.append({"t": it["title"], "s": text, "src": OFFICIAL, "tier": 1, "url": it["url"],
                          "d": it["published"].date().isoformat()})


def harvest(data: dict, now_tr: datetime) -> None:
    """Bellekteki kanıtları posted.json'a yazar (dönem yaklaşmadıysa hiçbir şey tutmaz)."""
    start, end = window()
    first = (date.fromisoformat(start) - timedelta(days=PRE_DAYS)).isoformat()
    fresh, _seen[:] = [e for e in _seen if first <= e["d"] <= end], []
    if not fresh:
        return
    rows = data.setdefault(STATE_KEY, {}).setdefault("kanit", [])
    have = {(e["src"], e["url"]) for e in rows}
    for e in fresh:
        if (e["src"], e["url"]) not in have:
            have.add((e["src"], e["url"]))
            rows.append(e)
    del rows[:-600]


def extract(data: dict, generate) -> None:
    """Adı henüz ayrılmamış kanıtlar için tek Gemini isteği. Ulaşılamazsa sonraki sefere kalır."""
    todo = [e for e in (data.get(STATE_KEY) or {}).get("kanit", []) if "oyuncular" not in e][:60]
    if not todo:
        return
    items = "\n".join(f"{i}. {e['t']} | {e['s']}" for i, e in enumerate(todo))
    try:
        resp, _model = generate({"contents": [{"parts": [{"text": _PROMPT.format(items=items)}]}],
                                 "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}, timeout=40)
        parts = resp.json()["candidates"][0]["content"]["parts"]
        found = json.loads("".join(p.get("text", "") for p in parts))["haberler"]
    except Exception as exc:  # noqa: BLE001
        print(f"[TRANSFER PANOSU] Oyuncu adları okunamadı: {str(exc)[:80]}")
        return
    for e in todo:
        e["oyuncular"] = []  # incelendi
    for f in found:
        try:
            e, names = todo[int(f["i"])], [str(n).strip() for n in f["oyuncular"]]
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        text = _low(f"{e['t']} {e['s']}")
        e["oyuncular"] = [n for n in names if _valid_name(n, text)]


def _word(needle: str, text: str) -> bool:
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", text))


def _valid_name(name: str, text: str) -> bool:
    n = _low(name)
    return 3 <= len(n) <= 40 and not any(_low(c) in n for c in BIG4) and _word(n, text)


# ---------------------------------------------------------------- hareketler
def _claims(evidence: list) -> list:
    out = []
    for e in evidence:
        for name in e.get("oyuncular") or []:
            tokens = _low(name).split()
            if e["src"] == OFFICIAL:
                dirs = {d for s in re.split(r"(?<=[.!?])\s+", e["s"]) if _word(tokens[-1], _low(s))
                        for d in [official_direction(s)] if d}
                pairs = [("Galatasaray", dirs.pop())] if len(dirs) == 1 else []
                loan_text = _low(e["s"])
            else:
                if not _word(tokens[-1], _low(e["t"])):
                    continue
                # Aynı başlıkta hem gelen hem giden olan iki oyunculu haber: hangisi hangisi belli değil
                if len(e["oyuncular"]) > 1 and _OUT.search(_low(e["t"])) and _IN.search(_low(e["t"])):
                    continue
                pairs = [(c, direction(c, e["t"])) for c in BIG4]
                loan_text = _low(e["t"])
            out += [{"name": name, "tokens": frozenset(tokens), "club": c, "dir": d, "loan": "kiral" in loan_text, "e": e}
                    for c, d in pairs if d]
    return out


def moves(data: dict) -> list:
    """Kanıtı yeten, dönem içindeki hareketler; `hareketler` kaydına eklenir (bir kez eklenen kalır)."""
    st = data.setdefault(STATE_KEY, {})
    start, end = window()
    groups: list = []  # (kulüp, ad sözcükleri) -> iddialar; uzun ad önce ki yalnız soyadlı kayıt ona katılsın
    for c in sorted(_claims(st.get("kanit", [])), key=lambda c: -len(c["tokens"])):
        same = [g for g in groups if g["club"] == c["club"] and c["tokens"] <= g["tokens"]]
        if len(same) == 1:
            same[0]["claims"].append(c)
        elif not same:
            groups.append({"club": c["club"], "tokens": c["tokens"], "name": c["name"], "claims": [c]})
    saved = st.setdefault("hareketler", [])
    for g in groups:
        by_dir = {d: [c for c in g["claims"] if c["dir"] == d] for d in ("geldi", "gitti")}
        ok = {}
        for d, cs in by_dir.items():
            official = any(c["e"]["src"] == OFFICIAL for c in cs)
            sources = {GROUPS.get(c["e"]["src"], c["e"]["src"]) for c in cs}
            if official or (len(sources) >= 2 and any(c["e"]["tier"] == 1 for c in cs)):
                ok[d] = (cs, official)
        for d, (cs, official) in ok.items():
            opposite = "gitti" if d == "geldi" else "geldi"
            if not official and by_dir[opposite] and opposite not in ok:
                continue  # kaynaklar yön konusunda çelişiyor
            first = min(c["e"]["d"] for c in g["claims"] if c["dir"] == d)
            if not start <= first <= end:
                continue
            if not any(_FOOTBALL.search(_low(f"{c['e']['t']} {c['e']['s']} {c['e']['url']}")) for c in cs):
                continue
            if any(m["kulup"] == g["club"] and m["yon"] == d and _same_name(m["oyuncu"], g["name"]) for m in saved):
                continue
            saved.append({"oyuncu": g["name"], "kulup": g["club"], "yon": d, "tarih": first,
                          "kiralik": sum(c["loan"] for c in cs) * 2 >= len(cs),
                          "kaynak": sorted({f"{c['e']['src']} {c['e']['url']}" for c in cs})[:4]})
    return [m for m in saved if start <= m["tarih"] <= end]


def _same_name(a: str, b: str) -> bool:
    x, y = set(_low(a).split()), set(_low(b).split())
    return x <= y or y <= x


def key(m: dict) -> str:
    return f"{_low(m['oyuncu'])}|{m['kulup']}|{m['yon']}"


def new_moves(data: dict, rows: list) -> list:
    shown = set((data.get(STATE_KEY) or {}).get("gosterilen") or [])
    return [m for m in rows if key(m) not in shown]


def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    day = now_tr.date().isoformat()
    start, end = window()
    return (start <= day <= end and now_tr.hour in HOURS and st.get("last") != day
            and (st.get("tries") or {}).get(day, 0) < MAX_TRIES)


def note_try(data: dict, now_tr: datetime) -> None:
    st = data.setdefault(STATE_KEY, {})
    day = now_tr.date().isoformat()
    st["tries"] = {day: (st.get("tries") or {}).get(day, 0) + 1}


def mark_done(data: dict, now_tr: datetime, rows: list) -> None:
    st = data.setdefault(STATE_KEY, {})
    st["last"] = now_tr.date().isoformat()
    st["gosterilen"] = sorted(set(st.get("gosterilen") or []) | {key(m) for m in rows})


# ---------------------------------------------------------------- video ve açıklama
def _upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def _counts(rows: list) -> str:
    n_in = sum(m["yon"] == "geldi" for m in rows)
    return " • ".join(x for x in (f"{n_in} geldi" if n_in else "", f"{len(rows) - n_in} gitti" if len(rows) > n_in else "") if x)


def content(rows: list, logo_fn, sample: bool = False) -> dict | None:
    """logo_fn(kulüp, boy) -> hazır logo diski ya da None. Hareket yoksa ya da logo eksikse None. sample: ÖRNEK damgası."""
    if not rows:
        return None
    by_club = {c: sorted((m for m in rows if m["kulup"] == c), key=lambda m: (m["yon"] != "geldi", m["tarih"]))
               for c in BIG4}
    by_club = {c: v for c, v in by_club.items() if v}
    small = {c: logo_fn(c, 58) for c in by_club}
    large = {c: logo_fn(c, 140) for c in by_club}
    if any(v is None for v in [*small.values(), *large.values()]):
        return None
    kicker = "ÖRNEK VERİ" if sample else "TRANSFER PANOSU"
    note = {"source": "ÖRNEKTİR, gerçek transfer değildir"} if sample else {"source": "Yalnız resmen açıklananlar"}

    def row(m, club_name=False):
        sub = " • ".join(x for x in (m["kulup"] if club_name else "", "kiralık" if m["kiralik"] else "") if x)
        return (m["oyuncu"] + (f"\n{sub}" if sub else ""), "GELDİ" if m["yon"] == "geldi" else "GİTTİ",
                (small[m["kulup"]], None))

    if len(rows) <= PER_PAGE:  # tek tablo
        scenes = [{"kicker": kicker, "big": "KİM GELDİ?", "head": "Kim gitti? Devre arasının resmi hareketleri",
                   "rows": [row(m, True) for v in by_club.values() for m in v], **note}]
    else:
        scenes = [{"kicker": kicker, "big": "KİM GELDİ?", "head": "Kim gitti? Devre arasının resmi hareketleri",
                   "rows": [(c, _counts(v), (small[c], None)) for c, v in by_club.items()], **note}]
        for club, v in by_club.items():
            pages = [v[i:i + PER_PAGE] for i in range(0, len(v), PER_PAGE)]
            for i, page in enumerate(pages):
                page_no = f" ({i + 1}/{len(pages)})" if len(pages) > 1 else ""
                scenes.append({"kicker": kicker, "big": _upper(club), "logo": large[club], "head": _counts(v) + page_no,
                               "rows": [row(m) for m in page], **note})
    lines = []
    for club, v in by_club.items():
        block = [club]
        for d, label in (("geldi", "Geldi"), ("gitti", "Gitti")):
            names = [m["oyuncu"] + (" (kiralık)" if m["kiralik"] else "") for m in v if m["yon"] == d]
            if names:
                block.append(f"{label}: {', '.join(names)}")
        lines.append("\n".join(block))
    head = "ÖRNEK (gerçek transfer değildir)\n" if sample else ""
    caption = (f"{head}Devre arası transfer panosu: dört büyüklerde kim geldi, kim gitti?\n\n" + "\n\n".join(lines) +
               "\n\nYalnız resmen açıklanan hareketler.\n\n@mansetotesispor\n"
               "#Galatasaray #Fenerbahçe #Beşiktaş #Trabzonspor #transfer")
    if len(caption) > 1900:  # açıklama kırpılmasın (bot 2100'de keser)
        return None
    return {"scenes": scenes, "caption": caption, "outro": "Transfer panosu yeni imzalarla burada"}
