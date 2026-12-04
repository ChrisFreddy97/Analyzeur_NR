"""Fenêtre principale : import d'un dossier de relève et tableaux de détails."""

from __future__ import annotations

import csv
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QSplitter, QStackedWidget, QTabBar, QTableView, QToolBar, QVBoxLayout, QWidget,
)

from ..v2 import details
from ..v2.constants import CLIENTS
from ..v2.details import ALL, SUM, View
from ..v2.releve import NotAV2Releve, ReleveV2, is_v2_folder, load_releve
from .table_model import DetailsTableModel

APP_TITLE = "Analyseur NR"

STYLE = """
QListWidget#nav { background: #1F2A36; color: #DDE3EA; border: none; font-size: 14px; }
QListWidget#nav::item { padding: 10px 14px; }
QListWidget#nav::item:selected { background: #2E7D32; color: white; }
QLabel#title { font-size: 18px; font-weight: bold; }
QLabel#subtitle { color: #555; }
QLabel#badge { background: #2E7D32; color: white; border-radius: 9px; padding: 2px 10px; font-weight: bold; }
QPushButton[period="true"] { padding: 4px 12px; border: 1px solid #9E9E9E; border-radius: 4px; background: white; }
QPushButton[period="true"]:checked { background: #2E7D32; color: white; border-color: #2E7D32; }
QLabel#placeholder { color: #777; font-size: 15px; }
"""


