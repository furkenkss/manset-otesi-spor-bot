"""YouTube'a çıkan her Shorts'un TikTok hâlini (günde 5) üretir, TikTok ekranına sığdırır, yayınlar ya da Telegram'a yollar.

Asıl yol `--short shorts_meta.json`: youtube_shorts_bot.yml yüklemeden sonra çağırır. Aynı içerik logosuz çizilir. TikTok'a
daha önce gitmiş içerik ve logo bilmecesi yerine başka bir oyun videosu gider; günlük sayı değişmez.
`--gecmis ANAHTAR,...` YouTube'da yayınlanmış ama TikTok'a gitmemiş içeriği yollar.

`BUFFER_API_KEY` varsa Buffer yayınlar (`buffer_tiktok`, furkan 24.12.2026); TikTok şifresi/anahtarı yok. Anahtar yoksa
ya da yayın kesin olarak olmadıysa furkan elle yükler: iki mesaj gider, video ve kopyalanmaya hazır açıklama. İçerik `shorts_oyun.pick_game`'den gelir,
tekrar kilidi Shorts'tan ayrıdır (`.tiktok_history.json`). Göndermeden önce son mp4 ve açıklama Shorts Denetçisi'nden
(`shorts_denetim.audit`) geçer; hatalı video gitmez, başka içerikle yenisi üretilir.
Özgünlük (furkan 22.12.2026, 0 izlenme sonrası): TikTok videosu logosuz çizilirdi (`shorts_oyun.logos_off`). Logo denemesi
(furkan 2.01.2027, `LOGO_TEST`): videolar sırayla bir logolu bir logosuz; logo bilmecesi ve hafıza oyunu hep logolu. Her videoya Türkçe spiker yorumu eklenir (`tiktok_ozgun`). Kullanım: python3 tiktok_telegram.py [--short META | --gecmis ANAHTAR] [--dry-run DİZİN]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import buffer_tiktok
import kayit
import shorts_content
import shorts_denetim
import kapak
import shorts_kanca
import shorts_oyun
import shorts_tespit
import tema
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
# Logo denemesi (furkan 2.01.2027: "logo kullansak hâlâ izlenme az olur mu, test edelim"). False: eski düzen, hepsi logosuz
LOGO_TEST = True
LOGO_ALWAYS = ("logoquiz", "memory")  # konusu logo olan oyun logosuz anlamsız
LOGO_NEVER = ("rules",)  # kulüp içermez, karşılaştırmaya girmez
KINDS = shorts_oyun.GAMES if LOGO_TEST else tuple(k for k in shorts_oyun.GAMES if k != "logoquiz")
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
    call = item["cta"] if "yorum" in item["cta"].lower() else f"{item['cta']} Yoruma yaz 👇"
    body = "\n".join(x for x in (item["description"], item.get("tespit"), call) if x)
    return f"{item['title']}\n\n{body}{note}\n\n{' '.join(tags[:MAX_TAGS])}"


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


def deliver(video, caption: str) -> bool:
    """Canlı gönderim: Buffer anahtarı varsa TikTok'a kendiliğinden yayınlar, video Telegram'a ayrıca GİTMEZ (iki kez
    yüklenmesin). Kesin olarak yayınlanamadıysa eskisi gibi Telegram'a gider. False: hiçbir yere ulaşmadı."""
    voiced = tiktok_ozgun.AI_VOICE_NOTE in caption
    note = VIDEO_NOTE + ("" if voiced else NO_VOICE_NOTE)
    if not buffer_tiktok.key():
        return send(video, caption, note)
    state, message = buffer_tiktok.publish(video, caption, ai=voiced)
    print(f"TikTok Buffer: {state}: {message}")
    title = caption.split("\n", 1)[0]
    if state == "ok":
        shorts_denetim.notify(f"{message}\n{title}")
        return True
    if state == "unknown":  # yayınlanmış olabilir: video gönderilmez, aynı içerik tekrar da seçilmez
        print("::warning::TikTok yayınının sonucu belli değil.")
        shorts_denetim.notify(f"⚠️ TikTok yayınının sonucu belli değil, profili kontrol et. {message}\n{title}")
        return True
    print(f"::warning::TikTok'a otomatik yayınlanamadı: {message}")
    kayit.yaz(f"TikTok otomatik yayını olmadı, video elle yüklenmek üzere Telegram'a gönderildi. {message}\n{title}", "tiktok")
    return send(video, caption, f"⚠️ Otomatik yayın olmadı, bu videoyu elle yükle. {message}"[:600] + "\n" + note)


