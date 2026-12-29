"""X için günlük ilgi analizi (furkan 26.12.2026: "gemini ile her gün analizi ilgi çekenleri x'te yap"). İki botta aynı dosya.

Ücretsiz alınabilen iki veri (günde bir kez, hesap başına 1 Buffer + 1 Gemini isteği):
- kendi X gönderilerimizin Buffer'daki ölçümleri (beğeni, repost, görüntülenme; Buffer günde bir yeniler),
- Google Trendler Türkiye günlük arama akışı (RSS, anahtarsız).
Başkalarının X'teki gönderileri ve X gündemi ücretli API ister; OKUNMAZ.

Gemini bunlardan yalnız YAZIM notu çıkarır; X metnine yeni bilgi, ad ya da rakam sokamaz (x_paylasim.faithful) ve gündem
etiketi eklenmez (X, gündem konularına otomatik gönderiyi yasaklıyor). Durum: posted.json > x_paylasim.analiz.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

import requests

import gemini_client

TRENDS_URL = "https://trends.google.com/trending/rss?geo=TR"
MODELS = ("gemini-3.1-flash-lite",)
MIN_MEASURED = 10              # bundan az ölçülmüş gönderiden sonuç çıkarılmaz
WEIGHTS = {"impressions": 0.01, "views": 0.01, "reactions": 1, "comments": 2, "reposts": 3, "quotes": 3, "shares": 3}
_POSTS = ("query Posts($input: PostsInput!) { posts(input: $input, first: 50) "
          "{ edges { node { text dueAt metrics { type value } } } } }")
_PROMPT = """Bir Türk haber hesabının X (Twitter) metinlerini yazan editöre en çok 4 maddelik kısa yazım notu hazırla.
Notlar yalnız ÜSLUP olsun (ilk cümle neyle başlamalı, uzunluk, hangi tür ayrıntı öne alınmalı, bugün okurun ilgisi nerede).
Soru sordurma, abartı ve tık tuzağı önerme, etiket ya da gündem konusu ekletme. Veriden çıkmayan sonuç uydurma.
Yalnız maddeleri yaz.

BUGÜN TÜRKİYE'DE ÇOK ARANANLAR:
{trends}

{own}"""


def fetch_trends(get=None) -> list[str]:
    try:
        r = (get or requests.get)(TRENDS_URL, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            print(f"X analizi: Google Trendler HTTP {r.status_code}")
            return []
        out = []
        for item in ET.fromstring(r.content).iter("item"):
            title = (item.findtext("title") or "").strip()
            traffic = next((c.text for c in item if c.tag.endswith("approx_traffic")), "") or ""
            if title:
                out.append(f"{title} ({traffic.strip()})" if traffic.strip() else title)
        return out[:20]
    except Exception as exc:
        print(f"X analizi: Google Trendler okunamadı ({type(exc).__name__})")
        return []


def score(metrics) -> float:
    return sum(WEIGHTS.get(str(m.get("type")), 0) * float(m.get("value") or 0) for m in metrics or [])


def own_posts(graphql, org: str, channel: str) -> list[tuple]:
    """[(puan, metin)], ölçümü olan yayınlanmış gönderiler."""
    data = graphql(_POSTS, {"input": {"organizationId": org, "filter": {"channelIds": [channel], "status": ["sent"]}}})
    out = []
    for edge in (data.get("posts") or {}).get("edges") or []:
        node = edge.get("node") or {}
        if node.get("metrics"):
            out.append((score(node["metrics"]), str(node.get("text") or "")))
    return out


def _own_block(posts: list[tuple]) -> str:
    if len(posts) < MIN_MEASURED or not any(s for s, _ in posts):
        return "KENDİ GÖNDERİLERİMİZ: henüz yeterli ölçüm yok."
    ranked = sorted(posts, key=lambda p: p[0], reverse=True)
    def lines(rows):
        return "\n".join("- (%.0f puan) %s" % (s, " ".join(t.split())[:200]) for s, t in rows)
    return f"EN ÇOK İLGİ GÖRENLERİMİZ:\n{lines(ranked[:5])}\n\nEN AZ İLGİ GÖRENLERİMİZ:\n{lines(ranked[-5:])}"


def notes(state: dict, now_tr: datetime, graphql=None, org: str = "", channel: str = "", generate=None, get=None) -> str:
    """Bugünün yazım notu; günde bir kez üretilir. Hata paylaşımı etkilemez (boş not)."""
    today = now_tr.strftime("%Y-%m-%d")
    saved = state.get("analiz") or {}
    if saved.get("date") == today:
        return saved.get("notes", "")
    # hata olsa da bugün yeniden denenmez (kota); o gün dünkü not kullanılır (29.12.2026: 429 yüzünden boş kaldı)
    state["analiz"] = {"date": today, "notes": saved.get("notes", "")}
    try:
        posts = []
        if graphql and org and channel:
            try:
                posts = own_posts(graphql, org, channel)
            except Exception as exc:
                print(f"X analizi: gönderi ölçümleri okunamadı ({str(exc)[:200]})")
        trends = fetch_trends(get)
        measured = sum(1 for s, _ in posts if s)
        if not trends and measured < MIN_MEASURED:
            return ""
        prompt = _PROMPT.format(trends=", ".join(trends) or "okunamadı", own=_own_block(posts))
        response, _ = (generate or gemini_client.generate_content)(
            {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.3}}, models=MODELS)
        if response is None or response.status_code != 200:
            return ""
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()[:700]
        state["analiz"].update(notes=text, trends=trends[:10], measured=measured)
        return text
    except Exception as exc:
        print(f"X analizi yapılamadı ({type(exc).__name__})")
        return ""