def detect_releve_type(folder: Path) -> str | None:
    """« V2 », « V1 », « CPF » ou None."""
    if not folder.is_dir():
        return None
    if is_v2_folder(folder):
        return "V2"
    names = {p.name.upper() for p in folder.iterdir()}
    if {"ENERGIE", "TENS", "EVENT", "SOLDE"} & names:
        return "V1"
    if any(n.startswith("CPF_NR") for n in names):
        return "CPF"
    return None


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1200, 760)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)

        self.releve: ReleveV2 | None = None
        self.view = View.ENERGY
        self.client = SUM
        self.days: int | None = details.DEFAULT_PERIOD
        self.settings = QSettings("Nanoe", "AnalyseurNR")

        self._build_toolbar()
        self._build_ui()
        self._show_placeholder(
            "Importez un dossier de relève V2 (NR<numéro>_<jjMMaa>_<jjMMaa>)\n"
            "avec le bouton « Importer un dossier » ou en le glissant dans cette fenêtre."
        )

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self) -> None:
        tb = QToolBar("Principal")
        tb.setMovable(False)
        self.addToolBar(tb)

        act_import = QAction("📂  Importer un dossier…", self)
        act_import.setShortcut(QKeySequence.StandardKey.Open)
        act_import.triggered.connect(self.choose_folder)
        tb.addAction(act_import)

        self.act_export = QAction("💾  Exporter le tableau (CSV)…", self)
        self.act_export.setShortcut(QKeySequence("Ctrl+E"))
        self.act_export.triggered.connect(self.export_csv)
        self.act_export.setEnabled(False)
        tb.addAction(self.act_export)

    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Barre latérale : vues de détails (comme le menu « Détails » de l'application)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(240)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for v in View:
            item = QListWidgetItem(v.value)
            item.setData(Qt.ItemDataRole.UserRole, v)
            self.nav.addItem(item)
        self.nav.setCurrentRow(0)
        self.nav.currentItemChanged.connect(self._on_view_changed)
        self.nav.setEnabled(False)
        splitter.addWidget(self.nav)

        # Zone principale
        main = QWidget()
        lay = QVBoxLayout(main)
        lay.setContentsMargins(14, 10, 14, 10)

        head = QHBoxLayout()
        self.lbl_title = QLabel(APP_TITLE)
        self.lbl_title.setObjectName("title")
        self.lbl_badge = QLabel()
        self.lbl_badge.setObjectName("badge")
        self.lbl_badge.hide()
        head.addWidget(self.lbl_title)
        head.addWidget(self.lbl_badge)
        head.addStretch()
        lay.addLayout(head)

        self.lbl_period = QLabel()
        self.lbl_period.setObjectName("subtitle")
        self.lbl_info = QLabel()
        self.lbl_info.setObjectName("subtitle")
        lay.addWidget(self.lbl_period)
        lay.addWidget(self.lbl_info)

        # Onglets clients (Énergie : ∑ Clients + 6 clients ; Crédit : 6 clients)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        lay.addWidget(self.tabs)

        # Filtres
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Période :"))
        self.period_group = QButtonGroup(self)
        self.period_group.setExclusive(True)
        for idx, (label, days) in enumerate(details.PERIOD_FILTERS):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setProperty("period", True)
            b.setChecked(days == self.days)
            self.period_group.addButton(b, idx)
            filters.addWidget(b)
        self.period_group.idClicked.connect(self._on_period_changed)

        filters.addSpacing(18)
        self.lbl_state = QLabel("État :")
        self.cmb_state = QComboBox()
        self.cmb_state.currentIndexChanged.connect(self.refresh)
        self.lbl_client = QLabel("Client :")
        self.cmb_client = QComboBox()
        self.cmb_client.addItem("TOUS", ALL)
        for c in CLIENTS:
            self.cmb_client.addItem(f"Client {c}", c)
        self.cmb_client.currentIndexChanged.connect(self.refresh)
        for w in (self.lbl_state, self.cmb_state, self.lbl_client, self.cmb_client):
            filters.addWidget(w)
        filters.addStretch()
        self.lbl_count = QLabel()
        self.lbl_count.setObjectName("subtitle")
        filters.addWidget(self.lbl_count)
        lay.addLayout(filters)

        # Tableau / message
        self.model = DetailsTableModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(24)

        self.placeholder = QLabel()
        self.placeholder.setObjectName("placeholder")
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setWordWrap(True)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(self.placeholder)
        lay.addWidget(self.stack, 1)

        splitter.addWidget(main)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)
        self._update_controls()

    # ------------------------------------------------------------ Import
    def choose_folder(self) -> None:
        start = self.settings.value("last_dir", str(Path.home() / "Documents"))
        folder = QFileDialog.getExistingDirectory(self, "Choisir un dossier de relève", start)
        if folder:
            self.open_folder(Path(folder))

    def open_folder(self, folder: Path) -> None:
        self.settings.setValue("last_dir", str(folder.parent))
        kind = detect_releve_type(folder)
        if kind in ("V1", "CPF"):
            QMessageBox.information(
                self, APP_TITLE,
                f"Relève {kind} détectée : ce type n'est pas encore pris en charge.\n"
                "Seules les relèves V2 sont analysées pour le moment.",
            )
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            releve = load_releve(folder)
        except NotAV2Releve as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_TITLE, str(exc))
            return
        except Exception as exc:  # fichier illisible, droits…
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, APP_TITLE, f"Impossible de lire la relève :\n{exc}")
            return
        QApplication.restoreOverrideCursor()

        self.releve = releve
        self.setWindowTitle(f"{APP_TITLE} — {folder.name}")
        self.nav.setEnabled(True)
        self.act_export.setEnabled(True)
        missing = [k for k in ("T", "EvNR", "EC", "R") if not releve.has_file(k)]
        msg = f"Relève NR {releve.nr} chargée : {len(releve.files)} fichier(s) de données"
        if missing:
            msg += f" — absents : {', '.join(missing)}"
        self.statusBar().showMessage(msg)

        self.view = View.ENERGY
        self.nav.setCurrentRow(0)
        self._update_controls()
        self.refresh()

    # Glisser-déposer d'un dossier
    def dragEnterEvent(self, event) -> None:  # noqa: N802 (API Qt)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.is_dir():
                self.open_folder(path)
                return
        QMessageBox.information(self, APP_TITLE, "Déposez un dossier de relève (pas un fichier).")

    # ------------------------------------------------------------ Événements
    def _on_view_changed(self, current: QListWidgetItem | None, _previous=None) -> None:
        if current is None:
            return
        self.view = current.data(Qt.ItemDataRole.UserRole)
        # Comme l'application : ∑ Clients par défaut pour l'énergie, client 01 sinon
        self.client = SUM if self.view is View.ENERGY else "01"
        self._update_controls()
        self.refresh()

    def _on_tab_changed(self, index: int) -> None:
        tabs = details.client_tabs(self.view)
        if 0 <= index < len(tabs):
            self.client = tabs[index]
            self.refresh()

    def _on_period_changed(self, idx: int) -> None:
        days = details.PERIOD_FILTERS[idx][1]
        if self.releve and days is not None and days > self.releve.total_days:
            self.statusBar().showMessage(
                f"Relève inférieure aux {days} jours du filtre demandé ({self.releve.total_days} jours).", 6000
            )
        self.days = days
        self.refresh()

    # ------------------------------------------------------------ Affichage
    def _update_controls(self) -> None:
        """Onglets et filtres visibles selon la vue (comme l'application)."""
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        tabs = details.client_tabs(self.view)
        for c in tabs:
            if c == SUM:
                self.tabs.addTab("∑ Clients")
            else:
                self.tabs.addTab(self.releve.client_label(c) if self.releve else f"Client {c}")
        if self.client in tabs:
            self.tabs.setCurrentIndex(tabs.index(self.client))
        self.tabs.setVisible(bool(tabs))
        self.tabs.blockSignals(False)

        states = details.STATE_FILTERS.get(self.view)
        self.cmb_state.blockSignals(True)
        self.cmb_state.clear()
        for s in states or []:
            self.cmb_state.addItem(s, s)
        self.cmb_state.blockSignals(False)
        self.lbl_state.setVisible(bool(states))
        self.cmb_state.setVisible(bool(states))

        show_client = details.has_client_filter(self.view)
        self.cmb_client.blockSignals(True)
        self.cmb_client.setCurrentIndex(0)
        self.cmb_client.blockSignals(False)
        self.lbl_client.setVisible(show_client)
        self.cmb_client.setVisible(show_client)

    def refresh(self) -> None:
        r = self.releve
        if r is None:
            return
        state = self.cmb_state.currentData() or ALL
        client_filter = self.cmb_client.currentData() if details.has_client_filter(self.view) else ALL
        table = details.build_table(r, self.view, self.client, self.days, state, client_filter or ALL)
        self.model.set_table(table)

        self.lbl_title.setText(f"NR {r.nr} — {self.view.value}")
        period = details.displayed_period(r, self.days)
        self.lbl_period.setText(f"{period.label()}   (relève du {r.start:%d/%m/%Y} au {r.end:%d/%m/%Y})")
        self.lbl_badge.setText(f"{period.days} jours")
        self.lbl_badge.show()
        info = []
        if r.voltage_inst:
            info.append(f"Tension instantanée : {r.voltage_inst}" + (f" (le {r.voltage_date})" if r.voltage_date else ""))
        if r.forfaits:
            info.append("Forfaits : " + ", ".join(f"Cl.{c} {f}" for c, f in sorted(r.forfaits.items())))
        self.lbl_info.setText("   •   ".join(info))

        self.lbl_count.setText(f"{len(table.rows)} ligne(s)")
        if table.rows:
            self.stack.setCurrentWidget(self.table)
        else:
            self._show_placeholder(table.empty_message)

    def _show_placeholder(self, text: str) -> None:
        self.placeholder.setText(text)
        self.stack.setCurrentWidget(self.placeholder)

    # ------------------------------------------------------------ Export
    def export_csv(self) -> None:
        table = self.model.table
        if not table.rows or self.releve is None:
            QMessageBox.information(self, APP_TITLE, "Le tableau affiché est vide.")
            return
        suffix = f"_{self.client}" if details.client_tabs(self.view) else ""
        default = f"{self.releve.folder.name}_{self.view.name.lower()}{suffix}.csv"
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter le tableau", str(Path(self.settings.value("last_dir", str(Path.home()))) / default),
            "CSV (*.csv)",
        )
        if not path:
            return
        # Séparateur « ; » et BOM UTF-8 : ouverture directe dans Excel (version française)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(table.columns)
            w.writerows(table.rows)
        self.statusBar().showMessage(f"Tableau exporté : {path}", 6000)
