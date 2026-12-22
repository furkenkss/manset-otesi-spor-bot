"""Oyuncak maket gol Reels'i (furkan'ın seçtiği tarz, 22.12.2026): dört büyüklerin maçından bir golü 3 boyutlu oyuncak
sahada, maç yazısındaki sırayla canlandırır.

Zincir: ESPN gol listesi + beIN maç yazısı (gol_maket_veri) -> adımlar -> sahne (gol_maket_sahne) -> Chrome ile kareler
(assets/gol_maket, three.js) -> ffmpeg. Maç görüntüsü, fotoğraf ve hazır müzik yok; yalnız kulüp logoları (takim_logo).
Yazıda olmayan ayrıntı temsilidir, videoda "Maç anlatımına göre maket canlandırma" yazar.
Mevcut bir Reels turunun yerine geçer: günde en çok 1, maç başına 1. Durum: posted.json > gol_maket.
"""
from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import zlib
from datetime import datetime
from pathlib import Path

import numpy as np

import gol_maket_sahne as sahne
import gol_maket_ses
import gol_maket_veri as veri
import gol_maket_video
import takim_logo

STATE_KEY = "gol_maket"
WEB = Path(__file__).resolve().parent / "assets" / "gol_maket"
FPS = 24            # yazılımsal çizim yavaş: 24 kare, sayfadaki (ortak.js) değerle aynı olmalı
HOURS = range(9, 24)
MAX_TRIES = 3                 # maç başına deneme (yazı geç yayımlanabiliyor)
MAX_GOALS_ASKED = 3           # maç başına Gemini isteği
RENDER_TIMEOUT = 480
FIRST_FRAME_TIMEOUT = 75      # tarayıcı bu sürede tek kare veremiyorsa çizim çalışmıyordur
OUTRO = "Haftanın golleri, maç sonuçları ve transferler burada"

# ad anahtarı: (ana renk, ikinci renk, desen, şort, çorap, koyu arayüz rengi, açık arayüz rengi)
KITS = {
    "galatasaray": ("#f9b233", "#a3142b", "parcali", "#a3142b", "#a3142b", "#7d1022", "#ffc629"),
    "fenerbahce": ("#ffd21f", "#1b2f7a", "cizgili", "#1b2f7a", "#ffd21f", "#17275c", "#ffd23f"),
    "besiktas": ("#f7f7f7", "#17181c", "cizgili", "#17181c", "#f7f7f7", "#17181c", "#e8ebf0"),
    "trabzonspor": ("#7d1734", "#58b4e6", "cizgili", "#7d1734", "#58b4e6", "#6a1230", "#9ad6f5"),
    "alanyaspor": ("#f58220", "#0a8a46", "cizgili", "#0a8a46", "#f58220", "#0b5a30", "#ffb46e"),
    "rizespor": ("#0f8a4b", "#1c4fa1", "cizgili", "#1c4fa1", "#0f8a4b", "#123c7a", "#8fe0b4"),
    "konyaspor": ("#0b8a43", "#f7f7f7", "cizgili", "#f7f7f7", "#0b8a43", "#0a5c2f", "#d9f5e4"),
    "kasimpasa": ("#1d3b7a", "#f7f7f7", "cizgili", "#f7f7f7", "#1d3b7a", "#1d3b7a", "#d6e2fa"),
    "samsunspor": ("#d8202f", "#f7f7f7", "cizgili", "#f7f7f7", "#d8202f", "#a01522", "#ffe1e4"),
    "goztepe": ("#d8202f", "#ffd21f", "cizgili", "#d8202f", "#ffd21f", "#a01522", "#ffd84d"),
    "antalyaspor": ("#d8202f", "#f7f7f7", "cizgili", "#d8202f", "#f7f7f7", "#a01522", "#ffe1e4"),
    "kayserispor": ("#d8202f", "#ffc61f", "cizgili", "#d8202f", "#ffc61f", "#a01522", "#ffd84d"),
    "sivasspor": ("#d8202f", "#f7f7f7", "cizgili", "#f7f7f7", "#d8202f", "#a01522", "#ffe1e4"),
    "kocaelispor": ("#0c8a45", "#17181c", "cizgili", "#17181c", "#0c8a45", "#0a4a28", "#b9f0cf"),
    "genclerbirligi": ("#d8202f", "#17181c", "cizgili", "#17181c", "#d8202f", "#17181c", "#ffd9dc"),
    "gaziantep": ("#d8202f", "#17181c", "cizgili", "#17181c", "#d8202f", "#17181c", "#ffd9dc"),
    "eyupspor": ("#7b4fb0", "#ffd21f", "cizgili", "#7b4fb0", "#ffd21f", "#51307d", "#ffe169"),
    "basaksehir": ("#f47b20", "#1b2f5c", "duz", "#1b2f5c", "#f47b20", "#1b2f5c", "#ffbd8a"),
    "erzurumspor": ("#2467c4", "#f7f7f7", "cizgili", "#f7f7f7", "#2467c4", "#184684", "#d3e5ff"),
    "erzincan": ("#d8202f", "#17181c", "cizgili", "#17181c", "#d8202f", "#17181c", "#ffd9dc"),
    "corum": ("#d8202f", "#17181c", "cizgili", "#17181c", "#d8202f", "#17181c", "#ffd9dc"),
    "amed": ("#0c8a45", "#d8202f", "cizgili", "#f7f7f7", "#0c8a45", "#0a5c2f", "#d9f5e4"),
}


