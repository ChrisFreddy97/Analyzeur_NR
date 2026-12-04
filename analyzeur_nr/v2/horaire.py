"""Vue « Énergie horaire » : évolution heure par heure de l'énergie des clients, sans interface.

Vue propre à l'analyseur (elle n'existe pas dans l'application). Les fichiers E contiennent l'énergie
cumulée depuis minuit, une valeur par heure. Deux modes :
  * conso. par heure : énergie consommée pendant l'heure = cumul − cumul de l'heure précédente
    (à 00:00, le cumul lui-même) ;
  * cumul depuis minuit : valeurs brutes du fichier.
Une heure absente, ou dont la conso. serait négative, reste vide (None) : rien n'est inventé.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum

from .constants import CLIENTS
from .decoder import MeasureRow
from .details import SUM
from .releve import ReleveV2

MAX_DAYS = 7


class Mode(Enum):
    HOURLY = "Conso. par heure"
    CUMUL = "Cumul depuis minuit"


# Couleur de chaque courbe
COLORS = {
    "01": "#16A34A", "02": "#2563EB", "03": "#F59E0B",
    "04": "#9333EA", "05": "#E11D48", "06": "#0D9488",
    SUM: "#1F2933",
}


# ---------------------------------------------------------------------------
# Intervalle de dates (7 jours au plus, dans les dates de la relève)
# ---------------------------------------------------------------------------

def bounds(releve: ReleveV2) -> tuple[date, date]:
    return releve.start.date(), releve.end.date()


def default_interval(releve: ReleveV2) -> tuple[date, date]:
    """Les 7 derniers jours de la relève."""
    lo, hi = bounds(releve)
    return max(lo, hi - timedelta(days=MAX_DAYS - 1)), hi


def clamp_interval(releve: ReleveV2, start: date, end: date, changed: str = "start") -> tuple[date, date]:
    """Remet l'intervalle dans la relève et à 7 jours au plus ; ajuste la date que l'utilisateur
    n'a pas modifiée (``changed`` : « start » ou « end »)."""
    lo, hi = bounds(releve)
    start = min(max(start, lo), hi)
    end = min(max(end, lo), hi)
    if changed == "start":
        if end < start:
            end = start
        if (end - start).days >= MAX_DAYS:
            end = start + timedelta(days=MAX_DAYS - 1)
    else:
        if start > end:
            start = end
        if (end - start).days >= MAX_DAYS:
            start = end - timedelta(days=MAX_DAYS - 1)
    return start, end


def shift_interval(releve: ReleveV2, start: date, end: date, days: int) -> tuple[date, date]:
    """Décale l'intervalle de ``days`` jours en gardant sa longueur, sans sortir de la relève."""
    lo, hi = bounds(releve)
    length = end - start
    start = start + timedelta(days=days)
    start = min(max(start, lo), hi - length)
    start = max(start, lo)
    return start, min(start + length, hi)


# ---------------------------------------------------------------------------
# Courbes
# ---------------------------------------------------------------------------

@dataclass
class HourlySeries:
    key: str                          # « 01 »…« 06 » ou SUM
    label: str                        # « Client 01 - ECO » ou « ∑ Total »
    color: str
    values: list[float | None]        # une valeur par heure de ``HourlyData.hours``
    hourly: list[float | None]        # conso. par heure (pour les statistiques, quel que soit le mode)

    @property
    def total(self) -> float:
        return sum(v for v in self.hourly if v is not None)

    @property
    def peak(self) -> tuple[int, float] | None:
        """(index de l'heure, conso.) de l'heure la plus forte, ou None."""
        best = None
        for i, v in enumerate(self.hourly):
            if v is not None and (best is None or v > best[1]):
                best = (i, v)
        return best

    def days_with_data(self, hours: list[datetime]) -> int:
        return len({hours[i].date() for i, v in enumerate(self.hourly) if v is not None})


@dataclass
class HourlyData:
    start: date
    end: date
    mode: Mode
    hours: list[datetime] = field(default_factory=list)       # chaque heure de l'intervalle
    series: list[HourlySeries] = field(default_factory=list)
    message: str | None = None                                  # si rien à afficher

    @property
    def labels(self) -> list[str]:
        return [f"{h:%d/%m/%Y %H}h" for h in self.hours]

    def average_per_day(self, s: HourlySeries) -> float:
        days = s.days_with_data(self.hours)
        return s.total / days if days else 0.0


def available_clients(releve: ReleveV2) -> list[str]:
    return [c for c in CLIENTS if releve.has_file(f"E{c}")]


def _cumul_by_hour(releve: ReleveV2, client: str) -> dict[datetime, int]:
    """Cumul de chaque heure (dernière valeur si une heure apparaît deux fois)."""
    out: dict[datetime, int] = {}
    for r in releve.rows(f"E{client}"):
        if r.ts is not None and isinstance(r, MeasureRow):
            out[r.ts.replace(minute=0, second=0, microsecond=0)] = r.value
    return out


def _hourly_from_cumul(cumul: dict[datetime, int], hours: list[datetime]) -> list[float | None]:
    out: list[float | None] = []
    for h in hours:
        v = cumul.get(h)
        if v is None:
            out.append(None)
        elif h.hour == 0:
            out.append(float(v))                      # cumul depuis minuit = conso. de la 1re heure
        else:
            prev = cumul.get(h - timedelta(hours=1))
            out.append(float(v - prev) if prev is not None and v >= prev else None)
    return out


def _sum(lists: list[list[float | None]]) -> list[float | None]:
    """Somme heure par heure ; vide si l'un des clients n'a pas de valeur à cette heure."""
    out: list[float | None] = []
    for values in zip(*lists):
        out.append(None if any(v is None for v in values) else sum(values))  # type: ignore[arg-type]
    return out


def build_hourly(releve: ReleveV2, start: date, end: date, clients: list[str], mode: Mode) -> HourlyData:
    start, end = clamp_interval(releve, start, end)
    data = HourlyData(start=start, end=end, mode=mode)
    first = datetime.combine(start, datetime.min.time())
    data.hours = [first + timedelta(hours=i) for i in range(((end - start).days + 1) * 24)]

    available = available_clients(releve)
    if not available:
        data.message = "Aucun fichier d'énergie client (E01_ … E06_) dans la relève"
        return data

    per_client: dict[str, tuple[list[float | None], list[float | None]]] = {}
    for c in available:
        cumul = _cumul_by_hour(releve, c)
        raw = [float(cumul[h]) if h in cumul else None for h in data.hours]
        per_client[c] = (raw, _hourly_from_cumul(cumul, data.hours))

    for c in clients:
        if c == SUM or c not in per_client:
            continue
        raw, hourly = per_client[c]
        data.series.append(HourlySeries(c, releve.client_label(c), COLORS[c],
                                        hourly if mode is Mode.HOURLY else raw, hourly))

    if SUM in clients:
        # Somme des clients qui ont des données dans l'intervalle
        active = [c for c in available if any(v is not None for v in per_client[c][0])]
        if active:
            raw = _sum([per_client[c][0] for c in active])
            hourly = _sum([per_client[c][1] for c in active])
            data.series.append(HourlySeries(SUM, "∑ Tous les clients", COLORS[SUM],
                                            hourly if mode is Mode.HOURLY else raw, hourly))

    if not clients:
        data.message = "Cochez au moins un client."
    elif not any(v is not None for s in data.series for v in s.values):
        data.message = "Aucune donnée d'énergie pour ces clients sur cet intervalle."
    return data