def slot_key(slot: str, now_utc: datetime) -> str:
    """Gece yarısını aşan gecikme önceki günün slotudur."""
    day = now_utc.date()
    if now_utc.strftime("%H%M") < slot:
        day -= timedelta(days=1)
    return f"slot:{day}:{slot}"


def already_sent(item: dict, history, now_tr: datetime) -> bool:
    """Aynı içerik (futbolcu, soru, maç), 40 günden yeni aynı derbi ya da aynı ligin aynı haftası TikTok'a gitti mi?"""
    key = item["key"]
    if key in set(history or ()):
        return True
    parts = key.split(":")
    if item.get("type") == "sim":
        return shorts_oyun._days_since(history, "sim", parts[2], now_tr) < shorts_oyun.PAIR_DAYS
    if item.get("type") == "race":
        return any(str(k).split(":")[0] == "race" and str(k).split(":")[2:] == parts[2:] for k in history or ())
    return False


def short_caption_item(kind: str, item: dict) -> dict:
    """Quizde başlık/açıklama alanı yoktur; açıklama şablonu için tamamlar."""
    if kind != "quiz":
        return item
    return {**item, "title": item["question"], "description": "", "cta": "Cevabı kaç saniyede bildin?",
            "hashtags": ["#SporQuiz", "#Spor", "#Futbol" if not item.get("basket") else "#Basketbol"]}


def with_logo(item: dict, history) -> bool:
    """Bu video logolu mu? Karşılaştırılan türlerde son videonun tersi; kayıt `logo:GÜN:evet|hayir:TÜR:BAŞLIK`."""
    kind = item.get("type")
    if not LOGO_TEST or kind in LOGO_ALWAYS:
        return LOGO_TEST
    last = next((p for p in (str(k).split(":", 4) for k in reversed(history or ()))
                 if p[0] == "logo" and len(p) == 5 and p[3] not in LOGO_ALWAYS), None)
    return not last or last[2] == "hayir"


def logo_mark(item: dict, caption: str, history, now_tr: datetime) -> str:
    """Ölçüm (`buffer_tiktok.measure`) gönderiyi başlığından bulur."""
    if not LOGO_TEST or item.get("type") in LOGO_NEVER:
        return ""
    arm = "evet" if with_logo(item, history) else "hayir"
    return f"logo:{now_tr:%Y-%m-%d}:{arm}:{item.get('type') or item['key'].split(':')[0]}:{caption.splitlines()[0]}"


