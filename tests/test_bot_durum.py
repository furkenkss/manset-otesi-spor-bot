"""Bot durum raporu testleri, ağ yok. Çalıştır: python3 tests/test_bot_durum.py"""
import json, os, shutil, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "araclar"))
import bot_durum as bd  # noqa: E402

WF = """on:
  schedule:
    - cron: '42 5 * * *'
    - cron: '33 6 * * *'
    - cron: '4 5 * * *'
    - cron: '56 */2 * * *'
jobs:
      run: |
            case "$C" in
              '42 5 * * *')
                echo "mode=reel" >> "$GITHUB_OUTPUT"; echo "title=REEL" >> "$GITHUB_OUTPUT" ;;
              '33 6 * * *')
                echo "mode=post" >> "$GITHUB_OUTPUT"; echo "title=POST" >> "$GITHUB_OUTPUT" ;;
              '56 */2 * * *')
                echo "mode=breaking" >> "$GITHUB_OUTPUT"; echo "title=SON DAKİKA TARAMASI" >> "$GITHUB_OUTPUT" ;;
"""

def T(s):
    return datetime.fromisoformat(s).timestamp()


class Durum(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.repo = os.path.join(self.dir, "manset-otesi-bot", ".github", "workflows")
        os.makedirs(self.repo)
        Path(self.repo, "instagram_news_bot.yml").write_text(WF)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def yaz(self, guard, **ek):
        veri = {"account_guard": guard, **ek}
        Path(self.dir, "manset-otesi-bot", "posted.json").write_text(json.dumps(veri))

    def test_cron_modlari(self):
        s = bd.cron_slotlari(WF)
        self.assertIn((42, 5, "reel"), s)
        self.assertIn((4, 5, "story"), s)  # eşleşmeyen cron story
        self.assertEqual(sum(1 for x in s if x[2] == "breaking"), 12)

    def test_api_engeli_senden_ister(self):
        now = T("2026-12-21T14:00+03:00")
        self.yaz({"cooldown_until": now + 3600 * 20, "api_blocked_at": now - 3600,
                  "cooldown_reason": "Meta uygulama API erişimi engellendi (code 200/5258005)", "log": []})
        d = bd.bot_durumu("haber", self.dir, now)
        self.assertEqual(d["kod"], "api_engeli")
        self.assertIn("IG_ACCESS_TOKEN", d["senden_gereken"])
        self.assertEqual(d["siradaki"], [])

    def test_erisim_kesintisi(self):
        now = T("2026-12-22T13:00+03:00")
        self.yaz({"access_lost": {"active": True, "since": now - 3600}, "log": []})
        d = bd.bot_durumu("haber", self.dir, now)
        self.assertEqual(d["kod"], "erisim_yok")
        self.assertIn("IG_ACCESS_TOKEN", d["senden_gereken"])
        self.assertEqual(d["siradaki"], [])

    def test_soguma_ve_isinma(self):
        bitis = T("2026-12-21T15:16+03:00")
        g = {"cooldown_until": bitis, "cooldown_reason": "carousel_publish (hesap yayın kısıtı)",
             "cooldown_warmup": True, "log": [[T("2026-12-21T09:16+03:00"), "feed"]]}
        self.yaz(g)
        self.assertEqual(bd.bot_durumu("haber", self.dir, T("2026-12-21T12:00+03:00"))["kod"], "soguma")
        d = bd.bot_durumu("haber", self.dir, T("2026-12-21T15:20+03:00"))
        self.assertEqual(d["kod"], "isinma")

    def test_akis_duraklatma_post_atlanir(self):
        now = T("2026-12-22T08:00+03:00")
        self.yaz({"feed_pause_until": T("2026-12-22T10:00+03:00"), "log": []})
        d = bd.bot_durumu("haber", self.dir, now)
        self.assertEqual(d["kod"], "akis_duraklatma")
        self.assertNotIn("Post", [x["mod"] for x in d["siradaki"] if x["zaman"] < T("2026-12-22T10:00+03:00")])

    def test_gece_sessizligi(self):
        self.yaz({"log": []})
        d = bd.bot_durumu("haber", self.dir, T("2026-12-22T03:00+03:00"))
        self.assertEqual(d["kod"], "gece")
        self.assertGreaterEqual(d["siradaki"][0]["zaman"], T("2026-12-22T07:00+03:00"))


class Actions(unittest.TestCase):
    def test_deneme_ve_canli_ayrilir(self):
        runs = {"workflow_runs": [
            {"name": "Manşet Ötesi Haber Bot", "event": "workflow_dispatch", "created_at": "2026-12-21T09:42:00Z",
             "jobs_url": "J1", "html_url": "https://github.com/x/1"},
            {"name": "Manşet Ötesi Haber Bot", "event": "schedule", "created_at": "2026-12-21T10:00:00Z",
             "jobs_url": "J2", "html_url": "https://github.com/x/2", "path": ".github/workflows/instagram_news_bot.yml"},
            {"name": "ornek-cizim (gecici, yayinlamaz)", "event": "workflow_dispatch", "created_at": "2026-12-21T10:30:00Z",
             "jobs_url": "J3", "html_url": "https://github.com/x/3", "path": ".github/workflows/ornek_cizim.yml"}]}
        jobs = {
            "J1?per_page=10": {"jobs": [{"steps": [{"name": "Run News Bot", "conclusion": "failure"},
                                                   {"name": bd.DENEME_ADIMI, "conclusion": "success"}]}]},
            "J2?per_page=10": {"jobs": [{"steps": [{"name": "Run News Bot", "conclusion": "failure"},
                                                   {"name": bd.DENEME_ADIMI, "conclusion": "skipped"}]}]},
            "J3?per_page=10": {"jobs": [{"steps": [{"name": "Run python tools/ornek_cizim.py", "conclusion": "failure"}]}]}}
        def sahte(url, token="", timeout=20):
            return json.dumps(runs if "api.github.com" in url else jobs[url]).encode()
        eski, bd._http = bd._http, sahte
        try:
            h = bd.actions_hatalari("haber", T("2026-12-21T14:00+03:00"), "")
        finally:
            bd._http = eski
        self.assertTrue(h[0]["tur"].startswith("deneme"))
        self.assertEqual(h[1]["tur"], "canlı tur")
        self.assertEqual(h[1]["dusen_adim"], "Run News Bot")
        self.assertTrue(h[2]["tur"].startswith("yardımcı"))


if __name__ == "__main__":
    unittest.main()
