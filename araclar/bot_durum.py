#!/usr/bin/env python3
"""Manşet Ötesi bot durum raporu.

"Bot neden paylaşmıyor, ne zaman döner, gelen hata maili canlı turdan mı?" sorularını tek komutla yanıtlar.
Yalnız okur: repodaki posted.json ve workflow dosyasını GitHub'dan çeker, hiçbir şey yazmaz ya da paylaşmaz.

Kullanım:
  python3 bot_durum.py                 # iki bot, düz metin
  python3 bot_durum.py --bot spor      # yalnız spor
  python3 bot_durum.py --json          # makine için
  python3 bot_durum.py --kaynak DIR    # GitHub yerine yerel klonlardan oku (DIR/<repo-adı>/posted.json)
  GITHUB_TOKEN=... python3 bot_durum.py --actions   # son 24 saatteki hatalı Actions turlarını da ayır
  python3 bot_durum.py --telegram      # raporu TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID'ye gönderir

Yalnız Python standart kütüphanesi kullanır.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))

BOTS = {
    "spor": {"repo": "furkenkss/manset-otesi-spor-bot", "wf": ".github/workflows/spor_bot.yml",
             "handle": "@mansetotesispor", "ad": "Spor"},
    "haber": {"repo": "furkenkss/manset-otesi-bot", "wf": ".github/workflows/instagram_news_bot.yml",
              "handle": "@manset.otesi", "ad": "Haber"},
}

# account_guard.py'deki değerler (dosya okunamazsa bunlar kullanılır)
VARSAYILAN = {
    "WARMUP_HOURS": 3, "WARMUP_MIN_GAP_MIN": 25, "WARMUP_FIRST_DELAY_MIN": 15,
    "QUIET_START": (2, 30), "QUIET_END": (7, 0), "APP_BLOCK_STEPS_H": (1, 3, 6),
    "BLOCK_COOLDOWN_STEPS_H": (3, 12, 24), "FEED_PAUSE_MODES": ("post", "original"),
}
MOD_AD = {"reel": "Reels", "post": "Post", "original": "Özgün carousel", "story": "Story", "breaking": "Son dakika taraması"}


# ---------------------------------------------------------------- okuma
def _http(url: str, token: str = "", timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "manset-otesi-bot-durum"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def dosya_oku(repo: str, yol: str, kaynak: str = "") -> str:
    if kaynak:
        with open(os.path.join(kaynak, repo.split("/")[1], yol), encoding="utf-8") as f:
            return f.read()
    return _http(f"https://raw.githubusercontent.com/{repo}/main/{yol}").decode("utf-8")


def guard_ayarlari(kod: str) -> dict:
    a = dict(VARSAYILAN)
    for ad in a:
        m = re.search(rf"^{ad}\s*=\s*([^#\n]+)", kod or "", re.M)
        if not m:
            continue
        try:
            deger = eval(m.group(1).strip(), {"__builtins__": {}}, {})  # yalnız sayı/demet sabitleri
            if isinstance(deger, type(a[ad])):
                a[ad] = deger
        except Exception:
            pass
    return a


def cron_slotlari(wf: str) -> list[tuple[int, int, str]]:
    """Workflow'daki cron satırlarını (dakika, UTC saat, mod) listesine çevirir. '*/2' gibi adımlar açılır."""
    mod_haritasi: dict[str, str] = {}
    for blok in re.finditer(r"((?:'[^']+'\|?)+)\)\s*\n\s*echo \"mode=(\w+)\"", wf):
        for c in re.findall(r"'([^']+)'", blok.group(1)):
            mod_haritasi[c] = blok.group(2)
    slotlar = []
    for c in re.findall(r"-\s*cron:\s*'([^']+)'", wf):
        dk, saat = c.split()[:2]
        mod = mod_haritasi.get(c, "story")  # workflow'da eşleşmeyen her cron 'story'
        saatler = range(0, 24, int(saat[2:])) if saat.startswith("*/") else [int(saat)]
        for s in saatler:
            slotlar.append((int(dk), s, mod))
    return slotlar


