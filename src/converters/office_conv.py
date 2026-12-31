"""3-tier Office document converter:
Tier 1: Microsoft Office / WPS Office COM (100% native fidelity when installed)
Tier 2: LibreOffice headless (installed or app-managed portable)
Tier 3: Pure built-in Python parsers + Windows Edge headless PDF (works on bare PCs!)
"""
from __future__ import annotations

import base64
import csv
import gc
import html
import re
import tempfile
from pathlib import Path
from typing import Optional

import fitz

from ..config import AppSettings
from .base import (
    ConversionError,
    ProgressCallback,
    find_edge,
    find_libreoffice,
    is_com_progid_installed,
    make_unique_output_dir,
    make_unique_output_path,
    run_hidden,
)

_BASE_HTML_CSS = """
@page { size: A4; margin: 18mm; }
body {
  font-family: "Microsoft JhengHei", "PingFang TC", "Segoe UI", sans-serif;
  font-size: 11pt;
  line-height: 1.65;
  color: #1f2937;
}
h1, h2, h3, h4 { color: #111827; margin-top: 1.1em; margin-bottom: 0.45em; }
p { margin: 0.35em 0; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 9.5pt; }
th, td { border: 1px solid #cbd5e1; padding: 5px 8px; text-align: left; vertical-align: top; }
th { background: #f1f5f9; font-weight: 600; }
img { max-width: 100%; height: auto; margin: 8px 0; }
.sheet-title { page-break-before: always; border-bottom: 2px solid #2563eb; padding-bottom: 4px; }
.sheet-title:first-child { page-break-before: auto; }
.slide {
  page-break-after: always;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 24px 28px;
  min-height: 460px;
  background: #ffffff;
  margin-bottom: 16px;
}
.slide:last-child { page-break-after: auto; }
"""


# ---------------------------------------------------------------------------
# Tier 1: Microsoft Office / WPS Office COM
# ---------------------------------------------------------------------------
def _word_com_convert(src: Path, out: Path, file_format: int) -> bool:
    prog_ids = ["Word.Application", "KWPS.Application"]
    prog_id = next((p for p in prog_ids if is_com_progid_installed(p)), None)
    if not prog_id:
        return False

    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = None
    doc = None
    try:
        app = win32com.client.DispatchEx(prog_id)
        app.Visible = False
        try:
            app.DisplayAlerts = 0
        except Exception:
            pass
        doc = app.Documents.Open(
            str(src.resolve()),
            ConfirmConversions=False,
            ReadOnly=True,
            AddToRecentFiles=False,
        )
        doc.SaveAs2(str(out.resolve()), FileFormat=file_format)
        return out.exists()
    except Exception:
        return False
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
        doc = None
        app = None
        gc.collect()
        pythoncom.CoUninitialize()


def _excel_com_to_pdf(src: Path, out: Path) -> bool:
    prog_ids = ["Excel.Application", "KET.Application"]
    prog_id = next((p for p in prog_ids if is_com_progid_installed(p)), None)
    if not prog_id:
        return False

    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = None
    wb = None
    try:
        app = win32com.client.DispatchEx(prog_id)
        app.Visible = False
        try:
            app.DisplayAlerts = False
        except Exception:
            pass
        wb = app.Workbooks.Open(str(src.resolve()), ReadOnly=True)
        # 0 = xlTypePDF
        wb.ExportAsFixedFormat(0, str(out.resolve()))
        return out.exists()
    except Exception:
        return False
    finally:
        try:
            if wb is not None:
                wb.Close(False)
        except Exception:
            pass
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
        wb = None
        app = None
        gc.collect()
        pythoncom.CoUninitialize()


def _excel_com_save_as(src: Path, out: Path, file_format: int) -> bool:
    prog_ids = ["Excel.Application", "KET.Application"]
    prog_id = next((p for p in prog_ids if is_com_progid_installed(p)), None)
    if not prog_id:
        return False

    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = None
    wb = None
    try:
        app = win32com.client.DispatchEx(prog_id)
        app.Visible = False
        try:
            app.DisplayAlerts = False
        except Exception:
            pass
        wb = app.Workbooks.Open(str(src.resolve()), ReadOnly=True)
        wb.SaveAs(str(out.resolve()), FileFormat=file_format)
        return out.exists()
    except Exception:
        return False
    finally:
        try:
            if wb is not None:
                wb.Close(False)
        except Exception:
            pass
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
        wb = None
        app = None
        gc.collect()
        pythoncom.CoUninitialize()