def _produce(kind: str, item: dict, video, history) -> tuple:
    """(açıklama, denetim). Videoyu üretir (logolu ya da logosuz: `with_logo`), TikTok ekranına sığdırır ve denetler."""
    item = {**item, "tespit": item.get("tespit") or shorts_tespit.sentence(kind, item, datetime.now(TR))}
    caption = build_caption(short_caption_item(kind, item))
    try:
        with tempfile.TemporaryDirectory(prefix="tiktok_") as tmp:
            raw, ready = Path(tmp) / "ham.mp4", Path(tmp) / "ham.mp4"
            logo = with_logo(item, history)
            print(f"TikTok logo denemesi: {'logolu' if logo else 'logosuz'}")
            with contextlib.nullcontext() if logo else shorts_oyun.logos_off():
                if kind == "game":
                    shorts_oyun.build(item, raw)
                else:
                    import shorts_generator
                    shorts_generator.ALLOW_EDGE = False
                    shorts_generator.render(kind, item, str(raw))
                shorts_kanca.add_hook(raw, kind, item)
                # İlk kare TikTok profilinde kapak olur; logosuz videoda "logos" boş verilir
                cover = shorts_kanca.cover(Path(tmp) / "kapak.jpg", kind, item if logo else {**item, "logos": []}, item.get("title", ""))
                if cover:
                    kapak.stamp(raw, cover)
            if kind != "game":  # slaytlı videonun anlatımı kendi içinde
                voiced = bool(shorts_generator.last_voice)
                if not voiced:  # sessiz slayt TikTok'ta izlenmez; kendi sesi olan oyun videosu gider
                    raise RuntimeError("Gemini sesi yok, anlatımsız slayt gönderilmez")
            else:
                ready = Path(tmp) / "sesli.mp4"
                voiced = tiktok_ozgun.add_voice(raw, item, ready)
            caption = build_caption(short_caption_item(kind, item), voiced)
            fit_for_tiktok(ready, video, still_edge=item.get("type") == "sim")
            tema.video(video, caption)
        title = short_caption_item(kind, item)["title"]
        meta = {"kind": kind, "title": title, "description": caption, "key": item["key"]}
        return caption, shorts_denetim.audit(video, meta, item, history)
    except Exception as exc:  # üretilemeyen tür günü düşürmesin, sıradakine geçilir
        return caption, {"ok": False, "issues": [f"üretilemedi: {type(exc).__name__} {str(exc)[:120]}"]}


def _pick_game(history: list, avoid: list, now_tr: datetime) -> dict | None:
    """Yedek oyun. YouTube'a çıkmışlar (avoid) da tekrar sayılır; kariyer futbolcuları mümkünse 19:23 turuna kalır."""
    if not avoid:
        return shorts_oyun.pick_game(history, now_tr, kinds=KINDS)
    no_career = tuple(k for k in KINDS if k != "career")
    for hist, kinds in ((avoid + history, no_career), (avoid + history, KINDS), (history, KINDS)):
        item = shorts_oyun.pick_game(hist, now_tr, kinds=kinds)
        if item:
            return item
    return None


def make_checked(history: list, now_tr: datetime, video, first: tuple = (), avoid: list = ()) -> tuple:
    """(içerik, açıklama, denetim, reddedilenler). İçerik kalmadıysa ya da hiçbiri geçmediyse içerik None döner.
    first: önce denenecek (tür, içerik); avoid: YouTube geçmişi, yedek seçerken tekrar sayılır."""
    skip, reasons = [], []
    for n in range(MAX_TRIES):
        kind, item = first if first and n == 0 else ("game", _pick_game(history + skip, list(avoid), now_tr))
        if not item:
            break
        print(f"TikTok videosu: {item['key']}")
        caption, result = _produce(kind, item, video, history)
        if result["ok"]:
            return item, caption, result, reasons
        reasons.append(f"{short_caption_item(kind, item)['title']}: {'; '.join(result['issues'])}")
        skip.append(item["key"])
        Path(video).unlink(missing_ok=True)
    return None, "", {}, reasons


def from_short(meta_path, history: list, now_tr: datetime) -> tuple:
    """Shorts meta dosyasından (tür, içerik); TikTok'a uygun değilse () döner ve yedek oyun seçilir."""
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    kind, item = meta["kind"], meta["item"]
    if kind == "ranking" or (kind == "game" and item.get("type") not in KINDS):  # sıralama logolu: TikTok'a gitmez
        print(f"TikTok: {item.get('type')} TikTok'a uygun değil, yerine başka oyun gidiyor.")
        return ()
    if already_sent(item, history, now_tr):
        print(f"TikTok: {item['key']} daha önce gitti, yerine başka oyun gidiyor.")
        return ()
    return kind, item


