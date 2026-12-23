"""Yayınlanmış gönderileri siler (yalnız elle, kullanıcı isteğiyle; GERİ ALINAMAZ).

SIL_IG: virgüllü Instagram kısa kodları (instagram.com/reel/<kod>/). Meta `instagram_manage_contents` izni ister.
SIL_FB: virgüllü Facebook video kimlikleri (posted.json > facebook_reels.log).
Actions kaydı herkese açık olduğu için token, hesap kimliği ve ham hata gövdesi yazılmaz."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import facebook_reels as fb  # noqa: E402


def _list(name: str) -> list:
    return [x.strip() for x in os.environ.get(name, "").split(",") if x.strip()]


def delete_instagram(codes: list, token: str, ig_id: str) -> bool:
    if not codes:
        return True
    try:
        media = fb._call("gönderi listesi", "GET", f"{fb.GRAPH_BASE}/{ig_id}/media",
                         params={"fields": "id,shortcode", "limit": 100, "access_token": token}).get("data") or []
    except fb.FacebookError as exc:
        print(f"Instagram: gönderi listesi okunamadı (code {exc.code}/{exc.subcode})")
        return False
    ids = {m.get("shortcode"): m.get("id") for m in media}
    ok = True
    for code in codes:
        if not ids.get(code):
            print(f"Instagram {code}: son 100 gönderide yok (silinmiş olabilir)")
            continue
        try:
            fb._call("silme", "DELETE", f"{fb.GRAPH_BASE}/{ids[code]}", params={"access_token": token})
            print(f"Instagram {code}: SİLİNDİ")
        except fb.FacebookError as exc:
            print(f"Instagram {code}: silinemedi (code {exc.code}/{exc.subcode}); uygulamadan elle silinmeli")
            ok = False
    return ok


def delete_facebook(videos: list, page_token: str, ig_id: str) -> bool:
    if not videos:
        return True
    try:
        _page_id, token = fb.resolve_page(page_token, ig_id)
    except fb.FacebookError as exc:
        print(f"Facebook: sayfa bulunamadı (code {exc.code}/{exc.subcode})")
        return False
    ok = True
    for video in videos:
        try:
            fb._call("silme", "DELETE", f"{fb.GRAPH_BASE}/{video}", params={"access_token": token})
            print(f"Facebook {video}: SİLİNDİ")
        except fb.FacebookError as exc:
            print(f"Facebook {video}: silinemedi (code {exc.code}/{exc.subcode})")
            ok = False
    return ok


def main() -> int:
    ig_id = os.environ.get("IG_USER_ID", "").strip()
    ig_ok = delete_instagram(_list("SIL_IG"), os.environ.get("IG_ACCESS_TOKEN", "").strip(), ig_id)
    fb_ok = delete_facebook(_list("SIL_FB"), os.environ.get("FB_PAGE_TOKEN", "").strip(), ig_id)
    return 0 if ig_ok and fb_ok else 1


if __name__ == "__main__":
    sys.exit(main())
