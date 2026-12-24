"""Shorts üretici, yükleyici ve zamanlama testleri (ağ yok). Çalıştır: python3 tests/test_shorts_uretici.py"""
import json, os, re, sys, tempfile, types
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
# Google kütüphaneleri yerelde kurulu olmayabilir
for name, attrs in {"google": [], "google.oauth2": [], "google.oauth2.credentials": ["Credentials"], "googleapiclient": [],
                    "googleapiclient.discovery": ["build"], "googleapiclient.errors": ["HttpError"],
                    "googleapiclient.http": ["MediaFileUpload"]}.items():
    mod = types.ModuleType(name)
    for a in attrs:
        setattr(mod, a, type(a, (Exception,), {}))
    sys.modules[name] = mod
import cronjob_sync  # noqa: E402
import shorts_content as sc  # noqa: E402
import shorts_denetim  # noqa: E402
import shorts_generator as g  # noqa: E402
import yt_uploader as yt  # noqa: E402

NOW = datetime(2026, 12, 22, 13, 7, tzinfo=sc.TR_TZ)
SCRIPT = {"badge": "GÜNDEM", "hook": "Kısa başlık", "bullets": ["Bir.", "İki."], "cta": "Ne dersin?", "clubs": [],
          "title": "Haber başlığı", "description": "Açıklama.", "hashtags": ["#Spor"], "key": "news:b"}


def test_chain():
    sc.next_big_match = lambda *a, **k: None
    sc.history_story = lambda *a, **k: None
    sc.live_comparison = lambda *a, **k: None
    real_game, g.shorts_oyun.pick_game = g.shorts_oyun.pick_game, lambda *a, **k: None
    g.shorts_siralama.pick = lambda *a, **k: None
    # Doğrulamadan geçmeyen ilk haber atlanır, ikincisi kullanılır
    sc.pick_news = lambda p, h, n: next(({"key": k} for k in ("news:a", "news:b") if k not in h), None)
    sc.build_news_script = lambda n: SCRIPT if n["key"] == "news:b" else None
    assert g.pick_content("news", [], NOW) == ("news", SCRIPT)
    # Haber yoksa başlık da içerik de quiz olur ("Güncel Spor Gündemi" başlığıyla quiz çıkmıyor)
    sc.build_news_script = lambda n: None
    kind, item = g.pick_content("news", [], NOW)
    meta = g.build_meta(kind, item)
    assert kind == "quiz" and meta["title"] == item["question"] and meta["key"].startswith("quiz:")
    assert "\\n" not in meta["description"] and "\n" in meta["description"]
    for mode in set(g.CHAIN) - {"kariyer"}:
        assert g.pick_content(mode, [], NOW)[0] == "quiz"
    # Dönüşüm: sıradan haber atlanır, kesinleşmiş büyük olay haber olur; yoksa oyun
    g.shorts_oyun.pick_game = real_game
    kind, item = g.pick_content("kariyer", ["race:2026-12-21:tur.1:16", "sim:2026-12-21:x"], NOW)
    meta = g.build_meta(kind, item)
    assert (kind, item["type"]) == ("game", "career") and item["name"] not in meta["title"] + meta["description"]
    assert g.AI_VOICE_NOTE not in meta["description"]
    # Futbolcu tekrar çıkmaz: diğer turlar kariyer bankasını harcamaz
    asked = []
    g.shorts_oyun.pick_game = lambda h, n, kinds=None: asked.append(kinds)
    for mode in ("donusum", "gunun_ozel", "game"):
        assert g.pick_content(mode, [], NOW)[0] == "quiz"
    assert "career" not in asked[0] + asked[1] and "logoquiz" in asked[0] and asked[2] is None
    g.shorts_oyun.pick_game = real_game
    news = {"news:a": "Sıradan haber", "news:b": "Galatasaray, X'i resmen kadrosuna kattı"}
    sc.pick_news = lambda p, h, n: next(({"key": k, "title": t} for k, t in news.items() if k not in h), None)
    sc.build_news_script = lambda n: SCRIPT
    assert g.pick_content("donusum", [], NOW) == ("news", SCRIPT)
    assert not sc.is_big_news({"title": "Fenerbahçe'ye resmen teklif iddiası"})
    assert not sc.is_big_news({"title": "Beşiktaş'tan maç açıklaması"})


