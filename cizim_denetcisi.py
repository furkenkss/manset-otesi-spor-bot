"""Defne — Çizim Denetçisi (Gemini Vision).

Yapay zekâ ile üretilen HER çizimi yayından önce denetler; onaylamadığı görsel paylaşılmaz.
Ayrıca fotoğraftan çizime çevrilecek kaynak fotoğrafları eler (yalnız gerçek maç fotoğrafı geçer;
kulüp logolu kadro grafiği, infografik, TV ekran görüntüsü, basın toplantısı vb. reddedilir).

Kural: denetim yapılamazsa (anahtar yok, ağ/HTTP hatası, bozuk yanıt) görsel ONAYLANMAMIŞ sayılır (kapalı hata).
Diğer kurul ajanlarının aksine burada "emin değilsem geçir" yok: kullanıcı kararı (21.12.2026), soldaki "üç yıldız"
gibi bozuk çizimler yayına çıkmasın.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time
from pathlib import Path

from PIL import Image

from gemini_client import generate_content

AGENT = {"name": "Defne", "title": "Çizim Denetçisi"}
_MAX_SIDE = 768  # Gemini'ye giden kopya: küçük tutulur (ücretsiz katman, hızlı yanıt)

DRAWING_RULES = (
    "REJECT the image (approve=false) if ANY of these is visible, even small or in a corner:\n"
    "1. Stars (one or several, e.g. a row of three stars), crests, club badges, emblems, logos, sponsor marks, "
    "watermarks or signatures.\n"
    "2. Any letters, words, numbers, shirt numbers, scoreboards or text-like scribbles.\n"
    "3. A drawn face: eyes, eyebrows, nose, mouth, lips or a beard on any player. Hair, ears, the head outline and "
    "a blank skin-coloured face are FINE and expected (that is the house style), do not reject for them.\n"
    "4. Clearly broken anatomy on a main (large, foreground) figure that a viewer would notice on a phone: extra "
    "or missing arms/legs/heads, two bodies fused together, melted or spaghetti-like limbs, a hand with obviously "
    "wrong shape, floating body parts, a body cut in half. Ignore tiny simplifications on small background "
    "figures or simplified cartoon hands.\n"
    "5. Cartoon characters, mascots, animals or objects unrelated to football; a collage or several unrelated scenes.\n"
    "6. Glitches, heavy blur, half-rendered areas, duplicated balls stuck to bodies, warped goal posts or pitch lines "
    "that make the scene look broken.\n"
    "7. It looks like a real photograph instead of a clean drawing/illustration.\n"
    "8. It does not show the expected scene described below.\n"
    "Approve only a clean, coherent football illustration with none of the above."
)

SOURCE_RULES = (
    "For EACH photo decide if it is a REAL PHOTOGRAPH taken during a football match on the pitch (players in action, "
    "a shot, a header, a tackle, a goalkeeper save, a goal celebration on the pitch). Mark ok=false for: logos, club "
    "badges, line-up or squad graphics, infographics, posters, anything mostly text or numbers, TV broadcast "
    "screenshots with score bugs or channel logos, press conferences, studio shots, single-person portrait/headshot "
    "close-ups, empty stadiums, crowd-only shots, collages, cartoons or drawings."
)


def _img_part(path) -> dict | None:
    """Görseli küçültüp JPEG olarak inline_data parçasına çevirir; açılamazsa None."""
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((_MAX_SIDE, _MAX_SIDE), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
        return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode("ascii")}}
    except Exception:
        return None


def _ask(parts: list, requests_mod=None, timeout: int = 40):
    """Gemini'ye sorar; ayrıştırılmış JSON ya da (None, sebep) döner."""
    if not os.getenv("GEMINI_API_KEY", "").strip():
        return None, "no_api_key"
    try:
        r, _model = generate_content(
            {"contents": [{"parts": parts}],
             "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"}},
            timeout=timeout, requests_mod=requests_mod)
        if r is None or getattr(r, "status_code", 0) != 200:
            return None, f"http_{getattr(r, 'status_code', 0)}"
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I | re.S).strip()
        return json.loads(raw), ""
    except Exception as exc:
        return None, f"parse:{str(exc)[:60]}"


SOURCE_COMPARE_RULE = (
    "9. The SECOND image is the ORIGINAL PHOTO the drawing was made from. The shirt and shorts colours and stripe "
    "patterns of the main players in the drawing must match the photo (black-and-white stripes stay black-and-white "
    "stripes, a white shirt must not become blue, red or grey, a team must not get another club's colours). Reject "
    "if a main player's kit colour or pattern is clearly different, or if the drawing shows a different scene."
)


