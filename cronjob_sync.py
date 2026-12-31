# -*- coding: utf-8 -*-
"""
cron-job.org zamanlayıcı köprüsü (iki repoda aynı dosya).

Sorun: GitHub Actions `schedule` tetiklemeleri yoğun saatlerde dakikalarca, bazen saatlerce gecikiyor.
Çözüm: cron-job.org (ücretsiz) her slotta GitHub `workflow_dispatch` API'sini tam zamanında çağırır.
GitHub cron'ları yedek olarak kalır; bot `RUN_SLOT` kilidiyle aynı slotu ikinci kez çalıştırmaz (çift paylaşım yok).

Slot listesi workflow dosyasındaki `cron:` satırlarından ve "Determine mode" case bloğundan OKUNUR; saatleri
değiştirmek için yalnızca workflow'u düzenleyip bu senkronu yeniden çalıştırmak yeterlidir.

Secret'lar (yalnızca os.environ'dan okunur, hiçbir yere yazdırılmaz):
  CRONJOB_API_KEY   : cron-job.org > Settings > API anahtarı
  CRONJOB_GH_TOKEN  : Bu repoda Actions: Read and write izni olan fine-grained GitHub token'ı. cron-job.org bu token'ı
                      istek başlığında saklar; bu yüzden yalnızca iki bot reposuna ve yalnızca Actions iznine sahip
                      ayrı bir token kullan.

Acil haber taraması (`acil_tarama.yml`): aynı senkron, cron aralığıyla tek bir "tarama" işi daha kurar (dry_run=false).

Komutlar:
  python cronjob_sync.py plan     -> ağ çağrısı yapmadan oluşturulacak işleri listeler
  python cronjob_sync.py sync     -> eksik işleri oluşturur, fazlaları siler (mevcutlara dokunmaz)
  python cronjob_sync.py refresh  -> tüm işleri yeniden yazar (token yenilendiğinde)
  python cronjob_sync.py remove   -> bu repoya ait tüm işleri siler (GitHub cron'una geri dönüş)

cron-job.org ücretsiz kota: günde 100 API isteği, iş oluşturma dakikada 5. Kota dolarsa script durur;
ertesi gün aynı komut kaldığı yerden devam eder (idempotent).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import requests

API = "https://api.cron-job.org"
TITLE_PREFIX = "MO"


class QuotaExceeded(Exception):
    pass


def parse_workflow(path: Path) -> list[dict]:
    """Workflow'dan [{cron, minute, hours, mode, slot}] listesi çıkarır."""
    text = path.read_text(encoding="utf-8")
    crons = re.findall(r"^\s*-\s*cron:\s*'([^']+)'", text, re.M)
    arms: dict[str, str] = {}
    for pats, mode in re.findall(r"^\s*((?:'[^']+'\|?)+)\)\s*\n\s*echo \"mode=(\w+)\"", text, re.M):
        for c in re.findall(r"'([^']+)'", pats):
            arms[c] = mode
    out = []
    for c in crons:
        parts = c.split()
        if len(parts) != 5 or parts[2:] != ["*", "*", "*"]:
            raise ValueError(f"Desteklenmeyen cron biçimi: {c}")
        m_s, h_s = parts[0], parts[1]
        if not m_s.isdigit():
            raise ValueError(f"Desteklenmeyen dakika: {c}")
        minute = int(m_s)
        if h_s.startswith("*/"):
            step = int(h_s[2:])
            hours = list(range(0, 24, step))
            slot = "auto"
        else:
            hours = [int(h_s)]
            slot = f"{int(h_s):02d}{minute:02d}"
        out.append({"cron": c, "minute": minute, "hours": hours, "mode": arms.get(c, "story"), "slot": slot})
    return out


def notify(failures: int) -> dict:
    """Hata maili yalnız art arda `failures` başarısızlıktan sonra: GitHub'ın arada bir verdiği 500 mail üretmesin
    (31.12.2026). Kalıcı hata (ör. token süresi) yine bildirilir; iş kapatılırsa hemen."""
    return {"onFailure": True, "onFailureCount": failures, "onSuccess": False, "onDisable": True}


