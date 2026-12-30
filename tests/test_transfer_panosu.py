"""Devre arası transfer panosu (30.12.2026): yalnız resmi hareket, doğru kulüp, tekrar yok. Çalıştır: python3 tests/test_transfer_panosu.py"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import isimsiz
import transfer_panosu as p

TR = timezone(timedelta(hours=3))
NOW = datetime(2027, 1, 10, 12, tzinfo=TR)


class _Resp:
    def __init__(self, text="", obj=None):
        self.status_code, self.text, self.obj = 200, text, obj

    def json(self):
        return self.obj


def _gemini(names):
    """names: {başlıkta geçen parça: [adlar]}"""
    def gen(payload, timeout=0):
        lines = payload["contents"][0]["parts"][0]["text"].split("\n")
        found = [{"i": int(ln.split(".")[0]), "oyuncular": v} for ln in lines if ln[:1].isdigit()
                 for k, v in names.items() if k in ln]
        return _Resp(obj={"candidates": [{"content": {"parts": [{"text": json.dumps({"haberler": found})}]}}]}), "m"
    return gen


def _see(title, source="NTV", tier=1, day=5, summary="Kulüp resmi açıklama yaptı. Forvet için sözleşme imzalandı.", month=1, year=2027):
    p.see(title, summary, source, datetime(year, month, day, 12, tzinfo=TR).timestamp(), f"https://x/{source}/{title}", tier)


def _run(names):
    data = {}
    p.harvest(data, NOW)
    p.extract(data, _gemini(names))
    return data, p.moves(data)


def test_yon_ve_kulup():
    cases = [
        ("Fenerbahçe, Ali Örnek transferini resmen açıkladı", {"Fenerbahçe": "geldi"}),
        ("Resmen: Ali Örnek Fenerbahçe'de", {"Fenerbahçe": "geldi"}),
        ("Ali Örnek Fenerbahçe'ye imza attı", {"Fenerbahçe": "geldi"}),
        ("Fenerbahçe, Trabzonspor'dan Ali Örnek'i kadrosuna kattı", {"Fenerbahçe": "geldi", "Trabzonspor": "gitti"}),
        ("Beşiktaş, Ali Örnek'i Rizespor'a resmen kiraladı", {"Beşiktaş": "gitti"}),
        ("Trabzonspor'da Ali Örnek ile yollar resmen ayrıldı", {"Trabzonspor": "gitti"}),
        ("Galatasaray, Ali Örnek ile yollarını ayırdı", {"Galatasaray": "gitti"}),
        ("Ali Örnek resmen Galatasaray'dan ayrıldı", {"Galatasaray": "gitti"}),
        ("Ali Örnek Fenerbahçe'ye veda etti", {"Fenerbahçe": "gitti"}),
        ("Galatasaray'dan resmi açıklama: Ali Örnek", {}),
        ("Galatasaray, Milan'a 10 milyon ödeyip Ali Örnek'i transfer etti", {}),
        ("Fenerbahçe'de Ali Örnek Rizespor'a kiralandı", {"Fenerbahçe": "gitti"}),
        ("Samsunspor, Fenerbahçe ile anlaştı: Ali Örnek kiralık", {"Fenerbahçe": None}),
        ("Rizespor, Galatasaray'ın rakibinden Ali Örnek'i kiraladı", {"Galatasaray": None}),
    ]
    for title, want in cases:
        for club in p.BIG4:
            assert p.direction(club, title) == want.get(club), (title, club, p.direction(club, title))


def test_iddia_ve_yakin_girmez():
    for title in ("Fenerbahçe, Ali Örnek ile anlaşmaya yakın", "İddia: Ali Örnek resmen Fenerbahçe'de",
                  "Fenerbahçe, Ali Örnek transferini açıklayacak mı?", "Fenerbahçe'nin teklif yaptığı Ali Örnek resmen açıkladı",
                  "Fenerbahçe, Ali Örnek'in sözleşmesini resmen uzattı", "Fenerbahçe Beko, Ali Örnek'i kadrosuna kattı"):
        _see(title)
        _see(title, "A Spor")
    data, rows = _run({"Ali Örnek": ["Ali Örnek"]})
    assert rows == [] and not data["transfer_panosu"].get("kanit")


def test_iki_kaynak_tekrar_yok_grup_tek():
    _see("Fenerbahçe, Ali Örnek transferini resmen açıkladı", "Fotomaç", 2)
    _see("Ali Örnek resmen Fenerbahçe'de", "A Spor")           # aynı yayın grubu: tek kaynak
    data, rows = _run({"Ali Örnek": ["Ali Örnek"]})
    assert rows == []
    _see("Resmen: Ali Örnek Fenerbahçe'de", "NTV")
    _see("Örnek resmen Fenerbahçe'de", "TRT Haber", day=6)       # yalnız soyad: aynı hareket
    p.harvest(data, NOW)
    p.extract(data, _gemini({"Ali Örnek": ["Ali Örnek"], "Örnek resmen": ["Örnek"]}))
    rows = p.moves(data)
    assert [(m["oyuncu"], m["kulup"], m["yon"], m["kiralik"]) for m in rows] == [("Ali Örnek", "Fenerbahçe", "geldi", False)]
    assert rows[0]["kaynak"] and len(p.moves(data)) == 1
    assert p.new_moves(data, rows) and p.due(data, NOW)
    p.mark_done(data, NOW, rows)
    assert not p.new_moves(data, rows) and not p.due(data, NOW) and p.due(data, NOW + timedelta(days=1))


def test_celiski_uydurma_ad_ve_donem():
    _see("Ali Örnek resmen Beşiktaş'ta", "NTV")
    _see("Ali Örnek resmen Beşiktaş'ta", "TRT Haber")
    _see("Beşiktaş, Ali Örnek ile yollarını resmen ayırdı", "Sözcü Spor")
    assert _run({"Ali Örnek": ["Ali Örnek"]})[1] == []
    _see("Ali Örnek resmen Beşiktaş'ta", "NTV")
    _see("Ali Örnek resmen Beşiktaş'ta", "TRT Haber")
    assert _run({"Ali Örnek": ["Lionel Messi"]})[1] == []          # metinde olmayan ad
    for month, year, day in ((12, 2026, 28), (2, 2027, 6)):        # dönem dışı
        _see("Ali Örnek resmen Beşiktaş'ta", "NTV", day=day, month=month, year=year)
        _see("Ali Örnek resmen Beşiktaş'ta", "TRT Haber", day=day, month=month, year=year)
        assert _run({"Ali Örnek": ["Ali Örnek"]})[1] == []
    _see("Ali Örnek resmen Beşiktaş'ta", "NTV", day=30, month=12, year=2026)   # aralıkta açıklanan ocakta yinelenirse
    _see("Ali Örnek resmen Beşiktaş'ta", "NTV", day=2)
    _see("Ali Örnek resmen Beşiktaş'ta", "TRT Haber", day=2)
    assert _run({"Ali Örnek": ["Ali Örnek"]})[1] == []
    assert not p.due({}, datetime(2026, 12, 31, 12, tzinfo=TR))


def test_resmi_site_tek_basina():
    rss = ('<rss><channel><item><title>Transfer Açıklaması</title><link>https://www.galatasaray.org/haber/futbol/a/1</link>'
           '<pubDate>Tue, 05 Jan 2027 12:00:00 GMT</pubDate></item></channel></rss>')
    for body, want in (("Profesyonel futbolcu Ali Örnek'in Örnek Kulübü'nden transferi konusunda anlaşmaya varılmıştır.", "geldi"),
                       ("Profesyonel futbolcumuz Ali Örnek'in kiralık olarak Örnek Kulübü'ne transferi konusunda anlaşılmıştır.", "gitti"),
                       ("Ali Örnek'in transferi için görüşmelere başlanmıştır.", None)):
        page = f'<div class="single_content_full"><p>{body}</p></div>'
        data = {}
        p.see_official(data, NOW, get=lambda url, **kw: _Resp(rss if url.endswith(".rss") else page))
        p.harvest(data, NOW)
        p.extract(data, _gemini({"Transfer": ["Ali Örnek"]}))
        rows = p.moves(data)
        assert [m["yon"] for m in rows] == ([want] if want else []), (body, rows)
        if want == "gitti":
            assert rows[0]["kiralik"]


def test_pano_sayfalari_ve_aciklama():
    logo = lambda club, size: Image.new("RGBA", (size, size))  # noqa: E731
    rows = [{"oyuncu": f"Örnek Oyuncu {i}", "kulup": p.BIG4[i % 2], "yon": "geldi" if i % 3 else "gitti", "kiralik": i == 1,
             "tarih": "2027-01-05"} for i in range(14)]
    c = p.content(rows, logo)
    shown = [r[0].split("\n")[0] for s in c["scenes"][1:] for r in s["rows"]]
    assert sorted(shown) == sorted(m["oyuncu"] for m in rows)     # hiçbiri kesilmez
    assert all(len(s["rows"]) <= p.PER_PAGE for s in c["scenes"])
    assert all(m["oyuncu"] in c["caption"] for m in rows) and "kiralık" in c["caption"]
    assert not isimsiz.find(c["caption"].split("\n")[0], c["caption"])
    assert "yorum" not in c["caption"].lower() and "etiketle" not in c["caption"].lower()
    assert len(p.content(rows[:3], logo)["scenes"]) == 1          # az hareket: tek tablo
    assert p.content([], logo) is None and p.content(rows, lambda *a: None) is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            p._seen.clear()
            fn()
            print("ok", name)
    print("TÜM TESTLER GEÇTİ")
