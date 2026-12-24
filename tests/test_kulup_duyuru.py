# -*- coding: utf-8 -*-
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kulup_duyuru as k  # noqa: E402

RSS = """<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
<item><link>http://www.galatasaray.org/haber/basketbol/kadin-basketbol/kamuoyuna-duyuru/1</link><title>Kamuoyuna duyuru</title>
<pubDate>Wed, 23 Dec 2026 14:05:00 GMT</pubDate></item>
<item><link>http://www.galatasaray.org/haber/basketbol/x/2</link><title>Maç biletleri satışta</title><pubDate>Wed, 23 Dec 2026 13:00:00 GMT</pubDate></item>
</channel></rss>"""
PAGE = """<div class="single_content_full"><p>23 Aralık 2026 Çarşamba 14:05</p><p>Kamuoyuna duyuru</p>
<p>Ba&#351;antren&#246;r&#252; Fr&#233;d&#233;ric Dusart ile yollarımızı ayırma kararı alınmıştır.</p>
<p>Kamuoyunun bilgisine sunarız.</p><p>Galatasaray Spor Kulübü</p><div class="related_news_block"><p>Başka haber.</p></div></div>"""


class _R:
    status_code = 200

    def __init__(self, text):
        self.text = text


def _get(url, **kw):
    return _R(RSS if url.endswith(".rss") else PAGE)


def test_okuma_ve_reklam_elemesi():
    now = datetime(2026, 12, 23, 15, 0, tzinfo=k.TR_TZ)
    items = k.fetch_items({}, now, get=_get)
    assert [i["title"] for i in items] == ["Kamuoyuna duyuru"]
    assert items[0]["published"].hour == 14  # "GMT" etiketi aslında Türkiye saati
    assert items[0]["body"] == "Başantrenörü Frédéric Dusart ile yollarımızı ayırma kararı alınmıştır."
    assert k.pick(items, {}, now)
    assert not k.pick(items, {}, now + timedelta(hours=30))


def test_secim():
    assert k.wanted("Kamuoyuna duyuru", "Kararı alınmıştır.")
    assert not k.wanted('Okan Buruk: "Önemli bir tecrübe oldu"', "Açıklama.")
    assert not k.wanted("Sponsorluk anlaşması açıklaması", "Metin.")
    assert not k.wanted("Galatasaray 7-0 Muş Spor", "Maç.")


def test_kota_ve_tekrar():
    now = datetime(2026, 12, 23, 15, 0, tzinfo=k.TR_TZ)
    data = {}
    k.mark(data, {"url": "a", "club": "Galatasaray"}, now)
    assert not k.quota_ok(data, now + timedelta(minutes=30), "Galatasaray")
    assert k.quota_ok(data, now + timedelta(minutes=61), "Galatasaray")
    k.mark(data, {"url": "b", "club": "Galatasaray"}, now + timedelta(hours=2))
    assert not k.quota_ok(data, now + timedelta(hours=4), "Galatasaray")
    assert "a" in data["kulup_duyuru"]["seen"]


def test_metin_cumle_ortasindan_kesilmez():
    body = "Birinci cümle tamam. " + "İkinci cümle çok uzun " * 30 + "."
    assert k.excerpt(body, 100) == "Birinci cümle tamam."
    assert k.excerpt("Noktasız metin " * 40, 100) == ""


def test_aciklama_ilk_satiri_son_denetimden_gecer():
    for title in ("Kamuoyuna duyuru", "Yuvana hoş geldin Ekrem Memnun!"):
        item = {"club": "Galatasaray", "title": title, "url": "https://www.galatasaray.org/haber/basketbol/a/1",
                "body": "Başantrenörü Frédéric Dusart ile yollarımızı ayırma kararı alınmıştır."}
        first = k.caption(item).split("\n")[0]
        assert not k.isimsiz.find(first) and ("Dusart" in first or "Ekrem" in first)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK", name)