def _ppt_com_convert(src: Path, out: Path, save_format: int) -> bool:
    prog_ids = ["PowerPoint.Application", "KWPP.Application"]
    prog_id = next((p for p in prog_ids if is_com_progid_installed(p)), None)
    if not prog_id:
        return False

    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = None
    pres = None
    try:
        app = win32com.client.DispatchEx(prog_id)
        # WithWindow=False keeps PowerPoint hidden
        pres = app.Presentations.Open(str(src.resolve()), ReadOnly=True, Untitled=False, WithWindow=False)
        pres.SaveAs(str(out.resolve()), save_format)
        return out.exists()
    except Exception:
        return False
    finally:
        try:
            if pres is not None:
                pres.Close()
        except Exception:
            pass
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
        pres = None
        app = None
        gc.collect()
        pythoncom.CoUninitialize()


# ---------------------------------------------------------------------------
# Tier 2: LibreOffice headless
# ---------------------------------------------------------------------------
def _libreoffice_convert(src: Path, out: Path, target_ext: str, settings: AppSettings) -> bool:
    soffice = find_libreoffice(settings.libreoffice_path)
    if not soffice:
        return False

    with tempfile.TemporaryDirectory(prefix="qc_lo_") as tmp:
        tmp_path = Path(tmp)
        profile_uri = (tmp_path / "profile").as_uri()
        res = run_hidden(
            [
                str(soffice),
                f"-env:UserInstallation={profile_uri}",
                "--headless",
                "--norestore",
                "--convert-to",
                target_ext.lstrip("."),
                "--outdir",
                str(tmp_path),
                str(src.resolve()),
            ],
            timeout=180,
        )
        produced = tmp_path / f"{src.stem}.{target_ext.lstrip('.')}"
        if res.returncode == 0 and produced.exists():
            out.write_bytes(produced.read_bytes())
            return True
    return False


# ---------------------------------------------------------------------------
# Tier 3: Built-in zero-dependency parsers + Windows Edge headless PDF
# ---------------------------------------------------------------------------
def _html_to_pdf_via_edge(html_content: str, out_pdf: Path, landscape: bool = False) -> None:
    edge = find_edge()
    if not edge:
        raise ConversionError(
            "此電腦未安裝 Office、LibreOffice 或 Microsoft Edge，無法渲染 PDF。請在 QuickConvert 設定中安裝離線引擎。"
        )
    page_rule = "@page { size: A4 landscape; margin: 14mm; }" if landscape else ""
    full_html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<style>{_BASE_HTML_CSS}\n{page_rule}</style></head><body>{html_content}</body></html>"
    )
    with tempfile.TemporaryDirectory(prefix="qc_edge_") as tmp:
        tmp_dir = Path(tmp)
        html_file = tmp_dir / "doc.html"
        html_file.write_text(full_html, encoding="utf-8")
        profile_dir = tmp_dir / "profile"
        cmd = [
            str(edge),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf.resolve()}",
            html_file.as_uri(),
        ]
        res = run_hidden(cmd, timeout=90)
        if not out_pdf.exists() or out_pdf.stat().st_size == 0:
            # Retry legacy --headless flag for older Win10 Edge builds
            cmd[1] = "--headless"
            res = run_hidden(cmd, timeout=90)
        if not out_pdf.exists() or out_pdf.stat().st_size == 0:
            raise ConversionError(f"內建 Edge PDF 渲染失敗：{res.stderr.strip()[:200]}")


def _docx_to_html_body(src: Path) -> str:
    from docx import Document

    doc = Document(str(src))
    parts: list[str] = []

    # Map embedded image rIds to data URIs
    rels_data: dict[str, str] = {}
    for rel_id, rel in doc.part.rels.items():
        if "image" in rel.reltype:
            try:
                blob = rel.target_part.blob
                ctype = rel.target_part.content_type
                b64 = base64.b64encode(blob).decode("ascii")
                rels_data[rel_id] = f"data:{ctype};base64,{b64}"
            except Exception:
                pass

    # Iterate document body children in original reading order (paragraphs + tables)
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            style_name = (para.style.name or "").lower() if para.style else ""
            txt = html.escape(para.text)
            if "heading 1" in style_name or "標題 1" in style_name:
                parts.append(f"<h1>{txt}</h1>")
            elif "heading 2" in style_name or "標題 2" in style_name:
                parts.append(f"<h2>{txt}</h2>")
            elif "heading 3" in style_name or "標題 3" in style_name:
                parts.append(f"<h3>{txt}</h3>")
            elif txt.strip():
                parts.append(f"<p>{txt}</p>")

            # Check inline images inside this paragraph
            for blip in child.xpath(".//*[local-name()='blip']"):
                for attr_k, attr_v in blip.attrib.items():
                    if attr_k.endswith("embed") and attr_v in rels_data:
                        parts.append(f"<p><img src='{rels_data[attr_v]}'/></p>")

        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc)
            rows_html = ["<table>"]
            for r_idx, row in enumerate(tbl.rows):
                tag = "th" if r_idx == 0 else "td"
                cells = "".join(f"<{tag}>{html.escape(c.text.strip())}</{tag}>" for c in row.cells)
                rows_html.append(f"<tr>{cells}</tr>")
            rows_html.append("</table>")
            parts.append("".join(rows_html))

    return "\n".join(parts)


