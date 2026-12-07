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

from .constants import DEFAULT_BASE_WH, FORFAIT_BASE_WH, FORFAIT_UNKNOWN, is_unknown_forfait
from .decoder import ClientEventRow, MeasureRow, RechargeRow, Row
from .evenements import (  # noqa: F401  (réexportés pour la vue)
    EVENT_COLORS, EventSummary, build_event_summary, event_calendar, format_duration,
)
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


# Types d'alerte client, toujours affichés et dans cet ordre (même ceux à zéro)
EVENT_TYPES = ("Crédit Nul", "Énergie Épuisée", "Surcharge", "Puissance Dépassée")
# Unité de la valeur relevée avec chaque type d'alerte (rien pour Crédit nul)
EVENT_UNITS = {"Énergie Épuisée": "Wh", "Surcharge": "A", "Puissance Dépassée": "A"}
@dataclass
class RechargeItem:
    date: str
    time: str
    id_recharge: str
    days_added: int
    forfait: str
    color: str


# Habitudes de recharge : durée achetée (mêmes tranches et couleurs que l'historique des recharges)
HABITS = (("Jours", "1 à 6 j", ORANGE), ("Semaine", "7 à 28 j", BLUE), ("Mois", "plus de 28 j", GREEN))


@dataclass
class RechargeHabit:
    total: int                # recharges de la période
    counts: tuple[int, int, int]   # 1-6 j, 7-28 j, > 28 j (dans l'ordre de HABITS)
    bought_days: int          # jours de crédit achetés au total
    avg_interval: float | None    # jours entre deux recharges (moyenne), None s'il n'y en a qu'une

    def percent(self, i: int) -> float:
        return self.counts[i] / self.total * 100 if self.total else 0.0

    @property
    def main(self) -> int | None:
        """Indice de l'habitude dominante (la plus longue en cas d'égalité), None sans recharge classée."""
        if not any(self.counts):
            return None
        best = max(self.counts)
        return max(i for i, n in enumerate(self.counts) if n == best)

    @property
    def avg_bought(self) -> float:
        return self.bought_days / self.total if self.total else 0.0


def recharge_habit(items: list[RechargeItem], stamps: list[datetime]) -> RechargeHabit | None:
    if not items:
        return None
    counts = [0, 0, 0]
    for r in items:
        if 1 <= r.days_added <= 6:
            counts[0] += 1
        elif 7 <= r.days_added <= 28:
            counts[1] += 1
        elif r.days_added > 28:
            counts[2] += 1
    stamps = sorted(stamps)
    gaps = [(b - a).total_seconds() / 86400 for a, b in zip(stamps, stamps[1:])]
    return RechargeHabit(len(items), tuple(counts), sum(r.days_added for r in items),
                         sum(gaps) / len(gaps) if gaps else None)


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
    forfait: str              # « INCONNU » si inconnu
    base_wh: float
    no_data: bool = False
    forfait_source: str = ""  # relève V1 : « Dernière recharge du JJ/MM/AAAA » ou « Fichier forfait du NR »
    analyzed_days: list[str] = field(default_factory=list)   # jours analysés, du plus ancien au plus récent
    energy_message: str | None = None                        # si pas d'analyse de consommation
    consumption: Consumption | None = None
    energy_days: list[DayEnergy] = field(default_factory=list)
    credit_message: str | None = None                        # si pas de courbe de crédit
    credit: list[CreditPoint] = field(default_factory=list)  # du plus ancien au plus récent
    events: list[EventSummary] = field(default_factory=list)   # les 4 types, dans l'ordre EVENT_TYPES
    event_days: list[str] = field(default_factory=list)       # jours de la frise, consécutifs
    recharges: list[RechargeItem] = field(default_factory=list)  # du plus récent au plus ancien
    habit: RechargeHabit | None = None                       # None : aucune recharge sur la période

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
    return EVENT_COLORS.get(name, DARK_GREEN)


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


def _recharge_forfait(infos: str) -> str:
    """Forfait d'une recharge (dernier champ des infos), « INCONNU » s'il n'est pas connu."""
    name = infos.split("|")[-1].strip() if "|" in infos else ""
    return FORFAIT_UNKNOWN if is_unknown_forfait(name) else name


def build_comm_summary(releve: ReleveV2, client: str, days: int | None) -> CommSummary:
    forfait = releve.forfaits.get(client, "Inconnu")
    base = FORFAIT_BASE_WH.get(forfait, DEFAULT_BASE_WH)
    summary = CommSummary(client=client, forfait=FORFAIT_UNKNOWN if is_unknown_forfait(forfait) else forfait, base_wh=base,
                          forfait_source=releve.forfait_sources.get(client, ""))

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

    # Évènements : un résumé par type d'alerte, les 4 types toujours présents
    groups: dict[str, list[tuple[datetime, float | None]]] = {n: [] for n in EVENT_TYPES}
    for ev in events:
        for name in ev.etat.split(", "):
            if name not in ("ACTIF", "INACTIF"):
                # Valeur relevée : énergie (Wh) pour Énergie épuisée, courant (A) pour les autres ;
                # rien pour Crédit nul, ni si l'unité ne correspond pas (alertes combinées)
                unit = EVENT_UNITS.get(name, "")
                groups.setdefault(name, []).append((ev.ts, ev.value if unit and ev.unit == unit else None))
    # Frise : jours analysés et jours d'évènements, sans trou. Sans crédit ni énergie, la base des
    # parts est la période de la relève (ou du filtre)
    dates = [datetime.strptime(d, "%d/%m/%Y") for d in summary.analyzed_days]
    ev_total = total_days
    if not dates:
        first = releve.start
        if days is not None:
            first = max(first, _day_start(releve.end) - timedelta(days=days - 1))
        dates = [first, _day_start(releve.end)]
        ev_total = (dates[1] - dates[0]).days + 1
    dates += [_day_start(ev.ts) for ev in events]
    summary.events = [build_event_summary(n, t, ev_total, event_color(n), EVENT_UNITS.get(n, ""))
                      for n, t in groups.items()]
    if events:
        summary.event_days = event_calendar(min(dates).strftime("%d/%m/%Y"), max(dates).strftime("%d/%m/%Y"))

    # Recharges du client
    for r in sorted(recharges, key=lambda r: r.ts, reverse=True):
        credit_part = r.details.split("+")[-1].replace("Cred.", "").strip()
        try:
            added = int(credit_part)
        except ValueError:
            added = 0
        summary.recharges.append(RechargeItem(
            date=r.date, time=r.time, id_recharge=r.id_recharge, days_added=added,
            forfait=_recharge_forfait(r.infos), color=recharge_color(added),
        ))
    summary.habit = recharge_habit(summary.recharges, [r.ts for r in recharges])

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