def review_drawing(path, expected_scene: str = "", requests_mod=None, source_path=None) -> dict:
    """Tek çizimi denetler. source_path verilirse (fotoğraftan çizim) forma renkleri ve sahne kaynakla karşılaştırılır.
    Dönen: {"approve": bool, "issues": [..], "fallback": bool}. fallback=True: denetim yapılamadı, görsel onaylanmadı."""
    part = _img_part(path)
    if part is None:
        return {"approve": False, "issues": ["görsel açılamadı"], "fallback": True}
    src_part = _img_part(source_path) if source_path else None
    if source_path and src_part is None:
        return {"approve": False, "issues": ["kaynak fotoğraf açılamadı"], "fallback": True}
    prompt = (
        f"You are {AGENT['name']}, the strict drawing inspector of a football news Instagram page. "
        "Inspect the FIRST image, an AI-generated illustration, before it is published.\n"
        f"{DRAWING_RULES}\n" + (f"{SOURCE_COMPARE_RULE}\n" if src_part else "") +
        f"\nEXPECTED SCENE: {expected_scene or 'a football match scene'}\n\n"
        'Answer ONLY JSON: {"approve": true/false, "issues": ["short Turkish reason"]}'
    )
    parts = [{"text": prompt}, part] + ([src_part] if src_part else [])
    js, why = _ask(parts, requests_mod=requests_mod)
    if not isinstance(js, dict):
        return {"approve": False, "issues": [f"denetim yapılamadı ({why or 'yanıt yok'})"], "fallback": True}
    issues = [str(x)[:120] for x in (js.get("issues") or []) if str(x).strip()]
    return {"approve": js.get("approve") is True, "issues": issues, "fallback": False}


def review_source_photos(paths: list, context: str = "", requests_mod=None) -> list[dict]:
    """Fotoğraftan çizime çevrilecek adayları tek istekle eler. Her yol için {"ok": bool, "reason": str}.
    Denetim yapılamazsa hepsi ok=False."""
    parts: list = []
    idx_map = []
    for i, p in enumerate(paths):
        part = _img_part(p)
        if part is None:
            continue
        parts.append({"text": f"PHOTO {len(idx_map)}:"})
        parts.append(part)
        idx_map.append(i)
    out = [{"ok": False, "reason": "açılamadı"} for _ in paths]
    if not idx_map:
        return out
    prompt = (
        f"You are {AGENT['name']}, photo editor of a football news page. {SOURCE_RULES}\n"
        f"Match context: {context}\n"
        f"There are {len(idx_map)} photos, numbered from 0. "
        'Answer ONLY JSON: {"photos": [{"index": 0, "ok": true/false, "reason": "short Turkish reason"}]}'
    )
    js, why = _ask([{"text": prompt}] + parts, requests_mod=requests_mod, timeout=60)
    items = (js or {}).get("photos") if isinstance(js, dict) else (js if isinstance(js, list) else None)
    if not isinstance(items, list):
        return [{"ok": False, "reason": f"denetim yapılamadı ({why or 'yanıt yok'})"} for _ in paths]
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            k = int(it.get("index"))
        except (TypeError, ValueError):
            continue
        if 0 <= k < len(idx_map):
            out[idx_map[k]] = {"ok": it.get("ok") is True, "reason": str(it.get("reason", ""))[:120]}
    return out


RELATED_RULES = (
    "PHOTO 0 is the main photo of the news and is already approved. For EACH other photo decide if a reader would "
    "find it relevant to THIS news. Judge by the sport, the kit/shirt colours, club crests, readable text and the "
    "setting; do not try to recognise people by their face. Mark ok=false if: it shows a different sport than the "
    "news (e.g. football players in a basketball news), players in the kit of a club that the news is not about, "
    "another event or topic, an advertisement, a logo/graphic/TV screenshot of another story, or if you are not sure."
)


