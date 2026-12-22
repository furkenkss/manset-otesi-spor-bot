"""GEÇİCİ (kupa_veri_testi.yml): Maçkolik JSON'undan Kupa maçlarının skor alanlarını özetler."""
import json
import sys

src, dst = sys.argv[1], sys.argv[2]
try:
    d = json.load(open(src, encoding="utf-8"))["data"]
    comps = {k: v.get("name") for k, v in (d.get("competitions") or {}).items()}
    out = []
    for m in (d.get("matches") or {}).values():
        if "Kupa" in str(comps.get(m.get("competitionId"))):
            out.append({"c": comps.get(m.get("competitionId")), "id": m.get("id"),
                        "home": (m.get("homeTeam") or {}).get("name"), "away": (m.get("awayTeam") or {}).get("name"),
                        "state": m.get("state"), "substate": m.get("substate"), "score": m.get("score"),
                        "keys": sorted(m.keys())})
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
except Exception as e:
    open(dst, "w").write(f"hata: {e}")
