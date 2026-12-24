"""Yarım başlık, görüntüden ibaret ve eski olay (24.12.2026 Van deprem Reels'i). Çalıştır: python tests/test_yarim_baslik.py"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import category_desks as desks  # noqa: E402
import isimsiz  # noqa: E402

fails = []


def check(cond, name):
    print(("GEÇTİ " if cond else "KALDI ") + name)
    if not cond:
        fails.append(name)


VAN = "Van'da deprem anında nalbur savaş alanına döndü: Korku dolu anlar kamerada"
s = desks.strip_video_promise_title
check(s(VAN) == "Van'da deprem anında nalbur savaş alanına döndü", "vaat taşıyan parça bütünüyle atılır")
check(s("Feci kazada dehşet anları kameraya yansıdı") == "Feci kazada dehşet anları kameraya yansıdı", "yarım kalacaksa dokunulmaz")
check(s("Ankara'da sel suları yolu kapattı, o anlar kamerada") == "Ankara'da sel suları yolu kapattı", "tam cümle kalıyorsa vaat silinir")
art = {"title": VAN, "summary": "Van'da 20-21 Aralık'ta 5.4 büyüklüğünde deprem oldu."}
desks.desk_review(art)
check(art.get("video_haberi") is True, "görüntü haberi işaretlenir")
check(desks.only_old_dates("20-21 Aralık'taki deprem", date(2026, 12, 24)), "4 gün önceki olay eski")
check(not desks.only_old_dates("24 Aralık'ta deprem", date(2026, 12, 24)), "bugünkü olay yeni")
check(not desks.only_old_dates("31 Aralık'ta deprem", date(2027, 1, 1)), "yıl başında dünkü olay yeni")


def gemini(**extra):
    out = {"anlasiliyor": True, "baslik": "", "bilgi_var": True, "ozet": "", **extra}

    def gen(payload, timeout=0):
        class R:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}

        return R(), "m"

    return gen


TEXT = "Van'da 5.4 büyüklüğündeki deprem sırasında bir nalbur dükkânında raflar devrildi, ürünler yere saçıldı."


def run(title, gen, **more):
    a = {"title": title, "summary": TEXT, "link": "", **more}
    isimsiz.reset_state()
    return isimsiz.apply(a, gen, fetch_text=None), a


short = "Van'da deprem anında nalbur savaş alanına döndü"
check(not run(short, gemini())[0], "abartılı başlığın sadesi yoksa paylaşılmaz")
ok, a = run(short, gemini(baslik="Van'da deprem sırasında nalbur dükkânında raflar devrildi"))
check(ok and a["title"] == "Van'da deprem sırasında nalbur dükkânında raflar devrildi", "sade başlıkla paylaşılır")
check(not run(short, gemini(yalniz_goruntu=True), video_haberi=True)[0], "yalnız görüntüden ibaret haber atlanır")
old = (isimsiz._today() - timedelta(days=4)).strftime("%d.%m")
plain = "Van'da deprem sırasında nalbur dükkânında raflar devrildi"
check(not run(plain, gemini(olay_gunu=old))[0], "4 gün önceki olay atlanır")
check(run(plain, gemini(olay_gunu=isimsiz._today().strftime("%d.%m")))[0], "bugünün olayı geçer")
check(not run(short, None)[0] and isimsiz.temporary(), "yapay zekâ yokken abartılı başlık bekletilir")
sys.exit(1 if fails else 0)
