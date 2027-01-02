"""TikTok videosunu özgünleştirir: oyun videosunun üstüne Türkçe spiker yorumu ekler.

Neden: TikTok, yeni ve yaratıcı bir katkı içermeyen, başkasına ait logo/filigran taşıyan videoları Sana Özel akışına
almıyor (Topluluk Kuralları > Bütünlük ve Özgünlük). 21.12.2026'daki TikTok videosu bir günde 0 izlenmede kaldı.
Logo denemesi sürüyor (`tiktok_telegram.LOGO_TEST`, 2.01.2027). Her videoya o videonun verisinden yazılmış
yorum okunur. Metinler kodda kalıptır; yalnız item'daki veriyi (kulüp, futbolcu, skor, lider) kullanır, Gemini metin
yazmaz, bu yüzden uydurma bilgi çıkmaz. Ses yalnız Gemini TTS (shorts_generator'daki model, ses ve üslup); edge-tts
kullanılmaz (furkan 22.12.2026: "tam yapay zekâ sesi"). Ücretsiz kotayı korumak için video başına tek istek atılır.
Ses üretilemezse video seslendirmesiz kalır (gönderim düşmez), `add_voice` False döner.
"""
from __future__ import annotations

import base64
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import requests

import shorts_oyun as o

BED_VOLUME = 0.35  # yorum varken oyunun sentez müziği/efektleri geride kalır
AI_VOICE_NOTE = "(Seslendirme yapay zekâ ile üretilmiştir.)"
PAUSE = "\n\n... "  # tek istekte cümle araları: okuyucu duraklar, sessizlikten bölünür
SILENCE_DB, SILENCE_MIN = -38, .3
MAX_WAIT = 65  # dakikalık kota dolduysa en çok bu kadar beklenir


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
    if kind == "logoquiz":
        import shorts_oyun_ek as e
        return [(.25, "Dört arma, adım adım netleşiyor. Kaçını bileceksin?")] + [
            (e._INTRO + n * (e._ASK + e._SHOW) + e._ASK + .1, f"{team}.") for n, team in enumerate(item["teams"])]
    if kind == "rules":
        import shorts_oyun_yeni as y
        return [(.25, f"{item['hook']}."), (y.rules_times(item)[-1] + .2, item["takeaway"])]
    if kind == "blind":
        import shorts_oyun_yeni as y
        return [(.25, "Beş takım tek tek gelecek. Sıradakini görmeden yerini seç!"),
                (y.blind_reveal() + .2, "İşte gerçek sıralama. Kaçını doğru yere koydun?")]
    if kind == "memory":
        import shorts_oyun_yeni as y
        lines = [(.25, "Logoları aklında tut, biri kaybolacak.")]
        return lines + [(t[3] + .1, f"{r['teams'][r['gone']]}.") for t, r in zip(y.memory_times(), item["rounds"])]
    if kind in ("common", "value"):
        import shorts_oyun_ek as e
        ask = 3 * e._C_NAMES + e._C_THINK if kind == "common" else e._V_ASK
        length = ask + (e._C_SHOW if kind == "common" else e._V_SHOW)
        rounds = item["rounds"]
        if kind == "common":
            lines = [(.25, _pick(rng, ("Üç futbolcu, tek ortak kulüp. Bulabilir misin?",
                                       "Bu üç isim aynı formayı giydi. Hangi kulüp?")))]
            answers = [f"Cevap {r['club']}." for r in rounds]
        else:
            lines = [(.25, _pick(rng, ("Hangi kadro daha pahalı? Beş soruda test et.",
                                       "Sence hangisi daha değerli? Beşte beş yapabilecek misin?")))]
            answers = [f"{max(r, key=lambda t: t['deger'])['ad']}." for r in rounds]
        return lines + [(n * length + ask + .1, a) for n, a in enumerate(answers)]
    return []


def _duration(path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True, timeout=30)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def _quota_note(body: str) -> tuple:
    """429 yanıtından (kota adı ve değeri, önerilen bekleme sn). Kota dakikalık mı günlük mü loga yazılsın."""
    try:
        details = json.loads(body)["error"].get("details") or []
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", 0.0
    names, wait = [], 0.0
    for d in details:
        for v in d.get("violations") or []:
            names.append(f"{v.get('quotaId', '?')}={v.get('quotaValue', '?')}")
        m = re.fullmatch(r"([\d.]+)s", str(d.get("retryDelay", "")))
        if m:
            wait = float(m.group(1))
    return ", ".join(names), wait


