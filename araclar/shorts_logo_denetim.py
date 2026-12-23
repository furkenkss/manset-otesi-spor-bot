"""Shorts içeriklerinde orijinal logosu bulunamayan takımları listeler (yayın yok). Deneme turunda çalışır."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import shorts_content as c  # noqa: E402
import shorts_generator as g  # noqa: E402
import shorts_logo  # noqa: E402
import shorts_oyun as o  # noqa: E402

missing = {}
for q in c.load_quiz_bank() or []:
    missing[f"quiz:{q['id']}"] = [n for n in q["clubs"] if shorts_logo.find(n) is None]
    names = [f"{x} basket" if q["basket"] else x for x in q["options"]]
    found = [shorts_logo.find(n) is not None for n in names]
    if any(found) and not all(found):
        missing[f"quiz:{q['id']}"] += [n for n, ok in zip(names, found) if not ok]
for p in o.load_careers():
    missing[f"kariyer:{p['id']}"] = [s[1] for s in p["stops"] if o.crest(s[1], 100) is None]
for name in list(g.CLUB_LOGO_URLS) + list(o.CLUBS):
    if shorts_logo.find(name) is None:
        missing[f"kulüp:{name}"] = [name]
bad = {k: v for k, v in missing.items() if v}
print(f"Logo denetimi: {len(missing) - len(bad)} içerik tam, {len(bad)} içerikte eksik")
for k, v in bad.items():
    print(f"  {k}: {', '.join(v)}")