# Türkiye Kupası maçları normalde canlandırılmaz; kullanıcının tek tek istediği maçlar (gün, ev, deplasman).
# 22.12.2026: furkan bugünkü Fenerbahçe kupa maçını istedi.
CUP_MATCHES = {("2026-12-22", "Fenerbahçe", "Erzincanspor")}


def cup_wanted(ev: dict) -> bool:
    return (ev.get("tr_date"), ev.get("home"), ev.get("away")) in CUP_MATCHES


# ---------------------------------------------------------------- renkler

def _rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _mix(h: str, to: str, u: float) -> str:
    return "#%02x%02x%02x" % tuple(round(a + (b - a) * u) for a, b in zip(_rgb(h), _rgb(to)))


def _lum(h: str) -> float:
    r, g, b = _rgb(h)
    return (.299 * r + .587 * g + .114 * b) / 255


def kit(team: str, color: str = "") -> tuple:
    """Bilinen takım tablodan; bilinmeyen (Avrupa rakibi) ESPN renginden düz forma."""
    f = veri._fold(team).replace(" ", "")
    for k, v in KITS.items():
        if k in f:
            return v
    c = f"#{color.strip('#').lower()}" if len(color.strip("#")) == 6 else "#3a6ea5"
    dark = c
    while _lum(dark) > .32:
        dark = _mix(dark, "#000000", .2)
    second = "#f7f7f7" if _lum(c) < .75 else "#22314f"
    return c, second, "duz", second, c, dark, _mix(c, "#ffffff", .75)


def _dist(a: str, b: str) -> float:
    return sum((x - y) ** 2 for x, y in zip(_rgb(a), _rgb(b))) ** .5


def _alike(k: tuple, o: tuple) -> bool:
    """İki forma sahada karışır mı? İki rengin en yakın eşleşmesinin ortalama uzaklığına bakılır."""
    return min(_dist(k[0], o[0]) + _dist(k[1], o[1]), _dist(k[0], o[1]) + _dist(k[1], o[0])) / 2 < 130


def kits(home: str, away: str, home_color: str = "", away_color: str = "") -> tuple:
    """(ev, deplasman) forması; birbirine benziyorsa deplasman beyaz ya da koyu düz forma giyer."""
    h, a = kit(home, home_color), kit(away, away_color)
    if _alike(h, a):
        alt = max(("#f7f7f7", "#22314f", "#f58220"), key=lambda c: min(_dist(c, h[0]), _dist(c, h[1])))
        a = (alt, a[0], "duz", a[0] if _dist(a[0], alt) > 110 else a[1], alt) + a[5:]
    return h, a


