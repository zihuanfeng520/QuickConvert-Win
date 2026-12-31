"""Non-intrusive GitHub Releases auto-update checker & Apple HIG 4-choice dialog."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import webbrowser
from dataclasses import dataclass
from typing import Optional, Tuple

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .apple_widgets import DARK_TOKENS, LIGHT_TOKENS, AppleIconBadge
from .dwm import apply_window_dwm_style, is_system_dark_mode
from .icons import load_svg_icon
from .version import APP_DISPLAY_NAME, APP_VERSION, GITHUB_LATEST_API, GITHUB_RELEASES_URL


@dataclass
class ReleaseInfo:
    tag_name: str
    html_url: str
    notes: str


def parse_semver(version_str: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", version_str or "")
    if not nums:
        return (0, 0, 0)
    parts = [int(n) for n in nums[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer_version(latest_tag: str, current_version: str = APP_VERSION) -> bool:
    return parse_semver(latest_tag) > parse_semver(current_version)


class UpdateCheckWorker(QThread):
    """Background worker querying GitHub Releases latest endpoint (non-blocking)."""

    update_available = Signal(object, bool)
    up_to_date = Signal(str, bool)
    check_failed = Signal(str, bool)

    def __init__(self, manual: bool = False, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.manual = manual

    def run(self) -> None:
        req = urllib.request.Request(
            GITHUB_LATEST_API,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"QuickConvert/{APP_VERSION}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                self.up_to_date.emit(f"v{APP_VERSION}", self.manual)
            else:
                self.check_failed.emit(f"GitHub API 回應狀態碼 {exc.code}（可能暫時達到存取上限）", self.manual)
            return
        except Exception as exc:
            self.check_failed.emit(f"無法連線至 GitHub：{exc}", self.manual)
            return

        tag = str(data.get("tag_name") or "").strip()
        url = str(data.get("html_url") or GITHUB_RELEASES_URL).strip()
        notes = str(data.get("body") or "此版本包含功能優化與問題修正。").strip()

        if not tag:
            self.up_to_date.emit(f"v{APP_VERSION}", self.manual)
            return

        if is_newer_version(tag, APP_VERSION):
            self.update_available.emit(ReleaseInfo(tag_name=tag, html_url=url, notes=notes), self.manual)
        else:
            self.up_to_date.emit(tag, self.manual)


class UpdateDialog(QDialog):
    """Apple HIG non-forced update sheet with 4 explicit user choices."""

    ACTION_UPDATE = "update"
    ACTION_LATER = "later"
    ACTION_SKIP = "skip"
    ACTION_DISABLE = "disable"

    def __init__(self, release: ReleaseInfo, parent=None) -> None:
        super().__init__(parent)
        self.release = release
        self.chosen_action = self.ACTION_LATER
        self.tokens = DARK_TOKENS if is_system_dark_mode() else LIGHT_TOKENS
        t = self.tokens

        self.setWindowTitle(f"發現新版本 - {APP_DISPLAY_NAME}")
        self.setModal(True)
        self.setMinimumWidth(500)
        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: {t.bg_window};
                color: {t.label};
                font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
                font-size: 13px;
            }}
            QLabel {{ color: {t.label}; }}
            QPlainTextEdit {{
                background-color: {t.bg_cell};
                color: {t.label_secondary};
                border: 1px solid {t.border_hairline};
                border-radius: 10px;
                padding: 10px;
                font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
            }}
            QPushButton#ProminentBtn {{
                background-color: {t.accent_fill};
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 8px 16px;
                font-weight: 600;
            }}
            QPushButton#ProminentBtn:hover {{ background-color: {t.accent_fill_hover}; }}
            QPushButton#SecondaryBtn {{
                background-color: {t.bg_elevated};
                color: {t.label};
                border: 1px solid {t.border_hairline};
                border-radius: 8px;
                padding: 7px 12px;
            }}
            QPushButton#SecondaryBtn:hover {{
                background-color: {t.bg_hover};
                border-color: {t.accent};
            }}
            """
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(AppleIconBadge("circle-arrow-up", t.accent, size=34, icon_size=18))

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t1 = QLabel(f"有可用的新版本：{release.tag_name}")
        t1.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {t.label};")
        t2 = QLabel(f"目前版本 v{APP_VERSION}  →  最新版本 {release.tag_name}")
        t2.setStyleSheet(f"font-size: 12px; color: {t.label_secondary};")
        title_col.addWidget(t1)
        title_col.addWidget(t2)
        hdr.addLayout(title_col, 1)
        lay.addLayout(hdr)

        notes_box = QPlainTextEdit()
        notes_box.setReadOnly(True)
        notes_box.setPlainText(release.notes)
        notes_box.setFixedHeight(140)
        lay.addWidget(notes_box)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_disable = QPushButton("關閉自動檢查")
        btn_disable.setObjectName("SecondaryBtn")
        btn_disable.setIcon(load_svg_icon("bell-off", "#8E8E93", 14))
        btn_disable.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_disable.clicked.connect(lambda: self._finish(self.ACTION_DISABLE))

        btn_skip = QPushButton("略過此版本")
        btn_skip.setObjectName("SecondaryBtn")
        btn_skip.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_skip.clicked.connect(lambda: self._finish(self.ACTION_SKIP))

        btn_later = QPushButton("稍後提醒")
        btn_later.setObjectName("SecondaryBtn")
        btn_later.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_later.clicked.connect(lambda: self._finish(self.ACTION_LATER))

        btn_update = QPushButton("前往更新 / 下載新版")
        btn_update.setObjectName("ProminentBtn")
        btn_update.setIcon(load_svg_icon("external-link", "#FFFFFF", 14))
        btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_update.clicked.connect(lambda: self._finish(self.ACTION_UPDATE))

        btn_row.addWidget(btn_disable)
        btn_row.addWidget(btn_skip)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_later)
        btn_row.addWidget(btn_update)
        lay.addLayout(btn_row)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_window_dwm_style(int(self.winId()), dark=self.tokens.dark, rounded=True)

    def _finish(self, action: str) -> None:
        self.chosen_action = action
        if action == self.ACTION_UPDATE:
            webbrowser.open(self.release.html_url or GITHUB_RELEASES_URL)
        self.accept()
