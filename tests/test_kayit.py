"""Telegram yerine repodaki kayıt: python3 tests/test_kayit.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import kayit  # noqa: E402
import ops_plus  # noqa: E402

tmp = Path(tempfile.mkdtemp())
kayit.PENDING = tmp / "bekleyen.jsonl"
os.environ.update(TELEGRAM_BOT_TOKEN="123456:gizli-telegram-anahtari", TELEGRAM_CHAT_ID="42", DISCORD_WEBHOOK_URL="",
                  IG_ACCESS_TOKEN="EAAgizliinstagramanahtari123", DRY_RUN="0")


class Req:
    def post(self, *a, **k):
        raise AssertionError("Telegram'a istek atılmamalı")


assert ops_plus.send_ops_notification("Paylaşım engellendi", "Sebep: x EAAgizliinstagramanahtari123", "warn", Req())["sent"]
row = json.loads(kayit.PENDING.read_text(encoding="utf-8").splitlines()[-1])
assert row["tur"] == "warn" and "Paylaşım engellendi" in row["metin"] and "gizliinstagram" not in row["metin"]

os.environ["DRY_RUN"] = "1"
assert kayit.yaz("deneme") is False and len(kayit.PENDING.read_text(encoding="utf-8").splitlines()) == 1
os.environ["DRY_RUN"] = "0"


def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


# Son adım: notlar main'e eklenir; bu sırada main ilerlese ve çalışma ağacı kirli olsa da kaybolmaz
git(tmp, "init", "-q", "--bare", "-b", "main", "uzak.git")
for name in ("a", "b"):
    git(tmp, "clone", "-q", "uzak.git", name)
    git(tmp / name, "config", "user.name", "t")
    git(tmp / name, "config", "user.email", "t@t")
a, b = tmp / "a", tmp / "b"
(a / ".gitignore").write_text(".bildirim_bekleyen.jsonl\n.bildirim_yeni\n")
(a / "posted.json").write_text("{}")
git(a, "add", "."), git(a, "commit", "-qm", "ilk"), git(a, "push", "-q", "origin", "HEAD:main")
git(b, "pull", "-q", "origin", "main")
(a / "bildirim_kaydi.jsonl").write_text('{"metin": "eski"}\n')
git(a, "add", "."), git(a, "commit", "-qm", "baska tur"), git(a, "push", "-q", "origin", "HEAD:main")
(b / "posted.json").write_text('{"kirli": 1}')
(b / ".bildirim_bekleyen.jsonl").write_text('{"metin": "yeni"}\n')
subprocess.run(["bash", str(ROOT / ".github/scripts/kayit_gonder.sh")], cwd=b, check=True, capture_output=True)
git(a, "pull", "-q", "origin", "main")
assert (a / "bildirim_kaydi.jsonl").read_text().splitlines() == ['{"metin": "eski"}', '{"metin": "yeni"}']
assert (a / "posted.json").read_text() == "{}" and not (b / ".bildirim_bekleyen.jsonl").exists()
print("OK")
