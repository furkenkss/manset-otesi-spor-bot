"""YouTube karışım denemesi (25-31.12.2026): slot → tür, sıralama tekrarı, TikTok ve maket gol yolu."""
import datetime
import json

import shorts_generator
import shorts_siralama as s
import tiktok_telegram
import youtube_mac_sonu

TR = datetime.timezone(datetime.timedelta(hours=3))
IN = datetime.datetime(2026, 12, 26, 13, 7, tzinfo=TR)


def test_slot_modes_only_during_trial():
    assert s.trial_mode("donusum", "slot:2026-12-25:1007", IN) == "siralama"
    assert s.trial_mode("gunun_ozel", "slot:2026-12-26:1437", IN) == "oyun_turu"
    assert s.trial_mode("quiz", "slot:2026-12-31:1807", IN) == "yildiz"
    assert s.trial_mode("quiz", "slot:2026-12-26:1223", IN) == "quiz"
    assert s.trial_mode("kariyer", "slot:2026-12-26:1623", IN) == "kariyer"
    assert s.trial_mode("donusum", "slot:2026-12-24:1007", IN) == "donusum"
    assert s.trial_mode("donusum", "slot:2027-01-01:1007", IN) == "donusum"
    assert s.trial_mode("quiz", "", IN) == "quiz"  # elle çalıştırma


def test_every_trial_mode_has_a_chain_ending_in_fallback():
    for mode in s.SLOT_MODES.values():
        assert shorts_generator.CHAIN[mode][-1] == "quiz"
        assert mode in shorts_generator.NO_CAREER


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