def build_jobs(slots: list[dict], repo: str, workflow_file: str, gh_token: str, branch: str = "main") -> dict[str, dict]:
    repo_name = repo.split("/")[-1]
    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_file}/dispatches"
    jobs = {}
    for s in slots:
        title = f"{TITLE_PREFIX} {repo_name} {s['slot']} {s['mode']}"
        jobs[title] = {
            "title": title,
            "url": url,
            "enabled": True,
            "saveResponses": False,
            "requestTimeout": 30,
            "requestMethod": 1,  # POST
            "schedule": {
                "timezone": "UTC",
                "expiresAt": 0,
                "hours": s["hours"],
                "minutes": [s["minute"]],
                "mdays": [-1],
                "months": [-1],
                "wdays": [-1],
            },
            "notification": notify(2),
            "extendedData": {
                "headers": {
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {gh_token}",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "Content-Type": "application/json",
                    "User-Agent": "manset-otesi-scheduler",
                },
                "body": json.dumps({"ref": branch, "inputs": {"mode": s["mode"], "slot": s["slot"]}}),
            },
        }
    return jobs


SCAN_WORKFLOWS = ("econ_flash_scan.yml", "acil_tarama.yml")  # haber, spor


def build_scan_job(repo: str, gh_token: str, wf_dir: Path = Path(".github/workflows"), branch: str = "main") -> dict[str, dict]:
    """Acil haber taraması (haber: econ_flash_scan.yml, spor: acil_tarama.yml): workflow'daki tek cron satırının saat/dakika
    aralığıyla (ör. '2-57/5 4-22 * * *') `workflow_dispatch` işi. dry_run=false gönderilir, yoksa tarama deneme modunda
    kalır. GitHub'ın kendi cron'u yedektir; tarayıcı kısa sürede ikinci kez tetiklemez."""
    path = next((wf_dir / w for w in SCAN_WORKFLOWS if (wf_dir / w).exists()), None)
    if not path:
        return {}
    m = re.search(r"^\s*-\s*cron:\s*'([^']+)'", path.read_text(encoding="utf-8"), re.M)
    if not m:
        return {}
    minute_s, hour_s = m.group(1).split()[:2]

    def expand(field: str) -> list[int]:
        rng, _, step = field.partition("/")
        a, _, b = rng.partition("-")
        return list(range(int(a), int(b or a) + 1, int(step or 1)))

    title = f"{TITLE_PREFIX} {repo.split('/')[-1]} tarama {minute_s}"  # dakika başlıkta: aralık değişince sync işi yeniler
    return {title: {
        "title": title,
        "url": f"https://api.github.com/repos/{repo}/actions/workflows/{path.name}/dispatches",
        "enabled": True,
        "saveResponses": False,
        "requestTimeout": 30,
        "requestMethod": 1,  # POST
        "schedule": {"timezone": "UTC", "expiresAt": 0, "hours": expand(hour_s), "minutes": expand(minute_s),
                     "mdays": [-1], "months": [-1], "wdays": [-1]},
        "notification": notify(6),
        "extendedData": {
            "headers": {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {gh_token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
                "User-Agent": "manset-otesi-scheduler",
            },
            "body": json.dumps({"ref": branch, "inputs": {"dry_run": "false"}}),
        },
    }}


class CronJobClient:
    def __init__(self, api_key: str, req=requests):
        self.req = req
        self.h = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self.calls = 0

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        self.calls += 1
        r = self.req.request(method, f"{API}{path}", headers=self.h, data=json.dumps(body) if body is not None else None, timeout=30)
        if r.status_code == 429:
            raise QuotaExceeded(f"{method} {path}: cron-job.org kota/hız sınırı (429)")
        if r.status_code == 401:
            raise RuntimeError("cron-job.org API anahtarı geçersiz (401). CRONJOB_API_KEY secret'ını kontrol et.")
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path}: HTTP {r.status_code} {(r.text or '')[:200]}")
        try:
            return r.json() if r.text else {}
        except ValueError:
            return {}

    def list_jobs(self) -> list[dict]:
        return self._call("GET", "/jobs").get("jobs", [])

    def create(self, job: dict) -> int:
        return int(self._call("PUT", "/jobs", {"job": job}).get("jobId", 0))

    def update(self, job_id: int, job: dict) -> None:
        self._call("PATCH", f"/jobs/{job_id}", {"job": job})

    def delete(self, job_id: int) -> None:
        self._call("DELETE", f"/jobs/{job_id}")