def _wear(k: tuple) -> dict:
    return dict(a=k[0], b=k[1], desen=k[2], short=k[3], sock=k[4], arm=k[1] if k[2] == "cizgili" else k[0])


# ---------------------------------------------------------------- yazılar

_ZONE_FROM = {
    "sol_kanat": "sol kanattan", "sag_kanat": "sağ kanattan", "sol_cizgi": "sol çizgiden", "sag_cizgi": "sağ çizgiden",
    "sol_capraz": "sol çaprazdan", "sag_capraz": "sağ çaprazdan", "sol_capraz_disi": "sol çaprazdan",
    "sag_capraz_disi": "sağ çaprazdan", "ceza_yayi": "ceza yayından", "ceza_disi": "ceza sahası dışından",
    "penalti_noktasi": "penaltı noktasından", "altipas": "altıpastan", "altipas_gerisi": "altıpas gerisinden",
    "on_direk": "ön direkte", "arka_direk": "arka direkte", "kale_onu": "kale önünde", "orta_alan": "orta alandan",
}
_ACT = {"orta": "ortasını yapıyor", "pas": "pasını veriyor", "ara_pas": "ara pasını atıyor", "indirme": "topu aktarıyor",
        "korner": "korneri kullanıyor", "tac": "tacı kullanıyor", "serbest_vurus": "serbest vuruşu kullanıyor",
        "kurtarilan_sut": "vuruyor, top geri dönüyor", "savunmadan_seken": "içeri gönderiyor, top sekiyor",
        "top_kapma": "topu kapıyor"}


def step_text(step: dict, last: bool) -> str:
    """Adımın ekrandaki ikinci satırı (ada ek gelmesin diye ad ayrı satırda)."""
    tip, zone = step["tip"], step["bolge"]
    where = _ZONE_FROM.get(zone, "")
    if last:
        if tip == "penalti":
            return "penaltıdan ağları buluyor"
        if tip == "serbest_vurus":
            return "serbest vuruştan ağları buluyor"
        if tip == "kafa":
            return "kafayla ağlara gönderiyor"
        return f"{where} ağları buluyor".strip() if where else "topu ağlara gönderiyor"
    if tip == "calim":
        return "çizgiye iniyor" if zone.endswith("_cizgi") else f"{where} ilerliyor".strip() if where else "topla ilerliyor"
    if tip in ("korner", "tac", "serbest_vurus", "top_kapma"):
        return _ACT[tip]
    return f"{where} {_ACT[tip]}".strip()


def _minute(m: str) -> str:
    return f"{m}'"


