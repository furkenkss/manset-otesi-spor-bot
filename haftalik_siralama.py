"""Haftalık animasyonlu sıralama serisi (furkan'ın isteği 23.12.2026: "Hem gol krallığı hem puan durumu seri olsun").

Kule animasyonu `deger_siralamasi.scene`; burada veri, lig seçimi, takvim ve açıklama var.
- Salı puan durumu, perşembe gol krallığı; saat 17-18, olmazsa 22 (19-21 oyun ve quiz Reels'lerinin). Bir Reels turunun
  yerine geçer. Eski salı puan durumu Reels'i ve pazartesi puan durumu kartı bununla değişti: aynı tablo iki kez çıkmaz.
- Önce Süper Lig. Son bölümden beri yeni hafta oynanmadıysa (devre arası) sıradaki Avrupa ligi; hiçbirinde yeni hafta
  yoksa bölüm çıkmaz. Aynı lig iki seride üst üste gelmesin diye en uzun süredir çıkmayan seçilir.
- Veri ESPN (23.12.2026'da Süper Lig golcüleri TFF listesiyle birebir tuttu). Eksik ya da tutarsız veriyle video yapılmaz.
Oyuncu fotoğrafı yok; kulüp logosu inmezse o lig atlanır. Durum `posted.json` > `haftalik_siralama`.
"""
from __future__ import annotations

import re
from datetime import datetime

import requests

import deger_siralamasi as kule
import shorts_oyun as so
import takim_logo
import tr_names

STATE_KEY = "haftalik_siralama"
API = "https://site.api.espn.com/apis"
LEAGUES = (("tur.1", "Süper Lig"), ("eng.1", "Premier Lig"), ("esp.1", "La Liga"), ("ita.1", "Serie A"), ("ger.1", "Bundesliga"))
WEEKDAY = {"puan": 1, "gol": 3}
HOURS = (17, 18, 22)
MAX_TRIES = 2
MIN_ROUNDS = 5             # sezon başında tablo ve krallık bir şey anlatmaz
OUTRO = {"puan": "Her salı puan durumu, her perşembe gol krallığı", "gol": "Her perşembe gol krallığı, her salı puan durumu"}
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")

NAMES = {"Internazionale": "Inter", "AC Milan": "Milan", "AS Roma": "Roma", "Bayern Munich": "Bayern Münih", "FC Cologne": "Köln",
         "AFC Bournemouth": "Bournemouth", "Brighton & Hove Albion": "Brighton", "Tottenham Hotspur": "Tottenham",
         "Athletic Club": "Athletic Bilbao", "Hamburg SV": "Hamburg", "SC Freiburg": "Freiburg", "FC Augsburg": "Augsburg",
         "SC Paderborn 07": "Paderborn", "TSG Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart", "SV Elversberg": "Elversberg",
         "1. FC Union Berlin": "Union Berlin", "Racing Santander": "Racing Santander", "Deportivo": "Deportivo La Coruña",
         "Erzurum BB": "Erzurumspor", "Istanbul Basaksehir": "Başakşehir"}
# ESPN'in siyah ya da yanlış verdiği renkler; kalanı shorts_oyun tablosu ve ESPN'den
COLORS = {"Galatasaray": ((169, 4, 50), (253, 185, 18)), "Trabzonspor": ((128, 20, 50), (90, 180, 235)),
          "Barcelona": ((165, 0, 68), (42, 98, 201)), "Real Madrid": ((244, 245, 250), (227, 179, 65)),
          "Atlético Madrid": ((203, 53, 36), (62, 98, 196)), "Juventus": ((233, 234, 238), (35, 37, 44)),
          "Tottenham": ((237, 239, 245), (43, 74, 155)), "Borussia Dortmund": ((253, 225, 0), (26, 26, 26)),
          "Newcastle United": ((58, 61, 71), (255, 255, 255)), "Inter": ((29, 111, 208), (217, 221, 230)),
          "Milan": ((200, 16, 36), (230, 230, 230)), "Venezia": ((240, 120, 30), (20, 110, 70)),
          "Parma": ((245, 215, 60), (30, 70, 160)), "Udinese": ((225, 228, 234), (40, 40, 46)),
          "Elversberg": ((225, 228, 234), (40, 40, 46)), "Everton": ((20, 70, 190), (245, 245, 245))}


def team_name(raw: str) -> str:
    return NAMES.get(raw) or tr_names.fix_team_name(raw)