def sync(client: CronJobClient, desired: dict[str, dict], repo: str, action: str, sleep=time.sleep) -> dict:
    repo_name = repo.split("/")[-1]
    prefix = f"{TITLE_PREFIX} {repo_name} "
    groups: dict[str, list[dict]] = {}
    for j in client.list_jobs():
        if str(j.get("title", "")).startswith(prefix):
            groups.setdefault(j.get("title", ""), []).append(j)
    # Aynı başlıkta birden çok iş (üst üste binen senkronlar) aynı slotu iki kez tetikler:
    # etkin olanı (yoksa en küçük jobId'yi) tut, kalanı sil.
    existing: dict[str, dict] = {}
    dups: list[dict] = []
    for title, lst in groups.items():
        lst = sorted(lst, key=lambda x: (0 if x.get("enabled", True) else 1, int(x.get("jobId", 0))))
        existing[title] = lst[0]
        dups.extend(lst[1:])
    report = {"created": [], "updated": [], "deleted": [], "kept": [], "duplicates": []}
    try:
        if action == "remove":
            for j in dups:
                client.delete(j["jobId"]); report["duplicates"].append(j.get("title", ""))
                sleep(1.1)
            for title, j in existing.items():
                client.delete(j["jobId"]); report["deleted"].append(title)
                sleep(1.1)
            return report
        for j in dups:
            client.delete(j["jobId"]); report["duplicates"].append(j.get("title", ""))
            sleep(1.1)
        for title, j in existing.items():
            if title not in desired:
                client.delete(j["jobId"]); report["deleted"].append(title)
                sleep(1.1)
        for title, job in desired.items():
            if title in existing:
                if action == "refresh":
                    client.update(existing[title]["jobId"], job); report["updated"].append(title)
                    sleep(1.1)
                else:
                    report["kept"].append(title)
                continue
            client.create(job); report["created"].append(title)
            sleep(13)  # oluşturma sınırı: dakikada 5
    except QuotaExceeded as exc:
        report["stopped"] = str(exc)
    return report


def main(argv: list[str]) -> int:
    action = (argv[1] if len(argv) > 1 else "plan").strip().lower()
    if action not in ("plan", "sync", "refresh", "remove"):
        print("Kullanım: python cronjob_sync.py [plan|sync|refresh|remove]")
        return 2
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    wf = os.environ.get("CRONJOB_WORKFLOW_FILE", "").strip()
    if not repo or not wf:
        print("GITHUB_REPOSITORY ve CRONJOB_WORKFLOW_FILE gerekli.")
        return 2
    # Virgüllü birden çok workflow olabilir (spor: spor_bot.yml + youtube_shorts_bot.yml). Hepsi TEK senkronda
    # verilmeli: ayrı senkron, diğer workflow'un işlerini fazlalık sanıp siler.
    plans = []
    for name in [w.strip() for w in wf.split(",") if w.strip()]:
        plans.append((name, parse_workflow(Path(".github/workflows") / name)))
        print(f"{len(plans[-1][1])} zamanlı slot bulundu ({name}).")
    slots = [s for _, lst in plans for s in lst]
    if action == "plan":
        for s in slots:
            print(f"  {s['slot']:>5}  {s['mode']:<9} UTC {','.join(map(str, s['hours']))}:{s['minute']:02d}")
        for t, j in build_scan_job(repo, "x").items():
            sc = j["schedule"]
            print(f"  {t}: UTC saat {sc['hours'][0]}-{sc['hours'][-1]}, dakika {','.join(map(str, sc['minutes']))}")
        return 0
    api_key = os.environ.get("CRONJOB_API_KEY", "").strip()
    gh_token = os.environ.get("CRONJOB_GH_TOKEN", "").strip()
    if not api_key or (action != "remove" and not gh_token):
        print("::error::CRONJOB_API_KEY ve CRONJOB_GH_TOKEN secret'ları tanımlı değil.")
        return 1
    desired = {}
    for name, lst in plans:
        desired.update(build_jobs(lst, repo, name, gh_token))
    desired.update(build_scan_job(repo, gh_token))  # acil haber taraması
    client = CronJobClient(api_key)
    report = sync(client, desired, repo, action)
    for k in ("created", "updated", "deleted"):
        print(f"{k}: {len(report[k])}")
        for t in report[k]:
            print(f"  - {t}")
    print(f"Çift iş silindi: {len(report['duplicates'])}")
    print(f"değişmeyen: {len(report['kept'])} • API isteği: {client.calls}")
    if report.get("stopped"):
        print(f"::warning::{report['stopped']}. Kota yarın yenilenir; aynı komutu tekrar çalıştır, kaldığı yerden devam eder.")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### cron-job.org senkronu ({action})\n\n"
                    f"Oluşturulan: {len(report['created'])} • Güncellenen: {len(report['updated'])} • "
                    f"Silinen: {len(report['deleted'])} • Çift iş silindi: {len(report['duplicates'])} • Değişmeyen: {len(report['kept'])}\n")
            if report.get("stopped"):
                f.write(f"\n⚠️ {report['stopped']} — yarın tekrar çalıştır.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
