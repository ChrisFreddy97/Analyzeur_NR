"""Fenêtre principale : import d'un dossier de relève, vues Technique / Commerciale et tableaux de détails."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QTabBar, QTableView, QToolBar, QVBoxLayout, QWidget,
)

from ..v2 import details
from ..v2.commerciale import build_comm_summary
from ..v2.constants import CLIENTS
from ..v2.details import ALL, SUM, View
from ..v2.releve import NotAV2Releve, ReleveV2, is_v2_folder, load_releve
from ..v2.technique import build_tech_summary
from . import theme
from .comm_view import CommView
from .hourly_view import HourlyView
from .table_model import DetailsTableModel
from .tech_view import TechView

APP_TITLE = "Analyseur NR"

# Vues d'analyse (en plus des vues de détails de ``View``)
TECH = "Technique"
COMM = "Commerciale"
HOURLY = "Énergie horaire"

# Vues de détails de la barre latérale. Crédit n'y est pas : il est déjà dans la vue Commerciale.
NAV_DETAILS = [v for v in View if v is not View.CREDIT]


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


def _view_name(view) -> str:
    return view if isinstance(view, str) else view.value


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 820)
        self.setAcceptDrops(True)

        self.releve: ReleveV2 | None = None
        self.view: View | str = TECH      # vue par défaut, comme l'application
        self.client = "01"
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
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)

        brand = QLabel("Analyseur NR")
        brand.setObjectName("brand")
        tb.addWidget(brand)

        act_import = QAction("Importer un dossier…", self)
        act_import.setShortcut(QKeySequence.StandardKey.Open)
        act_import.setToolTip("Importer un dossier de relève (Ctrl+O)")
        act_import.triggered.connect(self.choose_folder)
        tb.addAction(act_import)

    def _build_ui(self) -> None:
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barre latérale : analyses puis détails (comme le menu de l'application)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(230)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._add_nav_section("ANALYSE")
        for v in (TECH, COMM, HOURLY):
            self._add_nav_item(v)
        self._add_nav_section("DÉTAILS")
        for v in NAV_DETAILS:
            self._add_nav_item(v)
        self._select_nav(self.view)
        self.nav.currentItemChanged.connect(self._on_view_changed)
        self.nav.setEnabled(False)
        root.addWidget(self.nav)

        # Zone principale
        main = QWidget()
        main.setObjectName("page")
        lay = QVBoxLayout(main)
        lay.setContentsMargins(24, 16, 20, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        self.lbl_title = QLabel(APP_TITLE)
        self.lbl_title.setObjectName("title")
        self.lbl_badge = QLabel()
        self.lbl_badge.setObjectName("badge")
        self.lbl_badge.hide()
        head.addWidget(self.lbl_title)
        head.addSpacing(6)
        head.addWidget(self.lbl_badge)
        head.addStretch()
        lay.addLayout(head)

        # Une seule ligne : période affichée, dates de la relève, tension instantanée
        # (les forfaits sont dans les onglets clients, inutile de les répéter ici)
        self.lbl_period = QLabel()
        self.lbl_period.setObjectName("subtitle")
        self.lbl_period.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.lbl_period)

        # Onglets clients (Énergie : ∑ Clients + 6 clients ; Crédit et Commerciale : 6 clients)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        lay.addWidget(self.tabs)

        # Filtres
        filters = QHBoxLayout()
        filters.setSpacing(6)
        self.lbl_period_filter = QLabel("Période")
        filters.addWidget(self.lbl_period_filter)
        self.period_group = QButtonGroup(self)
        self.period_group.setExclusive(True)
        for idx, (label, days) in enumerate(details.PERIOD_FILTERS):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setChecked(days == self.days)
            self.period_group.addButton(b, idx)
            filters.addWidget(b)
        self.period_group.idClicked.connect(self._on_period_changed)

        filters.addSpacing(18)
        self.lbl_state = QLabel("État")
        self.cmb_state = QComboBox()
        self.cmb_state.currentIndexChanged.connect(self.refresh)
        self.lbl_client = QLabel("Client")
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
        lay.addSpacing(4)

        # Pages : tableau de détails, message, vue Technique, vue Commerciale
        self.model = DetailsTableModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.verticalHeader().hide()

        self.placeholder = QLabel()
        self.placeholder.setObjectName("placeholder")
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setWordWrap(True)

        self.tech_view = TechView()
        self.comm_view = CommView()
        self.hourly_view = HourlyView()
        self.hourly_view.changed.connect(self._update_header)

        self.stack = QStackedWidget()
        for w in (self.table, self.placeholder, self.tech_view, self.comm_view, self.hourly_view):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)

        root.addWidget(main, 1)
        self.setCentralWidget(central)
        self._update_controls()

    def _add_nav_section(self, title: str) -> None:
        item = QListWidgetItem(title)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setPointSizeF(8)
        font.setBold(True)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.2)
        item.setFont(font)
        item.setSizeHint(QSize(0, 34))
        self.nav.addItem(item)

    def _add_nav_item(self, view: View | str) -> None:
        item = QListWidgetItem(_view_name(view))
        item.setData(Qt.ItemDataRole.UserRole, view)
        self.nav.addItem(item)

    def _select_nav(self, view: View | str) -> None:
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.ItemDataRole.UserRole) == view:
                self.nav.setCurrentRow(i)
                return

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
        missing = [k for k in ("T", "EvNR", "EC", "R") if not releve.has_file(k)]
        msg = f"Relève NR {releve.nr} chargée : {len(releve.files)} fichier(s) de données"
        if missing:
            msg += f" — absents : {', '.join(missing)}"
        self.statusBar().showMessage(msg)

        self.hourly_view.set_releve(releve)
        # Vue Technique à l'ouverture, comme l'application
        self.view = TECH
        self.client = "01"
        self.nav.blockSignals(True)
        self._select_nav(TECH)
        self.nav.blockSignals(False)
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
        if current is None or current.data(Qt.ItemDataRole.UserRole) is None:
            return
        self.view = current.data(Qt.ItemDataRole.UserRole)
        # Comme l'application : ∑ Clients par défaut pour l'énergie, client 01 sinon
        self.client = SUM if self.view is View.ENERGY else ("01" if self.client == SUM else self.client)
        self._update_controls()
        self.refresh()

    def _client_tabs(self) -> list[str]:
        if self.view == COMM:
            return list(CLIENTS)
        if isinstance(self.view, View):
            return details.client_tabs(self.view)
        return []

    def _on_tab_changed(self, index: int) -> None:
        tabs = self._client_tabs()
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
        tabs = self._client_tabs()
        if tabs and self.client not in tabs:
            self.client = tabs[0]
        for c in tabs:
            if c == SUM:
                self.tabs.addTab("∑ Clients")
            else:
                self.tabs.addTab(self.releve.client_label(c) if self.releve else f"Client {c}")
        if self.client in tabs:
            self.tabs.setCurrentIndex(tabs.index(self.client))
        self.tabs.setVisible(bool(tabs))
        self.tabs.blockSignals(False)

        is_details = isinstance(self.view, View)
        states = details.STATE_FILTERS.get(self.view) if is_details else None
        self.cmb_state.blockSignals(True)
        self.cmb_state.clear()
        for s in states or []:
            self.cmb_state.addItem(s, s)
        self.cmb_state.blockSignals(False)
        self.lbl_state.setVisible(bool(states))
        self.cmb_state.setVisible(bool(states))

        show_client = is_details and details.has_client_filter(self.view)
        self.cmb_client.blockSignals(True)
        self.cmb_client.setCurrentIndex(0)
        self.cmb_client.blockSignals(False)
        self.lbl_client.setVisible(show_client)
        self.cmb_client.setVisible(show_client)
        self.lbl_count.setVisible(is_details)
        # La vue Énergie horaire a son propre intervalle (7 jours au plus)
        show_period = self.view != HOURLY
        self.lbl_period_filter.setVisible(show_period)
        for b in self.period_group.buttons():
            b.setVisible(show_period)

    def refresh(self) -> None:
        r = self.releve
        if r is None:
            return

        self._update_header()

        if self.view == HOURLY:
            self.stack.setCurrentWidget(self.hourly_view)
            return
        if self.view == TECH:
            self.tech_view.set_summary(build_tech_summary(r, self.days))
            self.stack.setCurrentWidget(self.tech_view)
            return
        if self.view == COMM:
            self.comm_view.set_summary(build_comm_summary(r, self.client, self.days))
            self.stack.setCurrentWidget(self.comm_view)
            return

        state = self.cmb_state.currentData() or ALL
        client_filter = self.cmb_client.currentData() if details.has_client_filter(self.view) else ALL
        table = details.build_table(r, self.view, self.client, self.days, state, client_filter or ALL)
        self.model.set_table(table)
        self.lbl_count.setText(f"{len(table.rows)} ligne(s)")
        if table.rows:
            self.stack.setCurrentWidget(self.table)
        else:
            self._show_placeholder(table.empty_message)

    def _update_header(self) -> None:
        """Titre, badge du nombre de jours et ligne période / relève / tension instantanée."""
        r = self.releve
        if r is None:
            return
        self.lbl_title.setText(f"NR {r.nr} — {_view_name(self.view)}")
        period = details.displayed_period(r, self.days)
        if self.view == HOURLY and self.hourly_view.data is not None:
            d = self.hourly_view.data
            period = details.Period(datetime.combine(d.start, datetime.min.time()),
                                    datetime.combine(d.end, datetime.max.time()))
        self.lbl_badge.setText(f"{period.days} jour{'s' if period.days > 1 else ''}")
        self.lbl_badge.show()

        def item(label: str, value: str) -> str:
            return f"{label}&nbsp; <span style='color:{theme.TEXT}; font-weight:600'>{value}</span>"

        parts = [item("Période", f"{period.start:%d/%m/%Y} → {period.end:%d/%m/%Y}")]
        if period.start.date() != r.start.date():
            parts.append(item("Relève", f"{r.start:%d/%m/%Y} → {r.end:%d/%m/%Y}"))
        if r.voltage_inst:
            when = f" ({r.voltage_date})" if r.voltage_date else ""
            parts.append(item("Tension instantanée", f"{r.voltage_inst}{when}"))
        self.lbl_period.setText("&nbsp;&nbsp;&nbsp;·&nbsp;&nbsp;&nbsp;".join(parts))

    def _show_placeholder(self, text: str) -> None:
        self.placeholder.setText(text)
        self.stack.setCurrentWidget(self.placeholder)
