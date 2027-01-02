"""YouTube karışım planı: slot → tür, sıralama tekrarı, TikTok ve maket gol yolu."""
import datetime
import json

import shorts_generator
import shorts_siralama as s
import tiktok_telegram
import youtube_mac_sonu

TR = datetime.timezone(datetime.timedelta(hours=3))
IN = datetime.datetime(2026, 12, 26, 13, 7, tzinfo=TR)


def test_slot_plan_rotates_and_never_repeats_in_a_day():
    for day in ("2026-12-30", "2026-12-31", "2027-03-01", "2027-03-02"):
        modes = [s.slot_mode("x", f"slot:{day}:{slot}") for slot in s.SLOT_PLAN]
        assert len(set(modes)) == 5 and "kariyer" in modes and "yildiz" in modes
    a, b = (s.slot_mode("x", f"slot:2027-01-0{d}:1007") for d in (1, 2))
    assert {a, b} == {"zirve", "siralama"}
    assert s.slot_mode("quiz", "") == "quiz"  # elle çalıştırma


def test_every_planned_mode_has_a_chain_ending_in_fallback():
    for plan in s.SLOT_PLAN.values():
        for mode in plan:
            if mode != "kariyer":
                assert "quiz" in shorts_generator.CHAIN[mode]  # içerik bulunamazsa son çare
                assert mode == "quiz" or mode in shorts_generator.NO_CAREER


def test_ranking_rotation_prefers_unused_then_oldest():
    used = ["ranking:2026-12-25:puan:tur.1:288", "ranking:2026-12-26:gol:tur.1:288"]
    assert s._order(used)[0] == ("deger", "dunya")
    assert s._order(used)[-2:] == [("puan", "tur.1"), ("gol", "tur.1")]


def test_ranking_skips_same_table(monkeypatch):
    rows = [{"ad": f"T{i}", "mac": 16} for i in range(18)]
    monkeypatch.setattr(s.hs, "fetch_table", lambda lg, get: rows)
    assert s._league_item("puan", "tur.1", ["ranking:2026-12-25:puan:tur.1:288"], IN, {}, None) is None


def test_tiktok_replaces_ranking_video(tmp_path):
    meta = tmp_path / "m.json"
    meta.write_text(json.dumps({"kind": "ranking", "item": {"key": "ranking:x"}}), encoding="utf-8")
    assert tiktok_telegram.from_short(meta, [], IN) == ()


def test_goal_model_video_can_be_queued(tmp_path, monkeypatch):
    monkeypatch.setenv("DRY_RUN", "1")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    try:
        assert youtube_mac_sonu.queue(video, "Gol", "Açıklama", "maket|2026-12-26|A|B", "goal_model")
    finally:
        youtube_mac_sonu._queue.clear()


def test_subscribe_band_keeps_length_and_audio(tmp_path):
    import subprocess
    video = str(tmp_path / "v.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=navy:s=1080x1920:d=9:r=10", "-f", "lavfi",
                    "-i", "sine=d=9", "-shortest", "-pix_fmt", "yuv420p", video], check=True)
    before = shorts_generator._probe_duration(video)
    shorts_generator.add_subscribe_band(video)
    assert abs(shorts_generator._probe_duration(video) - before) < .3
    probe = shorts_generator.shorts_denetim._probe(video)
    assert {s["codec_type"] for s in probe["streams"]} == {"video", "audio"}


def test_rules_video_is_not_picked_automatically(monkeypatch):
    """Kural anlatımı en az izlenen türdü (2.01.2027 ölçümü): zamanlı turlarda yedek olarak da gelmez."""
    seen = []
    monkeypatch.setattr(shorts_generator.shorts_oyun, "pick_game", lambda h, n, kinds=None: seen.append(kinds) or {"key": "x"})
    monkeypatch.setattr(shorts_generator, "_load_posted", dict)
    monkeypatch.setattr(shorts_generator.shorts_content, "pick_news", lambda *a: None)
    assert shorts_generator.pick_content("zirve", [], IN)[0] == "game" and seen.pop() == ["race"]
    shorts_generator.pick_content("oyun_turu", [], IN)
    assert "rules" not in seen.pop()
