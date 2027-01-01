"""Futbolda GECENİN SONUÇLARI: günün bütün liglerdeki biten maçları tek carousel + tek Story'de (kullanıcı isteği 22.12.2026).

Eski "günün skorları" carousel'i yalnız 23:22 turunda deneniyordu; o tur atlanır ya da iptal olursa (günlük gönderi sınırı,
Meta soğuması, akış duraklatması, concurrency iptali) sonuçlar hiç çıkmıyordu ve Bundesliga, Serie A, Ligue 1, 1. Lig yoktu.
Şimdi: bütün maçlar bitince gece, yetişmezse ertesi sabah (07:00-15:59 TSİ) çıkar.

Bu modül veriyi birleştirir ve kartları çizer; yayın bot.try_football_results içindedir.
Maç listesi Maçkolik (Türkçe adlar, Türkiye Kupası), gol dakikaları ve logolar ESPN. ESPN'in vermediği golcüler
(1. Lig, Türkiye Kupası) boş kalır: Maçkolik maç sayfası GitHub sunucularına 403 veriyor. Maçkolik yanıt vermezse yalnız ESPN.
"""
from __future__ import annotations

import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

import sports_cards as sc
import tek_mac
import kart_anim
import takim_logo
from contrast import readable_on_dark, text_on
import kalite

TR_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
TR_DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
NIGHT_START_H = 22     # bu saatten sonra, o gün bekleyen maç kalmadıysa paylaşılır
MORNING = (7, 16)      # kaçan gecenin sonuçları ertesi gün bu saatlerde çıkar
MAX_SLIDES = 10        # Instagram carousel sınırı
BIG4 = ("galatasaray", "fenerbahçe", "fenerbahce", "beşiktaş", "besiktas", "trabzonspor")
ACCENT = sc.SUPERLIG_RED
W, H = sc.W, sc.H


def is_big4(text: str) -> bool:
    """Galatasaray, Fenerbahçe, Beşiktaş ya da Trabzonspor maçı mı (tek maçlık detaylı sonuç yalnız bunlara)."""
    low = (text or "").replace("İ", "i").replace("I", "ı").lower()
    return any(b in low for b in BIG4)


def target_day(now_tr: datetime) -> tuple[str, bool] | None:
    """(gün 'YYYY-MM-DD', gece mi) ya da paylaşım saati değilse None. 00:00-02:59 hâlâ önceki günün gecesidir."""
    h = now_tr.hour
    if h >= NIGHT_START_H:
        return now_tr.strftime("%Y-%m-%d"), True
    if h < 3:
        return (now_tr - timedelta(days=1)).strftime("%Y-%m-%d"), True
    if MORNING[0] <= h < MORNING[1]:
        return (now_tr - timedelta(days=1)).strftime("%Y-%m-%d"), False
    return None


def day_label(day_key: str) -> str:
    d = datetime.strptime(day_key, "%Y-%m-%d")
    return f"{d.day} {TR_MONTHS[d.month - 1]} {TR_DAYS[d.weekday()]}"


# ---------------------------------------------------------------- veri
_NOT_PLAYED = ("postponed", "cancelled", "canceled", "abandoned", "suspended")


def _tokens(name: str) -> set:
    t = unicodedata.normalize("NFKD", (name or "").replace("ı", "i").replace("İ", "I").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) >= 4}


def _similar(a: str, b: str) -> bool:
    return any(x.startswith(y[:5]) or y.startswith(x[:5]) for x in _tokens(a) for y in _tokens(b))


def _espn_match(m: dict, events: list, peers: int) -> dict | None:
    """Maçkolik maçının ESPN karşılığı: aynı saat ve skor; ad benzemiyorsa yalnız o saatte tek maç varsa kabul edilir."""
    same_time = [e for e in events if e.get("tr_date") == m["tr_date"] and e.get("tr_time") == m["tr_time"]]
    cands = [e for e in same_time if e.get("state") == "post"
             and str(e.get("home_score")) == m["home_score"] and str(e.get("away_score")) == m["away_score"]]
    named = [e for e in cands if _similar(e["home"], m["home"]) or _similar(e["away"], m["away"])]
    if len(named) == 1:
        return named[0]
    return cands[0] if len(cands) == 1 and len(same_time) == 1 and peers == 1 else None


