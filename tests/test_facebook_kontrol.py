"""araclar/facebook_kontrol.py: sahte Graph yanıtlarıyla. Çalıştır: python3 tests/test_facebook_kontrol.py"""
import contextlib, io, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "araclar"))
import facebook_kontrol as k  # noqa: E402

SCOPES = {"EAApage": list(k.NEED_FB), "EAAig": list(k.NEED_IG)}
state = {"linked": "42"}


class R:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


def fake(method, url, params=None, **kw):
    assert method == "GET"  # araç yalnız okur
    if url.endswith("/debug_token"):
        if params["access_token"] == "EAApage":  # sayfa token'ı sorgulayamıyor: diğer token'a düşmeli
            return R({"error": {"code": 100, "message": "EAApage"}}, 400)
        return R({"data": {"is_valid": True, "type": "PAGE", "application": "App", "expires_at": 0,
                           "scopes": SCOPES[params["input_token"]]}})
    if url.endswith("/content_publishing_limit"):
        return R({"data": [{"quota_usage": 3}]})
    return R({"id": "7", "name": "Sayfa", "instagram_business_account": {"id": state["linked"]}})


def run():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = k.main()
    assert "EAA" not in out.getvalue(), "token kayda yazıldı"
    return rc, out.getvalue()


k.fb.requests.request = fake
os.environ.update(FB_PAGE_TOKEN="EAApage", IG_ACCESS_TOKEN="EAAig", IG_USER_ID="42")
rc, out = run()
assert rc == 0 and "SONUÇ: tamam" in out and "süresiz" in out, out
state["linked"] = "99"
rc, out = run()
assert rc == 1 and "DOĞRULANAMADI" in out, out
state["linked"] = "42"
SCOPES["EAApage"].remove("pages_manage_posts")
rc, out = run()
assert rc == 1 and "eksik izin: pages_manage_posts" in out, out
print("test_facebook_kontrol: tümü geçti")