def _rtf_to_plain_text(src: Path) -> str:
    raw = src.read_bytes().decode("latin-1", errors="ignore")
    # Basic RTF stripping for fallback when no Office/LibreOffice is present
    text = re.sub(r"\\par[d]?", "\n", raw)
    text = re.sub(r"\\'[0-9a-fA-F]{2}", "", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
    text = text.replace("{", "").replace("}", "")
    return text.strip()


def _xlsx_to_html_body(src: Path) -> str:
    import openpyxl

    wb = openpyxl.load_workbook(str(src), data_only=True)
    parts: list[str] = []
    for ws in wb.worksheets:
        parts.append(f"<h2 class='sheet-title'>{html.escape(ws.title)}</h2>")
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        parts.append("<table>")
        for r_idx, row in enumerate(rows):
            if all(v is None for v in row):
                continue
            tag = "th" if r_idx == 0 else "td"
            cells = "".join(
                f"<{tag}>{html.escape('' if v is None else str(v))}</{tag}>"
                for v in row
            )
            parts.append(f"<tr>{cells}</tr>")
        parts.append("</table>")
    wb.close()
    return "\n".join(parts)


def _csv_to_html_body(src: Path) -> str:
    rows = _read_csv_rows(src)
    parts = ["<table>"]
    for r_idx, row in enumerate(rows):
        tag = "th" if r_idx == 0 else "td"
        cells = "".join(f"<{tag}>{html.escape(str(c))}</{tag}>" for c in row)
        parts.append(f"<tr>{cells}</tr>")
    parts.append("</table>")
    return "\n".join(parts)


def _pptx_to_html_body(src: Path) -> str:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    prs = Presentation(str(src))
    parts: list[str] = []
    for s_idx, slide in enumerate(prs.slides, start=1):
        slide_parts = [f"<div class='slide'><div style='color:#64748b;font-size:9pt;margin-bottom:8px'>投影片 {s_idx}</div>"]
        for shape in slide.shapes:
            if shape.has_text_frame:
                for p_idx, p in enumerate(shape.text_frame.paragraphs):
                    txt = html.escape(p.text.strip())
                    if not txt:
                        continue
                    if p_idx == 0 and shape == slide.shapes.title:
                        slide_parts.append(f"<h1>{txt}</h1>")
                    else:
                        slide_parts.append(f"<p>{txt}</p>")
            if shape.has_table:
                tbl = shape.table
                slide_parts.append("<table>")
                for r_idx, row in enumerate(tbl.rows):
                    tag = "th" if r_idx == 0 else "td"
                    cells = "".join(f"<{tag}>{html.escape(c.text.strip())}</{tag}>" for c in row.cells)
                    slide_parts.append(f"<tr>{cells}</tr>")
                slide_parts.append("</table>")
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    blob = shape.image.blob
                    ctype = shape.image.content_type
                    b64 = base64.b64encode(blob).decode("ascii")
                    slide_parts.append(f"<p><img src='data:{ctype};base64,{b64}'/></p>")
                except Exception:
                    pass
        slide_parts.append("</div>")
        parts.append("".join(slide_parts))
    return "\n".join(parts)


def _read_csv_rows(src: Path) -> list[list[str]]:
    for enc in ("utf-8-sig", "utf-8", "cp950", "gbk", "latin-1"):
        try:
            text = src.read_text(encoding=enc)
            return list(csv.reader(text.splitlines()))
        except UnicodeDecodeError:
            continue
    raise ConversionError("無法辨識 CSV 檔案編碼。")


def _render_pdf_to_png_dir(pdf_path: Path, src_for_name: Path, dpi: int, on_progress: Optional[ProgressCallback]) -> Path:
    doc = fitz.open(str(pdf_path))
    try:
        total = len(doc)
        if total == 0:
            raise ConversionError("簡報沒有可輸出的頁面。")
        out_dir = make_unique_output_dir(src_for_name, suffix="_slides")
        mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        for idx, page in enumerate(doc):
            if on_progress:
                on_progress(50 + int(((idx + 1) / total) * 48), f"匯出投影片 {idx + 1} / {total}...")
            pix = page.get_pixmap(matrix=mat, alpha=False)
            pix.save(str(out_dir / f"slide_{idx + 1:03d}.png"))
        return out_dir
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------
def convert_word(
    src: Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    ext = src.suffix.lower()

    if target_id == "doc_pdf":
        out = make_unique_output_path(src, ".pdf")
        if on_progress:
            on_progress(20, "轉換 Word 為 PDF...")
        # Tier 1: Word / WPS COM (17 = wdFormatPDF)
        if _word_com_convert(src, out, 17):
            if on_progress:
                on_progress(100, "已透過原生 Office 完成轉換")
            return out
        # Tier 2: LibreOffice
        if on_progress:
            on_progress(45, "嘗試 LibreOffice 引擎...")
        if _libreoffice_convert(src, out, "pdf", settings):
            if on_progress:
                on_progress(100, "已透過 LibreOffice 完成轉換")
            return out
        # Tier 3: Built-in zero-install engine
        if ext == ".doc":
            raise ConversionError(
                "此電腦未安裝 Office 或 LibreOffice，舊版 .doc 需在 QuickConvert 設定中點擊「安裝離線 Office 引擎」才能轉 PDF。"
            )
        if on_progress:
            on_progress(60, "使用內建免安裝引擎渲染 PDF...")
        body = _docx_to_html_body(src) if ext == ".docx" else f"<p>{html.escape(_rtf_to_plain_text(src))}</p>"
        _html_to_pdf_via_edge(body, out)
        if on_progress:
            on_progress(100, "已透過內建引擎完成轉換")
        return out

    if target_id == "doc_txt":
        out = make_unique_output_path(src, ".txt")
        if on_progress:
            on_progress(30, "匯出純文字...")
        if ext == ".docx":
            from docx import Document

            doc = Document(str(src))
            lines = [p.text for p in doc.paragraphs]
            for tbl in doc.tables:
                for row in tbl.rows:
                    lines.append("\t".join(c.text.strip() for c in row.cells))
            out.write_text("\n".join(lines), encoding="utf-8-sig")
            if on_progress:
                on_progress(100, "已轉換為 TXT")
            return out
        # .doc / .rtf -> Tier 1 Word COM (7 = wdFormatEncodedText) -> Tier 2 LibreOffice -> Tier 3
        if _word_com_convert(src, out, 2) or _libreoffice_convert(src, out, "txt", settings):
            if on_progress:
                on_progress(100, "已轉換為 TXT")
            return out
        if ext == ".rtf":
            out.write_text(_rtf_to_plain_text(src), encoding="utf-8-sig")
            if on_progress:
                on_progress(100, "已轉換為 TXT")
            return out
        raise ConversionError("此電腦未安裝 Office / LibreOffice，無法直接解析舊版 .doc 檔案。")

    if target_id == "doc_html":
        out = make_unique_output_path(src, ".html")
        if on_progress:
            on_progress(30, "匯出網頁 HTML...")
        if ext == ".docx":
            body = _docx_to_html_body(src)
            full_html = (
                f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(src.stem)}</title>"
                f"<style>{_BASE_HTML_CSS}</style></head><body>{body}</body></html>"
            )
            out.write_text(full_html, encoding="utf-8")
            if on_progress:
                on_progress(100, "已轉換為 HTML")
            return out
        if _word_com_convert(src, out, 10) or _libreoffice_convert(src, out, "html", settings):
            if on_progress:
                on_progress(100, "已轉換為 HTML")
            return out
        raise ConversionError("此電腦未安裝 Office / LibreOffice，無法將此格式轉為 HTML。")

    raise ConversionError(f"不支援的 Word 目標格式：{target_id}")


def convert_excel(
    src: Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    ext = src.suffix.lower()

    if target_id == "xls_pdf":
        out = make_unique_output_path(src, ".pdf")
        if on_progress:
            on_progress(25, "轉換試算表為 PDF...")
        if _excel_com_to_pdf(src, out):
            if on_progress:
                on_progress(100, "已透過原生 Excel 完成轉換")
            return out
        if _libreoffice_convert(src, out, "pdf", settings):
            if on_progress:
                on_progress(100, "已透過 LibreOffice 完成轉換")
            return out
        if ext == ".xls":
            raise ConversionError(
                "此電腦未安裝 Office 或 LibreOffice，舊版 .xls 需在設定中安裝離線 Office 引擎。"
            )
        if on_progress:
            on_progress(60, "使用內建免安裝引擎渲染 PDF...")
        body = _xlsx_to_html_body(src) if ext == ".xlsx" else _csv_to_html_body(src)
        _html_to_pdf_via_edge(body, out, landscape=True)
        if on_progress:
            on_progress(100, "已透過內建引擎完成轉換")
        return out

    if target_id == "xls_csv":
        out = make_unique_output_path(src, ".csv")
        if on_progress:
            on_progress(35, "轉換為 UTF-8 CSV...")
        if ext == ".xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(src), data_only=True)
            ws = wb.active
            with out.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                for row in ws.iter_rows(values_only=True):
                    writer.writerow(["" if v is None else v for v in row])
            wb.close()
            if on_progress:
                on_progress(100, "已轉換為 CSV")
            return out
        # 62 = xlCSVUTF8
        if _excel_com_save_as(src, out, 62) or _libreoffice_convert(src, out, "csv", settings):
            if on_progress:
                on_progress(100, "已轉換為 CSV")
            return out
        raise ConversionError("無法轉換舊版 .xls，請確認已安裝 Office 或離線引擎。")

    if target_id == "xls_xlsx":
        out = make_unique_output_path(src, ".xlsx")
        if on_progress:
            on_progress(35, "轉換為 Excel (.xlsx)...")
        if ext == ".csv":
            import openpyxl

            wb = openpyxl.Workbook()
            ws = wb.active
            for row in _read_csv_rows(src):
                ws.append(row)
            wb.save(str(out))
            wb.close()
            if on_progress:
                on_progress(100, "已轉換為 XLSX")
            return out
        # 51 = xlOpenXMLWorkbook
        if _excel_com_save_as(src, out, 51) or _libreoffice_convert(src, out, "xlsx", settings):
            if on_progress:
                on_progress(100, "已轉換為 XLSX")
            return out
        raise ConversionError("無法轉換舊版 .xls，請確認已安裝 Office 或離線引擎。")

    raise ConversionError(f"不支援的 Excel 目標格式：{target_id}")


def convert_ppt(
    src: Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    ext = src.suffix.lower()

    if target_id == "ppt_pdf":
        out = make_unique_output_path(src, ".pdf")
        if on_progress:
            on_progress(25, "轉換簡報為 PDF...")
        # 32 = ppSaveAsPDF
        if _ppt_com_convert(src, out, 32):
            if on_progress:
                on_progress(100, "已透過原生 PowerPoint 完成轉換")
            return out
        if _libreoffice_convert(src, out, "pdf", settings):
            if on_progress:
                on_progress(100, "已透過 LibreOffice 完成轉換")
            return out
        if ext == ".ppt":
            raise ConversionError(
                "此電腦未安裝 Office 或 LibreOffice，舊版 .ppt 需在設定中安裝離線 Office 引擎。"
            )
        if on_progress:
            on_progress(60, "使用內建免安裝引擎渲染 PDF...")
        body = _pptx_to_html_body(src)
        _html_to_pdf_via_edge(body, out, landscape=True)
        if on_progress:
            on_progress(100, "已透過內建引擎完成轉換")
        return out

    if target_id == "ppt_png":
        if on_progress:
            on_progress(20, "轉換簡報為每頁 PNG 圖片...")
        with tempfile.TemporaryDirectory(prefix="qc_ppt_") as tmp:
            tmp_pdf = Path(tmp) / f"{src.stem}.pdf"
            converted = False
            if _ppt_com_convert(src, tmp_pdf, 32):
                converted = True
            elif _libreoffice_convert(src, tmp_pdf, "pdf", settings):
                converted = True
            elif ext == ".pptx":
                _html_to_pdf_via_edge(_pptx_to_html_body(src), tmp_pdf, landscape=True)
                converted = True
            if not converted or not tmp_pdf.exists():
                raise ConversionError("無法將簡報轉為圖片，請確認檔案未損毀。")
            out_dir = _render_pdf_to_png_dir(tmp_pdf, src, settings.pdf_dpi, on_progress)
            if on_progress:
                on_progress(100, "簡報轉圖完成")
            return out_dir

    raise ConversionError(f"不支援的簡報目標格式：{target_id}")
