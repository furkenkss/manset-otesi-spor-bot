"""Gece spor listesinde her başlığın altında asıl bilgi cümlesi olur (furkan 27.12.2026: bütün hesaplarda detaylı)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ozet_satiri

line = ozet_satiri.content_line("Galatasaray Kasımpaşa'yı yendi", "Galatasaray sahasında Kasımpaşa'yı 3-1 mağlup etti; golleri Icardi ve Osimhen attı.")
assert "3-1" in line, line
assert "content_line(it[\"title\"]" in (pathlib.Path(__file__).resolve().parents[1] / "bot.py").read_text(encoding="utf-8")
print("TÜM TESTLER GEÇTİ")
