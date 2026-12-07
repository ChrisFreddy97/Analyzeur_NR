"""Vue « Technique » : statistiques, graphiques de tension et d'énergie, délestages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableView,
    QVBoxLayout, QWidget,
)

from ..v2 import technique
from ..v2.details import Table
from ..v2.technique import TechSummary
from .events import EventTable
from . import theme
from .charts import BarChart, EventStrip, LineChart, RefLine, Series, SmoothAreaChart
from .table_model import DetailsTableModel
from .widgets import Card, StatTile, colored, message_label, progress_bar, scroll_page, tile_row

TENSION_MAX = "#E11D48"
TENSION_AVG = theme.GREEN
TENSION_MIN = "#2563EB"


class KitTable(QWidget):
    """Répartition cumulée par kit : une ligne compacte par kit visible (nom, tranche, barre, part, jours)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnStretch(2, 1)

    def set_shares(self, shares: list[technique.KitShare]) -> None:
        # Le nombre de lignes suit les kits visibles du graphique : on reconstruit la grille
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        for i, k in enumerate(shares):
            name = QLabel(colored("●", k.color) + f"&nbsp; <b>{k.name}</b>")
            rng = QLabel(k.range_label)
            rng.setObjectName("subtitle")
            bar = progress_bar(k.color)
            bar.setValue(int(round(k.percent * 10)))
            pct = QLabel(colored(f"{k.percent:.0f} %", k.color))
            pct.setMinimumWidth(44)
            count = QLabel(f"{k.days} / {k.total_days} j")
            count.setObjectName("subtitle")
            for lbl in (pct, count):
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for col, w in enumerate((name, rng, bar, pct, count)):
                self.grid.addWidget(w, i, col)


