"""Generate crisp multi-resolution ICO and MSIX PNG logos from official Lucide SVG."""
from pathlib import Path
import sys
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath
from PySide6.QtSvg import QSvgRenderer
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ICONS_DIR = ASSETS / "icons"


def render_app_badge(size: int) -> Image.Image:
    """Render a crisp Windows 11 Fluent rounded-square badge with Lucide refresh-cw icon."""
    img = QImage(size, size, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    margin = size * 0.06
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    radius = size * 0.22

    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)

    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#2563EB"))
    grad.setColorAt(0.55, QColor("#0EA5E9"))
    grad.setColorAt(1.0, QColor("#06B6D4"))
    painter.fillPath(path, grad)

    # Subtle inner highlight border
    painter.setPen(QColor(255, 255, 255, 48))
    painter.drawPath(path)

    # Render Lucide refresh-cw.svg in crisp white
    svg_path = ICONS_DIR / "refresh-cw.svg"
    svg_text = svg_path.read_text(encoding="utf-8")
    svg_text = svg_text.replace('stroke="currentColor"', 'stroke="#FFFFFF"')
    svg_text = svg_text.replace('stroke-width="2"', 'stroke-width="2.3"')
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))

    pad = size * 0.24
    icon_rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    renderer.render(painter, icon_rect)
    painter.end()

    ptr = img.constBits()
    pil_img = Image.frombytes("RGBA", (size, size), bytes(ptr), "raw", "RGBA")
    return pil_img


def main() -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [render_app_badge(s) for s in sizes]
    ico_path = ASSETS / "app_icon.ico"
    frames[-1].save(
        ico_path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=frames[:-1],
    )
    print(f"Generated {ico_path}")

    # Also generate MSIX package required PNG logos
    msix_dir = ASSETS / "msix"
    msix_dir.mkdir(parents=True, exist_ok=True)
    for name, sz in [
        ("StoreLogo.png", 50),
        ("Square44x44Logo.png", 44),
        ("Square150x150Logo.png", 150),
    ]:
        render_app_badge(sz).save(msix_dir / name, format="PNG")
    print(f"Generated MSIX logos in {msix_dir}")


if __name__ == "__main__":
    main()
