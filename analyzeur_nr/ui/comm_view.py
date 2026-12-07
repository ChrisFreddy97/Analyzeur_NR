"""Vue « Commerciale » d'un client : consommation / forfait, crédit, évènements, recharges."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..v2.commerciale import HABITS, NO_DATA_MESSAGE, CommSummary, credit_axis_max, credit_color
from ..v2.constants import FORFAIT_UNKNOWN
from ..v2.details import BLUE, GREEN, ORANGE, RED
from . import theme
from .charts import BarChart, DistributionBar, EventStrip, RefLine
from .events import EventTable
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
        # Barres au même style que la conso. journalière (coins arrondis, même largeur)
        self.chart_c.divisions = 4
        self.chart_c.dashed_grid = True
        self.msg_c = message_label()
        self.card_credit.body.addWidget(self.chart_c)
        self.card_credit.body.addWidget(self.msg_c)
        lay.addWidget(self.card_credit)

        self.card_ev = Card()
        self.lbl_ev_days = QLabel()
        self.lbl_ev_days.setObjectName("subtitle")
        self.card_ev.header.addWidget(self.lbl_ev_days)
        self.ev_table = EventTable()
        self.card_ev.body.addWidget(self.ev_table)
        self.lbl_strip = QLabel("Jour par jour")
        self.lbl_strip.setObjectName("subtitle")
        self.card_ev.body.addSpacing(6)
        self.card_ev.body.addWidget(self.lbl_strip)
        self.ev_strip = EventStrip()
        self.card_ev.body.addWidget(self.ev_strip)
        self.msg_ev = message_label("Aucun évènement enregistré pour ce client.")
        self.card_ev.body.addWidget(self.msg_ev)
        lay.addWidget(self.card_ev)

        # Habitudes de recharge (toujours affichées, pour chaque client)
        self.card_h = Card("Habitudes de recharge")
        self.lbl_h_main = QLabel()
        self.card_h.header.addWidget(self.lbl_h_main)
        self.habit = QWidget()
        hl = QVBoxLayout(self.habit)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        self.h_dist = DistributionBar()
        hl.addWidget(self.h_dist)
        h_legend = QHBoxLayout()
        self.h_lg = [QLabel() for _ in HABITS]
        for lbl in self.h_lg:
            h_legend.addWidget(lbl)
            h_legend.addSpacing(18)
        h_legend.addStretch()
        hl.addLayout(h_legend)
        self.msg_h = message_label("Aucune recharge sur la période.")
        self.card_h.body.addWidget(self.habit)
        self.card_h.body.addWidget(self.msg_h)
        lay.addWidget(self.card_h)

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

        hint = f"Énergie de base : {s.base_wh:.0f} Wh / jour"
        if s.forfait_source:
            hint += f"<br>{s.forfait_source}"
        unknown = s.forfait == FORFAIT_UNKNOWN
        self.t_forfait.set(s.forfait, hint, RED if unknown else None)   # inconnu : gras et rouge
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
        has_ev = any(ev.count for ev in s.events)
        total = s.events[0].total_days if s.events else 0
        self.lbl_ev_days.setText(f"{total} jour{'s' if total > 1 else ''}" if total else "")
        self.ev_table.set_events(s.events)
        self.lbl_strip.setVisible(has_ev)
        self.ev_strip.setVisible(has_ev)
        self.ev_strip.set_data(s.event_days, s.events)
        self.msg_ev.setVisible(not has_ev)

        # Habitudes de recharge
        h = s.habit
        self.habit.setVisible(h is not None)
        self.msg_h.setVisible(h is None)
        self.lbl_h_main.setText("")
        if h is not None:
            self.h_dist.set_parts([(n, color) for n, (_, _, color) in zip(h.counts, HABITS)])
            for i, (lbl, (name, span, color)) in enumerate(zip(self.h_lg, HABITS)):
                lbl.setText(f"{colored('■', color)} {name} ({span}) : <b>{h.counts[i]}</b> "
                            f"({h.percent(i):.0f} %)")
            if h.main is not None:
                name, span, color = HABITS[h.main]
                self.lbl_h_main.setText("Habitude : " + colored(f"{name} ({span})", color))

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
                elif j == 4 and text == FORFAIT_UNKNOWN:
                    item.setForeground(QColor(RED))
                    item.setFont(bold)
                self.tbl_r.setItem(i, j, item)
        self.tbl_r.setFixedHeight(min(40 + 30 * len(s.recharges), 340))
