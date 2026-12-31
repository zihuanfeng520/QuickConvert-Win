"""Crisp open-source Lucide SVG icon renderer (zero Unicode emojis)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .config import get_resource_dir


def _icons_dir() -> Path:
    return get_resource_dir() / "assets" / "icons"


@lru_cache(maxsize=128)
def load_svg_pixmap(name: str, color: str = "#E8ECF5", size: int = 20) -> QPixmap:
    svg_path = _icons_dir() / f"{name}.svg"
    if not svg_path.exists():
        return QPixmap(size, size)

    svg_text = svg_path.read_text(encoding="utf-8")
    svg_text = svg_text.replace('stroke="currentColor"', f'stroke="{color}"')

    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    # Render at 2x for crisp HiDPI scaling
    px = QPixmap(size * 2, size * 2)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    px.setDevicePixelRatio(2.0)
    return px


def load_svg_icon(name: str, color: str = "#E8ECF5", size: int = 20) -> QIcon:
    return QIcon(load_svg_pixmap(name, color, size))
