"""Her oyun türünden birer örnek üretir ve denetler (yayın yok). Kullanım: python3 araclar/oyun_ornek.py ÇIKTI_DİZİNİ [tür ...]"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import shorts_content  # noqa: E402
import shorts_denetim  # noqa: E402
import shorts_generator  # noqa: E402
import shorts_oyun as o  # noqa: E402


def main(out: str, *kinds) -> None:
    folder, now, report = Path(out), datetime.now(shorts_content.TR_TZ), {}
    folder.mkdir(parents=True, exist_ok=True)
    for kind in kinds or o.GAMES:
        # Diğer türler az önce yapılmış sayılır, sıra istenen türe gelir
        item = o.pick_game([f"{k}:x" for k in o.GAMES if k != kind], now)
        if not item or item["type"] != kind:
            report[kind] = "içerik yok"
            continue
        video, meta = folder / f"{kind}.mp4", shorts_generator.build_meta("game", item)
        o.build(item, video)
        report[kind] = {"title": meta["title"], **shorts_denetim.audit(video, meta, item)}
    (folder / "rapor.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
