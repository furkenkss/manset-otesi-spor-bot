"""Başlıkta adı saklanan kişi (isimsiz.py): ağ yok, sahte Gemini. Çalıştır: python3 tests/test_isimsiz.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image  # noqa: E402

import aciklama_denetcisi  # noqa: E402
import isimsiz  # noqa: E402
import son_denetim  # noqa: E402

TITLE = "Galatasaraylı yıldızın menajerinden olay transfer itirafı! \"Türkiye'den isteyenler var\""
BODY = ("Galatasaray'da ara transfer döneminim başlamasına az bir süre kala çalışmalar sürüyor. Öte yandan Cimbom'un yıldız "
        "futbolcusu hakkında dikkat çeken bir açıklama geldi. Lucas Torreira'nın menajeri Pablo Bentancur, Türkiye'den "
        "isteyen kulüpler olduğunu söyledi. Bentancur, Torreira'nın takımda mutlu olduğunu da belirtti.")


def gen(answer):
    class R:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": answer}]}}]}
    return lambda payload, timeout=10: (R(), "m")


def run(title, answer, body=BODY):
    isimsiz.reset_state()
    art = {"title": title, "summary": body}
    return isimsiz.apply(art, gen(answer)), art


ok, art = run(TITLE, "Lucas Torreira")
assert ok and art["title"].startswith("Galatasaraylı yıldız Lucas Torreira'nın menajerinden"), art["title"]
assert art["title_orig"] == TITLE and "dikkat çeken" not in art["summary"] and "Torreira'nın menajeri" in art["summary"]
assert not isimsiz.find(art["title"])

# İsim çıkarılamıyorsa paylaşılmaz: YOK, uydurma ad, menajerin adı, Gemini yok
for answer in ("YOK", "Victor Osimhen", "Pablo Bentancur", "Galatasaray"):
    ok, art = run(TITLE, answer)
    assert not ok and art["title"] == TITLE, answer
isimsiz.reset_state()
assert not isimsiz.apply({"title": TITLE, "summary": BODY}, None)

# Kastedilen ad başlıkta zaten varsa başlık değişmez
t = "Richarlison imzayı attı: Trabzonspor'un yeni transferinin maliyeti belli"
ok, art = run(t, "Richarlison", "Richarlison, Trabzonspor ile anlaştı.")
assert ok and art["title"] == t and not isimsiz.find(t)

# Benzer kalıplar
isimsiz.reset_state()
for t, want in [
    ("Cimbom'un yıldız futbolcusunun menajeri konuştu", "Cimbom'un yıldız futbolcusu Lucas Torreira'nın menajeri konuştu"),
    ("Galatasaray'da yıldıza Premier Lig kancası", "Galatasaray'da yıldız Lucas Torreira'ya Premier Lig kancası"),
    ("Sarı-lacivertli oyuncudan ayrılık sözleri", "Sarı-lacivertli oyuncu Lucas Torreira'dan ayrılık sözleri"),
    ("Beşiktaş'ın eski hocasına sürpriz görev", "Beşiktaş'ın eski hocası Lucas Torreira'ya sürpriz görev"),
    ("Ünlü şarkıcı hastaneye kaldırıldı", "Ünlü şarkıcı Lucas Torreira hastaneye kaldırıldı"),
    ("O isim Galatasaray'a geliyor", "Lucas Torreira Galatasaray'a geliyor"),
]:
    hits = isimsiz.find(t)
    assert hits and isimsiz.insert_name(t, hits[0], "Lucas Torreira") == want, t
for t in ["Galatasaray'ın yıldızı Osimhen sakatlandı", "Kenan Yıldız gol attı", "Fenerbahçeli futbolcular idmanda",
          "Kim bu futbolcu?", "Ay-yıldızlı ekip kazandı", "Galatasaray'ın yıldızlarına izin", "5 yıldızlı galibiyet",
          "Merkez Bankası faiz kararını açıkladı", "Genç doktor hastanede darbedildi", "Ünlü oyuncu Haluk Bilginer ödül aldı"]:
    assert not isimsiz.find(t), t

# Son denetim: isimsiz başlık hiçbir yoldan yayınlanmaz
isimsiz.reset_state()
im = Image.effect_noise((1080, 1350), 90).convert("RGB")
assert any("adı yazmıyor" in i for i in son_denetim.rule_issues("post", [im], TITLE + "\n\n" + BODY))
assert not son_denetim.rule_issues("post", [im], "Galatasaraylı yıldız Lucas Torreira'nın menajeri konuştu\n\n" + BODY)

# Kaynak yazım hatası
assert "döneminin başlamasına" in aciklama_denetcisi.clean_text(BODY)
print("TÜM TESTLER GEÇTİ")
