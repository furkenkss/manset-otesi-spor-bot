"""Caption baş etiketi -> sondaki hashtag testleri. Çalıştır: python tests/test_caption_etiket.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import caption_label as cl
import insights_weekly


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


mv = cl.move_label_to_hashtag

check(cl.label_to_hashtag("GÜNDEM") == "#gündem", "GÜNDEM -> #gündem")
check(cl.label_to_hashtag("İLGİNÇ") == "#ilginç", "İLGİNÇ -> #ilginç (noktalı i yok)")
check(cl.label_to_hashtag("SÜPER LİG") == "#süperlig", "SÜPER LİG -> #süperlig")
check(cl.label_to_hashtag("1. LİG") == "#1lig", "1. LİG -> #1lig")
check(cl.label_to_hashtag("MİLLİ TAKIM") == "#millitakım", "MİLLİ TAKIM -> #millitakım (I -> ı)")
check(cl.label_to_hashtag("SON DAKİKA") == "#sondakika", "SON DAKİKA -> #sondakika")

out = mv("[GÜNDEM] Meclis yeni yasayı kabul etti\n\nÖzet.\n\n@x\n#haber #türkiye")
check(out.split("\n")[0] == "Meclis yeni yasayı kabul etti", "ilk satır haberin kendisi")
check(out.split("\n")[-1] == "#gündem #haber #türkiye", "kategori sondaki hashtag satırının başında")

out = mv("[DÜNYA] Başlık\n\nÖzet\n#haber #gündem #dünya")
check(out.split("\n")[-1] == "#dünya #haber #gündem", "var olan etiket tekrar eklenmez, başa alınır")

out = mv("[GÜNDEM] Başlık\n\nÖzet\n#a #b #c #d #e")
check(out.split("\n")[-1] == "#gündem #a #b #c #d", "en çok 5 hashtag")

out = mv("[SON DAKİKA] Deprem oldu\n\nÖzet\n#sondakika #deprem")
check(out.split("\n")[-1] == "#sondakika #deprem", "son dakika tekrarlanmaz")

out = mv("[MAÇ GÜNÜ] Beşiktaş - Rizespor\n\nMetin")
check(out.split("\n")[0] == "Beşiktaş - Rizespor" and out.split("\n")[-1] == "#maçgünü", "hashtag satırı yoksa sona eklenir")

out = mv("[SÜPER LİG PUAN DURUMU]\n\n1. A 40\n\n#süperlig")
check(out.split("\n")[0] == "SÜPER LİG PUAN DURUMU" and out.split("\n")[-1] == "#süperlig", "tek başına başlık parantezsiz kalır")

check(mv("Normal başlık\n\n#a") == "Normal başlık\n\n#a", "etiketsiz caption değişmez")
check(mv(mv("[GÜNDEM] B\n\n#a")) == mv("[GÜNDEM] B\n\n#a"), "iki kez çalışınca aynı sonuç")

check(insights_weekly.caption_category("[GÜNDEM] Eski\n\n#haber") == "#gündem", "rapor: eski caption #gündem")
check(insights_weekly.caption_category("Yeni\n\n@x\n#gündem #haber") == "#gündem", "rapor: yeni caption #gündem")

print("Tüm caption etiket testleri geçti.")
