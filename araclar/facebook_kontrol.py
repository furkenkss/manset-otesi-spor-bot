"""Facebook sayfa token'ı ve Instagram token'ı sağlık kontrolü. Yalnız okur (GET), hiçbir şey paylaşmaz.
Actions kaydı herkese açık olduğu için token, kimlik numarası ve ham hata gövdesi yazılmaz."""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import facebook_reels as fb  # noqa: E402

NEED_FB = ("pages_show_list", "pages_read_engagement", "pages_manage_posts")
NEED_IG = ("instagram_basic", "instagram_content_publish")
TSI = timezone(timedelta(hours=3))


def _date(ts) -> str:
    return datetime.fromtimestamp(int(ts), TSI).strftime("%d.%m.%Y %H:%M TSİ") if ts else "yok (süresiz)"


def debug(token: str, others: tuple) -> dict:
    """debug_token yanıtı. Token kendini sorgulayamıyorsa diğer token'larla dener."""
    last = None
    for access in (token, *others):
        if not access:
            continue
        try:
            return fb._call("token bilgisi", "GET", f"{fb.GRAPH_BASE}/debug_token",
                            params={"input_token": token, "access_token": access}).get("data") or {}
        except fb.FacebookError as exc:
            last = exc
    raise last or fb.FacebookError("token bilgisi", message="token yok")


def report(label: str, token: str, need: tuple, others: tuple) -> bool:
    if not token:
        print(f"{label}: GİRİLMEMİŞ")
        return False
    try:
        info = debug(token, others)
    except fb.FacebookError as exc:
        print(f"{label}: token bilgisi okunamadı (code {exc.code}/{exc.subcode})")
        return False
    scopes = set(info.get("scopes") or [])
    missing = [p for p in need if p not in scopes]
    print(f"{label}: geçerli={info.get('is_valid')} tür={info.get('type')} uygulama={info.get('application')}")
    print(f"  bitiş: {_date(info.get('expires_at'))} | veri erişimi bitişi: {_date(info.get('data_access_expires_at'))}")
    print(f"  izinler: {', '.join(sorted(scopes))}")
    print(f"  eksik izin: {', '.join(missing) or 'yok'}")
    return bool(info.get("is_valid")) and not missing


def main() -> int:
    page_tok = os.environ.get("FB_PAGE_TOKEN", "").strip()
    ig_tok = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    ig_id = os.environ.get("IG_USER_ID", "").strip()
    ok = report("FB_PAGE_TOKEN", page_tok, NEED_FB, (ig_tok,))
    if page_tok:
        try:
            page_id, real_tok = fb.resolve_page(page_tok, ig_id)
            name = fb._call("sayfa adı", "GET", f"{fb.GRAPH_BASE}/{page_id}",
                            params={"fields": "name", "access_token": real_tok}).get("name")
            print(f"Sayfa: {name} | Instagram hesabına bağlı: evet | doğrudan sayfa token'ı: {real_tok == page_tok}")
        except fb.FacebookError as exc:
            print(f"Sayfa: DOĞRULANAMADI (code {exc.code}/{exc.subcode}, adım: {exc.step})")
            ok = False
    ok = report("IG_ACCESS_TOKEN", ig_tok, NEED_IG, (page_tok,)) and ok
    try:
        quota = fb._call("Instagram", "GET", f"{fb.GRAPH_BASE}/{ig_id}/content_publishing_limit",
                         params={"fields": "quota_usage", "access_token": ig_tok}).get("data") or [{}]
        print(f"Instagram yayın erişimi: açık (son 24 saat kota kullanımı {quota[0].get('quota_usage')})")
    except fb.FacebookError as exc:
        print(f"Instagram yayın erişimi: KAPALI (code {exc.code}/{exc.subcode})")
        ok = False
    print("SONUÇ:", "tamam" if ok else "kontrol gerekli")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
