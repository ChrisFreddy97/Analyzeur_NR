"""Logo de l'application, dessiné par le code : widget, icône de fenêtre et fichier .ico de l'exécutable.

    python -m analyzeur_nr.ui.icon <fichier.ico>    # écrit l'icône (utilisé par build.ps1)
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import theme

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def paint_logo(p: QPainter, r: QRectF) -> None:
    """Carré vert arrondi avec une courbe de mesure blanche."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(r.topLeft(), r.bottomRight())
    grad.setColorAt(0, QColor("#22C55E"))
    grad.setColorAt(1, QColor(theme.GREEN_DARK))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(r, r.width() * 0.26, r.width() * 0.26)
    x0, y0, w, h = r.x(), r.y(), r.width(), r.height()

    def pt(fx: float, fy: float) -> QPointF:
        return QPointF(x0 + w * fx, y0 + h * fy)

    path = QPainterPath(pt(0.18, 0.62))
    path.cubicTo(pt(0.32, 0.62), pt(0.34, 0.30), pt(0.48, 0.32))
    path.cubicTo(pt(0.60, 0.34), pt(0.60, 0.70), pt(0.72, 0.66))
    path.cubicTo(pt(0.78, 0.64), pt(0.80, 0.50), pt(0.84, 0.46))
    # Trait un peu plus épais aux petites tailles (barre des tâches), pour rester lisible
    width = w * (0.09 if w <= 24 else 0.07)
    p.setPen(QPen(QColor(theme.WHITE), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(theme.WHITE))
    p.drawEllipse(pt(0.84, 0.46), w * 0.06, w * 0.06)


def logo_image(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    paint_logo(p, QRectF(0, 0, size, size))
    p.end()
    return img


def app_icon() -> QIcon:
    """Icône de la fenêtre et de la barre des tâches, à toutes les tailles utiles."""
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(logo_image(size)))
    return icon


def _png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(data)


def save_ico(path: str | Path) -> None:
    """Fichier .ico à plusieurs tailles (images PNG), pour l'exécutable Windows."""
    images = [(s, _png_bytes(logo_image(s))) for s in ICON_SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size        # 0 signifie 256 dans le format ICO
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        blobs += png
        offset += len(png)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(header + entries + blobs)


class Logo(QWidget):
    """Le logo, en widget (barre d'outils, page d'accueil)."""

    def __init__(self, size: int = 64, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:  # noqa: N802 (API Qt)
        p = QPainter(self)
        paint_logo(p, QRectF(self.rect()))
        p.end()


if __name__ == "__main__":
    save_ico(sys.argv[1] if len(sys.argv) > 1 else "logo.ico")
