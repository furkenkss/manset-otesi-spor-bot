"""YouTube Shorts / TikTok videolarına eklenen TEK tespit cümlesi ve YouTube açıklama son satırı.

Cümle yalnız videoyu üreten verideki alanlardan kurallarla hesaplanır (Gemini yok, seslendirme yok); veri yetmiyorsa
boş döner. Cevabı gizli videolarda (quiz, kariyer, logo bilmece) cevabı ele vermez. Instagram Reels bu modülü
kullanmaz: sahneler cümleyi yalnız item["tespit"] doluysa çizer, onu da sadece Shorts/TikTok yolu doldurur.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime

FOOTER = "Her gün yeni video: kanala abone ol.\nDaha fazlası Instagram'da: @mansetotesispor"
# Süper Lig kulüpleri (logo bilmecesindeki adlarla)
_TURKISH = {"Galatasaray", "Fenerbahçe", "Beşiktaş", "Trabzonspor", "Başakşehir", "Samsunspor", "Göztepe", "Konyaspor",
            "Kasımpaşa", "Kocaelispor", "Çaykur Rizespor", "Gençlerbirliği", "Alanyaspor", "Gaziantep FK", "Eyüpspor"}


def with_footer(description: str, limit: int = 5000) -> str:
    """Açıklamanın sonuna Instagram satırını bir kez ekler; sınır aşılacaksa gövde kısaltılır."""
    body = (description or "").replace(FOOTER, "").rstrip()
    if not body:
        return FOOTER
    return f"{body[:limit - len(FOOTER) - 2].rstrip()}\n\n{FOOTER}"


def _career(item: dict) -> str:
    lands = [s[2] for s in item["stops"]]
    n, count = len(lands), Counter(lands)
    if len(count) == 1:
        return f"Yoldaki {n} durağın tamamı tek ülkede: {lands[0]}."
    if len(count) == n:
        return f"Yoldaki {n} durağın her biri ayrı ülkede."
    (top, k), (_, second) = count.most_common(2)
    if k > second:
        return f"Yoldaki {n} durak {len(count)} ülkede; en sık {top} ({k} durak)."
    return f"Yoldaki {n} durak {len(count)} farklı ülkeye yayılıyor."


def _sim(item: dict) -> str:
    """Yalnız gol sayısı ve ilk golün dakikası: kazananı söylemez."""
    import shorts_oyun as o
    _, events, _ = o.good_match(item["seed"])
    goals = [t for t, kind, _ in events if kind == "gol"]
    if not goals:
        return ""
    return f"Bu simülasyonda {len(goals)} gol var, ilki {min(90, int(90 * goals[0] / o.SIM_SEC))}. dakikada."


def _race(item: dict) -> str:
    n = item["rounds"]
    first, second = sorted((t["rows"][n][0] for t in item["teams"].values()), reverse=True)[:2]
    if first == second:
        return f"{n} maçın sonunda ilk iki takım puanca eşit."
    return f"{n} maçın sonunda ilk iki sıra arasında {first - second} puan var."


def _logoquiz(item: dict) -> str:
    n = sum(t in _TURKISH for t in item["teams"])
    return f"Bu dört armanın {n} tanesi Türk kulübüne ait." if 0 < n < 4 else ""


def _quiz(item: dict, now: datetime) -> str:
    """Soruda tek bir yıl geçiyorsa aradan geçen süre. Cevap sayı içeriyorsa ipucu olmasın diye cümle yok."""
    years = set(re.findall(r"(?<![\d/\-–])(?:19|20)\d\d(?![\d/\-–])", item["question"]))
    if len(years) != 1 or re.search(r"\d", item["options"][item["correct_index"]]):
        return ""
    year = int(years.pop())
    if now.year - year < 2:
        return ""
    return f"Sorudaki {year} yılından bu yana {now.year - year} yıl geçti."


def _comparison(item: dict) -> str:
    stats = {label: (a, b) for label, a, b in item["stats"]}
    (fa, fb), (aa, ab) = stats["Atılan gol"], stats["Yenilen gol"]
    left, right = fa - aa, fb - ab
    if left == right:
        return f"İki takımın gol averajı eşit: {left:+g}."
    return f"{item['left'] if left > right else item['right']} gol averajında {abs(left - right):g} gol önde."


def _match(item: dict) -> str:
    """Puan durumu maddesi varsa puan farkı, yoksa ESPN form dizisindeki galibiyet sayıları."""
    points = [int(x) for b in item.get("bullets", []) for x in re.findall(r"\((\d+) puan\)", b)]
    if len(points) == 2:
        diff = abs(points[0] - points[1])
        return f"İki takım arasında {diff} puan fark var." if diff else "İki takım puanca eşit."
    home, away = (str(f).replace(" ", "") for f in (item.get("form") or ("", "")))
    names = item.get("hook", "").split(" - ")
    if len(home) < 3 or len(home) != len(away) or len(names) != 2:
        return ""
    return f"Son {len(home)} maçta galibiyet: {names[0]} {home.count('G')}, {names[1]} {away.count('G')}."


def _history(item: dict, now: datetime) -> str:
    year = item.get("yil")
    if not year or now.year - int(year) < 2:
        return ""
    return f"{year} yılından bu yana tam {now.year - int(year)} yıl geçti." if item.get("badge") == "TARİHTE BUGÜN" \
        else f"{year} yılından bu yana {now.year - int(year)} yıl geçti."


def sentence(kind: str, item: dict, now: datetime) -> str:
    """kind: shorts_generator türü. Haberde (news) kurallarla hesaplanacak alan yok, cümle eklenmez."""
    rules = {
        "game": lambda: {"career": _career, "sim": _sim, "race": _race, "logoquiz": _logoquiz}[item["type"]](item),
        "quiz": lambda: _quiz(item, now),
        "comparison": lambda: _comparison(item),
        "match": lambda: _match(item),
        "history": lambda: _history(item, now),
    }
    try:
        return rules[kind]() if kind in rules else ""
    except Exception as exc:  # cümle üretilemezse video cümlesiz çıkar
        print(f"Tespit cümlesi atlandı ({kind}): {type(exc).__name__}")
        return ""


def match_end(home: str, away: str, home_score, away_score, goals: list) -> str:
    """Maç sonu videosunun YouTube açıklaması için. goals: [{minute, side: home|away}].
    Gol listesi skorla birebir tutmuyorsa (eksik golcü, seri penaltı, veri yok) cümle yok."""
    try:
        score = {"home": int(home_score), "away": int(away_score)}
        rows = []
        for g in goals or []:
            m = re.match(r"\s*(\d+)'?(?:\s*\+\s*(\d+))?", str(g.get("minute") or ""))
            if not m:
                return ""
            base, extra = int(m.group(1)), int(m.group(2) or 0)
            rows.append((base, extra, g["side"], f"{base}+{extra}" if extra else str(base)))
        rows.sort()
        if not rows or Counter(r[2] for r in rows) != Counter(score):
            return ""
        names = {"home": home, "away": away}
        winner = "" if score["home"] == score["away"] else max(score, key=score.get)
        run, behind = {"home": 0, "away": 0}, set()
        for _, _, side, _ in rows:
            run[side] += 1
            if run["home"] != run["away"]:
                behind.add("home" if run["home"] < run["away"] else "away")
        if winner and winner in behind:
            return f"{names[winner]} geriye düştüğü maçı kazandı."
        if not winner and len(behind) == 1:
            return f"{names[behind.pop()]} geriden gelip beraberliği yakaladı."
        if winner:  # rakibin toplam golünü geçtiği gol
            decisive = [r for r in rows if r[2] == winner][min(score.values())]
            if decisive[0] >= 85:
                return f"Galibiyet golü {decisive[3]}. dakikada geldi."
        if len(rows) >= 2 and rows[0][0] > 45:
            return "Gollerin tamamı ikinci yarıda geldi."
        return f"İlk gol {rows[0][3]}. dakikada geldi."
    except (KeyError, TypeError, ValueError):
        return ""