def full_goals(goals: list, home_score: str, away_score: str) -> list:
    """Gol listesi skoru birebir tutmuyorsa (eksik veri, penaltı atışları) hiç gösterilmez."""
    h = sum(1 for g in goals if g.get("side") == "home")
    return goals if (h, len(goals) - h) == (int(home_score), int(away_score)) else []


def collect(day_key: str, fetch_mackolik, fetch_espn, goals_fn, competitions: list, pen_note=lambda e: "") -> tuple[dict, int]:
    """Dönen: ({lig etiketi: [maç]}, henüz bitmemiş maç sayısı).
    maç: {home, away, home_score, away_score, goals, note, home_logo, away_logo, time}
    competitions: bot.FIXTURE_COMPETITIONS [(ESPN slug, etiket, başlık)]."""
    mk = fetch_mackolik(day_key)
    mk = None if mk is None else [e for e in mk if e.get("tr_date") == day_key and e.get("substate") not in _NOT_PLAYED
                                  and e.get("state") not in _NOT_PLAYED]
    labels = {e["label"] for e in mk or []}
    slugs = [(s, lbl) for s, lbl, _t in competitions if not mk or lbl in labels]
    with ThreadPoolExecutor(max_workers=6) as ex:
        espn = dict(zip([lbl for _s, lbl in slugs],
                        ex.map(lambda x: fetch_espn("soccer", x[0], day_key.replace("-", "")), slugs)))
    groups: dict = {}
    pending = 0
    if mk:
        for m in sorted(mk, key=lambda e: e["tr_time"]):
            if m.get("state") != "post":
                pending += 1
                continue
            if not (m["home_score"].isdigit() and m["away_score"].isdigit()):
                continue
            peers = sum(1 for x in mk if x["label"] == m["label"] and x["tr_time"] == m["tr_time"])
            ev = _espn_match(m, espn.get(m["label"]) or [], peers) or {}
            groups.setdefault(m["label"], []).append({
                "home": m["home"], "away": m["away"], "home_score": m["home_score"], "away_score": m["away_score"],
                "goals": full_goals(goals_fn(ev), m["home_score"], m["away_score"]) if ev else [],
                "note": pen_note(m), "home_logo": ev.get("home_logo", ""), "away_logo": ev.get("away_logo", ""),
                "time": m["tr_time"]})
    else:
        for lbl, events in espn.items():
            for e in sorted(events, key=lambda x: x.get("tr_time", "")):
                detail = str(e.get("status_detail", "")).lower()
                if e.get("tr_date") != day_key or any(w in detail for w in _NOT_PLAYED):
                    continue
                if e.get("state") != "post":
                    pending += 1
                    continue
                if not (str(e["home_score"]).isdigit() and str(e["away_score"]).isdigit()):
                    continue
                groups.setdefault(lbl, []).append({
                    "home": e["home"], "away": e["away"], "home_score": e["home_score"], "away_score": e["away_score"],
                    "goals": full_goals(goals_fn(e), e["home_score"], e["away_score"]),
                    "note": "Penaltılarla bitti" if "pen" in detail else "",
                    "home_logo": e.get("home_logo", ""), "away_logo": e.get("away_logo", ""), "time": e.get("tr_time", "")})
    for ms in groups.values():
        ms.sort(key=lambda x: (0 if is_big4(f"{x['home']} {x['away']}") else 1, x["time"]))
    return groups, pending


def summary_line(sections: list) -> str:
    n = sum(len(ms) for _t, ms in sections)
    kind = "lig ve kupa" if any("KUPA" in t for t, _ms in sections) else "lig"
    return f"{n} maç" + (f"  •  {len(sections)} {kind}" if len(sections) > 1 else f"  •  {sections[0][0]}")


# Basketbol programı bazı kulüpleri aksansız verir (30.12.2026: "Bayern Munich 72-74 Besiktas")
_TR_NAMES = {"Besiktas": "Beşiktaş", "Bayern Munich": "Bayern Münih", "Fenerbahce": "Fenerbahçe"}
_TAGS = {"SÜPER LİG": "#süperlig", "PREMIER LİG": "#premierleague", "LALİGA": "#laliga", "LA LİGA": "#laliga",
         "SERİE A": "#seriea", "BUNDESLİGA": "#bundesliga", "EUROLEAGUE": "#euroleague", "NBA": "#nba"}


