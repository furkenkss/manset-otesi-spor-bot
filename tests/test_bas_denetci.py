"""Baş denetçi (son denetimin denetçisi): sahte Instagram ve Gemini ile; ağ yok."""
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.update(IG_USER_ID="1", IG_ACCESS_TOKEN="t", GEMINI_API_KEY="k", GITHUB_REPOSITORY="x/manset-otesi-bot")

import bas_denetci as bd  # noqa: E402

tmp = Path(tempfile.mkdtemp())
bd.KARNE, bd.POSTED = tmp / "karne.json", tmp / "posted.json"
now = datetime(2026, 12, 24, 20, 0, tzinfo=bd.TR)
bd.MAX_REQUESTS_PER_DAY = 40  # test tek günde çok istek yapar; canlı sınır daha dar
URL = "https://ornek.com/gundem/vanda-deprem-aninda-nalbur-dukkani-sallandi-123"
bd.POSTED.write_text(json.dumps({"urls": [URL]}), encoding="utf-8")


def jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (1080, 1350), "navy").save(buf, "JPEG")
    return buf.getvalue()


class Resp:
    def __init__(self, data=None, content=b"", text="", code=200):
        self.status_code, self._data, self.content, self.text = code, data, content, text

    def json(self):
        return self._data


def post(pid, caption, hours=1):
    return {"id": pid, "caption": caption, "media_type": "IMAGE", "media_url": "https://img/" + pid,
            "permalink": f"https://www.instagram.com/p/{pid}/", "timestamp": (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S%z")}


class Web:
    def __init__(self, posts, pub="2026-12-24"):
        self.posts, self.pub = posts, pub

    def get(self, url, **kw):
        if url.endswith("/media"):
            return Resp({"data": [dict(p) for p in self.posts]})
        if url.endswith("/stories"):
            return Resp({"data": []})
        if url.startswith("https://img/"):
            return Resp(content=jpeg())
        return Resp(text=f'<meta property="article:published_time" content="{self.pub}T10:00:00"><p>{"Van depremi haberi. " * 5}</p>')


class Gemini:
    def __init__(self, *answers, code=200):
        self.answers, self.code, self.prompts = list(answers), code, []

    def post(self, url, json=None, **kw):
        self.prompts.append((url, json["contents"][0]["parts"][0]["text"]))
        if self.code != 200:
            return Resp(code=self.code)
        import json as j
        return Resp({"candidates": [{"content": {"parts": [{"text": j.dumps(self.answers.pop(0))}]}}]})


sent = []


def notify(title, body, level="info"):
    sent.append((title, body))


def go(web, gemini, **kw):
    return bd.run(req=web, gemini_req=gemini, notify=notify, now=now, sleep_fn=lambda s: None, **kw)


CAP = "Van'da deprem anında nalbur savaş alanına döndü: Korku dolu\n\nAyrıntılar."
bad = {"baslik": CAP.split("\n")[0], "baslik_tam": False, "olay_tarihi": "20.12.2026", "tarih_kaniti": "Van'da deprem", "sorunlar": []}

# 1) Yarım başlık + bayat olay: doğrulanır, bildirilir, karneye ve derse yazılır
g = Gemini(bad, {"dogrulanan": [1, 2]})
res = go(Web([post("AAA", CAP)]), g)
assert [x["tur"] for x in res[0][1]] == ["yarim_baslik", "bayat_haber"], res
assert "instagram.com/p/AAA" in sent[0][1] and "elle sil" in sent[0][1]
assert g.prompts[0][0] != g.prompts[1][0], "doğrulama başka modelle yapılmalı"
assert "Van depremi haberi" in g.prompts[0][1], "kaynak haber okunmalı"
k = json.loads(bd.KARNE.read_text(encoding="utf-8"))
assert k["gunler"]["2026-12-24"] == {"denetlenen": 1, "kacan": 1, "turler": {"yarim_baslik": 1, "bayat_haber": 1}}
assert "yarım" in bd.lessons(bd.KARNE, now) and bd.lessons(bd.KARNE, now + timedelta(days=9)) == ""

# 2) Aynı gönderiye ikinci kez bakılmaz
assert go(Web([post("AAA", CAP)]), Gemini()) == []

# 3) Doğrulanmayan bulgu ne bildirilir ne ders olur
sent.clear()
res = go(Web([post("BBB", "Merkez Bankası faizi yüzde 30'da tuttu")]),
         Gemini({"baslik": "Faiz", "baslik_tam": True, "sorunlar": [{"tur": "tik_tuzagi", "ne": "x", "guven": 90}]}, {"dogrulanan": []}))
assert res[0][1] == [] and not sent

# 4) Kaynak sayfanın tarihi eskiyse model görmese de yakalanır
res = go(Web([post("CCC", CAP)], pub="2026-12-20"), Gemini({"baslik": "Van'da deprem", "baslik_tam": True, "sorunlar": []}))
assert [x["tur"] for x in res[0][1]] == ["bayat_haber"], res

# 4b) Yazılı kanıtı olmayan "eski haber" iddiası (modelin kendi bilgisi) sayılmaz
res = go(Web([post("KKK", "KAAN ilk uçuşunu başarıyla gerçekleştirdi")]),
         Gemini({"baslik": "KAAN uçtu", "baslik_tam": True, "olay_tarihi": "21.02.2024", "tarih_kaniti": "Şubat 2024'te uçmuştu",
                 "sorunlar": [{"tur": "bayat_haber", "ne": "2024'te oldu", "guven": 99}]}))
assert res[0][1] == [], res

# 4c) Görüntü vaadi olmayan haberde temsili görsel "görüntü yok" sayılmaz
res = go(Web([post("RRR", "KAAN ilk uçuşunu gerçekleştirdi")]),
         Gemini({"baslik": "KAAN uçtu", "baslik_tam": True, "sorunlar": [{"tur": "gorunmeyen_goruntu", "ne": "render", "guven": 95}]}))
assert res[0][1] == [], res

# 5) Kota dolu (429): kayıt yazılmaz, sonraki çalıştırmada yeniden denenir
sent.clear()
res = go(Web([post("DDD", CAP)]), Gemini(code=429))
assert res[0][1] is None and not sent and "DDD" not in json.loads(bd.KARNE.read_text(encoding="utf-8"))["bakilan"]

# 6) Deneme ve bağlantı seçimi: yazmaz, bildirmez
before = bd.KARNE.read_text(encoding="utf-8")
res = go(Web([post("AAA", CAP), post("EEE", CAP)]), Gemini(bad, {"dogrulanan": [1]}), deneme=True, links=["https://www.instagram.com/p/AAA/"])
assert len(res) == 1 and res[0][1] and not sent and bd.KARNE.read_text(encoding="utf-8") == before

# 7) Meta soğumasında Instagram'a gidilmez
bd.POSTED.write_text(json.dumps({"account_guard": {"cooldown_until": now.timestamp() + 60}}), encoding="utf-8")
assert go(None, None) == []

# 8) Günlük karne ertesi gün 07:00'den sonra bir kez
k = json.loads(bd.KARNE.read_text(encoding="utf-8"))
morning = now + timedelta(hours=12)
text = bd.daily_report(k, {"son_denetim": {"gunler": {"2026-12-24": {"onay": 30, "engel": 3}}}}, morning)
assert "kusur" in text and "30 onay" in text and bd.daily_report(k, {}, morning) == ""

# 9) Kota sıfırlanmadan (11:00 TSİ) önce gönderi denetlenmez: sabah haberleri aç kalmasın
early = Gemini()
assert bd.run(req=Web([post("sabah", "Sabah haberi")]), gemini_req=early, notify=notify,
              now=now.replace(hour=7), sleep_fn=lambda s: None) == []

print("TAMAM")
