"""gonderi_sil: yalnız istenen gönderiler silinir, çizim Reels'i varsayılan kapalı."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "araclar")]
import ai_illustration  # noqa: E402
import facebook_reels as fb  # noqa: E402
import gonderi_sil  # noqa: E402

calls = []


def fake(step, method, url, **kw):
    calls.append((method, url.rsplit("/", 1)[-1]))
    return {"data": [{"id": "111", "shortcode": "AAA"}, {"id": "222", "shortcode": "BBB"}]}


fb._call = fake
fb.resolve_page = lambda tok, ig: ("P", "PT")
assert gonderi_sil.delete_instagram(["AAA", "YOK"], "t", "1")
assert gonderi_sil.delete_facebook(["999"], "t", "1")
assert [c for c in calls if c[0] == "DELETE"] == [("DELETE", "111"), ("DELETE", "999")]
calls.clear()
assert gonderi_sil.delete_instagram([], "t", "1") and gonderi_sil.delete_facebook([], "t", "1") and not calls

os.environ.update(CF_ACCOUNT_ID="a", CF_API_TOKEN="b")
os.environ.pop("AI_ILLUSTRATION", None)
assert not ai_illustration.enabled()
os.environ["AI_ILLUSTRATION"] = "1"
assert ai_illustration.enabled()
print("test_gonderi_sil: tamam")