def hashtags(sections: list) -> str:
    """Yalnız listede olan liglerin etiketi (30.12.2026: La Liga maçı yokken #laliga)."""
    return " ".join(["#maçsonuçları"] + [_TAGS[t] for t, _ms in sections if t in _TAGS][:4])


def caption_lines(sections: list, max_chars: int = 1500) -> str:
    """Lig lig bütün skorlar; açıklama sınırına sığmayan maçlar kesilmez, sayısı yazılır (hepsi kartlarda)."""
    out, used, left = [], 0, 0
    for title, ms in sections:
        block = []
        for m in ms:
            pen = re.search(r"(\d+-\d+)$", m.get("note") or "")
            line = f"{_TR_NAMES.get(m['home'], m['home'])} {m['home_score']}-{m['away_score']} {_TR_NAMES.get(m['away'], m['away'])}" + (f" (pen. {pen.group(1)})" if pen else "")
            if left or used + len(line) + len(title) + 3 > max_chars:
                left += 1
                continue
            used += len(line) + 1
            block.append(line)
        if block:
            used += len(title) + 3
            out.append(f"{title}\n" + "\n".join(block))
    if left:
        out.append(f"Diğer {left} maçın sonucu kartlarda.")
    return "\n\n".join(out)


# ---------------------------------------------------------------- çizim
def _single(img, top: int, bottom: int, title: str, m: dict, logo_fn) -> list:
    """Gecede tek maç: dev logolar, büyük skor, altında gol atanlar."""
    lines = tuple(sc._wrap_px(ImageDraw.Draw(img), sc._merge_scorers(m["goals"], side), sc._font(30), 470, 6)
                  for side in ("home", "away"))
    logos = tuple(logo_fn(m.get(f"{s}_logo")) if logo_fn and m.get(f"{s}_logo") else None for s in ("home", "away"))
    return tek_mac.draw(img, top, bottom, _TR_NAMES.get(m["home"], m["home"]), _TR_NAMES.get(m["away"], m["away"]),
                        f"{m['home_score']} - {m['away_score']}", m.get("note") or "Maç sonucu", chips=(title,),
                        lines=lines, logos=logos)