def test_quiz_rotation():
    hist, n = [], len(sc.load_quiz_bank())
    for _ in range(n):
        hist.append(sc.pick_quiz(hist)["key"])
    assert n >= 85 and len(set(hist)) == n
    assert sc.pick_quiz(hist)["key"] == hist[0]


def test_layout():
    """En uzun metinlerde bile yazılar güvenli alanda ve çağrı kutusuna binmiyor."""
    seen = []
    orig = g._draw_cta

    def spy(img, text, y, theme, alpha_f=1.0):
        font = g._load_font(44)
        seen.append(y + len(g._wrap_px(text, font, g.WIDTH - 230)) * 60 + 48)
        return orig(img, text, y, theme, alpha_f)
    g._draw_cta = spy
    g._fetch_club_logo = lambda name, size=180: g._make_monogram_badge("x", size)
    text = "Sarı-kırmızılılar lige lider girdi ve kış transferi için çalışmalarını hızlandırarak görüşmelere başladı bile bugün"
    long_b = [text[:sc.NEWS_BULLET]] * 3
    img = g._render_hook_slide("TRANSFER", text[:sc.NEWS_HOOK], clubs=["galatasaray"], visible_bullets=long_b,
                               all_bullets=long_b, footer_hint=text[:sc.NEWS_CTA])
    img.save(Path(tempfile.gettempdir()) / "shorts_layout.jpg")
    for q in sc.load_quiz_bank():
        g._render_quiz_frame(q["question"], q["options"], q["correct_index"], None, True, q["fact"], clubs=q["clubs"])
    assert len(seen) > 40 and max(seen) <= g.SAFE_BOTTOM, max(seen)
    g._draw_cta = orig


def test_tts_tek_ses():
    calls = []
    g._synthesize_gemini_tts = lambda t, p: (calls.append(t) or len(calls) < 2)

    async def edge(t, p, v):
        return True
    g._edge_tts_async = edge
    out = g._voice_all(["a", "b", "c"], "/tmp")
    assert all(p.endswith(".mp3") for p in out)  # ikinci cümlede Gemini düştü: hepsi edge

    async def yok(t, p, v):
        raise RuntimeError("ağ yok")
    g._edge_tts_async = yok
    calls.clear()
    os.environ.pop("SHORTS_ALLOW_SILENT", None)
    try:
        g._voice_all(["a", "b"], "/tmp")
        raise AssertionError("sessiz video engellenmedi")
    except RuntimeError:
        pass


def test_uploader():
    tmp = Path(tempfile.mkdtemp())
    sc.HISTORY_PATH = tmp / "h.json"
    (tmp / "m.json").write_text(json.dumps({"title": "T", "description": "D", "tags": ["x"], "key": "quiz:1"}))
    (tmp / "v.mp4").write_bytes(b"video")
    got = {}

    def fake(video, title, desc, tags=None, privacy=None):
        got.update(title=title, desc=desc, tags=tags)
        return got.get("url")
    yt.upload_short = fake
    sys.argv = ["yt", "--video", str(tmp / "v.mp4"), "--meta", str(tmp / "m.json"), "--slot-key", "slot:2026-12-22:1007"]
    got["url"] = "x"
    assert yt.main() == 1 and "title" not in got  # denetim onayı yok: yükleme denenmez
    del got["url"]
    meta = json.loads((tmp / "m.json").read_text())
    meta["denetim"] = {"ok": True, "sha": shorts_denetim.fingerprint(tmp / "v.mp4")}
    (tmp / "m.json").write_text(json.dumps(meta))
    assert yt.main() == 1 and not sc.HISTORY_PATH.exists()  # yükleme başarısız: kullanıldı sayılmaz
    got["url"] = "https://youtube.com/shorts/x"
    assert yt.main() == 0 and got["title"] == "T" and got["tags"] == ["x"]
    assert sc.load_history() == ["quiz:1", "slot:2026-12-22:1007"]
    assert '"slot:2026-12-22:1007"' in sc.HISTORY_PATH.read_text()  # iş akışı grep ile arıyor


