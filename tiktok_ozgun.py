"""TikTok videosunu özgünleştirir: oyun videosunun üstüne Türkçe spiker yorumu ekler.

Neden: TikTok, yeni ve yaratıcı bir katkı içermeyen, başkasına ait logo/filigran taşıyan videoları Sana Özel akışına
almıyor (Topluluk Kuralları > Bütünlük ve Özgünlük). 21.12.2026'daki TikTok videosu bir günde 0 izlenmede kaldı.
TikTok videoları bu yüzden logosuz üretilir (`shorts_oyun.logos_off`) ve her videoya o videonun verisinden yazılmış
yorum okunur. Metinler kodda kalıptır; yalnız item'daki veriyi (kulüp, futbolcu, skor, lider) kullanır, Gemini metin
yazmaz, bu yüzden uydurma bilgi çıkmaz. Ses: shorts_generator'daki zincir (Gemini TTS, olmazsa edge-tts).
Ses üretilemezse video seslendirmesiz kalır (gönderim düşmez), `add_voice` False döner.
"""
from __future__ import annotations

import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import shorts_oyun as o

BED_VOLUME = 0.35  # yorum varken oyunun sentez müziği/efektleri geride kalır
AI_VOICE_NOTE = "(Seslendirme yapay zekâ ile üretilmiştir.)"


def _pick(rng: random.Random, options) -> str:
    return rng.choice(options)


def _sim_score(item: dict) -> tuple:
    frames, _, _ = o.good_match(item["seed"])
    return frames[-1][2]


def _race_leader(item: dict) -> str:
    ranks = o.race_ranks(item["teams"], item["rounds"])
    return min(ranks[item["rounds"]], key=ranks[item["rounds"]].get)


def narration(item: dict) -> list:
    """[(saniye, metin)]: o videonun anlarına denk gelen yorum cümleleri. Cevap, sahnede gösterilmeden okunmaz."""
    rng = random.Random("ses:" + str(item.get("key", "")))
    kind = item.get("type")
    if kind == "career":
        stops, hook, step, wait = item["stops"], 1.2, 2.0, 3.0  # career_scene ile aynı
        t1 = hook + step * len(stops)
        lines = [(.25, _pick(rng, ("Kulüp kulüp ipucu veriyorum. Bakalım bu futbolcuyu kaçıncı durakta bileceksin?",
                                   "Bu kariyer yolu kime ait? İlk kulüpte bilen gerçek futbol bilgini.",
                                   "Her durak bir ipucu. Bu futbolcuyu bulabilecek misin?")))]
        if len(stops) >= 5:
            lines.append((hook + step * 3 + .2, _pick(rng, ("Hâlâ çıkmadıysa bir ipucu daha geliyor.",
                                                            "Burada bilen çoğalmaya başladı.",
                                                            "Son duraklar en büyük ipucu."))))
        lines.append((t1 + .05, "Üç saniye düşün!"))
        lines.append((t1 + wait + .15, f"Cevap: {item['name']}. " + _pick(rng, ("Sen kaçıncı kulüpte bildin?",
                                                                              "Kaçıncı durakta buldun, yoruma yaz.",
                                                                              "Bildiysen yorumlara yaz."))))
        return lines
    if kind == "sim":
        home, away = item["home"], item["away"]
        s_home, s_away = _sim_score(item)
        if s_home == s_away:
            result = f"Simülasyon bitti, {home} ile {away} {s_home} {s_away} berabere."
        else:
            win, lose = (home, away) if s_home > s_away else (away, home)
            result = f"Simülasyon bitti, {win} {max(s_home, s_away)} {min(s_home, s_away)} kazandı."
        return [
            (.3, _pick(rng, (f"{home} ile {away} çemberde karşı karşıya. Boşluktan kaçan top gol yazar!",
                             f"Derbi çemberde oynanıyor: {home} mi, {away} mı? Çemberden çıkan golü yazar.",
                             f"{home} ve {away} topları sahada. Kim önce çemberi delecek?"))),
            (11.0, _pick(rng, ("Çember dönüyor, her an gol gelebilir!", "Boşluk yaklaşıyor, dikkat!",
                               "Maç kızışıyor, skor her an değişebilir!"))),
            (o.SIM_SEC + .4, result + " Unutma, bu bir simülasyon. " + _pick(rng, (
                "Gerçek maçta kim kazanır?", "Sence gerçek derbi nasıl biter?"))),
        ]
    if kind == "race":
        hook, step = o.race_clock(item["rounds"])
        done = hook + item["rounds"] * step
        n, league = item["rounds"], item["league"]
        return [
            (.25, _pick(rng, (f"{league} zirvesinde ilk {n} maçın puan yarışı. Bakalım kim öne geçecek?",
                              f"{league} ilk {n} maçta nasıl şekillendi? Liderlik koltuğu sürekli el değiştiriyor.",
                              f"İlk {n} maç, gerçek sonuçlar. {league} zirvesi bir an bile durmuyor."))),
            (done + .3, f"{n} maç sonunda zirvede {_race_leader(item)} var. " + _pick(rng, (
                "Sezonu kim şampiyon bitirir?", "Bu koltuk bırakılır mı, yoruma yaz."))),
        ]
    return []