def _colors(name: str, team: dict) -> tuple:
    a, b = COLORS.get(name) or so._race_colors(name, team)
    return (b, a) if sum(a) < 130 < sum(b) else (a, b)   # lacivert zeminde kaybolan gövde olmasın


def _get(path: str, get) -> dict:
    r = get(f"{API}{path}", timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200:
        raise ValueError(f"ESPN {r.status_code}: {path}")
    return r.json()


def fetch_table(league: str, get=requests.get) -> list:
    """Puan durumu satırları (1. sıradan). Tutarsızsa ValueError."""
    groups = _get(f"/v2/sports/soccer/{league}/standings", get).get("children") or []
    if len(groups) != 1:
        raise ValueError("tek tablolu lig değil")
    colors = {t["team"]["id"]: t["team"] for t in
              _get(f"/site/v2/sports/soccer/{league}/teams", get)["sports"][0]["leagues"][0]["teams"]}
    rows = []
    for e in groups[0]["standings"]["entries"]:
        st = {s.get("name"): s.get("value") for s in e["stats"]}
        name = team_name(e["team"]["displayName"])
        takim_logo.register(name, ((e["team"].get("logos") or [{}])[0]).get("href", ""))
        row = {"id": str(e["team"]["id"]), "ad": name, "renk": _colors(name, colors.get(e["team"]["id"]) or {}),
               "sira": int(st["rank"]), "mac": int(st["gamesPlayed"]), "puan": int(st["points"]), "av": int(st["pointDifferential"]),
               "attigi": int(st["pointsFor"]), "dusme": str((e.get("note") or {}).get("description", "")).lower() in ("relegated", "relegation")}
        if int(st["wins"]) + int(st["ties"]) + int(st["losses"]) != row["mac"]:
            raise ValueError(f"{name}: galibiyet + beraberlik + mağlubiyet maç sayısını tutmuyor")
        rows.append(row)
    rows.sort(key=lambda r: r["sira"])
    pts = [r["puan"] for r in rows]
    if not 16 <= len(rows) <= 20 or [r["sira"] for r in rows] != list(range(1, len(rows) + 1)) or pts != sorted(pts, reverse=True):
        raise ValueError("tablo eksik ya da sırasız")
    return rows


def fetch_scorers(league: str, table: list, get=requests.get, clubs=None) -> list:
    """Gol krallığı: 8-12 kişi; aynı goldekiler ortadan bölünmez. Eşitlikte az maç oynayan önde yazılır, sıra ortaktır.
    clubs: önceki bölümlerden {oyuncu kimliği: kulüp}; ligden ayrılan golcü, gollerini attığı kulübün logosuyla kalır.
    Yalnız videoda görünecek oyuncular doğrulanır: listenin sonundaki bir transfer seriyi durdurmaz."""
    stats = _get(f"/site/v2/sports/soccer/{league}/statistics", get).get("stats") or []
    leaders = next((s["leaders"] for s in stats if s.get("name") == "goalsLeaders"), [])
    leaders = sorted(leaders, key=lambda x: -x["value"])
    vals = [x["value"] for x in leaders]
    cuts = [i for i in range(1, len(vals)) if vals[i] < vals[i - 1]]
    fit = [c for c in cuts if 8 <= c <= 12] or [c for c in cuts if 5 <= c < 8]
    if not fit:
        raise ValueError("golcü listesi kısa ya da eşitlik çok kalabalık")
    teams, names = {t["id"]: t for t in table}, {t["ad"]: t for t in table}
    out = []
    for x in leaders[:min(fit, key=lambda c: (abs(c - 10), -c))]:
        a = x["athlete"]
        m = re.search(r"Matches: (\d+), Goals: (\d+)", x.get("displayValue") or "")
        team = teams.get(str((a.get("team") or {}).get("id"))) or names.get((clubs or {}).get(str(a.get("id"))))
        if not m or not team or int(m[2]) != int(x["value"]) or int(m[1]) < 1:
            raise ValueError(f"golcü verisi tutarsız: {a.get('displayName')}")
        out.append({"id": str(a.get("id")), "ad": tr_names.fix_player_name(a["displayName"]), "takim": team["ad"],
                    "renk": team["renk"], "mac": int(m[1]), "gol": int(m[2])})
    out.sort(key=lambda p: (-p["gol"], p["mac"]))
    for p in out:
        p["sira"] = 1 + sum(q["gol"] > p["gol"] for q in out)
    return out


def round_label(table: list, now_tr: datetime) -> str:
    """Takımların en az %70'i aynı maç sayısındaysa 'N. hafta sonrası', değilse tarih."""
    played = [r["mac"] for r in table]
    n = max(set(played), key=played.count)
    if played.count(n) >= .7 * len(played) and max(played) == n:
        return f"{n}. hafta sonrası"
    return f"{now_tr.day} {MONTHS[now_tr.month - 1]} itibarıyla"


# ---------------------------------------------------------------- video ve açıklama
def table_spec(label: str, table: list, when: str) -> dict:
    top = max(table, key=lambda r: r["attigi"])
    gap = table[0]["puan"] - table[1]["puan"]
    items = [{"ad": r["ad"], "deger": r["puan"], "renk": r["renk"], "sag": f"{r['puan']} puan", "kirmizi": r["dusme"],
              "ek": f"{r['mac']} maç  {_signed(r['av'])}"} for r in table]
    note = "Veri: ESPN"
    return {"items": items, "parts": lambda v: (str(round(v)), "puan"), "kaide": 124, "hook": (label_up(label), "PUAN DURUMU"),
            "hook_alt": when, "baslik": f"{label_up(label)} PUAN DURUMU", "alt": when, "kaynak": note,
            "liste_kaynak": "Kırmızı: düşme hattı  •  " + note if any(r["dusme"] for r in table) else note,
            "bilgi": (f"Zirve farkı: {gap} puan" if gap else "Zirvede puanlar eşit", f"En çok gol: {top['ad']} ({top['attigi']})")}


def scorer_spec(label: str, players: list, when: str) -> dict:
    best = max(players, key=lambda p: p["gol"] / p["mac"])
    gap = players[0]["gol"] - players[1]["gol"]
    items = [{"ad": p["ad"], "deger": p["gol"], "renk": p["renk"], "sag": f"{p['gol']} gol", "ek": f"{p['mac']} maç",
              "sira": p["sira"]} for p in players]
    ratio = f"{int(100 * best['gol'] / best['mac'] + .5) / 100:.2f}".replace(".", ",")
    return {"items": items, "parts": lambda v: (str(round(v)), "gol"), "kaide": 124, "top": True,
            "hook": (label_up(label), "GOL KRALLIĞI"), "hook_alt": when, "baslik": f"{label_up(label)} GOL KRALLIĞI", "alt": when,
            "kaynak": "Veri: ESPN",
            "bilgi": (f"Zirve farkı: {gap} gol" if gap else "Zirvede gol sayıları eşit", f"Maç başına {ratio}: {best['ad']}")}


def _signed(n: int) -> str:
    return f"{n:+d}" if n else "0"


def label_up(label: str) -> str:
    return tr_names.tr_upper(label) if label in ("Süper Lig", "Premier Lig") else label.upper()   # LA LIGA, SERIE A


def caption(kind: str, label: str, rows: list, when: str) -> str:
    """Yorum/beğeni çağrısı yok (Meta etkileşim yemi sayıyor); takip satırını bot ekler."""
    tag = "#" + label.replace(" ", "")
    if kind == "puan":
        gap = rows[0]["puan"] - rows[1]["puan"]
        head = (f"{label} puan durumu ({when}): {rows[0]['ad']} {rows[0]['puan']} puanla lider, {rows[1]['ad']} "
                + (f"{gap} puan geride." if gap else "ile puanlar eşit, averaj belirliyor."))
        body = "\n".join(f"{r['sira']}. {r['ad']} {r['puan']} puan ({_signed(r['av'])})" for r in rows)
        return f"{head}\n\n{body}\n\n@mansetotesispor\n{tag} #PuanDurumu #Futbol #ManşetÖtesiSpor"
    ties = [p for p in rows if p["sira"] == 1]
    head = f"{label} gol krallığı ({when}): " + (
        f"{ties[0]['ad']} {ties[0]['gol']} golle zirvede." if len(ties) == 1
        else f"{' ve '.join(p['ad'] for p in ties)} {ties[0]['gol']} golle zirveyi paylaşıyor.")
    body = "\n".join(f"{p['sira']}. {p['ad']} ({p['takim']}) {p['gol']} gol, {p['mac']} maç" for p in rows)
    return f"{head}\n\n{body}\n\n@mansetotesispor\n{tag} #GolKrallığı #Futbol #ManşetÖtesiSpor"


# ---------------------------------------------------------------- takvim ve tekrar kilidi
def due(data: dict, now_tr: datetime) -> str | None:
    """Bu turda çıkacak seri ('puan' / 'gol') ya da None."""
    kind = next((k for k, wd in WEEKDAY.items() if wd == now_tr.weekday()), None)
    st = (data.get(STATE_KEY) or {}).get(kind) or {}
    day = f"{now_tr:%Y-%m-%d}"
    if not kind or now_tr.hour not in HOURS or st.get("last") == day or (st.get("tries") or {}).get(day, 0) >= MAX_TRIES:
        return None
    return kind


def note_try(data: dict, now_tr: datetime, kind: str) -> None:
    st = data.setdefault(STATE_KEY, {}).setdefault(kind, {})
    day = f"{now_tr:%Y-%m-%d}"
    st["tries"] = {day: (st.get("tries") or {}).get(day, 0) + 1}


def mark_done(data: dict, now_tr: datetime, ep: dict) -> None:
    """Yayından hemen önce yazılır, yayın olmadıysa bot geri alır: Meta sonucu belirsiz bırakıp turu keserse bölüm ikinci
    kez çıkmasın."""
    st = data.setdefault(STATE_KEY, {}).setdefault(ep["kind"], {})
    st["last"] = f"{now_tr:%Y-%m-%d}"
    st.setdefault("ligler", {})[ep["league"]] = {"mac": ep["total"], "gun": f"{now_tr:%Y-%m-%d}"}
    if ep["kind"] == "gol":
        clubs = data[STATE_KEY].setdefault("kulup", {})
        clubs.update({p["id"]: p["takim"] for p in ep["rows"]})


def league_order(data: dict) -> list:
    """Süper Lig hep önce; kalanlar iki seride de en uzun süredir çıkmayandan başlar."""
    state = data.get(STATE_KEY) or {}

    def last(lg):
        return max([((state.get(k) or {}).get("ligler") or {}).get(lg, {}).get("gun", "") for k in WEEKDAY])
    return [LEAGUES[0]] + sorted(LEAGUES[1:], key=lambda x: last(x[0]))


def _fresh(data: dict, kind: str, league: str, table: list) -> bool:
    """Son bölümden beri takımların çoğu yeni maç oynadı mı? İlk bölümde evet."""
    total = sum(r["mac"] for r in table)
    seen = ((data.get(STATE_KEY) or {}).get(kind) or {}).get("ligler", {}).get(league)
    if not seen and kind == "puan" and league == "tur.1" and data.get("video_standings_week") == "2026-52":
        return total > 16 * 18   # 22.12.2026'da eski tasarımla 16. hafta tablosu paylaşıldı
    # Yeni sezonda toplam küçülür: o da yeni veridir
    return not seen or total < seen["mac"] or total - seen["mac"] >= .6 * len(table)


def pick(data: dict, kind: str, now_tr: datetime, get=requests.get) -> dict | None:
    """Yayınlanabilir ilk lig: {kind, league, label, total, when, rows, spec, logos}; yoksa None."""
    for league, label in league_order(data):
        try:
            table = fetch_table(league, get)
            if min(r["mac"] for r in table) < MIN_ROUNDS or not _fresh(data, kind, league, table):
                print(f"[SIRALAMA] {label}: yeni hafta yok, sıradaki lige bakılıyor.")
                continue
            rows = table if kind == "puan" else fetch_scorers(league, table, get, (data.get(STATE_KEY) or {}).get("kulup"))
            logos = [takim_logo.get(r["ad"] if kind == "puan" else r["takim"]) for r in rows]
            if any(lg is None for lg in logos):
                raise ValueError("logosu inmeyen takım var")
        except Exception as exc:
            print(f"::warning::[SIRALAMA] {label} atlandı: {type(exc).__name__} {str(exc)[:120]}")
            if league == "tur.1":
                return None   # geçici hatada Süper Lig'in yerine başka lig geçmesin; sonraki turda yeniden denenir
            continue
        when = round_label(table, now_tr)
        return {"kind": kind, "league": league, "label": label, "total": sum(r["mac"] for r in table), "when": when, "rows": rows,
                "logos": logos, "spec": (table_spec if kind == "puan" else scorer_spec)(label, rows, when)}
    return None


def title(ep: dict) -> str:
    return f"{ep['label']} {'Puan Durumu' if ep['kind'] == 'puan' else 'Gol Krallığı'} | {ep['when'][:1].upper()}{ep['when'][1:]}"


def render(ep: dict, out_path) -> float:
    """Videoyu üretir, süresini döner."""
    kule.render(ep["spec"], ep["logos"], out_path)
    return kule.clock(len(ep["rows"]))[2]
