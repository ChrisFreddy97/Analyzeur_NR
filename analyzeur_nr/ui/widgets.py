"""Composants communs des vues d'analyse : cartes, tuiles de statistiques, messages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QVBoxLayout,
    QWidget,
)


class Card(QFrame):
    """Carte blanche à coins arrondis, avec un titre facultatif."""

    def __init__(self, title: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(22, 163, 74, 22))
        self.setGraphicsEffect(shadow)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 14, 18, 16)
        self.body.setSpacing(10)
        self.header = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        self.header.addWidget(self.title)
        self.header.addStretch()
        self.body.addLayout(self.header)
        self.title.setVisible(bool(title))

    def set_title(self, title: str) -> None:
        self.title.setText(title)
        self.title.setVisible(bool(title))


class StatTile(QFrame):
    """Petite carte : libellé en gris, valeur en grand."""

    def __init__(self, label: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.lbl = QLabel(label)
        self.lbl.setObjectName("tileLabel")
        self.value = QLabel("--")
        self.value.setObjectName("tileValue")
        self.hint = QLabel()
        self.hint.setObjectName("tileLabel")
        self.hint.hide()
        lay.addWidget(self.lbl)
        lay.addWidget(self.value)
        lay.addWidget(self.hint)
        lay.addStretch()

    def set(self, value: str, hint: str = "", color: str | None = None) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(f"color: {color};" if color else "")
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))


def message_label(text: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("message")
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setWordWrap(True)
    return lbl


def progress_bar(color: str) -> QProgressBar:
    bar = QProgressBar()
    bar.setRange(0, 1000)
    bar.setTextVisible(False)
    bar.setFixedHeight(8)
    bar.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; border-radius: 4px; }}")
    return bar


def colored(text: str, color: str, bold: bool = True) -> str:
    weight = "font-weight:600;" if bold else ""
    return f"<span style='color:{color};{weight}'>{text}</span>"


def scroll_page(content: QWidget) -> QScrollArea:
    """Page défilante qui contient ``content``."""
    content.setObjectName("page")
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(content)
    return area


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def tile_row(*tiles: StatTile) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(12)
    for t in tiles:
        row.addWidget(t, 1)
    return row
