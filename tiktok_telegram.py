"""TikTok için günde üç video: haber dışı oyun videosunu üretir, TikTok ekranına sığdırır, Telegram'a yollar.

TikTok'a yüklemeyi furkan elle yapar (denetimsiz uygulamaların API yüklemesi herkese açık olmuyor); bu yüzden TikTok
şifresi/anahtarı YOK. İki mesaj gider: video ve kopyalanmaya hazır açıklama. İçerik `shorts_oyun.pick_game`'den gelir,
tekrar kilidi Shorts'tan ayrıdır (`.tiktok_history.json`). Göndermeden önce son mp4 ve açıklama Shorts Denetçisi'nden
(`shorts_denetim.audit`) geçer; hatalı video gitmez, başka içerikle yenisi üretilir.
Özgünlük (furkan 22.12.2026, 0 izlenme sonrası): TikTok videosunda kulüp logosu yok (`shorts_oyun.logos_off`), logo
bilmecesi TikTok'a gelmez, her videoya Türkçe spiker yorumu eklenir (`tiktok_ozgun`). Kullanım: python3 tiktok_telegram.py [--slot HHMM] [--dry-run DİZİN]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import shorts_content
import shorts_denetim
import shorts_oyun
import tiktok_ozgun

HISTORY_PATH = Path(__file__).with_name(".tiktok_history.json")
TR = timezone(timedelta(hours=3))
W, H = 1080, 1920
# furkan'ın telefonundan ölçüldü (iPhone, 22.12.2026), video pikseliyle: uzun ekran iki yanı 54 px kırpar, arama çubuğu
# y<225'i, profil/beğeni düğmeleri y>890'da x>905'i, hesap adı ve açıklama y>1605'i kapatır.
SAFE = {"left": 60, "right": 905, "top": 225, "bottom": 1605}
# Kaynakta içerik x 60-1020, y 80-1560 arasında; %86 küçültüp sol ortaya koyunca hepsi SAFE içine girer.
SCALE_W, SCALE_H, OFF_X, OFF_Y = 928, 1650, 24, 200
MAX_BYTES = 48 * 1024 * 1024  # Telegram Bot API sınırı 50 MB
MAX_TRIES = 3
MAX_TAGS = 5  # TikTok gönderi başına en çok 5 etiket kabul ediyor
# Logo bilmecesi başkasına ait armayı videonun konusu yapar; TikTok bunu özgün saymıyor (Bütünlük ve Özgünlük)
KINDS = tuple(k for k in shorts_oyun.GAMES if k != "logoquiz")
NO_VOICE_NOTE = "\nBu videoda yorum sesi yok: Gemini ses kotası dolmuştu."
VIDEO_NOTE = ("🎵 Yeni TikTok videon hazır. Açıklaması bir sonraki mesajda.\n"
              "Yüklerken TikTok'un kendi seslerinden birini ekleyip sesini kısık tutarsan dağıtıma yardım eder.")


def fit_for_tiktok(src, dst, still_edge: bool = False) -> str:
    """Videoyu küçültüp güvenli alana taşır; boşalan kenara en dıştaki piksel uzatılır, zemin geçişi kesintisiz görünür.
    still_edge: kenar ilk kareden alınır (simülasyonda ekrandan çıkan top kenarda çizgi gibi uzamasın)."""
    right, bottom = W - SCALE_W - OFF_X, H - SCALE_H - OFF_Y
    small = f"scale={SCALE_W}:{SCALE_H}:flags=lanczos"
    border = f"pad={W}:{H}:{OFF_X}:{OFF_Y},fillborders=left={OFF_X}:right={right}:top={OFF_Y}:bottom={bottom}:mode=smear"
    graph = f"[0:v]{small},{border}[v]"
    if still_edge:
        graph = (f"[0:v]{small},split[a][b];[a]trim=end_frame=1,{border}[edge];"
                 f"[edge][b]overlay={OFF_X}:{OFF_Y}:eof_action=repeat[v]")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", graph, "-map", "[v]", "-map", "0:a",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy",
                        "-movflags", "+faststart", str(dst)], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg hatası: {r.stderr[-300:]}")
    return str(dst)


def build_caption(item: dict, voiced: bool = False) -> str:
    """TikTok'a olduğu gibi yapıştırılacak açıklama. voiced: yapay zekâ seslendirmesi notu eklenir."""
    tags = []
    for tag in list(item.get("hashtags") or []) + ["#mansetotesispor"]:
        tag = "#" + re.sub(r"\W", "", tag)
        if len(tag) > 1 and tag.lower() not in [t.lower() for t in tags]:
            tags.append(tag)
    note = f"\n{tiktok_ozgun.AI_VOICE_NOTE}" if voiced else ""
    return f"{item['title']}\n\n{item['description']}\n{item['cta']} Yoruma yaz 👇{note}\n\n{' '.join(tags[:MAX_TAGS])}"


def _telegram(method: str, token: str, **kw) -> bool:
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", timeout=120, **kw)
        if r.status_code == 200:
            return True
        print(f"TikTok Telegram: {method} HTTP {r.status_code}")
    except Exception as exc:
        print(f"TikTok Telegram: {method} hatası ({str(exc).replace(token, '***')[:120]})")
    return False


