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
    ig_dokum()
    return 0  # teşhis aracı: hata e-postası üretmesin


if __name__ == "__main__":
    pass


def ig_dokum():  # GEÇİCİ ölçüm, geri alınacak
    try:
        import time, requests, insights_weekly as iw, graph_config
        data = json.load(open("posted.json", encoding="utf-8"))
        if iw._cooling(data, time.time()):
            print("IG soğumada, istek yok"); return
        url = f"{graph_config.GRAPH_BASE}/{os.environ['IG_USER_ID']}/media"
        params = {"fields": "id,media_product_type,timestamp,caption,like_count,insights.metric(views,reach,saved,shares,ig_reels_avg_watch_time,reels_skip_rate)",
                  "limit": 50, "access_token": os.environ["IG_ACCESS_TOKEN"]}
        n = 0
        while url and n < 200:
            r = requests.get(url, params=params, timeout=30)
            if r.status_code != 200:
                print("IG hata", r.status_code, (r.json().get("error") or {}).get("code")); return
            b = r.json()
            for m in b.get("data") or []:
                n += 1
                ins = {i["name"]: i["values"][0]["value"] for i in (m.get("insights") or {}).get("data", [])}
                print("IGM", json.dumps({"id": m["id"], "p": m.get("media_product_type"), "t": m["timestamp"],
                                         "c": (m.get("caption") or "")[:400], "like": m.get("like_count"), **ins}, ensure_ascii=False))
            url, params = (b.get("paging") or {}).get("next"), None
    except Exception as exc:
        print("IG dökümü olmadı", type(exc).__name__)


if __name__ == "__main__":
    sys.exit(main())
