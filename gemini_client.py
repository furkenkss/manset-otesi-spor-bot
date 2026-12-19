"""Gemini REST istemcisi: model yedek zinciri + API anahtarını başlıkta gönderme.

- Anahtar URL'ye değil `x-goog-api-key` başlığına konur (loglara/hata mesajlarına sızmaz).
- Model sırası: GEMINI_MODEL (virgüllü liste olabilir) + DEFAULT_MODELS. Bir model 403/404 verirse
  (erişim kapatıldı / kaldırıldı) bu süreçte bir daha denenmez; 429/5xx/ağ hatasında sıradaki modele geçilir.
- Google'ın güncel model durumu: https://ai.google.dev/gemini-api/docs/deprecations
"""
import os

try:
    import requests as _requests
except Exception:  # pragma: no cover
    _requests = None

# İlk sıradaki bugün çalışan model; diğerleri yalnızca ilki hata verirse denenir.
DEFAULT_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash")
_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_DEAD_MODELS: set = set()


def model_chain() -> list:
    chain = [m.strip() for m in os.getenv("GEMINI_MODEL", "").split(",") if m.strip()]
    for m in DEFAULT_MODELS:
        if m not in chain:
            chain.append(m)
    alive = [m for m in chain if m not in _DEAD_MODELS]
    return alive or chain


def generate_content(payload: dict, timeout: int = 20, requests_mod=None, models=None):
    """(response, kullanılan_model) döner. Anahtar yoksa (None, ""); hiçbir model 200 vermezse (son_yanıt, "")."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    req = requests_mod or _requests
    if not api_key or req is None:
        return None, ""
    last = None
    for model in (models or model_chain()):
        try:
            r = req.post(
                _ENDPOINT.format(model=model),
                json=payload,
                headers={"x-goog-api-key": api_key},
                timeout=timeout,
            )
        except Exception as exc:
            print(f"Gemini [{model}] ağ hatası: {str(exc)[:80]}")
            continue
        code = getattr(r, "status_code", 0)
        if code == 200:
            return r, model
        last = r
        if code in (403, 404):
            _DEAD_MODELS.add(model)
        print(f"Gemini [{model}] HTTP {code}; sıradaki modele geçiliyor.")
    return last, ""