def item_from_key(key: str, now_tr: datetime) -> tuple:
    """Yayınlanmış Shorts anahtarından (tür, içerik). Bulunamazsa ya da maç başladıysa ()."""
    kind, _, name = key.partition(":")
    if kind == "career":
        others = ["career:" + c["id"] for c in shorts_oyun.load_careers() if c["id"] != name]
        item = shorts_oyun.pick_career(others)
        return ("game", item) if item else ()
    if kind == "quiz":
        item = next((q for q in shorts_content.load_quiz_bank() or [] if q["id"] == name), None)
        return ("quiz", {**item, "key": key}) if item else ()
    if kind == "match":
        item = shorts_content.next_big_match(now_tr, [])
        return ("match", item) if item and item["key"] == key else ()
    return ()


def send_past(keys: list, history: list, now_tr: datetime, out: Path, dry: bool) -> int:
    """YouTube'da yayınlanmış, TikTok'a gitmemiş içerikler. Hata olan atlanır, yerine başka video gitmez."""
    failed = 0
    for n, key in enumerate(keys):
        found = item_from_key(key, now_tr)
        if not found or already_sent(found[1], history, now_tr):
            print(f"::warning::TikTok geçmiş: {key} atlandı ({'daha önce gitti' if found else 'artık güncel değil'}).")
            continue
        video = out / f"gecmis{n}.mp4"
        caption, result = _produce(*found, video, history)
        if not result["ok"]:
            print(f"::warning::TikTok geçmiş: {key} denetimden geçmedi: {'; '.join(result['issues'])}")
            failed = 0 if dry else 1  # deneme hatası GitHub'dan hata maili attırmasın
            continue
        if dry:
            (out / f"gecmis{n}.txt").write_text(caption + "\n", encoding="utf-8")
            continue
        if not deliver(video, caption):
            failed = 1
            continue
        history = shorts_content.mark_used(logo_mark(found[1], caption, history, now_tr), key, path=HISTORY_PATH)
    return failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    ap.add_argument("--dry-run", default="", help="Göndermez; video ve açıklamayı bu dizine yazar")
    ap.add_argument("--ornek", action="store_true",
                    help="Denemeyle birlikte: videoyu 'deneme örneği' notuyla Telegram'a da yollar, geçmişe yazmaz")
    ap.add_argument("--only", default="", choices=["", *KINDS], help="Denemede bu türden başla")
    ap.add_argument("--short", default="", help="YouTube'a çıkan videonun shorts_meta.json dosyası: aynı içeriğin TikTok hâli")
    ap.add_argument("--slot-key", default="", help="Shorts turunun slot anahtarı")
    ap.add_argument("--gecmis", default="", help="Virgüllü Shorts anahtarları (career:, quiz:, match:)")
    args = ap.parse_args(argv)
    if args.slot and not re.fullmatch(r"([01]\d|2[0-3])[0-5]\d", args.slot):
        print(f"::error::Geçersiz slot: {args.slot}")
        return 2
    now = datetime.now(timezone.utc)
    history = shorts_content.load_history(HISTORY_PATH)
    if args.only and args.dry_run:  # öbür türler az önce yapılmış sayılır, istenen tür sıranın başına gelir
        history += [f"{k}:deneme" for k in KINDS if k != args.only]
    key = slot_key(args.slot, now) if args.slot else args.slot_key.strip()
    if key and key in history and not args.dry_run:
        print(f"Bu slot zaten gönderildi ({key}), atlanıyor.")
        return 0
    with tempfile.TemporaryDirectory(prefix="tiktok_") as tmp:
        out = Path(args.dry_run or tmp)
        out.mkdir(parents=True, exist_ok=True)
        now_tr = now.astimezone(TR)
        if args.gecmis:
            return send_past([k.strip() for k in args.gecmis.split(",") if k.strip()], history, now_tr, out, bool(args.dry_run))
        video = out / "tiktok.mp4"
        first, avoid = (), []
        if args.short:
            first, avoid = from_short(args.short, history, now_tr), shorts_content.load_history()
        item, caption, result, rejected = make_checked(history, now_tr, video, first, avoid)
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
        if not deliver(video, caption):
            return 1
    shorts_content.mark_used(logo_mark(item, caption, history, now_tr), item["key"], key, path=HISTORY_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
