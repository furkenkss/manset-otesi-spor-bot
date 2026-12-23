"""HD Görsel Doğrulama, Otomatik Kalite Artırma ve Dergi Tarzı Reels/Story Arka Plan Modülü."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat


def measure_image_sharpness(img_path: Path) -> float:
    """Görselin kenar netliğini ölçer; bulanık veya düşük detaylı görselleri ayırır."""
    try:
        with Image.open(img_path) as im:
            gray = im.convert("L").resize((640, 360), Image.Resampling.BILINEAR)
            edges = gray.filter(ImageFilter.FIND_EDGES)
            return float(ImageStat.Stat(edges).stddev[0])
    except Exception:
        return 0.0


def enhance_image_to_hd(img_path: Path, min_w: int = 1280, min_h: int = 720) -> tuple[bool, str]:
    """Görsel 1280x720 HD altındaysa Lanczos büyütme + UnsharpMask + kontrast/renk iyileştirme uygular.
    Çok düşük çözünürlüklü (< 800x450) veya aşırı bulanık görselleri reddeder."""
    try:
        if not img_path or not img_path.exists():
            return False, "Görsel dosyası yok"
        with Image.open(img_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
            w, h = im.size
            if w < 800 or h < 450:
                return False, f"Çözünürlük çok düşük ({w}x{h} < 800x450)"
            ratio = w / max(h, 1)
            if ratio < 0.50 or ratio > 2.60:
                return False, f"Oran uygunsuz ({ratio:.2f})"
            lum_std = ImageStat.Stat(im.convert("L")).stddev[0]
            if lum_std < 16.0:
                return False, f"Düz/boş görsel (std={lum_std:.1f})"

            upgraded = False
            if w < min_w or h < min_h:
                scale = max(min_w / max(w, 1), min_h / max(h, 1))
                nw, nh = int(round(w * scale)), int(round(h * scale))
                im = im.resize((nw, nh), Image.Resampling.LANCZOS)
                upgraded = True
            else:
                nw, nh = w, h

            im = im.filter(ImageFilter.UnsharpMask(radius=1.35, percent=128 if upgraded else 90, threshold=3))
            im = ImageEnhance.Contrast(im).enhance(1.06)
            im = ImageEnhance.Color(im).enhance(1.05)
            im.save(img_path, format="JPEG", quality=95)

        sharp = measure_image_sharpness(img_path)
        if sharp < 8.5:
            return False, f"Aşırı bulanık görsel (netlik={sharp:.1f})"
        status = (
            f"HD İYİLEŞTİRİLDİ ({w}x{h}→{nw}x{nh}, netlik={sharp:.1f})"
            if upgraded
            else f"HD ONAY ({nw}x{nh}, netlik={sharp:.1f})"
        )
        return True, status
    except Exception as exc:
        return False, f"Görsel işleme hatası: {exc}"


def compose_framed_reel_bg(src_img_path: Path, out_bg_path: Path, accent: tuple = (214, 31, 38)) -> bool:
    """Modern dergi tarzı tam genişlikli Reels/Story arka planı:
    üstte yüz-duyarlı (üst odaklı) keskin HD fotoğraf, altta pürüzsüz geçişle koyu editoryal panel."""
    try:
        W, H = 1080, 1920
        hero_h = 980
        enhance_image_to_hd(src_img_path, min_w=1280, min_h=720)
        base = Image.new("RGBA", (W, H), (7, 11, 20, 255))

        with Image.open(src_img_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
        hero = ImageOps.fit(im, (W, hero_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.25))
        hero = ImageEnhance.Sharpness(hero).enhance(1.15)
        hero = ImageEnhance.Contrast(hero).enhance(1.06)
        base.paste(hero.convert("RGBA"), (0, 0))

        scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for y in range(0, 290):
            a = int(175 * (1 - y / 290) ** 1.1)
            sd.line([(0, y), (W, y)], fill=(7, 11, 20, a))
        fade_start = 600
        for y in range(fade_start, hero_h + 2):
            t = (y - fade_start) / max((hero_h - fade_start), 1)
            a = int(255 * (t ** 1.55))
            sd.line([(0, y), (W, y)], fill=(7, 11, 20, min(255, a)))
        base = Image.alpha_composite(base, scrim)

        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([(W - 480, H - 460), (W + 240, H + 260)], fill=(*accent, 38))
        gd.ellipse([(-260, 900), (360, 1480)], fill=(30, 58, 138, 28))
        glow = glow.filter(ImageFilter.GaussianBlur(105))
        base = Image.alpha_composite(base, glow)

        ImageDraw.Draw(base).rectangle([(0, 0), (W, 9)], fill=(*accent, 255))
        base.convert("RGB").save(out_bg_path, format="JPEG", quality=95)
        return True
    except Exception as exc:
        print(f"compose_framed_reel_bg uyarısı: {exc}")
        return False



# Renk gürültüsü (mavi/yeşil/mor "dijital kar") eşikleri. Ölçümler yalnızca Pillow ile yapılır (Actions'ta numpy yok).
# Gerçek bozuk Reels kareleri: doymuş-parlak piksel oranı 0.27-0.43; sağlam kareler 0.04-0.16.
NOISE_SATURATED_LIMIT = 0.25
NOISE_COLORJUMP_LIMIT = 70.0
NOISE_STRONG_EDGE_LIMIT = 0.14
NOISE_SATURATED_COLORJUMP = 45.0
NOISE_SATURATED_EDGE = 0.08


def image_noise_metrics(im) -> dict:
    """Yalnızca Pillow: 480px genişlikte renk sıçraması, güçlü kenar oranı ve doymuş-parlak piksel oranı."""
    from PIL import Image, ImageChops, ImageStat
    rgb = im.convert("RGB")
    w = 480
    h = max(2, int(rgb.height * w / max(rgb.width, 1)))
    a = rgb.resize((w, h), Image.Resampling.BOX)
    dx = ImageChops.difference(a.crop((0, 0, w - 1, h)), a.crop((1, 0, w, h)))
    colorjump = sum(ImageStat.Stat(dx).mean)
    strong = ImageStat.Stat(dx.convert("L").point(lambda v: 255 if v > 60 else 0)).mean[0] / 255.0
    hsv = a.convert("HSV")
    sat = hsv.getchannel("S").point(lambda v: 255 if v > 200 else 0)
    val = hsv.getchannel("V").point(lambda v: 255 if v > 150 else 0)
    saturated = ImageStat.Stat(ImageChops.multiply(sat, val)).mean[0] / 255.0
    return {"renk_sicrama": float(colorjump), "guclu_kenar": float(strong), "doymus": float(saturated)}


def image_has_color_noise(im) -> tuple[bool, str]:
    """Dijital kar/blok gürültüsü varsa (True, neden)."""
    try:
        m = image_noise_metrics(im)
    except Exception as exc:
        print(f"Gürültü ölçümü yapılamadı: {exc}")
        return False, f"olcum_hatasi:{str(exc)[:40]}"
    # Yalnız doygunluk yetmez: kırmızı bayraklı toplantı, sarı yelek gibi gerçek fotoğraflar da doygundur
    # (23.12.2026: Sabah'ın toplantı fotoğrafı "gürültü" sayıldı, karta boş harita çıktı). Dijital karda keskin sıçrama da olur.
    if m["doymus"] > NOISE_SATURATED_LIMIT and (m["renk_sicrama"] > NOISE_SATURATED_COLORJUMP or m["guclu_kenar"] > NOISE_SATURATED_EDGE):
        return True, f"renk_gurultusu(doymus={m['doymus']:.2f})"
    if m["renk_sicrama"] > NOISE_COLORJUMP_LIMIT and m["guclu_kenar"] > NOISE_STRONG_EDGE_LIMIT:
        return True, f"renk_gurultusu(sicrama={m['renk_sicrama']:.0f},kenar={m['guclu_kenar']:.2f})"
    return False, "OK"


def crosscheck_decoders(img_path: Path | str, label: str = "") -> bool:
    """Kaynak görseli Pillow ve ffmpeg ile ayrı çözer, tanı bilgisini loga yazar. İki çözüm çok farklıysa
    (çözücü hatası) görseli ffmpeg'in temiz çıktısıyla JPEG olarak değiştirir ve True döner."""
    import subprocess
    from PIL import Image, ImageChops, ImageStat
    p = Path(img_path)
    try:
        raw = p.read_bytes()
        with Image.open(p) as im0:
            info = f"fmt={im0.format} boyut={im0.size} mod={im0.mode} progressive={im0.info.get('progressive')} bayt={len(raw)} bas={raw[:4].hex()}"
            try:
                from PIL import JpegImagePlugin
                info += f" ornekleme={JpegImagePlugin.get_sampling(im0)}"
            except Exception:
                pass
            pil_rgb = im0.convert("RGB")
        alt = p.with_name(p.stem + "_ff.png")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(p), "-frames:v", "1", str(alt)], check=True, timeout=60)
        with Image.open(alt) as a0:
            ff_rgb = a0.convert("RGB")
        sz = (96, 54)
        d = ImageChops.difference(pil_rgb.resize(sz, Image.Resampling.BOX), ff_rgb.resize(sz, Image.Resampling.BOX))
        diff = sum(ImageStat.Stat(d).mean) / 3
        print(f"Kaynak görsel çözümü [{label[:40]}]: {info} pillow_ffmpeg_fark={diff:.1f}")
        if diff > 25.0:
            print("::warning::Pillow ve ffmpeg çözümleri farklı; ffmpeg çıktısı kullanılıyor.")
            ff_rgb.save(p, format="JPEG", quality=92)
            alt.unlink(missing_ok=True)
            return True
        alt.unlink(missing_ok=True)
    except Exception as exc:
        print(f"Çözücü çapraz kontrolü yapılamadı: {str(exc)[:120]}")
    return False


