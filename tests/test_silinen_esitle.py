"""silinen_esitle: Instagram'da silinen gönderinin kopyaları (sahte requests; ağ yok)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import account_guard  # noqa: E402
import silinen_esitle as se  # noqa: E402

NOW = 1_800_000_000.0


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


def err(code, sub=0, status=400):
    return Resp({"error": {"code": code, "error_subcode": sub, "message": "x"}}, status)


class Meta:
    """Sahte Graph + bildirim kaydı."""

    def __init__(self, n=8):
        self.media = {f"m{i}": {"id": f"m{i}", "caption": f"Haber {i} başlığı\n\n#spor", "timestamp": iso(NOW - 3600 * (i + 1)),
                                "permalink": f"https://i/{i}"} for i in range(n)}
        self.videos = {f"v{i}": {"id": f"v{i}", "description": f"Haber {i} başlığı\n\n#spor",
                                 "created_time": iso(NOW - 3600 * (i + 1) + 60)} for i in range(n)}
        self.deleted, self.sent = [], []
        self.list_error = self.account_error = self.media_error = self.story_error = None
        self.ghost = set()  # listede yok ama sorgulanınca duruyor (arşiv/gecikme)

    def request(self, method, url, params=None, **kw):
        path = url.split("/", 4)[-1]
        if method == "DELETE":
            if path.startswith("s") and self.story_error:
                return self.story_error
            self.deleted.append(path)
            return Resp({"success": True})
        if path == "IG/media":
            if self.list_error:
                return self.list_error
            return Resp({"data": [m for k, m in self.media.items() if k not in self.ghost]})
        if path == "IG":
            return self.account_error or Resp({"id": "IG"})
        if path == "me":
            return Resp({"id": "PAGE", "instagram_business_account": {"id": "IG"}})
        if path == "PAGE/videos":
            return Resp({"data": list(self.videos.values())})
        if self.media_error:
            return self.media_error
        return Resp({"id": path}) if path in self.media else err(100, 33)

    def note(self, text, tur="info"):
        self.sent.append(text)
        return True


class Base(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.meta = Meta()
        env = {"IG_USER_ID": "IG", "IG_ACCESS_TOKEN": "t", "FB_PAGE_TOKEN": "p", "TELEGRAM_BOT_TOKEN": "b",
               "TELEGRAM_CHAT_ID": "c", "DRY_RUN": "0", "SILINEN_ONAY": "0"}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(se, "STATE_FILE", d / "silinen.json"),
                  mock.patch.object(se, "POSTED_FILE", d / "posted.json"),
                  mock.patch.object(se.requests, "request", self.meta.request),
                  mock.patch.object(se.kayit, "yaz", self.meta.note)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(account_guard.bind, {}, None)
        self.run_once()  # ilk tur: yalnız kayıt

    def run_once(self, at=NOW):
        se.run(now=at, sleep_fn=lambda s: None)

    def state(self):
        return json.loads(se.STATE_FILE.read_text(encoding="utf-8"))


class Silme(Base):
    def test_ilk_tur_silmez(self):
        self.assertEqual(self.meta.deleted, [])
        self.assertEqual(len(self.state()["bilinen"]), 8)

    def test_silinen_gonderinin_facebook_kopyasi_silinir(self):
        del self.meta.media["m2"]
        self.run_once(NOW + 600)
        self.assertEqual(self.meta.deleted, ["v2"])
        self.assertIn("Haber 2", self.meta.sent[0])
        self.assertNotIn("m2", self.state()["bilinen"])
        self.run_once(NOW + 1200)
        self.assertEqual(self.meta.deleted, ["v2"])
        self.assertEqual(len(self.meta.sent), 1)

    def test_suphede_dokunmaz(self):
        cases = {
            "liste hatası": lambda m: setattr(m, "list_error", err(4, 2207051, 403)),
            "erişim kesik": lambda m: (m.media.pop("m2"), setattr(m, "media_error", err(100, 33)),
                                       setattr(m, "account_error", err(100, 33))),
            "sorgu limiti": lambda m: (m.media.pop("m2"), setattr(m, "media_error", err(4))),
            "listede yok ama duruyor": lambda m: m.ghost.add("m2"),
            "boş liste": lambda m: m.media.clear(),
        }
        for name, breaker in cases.items():
            with self.subTest(name):
                fresh = Meta()
                breaker(fresh)
                with mock.patch.object(se.requests, "request", fresh.request):
                    self.run_once(NOW + 600)
                self.assertEqual(fresh.deleted, [])
                self.assertIn("m2", self.state()["bilinen"])

    def test_dogrulanamayan_silinme_bir_kez_bildirilir(self):
        del self.meta.media["m2"]
        self.meta.media_error = err(100, 0)
        self.run_once(NOW + 600)
        self.run_once(NOW + 1200)
        self.assertEqual(self.meta.deleted, [])
        self.assertEqual(len(self.meta.sent), 1)
        self.assertIn("doğrulayamadım", self.meta.sent[0])

    def test_soguma_sirasinda_calismaz(self):
        se.POSTED_FILE.write_text(json.dumps({"account_guard": {"access_lost": {"active": True}, "policy_v2": True}}))
        del self.meta.media["m2"]
        self.run_once(NOW + 600)
        self.assertEqual(self.meta.deleted, [])

    def test_sigorta_ve_onay(self):
        for i in range(1, 7):
            del self.meta.media[f"m{i}"]
        self.run_once(NOW + 600)
        self.run_once(NOW + 1200)
        self.assertEqual(self.meta.deleted, [])
        self.assertEqual(len(self.meta.sent), 1)
        with mock.patch.dict(os.environ, {"SILINEN_ONAY": "1"}):
            self.run_once(NOW + 1800)
        self.assertEqual(sorted(self.meta.deleted), [f"v{i}" for i in range(1, 7)])

    def test_ayni_aciklama_yayindaysa_facebooka_dokunmaz(self):
        self.meta.media["m9"] = dict(self.meta.media["m2"], id="m9")
        self.run_once(NOW + 300)
        del self.meta.media["m2"]
        self.run_once(NOW + 900)
        self.assertEqual(self.meta.deleted, [])

    def test_story_aynasi_ve_izin_yoksa_uyari(self):
        se.POSTED_FILE.write_text(json.dumps({se.PAIR_KEY: [["m0", "s0", NOW]]}))
        del self.meta.media["m0"]
        self.meta.story_error = err(10)
        self.run_once(NOW + 600)
        self.assertEqual(self.meta.deleted, ["v0"])
        self.assertIn("elle sil", self.meta.sent[0])

    def test_youtube_kopyasi(self):
        key = se.caption_key(self.meta.media["m1"]["caption"])
        se.POSTED_FILE.write_text(json.dumps(
            {"youtube_mac_sonu": {"uploaded": {"mac": [NOW, "https://youtube.com/shorts/abc", key]}}}))
        del self.meta.media["m1"]
        with mock.patch.object(se, "delete_youtube", return_value="") as yt:
            self.run_once(NOW + 600)
        yt.assert_called_once_with("abc")

    def test_deneme_modu_silmez_kaydetmez(self):
        before = se.STATE_FILE.read_text()
        del self.meta.media["m2"]
        with mock.patch.dict(os.environ, {"DRY_RUN": "1"}):
            self.run_once(NOW + 600)
        self.assertEqual(self.meta.deleted, [])
        self.assertEqual(self.meta.sent, [])
        self.assertEqual(se.STATE_FILE.read_text(), before)


class Eslestirme(unittest.TestCase):
    def test_tek_akis_gonderisinde_story_eslenir(self):
        data = {}
        with mock.patch.object(se, "_published", []):
            se.note_publish("feed", "1")
            se.note_publish("story", "2")
            se.add_pairs(data)
            se.add_pairs(data)
            self.assertEqual([p[:2] for p in data[se.PAIR_KEY]], [["1", "2"]])
            se.note_publish("feed", "3")
            se.add_pairs(data)
            self.assertEqual(data[se.PAIR_KEY], [])


class Kapali(unittest.TestCase):
    def test_izin_olmadan_calismaz(self):
        env = {k: v for k, v in os.environ.items() if k != "SILINEN_SIL"}
        env.update({"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "x", "SILINEN_ONAY": "1"})
        out = subprocess.run([sys.executable, se.__file__], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0)
        self.assertIn("kapalı", out.stdout)


if __name__ == "__main__":
    unittest.main()
