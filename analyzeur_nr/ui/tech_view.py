"""Vue « Technique » : statistiques, graphiques de tension et d'énergie, délestages."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableView,
    QVBoxLayout, QWidget,
)

from ..v2 import technique
from ..v2.details import ORANGE, RED, Table
from ..v2.technique import DelestageStats, TechSummary
from . import theme
from .charts import LineChart, RefLine, Series, SmoothAreaChart
from .table_model import DetailsTableModel
from .widgets import Card, StatTile, colored, message_label, progress_bar, scroll_page, tile_row

TENSION_MAX = "#E11D48"
TENSION_AVG = theme.GREEN
TENSION_MIN = "#2563EB"


class DelestagePanel(QWidget):
    """Statistiques d'un type de délestage (partiel ou total)."""

    def __init__(self, title: str, color: str, parent=None) -> None:
        super().__init__(parent)
        self.color = color
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        name = QLabel(colored(title.upper(), color))
        self.occ = QLabel()
        self.occ.setObjectName("tileValue")
        self.occ.setStyleSheet(f"color: {color};")
        head.addWidget(name)
        head.addStretch()
        head.addWidget(self.occ)
        lay.addLayout(head)

        row = QHBoxLayout()
        self.ratio = QLabel()
        self.percent = QLabel()
        row.addWidget(QLabel("Jours concernés"))
        row.addStretch()
        row.addWidget(self.ratio)
        row.addSpacing(8)
        row.addWidget(self.percent)
        lay.addLayout(row)
        self.bar = progress_bar(color)
        lay.addWidget(self.bar)

        self.day_night = QLabel()
        self.day_night.setObjectName("subtitle")
        self.freq = QLabel()
        self.freq.setObjectName("subtitle")
        lay.addWidget(self.day_night)
        lay.addWidget(self.freq)

    def set_stats(self, s: DelestageStats) -> None:
        self.occ.setText(f"{s.occurrences} fois")
        self.ratio.setText(f"{s.days} / {s.total_days}")
        self.percent.setText(colored(f"{s.percent:.1f}%", self.color))
        self.bar.setValue(int(s.percent * 10))
        self.day_night.setText(s.day_night_label())
        self.freq.setText(f"Fréquence : {s.frequency:.1f} / j.    •    Record : {s.record}")


class TechView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.summary: TechSummary | None = None
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 6, 12)
        lay.setSpacing(14)

        # Statistiques globales
        self.t_max_e = StatTile("Énergie journalière max")
        self.t_avg_e = StatTile("Énergie journalière moyenne")
        self.t_max_t = StatTile("Tension max")
        self.t_avg_t = StatTile("Tension moyenne")
        self.t_min_t = StatTile("Tension min")
        lay.addLayout(tile_row(self.t_max_e, self.t_avg_e, self.t_max_t, self.t_avg_t, self.t_min_t))

        # Graphiques, l'un sous l'autre (comme l'application)
        self.card_t = Card("Tension journalière")
        self.chart_t = LineChart(unit="V", decimals=1)
        self.msg_t = message_label()
        self.card_t.body.addWidget(self.chart_t)
        self.card_t.body.addWidget(self.msg_t)
        self.card_e = Card("Énergie max journalière (somme des max des clients)")
        self.chart_e = SmoothAreaChart(unit="Wh", value_label="Énergie")
        self.chart_e.setMinimumHeight(300)
        self.msg_e = message_label()
        self.card_e.body.addWidget(self.chart_e)
        self.card_e.body.addWidget(self.msg_e)
        lay.addWidget(self.card_t)
        lay.addWidget(self.card_e)

        # Délestages
        self.card_d = Card("Délestages")
        grid = QGridLayout()
        grid.setHorizontalSpacing(36)
        self.p_partiel = DelestagePanel("Délestage partiel", ORANGE)
        self.p_total = DelestagePanel("Délestage total", RED)
        grid.addWidget(self.p_partiel, 0, 0)
        grid.addWidget(self.p_total, 0, 1)
        self.d_panels = QWidget()
        self.d_panels.setLayout(grid)
        self.msg_d = message_label()
        self.card_d.body.addWidget(self.d_panels)
        self.card_d.body.addWidget(self.msg_d)
        lay.addWidget(self.card_d)

        # Tableau journalier (« Plus de détails » dans l'application)
        self.card_table = Card("Résumé journalier")
        self.btn_toggle = QPushButton("Plus de détails")
        self.btn_toggle.setObjectName("link")
        self.btn_toggle.clicked.connect(self._toggle_table)
        self.card_table.header.addWidget(self.btn_toggle)
        self.model = DetailsTableModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(260)
        self.table.hide()
        self.card_table.body.addWidget(self.table)
        lay.addWidget(self.card_table)
        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(content))

    def _toggle_table(self) -> None:
        show = not self.table.isVisible()
        self.table.setVisible(show)
        self.btn_toggle.setText("Moins de détails" if show else "Plus de détails")

    def set_summary(self, s: TechSummary) -> None:
        self.summary = s
        has = bool(s.days)
        self.t_max_e.set(f"{s.max_daily_e} Wh" if has else "-- Wh")
        self.t_avg_e.set(f"{s.avg_daily_e:.1f} Wh" if has else "-- Wh")
        self.t_max_t.set(f"{s.max_t:.1f} V" if has else "-- V", color=TENSION_MAX if has else None)
        self.t_avg_t.set(f"{s.avg_t:.1f} V" if has else "-- V")
        self.t_min_t.set(f"{s.min_t:.1f} V" if has else "-- V", color=TENSION_MIN if has else None)

        days = list(reversed(s.days))            # ordre chronologique pour les graphiques
        labels = [d.date for d in days]
        self.chart_t.setVisible(s.has_voltage)
        self.msg_t.setVisible(not s.has_voltage)
        self.msg_t.setText(s.voltage_message or "")
        if s.has_voltage:
            def vals(attr: str) -> list[float | None]:
                return [getattr(d, attr) or None for d in days]   # 0 : pas de mesure ce jour-là
            self.chart_t.set_data(labels, [
                Series("Max", TENSION_MAX, vals("max_t")),
                Series("Moy", TENSION_AVG, vals("avg_t")),
                Series("Min", TENSION_MIN, vals("min_t")),
            ])

        self.chart_e.setVisible(s.has_energy)
        self.msg_e.setVisible(not s.has_energy)
        self.msg_e.setText(s.energy_message or "")
        if s.has_energy:
            values = [d.sum_max_e for d in days]
            data_max = max(values)
            kits = [RefLine(wh, color, f"{name} ({wh:.0f} Wh)") for name, wh, color in technique.visible_kits(data_max)]
            self.chart_e.set_data(labels, values, technique.energy_axis_max(data_max), kits)

        has_d = s.delestage_message is None
        self.d_panels.setVisible(has_d)
        self.msg_d.setVisible(not has_d)
        self.msg_d.setText(s.delestage_message or "")
        if has_d:
            self.p_partiel.set_stats(s.partiel)
            self.p_total.set_stats(s.total)

        self.model.set_table(Table(technique.TABLE_COLUMNS, technique.table_rows(s)))
