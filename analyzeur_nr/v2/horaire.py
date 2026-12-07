"""Vue « Énergie horaire » : évolution heure par heure de l'énergie des clients, sans interface.

Vue propre à l'analyseur (elle n'existe pas dans l'application). Les fichiers E contiennent l'énergie
cumulée depuis minuit, une valeur par heure. Deux modes :
  * conso. par heure : énergie consommée pendant l'heure = cumul − cumul de l'heure précédente
    (à 00:00, le cumul lui-même) ;
  * cumul depuis minuit : valeurs brutes du fichier.
Une heure absente, ou dont la conso. serait négative, reste vide (None) : rien n'est inventé.

Vue « Tension horaire » : tension du NR heure par heure (fichier T, en mV, affichée en V), sur un
intervalle choisi de la même façon. Pas de cumul : une valeur par heure.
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
# Tension : courbe, max et min (mêmes couleurs que la vue Technique pour max et min)
VOLTAGE_COLOR = "#EA580C"
TENSION_MAX = "#E11D48"
TENSION_MIN = "#2563EB"


# ---------------------------------------------------------------------------
# Intervalle de dates : choisi parmi les dates présentes dans les fichiers, 7 jours au plus
# ---------------------------------------------------------------------------

def _dates_of(releve: ReleveV2, keys: list[str]) -> list[date]:
    return sorted({r.ts.date() for k in keys for r in releve.rows(k)
                   if r.ts is not None and isinstance(r, MeasureRow)})


def energy_dates(releve: ReleveV2) -> list[date]:
    """Dates présentes dans les fichiers d'énergie des clients (E01_ … E06_), triées."""
    return _dates_of(releve, [f"E{c}" for c in available_clients(releve)])


def voltage_dates(releve: ReleveV2) -> list[date]:
    """Dates présentes dans le fichier de tension (T_), triées."""
    return _dates_of(releve, ["T"]) if releve.has_file("T") else []


def _window(start: date) -> date:
    """Dernier jour possible d'un intervalle qui commence à ``start``."""
    return start + timedelta(days=MAX_DAYS - 1)


def _limit(start: date, end: date) -> tuple[date, date]:
    end = min(max(end, start), _window(start))
    return start, end


def default_interval(dates: list[date]) -> tuple[date, date]:
    """Les 7 derniers jours : dernière date et première date existante 6 jours avant au plus."""
    end = dates[-1]
    return min(d for d in dates if d >= end - timedelta(days=MAX_DAYS - 1)), end


def clamp_interval(dates: list[date], start: date, end: date, changed: str = "start") -> tuple[date, date]:
    """Garde la date choisie par l'utilisateur (``changed`` : « start » ou « end ») et ramène l'autre
    parmi les dates existantes, avec 7 jours au plus entre les deux."""
    if changed == "start":
        last = max(d for d in dates if start <= d <= _window(start))
        return start, min(max(end, start), last)
    first = min(d for d in dates if end - timedelta(days=MAX_DAYS - 1) <= d <= end)
    return max(min(start, end), first), end


def shift_interval(dates: list[date], start: date, end: date, days: int) -> tuple[date, date]:
    """Décale l'intervalle de ``days`` jours en gardant sa longueur ; les bornes sont ramenées sur des
    dates existantes, sans sortir de la première ni de la dernière."""
    length = end - start
    target = start + timedelta(days=days)
    if target + length > dates[-1]:                     # au bout : la fenêtre finit à la dernière date
        end = dates[-1]
        return min(d for d in dates if d >= end - length), end
    start = min((d for d in dates if d >= target), default=dates[-1])
    return start, max(d for d in dates if start <= d <= start + length)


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
class HourlyVoltage:
    start: date
    end: date
    hours: list[datetime] = field(default_factory=list)       # chaque heure de l'intervalle
    values: list[float | None] = field(default_factory=list)  # tension (V) de chaque heure
    message: str | None = None                                 # si pas de courbe

    @property
    def labels(self) -> list[str]:
        return _labels(self.hours)

    def _extreme(self, better) -> tuple[int, float] | None:
        best = None
        for i, v in enumerate(self.values):
            if v is not None and (best is None or better(v, best[1])):
                best = (i, v)
        return best

    @property
    def max(self) -> tuple[int, float] | None:
        """(index de l'heure, tension) la plus haute, ou None."""
        return self._extreme(lambda a, b: a > b)

    @property
    def min(self) -> tuple[int, float] | None:
        return self._extreme(lambda a, b: a < b)

    @property
    def average(self) -> float | None:
        vals = [v for v in self.values if v is not None]
        return sum(vals) / len(vals) if vals else None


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
        return _labels(self.hours)

    def average_per_day(self, s: HourlySeries) -> float:
        days = s.days_with_data(self.hours)
        return s.total / days if days else 0.0


def _labels(hours: list[datetime]) -> list[str]:
    return [f"{h:%d/%m/%Y %H}h" for h in hours]


def _hours(start: date, end: date) -> list[datetime]:
    """Chaque heure de l'intervalle, de start 00h à end 23h."""
    first = datetime.combine(start, datetime.min.time())
    return [first + timedelta(hours=i) for i in range(((end - start).days + 1) * 24)]


def available_clients(releve: ReleveV2) -> list[str]:
    return [c for c in CLIENTS if releve.has_file(f"E{c}")]


def _cumul_by_hour(releve: ReleveV2, client: str) -> dict[datetime, int]:
    """Cumul de chaque heure (dernière valeur si une heure apparaît deux fois)."""
    out: dict[datetime, int] = {}
    for r in releve.rows(f"E{client}"):
        if r.ts is not None and isinstance(r, MeasureRow):
            out[r.ts.replace(minute=0, second=0, microsecond=0)] = r.value
    return out


def build_voltage(releve: ReleveV2, start: date, end: date) -> HourlyVoltage:
    """Tension (V) de chaque heure (dernière valeur si une heure apparaît deux fois)."""
    start, end = _limit(start, end)
    hours = _hours(start, end)
    data = HourlyVoltage(start=start, end=end, hours=hours, values=[None] * len(hours))
    if not releve.has_file("T"):
        data.message = "Aucun fichier de tension (T_) dans la relève"
        return data
    by_hour: dict[datetime, float] = {}
    for r in releve.rows("T"):
        if r.ts is not None and isinstance(r, MeasureRow):
            by_hour[r.ts.replace(minute=0, second=0, microsecond=0)] = r.value / 1000.0
    data.values = [by_hour.get(h) for h in hours]
    if all(v is None for v in data.values):
        data.message = "Aucune donnée de tension sur cet intervalle."
    return data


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
    start, end = _limit(start, end)
    data = HourlyData(start=start, end=end, mode=mode)
    data.hours = _hours(start, end)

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

