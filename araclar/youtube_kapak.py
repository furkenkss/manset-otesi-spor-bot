"""Yayınlanmış Shorts'lara sonradan kapak ekler (furkan 27.12.2026: profilde videoların sonu görünüyor).

Video silinmez, yeniden yüklenmez: yalnız özel kapak konur. Kapak başlıktan kurulur (shorts_kanca), cevabı ele vermez.
Kullanım: python3 araclar/youtube_kapak.py [--dry-run DİZİN] [--limit N]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import shorts_kanca  # noqa: E402
import takim_logo  # noqa: E402


# Bir çalıştırmada en çok (furkan 27.12.2026: "10da sınır koyduysa 9 olarak tamamla"; YouTube 10 kapaktan sonra 429 verdi)
BATCH = 9


def classify(title: str) -> tuple:
    """Yayınlanmış başlıktan (tür, içerik, kapak başlığı)."""
    title = re.sub(r"\s*#\w+", "", title).split("Goller")[0].strip()
    low = title.lower()
    if "bu futbolcu kim" in low:
        clubs = [c.strip() for c in title.split("...")[0].split(",") if c.strip()]
        return "game", {"type": "career", "stops": [["", c, ""] for c in clubs]}, title
    if "simülasyon" in low and " - " in title:
        home, _, away = title.split(":")[0].partition(" - ")
        return "game", {"type": "sim", "home": home.strip(), "away": away.strip()}, title
    if "zirve yarışı" in low:
        return "game", {"type": "race", "league": title[:low.index(" zirve")]}, title
    if "logo" in low or "arma" in low:
        return "game", {"type": "logoquiz"}, title
    for mark, board in (("puan durumu", "puan"), ("gol krall", "gol"), ("en değerli", "deger")):
        if mark in low:
            return "ranking", {"board": board}, title
    title = re.sub(r"^(?:spor quiz:|ms \|)\s*", "", title, flags=re.I)
    logos = [x for x in takim_logo.news_logos(title, "") if x is not None]
    if "maçın akışı" in low or "maç sonu" in low or low.startswith("ms |"):
        return "match_end", {"logos": logos}, title.split("|")[0].strip()
    if title.endswith(("?", "…")) or low.startswith("spor quiz"):  # soru metninde skor geçebilir ("3-1 yenen takım?")
        return "quiz", {"question": title, "logos": []}, title
    if re.search(r"\s\d+-\d+\s", title):
        return "match_end", {"logos": logos}, title.split("\n")[0].split("|")[0].split("Goller")[0].strip()
    return "news", {"logos": logos}, title


def uploads(youtube) -> list:
    """[(video kimliği, başlık)] yeniden eskiye."""
    channel = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    out, page = [], None
    while True:
        res = youtube.playlistItems().list(part="snippet", playlistId=playlist, maxResults=50, pageToken=page).execute()
        out += [(i["snippet"]["resourceId"]["videoId"], i["snippet"]["title"]) for i in res.get("items", [])]
        page = res.get("nextPageToken")
        if not page:
            return out


def covered(youtube, ids: list) -> set:
    """Özel kapağı zaten olanlar: yeniden koymak kanalın kapak sınırını (429) boşa harcar."""
    out = set()
    for i in range(0, len(ids), 50):
        res = youtube.videos().list(part="contentDetails", id=",".join(ids[i:i + 50])).execute()
        out |= {v["id"] for v in res.get("items", []) if v["contentDetails"].get("hasCustomThumbnail")}
    return out


def main(argv=None) -> int:
    import yt_uploader
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", default="", help="YouTube'a kapak koymaz; kapakları bu dizine yazar")
    ap.add_argument("--limit", type=int, default=100)
    args = ap.parse_args(argv)
    youtube = yt_uploader.client()
    problem = yt_uploader.check_channel(youtube)  # kişisel kanala asla dokunulmaz
    if problem:
        print(f"HATA: {problem}")
        return 1
    folder = Path(args.dry_run or "kapaklar")
    folder.mkdir(parents=True, exist_ok=True)
    videos = uploads(youtube)[:args.limit]
    if not args.dry_run:
        skip = covered(youtube, [v for v, _ in videos])
        videos = [(v, t) for v, t in videos if v not in skip]
        print(f"{len(skip)} videonun kapağı zaten var, atlandı.")
    if not args.dry_run:
        print(f"Kapak bekleyen {len(videos)} video; bu turda en çok {BATCH}.")
        videos = videos[:BATCH]
    done = 0
    for video_id, title in videos:
        kind, item, main_title = classify(title)
        path = shorts_kanca.cover(folder / f"{video_id}.jpg", kind, item, main_title)
        print(f"{video_id} [{kind}] {title}")
        if not path or args.dry_run:
            done += bool(path)
            continue
        result = yt_uploader.set_thumbnail(youtube, video_id, path)
        if result is None:  # sınır dolunca çalışma başarısız sayılmaz (hata e-postası gitmesin), sonraki gün sürer
            print(f"Kapak sınırı doldu: {done}/{len(videos)} videoya kapak eklendi, kalanı daha sonra.")
            return 0
        if not result:
            print(f"Durdu: {done}/{len(videos)} videoya kapak eklendi.")  # aynı hata hepsinde tekrarlanmasın
            return 1
        done += 1
    print(f"{done}/{len(videos)} videonun kapağı hazır" + (" (deneme)." if args.dry_run else " ve eklendi."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
