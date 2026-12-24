"""assets/yil_ozeti_2026.json üretir: dört büyüklerin 2026 takvim yılı Süper Lig ve Avrupa maçları (ESPN verisi).

Kullanım: python araclar/yil_ozeti_veri.py  (ağ ister). Gol listesi skorla tutmazsa golcü yazılmaz.
"""
import collections
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tr_names  # noqa: E402

B = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
TEAMS = {"Galatasaray": "432", "Fenerbahçe": "436", "Beşiktaş": "1895", "Trabzonspor": "997"}
NAMES = {"Baris Alper Yilmaz": "Barış Alper Yılmaz", "Kerem Aktürkoglu": "Kerem Aktürkoğlu"}


def team_year(s: requests.Session, tid: str) -> dict:
    events = {}
    for season in (2025, 2026):
        r = s.get(B + f"all/teams/{tid}/schedule", params={"season": season}, timeout=30).json()
        for e in r.get("events", []):
            slug = (e.get("league") or {}).get("slug", "")
            done = e["competitions"][0]["status"]["type"].get("completed")
            if e["date"][:4] == "2026" and done and (slug == "tur.1" or slug.startswith("uefa")):
                events[e["id"]] = (slug, e)
    stats = {"lig": collections.Counter(), "avrupa": collections.Counter()}
    scorers, best, checked = collections.Counter(), None, True
    for i, (slug, e) in events.items():
        cs = e["competitions"][0]["competitors"]
        me = next(c for c in cs if c["team"]["id"] == tid)
        op = next(c for c in cs if c["team"]["id"] != tid)
        f, a = int(me["score"]["value"]), int(op["score"]["value"])
        c = stats["lig" if slug == "tur.1" else "avrupa"]
        c.update({"O": 1, "A": f, "Y": a, "G" if f > a else "B" if f == a else "M": 1})
        if slug != "tur.1":
            continue
        if best is None or (f - a, f) > (best[0] - best[1], best[0]):
            best = (f, a, tr_names.fix_team_name(op["team"]["displayName"]))
        n = 0
        for k in s.get(B + "tur.1/summary", params={"event": i}, timeout=30).json().get("keyEvents", []):
            if k.get("scoringPlay") and not k.get("shootout") and k.get("team", {}).get("id") == tid:
                n += 1
                p = k.get("participants") or []
                if p and "Own" not in k.get("type", {}).get("text", ""):
                    name = p[0]["athlete"]["displayName"]
                    scorers[NAMES.get(name, name)] += 1
        checked = checked and n == f
    top = scorers.most_common(2)
    return {"lig": {k: stats["lig"][k] for k in "OGBMAY"}, "avrupa": {k: stats["avrupa"][k] for k in "OGBMAY"},
            "golcu": {"ad": top[0][0], "gol": top[0][1]} if checked and top and (len(top) < 2 or top[0][1] > top[1][1]) else None,
            "farkli": {"skor": f"{best[0]}-{best[1]}", "rakip": best[2]}}


def main() -> None:
    s = requests.Session()
    teams = {name: team_year(s, tid) for name, tid in TEAMS.items()}
    st = s.get("https://site.api.espn.com/apis/v2/sports/soccer/tur.1/standings", params={"season": 2025}, timeout=30).json()
    champ = next(e["team"]["id"] for e in st["children"][0]["standings"]["entries"]
                 if any(x["name"] == "rank" and x.get("displayValue") == "1" for x in e["stats"]))
    for name, tid in TEAMS.items():
        teams[name]["sampiyon_2025_26"] = tid == champ
    out = Path(__file__).resolve().parent.parent / "assets" / "yil_ozeti_2026.json"
    out.write_text(json.dumps({"yil": 2026, "kaynak": "ESPN", "takimlar": teams}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
