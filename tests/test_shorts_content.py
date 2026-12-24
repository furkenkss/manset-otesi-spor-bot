"""Shorts içerik kaynağı testleri (ağ yok, sahte requests). Çalıştır: python3 tests/test_shorts_content.py"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gemini_client  # noqa: E402
import shorts_content as sc  # noqa: E402

TR = timezone(timedelta(hours=3))
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=TR)


def check(cond, msg):
    assert cond, msg
    print("OK ", msg)


class Resp:
    def __init__(self, data, code=200):
        self.status_code, self._data = code, data

    def json(self):
        return self._data


class FakeGemini:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), 0

    def post(self, url, **kw):
        self.calls += 1
        a = self.answers.pop(0)
        return Resp({"candidates": [{"content": {"parts": [{"text": json.dumps(a, ensure_ascii=False)}]}}]})


def run_gemini(news, *answers):
    fake = FakeGemini(answers)
    gemini_client._requests = fake
    return sc.build_news_script(news), fake.calls


def table(played=16):
    def ent(i, name, rank, pts, wins, gf, ga):
        stats = {"rank": rank, "points": pts, "gamesPlayed": played, "wins": wins, "pointsFor": gf, "pointsAgainst": ga}
        return {"team": {"id": str(i), "displayName": name}, "stats": [{"name": k, "value": v} for k, v in stats.items()]}
    return {"children": [{"standings": {"entries": [
        ent(1, "Galatasaray", 1, 39, 12, 38, 20), ent(2, "Besiktas", 2, 35, 11, 40, 18),
        ent(3, "Trabzonspor", 3, 34, 11, 32, 12), ent(4, "Amed SFK", 4, 33, 10, 38, 19),
        ent(6, "Fenerbahce", 6, 28, 8, 39, 15)]}}]}


def scoreboard(eid, home, away, hid, aid, date, time_valid=True):
    side = lambda h, i, n: {"homeAway": h, "form": "WWDLW", "team": {"id": str(i), "displayName": n}}
    return {"events": [{"id": eid, "date": date, "competitions": [{
        "timeValid": time_valid, "status": {"type": {"state": "pre"}},
        "competitors": [side("home", hid, home), side("away", aid, away)]}]}]}


def fake_get(boards=None, standings=None, euro=None):
    def get(url, params=None, **kw):
        if "standings" in url:
            return Resp(standings or {}, 200 if standings else 500)
        if "euroleague" in url:
            return Resp(euro or {}, 200 if euro else 500)
        league = url.split("/")[-2]
        return Resp((boards or {}).get((league, (params or {}).get("dates")), {"events": []}))
    return get


def boom(*a, **k):
    raise RuntimeError("ağ yok")


def test_news():
    good = ("Beşiktaş Erkek Basketbol Takımı, ABD'li oyuncu Reggie Perry'yi kadrosuna kattı. Kulüp, 26 yaşındaki "
            "pivot ile sözleşme imzalandığını açıkladı. Kulübün sosyal medya hesabından konuyla ilgili yapı")
    pool = [
        {"d": "2026-12-20", "t": "Eski haber", "s": good, "c": "BASKETBOL"},
        {"d": "2026-12-21", "t": "Beşiktaş, Reggie Perry'yi kadrosuna kattı", "s": good, "c": "BASKETBOL"},
        {"d": "2026-12-22", "t": "Menülü haber", "c": "X",
         "s": "EDITION Türkçe English Français Spor Futbol Gençlerbirliği yarın kupada Bandırmaspor'a konuk olacak."},
        {"d": "2026-12-22", "t": "Yarım haber", "c": "X", "s": "FIFA, Kayserispor'un eski futbolcuları João Mendes ve Majid Ho"},
        {"d": "2026-12-22", "t": "Skor", "s": "", "k": "score"},
        "bozuk",
    ]
    n = sc.pick_news({"weekly_pool": pool}, set(), NOW)
    check(n and n["title"].startswith("Beşiktaş, Reggie") and n["summary"].endswith("açıkladı."),
          "en yeni temiz haber seçilir, kirli/yarım özet atlanır, yarım cümle silinir")
    check(sc.pick_news({"weekly_pool": pool}, {n["key"]}, NOW) is None, "kullanılan anahtar ve eski gün atlanır")
    check(sc.pick_news({}, set(), NOW) is None and sc.pick_news(None, None, None) is None, "veri yoksa None")

    os.environ["GEMINI_API_KEY"] = "sahte"
    ok = {"badge": "TRANSFER", "hook": "Beşiktaş'ta yeni pivot: Reggie Perry",
          "bullets": ["ABD'li oyuncu Reggie Perry kadroya katıldı.", "26 yaşındaki pivot ile sözleşme imzalandı."],
          "cta": "Sence bu transfer nasıl?", "clubs": ["besiktas", "galatasaray"],
          "title": "Beşiktaş, Reggie Perry'yi kadrosuna kattı", "description": "Beşiktaş, Reggie Perry ile sözleşme imzaladı.",
          "hashtags": ["#Beşiktaş", "#Galatasaray", "#Basketbol"]}
    s, calls = run_gemini(n, ok)
    check(s and calls == 1 and s["clubs"] == ["besiktas basket"] and "#Galatasaray" not in s["hashtags"]
          and 3 <= len(s["hashtags"]) <= 5 and s["key"] == n["key"], "geçerli senaryo; kulüpler kaynakla sınırlı")
    for bad, why in (
        ({**ok, "bullets": ["Reggie Perry 27 yaşında.", "Sözleşme imzalandı."]}, "uydurma sayı"),
        ({**ok, "description": "Transferi Mike James de övdü."}, "uydurma özel ad"),
        ({**ok, "description": "Mourinho'nun yorumu merak ediliyor."}, "cümle başı kesmeli özel ad"),
        ({**ok, "hook": "Galatasaray'a karşı yeni silah"}, "kaynakta olmayan kulüp"),
        ({**ok, "hook": "BeÅŸiktaÅŸ transferi"}, "bozuk Türkçe"),
        ({**ok, "cta": "Sence nasıl? \U0001F525"}, "emoji"),
        ({**ok, "hook": "x" * (sc.NEWS_HOOK + 1)}, "uzun hook"),
        ({**ok, "bullets": ["Tek madde."]}, "tek madde"),
    ):
        s, calls = run_gemini(n, bad, bad)
        check(s is None and calls == 2, f"{why} reddedilir (2 deneme)")
    s, calls = run_gemini(n, {"hook": 1}, ok)
    check(s and calls == 2, "ikinci deneme kabul edilir")
    gemini_client._requests = type("R", (), {"post": staticmethod(boom)})
    check(sc.build_news_script(n) is None and sc.build_news_script(None) is None, "ağ hatası/boş haber None")
    os.environ.pop("GEMINI_API_KEY")
    check(sc.build_news_script(n) is None, "anahtar yoksa None")


def test_comparison():
    get = fake_get(standings=table())
    seen, history = set(), []
    for _ in range(10):  # GS, BJK, TS, FB = 6 çift; ilk ikisi zaten içinde
        c = sc.live_comparison(history, NOW, get=get)
        history.append(c["key"])
        seen.add((c["left"], c["right"]))
    check(len(seen) == 6 and history[6].startswith("cmp:2026-12-22:"), "6 çift döner, sonra gün anahtarı")
    check(c["stats"][0][0] == "Puan" and len(c["stats"]) == 4 and "22.12" in c["title"] and len(c["title"]) <= 85
          and len(c["cta"]) <= 45 and c["speech"].count(". ") >= 2, "karşılaştırma alanları")
    check(sc.live_comparison(set(), NOW, get=fake_get(standings=table(played=4))) is None, "5'ten az maçta None")
    check(sc.live_comparison(set(), NOW, get=fake_get()) is None and sc.live_comparison(set(), NOW, get=boom) is None,
          "veri/ağ yoksa None")


def test_match():
    sc.shorts_logo.find = lambda name: object()  # ağ yok: bütün logolar iniyor say
    boards = {("tur.1", "20261222"): scoreboard("1", "Besiktas", "Fenerbahce", 2, 6, "2026-12-22T17:00Z"),
              ("uefa.europa", "20261222"): scoreboard("2", "Galatasaray", "Ajax", 11, 12, "2026-12-22T14:00Z")}
    m = sc.next_big_match(NOW, set(), get=fake_get(boards, table()))
    check(m["badge"] == "DERBİ" and m["hook"] == "Beşiktaş - Fenerbahçe" and m["clubs"] == ["besiktas", "fenerbahce"]
          and "20:00 TSİ" in m["bullets"][0] and m["bullets"][1] == "Yayın: beIN Sports" and "35 puan" in m["bullets"][2],
          "derbi öncelikli: saat, yayıncı, sıra/puan")
    m2 = sc.next_big_match(NOW, {m["key"]}, get=fake_get(boards, table()))
    check(m2["badge"] == "MAÇ GÜNÜ" and "Galatasaray" in m2["hook"] and "Form:" in m2["bullets"][2],
          "kullanılan maç atlanır; Avrupa maçında form")
    small = {("tur.1", "20261222"): scoreboard("5", "Galatasaray", "Konyaspor", 1, 7, "2026-12-22T17:00Z"),
             ("uefa.europa", "20261222"): scoreboard("6", "Samsunspor", "Ajax", 11, 12, "2026-12-22T14:00Z")}
    solo = {"data": [{"utcDate": "2026-12-22T17:00:00Z", "played": False, "local": {"club": {"name": "Maccabi Tel Aviv"}},
                      "road": {"club": {"name": "Anadolu Efes Istanbul"}}}]}
    check(sc.next_big_match(NOW, set(), get=fake_get(small, table(), euro=solo)) is None, "sıradan maçta maç günü videosu yok")
    euro = {"data": [{"utcDate": "2026-12-22T17:00:00Z", "played": False,
                      "local": {"club": {"name": "Besiktas Fibabanka Istanbul"}},
                      "road": {"club": {"name": "Fenerbahce Beko Istanbul"}}}]}
    e = sc.next_big_match(NOW, set(), get=fake_get(euro=euro))
    check(e["badge"] == "DERBİ" and e["clubs"] == ["besiktas basket", "fenerbahce basket"]
          and e["bullets"][1] == "Yayın: S Sport", "EuroLeague derbisi")
    sc.shorts_logo.find = lambda name: None if "Fenerbahçe" in name else object()
    check(sc.next_big_match(NOW, {m2["key"]}, get=fake_get(boards, table())) is None, "bir takımın logosu yoksa maç videosu yapılmaz")
    sc.shorts_logo.find = lambda name: object()
    late = {("tur.1", "20261224"): scoreboard("3", "Galatasaray", "Fenerbahce", 1, 6, "2026-12-24T17:00Z")}
    tbd = {("tur.1", "20261222"): scoreboard("4", "Galatasaray", "Fenerbahce", 1, 6, "2026-12-22T17:00Z", False)}
    check(sc.next_big_match(NOW, set(), get=fake_get(late)) is None
          and sc.next_big_match(NOW, set(), get=fake_get(tbd)) is None
          and sc.next_big_match(NOW, set(), get=boom) is None, "30 saat dışı, saati belirsiz, ağ hatası None")


def test_history():
    events = sc.sports_history.load_events()
    built = [sc._history_script(x, "TARİHTE BUGÜN") for x in events]
    ok = [b for b in built if b]
    check(len(ok) >= 20 and all(sc._script_ok(b) for b in ok),
          f"arşivin {len(ok)}/{len(events)} olayı sınırlara sığar")
    day = datetime(2026, 12, 18, 10, 0, tzinfo=TR)
    h = sc.history_story(day, set())
    check(h and h["badge"] == "TARİHTE BUGÜN" and "2022" in h["title"], "bugünün olayı")
    h2 = sc.history_story(day, {h["key"]})
    check(h2 is None, "kullanılan olay tekrar çıkmaz, yakın günün olayı alınmaz")
    check(sc.history_story(datetime(2026, 12, 20, 10, 0, tzinfo=TR), set()) is None, "o gün olay yoksa tarih videosu yok")
    check(sc.history_story(None, set()) is None, "hatalı girişte None")


def test_quiz():
    q = {"question": "Soru?", "options": ["a", "b", "c", "d"], "correct_index": 1, "fact": "Bilgi.", "clubs": []}
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "quiz.json"
        p.write_text(json.dumps([{**q, "id": "1"}, {**q, "id": "2"}, {**q, "id": "3", "options": ["a"]},
                                 {**q, "id": "4", "correct_index": 4}, "bozuk"]), encoding="utf-8")
        check([x["id"] for x in sc.load_quiz_bank(p)] == ["1", "2"], "bozuk soru atlanır")
        check(sc.pick_quiz({"quiz:1"}, path=p)["id"] == "2", "kullanılmayan seçilir")
        check(sc.pick_quiz(["quiz:2", "quiz:1"], path=p)["id"] == "2", "hepsi kullanıldıysa en eski")
        check(sc.pick_quiz({"quiz:1", "quiz:2"}, path=p) is not None, "set geçmiş de kabul")
        check(sc.load_quiz_bank(Path(tmp) / "yok.json") is None
              and sc.pick_quiz([], path=Path(tmp) / "yok.json") is None, "banka yoksa None")


def main():
    for fn in (test_news, test_comparison, test_match, test_history, test_quiz):
        fn()
    print("Tüm testler geçti.")


if __name__ == "__main__":
    main()
