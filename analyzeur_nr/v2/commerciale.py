"""Vue « Commerciale » d'une relève V2 (un client), sans interface.

Portage de ``AnalysisResultActivity.displayCommSummary`` et ``calculateCommAnalysis`` :
  * consommation journalière comparée à l'énergie de base du forfait (normal / tolérance / hors) ;
  * évolution du crédit (dernière valeur de chaque jour) ;
  * historique des évènements du client (alertes) et de ses recharges.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .constants import DEFAULT_BASE_WH, FORFAIT_BASE_WH
from .decoder import ClientEventRow, MeasureRow, RechargeRow, Row
from .details import BLUE, GREEN, ORANGE, RED
from .releve import ReleveV2

GRAY = "#9E9E9E"
LIGHT_BLUE = "#03A9F4"
DARK_GREEN = "#2E7D32"

# Seuils de consommation par rapport à l'énergie de base du forfait
NORMAL_RATIO = 0.85
TOLERANCE_RATIO = 1.15

NO_DATA_MESSAGE = "Aucun fichier enregistré pour ce client (Énergie, Crédit, Évènements et Recharge)"


@dataclass
class DayEnergy:
    date: str
    energy: int               # énergie max du jour (Wh)
    color: str                # vert / orange / rouge selon le forfait, gris si nulle


@dataclass
class CreditPoint:
    date: str
    value: int                # crédit restant (jours), dernière valeur du jour


@dataclass
class EventSummary:
    name: str                 # ex. « Crédit Nul »
    days: int                 # jours avec cet évènement
    total_days: int
    color: str

    @property
    def percent(self) -> float:
        return self.days / self.total_days * 100


@dataclass
class RechargeItem:
    date: str
    time: str
    id_recharge: str
    days_added: int
    forfait: str
    color: str


@dataclass
class Consumption:
    max_e: int
    avg_e: float
    avg_percent: float        # moyenne / énergie de base × 100
    with_conso: int           # jours avec consommation
    without_conso: int
    normal: int               # jours ≤ 85 % de la base
    tolerance: int            # jours ≤ 115 %
    out: int                  # jours > 115 %


@dataclass
class CommSummary:
    client: str
    forfait: str              # « -- » si inconnu
    base_wh: float
    no_data: bool = False
    analyzed_days: list[str] = field(default_factory=list)   # jours analysés, du plus ancien au plus récent
    energy_message: str | None = None                        # si pas d'analyse de consommation
    consumption: Consumption | None = None
    energy_days: list[DayEnergy] = field(default_factory=list)
    credit_message: str | None = None                        # si pas de courbe de crédit
    credit: list[CreditPoint] = field(default_factory=list)  # du plus ancien au plus récent
    events: list[EventSummary] = field(default_factory=list)
    recharges: list[RechargeItem] = field(default_factory=list)  # du plus récent au plus ancien

    @property
    def period_label(self) -> str:
        if not self.analyzed_days:
            return "--"
        return f"{self.analyzed_days[0][:5]} → {self.analyzed_days[-1][:5]}"

    @property
    def normal_limit(self) -> int:
        return int(self.base_wh * NORMAL_RATIO)

    @property
    def tolerance_limit(self) -> int:
        return int(self.base_wh * TOLERANCE_RATIO)


def energy_color(energy: int, base: float) -> str:
    if energy <= 0:
        return GRAY
    if energy <= base * NORMAL_RATIO:
        return GREEN
    if energy <= base * TOLERANCE_RATIO:
        return ORANGE
    return RED


def event_color(name: str) -> str:
    if "Crédit Nul" in name:
        return ORANGE
    if "Puissance" in name:
        return BLUE
    if "Énergie Épuisée" in name:
        return LIGHT_BLUE
    if "Surcharge" in name:
        return RED
    return DARK_GREEN


def credit_color(days: float) -> str:
    """Couleur d'une barre de crédit (CreditChartView de l'application)."""
    if days < 7:
        return ORANGE
    if days <= 28:
        return BLUE
    return GREEN


def credit_axis_max(real_max: float) -> float:
    """Haut de l'axe Y du crédit : max + 2 (ou + 10 % au-delà de 40), arrondi au multiple de 4."""
    target = real_max + 2 if real_max < 40 else real_max * 1.10
    return max(math.ceil(target / 4) * 4, 4)


def recharge_color(days_added: int) -> str:
    if 1 <= days_added <= 6:
        return ORANGE
    if days_added > 28:
        return GREEN
    return BLUE


def _day_start(ts: datetime) -> datetime:
    return datetime(ts.year, ts.month, ts.day)


def _valid(rows: list[Row]) -> list[Row]:
    return [r for r in rows if r.ts is not None]


