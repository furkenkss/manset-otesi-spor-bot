"""Son dakika turu gecikme testi (ağ yok). Başlıklar 21-23.12.2026 (spor) çalıştırma kayıtlarından. Çalıştır: python tests/test_son_dakika.py"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import acil_tarama as at  # noqa: E402
import bot  # noqa: E402

# 1) Tarayıcı: paylaşılmış büyük haber arkasındaki yenisini gölgelemesin
now = time.time()


def item(src, title, age=5):
    return {"source": src, "tier": 1, "lang": "tr", "title": title, "summary": "", "pub_ts": now - age * 60}


ITEMS = [item("A", "Barış Göktürk görevinden istifa etti"), item("B", "Barış Göktürk görevinden istifa etti, açıklama yaptı"),
         item("A", "Richarlison Trabzonspor ile imzayı attı"), item("B", "Trabzonspor'da Richarlison imzayı attı")]
posted = {"today_items": [{"title": "Barış Göktürk görevinden istifa etti", "sum": ""}]}
assert "Göktürk" in at.find_big_news(ITEMS, now, "spor")["titles"][0]
hit = at.find_big_news(ITEMS, now, "spor", skip=lambda t: at.already_shared(posted, t))
assert hit and "Richarlison" in hit["titles"][0], hit

# 2) Kupa haberi SÜPER LİG etiketiyle çıkmasın
assert bot.classify_sport_category("Galatasaray, Ziraat Türkiye Kupası'nda Muşspor'u 7-0 yendi", "") == "TÜRKİYE KUPASI"
assert bot.classify_sport_category("Fenerbahçe turu geçti", "Fenerbahçe, Ziraat Türkiye Kupası'nda rakibini eledi.") == "TÜRKİYE KUPASI"
assert bot.classify_sport_category("Galatasaray Süper Lig'de lider", "Türkiye Kupası maçı da var.") == "SÜPER LİG"


# 3) Bot: bulunan haberin ilk kaynağı elenince aynı olayın başka kaynağı aynı turda denenir
def cand(source, title, age):
    return {"source": source, "tier": 1, "lang": "tr", "title": title, "summary": "x", "link": f"https://x/{source}",
            "category": "SÜPER LİG", "age_minutes": age, "corroborations": 2, "trusted_corroborations": 2}


T = "Trabzonspor'da Richarlison imzayı attı"
os.environ["ACIL_HABER"] = json.dumps({"titles": [T], "sources": ["AA", "TRT"]}, ensure_ascii=False)
published, notes = [], []
bot.enrich_summary_from_url = lambda link, summary, title="": summary
bot.save_posted = lambda data: None
bot.desk_review = lambda art: []
bot._spor_metin_hazirla = lambda art, data, now_tr: True
bot.verify_sports_relevance = lambda art: art["source"] != "AA"
bot._publish_spor_breaking = lambda art, *a: published.append(art["source"]) or True
bot.send_ops_notification = lambda *a, **k: notes.append(a)
data = {"urls": [], "today_items": []}
assert bot._run_breaking([cand("AA", T, 3), cand("TRT", T, 6)], data, datetime.now(), "d")
assert published == ["TRT"] and not notes, (published, notes)

# 4) Hiçbiri paylaşılamazsa neden Telegram'a yazılır
published.clear()
bot.verify_sports_relevance = lambda art: False
assert not bot._run_breaking([cand("AA", T, 3), cand("TRT", T, 6)], data, datetime.now(), "d")
assert not published and len(notes) == 1 and "AA" in notes[0][1] and "TRT" in notes[0][1], notes
print("OK")
