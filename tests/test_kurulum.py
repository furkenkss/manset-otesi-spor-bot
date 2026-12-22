"""kurulum.sh: takılan indirme kesilip yeniden denenir (sahte sudo/apt-get/pip ile; gerçek kurulum yok)."""
import os
import subprocess
import tempfile
from pathlib import Path

BETIK = Path(__file__).resolve().parent.parent / ".github" / "scripts" / "kurulum.sh"


def calistir(takilan: int):
    """İlk `takilan` indirme denemesi takılır. (çıkış kodu, komut günlüğü, ayna dosyası) döner."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "ayna").write_text("http://azure.archive.ubuntu.com/ubuntu/\tpriority:1\nhttps://archive.ubuntu.com/ubuntu/\tpriority:2\n")
        sahte = {
            "sudo": 'exec "$@"',
            "apt-get": f'''echo "apt $*" >> {d}/log
case "$*" in *--download-only*) echo x >> {d}/say; [ $(wc -l < {d}/say) -le {takilan} ] && exec sleep 30;; esac
exit 0''',
            "pip": f'echo "pip $*" >> {d}/log',
        }
        for ad, govde in sahte.items():
            (d / ad).write_text("#!/usr/bin/env bash\n" + govde + "\n")
            (d / ad).chmod(0o755)
        # Süreleri kısaltılmış kopya: mantık aynı, test saniyeler sürer
        metin = BETIK.read_text(encoding="utf-8")
        for eski, yeni in (('indir "90"', 'indir "1"'), ('indir "120 150"', 'indir "1 1"')):
            assert metin.count(eski) == 1, eski
            metin = metin.replace(eski, yeni)
        (d / "k.sh").write_text(metin, encoding="utf-8")
        env = {**os.environ, "PATH": f"{d}:{os.environ['PATH']}", "APT_AYNA_DOSYASI": str(d / "ayna"), "KURULUM_BEKLE": "0"}
        kod = subprocess.run(["bash", str(d / "k.sh")], env=env, capture_output=True, timeout=60).returncode
        return kod, (d / "log").read_text(), (d / "ayna").read_text()


kod, log, ayna = calistir(0)
assert kod == 0 and log.count("--download-only") == 1 and "--no-download" in log and "pip install" in log and "azure" in ayna
kod, log, ayna = calistir(1)
assert kod == 0 and log.count("--download-only") == 2 and "--no-download" in log and "pip install" in log
assert "azure" not in ayna and "archive.ubuntu.com" in ayna, "takılınca ana sunucuya geçer"
kod, log, ayna = calistir(9)
assert "ONEK=sudo dene" in BETIK.read_text(encoding="utf-8"), "timeout sudo'nun içinde olmalı; dışında root sürecini kesemez"
assert kod == 1 and log.count("--download-only") == 3 and "--no-download" not in log and "pip" not in log, "hep takılırsa bot başlamaz"
print("TÜM TESTLER GEÇTİ")
