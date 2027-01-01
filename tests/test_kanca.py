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
assert isimsiz.valid_hook("Okullar tatil edildi", TEXT, "İddia: okullar").startswith("İDDİA: ")

# kanca varsa ilk kare onu, yoksa başlığın tamamını çizer; video üstünde zemin yok
isimsiz.HOOKS[isimsiz._hook_key("Uzun bir başlık")] = "Emekli zammı"
assert dikey_kart.intro("Uzun bir başlık").tobytes() != dikey_kart.intro("Başka bir başlık").tobytes()
assert dikey_kart.intro("Uzun bir başlık", panel=False).getpixel((10, 1900))[3] == 0
assert dikey_kart.intro("Uzun bir başlık").getpixel((10, 1900))[3] == 255
print("test_kanca: tamam")
