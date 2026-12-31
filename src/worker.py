"""Multi-file IPC queue worker + sleek Windows 11 bottom-right progress toast UI."""
from __future__ import annotations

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

from .config import AppSettings, get_app_icon_path
from .converters import convert_file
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
    job_started = Signal(int, int, str, str)        # (done_idx, total, filename, action_label)
    job_progress = Signal(int, str)                 # (percent, status_text)
    job_finished = Signal(str, bool, str, str)      # (src_path, ok, out_path_or_err, filename)
    all_done = Signal(int, int, str)                # (ok_count, fail_count, last_output_path)

    def __init__(self, settings: AppSettings, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._queue: List[JobItem] = []
        self._total = 0
        self._processed = 0
        self._ok = 0
        self._fail = 0
        self._last_out = ""
        self._lock_list_dirty = False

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
    """Sleek Windows 11 bottom-right floating conversion progress card (zero emojis)."""

    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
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
        self.setFixedWidth(390)

        icon_path = get_app_icon_path()
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        self.card = QWidget()
        self.card.setObjectName("ToastCard")
        self.card.setStyleSheet(
            """
            #ToastCard {
                background-color: #161B26;
                border: 1px solid #2A3448;
                border-radius: 12px;
            }
            QLabel {
                color: #E8ECF5;
                font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
            }
            QProgressBar {
                background-color: #232B3D;
                border: none;
                border-radius: 4px;
                height: 7px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #38BDF8;
                border-radius: 4px;
            }
            QPushButton#ActionBtn {
                background-color: #232B3D;
                color: #E8ECF5;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
            }
            QPushButton#ActionBtn:hover {
                background-color: #2D384F;
                border-color: #38BDF8;
            }
            QPushButton#CloseBtn {
                background: transparent;
                border: none;
                color: #94A3B8;
                font-size: 13px;
                padding: 2px 6px;
                border-radius: 4px;
            }
            QPushButton#CloseBtn:hover {
                background-color: #283244;
                color: #FFFFFF;
            }
            """
        )

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 140))
        self.card.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        # Header row
        header = QHBoxLayout()
        header.setSpacing(8)
        self.status_icon_lbl = QLabel()
        self.status_icon_lbl.setFixedSize(20, 20)
        self.status_icon_lbl.setPixmap(load_svg_pixmap("refresh-cw", "#38BDF8", 18))
        header.addWidget(self.status_icon_lbl)

        self.title_lbl = QLabel("快速轉檔準備中...")
        self.title_lbl.setStyleSheet("font-size: 13px; font-weight: 600; color: #F8FAFC;")
        header.addWidget(self.title_lbl, 1)

        self.close_btn = QPushButton("")
        self.close_btn.setObjectName("CloseBtn")
        self.close_btn.setIcon(load_svg_icon("x", "#94A3B8", 14))
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        header.addWidget(self.close_btn)
        layout.addLayout(header)

        # File name & detail
        self.file_lbl = QLabel("")
        self.file_lbl.setStyleSheet("font-size: 12px; color: #CBD5E1;")
        self.file_lbl.setWordWrap(True)
        layout.addWidget(self.file_lbl)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)

        self.detail_lbl = QLabel("等待排程...")
        self.detail_lbl.setStyleSheet("font-size: 11.5px; color: #94A3B8;")
        self.detail_lbl.setWordWrap(True)
        layout.addWidget(self.detail_lbl)

        # Footer action row (shown when finished)
        self.footer = QHBoxLayout()
        self.footer.addStretch(1)
        self.open_btn = QPushButton("開啟檔案位置")
        self.open_btn.setObjectName("ActionBtn")
        self.open_btn.setIcon(load_svg_icon("folder-open", "#38BDF8", 15))
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(self._open_output_location)
        self.open_btn.hide()
        self.footer.addWidget(self.open_btn)
        layout.addLayout(self.footer)

        outer.addWidget(self.card)

        # IPC server to absorb multi-selected right-click invocations
        self.server = QLocalServer(self)
        QLocalServer.removeServer(_pipe_name())
        self.server.listen(_pipe_name())
        self.server.newConnection.connect(self._on_ipc_connection)

        # Worker thread
        self.worker = ConversionThread(self.settings, self)
        self.worker.job_started.connect(self._on_job_started)
        self.worker.job_progress.connect(self._on_job_progress)
        self.worker.job_finished.connect(self._on_job_finished)
        self.worker.all_done.connect(self._on_all_done)

        self.close_timer = QTimer(self)
        self.close_timer.setSingleShot(True)
        self.close_timer.timeout.connect(self._maybe_auto_close)

        self._position_bottom_right()

    def _position_bottom_right(self) -> None:
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - 12
        y = avail.bottom() - self.height() - 12
        self.move(x, y)

    def add_jobs(self, target_id: str, files: List[str]) -> None:
        self._finished = False
        self.close_timer.stop()
        self.open_btn.hide()
        self.status_icon_lbl.setPixmap(load_svg_pixmap("refresh-cw", "#38BDF8", 18))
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
        self.title_lbl.setText(f"{action_label} ({idx}/{total})")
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
            self.status_icon_lbl.setPixmap(load_svg_pixmap("circle-check", "#22C55E", 18))
            self.title_lbl.setText(f"轉換完成（共 {ok_count} 個檔案）")
            if self._last_output_path:
                self.file_lbl.setText(Path(self._last_output_path).name)
                self.detail_lbl.setText("已儲存於原檔案相同資料夾")
                self.open_btn.show()
            self.progress.setStyleSheet("QProgressBar::chunk { background-color: #22C55E; border-radius: 4px; }")
            if self.settings.auto_close_toast:
                self.close_timer.start(max(2, self.settings.toast_close_seconds) * 1000)
        else:
            self.status_icon_lbl.setPixmap(load_svg_pixmap("circle-x", "#EF4444", 18))
            if ok_count > 0:
                self.title_lbl.setText(f"部分完成（成功 {ok_count}、失敗 {fail_count}）")
                if self._last_output_path:
                    self.open_btn.show()
            else:
                self.title_lbl.setText("轉換失敗")
            self.detail_lbl.setText(self._errors[-1] if self._errors else "發生未知錯誤")
            self.progress.setStyleSheet("QProgressBar::chunk { background-color: #EF4444; border-radius: 4px; }")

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
            self.server.close()
        except Exception:
            pass
        super().closeEvent(event)


def run_convert_cli(target_id: str, files: List[str]) -> int:
    """Entry point invoked by Windows Context Menu."""
    app = QApplication.instance() or QApplication(sys.argv)

    # Try handing off to an already running QuickConvert toast (multi-select merge!)
    if try_forward_to_running_worker(target_id, files):
        return 0

    settings = AppSettings.load()
    win = ProgressToastWindow(settings)
    win.show()
    win.add_jobs(target_id, files)
    return app.exec()