# ---------------------------------------------------------------- yardımcılar
def ts(x) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def saat(t: float, simdi: float) -> str:
    d = datetime.fromtimestamp(t, TR)
    bugun = datetime.fromtimestamp(simdi, TR).date()
    if d.date() == bugun:
        return d.strftime("%H:%M")
    if d.date() == bugun + timedelta(days=1):
        return "yarın " + d.strftime("%H:%M")
    if d.date() == bugun - timedelta(days=1):
        return "dün " + d.strftime("%H:%M")
    return d.strftime("%d.%m %H:%M")


def sure(sn: float) -> str:
    sn = int(abs(sn))
    s, dk = sn // 3600, (sn % 3600) // 60
    if s and dk:
        return f"{s} sa {dk} dk"
    return f"{s} sa" if s else f"{dk} dk"


# ---------------------------------------------------------------- durum
def kapi(t: float, mod: str, g: dict, a: dict, son_yayin: float) -> str:
    """Botun account_guard.check_turn kurallarının özeti: tur t anında yayın yapabilir mi? Boş metin = evet."""
    if (g.get("access_lost") or {}).get("active"):
        return "hesaba erişim yok"
    until = ts(g.get("cooldown_until"))
    if until > t:
        return "soğuma"
    if mod in a["FEED_PAUSE_MODES"] and ts(g.get("feed_pause_until")) > t:
        return "akış duraklatıldı"
    isinma = g.get("cooldown_warmup")
    if isinma is None:
        isinma = "(hesap" in str(g.get("cooldown_reason", ""))
    if until and isinma and t - until < a["WARMUP_HOURS"] * 3600:
        if t < until + a["WARMUP_FIRST_DELAY_MIN"] * 60:
            return "ısınma: bitiş dakikası"
        if son_yayin and t < son_yayin + a["WARMUP_MIN_GAP_MIN"] * 60:
            return "ısınma: son yayına çok yakın"
    tr = datetime.fromtimestamp(t, TR)
    if (tr.hour >= 23 or tr.hour < 7) and until and t - until < 8 * 3600:
        return "kısıt sonrası gece"
    if a["QUIET_START"] <= (tr.hour, tr.minute) < a["QUIET_END"]:
        return "gece sessizliği"
    return ""


