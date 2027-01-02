# -*- coding: utf-8 -*-
"""Kart -> Reels (iki repoda aynı dosya).

Tek görselli akış gönderilerinin erişimi Reels'in çok altında; bu yüzden her tek Post, kartı yavaşça yakınlaştıran
kısa bir Reels olarak yayınlanır. Akış duraklatılmışken (code 4 + 2207051) carousel'lar da slayt gösterisi Reels'i olur.
Satır kutusu taşıyan liste kartlarında (kart_anim.py) satırlar sırayla kayarak gelir; 2+ kart sayfa sayfa gösterilir.
Kart hiçbir zaman kırpılmaz: bulanık dikey zeminin ortasına yerleştirilir, yakınlaştırma payı kenar boşluğundan küçüktür.
Haber kartının 9:16 eşi varsa (dikey_kart.py, dikey_kaydet) tek görselli Reels onu tam ekran gösterir.
Burada yalnız video üretilir; yayın, son denetim ve sayaçlar bot.py tarafındadır. Müzik: video_reels.prepare_music.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

import account_guard
import hf_kart
import kart_anim
import video_reels
import kalite

W, H = 1080, 1920
FPS = 30
CARD_SEC = 10.0         # tek kart
SLIDE_SEC = 4.5         # slayt başına
FADE_SEC = 0.4          # slaytlar arası yumuşak geçiş
ZOOM = 0.065            # toplam yakınlaşma: kenardan en çok ~33 px (yan) / ~59 px (üst-alt) gider
MARGIN_X, MARGIN_Y = 40, 72


_DIKEY: tuple | None = None   # (4:5 kartın özeti, 9:16 eşinin yolu): yalnız son çizilen haber kartı


def _ozet(path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def dikey_kaydet(kart: Path, dikey_yol: Path) -> None:
    global _DIKEY
    _DIKEY = (_ozet(kart), Path(dikey_yol))


def dikey(kart) -> Path | None:
    """Bu kartın 9:16 eşi. Kart sonradan başka tasarımla yeniden yazıldıysa (özet tutmaz) None."""
    try:
        if _DIKEY and _DIKEY[1].exists() and _ozet(kart) == _DIKEY[0]:
            return _DIKEY[1]
    except OSError:
        pass
    return None


def slayt_modu() -> bool:
    """Carousel'lar slayt gösterisi Reels'i olarak mı çıkacak? Her zaman: carousel erişimi ~3, Reels ~110 (1.01.2027)."""
    return True


def kaydir(normal: str, video: str) -> str:
    """"Kaydır" diyen kart/açıklama metni, carousel video olarak çıkacaksa video karşılığıyla yazılır."""
    return video if slayt_modu() else normal


def _compose(card: Image.Image, bg_from: Image.Image | None = None) -> tuple[Image.Image, tuple]:
    """1080x1920 kare ve kartın yerleşimi (sol, üst, ölçek). Zemin, kartın bulanık ve koyu hâlidir."""
    bg = ImageOps.fit(bg_from or card, (W // 4, H // 4), method=Image.Resampling.BILINEAR)
    bg = bg.filter(ImageFilter.GaussianBlur(8)).resize((W, H), Image.Resampling.BICUBIC)
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    tam = abs(card.width * H - card.height * W) <= card.height   # zaten 9:16: tam ekran, kenar boşluğu yok
    fg = ImageOps.contain(card, (W, H) if tam else (W - 2 * MARGIN_X, H - 2 * MARGIN_Y), method=Image.Resampling.LANCZOS)
    pos = ((W - fg.width) // 2, (H - fg.height) // 2)
    bg.paste(fg, pos)
    return bg, (*pos, fg.width / card.width)


def compose_frame(card_path: Path, out_png: Path) -> Path:
    """Kartı kırpmadan, aynı kartın bulanık ve koyu hâlinden yapılan 1080x1920 zeminin ortasına yerleştirir."""
    with Image.open(card_path) as raw:
        card = raw.convert("RGB")
    _compose(card)[0].save(out_png, "PNG")
    return out_png


def cover(card_path, out_jpg: Path) -> Path | None:
    """Animasyonlu liste kartının kapağı: satırların hepsi yerindeki tam kare. Videonun 0,5. saniyesinde tablo
    henüz boştur (profil ızgarasında boş görünüyordu). Animasyonsuz kartta ya da hatada None."""
    try:
        if not card_path or not kart_anim.boxes(card_path):
            return None
        with Image.open(card_path) as raw:
            card = raw.convert("RGB")
        _compose(card)[0].save(out_jpg, "JPEG", **kalite.JPEG)
        return Path(out_jpg)
    except Exception as exc:
        print(f"Liste kapağı üretilemedi ({type(exc).__name__}); videodan kare kullanılacak.")
        return None


def _page(card_path: Path, first: bool = False) -> tuple:
    """Animasyon sayfası: (tam kare, satırsız kare, karedeki satır kutuları). first: videonun ilk sayfası; ilk satırı
    baştan yerindedir (2.01.2027: "Gecenin Sonuçları" boş tabloyla açılıyordu, izleyici ilk karede geçiyor)."""
    rects = kart_anim.boxes(card_path)[1 if first else 0:]
    with Image.open(card_path) as raw:
        card = raw.convert("RGB")
    full, (ox, oy, k) = _compose(card)
    if not rects:
        return full, full, []
    empty = _compose(kart_anim.erase(card, rects), bg_from=card)[0]
    return full, empty, [(ox + int(x0 * k), oy + int(y0 * k), ox + int(round(x1 * k)), oy + int(round(y1 * k)))
                         for x0, y0, x1, y1 in rects]


def _sheets(cards: list, animated: bool, max_total: float) -> list:
    """hf_kart.pages için sayfalar: zamanlama eski yolla (kart_anim.plan / slayt süresi) aynıdır."""
    pages = [_page(Path(c), i == 0) for i, c in enumerate(cards)]
    if animated:
        starts, stags, _total = kart_anim.plan([len(p[2]) for p in pages], FADE_SEC, max_total)
    else:
        starts, stags = [i * SLIDE_SEC for i in range(len(pages))], [0.0] * len(pages)
    return [{"bg": empty if rects else full, "rows": [(full.crop(r), r[0], r[1]) for r in rects],
             "start": start, "stag": stag, "zoom": 0.0}
            for (full, empty, rects), start, stag in zip(pages, starts, stags)]


def _render_animated(out_mp4: Path, music: Path, total: float, frames) -> None:
    """Kareleri ffmpeg'e borular."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", str(music), "-map", "0:v", "-map", "1:a", "-t", f"{total:.2f}", *kalite.VIDEO,
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_mp4)]
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
        try:
            for im in frames:
                proc.stdin.write(im.tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        if proc.wait(timeout=600) != 0:
            err.seek(0)
            raise RuntimeError(f"ffmpeg başarısız: {err.read().decode('utf-8', 'replace')[-800:]}")


def duration_for(n: int) -> float:
    return CARD_SEC if n == 1 else n * SLIDE_SEC + FADE_SEC


def render(cards: list, out_mp4: Path, data: dict | None = None, profile: str = "news", synth_wav_fn=None,
           max_total: float = kart_anim.MAX_TOTAL, own_music: bool = False) -> dict | None:
    """cards: yerel görseller (1 = yavaş yakınlaştırma, 2+ = slayt gösterisi). Dönen: müziğin lisans kaydı
    (sentez müzikte None). Video üretilemez ya da doğrulanamazsa istisna fırlatır.
    Story videosu için: max_total (Story en çok 60 sn) ve own_music (açıklaması olmayan yayında atıf yazılamaz)."""
    if not cards:
        raise ValueError("kart yok")
    work = video_reels.WORK_DIR
    work.mkdir(exist_ok=True)
    anim = None
    if any(kart_anim.boxes(c) for c in cards):
        anim = kart_anim.frames([_page(Path(c), i == 0) for i, c in enumerate(cards)], FPS, FADE_SEC, max_total)
    frames = [] if anim else [compose_frame(Path(c), work / f"kart_{i}.png") for i, c in enumerate(cards)]
    total = anim[0] if anim else duration_for(len(frames))
    if own_music and synth_wav_fn is not None:
        music, rec = work / "kart_sentez.wav", None
        synth_wav_fn(music, total)
        video_reels.add_sfx(music)
    else:
        music = work / "kart_muzik.m4a"
        rec = video_reels.prepare_music(music, total, synth_wav_fn=synth_wav_fn, data=data, profile=profile)
    if len(cards) > 1 or anim:
        if hf_kart.pages(out_mp4, music, total, _sheets(cards, bool(anim), max_total), FADE_SEC, FPS):
            return _verified(out_mp4, total, len(cards), rec)
    if anim:
        _render_animated(Path(out_mp4), music, total, anim[1])
        return _verified(out_mp4, total, len(cards), rec)
    if len(cards) == 1 and hf_kart.reel(cards[0], music, out_mp4, total, FPS):
        return _verified(out_mp4, total, 1, rec)
    if len(cards) == 1 and not anim:
        sheet = _sheets(cards, False, max_total)
        sheet[0]["zoom"] = ZOOM
        if hf_kart.pages(out_mp4, music, total, sheet, FADE_SEC, FPS):
            return _verified(out_mp4, total, 1, rec)

    cmd = ["ffmpeg", "-y", "-v", "error"]
    if len(frames) == 1:
        n = int(CARD_SEC * FPS)
        cmd += ["-i", str(frames[0])]
        # 2 kat ölçekte zoompan: yazıların titremesini önler
        fc = [f"[0:v]scale={W * 2}:{H * 2},zoompan=z='1+{ZOOM}*on/{n - 1}':d={n}:x='iw/2-(iw/zoom/2)':"
              f"y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v]"]
    else:
        for f in frames:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{SLIDE_SEC + FADE_SEC:.2f}", "-i", str(f)]
        fc = [f"[{i}:v]setsar=1,format=yuv420p,settb=AVTB[s{i}]" for i in range(len(frames))]
        last = "s0"
        for i in range(1, len(frames)):
            fc.append(f"[{last}][s{i}]xfade=transition=fade:duration={FADE_SEC}:offset={i * SLIDE_SEC:.2f}[x{i}]")
            last = f"x{i}"
        fc.append(f"[{last}]format=yuv420p[v]")
    cmd += ["-i", str(music), "-filter_complex", ";".join(fc), "-map", "[v]", "-map", f"{len(frames)}:a",
            "-t", f"{total:.2f}", "-r", str(FPS), *kalite.VIDEO, "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_mp4)]
    subprocess.run(cmd, check=True, timeout=600, capture_output=True)
    return _verified(out_mp4, total, len(frames), rec)


def _verified(out_mp4, total: float, n: int, rec: dict | None) -> dict | None:
    ok, why = video_reels.verify_reel(Path(out_mp4), total)
    if not ok:
        raise RuntimeError(f"kart videosu doğrulanamadı: {why}")
    print(f"Kart Reels hazır: {n} görsel, {why}")
    return rec
