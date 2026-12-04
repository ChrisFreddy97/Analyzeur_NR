"""Tableaux « Détails » d'une relève V2, identiques à ceux de l'application.

Sans dépendance à l'interface : construit les colonnes et les lignes à afficher
selon la vue, le client et les filtres choisis.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from .constants import CLIENTS
from .decoder import ClientEventRow, MeasureRow, NrEventRow, RechargeRow, Row
from .releve import ReleveV2

ALL = "TOUS"
SUM = "SUM"

# Couleurs (mêmes valeurs que l'application)
RED = "#F44336"
ORANGE = "#FF9800"
GREEN = "#4CAF50"
BLUE = "#2196F3"


class View(Enum):
    ENERGY = "Énergie"
    CREDIT = "Crédit"
    TENSION = "Tension"
    EVNR = "Évènements NR"
    EC = "Évènements clients"
    RECHARGE = "Recharges"


# Filtres de période proposés (jours) ; None = toute la relève
PERIOD_FILTERS: list[tuple[str, int | None]] = [
    ("7 j", 7), ("14 j", 14), ("30 j", 30), ("90 j", 90), ("Tout", None),
]
DEFAULT_PERIOD = 7  # comme l'application

STATE_FILTERS: dict[View, list[str]] = {
    View.EVNR: [ALL, "NORMAL", "Délestage Partiel", "Délestage Total"],
    View.EC: [ALL, "ACTIF", "INACTIF", "Crédit Nul", "Énergie Épuisée", "Surcharge", "Puissance Dépassée"],
}


def client_tabs(view: View) -> list[str]:
    """Onglets clients de la vue : « SUM » + clients pour l'énergie, clients pour le crédit."""
    if view is View.ENERGY:
        return [SUM, *CLIENTS]
    if view is View.CREDIT:
        return list(CLIENTS)
    return []


def has_client_filter(view: View) -> bool:
    return view in (View.EC, View.RECHARGE)


@dataclass
class Table:
    columns: list[str]
    rows: list[list[str]] = field(default_factory=list)
    # Couleur de texte par (ligne, colonne)
    colors: dict[tuple[int, int], str] = field(default_factory=dict)
    empty_message: str = "Aucune donnée disponible"


@dataclass
class Period:
    start: datetime
    end: datetime

    @property
    def days(self) -> int:
        return (self.end.date() - self.start.date()).days + 1

    def label(self) -> str:
        return f"Période : {self.start:%d/%m/%Y} au {self.end:%d/%m/%Y}"


def displayed_period(releve: ReleveV2, days: int | None) -> Period:
    """Période affichée : les N derniers jours de la relève (bornée à sa durée), ou toute la relève."""
    if days is None:
        return Period(releve.start, releve.end)
    effective = min(days, releve.total_days)
    start = datetime.combine(releve.end.date() - timedelta(days=effective - 1), datetime.min.time())
    return Period(start, releve.end)


def _in_period(rows: list[Row], releve: ReleveV2, days: int | None) -> list[Row]:
    """1. bornes du dossier ; 2. N derniers jours (fin − N × 24 h, comme l'application) ; tri du plus récent."""
    kept = [r for r in rows if r.ts is not None and releve.start <= r.ts <= releve.end]
    if days is not None:
        limit = releve.end - timedelta(days=days)
        kept = [r for r in kept if r.ts >= limit]  # type: ignore[operator]
    return sorted(kept, key=lambda r: r.ts, reverse=True)  # type: ignore[arg-type, return-value]


def build_table(
    releve: ReleveV2,
    view: View,
    client: str = "01",
    days: int | None = DEFAULT_PERIOD,
    state: str = ALL,
    client_filter: str = ALL,
) -> Table:
    if view is View.ENERGY:
        if client == SUM:
            return _energy_sum(releve, days)
        return _measures(releve, f"E{client}", days, "Val (Wh)", str,
                         f"Pas de fichier d'énergie pour le client {client}")
    if view is View.CREDIT:
        return _measures(releve, f"C{client}", days, "Val (Jours)", str,
                         f"Pas de fichier de crédit pour le client {client}")
    if view is View.TENSION:
        return _measures(releve, "T", days, "Val (V)", lambda v: f"{v / 1000.0:.1f}",
                         "Aucun fichier de tension (T_) dans la relève")
    if view is View.EVNR:
        return _nr_events(releve, days, state)
    if view is View.EC:
        return _client_events(releve, days, state, client_filter)
    return _recharges(releve, days, client_filter)