def siradaki_turlar(slotlar, g, a, simdi, son_yayin, adet=3):
    """Önümüzdeki 30 saatte yayın yapabilecek ilk turlar (son dakika taraması hariç)."""
    gun0 = datetime.fromtimestamp(simdi, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    adaylar = []
    for gun in range(3):
        for dk, s, mod in slotlar:
            t = (gun0 + timedelta(days=gun, hours=s, minutes=dk)).timestamp()
            if simdi < t <= simdi + 30 * 3600 and mod != "breaking":
                adaylar.append((t, mod))
    sonuc, son = [], son_yayin
    for t, mod in sorted(adaylar):
        if not kapi(t, mod, g, a, son):
            sonuc.append((t, mod))
            son = t
            if len(sonuc) >= adet:
                break
    return sonuc


def bot_durumu(anahtar: str, kaynak: str = "", simdi: float | None = None) -> dict:
    b = BOTS[anahtar]
    simdi = simdi if simdi is not None else datetime.now(timezone.utc).timestamp()
    veri = json.loads(dosya_oku(b["repo"], "posted.json", kaynak))
    wf = dosya_oku(b["repo"], b["wf"], kaynak)
    try:
        a = guard_ayarlari(dosya_oku(b["repo"], "account_guard.py", kaynak))
    except Exception:
        a = dict(VARSAYILAN)
    g = veri.get("account_guard", {}) or {}
    slotlar = cron_slotlari(wf)

    log = [ts(e[0]) for e in g.get("log", []) if isinstance(e, (list, tuple)) and e]
    son_yayin = max(log) if log else 0.0
    if veri.get("last_post_iso"):
        try:
            son_yayin = max(son_yayin, datetime.fromisoformat(veri["last_post_iso"]).timestamp())
        except ValueError:
            pass

    until = ts(g.get("cooldown_until"))
    neden = str(g.get("cooldown_reason", ""))
    api_engel = "5258005" in neden or (ts(g.get("api_blocked_at")) and simdi - ts(g.get("api_blocked_at")) < 24 * 3600
                                        and until > simdi)
    kisitlar_24s = [x for x in g.get("app_blocks", []) if simdi - ts(x) < 24 * 3600]
    engeller_24s = [x for x in g.get("blocks", []) if simdi - ts(x) < 24 * 3600]

    senden = ""
    if (g.get("access_lost") or {}).get("active"):
        durum, kod = "Instagram hesabına erişim yok", "erisim_yok"
        aciklama = "Meta, token'ın hesaba erişimini reddediyor (doğrulama, kısıtlama ya da token). Bot en sık saatte bir yokluyor, erişim dönünce devam eder."
        senden = ("Instagram uygulamasında uyarı ya da doğrulama isteği var mı, hesap Facebook sayfasına bağlı mı kontrol et; "
                  "gerekirse yeni token'ı IG_ACCESS_TOKEN secret'ına gir.")
    elif api_engel and until > simdi:
        durum, kod = "Meta API erişimi engelli", "api_engeli"
        aciklama = (f"Meta, uygulamanın API erişimini durdurdu. Bot bitiş saatine ({saat(until, simdi)}) kadar denemiyor; "
                    "yeni token girilirse hemen döner.")
        senden = ("developers.facebook.com'da botun uygulamasındaki uyarıyı çöz ya da yeni token'ı "
                  "IG_ACCESS_TOKEN secret'ına gir.")
    elif until > simdi:
        durum, kod = "Beklemede (Instagram kısıtı)", "soguma"
        tur = "hesap engeli" if "hesap engeli" in neden else ("yayın kısıtı" if "kısıt" in neden else "istek limiti")
        aciklama = (f"Instagram {tur} verdi ({neden.split(' (')[0] or 'yayın'} adımında). "
                    f"Bekleme {saat(until, simdi)} itibarıyla bitiyor, {sure(until - simdi)} kaldı. O zamana kadar hiç paylaşım yok.")
    elif kapi(simdi, "reel", g, a, son_yayin).startswith("ısınma") or (
            until and g.get("cooldown_warmup", True) and simdi - until < a["WARMUP_HOURS"] * 3600):
        durum, kod = "Isınmada (temkinli paylaşıyor)", "isinma"
        aciklama = (f"Kısıt beklemesi bitti (saat {saat(until, simdi)}). Isınma {saat(until + a['WARMUP_HOURS'] * 3600, simdi)} itibarıyla "
                    f"bitiyor; o zamana kadar turlar arası en az {a['WARMUP_MIN_GAP_MIN']} dk ve tur başına tek yayın var, "
                    "bu yüzden bazı turlar atlanır.")
    elif ts(g.get("feed_pause_until")) > simdi:
        durum, kod = "Post ve carousel duraklatıldı", "akis_duraklatma"
        aciklama = (f"Duraklatma {saat(ts(g['feed_pause_until']), simdi)} itibarıyla bitiyor; o zamana kadar yalnız "
                    "Post/carousel turları atlanıyor, Reels ve Story devam ediyor.")
    else:
        k = kapi(simdi, "reel", g, a, son_yayin)
        if k == "kısıt sonrası gece":
            durum, kod = "Gece beklemesi", "gece"
            aciklama = "Kısıt gün içinde bittiği için bu gece paylaşım yok, hesap sabah 07:00'den sonraki turlarla döner."
        elif k == "gece sessizliği":
            durum, kod = "Gece sessizliği", "gece"
            aciklama = "02:30-07:00 arası paylaşım yapılmıyor."
        else:
            durum, kod, aciklama = "Normal", "normal", "Kısıt yok, turlar planlandığı gibi çalışıyor."

    bugun = datetime.fromtimestamp(simdi, TR).strftime("%Y-%m-%d")
    sayac = (veri.get("daily_counts") or {}).get(bugun, {})
    plan = {m: sum(1 for s in slotlar if s[2] == m) for m in ("reel", "post", "original", "story")}

    sonraki_kisit = ""
    adim = a["APP_BLOCK_STEPS_H"]
    if kisitlar_24s:
        sonraki_kisit = f"bir kısıt daha gelirse {adim[min(len(kisitlar_24s) + 1, len(adim)) - 1]} saat bekler"

    return {
        "bot": anahtar, "ad": b["ad"], "hesap": b["handle"], "durum": durum, "kod": kod, "aciklama": aciklama,
        "senden_gereken": senden,
        "son_yayin": son_yayin, "son_yayin_metin": f"{saat(son_yayin, simdi)} ({sure(simdi - son_yayin)} önce)" if son_yayin else "bilinmiyor",
        "siradaki": [{"zaman": t, "metin": saat(t, simdi), "mod": MOD_AD.get(m, m)} for t, m in
                     siradaki_turlar(slotlar, g, a, simdi, son_yayin)],
        "bugun": {"reels": sayac.get("reels", 0), "post": sayac.get("posts", 0), "story": sayac.get("stories", 0),
                  "ozgun": sayac.get("originals", 0)},
        "planli_tur": plan,
        "kisit_24s": len(kisitlar_24s), "hesap_engeli_24s": len(engeller_24s), "sonraki_kisit": sonraki_kisit,
        "meta_kota": g.get("quota_cache"),
    }


# ---------------------------------------------------------------- Actions hataları (isteğe bağlı)
DENEME_ADIMI = "Deneme çıktılarını media dalına koy"


def _gh(url: str, token: str) -> dict:
    """Actions'taki GITHUB_TOKEN yalnız kendi reposunu kapsar; diğer (herkese açık) repoda tokensız yeniden dener."""
    try:
        return json.loads(_http(url, token))
    except Exception:
        if not token:
            raise
        return json.loads(_http(url, ""))


def actions_hatalari(anahtar: str, simdi: float, token: str) -> list[dict]:
    repo = BOTS[anahtar]["repo"]
    since = datetime.fromtimestamp(simdi - 24 * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = urllib.parse.urlencode({"status": "failure", "created": f">={since}", "per_page": 30})
    runs = _gh(f"https://api.github.com/repos/{repo}/actions/runs?{q}", token).get("workflow_runs", [])
    sonuc = []
    for r in runs:
        jobs = _gh(r["jobs_url"] + "?per_page=10", token).get("jobs", [])
        adimlar = [s for j in jobs for s in j.get("steps", [])]
        deneme = any(s.get("name") == DENEME_ADIMI and s.get("conclusion") not in (None, "skipped") for s in adimlar)
        if r.get("name", "").lower().startswith(("deneme", "dry", "test")):
            deneme = True
        ana_is = r.get("path", "").split("@")[0] in ("", BOTS[anahtar]["wf"])  # geçici/yardımcı iş akışı mı?
        dusen = next((s.get("name") for s in adimlar if s.get("conclusion") == "failure"), "")
        t = datetime.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        sonuc.append({
            "zaman": saat(t, simdi), "is_akisi": r.get("name", ""), "tetik": r.get("event", ""),
            "tur": ("yardımcı/geçici iş akışı (paylaşım yapmaz)" if not ana_is
                    else "deneme turu (hiçbir şey paylaşmaz)" if deneme else "canlı tur"),
            "dusen_adim": dusen, "link": r.get("html_url", ""),
        })
    return sonuc


# ---------------------------------------------------------------- çıktı
def metin(d: dict) -> str:
    satir = [f"{d['ad'].upper()} ({d['hesap']}): {d['durum']}", d["aciklama"]]
    if d["senden_gereken"]:
        satir.append("Senden gereken: " + d["senden_gereken"])
    satir.append("Son paylaşım: " + d["son_yayin_metin"])
    if d["siradaki"]:
        satir.append("Sıradaki uygun turlar: " + ", ".join(f"{x['metin']} {x['mod']}" for x in d["siradaki"]))
    b, p = d["bugun"], d["planli_tur"]
    satir.append(f"Bugün: {b['reels']} Reels, {b['post']} Post, {b['story']} Story "
                 f"(planda günde {p['reel']} Reels, {p['post']} Post, {p['story']} Story turu var)")
    if d["kisit_24s"] or d["hesap_engeli_24s"]:
        k = f"Son 24 saatte {d['kisit_24s']} Instagram yayın kısıtı"
        if d["hesap_engeli_24s"]:
            k += f", {d['hesap_engeli_24s']} hesap engeli"
        satir.append(k + (f"; {d['sonraki_kisit']}." if d["sonraki_kisit"] else "."))
    for h in d.get("hatalar", []):
        ek = f" ({h['is_akisi']})" if not h["tur"].startswith(("canlı", "deneme")) else ""
        satir.append(f"Hata {h['zaman']}: {h['tur']}{ek}, düşen adım: {h['dusen_adim'] or '?'} {h['link']}")
    if "hatalar" in d and not d["hatalar"]:
        satir.append("Son 24 saatte hatalı Actions turu yok.")
    return "\n".join(satir)


def telegram_gonder(yazi: str) -> None:
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", "")
    if not tok or not chat:
        sys.exit("TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID tanımlı değil.")
    veri = urllib.parse.urlencode({"chat_id": chat, "text": yazi[:4000]}).encode()
    urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=veri), timeout=20)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Manşet Ötesi bot durum raporu (yalnız okur)")
    ap.add_argument("--bot", choices=["spor", "haber", "hepsi"], default="hepsi")
    ap.add_argument("--kaynak", default="", help="yerel klonların klasörü (boşsa GitHub'dan okunur)")
    ap.add_argument("--simdi", default="", help="test için zaman, ör. 2026-12-21T15:30+03:00")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--actions", action="store_true", help="son 24 saatteki hatalı Actions turlarını ayır")
    ap.add_argument("--telegram", action="store_true", help="raporu Telegram'a gönder")
    arg = ap.parse_args(argv)

    simdi = datetime.fromisoformat(arg.simdi).timestamp() if arg.simdi else None
    sonuc = []
    for k in (["spor", "haber"] if arg.bot == "hepsi" else [arg.bot]):
        try:
            d = bot_durumu(k, arg.kaynak, simdi)
            if arg.actions:
                try:
                    d["hatalar"] = actions_hatalari(k, simdi or datetime.now(timezone.utc).timestamp(),
                                                    os.getenv("GITHUB_TOKEN", ""))
                except Exception as e:  # Actions okunamazsa durum raporu yine çıkar
                    d["actions_hatasi"] = str(e)
        except Exception as e:
            d = {"bot": k, "ad": BOTS[k]["ad"], "hata": f"{type(e).__name__}: {e}"}
        sonuc.append(d)

    if arg.json:
        print(json.dumps(sonuc, ensure_ascii=False, indent=2))
        return 0
    yazi = "\n\n".join(metin(d) if "hata" not in d else f"{d['ad'].upper()}: okunamadı ({d['hata']})" for d in sonuc)
    print(yazi)
    if arg.telegram:
        telegram_gonder(yazi)
    return 0


if __name__ == "__main__":
    sys.exit(main())
