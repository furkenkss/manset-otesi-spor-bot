"""GEÇİCİ ölçüm: son 50 medyanın türü, erişimi ve ilk satırı. Tek GET, yalnız okur; iş bitince silinir."""
import os, sys
from pathlib import Path
import requests
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import insights_weekly as iw
from graph_config import GRAPH_BASE

media = iw.fetch_media(requests, GRAPH_BASE, os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], [3])
for m in media or []:
    v = lambda n: iw._insight_val(m, n)
    print("|".join(str(x) for x in (m.get("timestamp", "")[:16], iw._kind(m), v("reach"), v("views"),
          v("reels_skip_rate"), v("saved"), v("shares"), m.get("like_count"),
          iw.caption_category(m.get("caption") or ""), iw._first_line(m.get("caption") or ""))))
sys.exit(0 if media else 1)
