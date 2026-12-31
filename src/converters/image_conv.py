"""Image format conversions powered by Pillow + pillow-heif."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:
    pass

from ..config import AppSettings
from .base import ConversionError, ProgressCallback, make_unique_output_path


def _flatten_to_rgb(img: Image.Image, bg=(255, 255, 255)) -> Image.Image:
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, bg)
        canvas.paste(rgba, mask=rgba.split()[3])
        return canvas
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def convert_image(
    src: Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    if on_progress:
        on_progress(15, f"讀取圖片 {src.name}")

    try:
        with Image.open(src) as raw:
            img = ImageOps.exif_transpose(raw)
            img.load()
    except Exception as exc:
        raise ConversionError(f"無法讀取圖片：{exc}") from exc

    if on_progress:
        on_progress(55, "轉換影像格式中...")

    if target_id == "img_png":
        out = make_unique_output_path(src, ".png")
        img.save(out, format="PNG", optimize=True)
    elif target_id == "img_jpg":
        out = make_unique_output_path(src, ".jpg")
        rgb = _flatten_to_rgb(img)
        rgb.save(out, format="JPEG", quality=settings.jpg_quality, optimize=True, subsampling=0)
    elif target_id == "img_webp":
        out = make_unique_output_path(src, ".webp")
        save_img = img if img.mode in ("RGB", "RGBA") else img.convert("RGBA")
        save_img.save(out, format="WEBP", quality=settings.webp_quality, method=5)
    elif target_id == "img_bmp":
        out = make_unique_output_path(src, ".bmp")
        _flatten_to_rgb(img).save(out, format="BMP")
    elif target_id == "img_ico":
        out = make_unique_output_path(src, ".ico")
        rgba = img.convert("RGBA")
        # Pad non-square images to centered square so Windows icons don't stretch
        w, h = rgba.size
        side = max(w, h)
        if w != h:
            square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            square.paste(rgba, ((side - w) // 2, (side - h) // 2))
            rgba = square
        max_side = min(side, 256)
        ico_sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= max_side]
        if not ico_sizes:
            ico_sizes = [(32, 32)]
        rgba.save(out, format="ICO", sizes=ico_sizes)
    elif target_id == "img_pdf":
        out = make_unique_output_path(src, ".pdf")
        rgb = _flatten_to_rgb(img)
        rgb.save(out, format="PDF", resolution=150.0)
    else:
        raise ConversionError(f"不支援的圖片目標格式：{target_id}")

    if on_progress:
        on_progress(100, "圖片轉換完成")
    return out
