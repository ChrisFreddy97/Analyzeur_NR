"""Vue « Énergie horaire » : courbes heure par heure des clients sur 7 jours au plus."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QDateEdit, QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from ..v2 import horaire
from ..v2.constants import CLIENTS
from ..v2.details import SUM
from ..v2.horaire import HourlyData, Mode
from ..v2.releve import ReleveV2
from . import theme
from .charts import HourlyChart, Series
from .widgets import Card, colored, message_label, scroll_page


def _qdate(d: date) -> QDate:
    return QDate(d.year, d.month, d.day)


def _pydate(q: QDate) -> date:
    return date(q.year(), q.month(), q.day())


class ClientChip(QPushButton):
    """Bouton à cocher d'un client, à la couleur de sa courbe."""

    def __init__(self, key: str, color: str, parent=None) -> None:
        super().__init__(parent)
        self.key = key
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QPushButton {{ border: 1.5px solid {color}; color: {color}; border-radius: 14px;"
            f" padding: 4px 12px; font-weight: 600; background: {theme.WHITE}; }}"
            f"QPushButton:checked {{ background: {color}; color: {theme.WHITE}; }}"
            f"QPushButton:disabled {{ border-color: {theme.BORDER}; color: #B0B8B3; }}"
        )


class HourlyView(QWidget):
    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.releve: ReleveV2 | None = None
        self.data: HourlyData | None = None
        self._busy = False

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 6, 12)
        lay.setSpacing(14)

        # Réglages : intervalle, clients, mode
        card = Card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(12)

        dates = QHBoxLayout()
        dates.setSpacing(8)
        self.btn_prev = QPushButton("‹  7 j")
        self.btn_prev.setToolTip("Reculer de 7 jours")
        self.btn_next = QPushButton("7 j  ›")
        self.btn_next.setToolTip("Avancer de 7 jours")
        self.ed_start = QDateEdit()
        self.ed_end = QDateEdit()
        for ed in (self.ed_start, self.ed_end):
            ed.setCalendarPopup(True)
            ed.setDisplayFormat("dd/MM/yyyy")
            ed.setMinimumWidth(130)
        dates.addWidget(self.btn_prev)
        dates.addWidget(QLabel("Du"))
        dates.addWidget(self.ed_start)
        dates.addWidget(QLabel("au"))
        dates.addWidget(self.ed_end)
        dates.addWidget(self.btn_next)
        hint = QLabel(f"{horaire.MAX_DAYS} jours au plus")
        hint.setObjectName("subtitle")
        dates.addSpacing(6)
        dates.addWidget(hint)
        dates.addStretch()
        grid.addWidget(QLabel("Intervalle"), 0, 0)
        grid.addLayout(dates, 0, 1)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.chips: list[ClientChip] = []
        for key in [*CLIENTS, SUM]:
            chip = ClientChip(key, horaire.COLORS[key])
            chip.toggled.connect(self._on_change)
            self.chips.append(chip)
            chips.addWidget(chip)
        chips.addStretch()
        grid.addWidget(QLabel("Clients"), 1, 0)
        grid.addLayout(chips, 1, 1)

        modes = QHBoxLayout()
        modes.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        for i, mode in enumerate(Mode):
            b = QPushButton(mode.value)
            b.setCheckable(True)
            b.setChecked(mode is Mode.HOURLY)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(mode.value) + 48)  # texte en gras si coché
            self.mode_group.addButton(b, i)
            modes.addWidget(b)
        modes.addStretch()
        self.mode_group.idClicked.connect(lambda _i: self._on_change())
        grid.addWidget(QLabel("Afficher"), 2, 0)
        grid.addLayout(modes, 2, 1)
        card.body.addLayout(grid)
        lay.addWidget(card)

        # Graphique
        self.card_chart = Card()
        self.chart = HourlyChart(unit="Wh")
        self.msg = message_label()
        self.chart_stack = QStackedWidget()
        self.chart_stack.addWidget(self.chart)
        self.chart_stack.addWidget(self.msg)
        self.card_chart.body.addWidget(self.chart_stack)
        lay.addWidget(self.card_chart)

        # Résumé par courbe
        self.card_stats = Card("Sur l'intervalle (conso. par heure)")
        self.stats = QGridLayout()
        self.stats.setHorizontalSpacing(28)
        self.stats.setVerticalSpacing(8)
        self.card_stats.body.addLayout(self.stats)
        lay.addWidget(self.card_stats)
        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(content))

        self.ed_start.dateChanged.connect(lambda _d: self._on_dates("start"))
        self.ed_end.dateChanged.connect(lambda _d: self._on_dates("end"))
        self.btn_prev.clicked.connect(lambda: self._shift(-horaire.MAX_DAYS))
        self.btn_next.clicked.connect(lambda: self._shift(horaire.MAX_DAYS))

    # ------------------------------------------------------------ Réglages
    def set_releve(self, releve: ReleveV2) -> None:
        """Nouvelle relève : 7 derniers jours, client 01 (ou le premier disponible)."""
        self.releve = releve
        available = horaire.available_clients(releve)
        self._busy = True
        lo, hi = horaire.bounds(releve)
        for ed in (self.ed_start, self.ed_end):
            ed.setDateRange(_qdate(lo), _qdate(hi))
        start, end = horaire.default_interval(releve)
        self.ed_start.setDate(_qdate(start))
        self.ed_end.setDate(_qdate(end))
        first = available[0] if available else None
        for chip in self.chips:
            if chip.key == SUM:
                chip.setText("∑ Tous les clients")
                chip.setToolTip("Somme de tous les clients qui ont un fichier d'énergie, cochés ou non")
                chip.setEnabled(len(available) > 1)
            else:
                forfait = releve.forfaits.get(chip.key)
                chip.setText(f"{chip.key} · {forfait}" if forfait and forfait != "Inconnu" else chip.key)
                chip.setEnabled(chip.key in available)
                chip.setToolTip("" if chip.key in available else "Pas de fichier d'énergie pour ce client")
            chip.setChecked(chip.key == first)
        self._busy = False
        self.refresh()

    def _on_dates(self, changed: str) -> None:
        if self._busy or self.releve is None:
            return
        start, end = horaire.clamp_interval(
            self.releve, _pydate(self.ed_start.date()), _pydate(self.ed_end.date()), changed)
        self._set_dates(start, end)
        self.refresh()

    def _shift(self, days: int) -> None:
        if self.releve is None:
            return
        start, end = horaire.shift_interval(
            self.releve, _pydate(self.ed_start.date()), _pydate(self.ed_end.date()), days)
        self._set_dates(start, end)
        self.refresh()

    def _set_dates(self, start: date, end: date) -> None:
        self._busy = True
        self.ed_start.setDate(_qdate(start))
        self.ed_end.setDate(_qdate(end))
        self._busy = False

    def _on_change(self) -> None:
        if not self._busy:
            self.refresh()

    # ------------------------------------------------------------ Affichage
    def refresh(self) -> None:
        r = self.releve
        if r is None:
            return
        start, end = _pydate(self.ed_start.date()), _pydate(self.ed_end.date())
        clients = [c.key for c in self.chips if c.isChecked() and c.isEnabled()]
        mode = list(Mode)[max(self.mode_group.checkedId(), 0)]
        self.data = d = horaire.build_hourly(r, start, end, clients, mode)

        lo, hi = horaire.bounds(r)
        self.btn_prev.setEnabled(d.start > lo)
        self.btn_next.setEnabled(d.end < hi)
        days = (d.end - d.start).days + 1
        unit = "Wh par heure" if mode is Mode.HOURLY else "Wh cumulés depuis minuit"
        self.card_chart.set_title(f"{mode.value} — du {d.start:%d/%m/%Y} au {d.end:%d/%m/%Y} "
                                  f"({days} jour{'s' if days > 1 else ''}, {unit})")

        if d.message:
            self.msg.setText(d.message)
            self.chart_stack.setCurrentWidget(self.msg)
        else:
            self.chart.break_days = mode is Mode.CUMUL
            self.chart.set_hours(d.hours, d.labels,
                                 [Series(s.label, s.color, s.values) for s in d.series])
            self.chart_stack.setCurrentWidget(self.chart)
        self._fill_stats(d)
        self.changed.emit()

    def _fill_stats(self, d: HourlyData) -> None:
        while self.stats.count():
            w = self.stats.takeAt(0).widget()
            if w is not None:
                w.setParent(None)      # retire tout de suite l'étiquette de l'affichage
                w.deleteLater()
        self.card_stats.setVisible(bool(d.series) and not d.message)
        for col, title in enumerate(("", "Total", "Heure de pointe", "Moyenne par jour")):
            lbl = QLabel(title)
            lbl.setObjectName("tileLabel")
            self.stats.addWidget(lbl, 0, col)
        for row, s in enumerate(d.series, start=1):
            peak = s.peak
            peak_txt = (f"{d.hours[peak[0]]:%d/%m} à {d.hours[peak[0]]:%H}h ({peak[1]:.0f} Wh)"
                        if peak else "--")
            cells = [colored("● " + s.label, s.color), f"<b>{s.total:.0f} Wh</b>", peak_txt,
                     f"{d.average_per_day(s):.1f} Wh / j"]
            for col, text in enumerate(cells):
                self.stats.addWidget(QLabel(text), row, col)
        self.stats.setColumnStretch(4, 1)
