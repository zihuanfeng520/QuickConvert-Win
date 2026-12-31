"""Capture crisp Apple HIG README showcase screenshots into docs/media/ (zero personal paths)."""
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
    win.badge_lbl.setText("右鍵選單已啟用")
    win.status_dot.setStyleSheet(f"background-color: {win.tokens.green}; border-radius: 4px; border: none;")
    win.status_lbl.setText("Windows 11（傳統右鍵模式）\n傳統：已啟用 · 新版：已啟用")
    win.lo_edit.setText("")
    win.resize(900, 790)
    win.show()

    def capture_sequence() -> None:
        # 1. Hero screenshot: Sidebar Page 0 (Context Menu + 7 Apple Toggle rows)
        win._select_page(0)
        app.processEvents()
        win.grab().save(str(out_dir / "hero.png"))
        print("Saved docs/media/hero.png")

        # 2. Feature screenshot: Sidebar Page 1 (Quality & Notifications)
        win._select_page(1)
        app.processEvents()
        win.grab().save(str(out_dir / "feature-quality.png"))
        print("Saved docs/media/feature-quality.png")

        # 3. Feature screenshot: Sidebar Page 2 (3-Tier Engines & GitHub Updater)
        win._select_page(2)
        app.processEvents()
        win.grab().save(str(out_dir / "feature-engines.png"))
        print("Saved docs/media/feature-engines.png")

        # 4. Feature screenshot: Apple Notification HUD Progress Toast Card
        toast = ProgressToastWindow(AppSettings())
        toast.title_lbl.setText("轉成 MP3  (2/3)")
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