def _gemini_tts(text: str, out_wav, post=None, sleep=time.sleep) -> bool:
    """Tek metni Gemini TTS ile okur. Dakikalık kota dolarsa önerilen süre kadar bekleyip bir kez daha dener;
    günlük kota dolarsa sıradaki modele geçer. edge-tts'e düşmez (furkan 22.12.2026: o ses 'tam yapay zekâ sesi')."""
    import shorts_generator as sg
    post = post or requests.post
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False
    payload = {"contents": [{"role": "user", "parts": [{"text": text, "speech_metadata": {"style": sg.TTS_STYLE}}]}],
               "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {
                   "prebuiltVoiceConfig": {"voiceName": sg.GEMINI_TTS_VOICE}}}}}
    for model in sg.GEMINI_TTS_MODELS:
        for attempt in range(2):
            try:
                r = post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                         json=payload, headers={"x-goog-api-key": key}, timeout=90)
            except Exception as exc:
                print(f"TikTok Gemini TTS [{model}] hata: {str(exc).replace(key, '***')[:100]}")
                break
            if r.status_code == 429:
                quota, wait = _quota_note(r.text)
                print(f"TikTok Gemini TTS [{model}] kota doldu ({quota or 'ayrıntı yok'}), önerilen bekleme {wait:.0f} sn")
                if attempt == 0 and 0 < wait <= MAX_WAIT and "PerDay" not in quota:
                    sleep(wait + 2)
                    continue
                break
            if r.status_code != 200:
                print(f"TikTok Gemini TTS [{model}] HTTP {r.status_code}")
                break
            try:
                audio = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            except (ValueError, KeyError, IndexError, TypeError):
                print(f"TikTok Gemini TTS [{model}] yanıtında ses yok")
                break
            if audio[:4] == b"RIFF":
                Path(out_wav).write_bytes(audio)
            else:  # başlıksız PCM
                with wave.open(str(out_wav), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(24000)
                    w.writeframes(audio)
            if _duration(out_wav) > .6:
                print(f"TikTok seslendirmesi: Gemini TTS [{model}]")
                return True
            break
    return False


def _silences(wav) -> list:
    """[(başlangıç, bitiş)] sessiz aralıklar."""
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", str(wav), "-af", f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN}",
                          "-f", "null", "-"], capture_output=True, text=True, timeout=60).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, ends))


def split_speech(wav, count: int, tmp) -> list | None:
    """Tek istekte okunan anlatımı cümlelere böler: cümle aralarındaki en uzun `count-1` sessizlikten keser.
    Uygun sessizlik yoksa ya da parça çok kısaysa None."""
    if count == 1:
        return [str(wav)]
    total = _duration(wav)
    gaps = [(a, b) for a, b in _silences(wav) if a > .3 and b < total - .1]
    if len(gaps) < count - 1:
        return None
    chosen = sorted(sorted(gaps, key=lambda g: g[1] - g[0], reverse=True)[:count - 1])
    # parça = bir önceki duraklamanın sonundan sonraki duraklamanın başına (sessizlik parçaya girmez)
    bounds = [(0.0 if i == 0 else chosen[i - 1][1] - .05, total if i == count - 1 else chosen[i][0] + .05)
              for i in range(count)]
    if any(b - a < .5 for a, b in bounds):
        return None
    out = []
    for i, (a, b) in enumerate(bounds):
        path = Path(tmp) / f"parca_{i}.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-ss", f"{a:.3f}", "-to", f"{b:.3f}", str(path)],
                       check=True, timeout=60)
        out.append(str(path))
    return out


def _voices(texts: list, tmp: str) -> list | None:
    """Cümlelerin ses dosyaları, hepsi Gemini sesiyle; üretilemezse None (video yorumsuz gider).
    Ücretsiz kotayı korumak için önce video başına TEK istek: cümleler aralarda duraklayarak okunur, sonra bölünür.
    Bölünemezse cümle cümle okunur."""
    import shorts_generator as sg
    texts = [sg._phonetic_tr_sports(t) for t in texts]
    whole = Path(tmp) / "tum.wav"
    if _gemini_tts(PAUSE.join(texts), whole):
        parts = split_speech(whole, len(texts), tmp)
        if parts:
            return parts
        print("TikTok seslendirmesi: cümle araları bulunamadı, cümle cümle okunuyor")
    else:  # kota ya da anahtar yok: cümle cümle denemek kotayı daha çok harcar
        print("TikTok seslendirmesi yapılamadı: Gemini sesi yok, video yorumsuz gidecek")
        return None
    out = []
    for i, t in enumerate(texts):
        path = Path(tmp) / f"tek_{i}.wav"
        if not _gemini_tts(t, path):
            print("TikTok seslendirmesi yapılamadı: Gemini sesi yok, video yorumsuz gidecek")
            return None
        out.append(str(path))
    return out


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
