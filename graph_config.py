"""Graph API taban adresi (tek yerden). Sürüm GRAPH_API_VERSION ortam değişkeniyle geçersiz kılınabilir.

Meta eski sürümleri belirli aralıklarla kapatır (v21.0: 21 Ocak 2027). Güncel sürümler:
https://developers.facebook.com/docs/graph-api/changelog/versions
Workflow'da repo değişkeni (Settings > Variables > Actions) olarak GRAPH_API_VERSION tanımlanırsa
kodu değiştirmeden sürüm yükseltilebilir ya da geri alınabilir.
"""
import os

DEFAULT_GRAPH_API_VERSION = "v25.0"
GRAPH_API_VERSION = os.environ.get("GRAPH_API_VERSION", "").strip() or DEFAULT_GRAPH_API_VERSION
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"
