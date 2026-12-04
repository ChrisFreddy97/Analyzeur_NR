"""Vue « Technique » d'une relève V2, sans interface.

Portage de ``AnalysisResultActivity.displayTechSummary`` et ``displayTechDelestages`` :
  * résumé journalier : somme des énergies max des clients, moyenne par client, tension max/moy/min ;
  * statistiques globales de la période ;
  * statistiques des délestages partiels et totaux (fichier EvNR).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .constants import CLIENTS
from .decoder import MeasureRow, NrEventRow
from .details import Period, displayed_period
from .releve import ReleveV2


@dataclass
class TechDay:
    date: str                 # JJ/MM/AAAA
    day: datetime             # même date, à 00:00 (tri et filtre)
    sum_max_e: int            # somme des énergies max journalières des clients (Wh)
    avg_e: float              # moyenne par client ayant consommé (Wh)
    max_t: float              # tensions du jour (V), 0 si absentes
    avg_t: float
    min_t: float


@dataclass
class DelestageStats:
    occurrences: int          # nombre d'évènements
    days: int                 # jours concernés
    total_days: int           # jours analysés
    frequency: float          # évènements par jour analysé
    record: str               # « JJ/MM (Nx) » ou « -- »
    day_count: int            # évènements de jour (6 h – 17 h 59)
    night_count: int

    @property
    def percent(self) -> float:
        return self.days / self.total_days * 100

    def day_night_label(self) -> str:
        if not self.occurrences:
            return "Jour: 0 (0%) | Nuit: 0 (0%)"
        p_day = int(self.day_count / self.occurrences * 100)
        p_night = int(self.night_count / self.occurrences * 100)
        return f"Jour: {self.day_count} ({p_day}%) | Nuit: {self.night_count} ({p_night}%)"


@dataclass
class TechSummary:
    period: Period
    days: list[TechDay] = field(default_factory=list)       # du plus récent au plus ancien
    # Statistiques globales (None si aucune donnée)
    max_daily_e: int | None = None
    avg_daily_e: float | None = None
    max_t: float | None = None
    min_t: float | None = None
    avg_t: float | None = None
    voltage_message: str | None = None                       # si pas de courbe de tension
    energy_message: str | None = None                        # si pas de courbe d'énergie
    partiel: DelestageStats | None = None
    total: DelestageStats | None = None
    delestage_message: str | None = None                     # si pas de statistiques de délestage

    @property
    def has_voltage(self) -> bool:
        return self.voltage_message is None

    @property
    def has_energy(self) -> bool:
        return self.energy_message is None


# Lignes de « kits » du graphique d'énergie (EnergyChartView de l'application) : nom, Wh, couleur
KITS: list[tuple[str, float, str]] = [
    ("Kit 0", 250, "#FF9800"),
    ("Kit 1", 360, "#F44336"),
    ("Kit 2", 540, "#E91E63"),
    ("Kit 3", 720, "#9C27B0"),
    ("Kit 4", 1080, "#3F51B5"),
]


def visible_kits(data_max: float) -> list[tuple[str, float, str]]:
    """Kits affichés : tous ceux ≤ max des données, plus le premier au-dessus ; au moins Kit 0 et Kit 1."""
    out = [k for k in KITS if k[1] <= data_max]
    above = next((k for k in KITS if k[1] > data_max), None)
    if above:
        out.append(above)
    return out if len(out) >= 2 else KITS[:2]


def energy_axis_max(data_max: float) -> float:
    """Haut de l'axe Y du graphique d'énergie : max(données, dernier kit affiché) + 10 %."""
    return max(data_max, visible_kits(data_max)[-1][1]) * 1.1


TABLE_COLUMNS =["Date", "E.max (Wh)", "E.moy (Wh)", "T.max (V)", "T.moy (V)", "T.min (V)"]


def table_rows(summary: TechSummary) -> list[list[str]]:
    """Lignes du tableau journalier (« Plus de détails » dans l'application)."""
    return [
        [d.date, str(d.sum_max_e), f"{d.avg_e:.1f}", f"{d.max_t:.1f}", f"{d.avg_t:.1f}", f"{d.min_t:.1f}"]
        for d in summary.days
    ]


def _daily_rows(releve: ReleveV2) -> list[TechDay]:
    """Résumé de chaque jour présent dans les fichiers E et T, du plus récent au plus ancien."""
    client_max: dict[str, dict[str, int]] = defaultdict(dict)   # date -> client -> max
    tensions: dict[str, list[float]] = defaultdict(list)
    days: dict[str, datetime] = {}

    for client in CLIENTS:
        for r in releve.rows(f"E{client}"):
            if r.ts is None:               # date invalide (00/00/2000 dans l'application)
                continue
            assert isinstance(r, MeasureRow)
            m = client_max[r.date]
            days[r.date] = r.ts
            # Comme l'application : un client dont le max du jour est 0 n'entre pas dans la moyenne
            if r.value > m.get(client, 0):
                m[client] = r.value

    for r in releve.rows("T"):
        if r.ts is None:
            continue
        assert isinstance(r, MeasureRow)
        tensions[r.date].append(r.value / 1000.0)
        days[r.date] = r.ts

    out = []
    for date, ts in days.items():
        cm = client_max.get(date, {})
        total = sum(cm.values())
        t = tensions.get(date, [])
        out.append(TechDay(
            date=date,
            day=datetime(ts.year, ts.month, ts.day),
            sum_max_e=total,
            avg_e=total / len(cm) if cm else 0.0,
            max_t=max(t) if t else 0.0,
            avg_t=sum(t) / len(t) if t else 0.0,
            min_t=min(t) if t else 0.0,
        ))
    out.sort(key=lambda d: d.day, reverse=True)
    return out


def build_tech_summary(releve: ReleveV2, days: int | None) -> TechSummary:
    """Résumé technique sur les ``days`` derniers jours de la relève (None : tous les jours)."""
    rows = _daily_rows(releve)
    if days is not None:
        # Comme l'application : début du dernier jour de la relève − (N − 1) jours
        limit = datetime.combine(releve.end.date(), datetime.min.time()) - timedelta(days=days - 1)
        rows = [d for d in rows if d.day >= limit]

    summary = TechSummary(period=displayed_period(releve, days), days=rows)
    if not rows:
        summary.voltage_message = "Aucune donnée disponible"
        summary.energy_message = "Aucune donnée disponible"
        summary.delestage_message = "Aucune donnée disponible"
        return summary

    energies = [d.sum_max_e for d in rows]
    t_maxs = [d.max_t for d in rows if d.max_t > 0]
    t_mins = [d.min_t for d in rows if d.min_t > 0]
    t_avgs = [d.avg_t for d in rows if d.avg_t > 0]
    summary.max_daily_e = max(energies)
    summary.avg_daily_e = sum(energies) / len(energies)
    summary.max_t = max(t_maxs) if t_maxs else 0.0
    summary.min_t = min(t_mins) if t_mins else 0.0
    summary.avg_t = sum(t_avgs) / len(t_avgs) if t_avgs else 0.0

    if not t_maxs:
        summary.voltage_message = (
            "Aucune donnée disponible" if releve.has_file("T") else "Fichier tension non disponible"
        )
    if not any(e > 0 for e in energies):
        has_e = any(releve.has_file(f"E{c}") for c in CLIENTS)
        summary.energy_message = (
            "Aucune donnée disponible" if has_e else "Fichiers d'énergie des clients non disponibles"
        )

    _add_delestages(summary, releve, [d.date for d in rows])
    return summary


def _add_delestages(summary: TechSummary, releve: ReleveV2, active_dates: list[str]) -> None:
    """Délestages des jours affichés (portage de ``displayTechDelestages``)."""
    active = set(active_dates)
    events = [
        r for r in releve.rows("EvNR")
        if isinstance(r, NrEventRow) and "Délestage" in r.etat and r.date in active
    ]
    if not events:
        summary.delestage_message = (
            "Aucune donnée disponible" if releve.has_file("EvNR") else "Fichier évènement NR non disponible"
        )
        return

    total_days = max(len(active_dates), 1)
    summary.partiel = _stats([e for e in events if "Partiel" in e.etat], total_days)
    summary.total = _stats([e for e in events if "Total" in e.etat], total_days)


def _stats(events: list[NrEventRow], total_days: int) -> DelestageStats:
    per_day: dict[str, int] = {}
    for e in events:
        per_day[e.date] = per_day.get(e.date, 0) + 1
    record = "--"
    if per_day:
        # Premier jour atteignant le maximum, dans l'ordre du fichier (comme maxByOrNull)
        best = max(per_day.items(), key=lambda kv: kv[1])
        record = f"{best[0][:5]} ({best[1]}x)"

    day = 0
    for e in events:
        try:
            hour = int(e.time.split(":")[0])
        except ValueError:
            hour = 0
        if 6 <= hour <= 17:
            day += 1
    return DelestageStats(
        occurrences=len(events),
        days=len(per_day),
        total_days=total_days,
        frequency=len(events) / total_days,
        record=record,
        day_count=day,
        night_count=len(events) - day,
    )
