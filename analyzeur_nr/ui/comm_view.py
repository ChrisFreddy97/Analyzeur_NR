"""Vue « Commerciale » d'un client : consommation / forfait, crédit, évènements, recharges."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..v2.commerciale import NO_DATA_MESSAGE, CommSummary, credit_axis_max, credit_color
from ..v2.details import BLUE, GREEN, ORANGE, RED
from . import theme
from .charts import BarChart, DistributionBar, RefLine
from .widgets import (
    Card, StatTile, clear_layout, colored, message_label, progress_bar, scroll_page, tile_row,
)


class CommView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.pages = QStackedWidget()
        self.empty = message_label()

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 6, 12)
        lay.setSpacing(14)

        # En-tête : forfait et période analysée
        self.t_forfait = StatTile("Forfait")
        self.t_period = StatTile("Période analysée")
        self.t_days = StatTile("Jours analysés")
        lay.addLayout(tile_row(self.t_forfait, self.t_period, self.t_days))

        # Consommation
        self.card_conso = Card("Consommation par rapport au forfait")
        self.msg_conso = message_label()
        self.conso = QWidget()
        cl = QVBoxLayout(self.conso)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)
        self.t_max = StatTile("Conso. max journalière")
        self.t_avg = StatTile("Conso. moyenne")
        self.t_pct = StatTile("Moyenne / forfait")
        self.t_with = StatTile("Jours avec conso.")
        self.t_without = StatTile("Jours sans conso.")
        for t in (self.t_max, self.t_avg, self.t_pct, self.t_with, self.t_without):
            t.setObjectName("")       # tuiles sans bordure à l'intérieur de la carte
        cl.addLayout(tile_row(self.t_max, self.t_avg, self.t_pct, self.t_with, self.t_without))
        self.dist = DistributionBar()
        cl.addWidget(self.dist)
        legend = QHBoxLayout()
        self.lg_normal, self.lg_tol, self.lg_out = QLabel(), QLabel(), QLabel()
        for lbl in (self.lg_normal, self.lg_tol, self.lg_out):
            legend.addWidget(lbl)
            legend.addSpacing(18)
        legend.addStretch()
        cl.addLayout(legend)
        self.chart_e = BarChart(unit="Wh")
        cl.addWidget(self.chart_e)
        self.card_conso.body.addWidget(self.conso)
        self.card_conso.body.addWidget(self.msg_conso)
        lay.addWidget(self.card_conso)

        # Crédit puis évènements, l'un sous l'autre (comme l'application)
        self.card_credit = Card("Évolution du crédit (jours restants)")
        self.chart_c = BarChart(unit="jours")
        self.chart_c.value_label = "Crédit"
        self.chart_c.bar_ratio = 0.8
        self.chart_c.rounded = False
        self.chart_c.divisions = 4
        self.chart_c.dashed_grid = True
        self.msg_c = message_label()
        self.card_credit.body.addWidget(self.chart_c)
        self.card_credit.body.addWidget(self.msg_c)
        lay.addWidget(self.card_credit)

        self.card_ev = Card()
        self.ev_grid = QGridLayout()
        self.ev_grid.setHorizontalSpacing(12)
        self.ev_grid.setVerticalSpacing(10)
        self.card_ev.body.addLayout(self.ev_grid)
        self.msg_ev = message_label("Aucun évènement enregistré pour ce client.")
        self.card_ev.body.addWidget(self.msg_ev)
        lay.addWidget(self.card_ev)

        # Recharges
        self.card_r = Card("Historique des achats (recharges)")
        self.tbl_r = QTableWidget(0, 5)
        self.tbl_r.setHorizontalHeaderLabels(["Date", "Heure", "ID", "Crédit ajouté", "Forfait"])
        self.tbl_r.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_r.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_r.setAlternatingRowColors(True)
        self.tbl_r.verticalHeader().hide()
        self.tbl_r.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.card_r.body.addWidget(self.tbl_r)
        lay.addWidget(self.card_r)
        lay.addStretch()

        self.pages.addWidget(scroll_page(content))
        self.pages.addWidget(self.empty)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.pages)

    def set_summary(self, s: CommSummary) -> None:
        if s.no_data:
            self.empty.setText(NO_DATA_MESSAGE)
            self.pages.setCurrentWidget(self.empty)
            return
        self.pages.setCurrentIndex(0)

        self.t_forfait.set(s.forfait, f"Énergie de base : {s.base_wh:.0f} Wh / jour")
        self.t_period.set(s.period_label)
        self.t_days.set(str(len(s.analyzed_days)))

        # Consommation
        c = s.consumption
        self.conso.setVisible(c is not None)
        self.msg_conso.setVisible(c is None)
        self.msg_conso.setText(s.energy_message or "Aucune donnée disponible")
        if c is not None:
            n = len(s.analyzed_days)
            pct_color = GREEN if c.avg_percent <= 85 else ORANGE if c.avg_percent <= 115 else RED
            self.t_max.set(f"{c.max_e} Wh")
            self.t_avg.set(f"{c.avg_e:.1f} Wh")
            self.t_pct.set(f"{c.avg_percent:.1f}%", color=pct_color)
            self.t_with.set(f"{c.with_conso} j.", f"{int(c.with_conso / n * 100) if n else 0}% des jours")
            self.t_without.set(f"{c.without_conso} j.")
            self.dist.set_parts([(c.normal, GREEN), (c.tolerance, ORANGE), (c.out, RED)])
            self.lg_normal.setText(f"{colored('■', GREEN)} Normal (≤{s.normal_limit} Wh) : <b>{c.normal} j.</b>")
            self.lg_tol.setText(f"{colored('■', ORANGE)} Tolérance (≤{s.tolerance_limit} Wh) : <b>{c.tolerance} j.</b>")
            self.lg_out.setText(f"{colored('■', RED)} Hors tolérance (>{s.tolerance_limit} Wh) : <b>{c.out} j.</b>")
            self.chart_e.set_data(
                [d.date for d in s.energy_days], [d.energy for d in s.energy_days],
                [d.color for d in s.energy_days],
                ref_lines=[RefLine(s.base_wh, theme.MUTED, f"Forfait {s.base_wh:.0f} Wh")],
            )

        # Crédit
        has_c = bool(s.credit)
        self.chart_c.setVisible(has_c)
        self.msg_c.setVisible(not has_c)
        self.msg_c.setText(s.credit_message or "")
        if has_c:
            values = [p.value for p in s.credit]
            self.chart_c.y_max = credit_axis_max(max(values))
            self.chart_c.set_data([p.date for p in s.credit], values, [credit_color(v) for v in values],
                                  legend=[("< 7 j", ORANGE), ("7 – 28 j", BLUE), ("> 28 j", GREEN)])

        # Évènements
        self.card_ev.set_title(f"Évènements du client n°{s.client}")
        clear_layout(self.ev_grid)
        self.msg_ev.setVisible(not s.events)
        for i, ev in enumerate(s.events):
            name = QLabel(colored(ev.name.upper(), ev.color))
            ratio = QLabel(f"{ev.days} / {ev.total_days} j.")
            ratio.setObjectName("subtitle")
            pct = QLabel(colored(f"{ev.percent:.1f}%", ev.color))
            pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            bar = progress_bar(ev.color)
            bar.setValue(int(ev.percent * 10))
            self.ev_grid.addWidget(name, i * 2, 0)
            self.ev_grid.addWidget(ratio, i * 2, 1)
            self.ev_grid.addWidget(pct, i * 2, 2)
            self.ev_grid.addWidget(bar, i * 2 + 1, 0, 1, 3)

        # Recharges (masquées s'il n'y en a pas, comme l'application)
        self.card_r.setVisible(bool(s.recharges))
        self.tbl_r.setRowCount(len(s.recharges))
        bold = QFont()
        bold.setBold(True)
        for i, r in enumerate(s.recharges):
            for j, text in enumerate((r.date, r.time, r.id_recharge, f"{r.days_added} jours", r.forfait)):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if j == 3:
                    item.setForeground(QColor(r.color))
                    item.setFont(bold)
                self.tbl_r.setItem(i, j, item)
        self.tbl_r.setFixedHeight(min(40 + 30 * len(s.recharges), 340))
