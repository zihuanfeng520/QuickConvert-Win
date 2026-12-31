"""End-to-end smoke test for all conversion engines (Image, Media/FFmpeg, PDF, Word, Excel, PPT + Tier-3 Edge PDF fallback)."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image
import openpyxl
from docx import Document
from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import AppSettings
from src.converters import convert_file
from src.converters.base import find_ffmpeg
from src.converters.office_conv import _docx_to_html_body, _html_to_pdf_via_edge, _xlsx_to_html_body, _pptx_to_html_body


def main() -> None:
    settings = AppSettings()
    ffmpeg = find_ffmpeg()
    assert ffmpeg and ffmpeg.is_file(), "FFmpeg not found!"
    print(f"[OK] FFmpeg located: {ffmpeg}")

    with tempfile.TemporaryDirectory(prefix="qc_smoke_") as tmp:
        d = Path(tmp)

        # 1. Image tests: PNG (RGBA transparent) -> JPG, WebP, ICO, BMP, PDF; JPG -> PNG
        src_png = d / "sample.png"
        img = Image.new("RGBA", (320, 200), (37, 99, 235, 180))
        img.save(src_png)
        for tid, ext in [
            ("img_jpg", ".jpg"),
            ("img_webp", ".webp"),
            ("img_ico", ".ico"),
            ("img_bmp", ".bmp"),
            ("img_pdf", ".pdf"),
        ]:
            out = convert_file(src_png, tid, settings)
            assert out.exists() and out.suffix == ext and out.stat().st_size > 0, f"Failed {tid}"
            print(f"[OK] Image {tid}: {out.name} ({out.stat().st_size} B)")

        jpg_file = d / "sample.jpg"
        out_png2 = convert_file(jpg_file, "img_png", settings)
        assert out_png2.exists() and out_png2.suffix == ".png", "Failed jpg -> png"
        print(f"[OK] Image jpg->png (non-destructive): {out_png2.name}")

        # 2. Media tests: generate 1s synthetic MP4 with tone -> MP3, WAV, FLAC, M4A, OGG, GIF, small MP4
        src_mp4 = d / "clip.mp4"
        subprocess.run(
            [
                str(ffmpeg), "-y",
                "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(src_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for tid, ext in [
            ("aud_mp3", ".mp3"),
            ("aud_wav", ".wav"),
            ("aud_flac", ".flac"),
            ("aud_m4a", ".m4a"),
            ("aud_ogg", ".ogg"),
            ("vid_gif", ".gif"),
            ("vid_mp4_small", ".mp4"),
        ]:
            out = convert_file(src_mp4, tid, settings)
            assert out.exists() and out.suffix == ext and out.stat().st_size > 0, f"Failed {tid}"
            print(f"[OK] Media {tid}: {out.name} ({out.stat().st_size} B)")

        # Audio -> Audio
        out_opus = convert_file(d / "clip.mp3", "aud_opus", settings)
        assert out_opus.exists() and out_opus.suffix == ".opus"
        print(f"[OK] Audio mp3->opus: {out_opus.name}")

        # 3. Word -> PDF, TXT, HTML (plus explicit Tier-3 bare-PC Edge PDF test!)
        src_docx = d / "hello_中文.docx"
        doc = Document()
        doc.add_heading("快速轉檔測試文件", level=1)
        doc.add_paragraph("這是繁體中文與 English 混合測試段落。")
        tbl = doc.add_table(rows=2, cols=2)
        tbl.cell(0, 0).text = "欄位A"
        tbl.cell(0, 1).text = "欄位B"
        tbl.cell(1, 0).text = "數值1"
        tbl.cell(1, 1).text = "數值2"
        doc.save(str(src_docx))

        for tid, ext in [("doc_pdf", ".pdf"), ("doc_txt", ".txt"), ("doc_html", ".html")]:
            out = convert_file(src_docx, tid, settings)
            assert out.exists() and out.suffix == ext and out.stat().st_size > 0, f"Failed {tid}"
            print(f"[OK] Word {tid}: {out.name} ({out.stat().st_size} B)")

        # Verify Tier-3 bare-PC Edge PDF fallback explicitly
        edge_pdf = d / "tier3_docx_edge.pdf"
        _html_to_pdf_via_edge(_docx_to_html_body(src_docx), edge_pdf)
        assert edge_pdf.exists() and edge_pdf.stat().st_size > 1000
        print(f"[OK] Tier-3 Bare-PC DOCX->PDF (Edge): {edge_pdf.name} ({edge_pdf.stat().st_size} B)")

        # 4. PDF -> Word (.docx), PNG, JPG, TXT
        src_pdf = d / "hello_中文.pdf"
        for tid in ("pdf_docx", "pdf_png", "pdf_jpg", "pdf_txt"):
            out = convert_file(src_pdf, tid, settings)
            assert out.exists(), f"Failed {tid}"
            print(f"[OK] PDF {tid}: {out.name}")

        # 5. Excel -> PDF, CSV; CSV -> XLSX; + Tier-3 Edge PDF
        src_xlsx = d / "sheet.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "報表"
        ws.append(["品項", "數量", "單價"])
        ws.append(["蘋果", 10, 35])
        wb.save(str(src_xlsx))

        for tid, ext in [("xls_pdf", ".pdf"), ("xls_csv", ".csv")]:
            out = convert_file(src_xlsx, tid, settings)
            assert out.exists() and out.suffix == ext and out.stat().st_size > 0
            print(f"[OK] Excel {tid}: {out.name}")

        out_xlsx2 = convert_file(d / "sheet.csv", "xls_xlsx", settings)
        assert out_xlsx2.exists() and out_xlsx2.suffix == ".xlsx"
        print(f"[OK] CSV->XLSX: {out_xlsx2.name}")

        edge_xls_pdf = d / "tier3_xlsx_edge.pdf"
        _html_to_pdf_via_edge(_xlsx_to_html_body(src_xlsx), edge_xls_pdf, landscape=True)
        assert edge_xls_pdf.exists() and edge_xls_pdf.stat().st_size > 1000
        print(f"[OK] Tier-3 Bare-PC XLSX->PDF (Edge): {edge_xls_pdf.name}")

        # 6. PowerPoint -> PDF, PNG + Tier-3 Edge PDF
        src_pptx = d / "deck.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = "QuickConvert 簡報測試"
        slide.placeholders[1].text = "支援 Windows 10 與 Windows 11"
        prs.save(str(src_pptx))

        out_ppt_pdf = convert_file(src_pptx, "ppt_pdf", settings)
        assert out_ppt_pdf.exists() and out_ppt_pdf.suffix == ".pdf"
        print(f"[OK] PPT ppt_pdf: {out_ppt_pdf.name}")

        out_ppt_png = convert_file(src_pptx, "ppt_png", settings)
        assert out_ppt_png.exists() and out_ppt_png.is_dir() and any(out_ppt_png.glob("*.png"))
        print(f"[OK] PPT ppt_png: {out_ppt_png.name} ({len(list(out_ppt_png.glob('*.png')))} slides)")

        edge_ppt_pdf = d / "tier3_pptx_edge.pdf"
        _html_to_pdf_via_edge(_pptx_to_html_body(src_pptx), edge_ppt_pdf, landscape=True)
        assert edge_ppt_pdf.exists() and edge_ppt_pdf.stat().st_size > 1000
        print(f"[OK] Tier-3 Bare-PC PPTX->PDF (Edge): {edge_ppt_pdf.name}")

    print("\nALL SMOKE TESTS PASSED 100%!")


if __name__ == "__main__":
    main()
