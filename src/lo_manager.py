"""In-app LibreOffice Standalone manager: guaranteed-silent download via official x64 MSI + msiexec /a /qn.

Extracts strictly into %LOCALAPPDATA%\\QuickConvert\\LibreOffice (zero UAC, zero Registry clutter,
zero interactive popups) and can be uninstalled independently in Settings or automatically when
QuickConvert is uninstalled.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

from PySide6.QtCore import QObject, QThread, Signal

from .config import get_user_data_dir
from .version import APP_VERSION

CREATE_NO_WINDOW = 0x08000000
LO_STABLE_INDEX_URL = "https://download.documentfoundation.org/libreoffice/stable/"
LO_FALLBACK_URL = (
    "https://download.documentfoundation.org/libreoffice/stable/26.8.4/win/x86_64/"
    "LibreOffice_26.8.4_Win_x86-64.msi"
)


def get_managed_libreoffice_dir() -> Path:
    """Return %LOCALAPPDATA%\\QuickConvert\\LibreOffice."""
    local_app = os.environ.get("LOCALAPPDATA") or str(get_user_data_dir())
    return Path(local_app) / "QuickConvert" / "LibreOffice"


def find_managed_soffice() -> Optional[Path]:
    """Return soffice.exe path inside our managed directory, if installed."""
    base = get_managed_libreoffice_dir()
    if not base.exists():
        return None
    for rel in (
        Path("program") / "soffice.exe",
        Path("App") / "libreoffice" / "program" / "soffice.exe",
    ):
        cand = base / rel
        if cand.is_file():
            return cand
    for found in base.rglob("soffice.exe"):
        if found.is_file():
            return found
    return None


def get_managed_libreoffice_size_mb() -> float:
    base = get_managed_libreoffice_dir()
    if not base.exists():
        return 0.0
    total = 0
    for f in base.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return round(total / (1024 * 1024), 1)


def remove_managed_libreoffice() -> Tuple[bool, float, str]:
    """Delete %LOCALAPPDATA%\\QuickConvert\\LibreOffice cleanly and report freed MB."""
    base = get_managed_libreoffice_dir()
    if not base.exists():
        return True, 0.0, "尚未安裝免安裝版 LibreOffice。"

    freed_mb = get_managed_libreoffice_size_mb()
    try:
        shutil.rmtree(base)
        return True, freed_mb, f"已完整卸載免安裝版 LibreOffice（釋放約 {freed_mb:.0f} MB 空間）。"
    except Exception as exc:
        return False, 0.0, f"移除失敗（可能有轉檔正在進行中）：{exc}"


def discover_latest_msi_url() -> Tuple[str, str]:
    """Discover latest official 64-bit LibreOffice_*_Win_x86-64.msi from Document Foundation CDN."""
    headers = {"User-Agent": f"QuickConvert/{APP_VERSION}"}
    try:
        req = urllib.request.Request(LO_STABLE_INDEX_URL, headers=headers)
        with urllib.request.urlopen(req, timeout=12) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        versions = re.findall(r'href="(\d+\.\d+\.\d+)/"', html)
        if not versions:
            return LO_FALLBACK_URL, "26.8.4"

        def _ver_key(v: str) -> Tuple[int, ...]:
            return tuple(int(x) for x in v.split("."))

        latest = sorted(set(versions), key=_ver_key)[-1]
        win_url = f"{LO_STABLE_INDEX_URL}{latest}/win/x86_64/"
        req2 = urllib.request.Request(win_url, headers=headers)
        with urllib.request.urlopen(req2, timeout=12) as resp2:
            html2 = resp2.read().decode("utf-8", errors="ignore")

        matches = re.findall(r'href="(LibreOffice_[^"]+_Win_x86-64\.msi)"', html2)
        if matches:
            return f"{win_url}{matches[0]}", latest
    except Exception:
        pass
    return LO_FALLBACK_URL, "26.8.4"


class LibreOfficeInstallWorker(QThread):
    """Background thread that downloads official x64 MSI and silently unpacks via msiexec /a /qn."""

    progress_changed = Signal(int, str)  # (percent 0..100 or -1 indeterminate, status text)
    finished_ok = Signal(str, float)     # (soffice_path, disk_size_mb)
    failed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="qc_lo_dl_"))
        msi_path = tmp_dir / "LibreOffice_x64.msi"
        dest_dir = get_managed_libreoffice_dir()

        try:
            self.progress_changed.emit(0, "正在查詢 LibreOffice 官方 64 位元最新版本...")
            url, version = discover_latest_msi_url()
            if self._cancelled:
                self.failed.emit("已取消下載。")
                return

            self.progress_changed.emit(1, f"準備下載 LibreOffice x64 v{version}...")
            req = urllib.request.Request(url, headers={"User-Agent": f"QuickConvert/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                total_len = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                chunk_size = 256 * 1024
                with msi_path.open("wb") as out_f:
                    while True:
                        if self._cancelled:
                            self.failed.emit("已取消下載。")
                            return
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        dl_mb = downloaded / (1024 * 1024)
                        if total_len > 0:
                            tot_mb = total_len / (1024 * 1024)
                            pct = min(85, max(1, int((downloaded / total_len) * 85)))
                            self.progress_changed.emit(
                                pct, f"正在下載 v{version}（{dl_mb:.1f} / {tot_mb:.1f} MB）..."
                            )
                        else:
                            self.progress_changed.emit(40, f"正在下載 v{version}（{dl_mb:.1f} MB）...")

            if self._cancelled:
                self.failed.emit("已取消下載。")
                return

            if dest_dir.exists():
                shutil.rmtree(dest_dir, ignore_errors=True)
            dest_dir.parent.mkdir(parents=True, exist_ok=True)

            self.progress_changed.emit(-1, "下載完成，正在背景靜默解壓縮（約 40–60 秒）...")
            proc = subprocess.run(
                [
                    "msiexec.exe",
                    "/a",
                    str(msi_path),
                    "/qn",
                    f"TARGETDIR={dest_dir}",
                ],
                cwd=tempfile.gettempdir(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=CREATE_NO_WINDOW,
                timeout=300,
            )
            if proc.returncode != 0:
                self.failed.emit(f"靜默解壓失敗（msiexec 退出碼 {proc.returncode}），請稍後再試。")
                return

            # msiexec /a places a copy of the .msi at the root of TARGETDIR; remove it to save ~359 MB
            for copied_msi in dest_dir.glob("*.msi"):
                try:
                    copied_msi.unlink()
                except OSError:
                    pass

            soffice = find_managed_soffice()
            if not soffice:
                self.failed.emit("解壓完成但找不到 soffice.exe，請重新嘗試安裝。")
                return

            disk_mb = get_managed_libreoffice_size_mb()
            self.progress_changed.emit(100, f"安裝完成（佔用約 {disk_mb:.0f} MB）")
            self.finished_ok.emit(str(soffice), disk_mb)
        except Exception as exc:
            self.failed.emit(f"下載或安裝失敗：{exc}")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