def compose(match: dict, goal: dict, pick: dict, seed: int = 0) -> dict:
    """Sayfanın okuyacağı sahne.json içeriği."""
    sc = sahne.build(goal, seed)
    G, shot = sc["goal"], sc["shot"]
    scored_home = pick["side"] == "home"
    team = match["home"] if scored_home else match["away"]
    # Zaman haritası: canlı (biraz ağır), kutlama, ağır çekim tekrar, kapanış
    s1 = max(.2, shot - .35)
    v1 = (s1 - .1) / .72
    vg = v1 + (G - s1) / .5
    vr = vg + 3.2
    r0 = max(.15, sc["last_pass"] - .35, shot - 1.5)
    r1 = vr + (shot - r0) / .62
    r2 = r1 + (G - shot) / .4
    ve = r2 + 1.0
    K = [[0, .1], [v1, s1], [vg, G], [vr, G + 3.2]]
    K2 = [[vr, r0], [r1, shot], [r2, G], [ve, G + .9]]

    def at(s):
        return gol_maket_ses._at(K, s) or 0

    steps = goal["adimlar"]
    caps, labels = [], []
    for n, (t, i) in enumerate(sc["steps"]):
        st, last = steps[i], i == len(steps) - 1
        name = st["oyuncu"] if st["oyuncu"] != "bilinmiyor" else team
        # Yazı, top o oyuncuya gelirken değişir; en az 1 sn ekranda kalır
        v = 0 if n == 0 else max(caps[-1][0] + 1.0, at(max(.1, t - .45)))
        if last and v > vg - .5 and caps:
            v = max(.0, vg - .5)
        if caps and v <= caps[-1][0]:
            caps.pop()
        caps.append([round(v, 3), name, step_text(st, last)])
        if st["oyuncu"] != "bilinmiyor":
            labels.append([st["oyuncu"], max(0, t - 1.1), t + .7])
    score = tuple(pick["score"])
    before = (score[0] - 1, score[1]) if scored_home else (score[0], score[1] - 1)
    caps += [[vg, goal["golcu"], f"{match['home']} {score[0]}-{score[1]} {match['away']}"],
             [vr, "Golü bir daha izle", _minute(pick["minute"]).replace("'", ". dakika")], [r2, goal["golcu"], "golü böyle attı"]]
    keeper = goal.get("kaleci") or ""
    if keeper:
        labels.append([keeper, max(0, shot - 1.0), shot + .3])
    h, a = kits(match["home"], match["away"], match.get("home_color", ""), match.get("away_color", ""))
    att, dfn = (h, a) if scored_home else (a, h)
    rows = []
    for g in match["goals"]:
        side = g["side"]
        tag = " (k.k.)" if g.get("own_goal") else " (P)" if g.get("penalty") else ""
        hit = g["minute_text"] == pick["espn_minute"] and g["player"] == pick["player"]
        rows.append([_minute(g["minute_text"]), (goal["golcu"] if hit else g["player"]) + tag, int(hit), side])
    r = lambda x, k=3: np.round(np.asarray(x, float), k).tolist()
    actor = goal["golcu"]
    scorer = steps[-1]["oyuncu"]
    return dict(
        goal=r(G), shot=r(shot), last_pass=r(sc["last_pass"]), side=sc["side"], shot_at=r(sc["shot_at"]), gx=r(sc["gx"]),
        ball=r(sc["ball"]), K=r(K), K2=r(K2), v=r([vg, vr, ve, ve + 4.0]), caps=caps, labels=labels, keeper=keeper, scorer=scorer,
        score=[f"{before[0]}-{before[1]}", f"{score[0]}-{score[1]}"], final=f"{match['home_score']}-{match['away_score']}",
        minute=_minute(pick["minute"]), home=match["home"], away=match["away"], goals=rows[-7:], golcu=actor,
        note="Gol görüntülerine göre maket canlandırma" if goal.get("kaynak") == "video" else "Maç anlatımına göre maket canlandırma",
        kit=dict(A=_wear(att), B=_wear(dfn)), ui=[att[5], att[6]], crowd=[h[0], h[1]],
        kicks=[[r(t), p] for t, p in sc["kicks"]],
        players=[dict(name=p["name"], label=p["name"], team=p["team"], pos=r(p["pos"]), sp=r(p["sp"], 2), phase=r(p["phase"], 2),
                      face=r(p["face"], 2), kicks=p["kicks"], pose=p["pose"], dive=p["dive"], h=zlib.crc32(p["name"].encode()) % 9973)
                 for p in sc["players"]])


# ---------------------------------------------------------------- çizim (tarayıcı) ve kodlama

def chrome_bin() -> str:
    for c in (os.getenv("CHROME_BIN"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
              "/opt/pw-browsers/chromium"):
        path = shutil.which(c) if c else None
        if path:
            return path
    return ""


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):     # tarayıcı kapanırken kopan bağlantı günlüğü doldurmasın
        pass