def _duration(path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True, timeout=30)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def _voices(texts: list, tmp: str) -> list | None:
    """Cümlelerin ses dosyaları (hepsi tek sesle); üretilemezse None."""
    try:
        import shorts_generator
        paths = shorts_generator._voice_all(texts, tmp)
    except Exception as exc:
        print(f"TikTok seslendirmesi yapılamadı: {type(exc).__name__} {str(exc)[:120]}")
        return None
    return paths if paths and all(paths) else None


def mix(video, lines: list, voices: list, out) -> str:
    """Yorum seslerini zamanlarına koyar, oyun sesini geri çeker. Son cümle videodan uzunsa son kare uzatılır."""
    end = max(t + _duration(v) for (t, _), v in zip(lines, voices)) + .6
    extra = max(0.0, end - _duration(video))
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(video)]
    parts = [f"[0:a]volume={BED_VOLUME},apad[bed]"]
    for i, ((t, _), v) in enumerate(zip(lines, voices), start=1):
        cmd += ["-i", str(v)]
        ms = int(t * 1000)
        parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=mono,adelay={ms}|{ms},volume=1.6[v{i}]")
    labels = "".join(f"[v{i}]" for i in range(1, len(voices) + 1))
    parts.append(f"[bed]{labels}amix=inputs={len(voices) + 1}:normalize=0:duration=first,alimiter=limit=0.9[a]")
    if extra > 0:
        parts.append(f"[0:v]tpad=stop_mode=clone:stop_duration={extra:.2f}[v]")
        vmap, vcodec = "[v]", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    else:
        vmap, vcodec = "0:v", ["-c:v", "copy"]
    total = _duration(video) + extra
    cmd += ["-filter_complex", ";".join(parts), "-map", vmap, "-map", "[a]", *vcodec, "-c:a", "aac", "-b:a", "160k",
            "-t", f"{total:.2f}", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg hatası: {r.stderr[-300:]}")
    return str(out)


def add_voice(video, item: dict, out) -> bool:
    """out'a yorumlu videoyu yazar, True döner. Yorum yoksa ya da ses üretilemezse videoyu olduğu gibi kopyalar, False."""
    lines = narration(item)
    with tempfile.TemporaryDirectory(prefix="tiktok_ses_") as tmp:
        voices = _voices([text for _, text in lines], tmp) if lines else None
        if voices:
            try:
                mix(video, lines, voices, out)
                print(f"TikTok seslendirmesi: {len(lines)} cümle")
                return True
            except Exception as exc:
                print(f"TikTok seslendirmesi eklenemedi: {str(exc)[:160]}")
    if Path(video).resolve() != Path(out).resolve():
        shutil.copyfile(video, out)
    return False
