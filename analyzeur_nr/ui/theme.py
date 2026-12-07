"""Thème clair (blanc et vert) et police de l'application."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QStandardPaths, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

# Couleurs
WHITE = "#FFFFFF"
PAGE = "#F6F9F7"          # fond des pages, très légèrement vert
GREEN = "#16A34A"         # vert principal
GREEN_DARK = "#15803D"
GREEN_SOFT = "#DCFCE7"    # sélection, badges
GREEN_TINT = "#F0FDF4"
TEXT = "#1F2933"
MUTED = "#6B7280"
BORDER = "#E3E9E5"
GRID = "#EEF2EF"

# Polices modernes, par ordre de préférence (Segoe UI Variable : Windows 11)
FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Roboto"]
FONT_SIZE = 10


def pick_font_family() -> str | None:
    available = set(QFontDatabase.families())
    return next((f for f in FONT_FAMILIES if f in available), None)


STYLE = f"""
* {{ color: {TEXT}; }}
QMainWindow, QWidget#page {{ background: {PAGE}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: {PAGE}; border: none; }}

QToolBar {{ background: {WHITE}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px 10px; spacing: 6px; }}
QToolBar QToolButton {{ padding: 6px 12px; border-radius: 8px; font-weight: 600; }}
QToolBar QToolButton:hover {{ background: {GREEN_TINT}; color: {GREEN_DARK}; }}
QToolBar QToolButton:disabled {{ color: #B0B8B3; }}
QLabel#brand {{ color: {GREEN}; font-size: 15pt; font-weight: 700; padding: 0 14px 0 4px; }}

QFrame#sidebar {{ background: {WHITE}; border: none; border-right: 1px solid {BORDER}; }}
QListWidget#nav {{ background: {WHITE}; border: none; padding: 4px 8px; outline: 0; }}
QFrame#releveCard {{ background: {GREEN_TINT}; border: 1px solid {GREEN_SOFT}; border-radius: 12px; }}
QLabel#releveNr {{ font-size: 12pt; font-weight: 700; color: {GREEN_DARK}; }}
QLabel#releveInfo {{ color: {MUTED}; font-size: 9pt; }}
QLabel#releveDays {{ background: {GREEN}; color: {WHITE}; border-radius: 10px; padding: 2px 10px;
                    font-size: 9pt; font-weight: 600; }}
QPushButton#closeReleve {{ background: transparent; border: none; color: {MUTED}; padding: 6px 10px; }}
QPushButton#closeReleve:hover {{ color: #DC2626; background: #FEF2F2; border-radius: 8px; }}

QPushButton#primary {{ background: {GREEN}; border: none; color: {WHITE}; font-weight: 600;
                       font-size: 11pt; border-radius: 10px; padding: 10px 26px; }}
QPushButton#primary:hover {{ background: {GREEN_DARK}; color: {WHITE}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid {BORDER}; border-radius: 8px;
                     padding: 7px 10px; color: {GREEN_DARK}; font-weight: 600; }}
QPushButton#ghost:hover {{ background: {GREEN_TINT}; border-color: {GREEN}; }}

QLabel#heroTitle {{ font-size: 24pt; font-weight: 700; }}
QLabel#heroSubtitle {{ color: {MUTED}; font-size: 11pt; }}
QFrame#dropZone {{ background: {WHITE}; border: 2px dashed #B7DFC5; border-radius: 18px; }}
QFrame#dropZone[active="true"] {{ background: {GREEN_TINT}; border-color: {GREEN}; }}
QLabel#dropTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#chipOk {{ background: {GREEN_SOFT}; color: {GREEN_DARK}; border-radius: 11px; padding: 3px 12px;
                 font-weight: 600; font-size: 9pt; }}
QLabel#chipSoon {{ background: {WHITE}; color: {MUTED}; border: 1px solid {BORDER}; border-radius: 11px;
                   padding: 3px 12px; font-size: 9pt; }}
QListWidget#nav::item {{ padding: 9px 12px; border-radius: 8px; margin: 1px 0; }}
QListWidget#nav::item:hover {{ background: {GREEN_TINT}; }}
QListWidget#nav::item:selected {{ background: {GREEN_SOFT}; color: {GREEN_DARK}; font-weight: 600; }}
QListWidget#nav::item:disabled {{ color: {MUTED}; background: transparent; }}

QLabel#title {{ font-size: 17pt; font-weight: 700; }}
QLabel#subtitle {{ color: {MUTED}; }}
QLabel#badge {{ background: {GREEN_SOFT}; color: {GREEN_DARK}; border-radius: 10px; padding: 2px 10px;
               font-weight: 600; }}
QLabel#placeholder {{ color: {MUTED}; font-size: 12pt; }}
QLabel#message {{ color: {MUTED}; font-style: italic; padding: 18px; }}