# --- BOZUK WEBP / JPEG & NEON MAGENTA GLITCH KALKANI ---
def detect_image_corruption_or_glitch(img_path: Path | str, magenta_limit: float = 0.06) -> tuple[bool, str]:
    """
    Yarım inmiş WebP/JPEG, mor/pembe (magenta) glitch veya kırmızı/sarı/siyah bloklu
    yatay yırtılmayı (macroblock tearing) tespit eder.
    """
    from PIL import ImageFile, Image
    old_flag = ImageFile.LOAD_TRUNCATED_IMAGES
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        p = Path(img_path)
        if not p.exists() or p.stat().st_size < 4000:
            return True, "dosya_cok_kucuk_veya_yok"
        with Image.open(p) as v:
            v.verify()
        with Image.open(p) as im:
            im.load()
            rgb = im.convert("RGB")
            small = rgb.resize((120, 120), Image.Resampling.NEAREST)
            pixels = list(small.getdata())
            total = len(pixels) or 1
            # 1) Neon magenta / purple corruption
            magenta_cnt = sum(1 for (r, g, b) in pixels if r > 175 and b > 175 and g < 100)
            if magenta_cnt / total > magenta_limit:
                return True, f"magenta_glitch={magenta_cnt/total:.2%}"
            # 2) Extreme horizontal tearing (row-to-row harsh chroma jumps across many bands)
            harsh_rows = 0
            for y in range(1, 120):
                row_diff = 0
                for x in range(0, 120, 4):
                    r1, g1, b1 = pixels[(y - 1) * 120 + x]
                    r2, g2, b2 = pixels[y * 120 + x]
                    if abs(r1 - r2) + abs(g1 - g2) + abs(b1 - b2) > 220:
                        row_diff += 1
                if row_diff >= 14:
                    harsh_rows += 1
            if harsh_rows >= 10:
                return True, f"macroblock_tearing_rows={harsh_rows}"
            # 3) Yüksek frekanslı renk gürültüsü (dijital kar)
            _noisy, _why = image_has_color_noise(rgb)
            if _noisy:
                return True, _why
            return False, "OK"
    except Exception as e:
        return True, f"bozuk_dosya: {str(e)[:80]}"
    finally:
        ImageFile.LOAD_TRUNCATED_IMAGES = old_flag
