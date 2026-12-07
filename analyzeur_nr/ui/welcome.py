"""Page d'accueil, affichée tant qu'aucune relève n'est ouverte : import au centre de la fenêtre."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from .. import APP_NAME, __version__
from . import theme
from .icon import Logo


class FolderIcon(QWidget):
    """Icône de dossier avec une flèche vers le haut (import)."""

    def __init__(self, size: int = 56, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.GREEN_SOFT))
        p.drawEllipse(QRectF(0, 0, w, h))
        # Dossier
        green = QColor(theme.GREEN)
        p.setPen(QPen(green, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(theme.WHITE))
        folder = QPainterPath(QPointF(w * 0.24, h * 0.34))
        folder.lineTo(w * 0.42, h * 0.34)
        folder.lineTo(w * 0.47, h * 0.40)
        folder.lineTo(w * 0.76, h * 0.40)
        folder.lineTo(w * 0.76, h * 0.70)
        folder.lineTo(w * 0.24, h * 0.70)
        folder.closeSubpath()
        p.drawPath(folder)
        # Flèche
        p.drawLine(QPointF(w * 0.50, h * 0.63), QPointF(w * 0.50, h * 0.48))
        p.drawPolyline([QPointF(w * 0.44, h * 0.53), QPointF(w * 0.50, h * 0.47), QPointF(w * 0.56, h * 0.53)])
        p.end()


class DropZone(QFrame):
    """Zone en pointillés : glisser un dossier ou cliquer sur « Importer un dossier »."""

    import_clicked = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setProperty("active", False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 30, 32, 28)
        lay.setSpacing(10)
        icon_row = QHBoxLayout()
        icon_row.addStretch()
        icon_row.addWidget(FolderIcon())
        icon_row.addStretch()
        lay.addLayout(icon_row)

        title = QLabel("Glissez le dossier d'une relève ici")
        title.setObjectName("dropTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        hint = QLabel("ou")
        hint.setObjectName("subtitle")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(hint)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.button = QPushButton("Importer un dossier")
        self.button.setObjectName("primary")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self.import_clicked)
        btn_row.addWidget(self.button)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self.fmt = QLabel()
        self.fmt.setObjectName("subtitle")
        self.fmt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fmt.setWordWrap(True)
        lay.addSpacing(4)
        lay.addWidget(self.fmt)
        self.set_kind("V2")

    def set_kind(self, kind: str) -> None:
        """Rappel du nom attendu pour le dossier, selon le type de relève coché."""
        self.fmt.setText(NAMING[kind])

    def set_active(self, active: bool) -> None:
        """Mise en valeur pendant qu'un dossier est glissé au-dessus de la fenêtre."""
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)


NAMING = {
    "V2": ("Dossier <b>NR&lt;numéro&gt;_&lt;jjMMaa&gt;_&lt;jjMMaa&gt;</b> (ex. <b>NR12_010526_080526</b>) "
           "copié depuis <b>Documents/NanoConnect</b> du téléphone · Ctrl+O"),
    "V1": ("Dossier nommé <b>NR suivi du numéro du NR, sans date</b> (ex. <b>NR12</b>), contenant les "
           "sous-dossiers ENERGIE, EVENT, FONC, INT, RECHARGE, SERIAL, SOLDE, TENS · Ctrl+O<br>"
           "<span style='color:#B45309'>Renommez le dossier avant l'import s'il ne porte pas ce nom.</span>"),
}
KIND_TIPS = {
    "V2": "Relève V2 : dossier NR<numéro>_<jjMMaa>_<jjMMaa> créé par NanoConnect",
    "V1": "Relève V1 : dossier NR<numéro> (ex. NR12) avec les sous-dossiers ENERGIE, EVENT, SOLDE, TENS…",
}


def _chip(text: str, ok: bool) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("chipOk" if ok else "chipSoon")
    return lbl


class WelcomePage(QWidget):
    """Accueil : logo, zone d'import au centre, types de relève pris en charge."""

    import_clicked = Signal()
    kind_changed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.kind = "V2"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(2)

        col_w = QWidget()
        col_w.setMaximumWidth(600)
        col_w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        col = QVBoxLayout(col_w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)

        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(Logo())
        logo_row.addStretch()
        col.addLayout(logo_row)

        title = QLabel(APP_NAME)
        title.setObjectName("heroTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(title)
        sub = QLabel("Analyse technique et commerciale des relèves NanoConnect")
        sub.setObjectName("heroSubtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(sub)
        col.addSpacing(10)

        # Type de relève à cocher avant l'import (V2 ou V1)
        kind_row = QHBoxLayout()
        kind_row.setSpacing(6)
        kind_row.addStretch()
        lbl = QLabel("Type de relève")
        lbl.setStyleSheet("font-weight: 600;")
        kind_row.addWidget(lbl)
        kind_row.addSpacing(6)
        self.kind_group = QButtonGroup(self)
        self.kind_buttons: dict[str, QPushButton] = {}
        for k in ("V2", "V1"):
            b = QPushButton(f"Relève {k}")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumWidth(110)
            b.setToolTip(KIND_TIPS[k])
            self.kind_group.addButton(b)
            self.kind_buttons[k] = b
            kind_row.addWidget(b)
            b.clicked.connect(lambda _=False, k=k: self.set_kind(k, emit=True))
        kind_row.addStretch()
        col.addLayout(kind_row)

        self.drop = DropZone()
        self.drop.import_clicked.connect(self.import_clicked)
        col.addWidget(self.drop)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addStretch()
        chips.addWidget(_chip("✓  Relèves V2", True))
        chips.addWidget(_chip("✓  Relèves V1", True))
        chips.addWidget(_chip("Relèves CPF · bientôt", False))
        chips.addStretch()
        col.addLayout(chips)

        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(col_w, 1)
        row.addStretch()
        outer.addLayout(row)
        outer.addStretch(3)

        version = QLabel(f"Version {__version__}")
        version.setObjectName("heroSubtitle")
        version.setStyleSheet("font-size: 9pt;")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(version)
        self.set_kind("V2")

    def set_kind(self, kind: str, emit: bool = False) -> None:
        self.kind = kind if kind in NAMING else "V2"
        self.kind_buttons[self.kind].setChecked(True)
        self.drop.set_kind(self.kind)
        if emit:
            self.kind_changed.emit(self.kind)

    def paintEvent(self, _event) -> None:  # noqa: N802
        """Fond de page avec un léger halo vert en haut."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.PAGE))
        r = self.rect()
        halo = QRadialGradient(QPointF(r.center().x(), r.top() + r.height() * 0.18), max(r.width(), 400) * 0.55)
        halo.setColorAt(0, QColor(34, 197, 94, 40))
        halo.setColorAt(1, QColor(34, 197, 94, 0))
        p.fillRect(r, halo)
        p.end()

