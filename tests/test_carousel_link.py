"""Carousel linki Telegram mesajı: python3 tests/test_carousel_link.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import carousel_link as cl  # noqa: E402

SENT = []


class Resp:
    status_code = 200

    def json(self):
        return {"permalink": "https://www.instagram.com/p/ABC/"}


cl.requests.get = lambda *a, **k: Resp()
cl.requests.post = lambda url, json=None, **k: SENT.append(json) or Resp()
cl.account_guard.nonessential_api_allowed = lambda: True
os.environ.update(TELEGRAM_BOT_TOKEN="t", TELEGRAM_CHAT_ID="1")

assert cl.send("1", "tok", "Deprem çantasında neler bulunmalı?\n\nmetin", "@manset.otesi")
assert "https://www.instagram.com/p/ABC/" in SENT[-1]["text"] and "Deprem çantasında" in SENT[-1]["text"]

# Link okunamazsa profil linki gider
cl.account_guard.nonessential_api_allowed = lambda: False
assert cl.send("1", "tok", "Başlık", "@manset.otesi")
assert "https://www.instagram.com/manset.otesi/" in SENT[-1]["text"]

# Telegram hatası turu düşürmez
cl.requests.post = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("token sızmamalı"))
assert cl.send("1", "tok", "Başlık", "@manset.otesi") is False

items = [{"media_type": "VIDEO", "caption": "DEPREM ÇANTASI rehberi"},
         {"media_type": "CAROUSEL_ALBUM", "caption": "Enflasyon"}]
assert cl.pick(items, "deprem çantası") is items[0]
assert cl.pick(items) is items[1]
assert cl.pick(items, "yok böyle") is None
print("OK")
