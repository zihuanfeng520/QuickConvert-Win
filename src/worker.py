"""Multi-file IPC queue worker + Apple Notification HUD-style bottom-right progress card."""
from __future__ import annotations

import gc
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .apple_widgets import DARK_TOKENS, LIGHT_TOKENS, AppleIconBadge
from .config import AppSettings, get_app_icon_path
from .converters import convert_file
from .dwm import is_system_dark_mode
from .icons import load_svg_icon, load_svg_pixmap
from .rules import ACTIONS
from .version import APP_DISPLAY_NAME, IPC_PIPE_NAME


def _pipe_name() -> str:
    user = os.environ.get("USERNAME", "user")
    safe_user = "".join(c for c in user if c.isalnum() or c == "_")
    return f"{IPC_PIPE_NAME}_{safe_user}"


def try_forward_to_running_worker(target_id: str, files: List[str]) -> bool:
    """If a QuickConvert worker toast is already running, forward files over Named Pipe."""
    sock = QLocalSocket()
    sock.connectToServer(_pipe_name())
    if not sock.waitForConnected(250):
        return False
    payload = json.dumps({"target_id": target_id, "files": files}, ensure_ascii=False).encode("utf-8")
    sock.write(payload + b"\n")
    sock.flush()
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


@dataclass
class JobItem:
    src_path: str
    target_id: str