def _paste_logo(img, logo, cx: int, cy: int, size: int) -> None:
    lg = logo.convert("RGBA")
    d = ImageDraw.Draw(img)
    r = size // 2
    d.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=(235, 239, 245))  # koyu logo lacivert zeminde kaybolmasın
    lg.thumbnail((int(size * 0.72), int(size * 0.72)), Image.Resampling.LANCZOS)
    img.paste(lg, (cx - lg.width // 2, cy - lg.height // 2), lg)


def _row(img, d, m: dict, x0: int, x1: int, top: int, h: int, name_sz: int, score_sz: int, logo_fn, shade: bool,
         scorers: tuple = ((), ())) -> None:
    """Tek maç: [logo] ev  2 - 1  deplasman [logo], altında gol atanlar. h satırın toplam yüksekliği."""
    d.rounded_rectangle([(x0, top), (x1, top + h)], radius=16, fill=sc.CARD if shade else sc.CARD_ALT)
    hs, as_ = int(m["home_score"]), int(m["away_score"])
    pen = re.search(r"(\d+)-(\d+)$", m.get("note") or "")
    home_ok = hs > as_ or (hs == as_ and (not pen or int(pen.group(1)) > int(pen.group(2))))
    away_ok = as_ > hs or (hs == as_ and (not pen or int(pen.group(2)) > int(pen.group(1))))
    n_lines = max(len(scorers[0]), len(scorers[1]))
    extra = n_lines * 28 + (8 if n_lines else 0) + (26 if m.get("note") else 0)
    cy = top + (h - extra) // 2
    mid = (x0 + x1) // 2
    ls = int(name_sz * 1.55)
    hl = logo_fn(m.get("home_logo")) if logo_fn and m.get("home_logo") else None
    al = logo_fn(m.get("away_logo")) if logo_fn and m.get("away_logo") else None
    pad = 16
    hx, ax = x0 + pad, x1 - pad
    if (hl is None) != (al is None):  # yalnız birinin logosu varsa diğerine baş harfli disk: satır dengesi bozulmasın
        hl, al = (lg if lg is not None else takim_logo.initials_logo(m[k]) for lg, k in ((hl, "home"), (al, "away")))
    if hl is not None and al is not None:
        _paste_logo(img, hl, hx + ls // 2, cy, ls)
        _paste_logo(img, al, ax - ls // 2, cy, ls)
        hx, ax = hx + ls + 12, ax - ls - 12
    sf = sc._font(score_sz, True)
    gap = int(score_sz * 0.42)
    half = gap + int(max(d.textlength(str(hs), font=sf), d.textlength(str(as_), font=sf))) + 14
    hn, hf = sc._fit(d, m["home"], name_sz, mid - half - hx)
    an, af = sc._fit(d, m["away"], name_sz, ax - mid - half)
    d.text((hx, cy), hn, font=hf, fill=sc.WHITE if home_ok else sc.MUTED, anchor="lm")
    d.text((ax, cy), an, font=af, fill=sc.WHITE if away_ok else sc.MUTED, anchor="rm")
    d.text((mid - gap, cy), str(hs), font=sf, fill=sc.WHITE if home_ok else sc.MUTED, anchor="rm")
    d.text((mid, cy - 2), "-", font=sf, fill=sc.DIM, anchor="mm")
    d.text((mid + gap, cy), str(as_), font=sf, fill=sc.WHITE if away_ok else sc.MUTED, anchor="lm")
    y = cy + max(ls, score_sz) // 2 + 6
    if m.get("note"):
        d.text((mid, y), m["note"], font=sc._font(20, True), fill=sc.GOLD, anchor="mt")
        y += 26
    f_sc = sc._font(21)
    for j, line in enumerate(scorers[0]):
        d.text((x0 + pad, y + j * 28), line, font=f_sc, fill=sc.MUTED, anchor="la")
    for j, line in enumerate(scorers[1]):
        d.text((x1 - pad, y + j * 28), line, font=f_sc, fill=sc.MUTED, anchor="ra")


def _league_header(d, title: str, x0: int, x1: int, y: int, size: int) -> None:
    f = sc._font(size, True)
    d.rounded_rectangle([(x0, y), (x0 + 8, y + size + 6)], radius=4, fill=ACCENT)
    txt, f = sc._fit(d, title, size, x1 - x0 - 24)
    d.text((x0 + 20, y + (size + 6) // 2), txt, font=f, fill=readable_on_dark(sc.GOLD), anchor="lm")
    x = int(x0 + 36 + d.textlength(txt, font=f))
    if x < x1:
        d.line([(x, y + (size + 6) // 2), (x1, y + (size + 6) // 2)], fill=sc.LINE, width=2)


HEAD_H, ROW_GAP = 48, 12


def _measure(sections: list, with_goals: bool) -> list:
    """[(başlık, [(maç, golcü satırları, yükseklik)])]"""
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f = sc._font(21)
    out = []
    for title, ms in sections:
        rows = []
        for m in ms:
            hl, al = [], []
            if with_goals:
                hl = sc._wrap_px(probe, sc._merge_scorers(m["goals"], "home"), f, 440, 4)
                al = sc._wrap_px(probe, sc._merge_scorers(m["goals"], "away"), f, 440, 4)
            n = max(len(hl), len(al))
            rows.append((m, (hl, al), 76 + (n * 28 + 8 if n else 0) + (26 if m.get("note") else 0)))
        out.append((title, rows))
    return out


def _paginate(measured: list, cap: int) -> list:
    """Sayfalar: [[(başlık, satırlar)]]. Lig mümkünse bölünmez; sayfanın yarısından çoğu boş kalacaksa bölünür.
    Bölünen ligde sayfada en az 2 maç kalır (tek satırlık artık sayfa olmasın)."""
    pages, cur, used = [], [], 0

    def size(rows):
        return HEAD_H + sum(r[2] + ROW_GAP for r in rows)

    for title, rows in measured:
        rows = list(rows)
        if used and used + size(rows) > cap and used > cap * 0.5:
            pages.append(cur)
            cur, used = [], 0
        while rows:
            take, h = 0, used + HEAD_H
            while take < len(rows) and h + rows[take][2] <= cap:
                h += rows[take][2] + ROW_GAP
                take += 1
            if 0 < take < len(rows) and len(rows) - take == 1 and take > 2:
                take -= 1
            if take == 0 or (take == 1 and len(rows) > 1 and cur):
                if cur:
                    pages.append(cur)
                    cur, used = [], 0
                    continue
                take = 1
            part, rows = rows[:take], rows[take:]
            cur.append((title, part))
            used += size(part)
            if rows:
                pages.append(cur)
                cur, used = [], 0
    if cur:
        pages.append(cur)
    return pages


def build_cards(sections: list, out_prefix: str, label: str, logo_fn=None, max_slides: int = MAX_SLIDES) -> list[Path]:
    """sections: [(lig başlığı, [maç])] öncelik sırasıyla. 1080x1350 kartlar; az maçta tek kart. max_slides aşılırsa önce
    gol atanlar bırakılır; o da yetmezse sondaki (en düşük öncelikli) sayfalar düşer ve loga yazılır."""
    y_start, y_end = 290, H - 130
    cap = y_end - y_start
    pages = _paginate(_measure(sections, True), cap)
    if len(pages) > max_slides:
        pages = _paginate(_measure(sections, False), cap)
    if len(pages) > max_slides:
        print(f"::warning::Gecenin sonuçları {len(pages)} slayta sığıyor; ilk {max_slides} slayt yayınlanıyor.")
        pages = pages[:max_slides]
    paths = []
    for pi, page in enumerate(pages):
        sub = summary_line(sections) + (f"  •  {pi + 1}/{len(pages)}" if len(pages) > 1 else "")
        img, d, _y = sc._base(ACCENT, "MAÇ SONUÇLARI", label, "GECENİN SONUÇLARI", sub)
        if sum(len(ms) for _t, ms in sections) == 1:
            boxes = _single(img, y_start, y_end, page[0][0], page[0][1][0][0], logo_fn)
            d, page = ImageDraw.Draw(img), []
        n = sum(len(rows) for _t, rows in page)
        used = sum(HEAD_H + sum(r[2] + ROW_GAP for r in rows) for _t, rows in page)
        pad = max(0, min(70, (cap - used) // max(1, n)))           # az maçta satırlar büyür
        k = 1 + pad / 170
        y = y_start + max(0, (cap - used - pad * n) // 2)          # kalan boşluk üste ve alta eşit
        i = 0
        if page:
            boxes = []
        for title, rows in page:
            _league_header(d, title, 64, W - 64, y, 28)
            boxes.append((64, y, W - 63, y + HEAD_H))
            y += HEAD_H
            for m, scorers, h in rows:
                boxes.append((64, y, W - 63, y + h + pad + 1))
                _row(img, d, m, 64, W - 64, y, h + pad, int(30 * k), int(44 * k), logo_fn, i % 2 == 0, scorers)
                y += h + pad + ROW_GAP
                i += 1
        sc._footer(d, ACCENT, "")
        p = Path(f"{out_prefix}_{pi}.jpg")
        img.save(p, format="JPEG", comment=kart_anim.comment(boxes), **kalite.JPEG)
        paths.append(p)
    return paths


def _split_columns(sections: list, cost) -> list:
    """Bölümleri iki sütuna yaklaşık eşit böler; lig ortadan bölünebilir (başlık ikinci sütunda yinelenir)."""
    total = sum(cost(ms) for _t, ms in sections)
    left, right, used = [], [], 0.0
    for title, ms in sections:
        c = cost(ms)
        if right or used >= total / 2:
            right.append((title, ms))
        elif used + c <= total / 2 + 1.2:
            left.append((title, ms))
            used += c
        else:
            n = max(0, min(len(ms), round(total / 2 - used - cost([]))))
            if n:
                left.append((title, ms[:n]))
            if ms[n:]:
                right.append((title, ms[n:]))
            used = total
    return [left, right]


def build_story(sections: list, out_path: Path, label: str, logo_fn=None, post_live: bool = False,
                leftover: list | None = None) -> int:
    """Bütün sonuçlar tek 1080x1920 Story'de; 12 maçtan sonra iki sütun. Dönen: karta sığmayan maç sayısı.
    Sığmayanlar leftover listesine [(lig başlığı, [maç])] olarak eklenir: çağıran onları 2. Story yapar.
    post_live: yalnız bu turda gerçekten yayınlanan gönderiye yönlendirir."""
    Hh = 1920
    img = Image.new("RGB", (W, Hh), sc.BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(Hh):
        t = y / Hh
        d.line([(0, y), (W, y)], fill=tuple(int(sc.BG_TOP[i] * (1 - t) + sc.BG_BOTTOM[i] * t) for i in range(3)))
    d.rectangle([(0, 0), (W, 10)], fill=ACCENT)
    hy = 200  # üstte hesap satırı, altta yanıt kutusu var
    fb = sc._font(28, True)
    bw = int(d.textlength("MAÇ SONUÇLARI", font=fb)) + 64
    d.rounded_rectangle([(64, hy), (64 + bw, hy + 56)], radius=28, fill=ACCENT)
    d.text((64 + bw // 2, hy + 28), "MAÇ SONUÇLARI", font=fb, fill=text_on(ACCENT), anchor="mm")
    d.text((64 + bw + 22, hy + 28), label, font=sc._font(28), fill=sc.MUTED, anchor="lm")
    d.text((64, hy + 84), "GECENİN SONUÇLARI", font=sc._font(56, True), fill=sc.WHITE)
    d.text((64, hy + 160), summary_line(sections), font=sc._font(28, True), fill=readable_on_dark(ACCENT))
    d.line([(64, hy + 208), (W - 64, hy + 208)], fill=sc.LINE, width=2)
    d.line([(64, hy + 208), (200, hy + 208)], fill=ACCENT, width=4)

    footer_top = Hh - 300
    top, bot = hy + 232, footer_top - (64 if post_live else 24)
    total = sum(len(ms) for _t, ms in sections)
    two = total > 12
    head = 0.8                                       # lig başlığı, satır yüksekliği cinsinden

    def cost(ms):
        return head + len(ms) + 0.22 * sum(1 for m in ms if m.get("note"))

    min_h = 44
    shown, hidden = [(t, list(ms)) for t, ms in sections], 0
    while True:
        cols = _split_columns(shown, cost) if two else [shown]
        units = max(sum(cost(ms) for _t, ms in c) for c in cols if c)
        row_h = min(130, (bot - top) / units)
        if row_h >= min_h or sum(len(ms) for _t, ms in shown) <= 1:
            break
        title, last = shown[-1][0], shown[-1][1].pop()  # en düşük öncelikli ligin son maçı
        if leftover is not None:
            if leftover and leftover[0][0] == title:
                leftover[0][1].insert(0, last)
            else:
                leftover.insert(0, (title, [last]))
        hidden += 1
        shown = [s for s in shown if s[1]]
    xs = [(64, W // 2 - 10), (W // 2 + 10, W - 64)] if two else [(64, W - 64)]
    if total == 1:
        _single(img, top, bot, shown[0][0], shown[0][1][0], logo_fn)
        d, cols = ImageDraw.Draw(img), []
    name_sz = int(min(24, row_h * 0.46)) if two else int(min(36, row_h * 0.36))
    score_sz = int(min(32, row_h * 0.56)) if two else int(min(52, row_h * 0.5))
    y_off = max(0, int((bot - top - units * row_h) / 2))
    for (x0, x1), col in zip(xs, cols):
        y, i = float(top + y_off), 0
        for title, ms in col:
            hs = int(min(26 if two else 30, row_h * 0.46))
            _league_header(d, title, x0, x1, int(y + row_h * head * 0.5 - hs / 2), hs)
            y += row_h * head
            for m in ms:
                h = row_h * (1.22 if m.get("note") else 1)
                mm = dict(m, note="") if two else m
                gap = 6 if two else 10
                _row(img, d, mm, x0, x1, int(y), int(h) - gap, name_sz, score_sz, None if two else logo_fn, i % 2 == 0)
                if two and m.get("note"):            # dar sütunda penaltı skoru satırın altına küçük yazılır
                    d.text(((x0 + x1) // 2, int(y + h) - gap - 3), m["note"].replace("Penaltılar:", "Pen."),
                           font=sc._font(15, True), fill=sc.GOLD, anchor="mb")
                y += h
                i += 1
    if post_live:
        d.text((W // 2, footer_top - 30), "Tamamı profildeki son gönderide", font=sc._font(28), fill=sc.MUTED, anchor="mm")
    if hidden:
        d.text((W - 64, footer_top + 49), "Devamı sıradaki Story'de", font=sc._font(24), fill=sc.MUTED, anchor="rm")
    img.save(out_path, format="JPEG", **kalite.JPEG)
    return hidden
