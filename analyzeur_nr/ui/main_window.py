"""Fenêtre principale : import d'un dossier de relève, vues Technique / Commerciale et tableaux de détails."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSettings, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QStackedWidget, QTabBar, QTableView, QToolBar, QVBoxLayout, QWidget,
)

from .. import APP_NAME, __version__
from ..v1.conversion import load_v1_as_v2
from ..v1.releve import NotAV1Releve, is_v1_name, looks_like_v1
from ..v2 import details
from ..v2.commerciale import build_comm_summary
from ..v2.constants import CLIENTS
from ..v2.details import ALL, SUM, View
from ..v2.releve import NotAV2Releve, ReleveV2, is_v2_folder, load_releve
from ..v2.technique import build_tech_summary
from . import theme
from .comm_view import CommView
from .hourly_view import HourlyView, VoltageView
from .table_model import DetailsTableModel
from .tech_view import TechView
from .icon import Logo, app_icon
from .welcome import WelcomePage

APP_TITLE = f"{APP_NAME} {__version__}"

# Vues d'analyse (en plus des vues de détails de ``View``)
TECH = "Technique"
COMM = "Commerciale"
HOURLY = "Énergie horaire"
VOLTAGE = "Tension horaire"

# Vues de détails de la barre latérale. Crédit n'y est pas : il est déjà dans la vue Commerciale.
NAV_DETAILS = [v for v in View if v is not View.CREDIT]


def detect_releve_type(folder: Path) -> str | None:
    """« V2 », « V1 », « CPF » ou None."""
    if not folder.is_dir():
        return None
    if is_v2_folder(folder):
        return "V2"
    if looks_like_v1(folder):          # sous-dossiers ENERGIE, EVENT, SOLDE, TENS…
        return "V1"
    try:
        names = [p.name.upper() for p in folder.iterdir()]
    except OSError:
        return None
    if any(n.startswith("CPF_NR") for n in names):
        return "CPF"
    return None


# Tous les boutons de période (V2 et V1) ; seuls ceux du type de la relève ouverte sont visibles
ALL_PERIODS: list[tuple[str, int | None]] = sorted(
    dict(details.PERIOD_FILTERS_V1 + details.PERIOD_FILTERS).items(), key=lambda kv: (kv[1] is None, kv[1] or 0))


class _LoadSignals(QObject):
    done = Signal(int, object, object)        # jeton, relève, erreur


class _LoadTask(QRunnable):
    """Lecture et conversion d'une relève V1 hors du thread de l'interface (gros fichiers)."""

    def __init__(self, token: int, folder: Path, signals: _LoadSignals) -> None:
        super().__init__()
        self.token, self.folder, self.signals = token, folder, signals

    def run(self) -> None:
        try:
            result, error = load_v1_as_v2(self.folder), None
        except Exception as exc:
            result, error = None, exc
        try:
            self.signals.done.emit(self.token, result, error)
        except RuntimeError:          # fenêtre fermée entre-temps
            pass


def _view_name(view) -> str:
    return view if isinstance(view, str) else view.value


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.setAcceptDrops(True)

        self.releve: ReleveV2 | None = None
        self._load_token = 0              # chargement V1 en cours (les plus anciens sont ignorés)
        self._load_signals = _LoadSignals(self)
        self._load_signals.done.connect(self._on_v1_loaded)
        self.view: View | str = TECH      # vue par défaut, comme l'application
        self.client = "01"
        self.days: int | None = details.DEFAULT_PERIOD
        self.settings = QSettings("Nanoe", "AnalyseurNR")

        self._build_toolbar()
        self._build_ui()
        self.welcome.set_kind(str(self.settings.value("releve_kind", "V2")))
        self._show_welcome()

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self) -> None:
        tb = self.toolbar = QToolBar("Principal")
        tb.setMovable(False)
        tb.toggleViewAction().setVisible(False)    # pas de menu pour masquer la barre
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)

        tb.addWidget(Logo(26))
        brand = QLabel(APP_TITLE)
        brand.setObjectName("brand")
        tb.addWidget(brand)

        act_import = QAction("Importer un dossier…", self)
        act_import.setShortcut(QKeySequence.StandardKey.Open)
        act_import.setToolTip("Importer un dossier de relève (Ctrl+O)")
        act_import.triggered.connect(self.choose_folder)
        tb.addAction(act_import)
        self.addAction(act_import)
        act_close = QAction("Fermer la relève", self)
        act_close.setShortcut(QKeySequence.StandardKey.Close)
        act_close.triggered.connect(self.close_releve)
        self.addAction(act_close)              # Ctrl+O aussi sur la page d'accueil (barre masquée)

    def _build_ui(self) -> None:
        # Deux pages : accueil (aucune relève ouverte) et espace de travail
        self.pages = QStackedWidget()
        self.welcome = WelcomePage()
        self.welcome.import_clicked.connect(self.choose_folder)
        self.welcome.kind_changed.connect(lambda k: self.settings.setValue("releve_kind", k))
        self.pages.addWidget(self.welcome)

        # Page d'attente pendant la lecture d'une relève V1
        self.loading = QWidget()
        self.loading.setObjectName("page")
        ll = QVBoxLayout(self.loading)
        ll.addStretch()
        self.lbl_loading = QLabel()
        self.lbl_loading.setObjectName("placeholder")
        self.lbl_loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ll.addWidget(self.lbl_loading)
        busy = QProgressBar()
        busy.setRange(0, 0)
        busy.setFixedWidth(280)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(busy)
        row.addStretch()
        ll.addLayout(row)
        ll.addStretch()
        self.pages.addWidget(self.loading)

        central = self.workspace = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barre latérale : relève ouverte, analyses puis détails (comme le menu de l'application)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(240)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 14, 12, 12)
        side.setSpacing(8)
        releve_card = QFrame()
        releve_card.setObjectName("releveCard")
        rc = QVBoxLayout(releve_card)
        rc.setContentsMargins(14, 10, 14, 11)
        rc.setSpacing(2)
        self.lbl_side_nr = QLabel()
        self.lbl_side_nr.setObjectName("releveNr")
        self.lbl_side_info = QLabel()
        self.lbl_side_info.setObjectName("releveInfo")
        # Hauteurs minimales : la taille des polices vient de la feuille de style
        self.lbl_side_nr.setMinimumHeight(24)
        self.lbl_side_info.setMinimumHeight(36)
        rc.addWidget(self.lbl_side_nr)
        rc.addWidget(self.lbl_side_info)
        # Durée totale de la relève (ex. « 31 jours de relève »), sous les dates
        days_row = QHBoxLayout()
        self.lbl_side_days = QLabel()
        self.lbl_side_days.setObjectName("releveDays")
        self.lbl_side_days.setMinimumHeight(24)
        days_row.addWidget(self.lbl_side_days)
        days_row.addStretch()
        rc.addSpacing(4)
        rc.addLayout(days_row)
        side.addWidget(releve_card)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._add_nav_section("ANALYSE")
        for v in (TECH, COMM, HOURLY, VOLTAGE):
            self._add_nav_item(v)
        # Section Détails repliée : un clic sur son titre l'ouvre ou la referme
        self.details_header = self._add_nav_section("DÉTAILS", clickable=True)
        self.details_items = [self._add_nav_item(v) for v in NAV_DETAILS]
        self._set_details_open(False)
        self._select_nav(self.view)
        self.nav.currentItemChanged.connect(self._on_view_changed)
        self.nav.itemClicked.connect(self._on_nav_clicked)
        side.addWidget(self.nav, 1)
        btn_other = QPushButton("Ouvrir une autre relève")
        btn_other.setObjectName("ghost")
        btn_other.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_other.clicked.connect(self.choose_folder)
        side.addWidget(btn_other)
        btn_close = QPushButton("Fermer la relève")
        btn_close.setObjectName("closeReleve")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setToolTip("Fermer la relève et revenir à l'accueil (Ctrl+W)")
        btn_close.clicked.connect(self.close_releve)
        side.addWidget(btn_close)
        root.addWidget(sidebar)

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
        for idx, (label, days) in enumerate(ALL_PERIODS):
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
        self.voltage_view = VoltageView()
        self.voltage_view.changed.connect(self._update_header)

        self.stack = QStackedWidget()
        for w in (self.table, self.placeholder, self.tech_view, self.comm_view, self.hourly_view,
                  self.voltage_view):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)

        root.addWidget(main, 1)
        self.pages.addWidget(self.workspace)
        self.setCentralWidget(self.pages)
        self._update_controls()

    def _show_welcome(self) -> None:
        """Accueil : ni barre latérale, ni filtres, ni barre d'outils ; import au centre."""
        self.pages.setCurrentWidget(self.welcome)
        self.toolbar.hide()
        self.statusBar().hide()

    def close_releve(self) -> None:
        """Ferme la relève en cours et revient à l'accueil."""
        self._load_token += 1             # un chargement V1 en cours ne s'affichera pas
        if self.releve is None and self.pages.currentWidget() is not self.loading:
            return
        self.releve = None
        self.setWindowTitle(APP_TITLE)
        self._show_welcome()


    def _add_nav_section(self, title: str, clickable: bool = False) -> QListWidgetItem:
        item = QListWidgetItem(title)
        # Titre cliquable (pour replier la section) mais jamais sélectionné
        item.setFlags(Qt.ItemFlag.ItemIsEnabled if clickable else Qt.ItemFlag.NoItemFlags)
        item.setData(Qt.ItemDataRole.UserRole + 1, title)
        font = item.font()
        font.setPointSizeF(8)
        font.setBold(True)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.2)
        item.setFont(font)
        item.setSizeHint(QSize(0, 34))
        if clickable:
            item.setForeground(QColor(theme.MUTED))
            item.setToolTip("Afficher ou masquer les tableaux de détails")
        self.nav.addItem(item)
        return item

    def _add_nav_item(self, view: View | str) -> QListWidgetItem:
        item = QListWidgetItem(_view_name(view))
        item.setData(Qt.ItemDataRole.UserRole, view)
        item.setSizeHint(QSize(0, 36))
        self.nav.addItem(item)
        return item

    def _set_details_open(self, open_: bool) -> None:
        self.details_open = open_
        title = self.details_header.data(Qt.ItemDataRole.UserRole + 1)
        self.details_header.setText(f"{title}   {'▾' if open_ else '▸'}")
        for item in self.details_items:
            item.setHidden(not open_)

    def _on_nav_clicked(self, item: QListWidgetItem) -> None:
        if item is not self.details_header:
            return
        # Ne pas replier la section si la vue affichée en fait partie
        if self.details_open and isinstance(self.view, View):
            return
        self._set_details_open(not self.details_open)

    def _select_nav(self, view: View | str) -> None:
        for i in range(self.nav.count()):
            item = self.nav.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == view:
                if item in self.details_items and not self.details_open:
                    self._set_details_open(True)
                self.nav.setCurrentRow(i)
                return

    # ------------------------------------------------------------ Import
    def choose_folder(self) -> None:
        start = self.settings.value("last_dir", str(Path.home() / "Documents"))
        title = ("Choisir le dossier de la relève V1 (nommé NR suivi du numéro, ex. NR12)"
                 if self.welcome.kind == "V1" else "Choisir le dossier de la relève V2")
        folder = QFileDialog.getExistingDirectory(self, title, start)
        if folder:
            self.open_folder(Path(folder))

    def open_folder(self, folder: Path) -> None:
        self.settings.setValue("last_dir", str(folder.parent))
        kind = self._check_kind(folder)
        if kind is None:
            return
        if kind == "V1":
            self._open_v1(folder)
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
        self._load_token += 1
        self._show_releve(releve)

    def _show_releve(self, releve: ReleveV2) -> None:
        """Affiche une relève V2, ou V1 convertie : mêmes vues, même présentation."""
        self.releve = releve
        suffix = " (V1)" if releve.version == "V1" else ""
        self.setWindowTitle(f"{APP_TITLE} — {releve.folder.name}{suffix}")
        self.pages.setCurrentWidget(self.workspace)
        self.toolbar.show()
        self.statusBar().show()
        self.lbl_side_nr.setText(f"NR {releve.nr}")
        self.lbl_side_info.setText(f"Relève {releve.version}\n{releve.start:%d/%m/%Y} → {releve.end:%d/%m/%Y}")
        n = releve.total_days
        self.lbl_side_days.setText(f"{n} jour{'s' if n > 1 else ''} de relève")
        missing = [k for k in ("T", "EvNR", "EC", "R") if not releve.has_file(k)]
        if releve.version == "V1":
            lines = sum(len(v) for v in releve.data.values())
            msg = f"Relève V1 NR {releve.nr} chargée : {lines:,} lignes".replace(",", " ")
            names = {"T": "TENS", "EvNR": "EVENT", "EC": "EVENT", "R": "RECHARGE"}
            missing = sorted({names[k] for k in missing})
        else:
            msg = f"Relève NR {releve.nr} chargée : {len(releve.files)} fichier(s) de données"
        if missing:
            msg += f" — absents : {', '.join(missing)}"
        if releve.ignored_rows:
            msg += (f" — {releve.ignored_rows:,} ligne(s) à date fausse (avant 2017, horloge "
                    "du contrôleur déréglée) ignorée(s)").replace(",", " ")
        self.statusBar().showMessage(msg)

        self.hourly_view.set_releve(releve)
        self.voltage_view.set_releve(releve)
        # Vue Technique à l'ouverture, comme l'application
        self.view = TECH
        self.client = "01"
        self._update_period_buttons()
        self.nav.blockSignals(True)
        self._set_details_open(False)
        self._select_nav(TECH)
        self.nav.blockSignals(False)
        self._update_controls()
        self.refresh()

    def _check_kind(self, folder: Path) -> str | None:
        """Type à analyser : celui coché sur l'accueil, s'il correspond au contenu du dossier. Sinon
        l'utilisateur choisit de changer de type ou d'annuler. None : import abandonné."""
        chosen = self.welcome.kind
        found = detect_releve_type(folder)
        if found == "CPF":
            QMessageBox.information(self, APP_TITLE, "Relève CPF détectée : ce type n'est pas encore pris en charge.")
            return None
        if found is None or found == chosen:
            return chosen
        if found == "V1":
            text = (f"Vous avez coché « Relève V2 », mais le dossier « {folder.name} » contient une relève V1 "
                    "(sous-dossiers ENERGIE, EVENT, SOLDE, TENS…).\n\nL'analyser comme une relève V1 ?")
        else:
            text = (f"Vous avez coché « Relève V1 », mais le dossier « {folder.name} » est une relève V2 "
                    "(fichiers E, C, T…).\n\nL'analyser comme une relève V2 ?")
        answer = QMessageBox.question(self, APP_TITLE, text,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return None
        self.welcome.set_kind(found, emit=True)
        return found

    def _open_v1(self, folder: Path) -> None:
        """Relève V1 : lue et convertie en relève V2 dans un autre thread (les fichiers peuvent compter
        des dizaines de milliers de lignes) ; la fenêtre reste utilisable et affiche une page d'attente."""
        self._load_token += 1
        self._load_folder = folder
        self.releve = None
        self.lbl_loading.setText(f"Lecture de la relève V1 « {folder.name} »…")
        self.pages.setCurrentWidget(self.loading)
        self.toolbar.show()
        self.statusBar().show()
        self.statusBar().showMessage("Lecture des fichiers ENERGIE, SOLDE, TENS, EVENT, RECHARGE…")
        QThreadPool.globalInstance().start(_LoadTask(self._load_token, folder, self._load_signals))

    def _on_v1_loaded(self, token: int, releve, error) -> None:
        if token != self._load_token:             # chargement abandonné (autre relève, fermeture)
            return
        if error is not None:
            self._show_welcome()
            if isinstance(error, NotAV1Releve):
                box = QMessageBox(QMessageBox.Icon.Warning, APP_TITLE, str(error), parent=self)
                if not is_v1_name(self._load_folder.name):
                    box.setInformativeText("Exemple : renommez « NR12 copie » ou « NR12_010526 » en « NR12 ».")
                box.exec()
            else:
                QMessageBox.critical(self, APP_TITLE, f"Impossible de lire la relève :\n{error}")
            return
        self._show_releve(releve)

    # Glisser-déposer d'un dossier
    def dragEnterEvent(self, event) -> None:  # noqa: N802 (API Qt)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.welcome.drop.set_active(True)

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802
        self.welcome.drop.set_active(False)

    def dropEvent(self, event) -> None:  # noqa: N802
        self.welcome.drop.set_active(False)
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.is_dir():
                self.open_folder(path)
                return
        QMessageBox.information(self, APP_TITLE, "Déposez un dossier de relève (pas un fichier).")

    # ------------------------------------------------------------ Événements
    def _on_view_changed(self, current: QListWidgetItem | None, _previous=None) -> None:
        if current is None or current.data(Qt.ItemDataRole.UserRole) is None:
            # Clic sur un titre de section : la vue affichée reste sélectionnée
            self.nav.blockSignals(True)
            self._select_nav(self.view)
            self.nav.blockSignals(False)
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
        self.days = ALL_PERIODS[idx][1]
        self.refresh()

    def _update_period_buttons(self) -> None:
        """Filtres de période selon la durée de la relève : ceux plus longs qu'elle sont désactivés."""
        r = self.releve
        if r is None:
            return
        self.days = details.valid_period(r, self.days)
        for idx, (label, days) in enumerate(ALL_PERIODS):
            b = self.period_group.button(idx)
            enabled = details.period_enabled(r, days)
            b.setEnabled(enabled)
            b.setChecked(days == self.days)
            b.setToolTip("" if enabled else
                         f"La relève ne dure que {r.total_days} jour{'s' if r.total_days > 1 else ''}")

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
        # Les vues horaires ont leur propre intervalle (7 jours au plus)
        show_period = self.view not in (HOURLY, VOLTAGE)
        self.lbl_period_filter.setVisible(show_period)
        filters = details.period_filters(self.releve) if self.releve else details.PERIOD_FILTERS
        for idx, (_label, days) in enumerate(ALL_PERIODS):
            self.period_group.button(idx).setVisible(show_period and (_label, days) in filters)

    def refresh(self) -> None:
        r = self.releve
        if r is None:
            return

        self._update_header()

        if self.view == HOURLY:
            self.stack.setCurrentWidget(self.hourly_view)
            return
        if self.view == VOLTAGE:
            self.stack.setCurrentWidget(self.voltage_view)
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
        hourly = {HOURLY: self.hourly_view, VOLTAGE: self.voltage_view}.get(self.view)
        if hourly is not None and hourly.data is not None:
            d = hourly.data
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
