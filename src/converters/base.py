"""Shared converter utilities: safe output naming, tool discovery, no-window subprocess."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import winreg
from pathlib import Path
from typing import Callable, Optional

from ..config import get_app_dir, get_user_data_dir

ProgressCallback = Callable[[int, str], None]  # (percent 0..100, status text)

CREATE_NO_WINDOW = 0x08000000


class ConversionError(RuntimeError):
    """User-facing conversion failure with clear message."""


def make_unique_output_path(src: Path, new_ext: str, suffix: str = "") -> Path:
    """Return a non-destructive output path in the same folder as src."""
    if not new_ext.startswith("."):
        new_ext = "." + new_ext
    stem = f"{src.stem}{suffix}"
    candidate = src.with_name(f"{stem}{new_ext}")
    if not candidate.exists() and candidate.resolve() != src.resolve():
        return candidate
    idx = 1
    while True:
        candidate = src.with_name(f"{stem}_{idx}{new_ext}")
        if not candidate.exists():
            return candidate
        idx += 1


def make_unique_output_dir(src: Path, suffix: str = "_pages") -> Path:
    """Return a non-destructive output folder next to src for multi-page exports."""
    base = src.parent / f"{src.stem}{suffix}"
    if not base.exists():
        base.mkdir(parents=True, exist_ok=True)
        return base
    idx = 1
    while True:
        candidate = src.parent / f"{src.stem}{suffix}_{idx}"
        if not candidate.exists():
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        idx += 1


def find_ffmpeg() -> Optional[Path]:
    """Locate bundled ffmpeg.exe first, then PATH."""
    app_dir = get_app_dir()
    candidates = [
        app_dir / "bin" / "ffmpeg.exe",
        app_dir / "ffmpeg.exe",
        app_dir.parent / ".build_cache" / "ffmpeg" / "ffmpeg.exe",
    ]
    for c in candidates:
        if c.is_file():
            return c
    which = shutil.which("ffmpeg")
    return Path(which) if which else None


def find_edge() -> Optional[Path]:
    """Locate Microsoft Edge (pre-installed on Windows 10/11)."""
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(program_files_x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(program_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(local_app_data) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for c in candidates:
        if c.is_file():
            return c
    which = shutil.which("msedge") or shutil.which("chrome")
    return Path(which) if which else None


def find_libreoffice(custom_path: str = "") -> Optional[Path]:
    """Locate LibreOffice soffice.exe (custom setting, app-managed portable, or system install)."""
    from ..lo_manager import find_managed_soffice

    candidates: list[Path] = []
    if custom_path:
        p = Path(custom_path)
        if p.is_file():
            candidates.append(p)
        elif (p / "program" / "soffice.exe").is_file():
            candidates.append(p / "program" / "soffice.exe")
        elif (p / "App" / "libreoffice" / "program" / "soffice.exe").is_file():
            candidates.append(p / "App" / "libreoffice" / "program" / "soffice.exe")

    for c in candidates:
        if c.is_file():
            return c

    managed = find_managed_soffice()
    if managed:
        return managed

    sys_candidates = [get_app_dir() / "LibreOffice" / "program" / "soffice.exe"]
    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            sys_candidates.append(Path(base) / "LibreOffice" / "program" / "soffice.exe")

    for c in sys_candidates:
        if c.is_file():
            return c

    which = shutil.which("soffice")
    return Path(which) if which else None


def is_com_progid_installed(prog_id: str) -> bool:
    """Quickly check whether a COM ProgID exists in HKCR without launching the app."""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id):
            return True
    except OSError:
        return False


def run_hidden(cmd: list[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
    """Run subprocess silently without flashing a console window or locking user folders."""
    return subprocess.run(
        cmd,
        cwd=tempfile.gettempdir(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
        timeout=timeout,
    )
