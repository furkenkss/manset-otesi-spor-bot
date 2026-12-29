"""ESPN ASCII verisini Türkçe karakterli hale getirir (takım ve oyuncu adları).

Ağ çağrısı yok. Takımlar: tam kelime sözlüğü. Oyuncular: yalnızca sözlükteki tam eşleşmeler ve güvenli
"-oglu" -> "-oğlu" kuralı; yabancı oyuncu adlarına dokunulmaz.
"""
from __future__ import annotations

import re

# ASCII yazım (küçük harf) -> doğru Türkçe yazım. Uzun anahtarlar önce uygulanır.
TEAM_FIXES = {
    "genclerbirligi": "Gençlerbirliği", "goztepe": "Göztepe", "caykur rizespor": "Çaykur Rizespor",
    "caykur rize": "Çaykur Rizespor", "fatih karagumruk": "Fatih Karagümrük", "karagumruk": "Karagümrük",
    "eyupspor": "Eyüpspor", "kasimpasa": "Kasımpaşa", "istanbul basaksehir": "Başakşehir",
    "basaksehir": "Başakşehir", "besiktas": "Beşiktaş", "fenerbahce": "Fenerbahçe",
    "corum fk": "Çorum FK", "corum": "Çorum", "igdir fk": "Iğdır FK", "igdir": "Iğdır",
    "bandirmaspor": "Bandırmaspor", "umraniyespor": "Ümraniyespor", "sariyer": "Sarıyer",
    "keciorengucu": "Keçiörengücü", "kecioerengucu": "Keçiörengücü", "ankara keciorengucu": "Ankara Keçiörengücü",
    "ankaragucu": "Ankaragücü", "mke ankaragucu": "MKE Ankaragücü", "turkiye": "Türkiye",
    "istanbulspor": "İstanbulspor", "sanliurfaspor": "Şanlıurfaspor", "altinordu": "Altınordu",
    "gumushanespor": "Gümüşhanespor", "kirklarelispor": "Kırklarelispor", "yeni malatyaspor": "Yeni Malatyaspor",
    "istanbul bb": "Başakşehir", "gaziantep fk": "Gaziantep FK", "adana demirspor": "Adana Demirspor",
    "tupras stadyumu": "Tüpraş Stadyumu", "sukru saracoglu": "Şükrü Saracoğlu",
    "erdogan stadium": "Erdoğan Stadyumu",
    # ESPN kısa/kesik biçimleri ("Genclerbirli" gibi sondan kırpılmış adlar) ve yaygın ASCII yazımlar
    "genclerbirli": "Gençlerbirliği", "genclerbirligi sk": "Gençlerbirliği", "gencler birligi": "Gençlerbirliği",
    "genclerbirlig": "Gençlerbirliği", "ankara genclerbirligi": "Gençlerbirliği",
    "kocaelispor": "Kocaelispor", "basaksehir fk": "Başakşehir", "istanbul basaksehir fk": "Başakşehir",
    "kayserispor": "Kayserispor", "konyaspor": "Konyaspor", "antalyaspor": "Antalyaspor",
    "alanyaspor": "Alanyaspor", "samsunspor": "Samsunspor", "rizespor": "Rizespor",
    "trabzonspor": "Trabzonspor", "galatasaray": "Galatasaray", "erzurumspor": "Erzurumspor",
    "erzurumspor fk": "Erzurumspor FK", "bodrum fk": "Bodrum FK", "sivasspor": "Sivasspor",
    "hatayspor": "Hatayspor", "pendikspor": "Pendikspor", "manisa fk": "Manisa FK",
    "sakaryaspor": "Sakaryaspor", "esenler erokspor": "Esenler Erokspor", "amedspor": "Amedspor",
    "boluspor": "Boluspor", "corum fk": "Çorum FK", "cokluspor": "Çokluspor",
    "umraniye": "Ümraniye", "kecioren": "Keçiören", "goztepe sk": "Göztepe", "kasimpasa sk": "Kasımpaşa",
    "fenerbahce sk": "Fenerbahçe", "besiktas jk": "Beşiktaş", "bandirma": "Bandırma",
    "sanliurfa": "Şanlıurfa", "yeni malatya": "Yeni Malatya", "gaziantep": "Gaziantep",
}
_TEAM_RE = re.compile(
    r"(?<![\wçğıöşüÇĞİÖŞÜ])(" + "|".join(re.escape(k) for k in sorted(TEAM_FIXES, key=len, reverse=True)) + r")(?![\wçğıöşüÇĞİÖŞÜ])",
    re.IGNORECASE,
)