class ConversionThread(QThread):
    job_started = Signal(int, int, str, str)
    job_progress = Signal(int, str)
    job_finished = Signal(str, bool, str, str)
    all_done = Signal(int, int, str)

    def __init__(self, settings: AppSettings, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._queue: List[JobItem] = []
        self._total = 0
        self._processed = 0
        self._ok = 0
        self._fail = 0
        self._last_out = ""

    def enqueue(self, target_id: str, files: List[str]) -> None:
        for f in files:
            self._queue.append(JobItem(src_path=f, target_id=target_id))
            self._total += 1

    def run(self) -> None:
        while self._queue:
            job = self._queue.pop(0)
            self._processed += 1
            src = Path(job.src_path)
            action = ACTIONS.get(job.target_id)
            action_label = action.direct_label if action else job.target_id
            self.job_started.emit(self._processed, self._total, src.name, action_label)

            def _cb(pct: int, msg: str) -> None:
                self.job_progress.emit(pct, msg)

            try:
                out_path = convert_file(src, job.target_id, self.settings, on_progress=_cb)
                self._ok += 1
                self._last_out = str(out_path)
                self.job_finished.emit(job.src_path, True, str(out_path), src.name)
            except Exception as exc:
                self._fail += 1
                self.job_finished.emit(job.src_path, False, str(exc), src.name)

        self.all_done.emit(self._ok, self._fail, self._last_out)


class ProgressToastWindow(QWidget):
    """Apple macOS Notification HUD-inspired floating conversion progress card."""

    def __init__(self, settings: AppSettings, standalone: bool = False) -> None:
        super().__init__()
        self.settings = settings
        self._standalone = standalone
        self.tokens = DARK_TOKENS if is_system_dark_mode() else LIGHT_TOKENS
        self._last_output_path = ""
        self._hovered = False
        self._finished = False
        self._errors: List[str] = []

        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(388)

        icon_path = get_app_icon_path()
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        t = self.tokens
        card_bg = "rgba(28, 28, 30, 245)" if t.dark else "rgba(255, 255, 255, 248)"
        card_border = "rgba(255, 255, 255, 0.13)" if t.dark else "rgba(60, 60, 67, 0.16)"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        self.card = QWidget()
        self.card.setObjectName("ToastCard")
        self.card.setStyleSheet(
            f"""
            #ToastCard {{
                background-color: {card_bg};
                border: 1px solid {card_border};
                border-radius: 14px;
            }}
            QLabel {{
                color: {t.label};
                font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
            }}
            QProgressBar {{
                background-color: {t.switch_off};
                border: none;
                border-radius: 2px;
                height: 4px;
                text-align: center;
            }}
            QProgressBar::chunk {{
                background-color: {t.accent};
                border-radius: 2px;
            }}
            QPushButton#ActionBtn {{
                background-color: {t.accent_fill};
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 5px 13px;
                font-size: 12px;
                font-weight: 600;
                font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
            }}
            QPushButton#ActionBtn:hover {{
                background-color: {t.accent_fill_hover};
            }}
            QPushButton#CloseBtn {{
                background: transparent;
                border: none;
                border-radius: 6px;
            }}
            QPushButton#CloseBtn:hover {{
                background-color: {t.bg_hover};
            }}
            """
        )

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 145 if t.dark else 55))
        self.card.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        # Header row
        header = QHBoxLayout()
        header.setSpacing(10)
        self.status_badge = AppleIconBadge("refresh-cw", t.accent, size=26, icon_size=14)
        header.addWidget(self.status_badge)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.title_lbl = QLabel("快速轉檔準備中...")
        self.title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t.label};")
        self.file_lbl = QLabel("")
        self.file_lbl.setStyleSheet(f"font-size: 12px; color: {t.label_secondary};")
        self.file_lbl.setWordWrap(True)
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.file_lbl)
        header.addLayout(title_col, 1)

        self.close_btn = QPushButton("")
        self.close_btn.setObjectName("CloseBtn")
        self.close_btn.setIcon(load_svg_icon("x", "#8E8E93", 14))
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        header.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        layout.addWidget(self.progress)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.detail_lbl = QLabel("等待排程...")
        self.detail_lbl.setStyleSheet(f"font-size: 11.5px; color: {t.label_secondary};")
        self.detail_lbl.setWordWrap(True)
        footer.addWidget(self.detail_lbl, 1)

        self.open_btn = QPushButton("開啟位置")
        self.open_btn.setObjectName("ActionBtn")
        self.open_btn.setIcon(load_svg_icon("folder-open", "#FFFFFF", 13))
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(self._open_output_location)
        self.open_btn.hide()
        footer.addWidget(self.open_btn)
        layout.addLayout(footer)

        outer.addWidget(self.card)

        self.server = QLocalServer(self)
        QLocalServer.removeServer(_pipe_name())
        self.server.listen(_pipe_name())
        self.server.newConnection.connect(self._on_ipc_connection)

        self.worker = ConversionThread(self.settings, self)
        self.worker.job_started.connect(self._on_job_started)
        self.worker.job_progress.connect(self._on_job_progress)
        self.worker.job_finished.connect(self._on_job_finished)
        self.worker.all_done.connect(self._on_all_done)

        self.close_timer = QTimer(self)
        self.close_timer.setSingleShot(True)
        self.close_timer.timeout.connect(self._maybe_auto_close)

        self._position_bottom_right()

    def _set_badge_state(self, icon_name: str, bg_hex: str) -> None:
        self.status_badge.setStyleSheet(f"background-color: {bg_hex}; border-radius: 7px; border: none;")
        self.status_badge.setPixmap(load_svg_pixmap(icon_name, "#FFFFFF", 14))

    def _position_bottom_right(self) -> None:
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - 10
        y = avail.bottom() - self.height() - 10
        self.move(x, y)

    def add_jobs(self, target_id: str, files: List[str]) -> None:
        self._finished = False
        self.close_timer.stop()
        self.open_btn.hide()
        self._set_badge_state("refresh-cw", self.tokens.accent)
        self.progress.setStyleSheet("")
        self.worker.enqueue(target_id, files)
        if not self.worker.isRunning():
            self.worker.start()

    def _on_ipc_connection(self) -> None:
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            if sock.waitForReadyRead(300):
                raw = bytes(sock.readAll()).decode("utf-8", errors="ignore").strip()
                for line in raw.splitlines():
                    try:
                        data = json.loads(line)
                        self.add_jobs(data["target_id"], data["files"])
                    except Exception:
                        pass
            sock.disconnectFromServer()
            sock.deleteLater()

    def _on_job_started(self, idx: int, total: int, filename: str, action_label: str) -> None:
        self.title_lbl.setText(f"{action_label}  ({idx}/{total})")
        self.file_lbl.setText(filename)
        self.progress.setValue(5)
        self.detail_lbl.setText("開始轉換...")
        self._position_bottom_right()

    def _on_job_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(max(0, min(100, pct)))
        self.detail_lbl.setText(msg)

    def _on_job_finished(self, _src: str, ok: bool, info: str, filename: str) -> None:
        if ok:
            self._last_output_path = info
        else:
            self._errors.append(f"{filename}: {info}")

    def _on_all_done(self, ok_count: int, fail_count: int, last_out: str) -> None:
        self._finished = True
        self.progress.setValue(100)
        if last_out:
            self._last_output_path = last_out

        if fail_count == 0:
            self._set_badge_state("circle-check", self.tokens.green)
            self.title_lbl.setText(f"轉換完成（共 {ok_count} 個檔案）")
            if self._last_output_path:
                self.file_lbl.setText(Path(self._last_output_path).name)
                self.detail_lbl.setText("已儲存於原檔案資料夾")
                self.open_btn.show()
            self.progress.setStyleSheet(
                f"QProgressBar::chunk {{ background-color: {self.tokens.green}; border-radius: 2px; }}"
            )
            if self.settings.auto_close_toast:
                self.close_timer.start(max(2, self.settings.toast_close_seconds) * 1000)
        else:
            self._set_badge_state("circle-x", self.tokens.red_fill)
            if ok_count > 0:
                self.title_lbl.setText(f"部分完成（成功 {ok_count}、失敗 {fail_count}）")
                if self._last_output_path:
                    self.open_btn.show()
            else:
                self.title_lbl.setText("轉換失敗")
            self.detail_lbl.setText(self._errors[-1] if self._errors else "發生未知錯誤")
            self.progress.setStyleSheet(
                f"QProgressBar::chunk {{ background-color: {self.tokens.red_fill}; border-radius: 2px; }}"
            )

        self._position_bottom_right()

    def _open_output_location(self) -> None:
        if not self._last_output_path:
            return
        p = Path(self._last_output_path)
        if p.is_dir():
            subprocess.Popen(["explorer", str(p)])
        elif p.exists():
            subprocess.Popen(["explorer", f"/select,{p}"])
        else:
            subprocess.Popen(["explorer", str(p.parent)])

    def _maybe_auto_close(self) -> None:
        if self._finished and not self._hovered and not self.worker.isRunning():
            self.close()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.close_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if self._finished and not self._errors and self.settings.auto_close_toast:
            self.close_timer.start(2000)
        super().leaveEvent(event)

    def closeEvent(self, event) -> None:
        try:
            self.close_timer.stop()
        except Exception:
            pass
        try:
            self.server.close()
            QLocalServer.removeServer(_pipe_name())
        except Exception:
            pass
        try:
            if self.worker.isRunning():
                self.worker.wait(2000)
        except Exception:
            pass
        gc.collect()
        super().closeEvent(event)
        if self._standalone:
            app = QApplication.instance()
            if app is not None:
                app.quit()


def run_convert_cli(target_id: str, files: List[str]) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    if try_forward_to_running_worker(target_id, files):
        return 0
    settings = AppSettings.load()
    win = ProgressToastWindow(settings, standalone=True)
    win.show()
    win.add_jobs(target_id, files)
    code = app.exec()
    gc.collect()
    return code
