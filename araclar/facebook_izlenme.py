"""Facebook sayfasındaki videoların izlenmelerini listeler (yalnız GET, paylaşım yapmaz).
Actions kaydı herkese açık: yalnız sayfanın herkese açık video bilgisi yazılır, token yazılmaz."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import facebook_reels as fb  # noqa: E402

FIELDS = "id,created_time,length,views,description,likes.limit(0).summary(true),comments.limit(0).summary(true)"


def ig_dokum() -> None:
    """GEÇİCİ: Instagram izlenme ölçümü (yalnız GET). İş bitince geri alınır."""
    import time
    import requests
    import bas_denetci as bd
    import insights_weekly as iw
    from graph_config import GRAPH_BASE
    token, uid = os.environ.get("IG_ACCESS_TOKEN", ""), os.environ.get("IG_USER_ID", "")
    posted = json.loads(Path("posted.json").read_text(encoding="utf-8"))
    if bd.meta_paused(posted, time.time()):
        print("IG: soğuma var, istek atılmadı")
        return
    r = requests.get(f"{GRAPH_BASE}/{uid}", params={"fields": "followers_count,media_count", "access_token": token}, timeout=30)
    print("IGHESAP", json.dumps(r.json(), ensure_ascii=False))
    url = f"{GRAPH_BASE}/{uid}/media"
    params = {"fields": "id,media_product_type,media_type,timestamp,caption,permalink,insights.metric(" + ",".join(iw.FULL_METRICS) + ")",
              "limit": 50, "access_token": token}
    for _ in range(4):
        r = requests.get(url, params=params, timeout=60)
        if r.status_code != 200:
            print("IG hata", r.status_code, (r.json().get("error") or {}).get("message", "")[:300])
            return
        body = r.json()
        for m in body.get("data") or []:
            print("IGM", json.dumps({"t": m.get("timestamp"), "k": iw._kind(m), "c": (m.get("caption") or "")[:90],
                                     "u": m.get("permalink"), **{n: iw._insight_val(m, n) for n in iw.FULL_METRICS}}, ensure_ascii=False))
        url, params = (body.get("paging") or {}).get("next"), None
        if not url:
            return


def main() -> int:
    try:
        ig_dokum()
    except Exception as exc:
        print(f"IG: {type(exc).__name__}")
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
