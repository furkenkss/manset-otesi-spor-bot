"""Kısa kanca yalnız haberde yazanı söyler (furkan 1.01.2027: "kancaya aşırı önem ver")."""
import dikey_kart
import isimsiz

TEXT = "Emekli zammı 3 Ocak'ta belli olacak. İstanbul'da okullar kar nedeniyle tatil edildi."
assert isimsiz.valid_hook("Emekli zammı 3 Ocak'ta.", TEXT, "Gözler ocakta") == "Emekli zammı 3 Ocak'ta"
assert isimsiz.valid_hook("İstanbul'da okullar tatil", TEXT, "x") == "İstanbul'da okullar tatil"
assert not isimsiz.valid_hook("Emekliye yüzde 40 zam", TEXT, "x")  # metinde olmayan sayı
assert not isimsiz.valid_hook("Ankara'da okullar tatil", TEXT, "x")  # metinde olmayan ad
assert not isimsiz.valid_hook("Okullar tatil mi?", TEXT, "x")
assert not isimsiz.valid_hook("Tatil", TEXT, "x")
# 2.01.2027: büyük harfli yabancı ad Türkçe ı ile okunup reddediliyordu
SPOR = "Galatasaray, George Ilenikhena'yı istiyor. Leeds United, Everton'ı 3-1 yendi. Muhsin Avcı vefat etti."
assert isimsiz.valid_hook("LEEDS UNITED 3-1 EVERTON", SPOR, "x") == "LEEDS UNITED 3-1 EVERTON"
assert isimsiz.valid_hook("GALATASARAY ILENIKHENA'YI İSTİYOR", SPOR, "x")
assert not isimsiz.valid_hook("MUHSİN AVCİ VEFAT ETTİ", SPOR, "x")  # yanlış yazım yine reddedilir
assert isimsiz.valid_hook("Okullar tatil edildi", TEXT, "İddia: okullar").startswith("İDDİA: ")

# kanca varsa ilk kare onu, yoksa başlığın tamamını çizer; video üstünde zemin yok
isimsiz.HOOKS[isimsiz._hook_key("Uzun bir başlık")] = "Emekli zammı"
assert dikey_kart.intro("Uzun bir başlık").tobytes() != dikey_kart.intro("Başka bir başlık").tobytes()
assert dikey_kart.intro("Uzun bir başlık", panel=False).getpixel((10, 1900))[3] == 0
assert dikey_kart.intro("Uzun bir başlık").getpixel((10, 1900))[3] == 255
# özel gün çerçevesi kartı yeniden yazsa da video sahnesi (kanca) kaybolmaz
import os
import tempfile
from pathlib import Path

os.environ["TEMA"] = "yilbasi"
os.chdir(tempfile.mkdtemp())
import bot
import hf_kart
from PIL import Image

kart = Path("kart.jpg")
Image.new("RGB", (1080, 1920), "navy").save(kart)
hf_kart.register(kart, {"intro": None})
bot._HOSTED_LOCAL_PATHS["u"] = kart
bot.upload_to_imgbb = lambda p: "u2"
assert bot._tema_url("u") == "u2" and hf_kart.scene(kart)["theme"] is not None
print("test_kanca: tamam")