# Yabancı kulüp/stat sözcükleri noktasız I ile yazılır (24.12.2026: "MANCHESTER UNİTED")
_FOREIGN_UPPER = {
    "united", "city", "inter", "milan", "liverpool", "madrid", "atletico", "athletic", "bilbao", "olympique", "sporting",
    "benfica", "fiorentina", "panathinaikos", "olympiacos", "zalgiris", "olimpia", "virtus", "saint", "germain",
}
_WORD_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüâîû]+")


def tr_upper(s: str) -> str:
    """Türkçe büyük harf: i -> İ, ı -> I (str.upper() 'istanbul' -> 'ISTANBUL' yapar). Yabancı kulüp adları hariç."""
    def up(m):
        w = m.group(0)
        return w.upper() if w.lower() in _FOREIGN_UPPER else w.replace("i", "İ").replace("ı", "I").upper()
    return _WORD_RE.sub(up, s or "").upper()


def tr_lower(s: str) -> str:
    """Türkçe küçük harf: I -> ı, İ -> i (str.lower() 'KUPASI' -> 'kupasi', 'İ' -> 'i̇' yapar)."""
    return (s or "").replace("I", "ı").replace("İ", "i").lower()


def pick_team_name(team: dict) -> str:
    """ESPN takım nesnesinden ad: tam displayName tercih edilir (shortDisplayName 'Genclerbirli' gibi
    kesik gelebiliyor); çok uzunsa kısa ad. Her durumda Türkçe karakterler düzeltilir."""
    team = team or {}
    full = (team.get("displayName") or "").strip()
    short = (team.get("shortDisplayName") or "").strip()
    name = full if (full and len(full) <= 24) else (short or full)
    return fix_team_name(name)


def fix_team_name(text: str) -> str:
    """Metindeki ASCII Türk takım adlarını düzeltir (idempotent; yabancı takımlara dokunmaz)."""
    if not text:
        return text or ""
    # Türkçe yazılmış ad (ör. "Sarıyer") IGNORECASE ile ASCII anahtara da uyar; o zaman olduğu gibi bırakılır
    return _TEAM_RE.sub(lambda m: TEAM_FIXES.get(m.group(1).lower(), m.group(1)), text)


