"""YouTube kanalının bütün videolarının izlenme, beğeni ve yorum sayısı (yalnız okur). Elle: youtube_kontrol.yml mode=izlenme.

Her video için bir "YTM {json}" satırı, sonunda tür özeti. "İzlendi/kaydırıldı" oranı ve ortalama izleme süresi bu izinle
okunamaz (YouTube Analytics izni ister); onlar YouTube Studio'da görünür."""
import json
import re
import statistics as st
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import yt_uploader  # noqa: E402
from araclar.youtube_kapak import classify, uploads  # noqa: E402


def seconds(iso: str) -> int:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(v or 0) * k for v, k in zip(m.groups(), (3600, 60, 1))) if m else 0


def main() -> int:
    youtube = yt_uploader.client()
    problem = yt_uploader.check_channel(youtube)
    if problem:
        print(f"HATA: {problem}")
        return 1
    ch = youtube.channels().list(part="statistics,snippet", mine=True).execute()["items"][0]
    s = ch["statistics"]
    print("KANAL " + json.dumps({"acilis": ch["snippet"]["publishedAt"][:10], "abone": s.get("subscriberCount"),
                                 "toplam": s.get("viewCount"), "video": s.get("videoCount")}))
    ids, rows = [v for v, _ in uploads(youtube)], []
    for i in range(0, len(ids), 50):
        res = youtube.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            sn, x = v["snippet"], v.get("statistics", {})
            d = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            rows.append({"id": v["id"], "t": sn["publishedAt"], "yas_saat": round((datetime.now(timezone.utc) - d).total_seconds() / 3600),
                         "izlenme": int(x.get("viewCount", 0)), "begeni": int(x.get("likeCount", 0)), "yorum": int(x.get("commentCount", 0)),
                         "sn": seconds(v["contentDetails"].get("duration")), "durum": v["status"]["privacyStatus"],
                         "tur": classify(sn["title"])[0], "baslik": sn["title"]})
    for r in rows:
        print("YTM " + json.dumps(r, ensure_ascii=False))
    old = [r for r in rows if r["yas_saat"] >= 48]
    for kind in sorted({r["tur"] for r in old}):
        v = [r["izlenme"] for r in old if r["tur"] == kind]
        print(f"ÖZET {kind}: {len(v)} video, ortalama {sum(v) // len(v)}, ortanca {int(st.median(v))}, en çok {max(v)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
