"""Apple HIG-inspired PySide6 components & semantic light/dark color tokens.

Tokens follow apple-design/references/tokens.md (verified >=4.5:1 text contrast in both modes).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .icons import load_svg_pixmap


@dataclass(frozen=True)
class ThemeTokens:
    dark: bool
    bg_window: str
    bg_sidebar: str
    bg_cell: str
    bg_elevated: str
    bg_hover: str
    separator: str
    border_hairline: str
    label: str
    label_secondary: str
    label_tertiary: str
    accent: str
    accent_fill: str
    accent_fill_hover: str
    accent_text: str
    green: str
    red_fill: str
    red_text: str
    switch_off: str
    segment_track: str
    segment_selected: str
    segment_selected_text: str
    input_bg: str


DARK_TOKENS = ThemeTokens(
    dark=True,
    bg_window="#0D0D0F",
    bg_sidebar="#161618",
    bg_cell="#1C1C1E",
    bg_elevated="#2C2C2E",
    bg_hover="#252528",
    separator="rgba(84, 84, 88, 0.55)",
    border_hairline="rgba(255, 255, 255, 0.08)",
    label="#FFFFFF",
    label_secondary="rgba(235, 235, 245, 0.65)",
    label_tertiary="rgba(235, 235, 245, 0.36)",
    accent="#0A84FF",
    accent_fill="#0974DF",
    accent_fill_hover="#1A84EE",
    accent_text="#3F9EFF",
    green="#30D158",
    red_fill="#D83B31",
    red_text="#FF453A",
    switch_off="#39393D",
    segment_track="rgba(118, 118, 128, 0.24)",
    segment_selected="#636366",
    segment_selected_text="#FFFFFF",
    input_bg="#242426",
)

LIGHT_TOKENS = ThemeTokens(
    dark=False,
    bg_window="#F2F2F7",
    bg_sidebar="#E8E8ED",
    bg_cell="#FFFFFF",
    bg_elevated="#F2F2F7",
    bg_hover="#EBEBF0",
    separator="rgba(60, 60, 67, 0.20)",
    border_hairline="rgba(60, 60, 67, 0.12)",
    label="#000000",
    label_secondary="rgba(60, 60, 67, 0.73)",
    label_tertiary="rgba(60, 60, 67, 0.35)",
    accent="#007AFF",
    accent_fill="#0071EC",
    accent_fill_hover="#0063CF",
    accent_text="#0062CE",
    green="#34C759",
    red_fill="#DE332A",
    red_text="#DE332A",
    switch_off="#E9E9EB",
    segment_track="rgba(118, 118, 128, 0.14)",
    segment_selected="#FFFFFF",
    segment_selected_text="#000000",
    input_bg="#F2F2F7",
)

# macOS System Settings-style category squircle colors (Apple HIG system palette)
CATEGORY_BADGE_COLORS = {
    "word": "#0088FF",   # Apple Blue
    "pdf": "#FF3B30",    # Apple Red
    "excel": "#30D158",  # Apple Green
    "ppt": "#FF9500",    # Apple Orange
    "image": "#AF52DE",  # Apple Purple
    "video": "#5856D6",  # Apple Indigo
    "audio": "#FF2D55",  # Apple Pink
}


class AppleIconBadge(QLabel):
    """28x28 Apple System Settings rounded squircle icon badge."""

    def __init__(self, icon_name: str, bg_hex: str, size: int = 28, icon_size: int = 16, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        radius = max(6, int(size * 0.25))
        self.setStyleSheet(
            f"background-color: {bg_hex}; border-radius: {radius}px; border: none;"
        )
        self.setPixmap(load_svg_pixmap(icon_name, "#FFFFFF", icon_size))


class AppleToggleSwitch(QAbstractButton):
    """Smooth animated macOS/iOS-style pill toggle switch (42x24px)."""

    def __init__(self, tokens: ThemeTokens, checked: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.tokens = tokens
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(42, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"thumb_pos", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate_to_state)

    def _get_pos(self) -> float:
        return self._pos

    def _set_pos(self, value: float) -> None:
        self._pos = value
        self.update()

    thumb_pos = Property(float, _get_pos, _set_pos)

    def _animate_to_state(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def sizeHint(self) -> QSize:
        return QSize(42, 24)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        track_rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        r = (h - 1.0) / 2.0

        # Interpolate track color smoothly between switch_off and green
        c_off = QColor(self.tokens.switch_off)
        c_on = QColor(self.tokens.green)
        t = max(0.0, min(1.0, self._pos))
        bg = QColor(
            int(c_off.red() + (c_on.red() - c_off.red()) * t),
            int(c_off.green() + (c_on.green() - c_off.green()) * t),
            int(c_off.blue() + (c_on.blue() - c_off.blue()) * t),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(track_rect, r, r)

        # Keyboard focus ring (Apple HIG Lens 1 accessibility)
        if self.hasFocus():
            pen = QPen(QColor(self.tokens.accent), 2.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track_rect.adjusted(1, 1, -1, -1), r - 1, r - 1)

        # White circular thumb
        margin = 2.5
        thumb_d = h - margin * 2
        x = margin + t * (w - thumb_d - margin * 2)
        thumb_rect = QRectF(x, margin, thumb_d, thumb_d)

        # Subtle thumb shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 50))
        p.drawEllipse(thumb_rect.translated(0, 1))

        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(thumb_rect)
        p.end()


class AppleSegmentedControl(QFrame):
    """Apple HIG segmented control for choosing between mutually exclusive modes."""

    changed = Signal(int)

    def __init__(self, options: List[str], tokens: ThemeTokens, selected_index: int = 0, parent=None) -> None:
        super().__init__(parent)
        self.tokens = tokens
        self._index = selected_index
        self._buttons: List[QPushButton] = []

        self.setStyleSheet(
            f"QFrame {{ background-color: {tokens.segment_track}; border-radius: 9px; border: none; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(3)

        for idx, text in enumerate(options):
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(28)
            btn.clicked.connect(lambda _=False, i=idx: self.set_current_index(i))
            self._buttons.append(btn)
            lay.addWidget(btn, 1)

        self._apply_styles()

    def current_index(self) -> int:
        return self._index

    def set_current_index(self, idx: int) -> None:
        if idx == self._index:
            return
        self._index = idx
        self._apply_styles()
        self.changed.emit(idx)

    def _apply_styles(self) -> None:
        t = self.tokens
        for i, btn in enumerate(self._buttons):
            if i == self._index:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {t.segment_selected}; color: {t.segment_selected_text}; "
                    "border: none; border-radius: 7px; padding: 5px 12px; font-weight: 600; font-size: 12.5px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: transparent; color: {t.label_secondary}; "
                    "border: none; border-radius: 7px; padding: 5px 12px; font-weight: 500; font-size: 12.5px; }"
                    f"QPushButton:hover {{ color: {t.label}; }}"
                )


class AppleGroupedCard(QFrame):
    """Apple System Settings inset grouped container with 1px hairline dividers between rows."""

    def __init__(self, tokens: ThemeTokens, parent=None) -> None:
        super().__init__(parent)
        self.tokens = tokens
        self._row_count = 0
        self.setObjectName("GroupedCard")
        self.setStyleSheet(
            f"#GroupedCard {{ background-color: {tokens.bg_cell}; "
            f"border: 1px solid {tokens.border_hairline}; border-radius: 12px; }}"
        )
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def add_row(self, widget: QWidget, indent_divider: int = 16) -> None:
        if self._row_count > 0:
            sep_wrap = QWidget()
            sep_wrap.setStyleSheet("background: transparent;")
            sep_lay = QHBoxLayout(sep_wrap)
            sep_lay.setContentsMargins(indent_divider, 0, 0, 0)
            sep_lay.setSpacing(0)
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background-color: {self.tokens.separator}; border: none;")
            sep_lay.addWidget(line)
            self._layout.addWidget(sep_wrap)
        self._layout.addWidget(widget)
        self._row_count += 1


class SidebarNavButton(QPushButton):
    """Clean macOS Settings sidebar navigation item."""

    def __init__(self, label: str, icon_name: str, badge_color: str, tokens: ThemeTokens, parent=None) -> None:
        super().__init__(parent)
        self.tokens = tokens
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(10)

        badge = AppleIconBadge(icon_name, badge_color, size=24, icon_size=14)
        lay.addWidget(badge)

        self.text_lbl = QLabel(label)
        self.text_lbl.setStyleSheet(f"color: {tokens.label}; font-size: 13px; font-weight: 500; background: transparent;")
        lay.addWidget(self.text_lbl, 1)

        self._apply_style()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self._apply_style()

    def _apply_style(self) -> None:
        t = self.tokens
        if self._selected:
            bg = "rgba(10, 132, 255, 0.22)" if t.dark else "rgba(0, 122, 255, 0.14)"
            txt_color = "#FFFFFF" if t.dark else t.accent_text
            self.setStyleSheet(f"QPushButton {{ background-color: {bg}; border: none; border-radius: 8px; }}")
            self.text_lbl.setStyleSheet(f"color: {txt_color}; font-size: 13px; font-weight: 600; background: transparent;")
        else:
            self.setStyleSheet(
                "QPushButton { background-color: transparent; border: none; border-radius: 8px; }"
                f"QPushButton:hover {{ background-color: {t.bg_hover}; }}"
            )
            self.text_lbl.setStyleSheet(f"color: {t.label}; font-size: 13px; font-weight: 500; background: transparent;")
