"""Instagram'ın indireceği geçici medya (görsel/video) için GitHub Raw barındırma.

Eskiden her görsel/Reels `main` dalına commit ediliyordu (günde onlarca ikili dosya, repo sürekli
şişiyordu). Artık dosya `media` adlı ayrı bir dala, geçmişi olmayan TEK commit olarak force-push edilir;
`main` dalına ve çalışma ağacına dokunulmaz.

- Her yükleme benzersiz dosya adı alır (isim-<zaman>.uzantı) -> raw.githubusercontent önbelleği sorun olmaz.
- Başka bir çalışma (ör. elle tetiklenen paralel tur) aynı anda yüklüyorsa onun dosyası da korunur:
  son `keep_seconds` içindeki dosyalar yeni ağaca taşınır, çakışmada --force-with-lease ile yeniden denenir.
  Çakışma geçicidir (dalı o an başkası güncellemiştir): `conflict_attempts` kadar, rastgele beklemeyle denenir.
  Diğer hatalarda (yetki, ağ) sınır `attempts`.
- Eski dosyalar bir sonraki yüklemede dalın dışında kalır; dal tek commit olduğu için depo büyümez.
Not: raw URL yalnızca PUBLIC repolarda çalışır.
"""
import os
import random
import re
import subprocess
import time
from pathlib import Path

_TS_RE = re.compile(r"-(\d{10})\.[A-Za-z0-9]+$")
# Başka bir çalışma dalı bizden önce güncellediğinde git'in verdiği yanıtlar
_CONFLICT_MARKS = ("cannot lock ref", "stale info", "fetch first", "non-fast-forward")


def _git(*args, input_text=None, env=None) -> str:
    res = subprocess.run(
        ["git", *args],
        input=input_text,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return res.stdout.strip()


def publish_media(
    path: Path,
    repo: str,
    branch: str = "media",
    keep_seconds: int = 7200,
    remote: str = "origin",
    attempts: int = 4,
    conflict_attempts: int = 15,
) -> str:
    """Dosyayı `branch` dalına yayınlar ve raw URL'sini döner."""
    path = Path(path)
    if not repo:
        raise RuntimeError("GITHUB_REPOSITORY tanimli degil")
    if not path.exists():
        raise FileNotFoundError(str(path))

    now = int(time.time())
    name = f"{path.stem}-{now}{path.suffix}"
    env = dict(os.environ)
    env.update(
        GIT_AUTHOR_NAME="github-actions[bot]",
        GIT_AUTHOR_EMAIL="github-actions[bot]@users.noreply.github.com",
        GIT_COMMITTER_NAME="github-actions[bot]",
        GIT_COMMITTER_EMAIL="github-actions[bot]@users.noreply.github.com",
    )
    ref = f"refs/heads/{branch}"
    last_err = None
    other_errors = 0
    for attempt in range(1, conflict_attempts + 1):
        try:
            tip = ""
            kept = []
            try:
                _git("fetch", "--depth=1", remote, ref, env=env)
                tip = _git("rev-parse", "FETCH_HEAD", env=env)
                listing = _git("ls-tree", "FETCH_HEAD", env=env)
                for line in listing.splitlines():
                    meta, _, fname = line.partition("\t")
                    m = _TS_RE.search(fname)
                    if m and int(m.group(1)) >= now - keep_seconds and fname != name:
                        mode, _typ, sha = meta.split()
                        kept.append(f"{mode} blob {sha}\t{fname}")
            except subprocess.CalledProcessError:
                tip = ""  # dal henuz yok

            blob = _git("hash-object", "-w", str(path), env=env)
            entries = kept + [f"100644 blob {blob}\t{name}"]
            tree = _git("mktree", input_text="\n".join(entries) + "\n", env=env)
            commit = _git("commit-tree", tree, "-m", f"media: {name}", env=env)
            _git(
                "push",
                f"--force-with-lease={ref}:{tip}",
                remote,
                f"{commit}:{ref}",
                env=env,
            )
            return f"https://raw.githubusercontent.com/{repo}/{branch}/{name}"
        except subprocess.CalledProcessError as exc:
            full_err = exc.stderr or exc.stdout or str(exc)
            last_err = full_err[:300]
            if any(mark in full_err for mark in _CONFLICT_MARKS):
                print(f"media dalini ayni anda baska bir calisma guncelledi, yeniden deneniyor ({attempt}/{conflict_attempts})")
            else:
                other_errors += 1
                print(f"media dalina yukleme denemesi {other_errors}/{attempts} basarisiz: {last_err}")
                if other_errors >= attempts:
                    break
            if attempt < conflict_attempts:
                # Rastgele pay: ayni anda baslayan calismalar ayni ritimde tekrar tekrar carpismasin
                time.sleep(min(2 * attempt, 10) * random.uniform(0.4, 1.3))
    raise RuntimeError(f"media dalina yuklenemedi: {last_err}")