def send(video, caption: str, note: str = VIDEO_NOTE) -> bool:
    """Video gittiyse True. Açıklama ayrı mesajdır: telefonda basılı tutup kopyalamak yeter."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("TikTok Telegram: bot anahtarı ya da sohbet kimliği yok.")
        return False
    if Path(video).stat().st_size > MAX_BYTES:
        print("TikTok Telegram: video 48 MB'tan büyük.")
        return False
    with open(video, "rb") as fh:
        ok = _telegram("sendVideo", token, files={"video": ("tiktok.mp4", fh, "video/mp4")},
                       data={"chat_id": chat, "supports_streaming": "true", "width": W, "height": H,
                             "caption": note})
    if ok and not (_telegram("sendMessage", token, data={"chat_id": chat, "text": caption})
                   or _telegram("sendMessage", token, data={"chat_id": chat, "text": caption})):
        print("::warning::TikTok açıklaması gönderilemedi, video gitti.")
    return ok


def slot_key(slot: str, now_utc: datetime) -> str:
    """Gece yarısını aşan gecikme önceki günün slotudur."""
    day = now_utc.date()
    if now_utc.strftime("%H%M") < slot:
        day -= timedelta(days=1)
    return f"slot:{day}:{slot}"


def make_checked(history: list, now_tr: datetime, video) -> tuple:
    """(içerik, açıklama, denetim, reddedilenler). İçerik kalmadıysa ya da hiçbiri geçmediyse içerik None döner."""
    skip, reasons = [], []
    for _ in range(MAX_TRIES):
        item = shorts_oyun.pick_game(history + skip, now_tr, kinds=KINDS)
        if not item:
            break
        caption = build_caption(item)
        print(f"TikTok videosu: {item['key']}")
        try:
            with tempfile.TemporaryDirectory(prefix="tiktok_") as tmp:
                with shorts_oyun.logos_off():
                    raw = shorts_oyun.build(item, Path(tmp) / "ham.mp4")
                voiced = tiktok_ozgun.add_voice(raw, item, Path(tmp) / "sesli.mp4")
                caption = build_caption(item, voiced)
                fit_for_tiktok(Path(tmp) / "sesli.mp4", video, still_edge=item["type"] == "sim")
            meta = {"kind": "game", "title": item["title"], "description": caption, "key": item["key"]}
            result = shorts_denetim.audit(video, meta, item, history)
        except Exception as exc:  # üretilemeyen tür günü düşürmesin, sıradakine geçilir
            result = {"ok": False, "issues": [f"üretilemedi: {type(exc).__name__} {str(exc)[:120]}"]}
        if result["ok"]:
            return item, caption, result, reasons
        reasons.append(f"{item['title']}: {'; '.join(result['issues'])}")
        skip.append(item["key"])
        Path(video).unlink(missing_ok=True)
    return None, "", {}, reasons


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    ap.add_argument("--dry-run", default="", help="Göndermez; video ve açıklamayı bu dizine yazar")
    ap.add_argument("--ornek", action="store_true",
                    help="Denemeyle birlikte: videoyu 'deneme örneği' notuyla Telegram'a da yollar, geçmişe yazmaz")
    ap.add_argument("--only", default="", choices=["", *KINDS], help="Denemede bu türden başla")
    args = ap.parse_args(argv)
    if args.slot and not re.fullmatch(r"([01]\d|2[0-3])[0-5]\d", args.slot):
        print(f"::error::Geçersiz slot: {args.slot}")
        return 2
    now = datetime.now(timezone.utc)
    history = shorts_content.load_history(HISTORY_PATH)
    if args.only and args.dry_run:  # öbür türler az önce yapılmış sayılır, istenen tür sıranın başına gelir
        history += [f"{k}:deneme" for k in KINDS if k != args.only]
    key = slot_key(args.slot, now) if args.slot else ""
    if key and key in history and not args.dry_run:
        print(f"Bu slot zaten gönderildi ({key}), atlanıyor.")
        return 0
    with tempfile.TemporaryDirectory(prefix="tiktok_") as tmp:
        out = Path(args.dry_run or tmp)
        out.mkdir(parents=True, exist_ok=True)
        video = out / "tiktok.mp4"
        item, caption, result, rejected = make_checked(history, now.astimezone(TR), video)
        for line in rejected:
            print(f"::warning::TikTok videosu denetimden geçmedi: {line}")
        if not item:
            if rejected and not args.dry_run:
                shorts_denetim.notify("⚠️ Bu saatin TikTok videosu gönderilmedi, denetimden geçen video çıkmadı:\n" + "\n".join(rejected))
            print("::warning::TikTok için gönderilecek video yok.")
            return 1 if rejected else 0
        if args.dry_run:
            (out / "tiktok_aciklama.txt").write_text(caption + "\n", encoding="utf-8")
            (out / "tiktok_denetim.json").write_text(json.dumps({**result, "reddedilen": rejected}, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
            print(caption)
            voiced = tiktok_ozgun.AI_VOICE_NOTE in caption
            note = "🧪 Deneme örneği (TikTok'a yükleme). " + item["title"] + ("" if voiced else NO_VOICE_NOTE)
            if args.ornek and not send(video, caption, note):
                return 1
            return 0
        voiced = tiktok_ozgun.AI_VOICE_NOTE in caption
        if not send(video, caption, VIDEO_NOTE + ("" if voiced else NO_VOICE_NOTE)):
            return 1
    shorts_content.mark_used(item["key"], key, path=HISTORY_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
