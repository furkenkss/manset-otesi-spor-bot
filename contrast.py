"""Kontrast yardımcıları: vurgu/kulüp/lig renkli kutuların üstündeki yazı ve koyu zemin üstündeki vurgu renkli yazı.
Her iki botta birebir aynı tutulur."""


def rel_lum(c) -> float:
    """WCAG bağıl parlaklık (0-1)."""
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b) -> float:
    """İki renk arasındaki WCAG kontrast oranı (1-21)."""
    la, lb = rel_lum(a), rel_lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def text_on(bg_rgb, dark=(7, 11, 22), light=(255, 255, 255), prefer_light_ratio: float = 3.0) -> tuple:
    """Dolgu rengi üstüne yazı rengi (kulüp/lig rengi açık gri/beyaz da olabilir).
    Beyaz yeterli okunuyorsa (kontrast >= 3:1, büyük/kalın yazı için WCAG AA) beyaz kalır, böylece kırmızı/mavi
    rozetler alışılmış görünümünü korur; değilse koyu ile beyazdan kontrastı yüksek olan seçilir."""
    cl, cd = contrast(bg_rgb, light), contrast(bg_rgb, dark)
    if cl >= prefer_light_ratio:
        return light
    return dark if cd >= cl else light


def readable_on_dark(color, bg=(7, 11, 22), min_ratio: float = 3.0) -> tuple:
    """Koyu zemin üstündeki vurgu renkli yazı: kontrast min_ratio altındaysa rengi beyaza doğru açar.
    Yeterince açık renkler değişmez."""
    c = tuple(int(v) for v in color[:3])
    for i in range(21):
        t = i / 20.0
        cc = tuple(int(round(c[k] * (1 - t) + 255 * t)) for k in range(3))
        if contrast(cc, bg) >= min_ratio:
            return cc
    return (255, 255, 255)
