"""PDF conversions: PDF -> Word (.docx), PNG/JPG per page, and TXT (zero Office required)."""
from __future__ import annotations

import gc
import logging
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF

from ..config import AppSettings
from .base import (
    ConversionError,
    ProgressCallback,
    is_com_progid_installed,
    make_unique_output_dir,
    make_unique_output_path,
)


def _pdf_to_docx_via_pdf2docx(src: Path, out: Path, on_progress: Optional[ProgressCallback]) -> None:
    logging.getLogger("pdf2docx").setLevel(logging.ERROR)
    from pdf2docx import Converter

    if on_progress:
        on_progress(20, "解析 PDF 版面與文字...")
    cv = Converter(str(src))
    try:
        cv.convert(str(out), start=0, end=None)
    finally:
        cv.close()


def _pdf_to_docx_via_word_com(src: Path, out: Path) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = None
    doc = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(
            str(src.resolve()),
            ConfirmConversions=False,
            ReadOnly=True,
            AddToRecentFiles=False,
        )
        # 16 = wdFormatDocumentDefault (.docx)
        doc.SaveAs2(str(out.resolve()), FileFormat=16)
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass
        doc = None
        word = None
        gc.collect()
        pythoncom.CoUninitialize()


def convert_pdf(
    src: Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    if target_id == "pdf_docx":
        out = make_unique_output_path(src, ".docx")
        try:
            _pdf_to_docx_via_pdf2docx(src, out, on_progress)
            if out.exists() and out.stat().st_size > 0:
                if on_progress:
                    on_progress(100, "已轉換為 Word (.docx)")
                return out
        except Exception as first_err:
            # Fallback to local MS Word COM if installed
            if is_com_progid_installed("Word.Application"):
                if on_progress:
                    on_progress(50, "改用本機 Microsoft Word 轉換...")
                try:
                    _pdf_to_docx_via_word_com(src, out)
                    if on_progress:
                        on_progress(100, "已轉換為 Word (.docx)")
                    return out
                except Exception as second_err:
                    raise ConversionError(f"PDF 轉 Word 失敗：{second_err}") from second_err
            raise ConversionError(f"PDF 轉 Word 失敗：{first_err}") from first_err
        raise ConversionError("PDF 轉 Word 未能產出檔案。")

    if target_id in ("pdf_png", "pdf_jpg"):
        ext = ".png" if target_id == "pdf_png" else ".jpg"
        doc = fitz.open(str(src))
        try:
            total = len(doc)
            if total == 0:
                raise ConversionError("PDF 檔案沒有頁面。")
            zoom = settings.pdf_dpi / 72.0
            mat = fitz.Matrix(zoom, zoom)

            if total == 1:
                if on_progress:
                    on_progress(40, "渲染第 1 / 1 頁...")
                pix = doc[0].get_pixmap(matrix=mat, alpha=False)
                out = make_unique_output_path(src, ext)
                if ext == ".png":
                    pix.save(str(out))
                else:
                    pix.pil_save(str(out), format="JPEG", quality=settings.jpg_quality)
                if on_progress:
                    on_progress(100, "PDF 轉圖完成")
                return out

            out_dir = make_unique_output_dir(src, suffix="_pages")
            for idx, page in enumerate(doc):
                if on_progress:
                    pct = int(((idx + 1) / total) * 95)
                    on_progress(pct, f"渲染第 {idx + 1} / {total} 頁...")
                pix = page.get_pixmap(matrix=mat, alpha=False)
                page_file = out_dir / f"page_{idx + 1:03d}{ext}"
                if ext == ".png":
                    pix.save(str(page_file))
                else:
                    pix.pil_save(str(page_file), format="JPEG", quality=settings.jpg_quality)
            if on_progress:
                on_progress(100, f"已輸出 {total} 頁圖片")
            return out_dir
        finally:
            doc.close()

    if target_id == "pdf_txt":
        out = make_unique_output_path(src, ".txt")
        doc = fitz.open(str(src))
        try:
            total = max(1, len(doc))
            parts: list[str] = []
            for idx, page in enumerate(doc):
                if on_progress:
                    on_progress(int(((idx + 1) / total) * 95), f"擷取文字第 {idx + 1} / {total} 頁...")
                parts.append(page.get_text("text"))
            out.write_text("\n\n".join(parts), encoding="utf-8-sig")
        finally:
            doc.close()
        if on_progress:
            on_progress(100, "文字擷取完成")
        return out

    raise ConversionError(f"不支援的 PDF 目標格式：{target_id}")