# Sık geçen Türk oyuncu soyadı / adları (tam token eşleşmesi)
PLAYER_FIXES = {
    "ibrahimoglu": "İbrahimoğlu", "yilmaz": "Yılmaz", "calhanoglu": "Çalhanoğlu", "ozturk": "Öztürk",
    "akturkoglu": "Aktürkoğlu", "kokcu": "Kökçü", "guler": "Güler", "yildiz": "Yıldız", "unal": "Ünal",
    "cakir": "Çakır", "celik": "Çelik", "kilic": "Kılıç", "bardakci": "Bardakcı", "ozcan": "Özcan",
    "akaydin": "Akaydın", "elmali": "Elmalı", "kadioglu": "Kadıoğlu", "muldur": "Müldür",
    "yazici": "Yazıcı", "akgun": "Akgün", "ilkay": "İlkay", "irfan": "İrfan", "ismail": "İsmail",
    "ugurcan": "Uğurcan", "dogan": "Doğan", "gurler": "Gürler", 
    "sahin": "Şahin", "sengun": "Şengün", "bayindir": "Bayındır", "gunes": "Güneş", "gunok": "Günok",
    "baris": "Barış", "cagan": "Çağan", "cagri": "Çağrı", "caglar": "Çağlar", "yuksek": "Yüksek",
    "under": "Ünder", "kocku": "Koçku", "yokuslu": "Yokuşlu", "oguz": "Oğuz", "ozkacar": "Özkaçar",
    "ucan": "Uçan", "sasmaz": "Şaşmaz", "saracoglu": "Saracoğlu", "isik": "Işık", "gunduz": "Gündüz", "gundogan": "Gündoğan",
    "ozdemir": "Özdemir", "kalayci": "Kalaycı", "sarikaya": "Sarıkaya",
    "ibrahim": "İbrahim", "ilhan": "İlhan", "ilyas": "İlyas", "omer": "Ömer", 
    "bulent": "Bülent", "goksu": "Göksu",
    "sener": "Şener", "cagdas": "Çağdaş", "ugur": "Uğur",
    "kazimcan": "Kazımcan", "karatas": "Karataş", "tarik": "Tarık", "cetin": "Çetin", "yigit": "Yiğit",
    "bartug": "Bartuğ", "aydin": "Aydın", "ridvan": "Rıdvan", "umit": "Ümit", "akdag": "Akdağ", "topcu": "Topçu",
    "kilicsoy": "Kılıçsoy", "nayir": "Nayır", "eskihellac": "Eskihellaç", "simsir": "Şimşir", "habesoglu": "Habeşoğlu",
}
# "-oglu" soyadlarında gövde düzeltmesi (Kadioglu -> Kadıoğlu, Ibrahimoglu -> İbrahimoğlu)
_OGLU_STEMS = {
    "kadi": "Kadı", "ibrahim": "İbrahim", "ismail": "İsmail", "ilhan": "İlhan", "ilyas": "İlyas",
    "akturk": "Aktürk", "calhan": "Çalhan", "saracoglu": "Saracoğlu", "kerimoglu": "Kerimoğlu",
    "mustafa": "Mustafa", "sahin": "Şahin", "ozturk": "Öztürk", "ozkan": "Özkan", "cagri": "Çağrı",
    "yildiz": "Yıldız", "cetin": "Çetin", "gulsen": "Gülşen", "ugur": "Uğur", "ismet": "İsmet",
}
_OGLU_RE = re.compile(r"^([A-Za-z]{2,})o[gG][lL][uU]$")


def _fix_token(tok: str) -> str:
    core = tok.rstrip(".,;:'\"")
    tail = tok[len(core):]
    if not core or not core.isalpha():
        return tok
    # ESPN bazen yarım Türkçe yazar ("Çakir", "Gündogan"): sözlüğe harfler sadeleştirilerek bakılır
    low = core.translate(_FOLD).lower()
    if not core.isascii() and low not in PLAYER_FIXES:
        return tok
    if low in PLAYER_FIXES:
        fixed = PLAYER_FIXES[low]
        if core.isupper() and len(core) > 1:
            fixed = fixed.upper()  # tamamı büyük yazılmışsa (ÖZTÜRK) büyük kalsın
        return fixed + tail
    m = _OGLU_RE.match(core)
    if m:
        stem = m.group(1)
        if stem.lower() in _OGLU_STEMS:
            out = _OGLU_STEMS[stem.lower()] + "oğlu"
        else:
            out = stem[:1].upper() + stem[1:] + "oğlu"
        if core.isupper():
            out = out.upper()
        return out + tail
    return tok


def fix_player_name(name: str) -> str:
    """Oyuncu adı: yalnızca sözlük + '-oglu' kuralı. Yabancı adlar aynen kalır."""
    if not name:
        return name or ""
    return " ".join(_fix_token(t) for t in name.split(" "))


def fix_all(text: str) -> str:
    return fix_team_name(text)


_FOLD = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                       "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u"})


def norm_key(key: str) -> str:
    """Yayın anahtarını yazım farkından bağımsız karşılaştırır: her '|' parçasında takım adı düzeltilir,
    Türkçe harfler ASCII'ye indirilir, küçük harfe çevrilir, harf/rakam dışı atılır."""
    parts = []
    for part in str(key or "").split("|"):
        part = fix_team_name(part).translate(_FOLD).replace("i̇", "i").lower()
        parts.append(re.sub(r"[^a-z0-9]", "", part))
    return "|".join(parts)