QFrame#card {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLabel#cardTitle {{ font-size: 11pt; font-weight: 700; }}
QLabel#tileLabel {{ color: {MUTED}; font-size: 9pt; }}
QLabel#tileValue {{ font-size: 16pt; font-weight: 700; color: {GREEN_DARK}; }}

QPushButton {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 8px; padding: 5px 14px; }}
QPushButton:hover {{ border-color: {GREEN}; color: {GREEN_DARK}; }}
QPushButton:checked {{ background: {GREEN}; border-color: {GREEN}; color: {WHITE}; font-weight: 600; }}
QPushButton:disabled {{ background: {PAGE}; border-color: {GRID}; color: #B8C0BB; }}
QPushButton#link {{ border: none; color: {GREEN_DARK}; font-weight: 600; padding: 4px 6px; }}

QComboBox {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px 10px; min-width: 120px; }}
QComboBox:hover, QDateEdit:hover {{ border-color: {GREEN}; }}
QDateEdit {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px 10px; }}
QDateEdit::drop-down {{ border: none; width: 26px; }}
QDateEdit::down-arrow {{ image: url(__CHEVRON__); width: 10px; height: 6px; }}
QCalendarWidget QWidget {{ alternate-background-color: {GREEN_TINT}; }}
QCalendarWidget QToolButton {{ color: {TEXT}; font-weight: 600; padding: 4px 8px; border-radius: 6px; }}
QCalendarWidget QToolButton:hover {{ background: {GREEN_TINT}; }}
QCalendarWidget #qt_calendar_navigationbar {{ background: {WHITE}; border-bottom: 1px solid {BORDER}; }}
QCalendarWidget QAbstractItemView {{ selection-background-color: {GREEN}; selection-color: {WHITE}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(__CHEVRON__); width: 10px; height: 6px; }}
QComboBox QAbstractItemView {{ background: {WHITE}; border: 1px solid {BORDER};
                               selection-background-color: {GREEN_SOFT}; selection-color: {GREEN_DARK}; }}

QTabBar::tab {{ background: transparent; padding: 7px 14px; margin-right: 2px; color: {MUTED};
                border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {GREEN_DARK}; }}
QTabBar::tab:selected {{ color: {GREEN_DARK}; border-bottom: 2px solid {GREEN}; font-weight: 600; }}

QTableView {{ background: {WHITE}; border: 1px solid {BORDER}; border-radius: 10px;
              gridline-color: {GRID}; alternate-background-color: {GREEN_TINT};
              selection-background-color: {GREEN_SOFT}; selection-color: {TEXT}; }}
QHeaderView::section {{ background: {WHITE}; color: {MUTED}; font-weight: 600; border: none;
                        border-bottom: 1px solid {BORDER}; padding: 7px; }}
QTableCornerButton::section {{ background: {WHITE}; border: none; }}

QProgressBar {{ background: {GRID}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ border-radius: 4px; background: {GREEN}; }}

QStatusBar {{ background: {WHITE}; border-top: 1px solid {BORDER}; color: {MUTED}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #CBD5CF; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {GREEN}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #CBD5CF; border-radius: 4px; min-width: 30px; }}
QToolTip {{ background: {WHITE}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px; }}
"""


def apply_theme(app: QApplication) -> None:
    """Thème clair imposé, même si Windows est en mode sombre."""
    app.setStyle("Fusion")
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:  # Qt < 6.8
        pass

    pal = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, PAGE), (QPalette.ColorRole.Base, WHITE),
        (QPalette.ColorRole.AlternateBase, GREEN_TINT), (QPalette.ColorRole.Button, WHITE),
        (QPalette.ColorRole.Text, TEXT), (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.ButtonText, TEXT), (QPalette.ColorRole.Highlight, GREEN),
        (QPalette.ColorRole.HighlightedText, WHITE), (QPalette.ColorRole.ToolTipBase, WHITE),
        (QPalette.ColorRole.ToolTipText, TEXT), (QPalette.ColorRole.PlaceholderText, MUTED),
    ):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)

    family = pick_font_family()
    font = QFont(family) if family else app.font()
    font.setPointSize(FONT_SIZE)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyleSheet(STYLE.replace("__CHEVRON__", _chevron_path()))


def _chevron_path() -> str:
    """Flèche des listes déroulantes, dessinée une fois dans le dossier temporaire."""
    path = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation))
    path = path / "analyseur_nr_chevron.png"
    if not path.exists():
        pix = QPixmap(40, 24)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(GREEN_DARK), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(5, 5), QPointF(20, 19), QPointF(35, 5)])
        p.end()
        pix.save(str(path), "PNG")
    return path.as_posix()