# ---------------------------------------------------------------------------

def _measures(releve: ReleveV2, key: str, days: int | None, header: str, fmt, missing: str) -> Table:
    table = Table(["Date", "Heure", header])
    if not releve.has_file(key):
        table.empty_message = missing
        return table
    for r in _in_period(releve.rows(key), releve, days):
        assert isinstance(r, MeasureRow)
        table.rows.append([r.date, r.time, fmt(r.value)])
    return table


def _energy_sum(releve: ReleveV2, days: int | None) -> Table:
    """∑ Clients : somme des 6 clients pour chaque horodatage."""
    table = Table(["Date", "Heure", "Val (Wh)"])
    keys = [f"E{c}" for c in CLIENTS if releve.has_file(f"E{c}")]
    if not keys:
        table.empty_message = "Aucune donnée d'énergie disponible pour les clients."
        return table

    totals: dict[datetime, int] = {}
    labels: dict[datetime, tuple[str, str]] = {}
    for key in keys:
        for r in releve.rows(key):
            if r.ts is not None and releve.start <= r.ts <= releve.end:
                assert isinstance(r, MeasureRow)
                totals[r.ts] = totals.get(r.ts, 0) + r.value
                labels[r.ts] = (r.date, r.time)

    stamps = sorted(totals, reverse=True)
    if days is not None:
        limit = releve.end - timedelta(days=days)
        stamps = [ts for ts in stamps if ts >= limit]
    for ts in stamps:
        date, time = labels[ts]
        table.rows.append([date, time, str(totals[ts])])
    return table


def _nr_events(releve: ReleveV2, days: int | None, state: str) -> Table:
    table = Table(["Date", "Heure", "État NR", "T.Batt"])
    if not releve.has_file("EvNR"):
        table.empty_message = "Aucun fichier d'évènements NR (EvNR_) dans la relève"
        return table
    for r in _in_period(releve.rows("EvNR"), releve, days):
        assert isinstance(r, NrEventRow)
        if state != ALL and state.lower() not in r.etat.lower():
            continue
        i = len(table.rows)
        table.rows.append([r.date, r.time, r.etat, r.t_batt])
        color = RED if "Total" in r.etat else ORANGE if "Partiel" in r.etat else GREEN
        table.colors[(i, 2)] = color
    return table


def _client_events(releve: ReleveV2, days: int | None, state: str, client_filter: str) -> Table:
    table = Table(["Date", "Heure", "Client", "État Client", "Courant"])
    if not releve.has_file("EC"):
        table.empty_message = "Aucun fichier d'évènements clients (EC_) dans la relève"
        return table
    for r in _in_period(releve.rows("EC"), releve, days):
        assert isinstance(r, ClientEventRow)
        # Filtre d'état sur les libellés exacts (« ACTIF » ne retient pas « INACTIF »)
        if state != ALL and state not in r.etat.split(", "):
            continue
        if client_filter != ALL and r.client != client_filter:
            continue
        i = len(table.rows)
        table.rows.append([r.date, r.time, f"Cl. {r.client}", r.etat, r.courant])
        if "Surcharge" in r.etat or "Dépassée" in r.etat:
            table.colors[(i, 3)] = RED
    return table


def _recharges(releve: ReleveV2, days: int | None, client_filter: str) -> Table:
    table = Table(["Date", "Heure", "Type", "ID.R", "Détails", "Infos"])
    if not releve.has_file("R"):
        table.empty_message = "Aucun fichier de recharges (R_) dans la relève"
        return table
    for r in _in_period(releve.rows("R"), releve, days):
        assert isinstance(r, RechargeRow)
        if client_filter != ALL and r.client != client_filter:
            continue
        i = len(table.rows)
        table.rows.append([r.date, r.time, r.type_code, r.id_recharge, r.details, r.infos])
        table.colors[(i, 2)] = BLUE
    return table
