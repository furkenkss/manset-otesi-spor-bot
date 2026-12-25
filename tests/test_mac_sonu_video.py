"""Animasyonlu maç sonu videosu (mac_sonu_video.py): gerçek çizim + ffmpeg, ağ yok.
Çalıştır: python3 tests/test_mac_sonu_video.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp())

from PIL import Image

import mac_sonu_video as m


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


def seconds(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


BRAND = {"label": "MANŞET ÖTESİ SPOR", "handle": "@mansetotesispor", "accent": (220, 38, 38)}
logo = Image.new("RGBA", (200, 200), (200, 16, 46, 255))
goals = [{"minute": "25'", "player": "A", "side": "home"}, {"minute": "90+4'", "player": "B", "side": "away", "tag": " (pen.)"},
         {"minute": "72'", "player": "A", "side": "home"}]
dur = m.duration_for(goals)
check(7 <= dur <= 15, f"süre makul ({dur})")
check(m.duration_for(goals, [("Şut", "9", "3")]) > dur, "istatistik varsa süre uzar")
check(m.duration_for(goals, None, [("İlk yarı", "1-0")]) == dur, "golcü varken ilk yarı ayrı ekran açmaz")
m.render("a.mp4", "Beşiktaş", "Eskişehirspor", 2, 1, "Ziraat Türkiye Kupası", goals, BRAND, logos=(logo, None),
         details=[("İlk yarı", "1-0")], verdict="BEŞİKTAŞ KAZANDI", final_frame="a.jpg")
check(abs(seconds("a.mp4") - dur) < 0.2, "video süresi tutuyor")
check(Image.open("a.jpg").size == (1080, 1920), "son kare 1080x1920")
# Golcü verisi yoksa / skoru tutmuyorsa yine üretilir (skor doğrudan sayılır)
m.render("b.mp4", "Trabzonspor", "Samsunspor", 1, 1, "Süper Kupa", goals, BRAND, details=[("Penaltılar", "4-3")],
         verdict="TRABZONSPOR PENALTILARLA KAZANDI")
check(seconds("b.mp4") > 7, "golsüz veriyle video üretildi")
check(m.confetti_colors("Beşiktaş", logo, (1, 2, 3)) == [(255, 255, 255), (12, 12, 12)], "Beşiktaş konfetisi siyah beyaz")
check(m.confetti_colors("Fenerbahçe", None, (1, 2, 3))[0] == (255, 221, 0), "Fenerbahçe sarı lacivert")
check(m.confetti_colors("Göztepe", None, (1, 2, 3)) == [(1, 2, 3), (255, 255, 255)], "diğer takım kendi rengi")
print("Tüm maç sonu videosu testleri geçti.")
