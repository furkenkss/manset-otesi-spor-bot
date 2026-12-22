"""media_host: aynı anda yükleyen çalışmalar birbirini düşürmemeli (22.12.2026, "cannot lock ref").
Geçici bare git deposu kullanır, ağa çıkmaz."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import media_host  # noqa: E402

LOCK_ERR = " ! [remote rejected] a -> media (cannot lock ref 'refs/heads/media': is at b but expected c)"


class MediaHostTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bare = self.root / "uzak.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.work = self._clone("ana")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.work)
        self.dosya = self.root / "reel.mp4"
        self.dosya.write_bytes(b"video")

    def _clone(self, ad):
        yol = self.root / ad
        subprocess.run(["git", "init", "-q", str(yol)], check=True)
        subprocess.run(["git", "-C", str(yol), "remote", "add", "origin", str(self.bare)], check=True)
        return yol

    def _dosyalar(self):
        out = subprocess.run(["git", "-C", str(self.bare), "ls-tree", "--name-only", "media"],
                             check=True, capture_output=True, text=True).stdout
        return out.split()

    def _hatali_push(self, kac, mesaj):
        gercek, sayac = media_host._git, {"push": 0}

        def sahte(*args, **kw):
            if args[0] == "push":
                sayac["push"] += 1
                if sayac["push"] <= kac:
                    raise subprocess.CalledProcessError(1, "git", stderr=mesaj)
            return gercek(*args, **kw)

        return mock.patch.object(media_host, "_git", sahte), sayac

    def test_dort_cakismadan_sonra_yine_yukler(self):
        yama, sayac = self._hatali_push(6, LOCK_ERR)
        with yama, mock.patch.object(media_host.time, "sleep"):
            url = media_host.publish_media(self.dosya, "x/y")
        self.assertEqual(sayac["push"], 7)
        self.assertEqual(self._dosyalar(), [url.rsplit("/", 1)[1]])

    def test_yetki_hatasi_uzun_uzun_denenmez(self):
        yama, sayac = self._hatali_push(99, "remote: Permission denied (403)")
        with yama, mock.patch.object(media_host.time, "sleep"):
            with self.assertRaises(RuntimeError):
                media_host.publish_media(self.dosya, "x/y")
        self.assertEqual(sayac["push"], 4)

    def test_surekli_cakismada_sonunda_hata_verir(self):
        yama, sayac = self._hatali_push(99, LOCK_ERR)
        with yama, mock.patch.object(media_host.time, "sleep"):
            with self.assertRaises(RuntimeError):
                media_host.publish_media(self.dosya, "x/y")
        self.assertEqual(sayac["push"], 15)

    def test_paralel_yuklemelerin_hepsi_dalda_kalir(self):
        kod = ("import sys; sys.path.insert(0, sys.argv[1]); import media_host; "
               "[media_host.publish_media(p, 'x/y') for p in sys.argv[2:]]")
        surecler = []
        for i in range(4):
            yollar = []
            for j in range(2):
                f = self.root / f"tur{i}-{j}.jpg"
                f.write_bytes(os.urandom(2000))
                yollar.append(str(f))
            surecler.append(subprocess.Popen(
                [sys.executable, "-c", kod, str(Path(media_host.__file__).parent), *yollar],
                cwd=self._clone(f"tur{i}"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
        for s in surecler:
            cikti, _ = s.communicate(timeout=150)
            self.assertEqual(s.returncode, 0, cikti)
        self.assertEqual({d.rsplit("-", 1)[0] for d in self._dosyalar()},
                         {f"tur{i}-{j}" for i in range(4) for j in range(2)})


if __name__ == "__main__":
    unittest.main()
