"""Deneme çıktıları herkese açık media dalına gider: metin dosyalarındaki anahtarlar maskelenmeli."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dry_run  # noqa: E402

# Parça parça yazılır: test dosyasının kendisi sızıntı taramasına takılmasın
SAHTE = [
    "AIza" + "Sy" + "a" * 33,
    "gh" + "p_" + "b" * 36,
    "EA" + "A" + "c" * 60,
    "123456789" + ":" + "AA" + "d" * 33,
    "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "e" * 60,
    "https://graph.facebook.com/x?access_token=" + "f" * 40,
]


def kopyala(ad: str, veri: bytes) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        kaynak, hedef = Path(d) / ad, Path(d) / ("kopya-" + ad)
        kaynak.write_bytes(veri)
        dry_run._copy_redacted(kaynak, hedef)
        return hedef.read_bytes()


def main() -> None:
    for ad in ("kanal_x.html", "log.jsonl", "teshis.txt"):
        out = kopyala(ad, "\n".join(f'KEY:"{s}" devam' for s in SAHTE).encode()).decode()
        for s in SAHTE:
            gizli = s.rsplit("/", 1)[-1].rsplit("=", 1)[-1]
            assert gizli not in out, (ad, gizli[:8])
        assert out.count("<gizli>") == len(SAHTE) and "devam" in out
    normal = 'Galatasaray 2-1 kazandı. https://ornek.com/haber?id=12'.encode()
    assert kopyala("log.jsonl", normal) == normal
    ikili = b"\xff\xd8" + SAHTE[0].encode()
    assert kopyala("kart.jpg", ikili) == ikili  # görsel/video bayt bayt aynı kalır
    print("OK deneme çıktısı sır maskeleme")


if __name__ == "__main__":
    main()
