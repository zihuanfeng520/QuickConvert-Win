"""Single source of truth for file extensions, direct shortcuts, and submenu actions."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ConvertAction:
    target_id: str          # Passed via --target <id>
    label: str              # Label shown inside submenu
    direct_label: str       # Label shown when placed as top-level 1-click shortcut
    separator_before: bool = False


@dataclass(frozen=True)
class CategorySpec:
    id: str
    name: str
    description: str
    icon_name: str
    extensions: tuple[str, ...]


CATEGORIES: List[CategorySpec] = [
    CategorySpec(
        id="word",
        name="Word 文件",
        description="DOCX / DOC / RTF 轉 PDF、TXT、HTML",
        icon_name="file-text",
        extensions=(".docx", ".doc", ".rtf"),
    ),
    CategorySpec(
        id="pdf",
        name="PDF 文件",
        description="PDF 轉 Word (.docx)、每頁 PNG/JPG 圖片、純文字",
        icon_name="file-type",
        extensions=(".pdf",),
    ),
    CategorySpec(
        id="excel",
        name="Excel 試算表",
        description="XLSX / XLS / CSV 互轉與輸出 PDF",
        icon_name="file-spreadsheet",
        extensions=(".xlsx", ".xls", ".csv"),
    ),
    CategorySpec(
        id="ppt",
        name="PowerPoint 簡報",
        description="PPTX / PPT 轉 PDF、每頁 PNG 圖片",
        icon_name="presentation",
        extensions=(".pptx", ".ppt"),
    ),
    CategorySpec(
        id="image",
        name="圖片檔案",
        description="JPG / PNG / WebP / HEIC / BMP / TIFF / GIF / ICO 互轉與轉存 PDF",
        icon_name="image",
        extensions=(".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".ico", ".heic"),
    ),
    CategorySpec(
        id="video",
        name="影片檔案",
        description="MP4 / MKV / MOV / AVI / WebM 等轉 MP3/WAV/FLAC/M4A/OGG 音訊或影片/GIF",
        icon_name="film",
        extensions=(".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts", ".wmv"),
    ),
    CategorySpec(
        id="audio",
        name="音訊檔案",
        description="MP3 / WAV / FLAC / M4A / AAC / OGG / OPUS / WMA 互轉",
        icon_name="music",
        extensions=(".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma"),
    ),
]

CATEGORY_BY_ID: Dict[str, CategorySpec] = {c.id: c for c in CATEGORIES}
EXT_TO_CATEGORY: Dict[str, str] = {
    ext: cat.id for cat in CATEGORIES for ext in cat.extensions
}

# Action catalog
ACTIONS: Dict[str, ConvertAction] = {
    # Documents
    "doc_pdf": ConvertAction("doc_pdf", "PDF 文件 (.pdf)", "轉成 PDF"),
    "doc_txt": ConvertAction("doc_txt", "純文字 (.txt)", "轉成 TXT"),
    "doc_html": ConvertAction("doc_html", "網頁 (.html)", "轉成 HTML"),
    # PDF
    "pdf_docx": ConvertAction("pdf_docx", "Word 文件 (.docx)", "轉成 Word (.docx)"),
    "pdf_png": ConvertAction("pdf_png", "PNG 圖片 (每頁一張)", "轉成 PNG 圖片"),
    "pdf_jpg": ConvertAction("pdf_jpg", "JPG 圖片 (每頁一張)", "轉成 JPG 圖片"),
    "pdf_txt": ConvertAction("pdf_txt", "純文字 (.txt)", "提取純文字 (.txt)"),
    # Excel
    "xls_pdf": ConvertAction("xls_pdf", "PDF 文件 (.pdf)", "轉成 PDF"),
    "xls_csv": ConvertAction("xls_csv", "CSV (UTF-8 不亂碼)", "轉成 CSV"),
    "xls_xlsx": ConvertAction("xls_xlsx", "Excel 活頁簿 (.xlsx)", "轉成 Excel (.xlsx)"),
    # PowerPoint
    "ppt_pdf": ConvertAction("ppt_pdf", "PDF 文件 (.pdf)", "轉成 PDF"),
    "ppt_png": ConvertAction("ppt_png", "PNG 圖片 (每頁一張)", "轉成 PNG 圖片"),
    # Images
    "img_png": ConvertAction("img_png", "PNG 圖片 (.png)", "轉成 PNG"),
    "img_jpg": ConvertAction("img_jpg", "JPG 圖片 (高品質)", "轉成 JPG"),
    "img_webp": ConvertAction("img_webp", "WebP 圖片 (小體積)", "轉成 WebP"),
    "img_ico": ConvertAction("img_ico", "ICO 圖示 (.ico)", "轉成 ICO"),
    "img_bmp": ConvertAction("img_bmp", "BMP 點陣圖 (.bmp)", "轉成 BMP"),
    "img_pdf": ConvertAction("img_pdf", "轉存為 PDF (.pdf)", "轉存為 PDF", separator_before=True),
    # Audio targets (for video & audio)
    "aud_mp3": ConvertAction("aud_mp3", "MP3 音訊 (320k)", "轉成 MP3"),
    "aud_wav": ConvertAction("aud_wav", "WAV 音訊 (無損)", "轉成 WAV"),
    "aud_flac": ConvertAction("aud_flac", "FLAC 音訊 (無損壓縮)", "轉成 FLAC"),
    "aud_m4a": ConvertAction("aud_m4a", "M4A 音訊 (AAC)", "轉成 M4A"),
    "aud_ogg": ConvertAction("aud_ogg", "OGG 音訊", "轉成 OGG"),
    "aud_opus": ConvertAction("aud_opus", "OPUS 音訊", "轉成 OPUS"),
    # Video targets
    "vid_mp4": ConvertAction("vid_mp4", "MP4 影片 (H.264 通用)", "轉成 MP4", separator_before=True),
    "vid_mp4_small": ConvertAction("vid_mp4_small", "壓縮體積 (小檔 MP4)", "壓縮成小檔 MP4"),
    "vid_mkv": ConvertAction("vid_mkv", "MKV 影片", "轉成 MKV"),
    "vid_webm": ConvertAction("vid_webm", "WebM 影片", "轉成 WebM"),
    "vid_gif": ConvertAction("vid_gif", "GIF 動圖", "轉成 GIF"),
}


def _same_format_target(ext: str) -> Optional[str]:
    mapping = {
        ".png": "img_png",
        ".jpg": "img_jpg",
        ".jpeg": "img_jpg",
        ".webp": "img_webp",
        ".ico": "img_ico",
        ".bmp": "img_bmp",
        ".xlsx": "xls_xlsx",
        ".csv": "xls_csv",
        ".mp3": "aud_mp3",
        ".wav": "aud_wav",
        ".flac": "aud_flac",
        ".m4a": "aud_m4a",
        ".ogg": "aud_ogg",
        ".opus": "aud_opus",
        ".mp4": "vid_mp4",
        ".mkv": "vid_mkv",
        ".webm": "vid_webm",
    }
    return mapping.get(ext.lower())


def get_actions_for_extension(ext: str) -> tuple[Optional[ConvertAction], List[ConvertAction]]:
    """Return (primary_direct_action, submenu_actions) for a given file extension."""
    ext = ext.lower()
    cat = EXT_TO_CATEGORY.get(ext)
    if not cat:
        return None, []

    if cat == "word":
        primary = ACTIONS["doc_pdf"]
        all_targets = ["doc_txt", "doc_html"]
        return primary, [ACTIONS[t] for t in all_targets]

    if cat == "pdf":
        primary = ACTIONS["pdf_docx"]
        all_targets = ["pdf_png", "pdf_jpg", "pdf_txt"]
        return primary, [ACTIONS[t] for t in all_targets]

    if cat == "excel":
        if ext == ".csv":
            primary = ACTIONS["xls_xlsx"]
            others = ["xls_pdf"]
        else:
            primary = ACTIONS["xls_pdf"]
            others = ["xls_csv"] if ext == ".xlsx" else ["xls_csv", "xls_xlsx"]
        return primary, [ACTIONS[t] for t in others]

    if cat == "ppt":
        primary = ACTIONS["ppt_pdf"]
        return primary, [ACTIONS["ppt_png"]]

    if cat == "image":
        if ext in (".jpg", ".jpeg"):
            primary = ACTIONS["img_png"]
        elif ext == ".png":
            primary = ACTIONS["img_jpg"]
        else:
            primary = ACTIONS["img_png"]

        same = _same_format_target(ext)
        candidates = ["img_png", "img_jpg", "img_webp", "img_ico", "img_bmp", "img_pdf"]
        submenu = [
            ACTIONS[t]
            for t in candidates
            if t != primary.target_id and t != same
        ]
        return primary, submenu

    if cat == "video":
        primary = ACTIONS["aud_mp3"]
        same = _same_format_target(ext)
        audio_rest = ["aud_wav", "aud_flac", "aud_m4a", "aud_ogg"]
        video_rest = ["vid_mp4", "vid_mp4_small", "vid_mkv", "vid_webm", "vid_gif"]
        submenu: List[ConvertAction] = [ACTIONS[t] for t in audio_rest]
        first_vid = True
        for t in video_rest:
            if t == same:
                continue
            act = ACTIONS[t]
            if first_vid:
                act = ConvertAction(act.target_id, act.label, act.direct_label, separator_before=True)
                first_vid = False
            submenu.append(act)
        return primary, submenu

    if cat == "audio":
        if ext == ".mp3":
            primary = ACTIONS["aud_wav"]
        else:
            primary = ACTIONS["aud_mp3"]
        same = _same_format_target(ext)
        candidates = ["aud_mp3", "aud_wav", "aud_flac", "aud_m4a", "aud_ogg", "aud_opus"]
        submenu = [
            ACTIONS[t]
            for t in candidates
            if t != primary.target_id and t != same
        ]
        return primary, submenu

    return None, []


def export_menu_rules_ini(ini_path: Path, enabled_categories: List[str], app_exe: str, icon_path: str) -> None:
    """Export rules to a UTF-16LE INI file read by the native Win11 C++ IExplorerCommand DLL."""
    lines: List[str] = [
        "[Global]",
        f"ExePath={app_exe}",
        f"IconPath={icon_path}",
        "RootTitle=快速轉檔",
        "",
    ]
    enabled_set = set(enabled_categories)
    for cat in CATEGORIES:
        if cat.id not in enabled_set:
            continue
        for ext in cat.extensions:
            primary, submenu = get_actions_for_extension(ext)
            if not primary:
                continue
            lines.append(f"[{ext}]")
            # Win11 Modern Context Menu exposes 1 top-level flyout; put primary favorite at top!
            items: List[tuple[str, str, int]] = [
                (primary.target_id, f"{primary.direct_label} (常用)", 0)
            ]
            for idx, act in enumerate(submenu):
                sep = 1 if (idx == 0 or act.separator_before) else 0
                items.append((act.target_id, f"轉成 {act.label}" if not act.label.startswith(("壓縮", "轉存")) else act.label, sep))
            lines.append(f"Count={len(items)}")
            for i, (tid, label, sep) in enumerate(items):
                lines.append(f"Item{i}_Id={tid}")
                lines.append(f"Item{i}_Label={label}")
                lines.append(f"Item{i}_Sep={sep}")
            lines.append("")

    ini_path.parent.mkdir(parents=True, exist_ok=True)
    # UTF-16LE with BOM is natively supported by Windows GetPrivateProfileStringW for CJK characters!
    ini_path.write_text("\r\n".join(lines), encoding="utf-16")