def render_frames(work: Path, frames: list | None = None, workers: int = 3, timeout: int = RENDER_TIMEOUT) -> Path:
    """work içindeki sahne.json + logolardan kareleri çizer; kareler work/kare/NNNNN.jpg. Hata/süre aşımında RuntimeError."""
    exe = chrome_bin()
    if not exe:
        raise RuntimeError("Chrome bulunamadı")
    out = work / "kare"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    done, errors, wake = set(), [], threading.Event()

    class H(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".woff2": "font/woff2"}

        def translate_path(self, path):
            name = os.path.basename(path.split("?")[0]) or "index.html"
            return str(work / name if (work / name).is_file() else WEB / name)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            kind, _, arg = self.path.strip("/").partition("/")
            if kind == "kare" and arg.isdigit():
                (out / f"{int(arg):05d}.jpg").write_bytes(body)
            elif kind == "bitti":
                done.add(arg)
                wake.set()
            elif kind == "hata":
                errors.append(body.decode("utf8", "replace")[:300])
                wake.set()
            self.send_response(204)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = _Server(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    workers = max(1, min(workers, len(frames) if frames else workers))
    q = f"&kare={','.join(map(str, frames))}" if frames else ""
    procs = []
    try:
        for w in range(workers):
            procs.append(subprocess.Popen(
                [exe, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--use-angle=swiftshader",
                 "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-first-run", "--disable-background-timer-throttling",
                 "--disable-renderer-backgrounding", "--no-proxy-server", f"--user-data-dir={work / f'profil{w}'}", "--window-size=400,700",
                 f"http://127.0.0.1:{srv.server_address[1]}/index.html?isci={w}&toplam={workers}{q}"],
                stdout=subprocess.DEVNULL, stderr=(work / f"chrome{w}.log").open("wb")))
        start = tick = time.monotonic()
        while len(done) < workers and not errors:
            wake.wait(2)
            wake.clear()
            now = time.monotonic()
            have = len(list(out.iterdir()))
            if now - tick > 30:
                tick = now
                print(f"[MAKET] çizim sürüyor: {have} kare, {now - start:.0f} sn", flush=True)
            closed = any(p.poll() is not None for p in procs) and len(done) < workers and not errors
            if closed or now - start > timeout or (not have and now - start > FIRST_FRAME_TIMEOUT):
                tail = (work / "chrome0.log").read_text("utf8", "replace")[-600:]
                why = "tarayıcı kapandı" if closed else f"çizim yetişmedi ({have} kare, {now - start:.0f} sn)"
                raise RuntimeError(f"{why}; Chrome: {tail}")
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        srv.shutdown()
        srv.server_close()
    if errors:
        raise RuntimeError(f"sayfa hatası: {errors[0]}")
    return out


def prepare(data: dict, work: Path) -> None:
    """sahne.json ve iki kulübün logosu. Logo yoksa video yapılmaz (kullanıcı kuralı: takım içeriğinde logo)."""
    work.mkdir(parents=True, exist_ok=True)
    crests = [takim_logo.get(data[s]) for s in ("home", "away")]
    if all(c is None for c in crests):
        raise RuntimeError("kulüp logosu alınamadı")
    # Yalnız alt lig rakibinin logosu yoksa diğer kartlardaki gibi baş harfli disk
    crests = [c if c is not None else takim_logo.initials_logo(data[s], 360) for c, s in zip(crests, ("home", "away"))]
    for side, logo in zip(("home", "away"), crests):
        takim_logo.crest(logo, 360).save(work / f"logo_{side}.png")
    (work / "sahne.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")


def render(data: dict, out_mp4: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="golmaket_", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        prepare(data, work)
        print(f"[MAKET] sahne hazır, çizim başlıyor ({data['golcu']}, {data['minute']}, {os.cpu_count()} çekirdek)", flush=True)
        t0 = time.monotonic()
        frames = render_frames(work, workers=max(1, min(3, (os.cpu_count() or 2) - 1)))
        vg, vr, ve, dur = data["v"]
        n = round(dur * FPS)
        have = len(list(frames.glob("*.jpg")))
        if have != n:
            raise RuntimeError(f"eksik kare: {have}/{n}")
        print(f"[MAKET] {n} kare {time.monotonic() - t0:.0f} sn'de çizildi.", flush=True)
        wav = work / "ses.wav"
        gol_maket_ses.write(wav, dur, vg, vr, ve, (data["K"], data["K2"]), data["kicks"])
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(frames / "%05d.jpg"), "-i", str(wav),
                        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac",
                        "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(out_mp4)], check=True, timeout=240)


# ---------------------------------------------------------------- hangi maç, hangi gol

def due(data: dict, now_tr: datetime) -> bool:
    st = data.get(STATE_KEY) or {}
    return now_tr.hour in HOURS and st.get("last") != now_tr.strftime("%Y-%m-%d")


def match_key(ev: dict) -> str:
    return f"{ev.get('tr_date')}|{ev['home']}|{ev['away']}"


def open_match(data: dict, ev: dict) -> bool:
    st = data.get(STATE_KEY) or {}
    k = match_key(ev)
    return k not in (st.get("done") or []) and int((st.get("tries") or {}).get(k, 0)) < MAX_TRIES


def note_try(data: dict, ev: dict) -> None:
    st = data.setdefault(STATE_KEY, {})
    tries = st.setdefault("tries", {})
    tries[match_key(ev)] = int(tries.get(match_key(ev), 0)) + 1
    st["tries"] = dict(list(tries.items())[-30:])


def mark_done(data: dict, now_tr: datetime, ev: dict) -> None:
    """Yalnız yayın başarılıysa."""
    st = data.setdefault(STATE_KEY, {})
    st["last"] = now_tr.strftime("%Y-%m-%d")
    st["done"] = ((st.get("done") or []) + [match_key(ev)])[-60:]


def _rank(g: dict, big_side: set, total: int) -> tuple:
    """Dört büyüklerin golü önce; sonra anlatımı zengin olan, son golse küçük artı."""
    late = 40 if sum(g["score"]) == total else 0
    return (g["side"] in big_side, min(len(g["text"]), 420) + late)


def find_goal(ev: dict, home: str, away: str, is_big, report: str | None = None, generate=None, videos=()) -> tuple | None:
    """Biten maçtan (ESPN kaydı) canlandırılacak gol: (maç, seçilen gol, adımlar) ya da None."""
    try:
        hs, aw = int(ev["home_score"]), int(ev["away_score"])
    except (KeyError, TypeError, ValueError):
        return None
    if hs + aw == 0:
        return None
    goals = [dict(minute=g.get("minute", ""), minute_text=str(g.get("minute", "")).replace("'", ""), player=g.get("player", ""),
                  side="home" if g.get("team_id") == ev.get("home_id") else "away", own_goal=bool(g.get("own_goal")),
                  penalty=bool(g.get("penalty")), assist=g.get("assist") or "") for g in ev.get("goals") or []]
    match = dict(home=home, away=away, home_score=hs, away_score=aw, goals=goals, home_color=ev.get("home_color", ""),
                 away_color=ev.get("away_color", ""))
    for v in videos:  # resmi gol videosu verildiyse gelişim oradan okunur
        found = _goal_from_video(v, match, generate)
        if found:
            return found
    if videos and not report:
        return None
    report = report or veri.find_report(home, away)
    if not report:
        print(f"[MAKET] {home}-{away}: maç yazısı bulunamadı.")
        return None
    rows = veri.match_goals(veri.goal_paragraphs(report), goals, hs, aw)
    big = {s for s, n in (("home", home), ("away", away)) if is_big(n)}
    rows = sorted((g for g in rows if not g["own_goal"] and not g["penalty"]), key=lambda g: _rank(g, big, hs + aw), reverse=True)
    for g in rows[:MAX_GOALS_ASKED]:
        raw = veri.extract(g["text"], home, away, generate)
        if not raw:
            continue
        raw["takim"] = "ev" if g["side"] == "home" else "dep"
        goal, why = veri.validate(raw, g["text"])
        if goal and len(goal["adimlar"]) < 2 and goal["adimlar"][0]["tip"] != "serbest_vurus":
            goal, why = None, "tek adımlı anlatım"
        if not goal:
            print(f"[MAKET] {g['minute']}' {g['player']}: {why}")
            continue
        g["espn_minute"] = next(x["minute_text"] for x in goals if x["player"] == g["player"]
                                and abs(veri._minute_value(x["minute"]) - veri._minute_value(g["minute"])) <= 1)
        return match, g, goal
    print(f"[MAKET] {home}-{away}: canlandırılabilir gol anlatımı yok ({len(rows)} aday).")
    return None


def _goal_from_video(url: str, match: dict, generate=None) -> tuple | None:
    video = gol_maket_video.info(url)
    if not video:
        return None
    score, rows = [0, 0], []
    for g in match["goals"]:
        score[0 if g["side"] == "home" else 1] += 1
        rows.append(dict(g, minute=g["minute_text"], espn_minute=g["minute_text"], score=tuple(score)))
    if tuple(score) != (match["home_score"], match["away_score"]):
        print("[MAKET] gol listesi skoru tutmuyor, video kullanılmadı.")
        return None
    g = gol_maket_video.goal_of_title(video["title"], rows)
    if not g or g["own_goal"] or g["penalty"]:
        print(f"[MAKET] videodaki gol maç verisinde bulunamadı: {video['title'][:90]}")
        return None
    goal, why = gol_maket_video.read_goal(video, g, match["home"], match["away"], generate)
    if goal and len(goal["adimlar"]) < 2 and goal["adimlar"][0]["tip"] != "serbest_vurus":
        goal, why = None, "tek adımlı gelişim"
    if not goal:
        print(f"[MAKET] {g['minute']}' {g['player']} (video): {why}")
        return None
    print(f"[MAKET] {g['minute']}' {g['player']}: gelişim {video['channel']} videosundan: "
          + " > ".join(f"{s['oyuncu']} {s['tip']} {s['bolge']}" for s in goal["adimlar"]))
    return match, g, goal


def _tag(s: str) -> str:
    return "#" + "".join(c for c in s if c.isalnum())


def caption(match: dict, pick: dict, goal: dict, league: str) -> str:
    """Yorum/etiket çağrısı yok. Yalnız denetlenmiş adımlar yazılır."""
    steps = goal["adimlar"]
    team = match["home"] if pick["side"] == "home" else match["away"]
    lines = []
    for n, s in enumerate(steps):
        name = s["oyuncu"] if s["oyuncu"] != "bilinmiyor" else team
        lines.append(f"{n + 1}. {name} {step_text(s, n == len(steps) - 1)}.")
    h, a = pick["score"]
    return (f"OYUNCAK SAHADA GOL | {goal['golcu']}, {pick['minute']}. dakika\n\n{match['home']} {h}-{a} {match['away']}\n\n" + "\n".join(lines)
            + f"\n\nMaç sonucu: {match['home']} {match['home_score']}-{match['away_score']} {match['away']} ({league})\n"
              + ("Canlandırma golün görüntüleri izlenerek hazırlandı; diğer oyuncuların yeri temsilidir.\n\n" if goal.get("kaynak") == "video"
                 else "Canlandırma maç anlatımına göre hazırlandı; anlatımda geçmeyen oyuncuların yeri temsilidir.\n\n") +
              f"@mansetotesispor\n{_tag(match['home'])} {_tag(match['away'])} #futbol #gol #ManşetÖtesiSpor")


def build(ev: dict, home: str, away: str, is_big, out_mp4: Path, league: str, report: str | None = None, generate=None, videos=()) -> dict | None:
    """Golü bulur ve videoyu yazar: {"title","caption","match","pick","goal"} ya da None. Çizim hatası RuntimeError/ValueError."""
    found = find_goal(ev, home, away, is_big, report, generate, videos)
    if not found:
        return None
    match, pick, goal = found
    data = compose(match, goal, pick, seed=zlib.crc32(match_key(ev).encode()) % 997)
    render(data, Path(out_mp4))
    return dict(title=f"{goal['golcu']} ({match['home']}-{match['away']}, {pick['minute']}. dakika)",
                caption=caption(match, pick, goal, league), match=match, pick=pick, goal=goal)