def test_kanal_kilidi():
    """Kişisel ya da belirsiz kanala yükleme yapılmaz."""
    class YT:
        def __init__(self, url, cid="UCx", owner="UCmanset"):
            self.url, self.cid, self.owner, self.q = url, cid, owner, {}

        def channels(self):
            return self

        def list(self, **k):
            self.q = k
            return self

        def execute(self):
            if "forHandle" in self.q:
                return {"items": [{"id": self.owner}] if self.owner else []}
            return {"items": [] if self.url is None else [{"id": self.cid, "snippet": {"customUrl": self.url}}]}
    os.environ.pop("YT_CHANNEL_HANDLE", None)
    assert yt.check_channel(YT("@mansetotesispor"))
    os.environ["YT_CHANNEL_HANDLE"] = "@MansetOtesiSpor"
    assert yt.check_channel(YT("@mansetotesispor")) == ""
    assert yt.check_channel(YT("@furkenkss")) and yt.check_channel(YT(""))
    # customUrl boş ama kanal kimliği @kullanıcı adının sahibiyle aynıysa geçer; kişisel kanal hiç geçmez
    assert yt.check_channel(YT("", cid="UCmanset")) == ""
    assert "kişisel" in yt.check_channel(YT("@furkenkss", cid="UCmanset"))
    assert "kanalı yok" in yt.check_channel(YT(None)) and "bulunamadı" in yt.check_channel(YT("@baska", owner=""))
    os.environ["YT_CHANNEL_HANDLE"] = "@furkenkss"
    assert yt.check_channel(YT("@furkenkss"))
    os.environ.pop("YT_CHANNEL_HANDLE")


def test_anahtar_bicimi():
    kimlik, gizli, token = "123-abc.apps.googleusercontent.com", "GOCSPX-" + "a" * 28, "1//0abc"
    assert "doğru" in yt.key_format_report(kimlik, gizli, token)
    for kotu, beklenen in (("GOCSPX-****abcd", "gizlenmiş"), (token, "token"), (kimlik, "Client ID"), (gizli[:-3], "32 karakter")):
        rapor = yt.key_format_report(kimlik, kotu, token)
        assert beklenen in rapor and kotu not in rapor
    assert "YT_CLIENT_ID" in yt.key_format_report("x", gizli, token) and "1//" in yt.key_format_report(kimlik, gizli, "ya29.x")


def test_quiz_logolari():
    """Şık logoları ya hep ya hiç (ipucu olmasın); üstteki logo cevabı vermez."""
    eski = g.shorts_logo.find
    try:
        g.shorts_logo.find = lambda n: object()
        q = {"options": ["Milan", "Barcelona"], "basket": True}
        assert g.quiz_option_logos(q) == ["Milan basket", "Barcelona basket"]
        g.shorts_logo.find = lambda n: None if "Milan" in n else object()
        assert g.quiz_option_logos(q) == []
    finally:
        g.shorts_logo.find = eski
    for q in sc.load_quiz_bank():
        ust = {sc._slug(re.sub(" basket$", "", c)) for c in q["clubs"]}
        assert not ust & {sc._slug(o) for o in q["options"]}, q["id"]
    assert g.shorts_logo.match_teams("Galatasaray 0–0 Arsenal", False) == ["Galatasaray", "Arsenal"]
    assert g.shorts_logo.match_teams("Fenerbahçe 80–64 Olympiacos", True)[1] == "Olympiacos basket"
    assert g.shorts_logo.match_teams("", False) == []


def test_cron():
    wf = ROOT / ".github/workflows/youtube_shorts_bot.yml"
    slots = cronjob_sync.parse_workflow(wf)
    assert [(s["slot"], s["mode"]) for s in slots] == [("1007", "donusum"), ("1223", "quiz"), ("1437", "gunun_ozel"),
                                                      ("1623", "kariyer"), ("1807", "quiz")]
    opts = re.findall(r"^          - (\w+)", wf.read_text(encoding="utf-8"), re.M)
    assert all(s["mode"] in opts and s["mode"] in g.CHAIN for s in slots)
    spor = cronjob_sync.build_jobs(cronjob_sync.parse_workflow(ROOT / ".github/workflows/spor_bot.yml"), "o/r", "spor_bot.yml", "t")
    yts = cronjob_sync.build_jobs(slots, "o/r", "youtube_shorts_bot.yml", "t")
    assert not set(spor) & set(yts)


if __name__ == "__main__":
    for fn in (test_kanal_kilidi, test_anahtar_bicimi, test_quiz_logolari, test_cron, test_chain, test_quiz_rotation, test_tts_tek_ses, test_uploader, test_layout):
        fn()
        print("✓", fn.__name__)