class TechView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.summary: TechSummary | None = None
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 4, 6, 12)
        lay.setSpacing(14)

        # Données techniques du NR (suivent le filtre de période)
        self.card_nr = Card("Données techniques du NR")
        self.lbl_nr_days = QLabel()
        self.lbl_nr_days.setObjectName("badge")
        self.lbl_nr_clients = QLabel()
        self.lbl_nr_clients.setObjectName("badge")
        self.card_nr.header.insertWidget(1, self.lbl_nr_days)
        self.card_nr.header.insertWidget(2, self.lbl_nr_clients)
        self.card_nr.header.insertSpacing(1, 8)
        self.t_max_e = StatTile("Énergie maximale")
        self.t_avg_e = StatTile("Énergie moyenne")
        self.t_avg_t = StatTile("Tension moyenne")
        self.t_min_t = StatTile("Tension minimale")
        self.t_max_t = StatTile("Tension maximale")
        self.card_nr.body.addLayout(tile_row(self.t_max_e, self.t_avg_e, self.t_avg_t, self.t_min_t, self.t_max_t))
        lay.addWidget(self.card_nr)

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

        # Tension haute : nombre de mesures horaires ≥ 14 V (12 V) ou ≥ 28 V (24 V) par jour
        self.card_h = Card("Tension haute par jour")
        self.chart_h = BarChart(unit="fois")
        self.chart_h.value_label = "Tension haute"
        self.chart_h.zero_stub = 4         # jours à 0 : petite barre noire
        self.chart_h.setMinimumHeight(260)
        self.msg_h = message_label()
        self.card_h.body.addWidget(self.chart_h)
        self.card_h.body.addWidget(self.msg_h)
        # Répartition des jours par niveau, en pourcentage
        self.h_tiles = [StatTile(label) for label, _c in technique.HIGH_LEVELS.values()]
        self.h_stats = QWidget()
        self.h_stats.setLayout(tile_row(*self.h_tiles))
        self.card_h.body.addWidget(self.h_stats)
        lay.addWidget(self.card_h)
        lay.addWidget(self.card_e)

        # Répartition cumulée par kit (sous l'énergie max journalière)
        self.card_kits = Card("Répartition cumulée par kit")
        self.lbl_kits_days = QLabel()
        self.lbl_kits_days.setObjectName("subtitle")
        self.card_kits.header.addWidget(self.lbl_kits_days)
        self.kit_table = KitTable()
        self.card_kits.body.addWidget(self.kit_table)
        lay.addWidget(self.card_kits)

        # Évènements NR (délestages) : même affichage que les évènements clients
        self.card_d = Card("Évènements NR (délestages)")
        self.lbl_d_days = QLabel()
        self.lbl_d_days.setObjectName("subtitle")
        self.card_d.header.addWidget(self.lbl_d_days)
        self.d_panels = QWidget()
        dl = QVBoxLayout(self.d_panels)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(8)
        self.d_table = EventTable(show_count=True)
        dl.addWidget(self.d_table)
        self.lbl_d_stats = QLabel()
        self.lbl_d_stats.setObjectName("subtitle")
        self.lbl_d_stats.setTextFormat(Qt.TextFormat.RichText)
        dl.addWidget(self.lbl_d_stats)
        lbl_strip = QLabel("Jour par jour")
        lbl_strip.setObjectName("subtitle")
        dl.addSpacing(6)
        dl.addWidget(lbl_strip)
        self.d_strip = EventStrip()
        dl.addWidget(self.d_strip)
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

    def _show_high_voltage(self, s: TechSummary, days: list, labels: list[str]) -> None:
        threshold = s.high_threshold
        has = s.has_voltage and threshold is not None
        self.chart_h.setVisible(has)
        self.msg_h.setVisible(not has)
        self.h_stats.setVisible(has)
        if not has:
            self.card_h.set_title("Tension haute par jour")
            self.msg_h.setText(s.voltage_message or "Aucune donnée disponible")
            return
        self.card_h.set_title(f"Tension haute par jour : mesures horaires ≥ {threshold:.0f} V "
                              f"(montage {s.montage} V)")
        for tile, st in zip(self.h_tiles, s.high_level_stats()):
            tile.set(f"{st.percent:.0f} %", f"{st.days} jour{'s' if st.days > 1 else ''} sur {st.total_days}",
                     color=st.color)
        values = [d.high_t for d in days]
        measured = [d.max_t > 0 for d in days]
        # Axe en nombres entiers : 4 graduations ; jusqu'à 5 au moins, pour situer le seuil d'excès
        step = max(1, -(-max(max(values, default=0), 5) // 4))
        self.chart_h.y_max = step * 4
        self.chart_h.divisions = 4
        # Code couleur : 0 rouge, 1 orange, 2 à 4 vert, 5 et + rouge (excès de charge)
        # Jour sans mesure de tension : pas de barre (transparente), pas classé
        self.chart_h.notes = [technique.HIGH_LEVELS[technique.high_level(v)][0] if m
                              else "Pas de mesure de tension ce jour-là" for v, m in zip(values, measured)]
        self.chart_h.set_data(labels, values,
                              [technique.high_color(v) if m else "transparent" for v, m in zip(values, measured)],
                              legend=list(technique.HIGH_LEVELS.values()))

    def _toggle_table(self) -> None:
        show = not self.table.isVisible()
        self.table.setVisible(show)
        self.btn_toggle.setText("Moins de détails" if show else "Plus de détails")

    def set_summary(self, s: TechSummary) -> None:
        self.summary = s
        has = bool(s.days)
        n = len(s.days)
        self.lbl_nr_days.setText(f"{n} jour{'s' if n > 1 else ''}")
        self.lbl_nr_clients.setText(f"{s.client_count} client{'s' if s.client_count > 1 else ''}")
        has_e = has and s.has_energy
        self.t_max_e.set(f"{s.max_daily_e} Wh" if has_e else "-- Wh", s.max_daily_e_date if has_e else "")
        self.t_avg_e.set(f"{s.avg_daily_e:.0f} Wh" if has_e else "-- Wh",
                         f"sur {n} jour{'s' if n > 1 else ''}" if has_e else "")
        has_t = has and s.has_voltage
        self.t_avg_t.set(f"{s.avg_t:.2f} V" if has_t else "-- V",
                         f"Système {s.montage} V" if has_t and s.montage else "")
        self.t_min_t.set(f"{s.min_t:.2f} V" if has_t else "-- V", s.min_t_date if has_t else "",
                         color=TENSION_MIN if has_t else None)
        self.t_max_t.set(f"{s.max_t:.2f} V" if has_t else "-- V", s.max_t_date if has_t else "",
                         color=TENSION_MAX if has_t else None)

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

        self._show_high_voltage(s, days, labels)

        self.chart_e.setVisible(s.has_energy)
        self.msg_e.setVisible(not s.has_energy)
        self.msg_e.setText(s.energy_message or "")
        if s.has_energy:
            values = [d.sum_max_e for d in days]
            data_max = max(values)
            kits = [RefLine(wh, color, f"{name} ({wh:.0f} Wh)") for name, wh, color in technique.visible_kits(data_max)]
            self.chart_e.set_data(labels, values, technique.energy_axis_max(data_max), kits)

        kits = technique.kit_distribution(s.days)
        has_k = s.has_energy and bool(kits) and kits[0].total_days > 0
        self.card_kits.setVisible(has_k)
        if has_k:
            total = kits[0].total_days
            self.lbl_kits_days.setText(f"{total} jour{'s' if total > 1 else ''}")
            self.kit_table.set_shares(kits)

        has_d = s.delestage_message is None
        self.d_panels.setVisible(has_d)
        self.msg_d.setVisible(not has_d)
        self.msg_d.setText(s.delestage_message or "")
        if has_d:
            total = s.nr_events[0].total_days
            self.lbl_d_days.setText(f"{total} jour{'s' if total > 1 else ''}")
            self.d_table.set_events(s.nr_events)
            # Statistiques de l'application : jour / nuit, fréquence, record
            self.lbl_d_stats.setText("<br>".join(
                colored(name, color) + f" : {st.day_night_label()} · fréquence {st.frequency:.1f} / j"
                f" · record {st.record}"
                for name, color, st in (("Partiel", technique.EVENT_COLORS["Délestage Partiel"], s.partiel),
                                        ("Total", technique.EVENT_COLORS["Délestage Total"], s.total))
                if st.occurrences))
            self.d_strip.set_data(s.nr_event_days, s.nr_events)
        else:
            self.lbl_d_days.setText("")

        self.model.set_table(Table(technique.TABLE_COLUMNS, technique.table_rows(s)))
