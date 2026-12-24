""""2026'da takımın" Reels'i: dört büyüklerin yıl özeti (kullanıcı isteği 24.12.2026). Bir kez, bir Reels turunun yerine.

Sayılar `assets/yil_ozeti_2026.json`'dan (araclar/yil_ozeti_veri.py, ESPN): 2026 takvim yılında oynanan Süper Lig ve
Avrupa maçları. Kupa maçları veri dışında, bu yüzden kartta ve açıklamada "Süper Lig" diye yazar.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

STATE_KEY = "yil_ozeti"
DATA_FILE = Path(__file__).resolve().parent / "assets" / "yil_ozeti_2026.json"
# Yıl bitmeden, akşam serileriyle çakışmayan gündüz turlarında
FIRST, LAST = datetime(2026, 12, 28, 11), datetime(2026, 12, 31, 19)
HOURS = range(11, 19)
MAX_TRIES = 3


def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    return (FIRST <= now_tr.replace(tzinfo=None) <= LAST and now_tr.hour in HOURS and not st.get("done")
            and int(st.get("tries", 0)) < MAX_TRIES)


def note_try(data: dict) -> None:
    st = data.setdefault(STATE_KEY, {})
    st["tries"] = int(st.get("tries", 0)) + 1


def mark_done(data: dict, now_tr: datetime) -> None:
    data.setdefault(STATE_KEY, {})["done"] = now_tr.isoformat()


def content(logo_fn, path: Path = DATA_FILE) -> dict | None:
    """logo_fn(takım, boy) -> hazır logo diski ya da None. Logosu inmeyen takım varsa video yapılmaz."""
    teams = json.loads(path.read_text(encoding="utf-8"))["takimlar"]
    big_logos = {t: logo_fn(t, 140) for t in teams}
    small = {t: logo_fn(t, 66) for t in teams}
    if any(v is None for v in list(big_logos.values()) + list(small.values())):
        return None
    scenes = [{"kicker": "2026'DA", "big": "TAKIMIN", "head": "Süper Lig'de 2026 galibiyetleri",
               "rows": [(t, f"{d['lig']['G']} galibiyet", (small[t], None)) for t, d in teams.items()]}]
    lines = []
    for name, d in teams.items():
        lg, eu, top = d["lig"], d["avrupa"], d["golcu"]
        rows = [("Yediği gol", str(lg["Y"]))]
        if top:
            rows.append(("En golcü", f"{top['ad']} ({top['gol']})"))
        rows += [("En farklı galibiyet", f"{d['farkli']['skor']} {d['farkli']['rakip']}"),
                 ("Avrupa", f"{eu['G']}G {eu['B']}B {eu['M']}M")]
        champ = " 2025-26 şampiyonu." if d.get("sampiyon_2025_26") else ""
        scenes.append({"kicker": name.replace("i", "İ").upper(), "big": f"{lg['A']} GOL", "logo": big_logos[name],
                       "head": f"Süper Lig'de {lg['O']} maç: {lg['G']} galibiyet, {lg['B']} beraberlik, {lg['M']} mağlubiyet",
                       "rows": rows})
        lines.append(f"{name}: {lg['O']} maçta {lg['G']}G {lg['B']}B {lg['M']}M, {lg['A']} gol attı, {lg['Y']} gol yedi."
                     + champ + (f" En golcüsü {top['ad']} ({top['gol']})." if top else ""))
    caption = ("2026'da takımın: dört büyüklerin yıl özeti\n\n" + "\n\n".join(lines) +
               "\n\nRakamlar 2026 yılında oynanan Süper Lig maçlarıdır, Avrupa karnesi videoda.\n\n@mansetotesispor\n"
               "#Galatasaray #Fenerbahçe #Beşiktaş #Trabzonspor #SüperLig")
    return {"scenes": scenes, "caption": caption, "outro": "Takımının rakamları her hafta burada"}
