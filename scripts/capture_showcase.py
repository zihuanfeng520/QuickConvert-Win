"""Capture crisp README showcase screenshots into docs/media/ (zero personal paths)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["QUICKCONVERT_NO_UPDATE_CHECK"] = "1"

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from src.config import AppSettings
from src.gui import MainWindow
from src.worker import ProgressToastWindow


def main() -> None:
    out_dir = ROOT / "docs" / "media"
    out_dir.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    win = MainWindow()
    # Ensure clean demo display state with zero machine-specific personal paths
    win.badge_lbl.setText("右鍵選單已啟用")
    win.badge_lbl.setStyleSheet(
        "background-color: #162B24; color: #4ADE80; border: 1px solid #166534; "
        "border-radius: 12px; padding: 5px 12px; font-weight: 600; font-size: 12px;"
    )
    win.status_lbl.setText("系統：Windows 11（傳統右鍵模式）  |  傳統選單：已啟用  |  Win11 新版第一層選單：已啟用")
    win.lo_edit.setText("")
    win.resize(860, 820)
    win.show()

    def capture_sequence() -> None:
        # 1. Hero screenshot: Tab 1 (Context Menu Manager)
        win.tabs.setCurrentIndex(0)
        app.processEvents()
        win.grab().save(str(out_dir / "hero.png"))
        print("Saved docs/media/hero.png")

        # 2. Feature screenshot: Tab 2 (Quality, 3-Tier Engines & Auto-Updater)
        win.tabs.setCurrentIndex(1)
        app.processEvents()
        win.grab().save(str(out_dir / "feature-engines.png"))
        print("Saved docs/media/feature-engines.png")

        # 3. Feature screenshot: Floating Progress Toast Card (realistic batch state)
        toast = ProgressToastWindow(AppSettings())
        toast.title_lbl.setText("轉成 MP3 (2/3)")
        toast.file_lbl.setText("demo_concert_4k.mp4")
        toast.progress.setValue(68)
        toast.detail_lbl.setText("轉換為 MP3 音訊 (320k)... 68%")
        toast.show()
        app.processEvents()
        toast.grab().save(str(out_dir / "feature-toast.png"))
        print("Saved docs/media/feature-toast.png")

        toast.close()
        win.close()
        app.quit()

    QTimer.singleShot(350, capture_sequence)
    app.exec()


if __name__ == "__main__":
    main()
