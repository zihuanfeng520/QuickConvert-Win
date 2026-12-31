"""Central converter router."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import AppSettings
from .base import ConversionError, ProgressCallback
from .image_conv import convert_image
from .media_conv import convert_media
from .office_conv import convert_excel, convert_ppt, convert_word
from .pdf_conv import convert_pdf


def convert_file(
    src_path: str | Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    src = Path(src_path)
    if not src.is_file():
        raise ConversionError(f"找不到來源檔案：{src}")

    if target_id.startswith("img_"):
        return convert_image(src, target_id, settings, on_progress)
    if target_id.startswith(("aud_", "vid_")):
        return convert_media(src, target_id, settings, on_progress)
    if target_id.startswith("pdf_"):
        return convert_pdf(src, target_id, settings, on_progress)
    if target_id.startswith("doc_"):
        return convert_word(src, target_id, settings, on_progress)
    if target_id.startswith("xls_"):
        return convert_excel(src, target_id, settings, on_progress)
    if target_id.startswith("ppt_"):
        return convert_ppt(src, target_id, settings, on_progress)

    raise ConversionError(f"未知的轉換目標：{target_id}")
