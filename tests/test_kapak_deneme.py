# -*- coding: utf-8 -*-
"""Reels kapağı, deneme Reels'i ve e-posta uyarısı (24.12.2026). Çalıştırma: python tests/test_kapak_deneme.py"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

import acil_eposta
import deneme_reels
import kapak


class Resp:
    def __init__(self, status, body):
        self.status_code, self.text = status, body


def at(day, hour):
    return datetime(2026, 12, day, hour, 0, tzinfo=deneme_reels.TSI)


def test_deneme_takvimi_ve_siniri():
    data = {}
    assert deneme_reels.params(data, at(24, 20)) == {}, "deneme 25'inde başlar"
    assert deneme_reels.params(data, at(25, 10)) == {}
    assert "SS_PERFORMANCE" in deneme_reels.params(data, at(25, 11))["trial_params"]
    deneme_reels.record(data, "1", at(25, 11))
    assert deneme_reels.params(data, at(25, 16)) == {}, "ikinci deneme 17:00'den sonra"
    assert deneme_reels.params(data, at(25, 17))
    deneme_reels.record(data, "2", at(25, 17))
    assert deneme_reels.params(data, at(25, 22)) == {}, "günde en çok 2"
    assert deneme_reels.params(data, at(31, 12))
    assert deneme_reels.params(data, datetime(2027, 1, 1, 12, tzinfo=deneme_reels.TSI)) == {}
    deneme_reels.note_refused(data, "x")
    assert deneme_reels.params({"deneme_reels": data["deneme_reels"]}, datetime.now(deneme_reels.TSI)) == {}


def test_ret_ayrimi():
    err = lambda code, sub=0: json.dumps({"error": {"code": code, "error_subcode": sub, "message": "x"}})
    assert deneme_reels.refused(Resp(400, err(100)))
    assert deneme_reels.refused(Resp(403, err(10)))
    for bad in (Resp(400, err(4, 2207051)), Resp(400, err(200, 5258005)), Resp(400, err(9004, 2207052)),
                Resp(400, err(100, 33)), Resp(400, err(100, 2207052)), Resp(400, err(190)), Resp(500, err(100)),
                Resp(200, '{"id":"1"}')):
        assert not deneme_reels.refused(bad), bad.text


def test_kapak():
    with tempfile.TemporaryDirectory() as d:
        photo = Path(d) / "p.jpg"
        Image.new("RGB", (1600, 900), (90, 120, 160)).save(photo)
        out = kapak.build(Path(d) / "yok.mp4", Path(d) / "k.jpg", "Emekli maaşına yapılacak zam için gözler 5 Ocak'ta açıklanacak enflasyon verisine çevrildi",
                          chip="ekonomi", photo=photo)
        assert out and Image.open(out).size == (1080, 1920)
        assert kapak.build(Path(d) / "yok.mp4", Path(d) / "u.jpg", "çok uzun başlık " * 60, photo=photo) is None
        assert kapak.build(Path(d) / "yok.mp4", Path(d) / "b.jpg", "") is None
        video = Path(d) / "v.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1080x1920:d=2", "-pix_fmt", "yuv420p",
                        str(video)], check=True)
        assert kapak.build(video, Path(d) / "s.jpg", "Galatasaray 2-1 Fenerbahçe", profile="sport",
                           chip="maç sonu", logos=[Image.new("RGBA", (50, 50), (255, 0, 0, 255))])


def fake_api(issues, calls):
    def api(method, path, body=None):
        calls.append((method, path, body))
        return issues if method == "GET" else {"number": 9}
    return api


def test_acil_eposta():
    noon = at(25, 12).timestamp()
    lost = {"account_guard": {"access_lost": {"active": True, "since": 100}, "log": [[noon - 60, "feed"]]}}
    calls = []
    assert acil_eposta.sync(lost, "sahip", noon, fake_api([], calls)) == ["aç: erisim"]
    body = calls[-1][2]["body"]
    assert body.startswith("@sahip ") and "<!-- acil:erisim:100 -->" in body
    # Aynı olay için ikinci e-posta yok (kayıt kapatılmış olsa da)
    old = [{"number": 1, "state": "closed", "body": body}]
    assert acil_eposta.sync(lost, "sahip", noon, fake_api(old, [])) == []
    # Erişim dönünce kayıt kapanır
    ok = {"account_guard": {"access_lost": {"active": False}, "log": [[noon - 60, "feed"]]}}
    assert acil_eposta.sync(ok, "sahip", noon, fake_api([{"number": 1, "state": "open", "body": body}], [])) == ["kapat: erisim"]
    # Sessizlik: gündüz 6 saat paylaşım yoksa uyarır, gece ve soğumada uyarmaz
    silent = {"account_guard": {"log": [[noon - 7 * 3600, "feed"]]}}
    assert "durdu" in acil_eposta.conditions(silent, noon)
    assert acil_eposta.conditions(silent, at(25, 3).timestamp()) == {}
    assert acil_eposta.conditions({"account_guard": {"log": [], "cooldown_until": noon + 60}}, noon) == {}
    calls = []
    acil_eposta.sync(silent, "sahip", noon, fake_api([], calls))
    durdu = [{"number": 2, "state": "open", "body": calls[-1][2]["body"]}]
    assert acil_eposta.sync(silent, "sahip", at(26, 3).timestamp(), fake_api(durdu, [])) == [], "gece kapanmaz"
    silent["account_guard"]["log"].append([noon + 600, "story"])
    assert acil_eposta.sync(silent, "sahip", noon + 900, fake_api(durdu, [])) == ["kapat: durdu"]


def test_liste_kapagi():
    import kart_anim
    import post_reels
    with tempfile.TemporaryDirectory() as d:
        card = Path(d) / "c.jpg"
        Image.new("RGB", (1080, 1350), (20, 30, 60)).save(card, comment=kart_anim.comment([(50, 200, 1000, 300)]))
        out = post_reels.cover(card, Path(d) / "k.jpg")
        assert out and Image.open(out).size == (1080, 1920)
        Image.new("RGB", (1080, 1350)).save(card)
        assert post_reels.cover(card, Path(d) / "k2.jpg") is None


def test_son_denetim_kapagi_okur():
    import son_denetim
    seen = {}

    def ask(prompt, pics, *a, **k):
        seen["n"], seen["prompt"] = len(pics), prompt
        return None

    saved = son_denetim._ask, son_denetim.reel_frames, son_denetim.current_article
    son_denetim._ask = ask
    son_denetim.reel_frames = lambda v: [Image.effect_noise((720, 1280), 60).convert("RGB")]
    son_denetim.current_article = None
    try:
        with tempfile.TemporaryDirectory() as d:
            cover, video = Path(d) / "k.jpg", Path(d) / "v.mp4"
            Image.effect_noise((1080, 1920), 60).convert("RGB").save(cover)
            video.write_bytes(b"x")
            son_denetim.gate("reel", None, "Uzun ve düzgün bir haber açıklaması burada", "@h", video=video, cover=cover)
    finally:
        son_denetim._ask, son_denetim.reel_frames, son_denetim.current_article = saved
    assert seen["n"] == 2 and "kapağı" in seen["prompt"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name}: tamam")
