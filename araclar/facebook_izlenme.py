"""Facebook sayfasındaki videoların izlenmelerini listeler (yalnız GET, paylaşım yapmaz).
Actions kaydı herkese açık: yalnız sayfanın herkese açık video bilgisi yazılır, token yazılmaz."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import facebook_reels as fb  # noqa: E402

FIELDS = "id,created_time,length,views,description,likes.limit(0).summary(true),comments.limit(0).summary(true)"


def main() -> int:
    try:
        page_id, token = fb.resolve_page(os.environ.get("FB_PAGE_TOKEN", "").strip(),
                                         os.environ.get("IG_USER_ID", "").strip())
        info = fb._call("sayfa", "GET", f"{fb.GRAPH_BASE}/{page_id}",
                        params={"fields": "name,followers_count,fan_count", "access_token": token})
        print("SAYFA", json.dumps({k: info.get(k) for k in ("name", "followers_count", "fan_count")}, ensure_ascii=False))
        for edge in ("video_reels", "videos"):
            url, params, n, first = f"{fb.GRAPH_BASE}/{page_id}/{edge}", {"fields": FIELDS, "limit": 50, "access_token": token}, 0, None
            try:
                while url and n < 300:
                    body = fb._call(edge, "GET", url, params=params)
                    for v in body.get("data") or []:
                        first = first or v.get("id")
                        n += 1
                        print("VIDEO", json.dumps({
                            "edge": edge, "id": v.get("id"), "t": v.get("created_time"), "sn": v.get("length"),
                            "views": v.get("views"), "like": ((v.get("likes") or {}).get("summary") or {}).get("total_count"),
                            "yorum": ((v.get("comments") or {}).get("summary") or {}).get("total_count"),
                            "metin": (v.get("description") or "")[:120]}, ensure_ascii=False))
                    url, params = (body.get("paging") or {}).get("next"), None
            except fb.FacebookError as exc:
                print(f"{edge}: okunamadı (code {exc.code}/{exc.subcode})")
            print(f"{edge}: {n} video")
            if first:
                try:
                    data = fb._call("ölçüm", "GET", f"{fb.GRAPH_BASE}/{first}/video_insights",
                                    params={"access_token": token}).get("data") or []
                    print("ÖLÇÜM", json.dumps({d.get("name"): (d.get("values") or [{}])[0].get("value") for d in data}, ensure_ascii=False))
                except fb.FacebookError as exc:
                    print(f"ÖLÇÜM: okunamadı (code {exc.code}/{exc.subcode})")
    except fb.FacebookError as exc:
        print(f"Okunamadı: code {exc.code}/{exc.subcode}, adım: {exc.step}")
    return 0  # teşhis aracı: hata e-postası üretmesin


if __name__ == "__main__":
    sys.exit(main())
