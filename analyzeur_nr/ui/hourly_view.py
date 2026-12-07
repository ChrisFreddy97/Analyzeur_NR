"""Vues « Énergie horaire » et « Tension horaire » : courbes heure par heure sur 7 jours au plus."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from ..v2 import horaire
from ..v2.constants import CLIENTS, is_unknown_forfait
from ..v2.details import SUM
from ..v2.horaire import HourlyData, HourlyVoltage, Mode
from ..v2.releve import ReleveV2
from . import theme
from .charts import HourlyChart, Series
from .widgets import Card, colored, message_label, scroll_page


def _select(combo: QComboBox, d: date) -> None:
    i = combo.findData(d)
    if i >= 0:
        combo.setCurrentIndex(i)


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


class _IntervalView(QWidget):
    """Base des vues horaires : réglages (intervalle de 7 jours au plus), graphique, résumé."""

    changed = Signal()

    def __init__(self, unit: str, decimals: int = 0, zero_based: bool = True, parent=None) -> None:
        super().__init__(parent)
        self.releve: ReleveV2 | None = None
        self.data = None                 # HourlyData ou HourlyVoltage (start, end pour l'en-tête)
        self._busy = False

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 6, 12)
        lay.setSpacing(14)

        # Réglages : intervalle (+ lignes ajoutées par les sous-classes)
        card = Card()
        grid = self.grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(12)

        dates = QHBoxLayout()
        dates.setSpacing(8)
        self.btn_prev = QPushButton("‹  7 j")
        self.btn_prev.setToolTip("Reculer de 7 jours")
        self.btn_next = QPushButton("7 j  ›")
        self.btn_next.setToolTip("Avancer de 7 jours")
        # Listes déroulantes des dates présentes dans les fichiers
        self.ed_start = QComboBox()
        self.ed_end = QComboBox()
        for ed in (self.ed_start, self.ed_end):
            ed.setMinimumWidth(130)
            ed.setMaxVisibleItems(15)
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
        card.body.addLayout(grid)
        lay.addWidget(card)

        # Graphique
        self.card_chart = Card()
        self.chart = HourlyChart(unit=unit, decimals=decimals, zero_based=zero_based)
        self.msg = message_label()
        self.chart_stack = QStackedWidget()
        self.chart_stack.addWidget(self.chart)
        self.chart_stack.addWidget(self.msg)
        self.card_chart.body.addWidget(self.chart_stack)
        lay.addWidget(self.card_chart)

        # Résumé
        self.card_stats = Card()
        self.stats = QGridLayout()
        self.stats.setHorizontalSpacing(28)
        self.stats.setVerticalSpacing(8)
        self.card_stats.body.addLayout(self.stats)
        lay.addWidget(self.card_stats)
        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(content))

        self.dates: list[date] = []
        self.ed_start.currentIndexChanged.connect(lambda _i: self._on_dates("start"))
        self.ed_end.currentIndexChanged.connect(lambda _i: self._on_dates("end"))
        self.btn_prev.clicked.connect(lambda: self._shift(-horaire.MAX_DAYS))
        self.btn_next.clicked.connect(lambda: self._shift(horaire.MAX_DAYS))

    # ------------------------------------------------------------ Réglages
    def set_releve(self, releve: ReleveV2) -> None:
        """Nouvelle relève : listes des dates existantes, 7 derniers jours."""
        self.releve = releve
        self._busy = True
        self.dates = self._available_dates(releve)
        for ed in (self.ed_start, self.ed_end):
            ed.clear()
            for d in self.dates:
                ed.addItem(f"{d:%d/%m/%Y}", d)
            ed.setEnabled(bool(self.dates))
        if self.dates:
            self._set_dates(*horaire.default_interval(self.dates))
        self._reset_settings(releve)
        self._busy = False
        self.refresh()

    def _reset_settings(self, releve: ReleveV2) -> None:
        """Réglages propres à la vue, à la nouvelle relève."""

    def _available_dates(self, releve: ReleveV2) -> list[date]:
        raise NotImplementedError

    def _interval(self) -> tuple[date, date] | None:
        start, end = self.ed_start.currentData(), self.ed_end.currentData()
        return (start, end) if start is not None and end is not None else None

    def _on_dates(self, changed: str) -> None:
        if self._busy or self._interval() is None:
            return
        self._set_dates(*horaire.clamp_interval(self.dates, *self._interval(), changed))
        self.refresh()

    def _shift(self, days: int) -> None:
        if self._interval() is None:
            return
        self._set_dates(*horaire.shift_interval(self.dates, *self._interval(), days))
        self.refresh()

    def _set_dates(self, start: date, end: date) -> None:
        self._busy = True
        _select(self.ed_start, start)
        _select(self.ed_end, end)
        self._busy = False

    def _on_change(self) -> None:
        if not self._busy:
            self.refresh()

    # ------------------------------------------------------------ Affichage
    def refresh(self) -> None:
        r = self.releve
        if r is None:
            return
        # Sans date (pas de fichier) : la vue affiche son message sur le dernier jour de la relève
        start, end = self._interval() or (r.end.date(), r.end.date())
        self.data = d = self._build(r, start, end)
        self.btn_prev.setEnabled(bool(self.dates) and d.start > self.dates[0])
        self.btn_next.setEnabled(bool(self.dates) and d.end < self.dates[-1])
        self._show(d)
        self.changed.emit()

    def _build(self, releve: ReleveV2, start: date, end: date):
        raise NotImplementedError

    def _show(self, d) -> None:
        raise NotImplementedError

    @staticmethod
    def _period(d) -> str:
        days = (d.end - d.start).days + 1
        return f"du {d.start:%d/%m/%Y} au {d.end:%d/%m/%Y} ({days} jour{'s' if days > 1 else ''}"

    def _show_chart(self, d, message: str | None, series: list[Series]) -> None:
        if message:
            self.msg.setText(message)
            self.chart_stack.setCurrentWidget(self.msg)
        else:
            self.chart.set_hours(d.hours, d.labels, series)
            self.chart_stack.setCurrentWidget(self.chart)

    def _clear_stats(self, headers: tuple[str, ...]) -> None:
        while self.stats.count():
            w = self.stats.takeAt(0).widget()
            if w is not None:
                w.setParent(None)      # retire tout de suite l'étiquette de l'affichage
                w.deleteLater()
        for col, title in enumerate(headers):
            lbl = QLabel(title)
            lbl.setObjectName("tileLabel")
            self.stats.addWidget(lbl, 0, col)
        self.stats.setColumnStretch(len(headers), 1)


class HourlyView(_IntervalView):
    """Énergie horaire des clients cochés : conso. par heure ou cumul depuis minuit."""

    def __init__(self, parent=None) -> None:
        super().__init__(unit="Wh", parent=parent)
        self.card_stats.set_title("Sur l'intervalle (conso. par heure)")
        grid = self.grid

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

    def _reset_settings(self, releve: ReleveV2) -> None:
        """Client 01 (ou le premier disponible)."""
        available = horaire.available_clients(releve)
        first = available[0] if available else None
        for chip in self.chips:
            if chip.key == SUM:
                chip.setText("∑ Tous les clients")
                chip.setToolTip("Somme de tous les clients qui ont un fichier d'énergie, cochés ou non")
                chip.setEnabled(len(available) > 1)
            else:
                forfait = releve.forfaits.get(chip.key)
                chip.setText(chip.key if is_unknown_forfait(forfait) else f"{chip.key} · {forfait}")
                chip.setEnabled(chip.key in available)
                chip.setToolTip("" if chip.key in available else "Pas de fichier d'énergie pour ce client")
            chip.setChecked(chip.key == first)

    def _available_dates(self, releve: ReleveV2) -> list[date]:
        return horaire.energy_dates(releve)

    def _mode(self) -> Mode:
        return list(Mode)[max(self.mode_group.checkedId(), 0)]

    def _build(self, releve: ReleveV2, start: date, end: date) -> HourlyData:
        clients = [c.key for c in self.chips if c.isChecked() and c.isEnabled()]
        return horaire.build_hourly(releve, start, end, clients, self._mode())

    def _show(self, d: HourlyData) -> None:
        unit = "Wh par heure" if d.mode is Mode.HOURLY else "Wh cumulés depuis minuit"
        self.card_chart.set_title(f"{d.mode.value} — {self._period(d)}, {unit})")
        self.chart.break_days = d.mode is Mode.CUMUL
        self._show_chart(d, d.message, [Series(s.label, s.color, s.values) for s in d.series])

        self.card_stats.setVisible(bool(d.series) and not d.message)
        self._clear_stats(("", "Total", "Heure de pointe", "Moyenne par jour"))
        for row, s in enumerate(d.series, start=1):
            peak = s.peak
            peak_txt = (f"{d.hours[peak[0]]:%d/%m} à {d.hours[peak[0]]:%H}h ({peak[1]:.0f} Wh)"
                        if peak else "--")
            cells = [colored("● " + s.label, s.color), f"<b>{s.total:.0f} Wh</b>", peak_txt,
                     f"{d.average_per_day(s):.1f} Wh / j"]
            for col, text in enumerate(cells):
                self.stats.addWidget(QLabel(text), row, col)


class VoltageView(_IntervalView):
    """Tension horaire du NR (fichier T) : une valeur par heure, pas de cumul."""

    def __init__(self, parent=None) -> None:
        # Axe ajusté aux valeurs (une tension de 12 à 14 V serait plate sur un axe partant de 0)
        super().__init__(unit="V", decimals=2, zero_based=False, parent=parent)
        self.card_stats.set_title("Sur l'intervalle")

    def _available_dates(self, releve: ReleveV2) -> list[date]:
        return horaire.voltage_dates(releve)

    def _build(self, releve: ReleveV2, start: date, end: date) -> HourlyVoltage:
        return horaire.build_voltage(releve, start, end)

    def _show(self, d: HourlyVoltage) -> None:
        self.card_chart.set_title(f"Tension par heure — {self._period(d)}, V)")
        self._show_chart(d, d.message, [Series("Tension", horaire.VOLTAGE_COLOR, d.values)])

        self.card_stats.setVisible(not d.message)
        self._clear_stats(("", "Max", "Moyenne", "Min"))
        if d.message:
            return

        def at(e: tuple[int, float], color: str) -> str:
            return (f"<b style='color:{color}'>{e[1]:.2f} V</b>"
                    f" le {d.hours[e[0]]:%d/%m} à {d.hours[e[0]]:%H}h")

        cells = [colored("● Tension du NR", horaire.VOLTAGE_COLOR),
                 at(d.max, horaire.TENSION_MAX), f"<b>{d.average:.2f} V</b>", at(d.min, horaire.TENSION_MIN)]
        for col, text in enumerate(cells):
            self.stats.addWidget(QLabel(text), 1, col)