def build_comm_summary(releve: ReleveV2, client: str, days: int | None) -> CommSummary:
    forfait = releve.forfaits.get(client, "Inconnu")
    base = FORFAIT_BASE_WH.get(forfait, DEFAULT_BASE_WH)
    summary = CommSummary(client=client, forfait="--" if forfait == "Inconnu" else forfait, base_wh=base)

    # Crédit : bornes du dossier, puis N derniers jours (fin − N × 24 h), dans l'ordre chronologique
    credit_rows = [r for r in _valid(releve.rows(f"C{client}")) if releve.start <= r.ts <= releve.end]
    if days is not None:
        limit = releve.end - timedelta(days=days)
        credit_rows = [r for r in credit_rows if r.ts >= limit]
    credit_rows.sort(key=lambda r: r.ts)

    energy_rows = _valid(releve.rows(f"E{client}"))
    events = [
        r for r in _valid(releve.rows("EC"))
        if isinstance(r, ClientEventRow) and r.client == client and "actif" not in r.etat.lower()
    ]
    recharges = [
        r for r in _valid(releve.rows("R"))
        if isinstance(r, RechargeRow) and r.is_recharge and r.client == client
    ]

    # Filtre commun : N derniers jours avant la donnée la plus récente du client
    if days is not None:
        everything = credit_rows + energy_rows + events + recharges
        latest = max((r.ts for r in everything), default=None)
        limit = _day_start(latest) - timedelta(days=days - 1) if latest else None
        if limit is not None:
            energy_rows = [r for r in energy_rows if r.ts >= limit]
            events = [r for r in events if r.ts >= limit]
            recharges = [r for r in recharges if r.ts >= limit]

    if not (credit_rows or energy_rows or events or recharges):
        summary.no_data = True
        return summary

    # Jours analysés : ceux du crédit, sinon ceux de l'énergie
    source = credit_rows if credit_rows else sorted(energy_rows, key=lambda r: r.ts)
    seen: dict[str, None] = {}
    for r in source:
        seen.setdefault(r.date, None)
    summary.analyzed_days = list(seen)
    total_days = max(len(summary.analyzed_days), 1)

    # Crédit : dernière valeur de chaque jour
    if credit_rows:
        last: dict[str, int] = {}
        for r in credit_rows:
            assert isinstance(r, MeasureRow)
            last[r.date] = r.value
        summary.credit = [CreditPoint(d, v) for d, v in last.items()]
    else:
        summary.credit_message = (
            "Aucune donnée disponible" if releve.has_file(f"C{client}") else "Fichier crédit client non disponible"
        )

    # Évènements : un résumé par type d'alerte
    groups: dict[str, set[str]] = {}
    for ev in events:
        for name in ev.etat.split(", "):
            if name not in ("ACTIF", "INACTIF"):
                groups.setdefault(name, set()).add(ev.date)
    summary.events = [EventSummary(n, len(d), total_days, event_color(n)) for n, d in groups.items()]

    # Recharges du client
    for r in sorted(recharges, key=lambda r: r.ts, reverse=True):
        credit_part = r.details.split("+")[-1].replace("Cred.", "").strip()
        try:
            added = int(credit_part)
        except ValueError:
            added = 0
        summary.recharges.append(RechargeItem(
            date=r.date, time=r.time, id_recharge=r.id_recharge, days_added=added,
            forfait=r.infos.split("|")[-1].strip() or "--", color=recharge_color(added),
        ))

    # Consommation
    if not energy_rows:
        summary.energy_message = (
            "Aucune donnée disponible" if releve.has_file(f"E{client}") else "Fichier énergie du client non disponible"
        )
        return summary

    daily_max: dict[str, int] = {}
    for r in energy_rows:
        assert isinstance(r, MeasureRow)
        daily_max[r.date] = max(daily_max.get(r.date, 0), r.value)
    values = [daily_max.get(d, 0) for d in summary.analyzed_days]
    if not values:
        return summary

    avg = sum(values) / len(values)
    normal = sum(1 for e in values if e <= base * NORMAL_RATIO)
    tolerance = sum(1 for e in values if base * NORMAL_RATIO < e <= base * TOLERANCE_RATIO)
    with_conso = sum(1 for e in values if e > 0)
    summary.consumption = Consumption(
        max_e=max(values),
        avg_e=avg,
        avg_percent=avg / base * 100 if base > 0 else 0.0,
        with_conso=with_conso,
        without_conso=len(values) - with_conso,
        normal=normal,
        tolerance=tolerance,
        out=len(values) - normal - tolerance,
    )
    summary.energy_days = [
        DayEnergy(d, e, energy_color(e, base)) for d, e in zip(summary.analyzed_days, values)
    ]
    return summary
