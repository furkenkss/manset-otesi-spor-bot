"""Shorts/TikTok kancası, kapağı ve yeni oyun türleri (ağ yok). Çalıştır: python3 tests/test_shorts_kanca.py"""
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "araclar"))

from PIL import Image

import shorts_kanca as k
import shorts_oyun as o
import shorts_oyun_ek as e
import takim_logo
import youtube_kapak
import yt_uploader

takim_logo.get = lambda *a, **kw: None
NOW = datetime(2026, 12, 27, 12)
tmp = Path(tempfile.mkdtemp())


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


# ortak kulüp: cevap tek, kulüp 30 gün tekrar çıkmaz
item = e.pick_common([], NOW)
careers = {c["name"]: c for c in o.load_careers()}
for r in item["rounds"]:
    check(all(r["club"] in [s[1] for s in careers[p]["stops"]] for p in r["players"]), f"üçü de {r['club']} forması giydi")
    both = set.intersection(*({s[1] for s in careers[p]["stops"]} for p in r["players"]))
    check(both == {r["club"]}, "tek ortak kulüp")
again = e.pick_common([item["key"]], NOW)
check(not {r["club"] for r in item["rounds"]} & {r["club"] for r in again["rounds"]}, "kulüp tekrar etmez")

# hangisi daha değerli: ikili tekrar çıkmaz, yakın değer sorulmaz
with o.logos_off():
    v = e.pick_value([], NOW)
    check(len(v["rounds"]) == 5 and all(max(a["deger"], b["deger"]) / min(a["deger"], b["deger"]) >= 1.06 for a, b in v["rounds"]),
          "5 ayırt edilebilir eşleşme")
    v2 = e.pick_value([v["key"]], NOW)
    check(not set(v["key"].split(":")[2].split("+")) & set(v2["key"].split(":")[2].split("+")), "eşleşme tekrar etmez")
    for it in (item, v):
        frame, audio = e.SCENES[it["type"]](it)
        check(all(frame(t).size == (1080, 1920) for t in (0, 5, audio.dur - .1)) and 15 < audio.dur < 45, f"{it['type']} sahnesi")

# kanca: ilk karede bant var, sonra kalkar; video süresi ve sesi değişmez
video = tmp / "v.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=3", "-f", "lavfi", "-i",
                "sine=duration=3", "-pix_fmt", "yuv420p", "-shortest", str(video)], check=True)
k.add_hook(video, "game", item)


def pixel(t):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(tmp / "f.png")], check=True)
    return Image.open(tmp / "f.png").convert("RGB").getpixel((60, 1300))


check(pixel(0)[0] > 150 and pixel(2)[0] < 40, "kanca ilk karede görünür, sonra kalkar")

# kapak: her tür için üretilir; gizli cevaplı türde logo yok
for kind, it, title in (("game", item, ""), ("game", v, ""), ("quiz", {"question": "Soru hangisi?"}, ""),
                        ("match_end", {"teams": []}, "Beşiktaş 2-1 Galatasaray"), ("news", {}, "Uzun bir haber başlığı " * 4)):
    out = k.cover(tmp / "c.jpg", kind, it, title)
    check(out and Image.open(out).size == (1080, 1920), f"kapak: {kind}")

# büyük "?" yalnız cevabı saklanan türde (29.12.2026: haber kapağı bilmece gibi görünüyordu)
for kind, data, sari in (("news", {"logos": []}, False), ("match_end", {"teams": []}, False), ("quiz", {"question": "Kim?"}, True)):
    r, g, b = Image.open(k.cover(tmp / "c.jpg", kind, data, "Kulüp yeni oyuncuyu kadrosuna kattı")).convert("RGB").getpixel((370, 720))
    check((r > 200 and g > 180 and b < 80) == sari, f"soru işareti: {kind} {sari}")

# yayınlanmış videolar: başlıktan tür
for title, kind, sub in (("Ajax, Milan, Barcelona... Bu futbolcu kim? #Shorts", "game", "career"),
                         ("Galatasaray - Fenerbahçe: Top simülasyonunda kim kazanır?", "game", "sim"),
                         ("Süper Lig zirve yarışı: İlk 16 maçta kim öne geçti?", "game", "race"),
                         ("Logodan takımı bil: 4'te kaç yaparsın?", "game", "logoquiz"),
                         ("Beşiktaş 2-1 Galatasaray | Maç Sonu #Shorts", "match_end", None),
                         ("1962'de 100 sayı atan oyuncu kimdir?", "quiz", None),
                         ("1997 finalinde Juventus'u 3-1 yenen takım hangisiydi?", "quiz", None),
                         ("MS | Trabzonspor 0-1 Kocaelispor (SÜPER LİG)Goller: 90' A", "match_end", None)):
    got_kind, got, main = youtube_kapak.classify(title)
    check(got_kind == kind and got.get("type") == sub and "#" not in main, f"sınıflandırma: {title[:40]}")


# kapak YouTube'a: işleme bitince konur; reddedilirse yükleme bozulmaz
class _Req:
    def __init__(self, value):
        self.value = value

    def execute(self):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


class _YT:
    def __init__(self, fail=False):  # fail: True ya da hata metni
        self.states, self.sets, self.fail = ["processing", "succeeded"], [], fail

    def videos(self):
        return self

    def thumbnails(self):
        return self

    def list(self, **kw):
        return _Req({"items": [{"processingDetails": {"processingStatus": self.states.pop(0)}}]})

    def set(self, videoId, media_body):
        self.sets.append(videoId)
        return _Req(RuntimeError("403 forbidden" if self.fail is True else self.fail) if self.fail else {})


yt_uploader._note = lambda *_: None
yt = _YT()
check(yt_uploader.set_thumbnail(yt, "abc", str(tmp / "c.jpg"), sleep=lambda *_: None) and yt.sets == ["abc"] and not yt.states,
      "işleme bitince kapak konur")
check(yt_uploader.set_thumbnail(_YT(fail=True), "abc", str(tmp / "c.jpg"), sleep=lambda *_: None) is False, "red yutulur")
limit = _YT(fail="<HttpError 429 when requesting ...>")
check(yt_uploader.set_thumbnail(limit, "abc", str(tmp / "c.jpg"), sleep=lambda *_: None) is None, "kapak sınırı arıza sayılmaz")


# geri doldurma: kapağı olan video yeniden yüklenmez (kanalın kapak sınırı dar, 429)
class _Has:
    def videos(self):
        return self

    def list(self, id, **kw):
        return _Req({"items": [{"id": i, "contentDetails": {"hasCustomThumbnail": i == "eski"}} for i in id.split(",")]})


check(youtube_kapak.covered(_Has(), ["eski", "yeni"]) == {"eski"}, "kapağı olan atlanır")
print("Tüm kanca/kapak testleri geçti.")