def keep_related_photos(paths: list, article: dict, requests_mod=None) -> list:
    """Reels kurgusundaki ek fotoğrafları haberle karşılaştırır (tek Gemini isteği). İlk (ana) fotoğraf hep kalır;
    yalnız onaylanan ekler kullanılır. Denetim yapılamazsa ek fotoğraf kullanılmaz (tek fotoğraflı Reels)."""
    main, extras = list(paths[:1]), list(paths[1:])
    if not extras:
        return main
    parts, idx_map = [], []
    for i, p in enumerate(paths):
        part = _img_part(p)
        if part is None:
            if i == 0:
                return main
            continue
        parts += [{"text": f"PHOTO {i}:"}, part]
        if i:
            idx_map.append(i)
    prompt = (
        f"You are {AGENT['name']}, photo editor of a Turkish sports news page. {RELATED_RULES}\n"
        f"NEWS CATEGORY: {article.get('category', '')}\nNEWS TITLE: {article.get('title', '')}\n"
        f"NEWS SUMMARY: {str(article.get('summary', ''))[:500]}\n"
        f"Judge photos {idx_map}. Also set main_banner=true only if the publisher has burned a LARGE headline/caption "
        "text banner into PHOTO 0 (jersey sponsors, scoreboards, stadium boards and small watermarks do not count). "
        'Answer ONLY JSON: {"main_banner": true/false, "photos": [{"index": 1, "ok": true/false, "reason": "short Turkish reason"}]}'
    )
    js, why = _ask([{"text": prompt}] + parts, requests_mod=requests_mod, timeout=60)
    items = js.get("photos") if isinstance(js, dict) else (js if isinstance(js, list) else None)
    if not isinstance(items, list):
        print(f"{AGENT['name']}: ek fotoğraf denetimi yapılamadı ({why or 'yanıt yok'}); ek fotoğraf kullanılmıyor.")
        return main
    verdict = {}
    for it in items:
        if isinstance(it, dict):
            try:
                verdict[int(it.get("index"))] = (it.get("ok") is True, str(it.get("reason", ""))[:120])
            except (TypeError, ValueError):
                continue
    for i in idx_map:
        ok, reason = verdict.get(i, (False, "yanıtta yok"))
        print(f"{AGENT['name']}: ek fotoğraf {i} {'ONAY' if ok else 'RED'}" + (f" ({reason})" if reason else ""))
        if ok:
            main.append(paths[i])
    # Ana fotoğrafta yayıncının dev başlık bandı varsa ve kurguya yetecek başka onaylı fotoğraf kaldıysa çıkarılır
    if isinstance(js, dict) and js.get("main_banner") is True and len(main) >= 3:
        print(f"{AGENT['name']}: ana fotoğrafta yayıncının başlık bandı var, kurgudan çıkarıldı.")
        main = main[1:]
    return main


def note_stats(data: dict | None, approved: int, rejected: int) -> None:
    """posted.json > cizim_denetcisi[gün] = {onay, red} (7 gün)."""
    if data is None:
        return
    box = data.setdefault("cizim_denetcisi", {})
    day = time.strftime("%Y-%m-%d")
    for k in sorted(box)[:-7]:
        box.pop(k, None)
    cur = box.setdefault(day, {"onay": 0, "red": 0})
    cur["onay"] = int(cur.get("onay", 0)) + approved
    cur["red"] = int(cur.get("red", 0)) + rejected


def audit_drawings(paths: list, captions: list, scenes: list | None = None, data: dict | None = None,
                   requests_mod=None, log: list | None = None, sources: list | None = None) -> tuple[list, list]:
    """Yalnız denetçinin onayladığı çizimleri (ve caption'larını) döndürür. scenes[i]: beklenen sahne (İngilizce);
    sources[i]: çizimin yapıldığı gerçek fotoğraf (forma rengi/sahne karşılaştırması)."""
    keep_p, keep_c = [], []
    rej = 0
    for i, (p, c) in enumerate(zip(paths, captions)):
        exp = (scenes or [""] * len(paths))[i] if scenes and i < len(scenes) else ""
        src = sources[i] if sources and i < len(sources) else None
        res = review_drawing(p, exp, requests_mod=requests_mod, source_path=src)
        line = f"{AGENT['name']} ({AGENT['title']}): {Path(p).name} {'ONAY' if res['approve'] else 'RED'}"
        if not res["approve"]:
            line += f" ({'; '.join(res['issues'])[:160]})"
            rej += 1
        else:
            keep_p.append(p)
            keep_c.append(c)
        print(line)
        if log is not None:
            log.append({"file": Path(p).name, "approve": res["approve"], "issues": res["issues"],
                        "fallback": res.get("fallback", False)})
    note_stats(data, len(keep_p), rej)
    return keep_p, keep_c
