# -*- coding: utf-8 -*-
"""Acil uyarılar e-postayla (kullanıcı isteği 24.12.2026; iki repoda aynı dosya). Yalnız standart kütüphane.

Sunucu ve ek servis yok: acil durum görülünce repoda 'acil' etiketli bir GitHub kaydı (issue) açılır ve repo sahibi
anılır; GitHub bunu sahibin e-postasına gönderir. 5 dakikalık tarama workflow'undan çalışır, durumu posted.json'dan okur
(bot koduna ve bildirim kanallarına dokunmaz). Her olay için tek kayıt açılır; sorun geçince kayıt kendiliğinden kapanır.
Kayıtlar herkese açıktır: içine anahtar, token ya da hata gövdesi yazma.

Durumlar: erisim (Instagram hesabına erişilemiyor: doğrulama/kısıt), api (Meta API erişim engeli),
durdu (gündüz 6 saattir hiç paylaşım yok).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TSI = timezone(timedelta(hours=3))
LABEL = "acil"
SILENT_HOURS = 6
WATCH_FROM, WATCH_TO = 10, 24   # bu saatler dışında sessizlik normaldir (gece 02:30-07:00 paylaşım yok)


def conditions(data: dict, now: float) -> dict:
    """{tür: (olay anahtarı, başlık, açıklama)}. Boşsa her şey yolunda."""
    g = data.get("account_guard") or {}
    out = {}
    lost = g.get("access_lost") or {}
    if lost.get("active"):
        out["erisim"] = (int(lost.get("since", 0) or 0), "Instagram hesabına erişilemiyor, paylaşım durdu",
                         "Instagram uygulamasını aç ve hesapta bir uyarı ya da kimlik doğrulama isteği var mı bak. "
                         "Doğrulamayı tamamlayınca bot kendiliğinden devam eder.")
    cooling = float(g.get("cooldown_until", 0) or 0) > now
    api_at = float(g.get("api_blocked_at", 0) or 0)
    if cooling and api_at and now - api_at < 25 * 3600 and "API" in str(g.get("cooldown_reason", "")):
        out["api"] = (int(api_at), "Meta, uygulamanın API erişimini engelledi",
                      "developers.facebook.com adresinde uygulamanın uyarılarına bak. Engel kalkana kadar paylaşım yok.")
    hour = datetime.fromtimestamp(now, TSI).hour
    last = max((float(e[0]) for e in g.get("log") or []), default=0.0)
    if not out and not cooling and WATCH_FROM <= hour < WATCH_TO and now - last > SILENT_HOURS * 3600:
        when = datetime.fromtimestamp(last, TSI).strftime("%d.%m %H:%M") if last else "2 günden önce"
        out["durdu"] = (int(last), f"Bot {SILENT_HOURS} saattir hiçbir şey paylaşmadı",
                        f"Son paylaşım: {when}. Repodaki Actions sekmesinde kırmızı tur var mı bak "
                        "ya da Claude'dan kontrol etmesini iste.")
    return out


def _api(method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        data=json.dumps(body).encode() if body is not None else None, method=method,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json",
                 "User-Agent": "acil-eposta"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read() or "{}")


def _marker(kind: str, key) -> str:
    return f"<!-- acil:{kind}:{key} -->"


def sync(data: dict, owner: str, now: float | None = None, api=None, write: bool = True) -> list:
    """Açılması/kapanması gereken kayıtları uygular. Dönen: yapılanların listesi."""
    now = time.time() if now is None else now
    api = api or _api
    found = conditions(data, now)
    query = urllib.parse.urlencode({"labels": LABEL, "state": "all", "per_page": 50, "sort": "created", "direction": "desc"})
    issues = [i for i in api("GET", f"/issues?{query}") if "pull_request" not in i]
    done = []
    for kind, (key, title, text) in found.items():
        marker = _marker(kind, key)
        if any(marker in (i.get("body") or "") for i in issues):
            continue  # bu olay için e-posta gitti (kayıt elle kapatılsa da yeniden açılmaz)
        done.append(f"aç: {kind}")
        if write:
            api("POST", "/issues", {"title": f"ACİL: {title}", "labels": [LABEL], "assignees": [owner],
                                    "body": f"@{owner} {text}\n\n{marker}"})
    for i in issues:
        body = i.get("body") or ""
        for kind in ("erisim", "api", "durdu"):
            if i.get("state") == "open" and f"<!-- acil:{kind}:" in body and kind not in found:
                # Sessizlik saatinde 'durdu' koşulu düşer ama sorun geçmiş sayılmaz: ancak yeni paylaşım olunca kapanır
                if kind == "durdu" and not _published_since(data, body):
                    continue
                done.append(f"kapat: {kind}")
                if write:
                    api("PATCH", f"/issues/{i['number']}", {"state": "closed", "state_reason": "completed"})
    return done


def _published_since(data: dict, body: str) -> bool:
    key = float(body.split("<!-- acil:durdu:", 1)[1].split(" ", 1)[0])
    return any(float(e[0]) > key + 1 for e in (data.get("account_guard") or {}).get("log") or [])


def main() -> None:
    if not (os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPOSITORY")):
        print("GitHub bilgisi yok; e-posta uyarısı atlanıyor.")
        return
    owner = os.environ["GITHUB_REPOSITORY"].split("/")[0]
    if "--deneme" in sys.argv:
        number = _api("POST", "/issues", {
            "title": "Deneme: acil uyarı e-postası", "labels": [LABEL], "assignees": [owner],
            "body": f"@{owner} Bu bir deneme. Bu e-posta geldiyse acil uyarılar sana ulaşıyor; bir şey yapman gerekmiyor."})["number"]
        _api("PATCH", f"/issues/{number}", {"state": "closed", "state_reason": "completed"})
        print(f"Deneme kaydı açılıp kapatıldı: #{number}")
        return
    try:
        with open("posted.json", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print(f"posted.json okunamadı ({type(exc).__name__}); atlanıyor.")
        return
    write = os.environ.get("DRY_RUN", "0") != "1"
    done = sync(data, owner, write=write)
    print(("Deneme modu. " if not write else "") + ("Yapılan: " + ", ".join(done) if done else "Acil bir durum yok."))


if __name__ == "__main__":
    main()
