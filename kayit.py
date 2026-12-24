"""Telegram bildirimleri yerine repodaki kayıt (furkan 24.12.2026: Telegram'a bakmıyor, bildirimleri kapalı).

yaz() notu önce izlenmeyen .bildirim_bekleyen.jsonl dosyasına ekler; iş akışının son adımı
(.github/scripts/kayit_gonder.sh) bunları main'deki bildirim_kaydi.jsonl'a taşır. Sabah denetimi oradan okur.
İki repoda aynı dosya. Repo herkese açık: anahtar/token maskelenir. Hata turu düşürmez."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import dry_run

PENDING = Path(__file__).resolve().parent / ".bildirim_bekleyen.jsonl"
MAX_LEN = 1500
TR = timezone(timedelta(hours=3))


def _mask(text: str) -> str:
    for name, value in os.environ.items():
        if len(value) >= 8 and any(k in name for k in ("TOKEN", "KEY", "SECRET", "PAT", "WEBHOOK", "CHAT_ID")):
            text = text.replace(value, "<gizli>")
    return dry_run._SECRET_RE.sub(b"<gizli>", text.encode("utf-8")).decode("utf-8", "replace")


def yaz(metin: str, tur: str = "info") -> bool:
    """Not kaydedildiyse True. Deneme modunda yazmaz."""
    if os.environ.get("DRY_RUN", "0").strip() == "1":
        return False
    try:
        kayit = {"zaman": datetime.now(TR).strftime("%Y-%m-%d %H:%M"), "tur": tur, "metin": _mask(str(metin))[:MAX_LEN]}
        with PENDING.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"Bildirim kaydı yazılamadı: {type(exc).__name__}")
        return False
