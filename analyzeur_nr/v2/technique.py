"""Vue « Technique » d'une relève V2, sans interface.

Portage de ``AnalysisResultActivity.displayTechSummary`` et ``displayTechDelestages`` :
  * résumé journalier : somme des énergies max des clients, moyenne par client, tension max/moy/min ;
  * statistiques globales de la période ;
  * statistiques des délestages partiels et totaux (fichier EvNR).

Ajout propre à l'analyseur : nombre de mesures horaires de tension hautes par jour (≥ 14 V en
montage 12 V, ≥ 28 V en montage 24 V). Le montage est détecté comme dans ``VoltageChartView`` de
l'application : tension max < 20 V -> 12 V, sinon 24 V (ici sur toute la relève).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .constants import CLIENTS
from .decoder import MeasureRow, NrEventRow
from .details import GREEN, ORANGE, RED, Period, displayed_period
from .evenements import EVENT_COLORS, EventSummary, build_event_summary, event_calendar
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
    high_t: int = 0           # mesures horaires du jour ≥ seuil de tension haute
    clients: tuple[str, ...] = ()   # clients ayant consommé ce jour-là
    has_e: bool = False       # au moins une mesure d'énergie ce jour-là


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
class HighLevelStat:
    key: str                  # none, warning, ok, excess
    label: str
    color: str
    days: int                 # jours de ce niveau
    total_days: int           # jours avec des mesures de tension

    @property
    def percent(self) -> float:
        return self.days / self.total_days * 100 if self.total_days else 0.0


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
    max_daily_e_date: str | None = None                      # jour de l'énergie max (JJ/MM/AAAA)
    max_t_date: str | None = None                            # jour de la tension max
    min_t_date: str | None = None                            # jour de la tension min
    client_count: int = 0                                    # clients ayant consommé sur la période
    voltage_message: str | None = None                       # si pas de courbe de tension
    energy_message: str | None = None                        # si pas de courbe d'énergie
    partiel: DelestageStats | None = None
    total: DelestageStats | None = None
    delestage_message: str | None = None                     # si pas de statistiques de délestage
    nr_events: list[EventSummary] = field(default_factory=list)  # partiel puis total, avec la tension
    nr_event_days: list[str] = field(default_factory=list)       # jours de la frise, consécutifs
    montage: int | None = None                               # 12 ou 24 (V), None sans tension

    @property
    def high_threshold(self) -> float | None:
        return HIGH_VOLTAGE.get(self.montage) if self.montage else None

    @property
    def voltage_days(self) -> list[TechDay]:
        """Jours qui ont au moins une mesure de tension (les autres ne sont pas classés)."""
        return [d for d in self.days if d.max_t > 0]

    def high_level_stats(self) -> list[HighLevelStat]:
        """Répartition des jours mesurés par niveau de tension haute (0, 1, 2 à 4, 5 et +)."""
        days = self.voltage_days
        out = []
        for key, (label, color) in HIGH_LEVELS.items():
            n = sum(1 for d in days if high_level(d.high_t) == key)
            out.append(HighLevelStat(key, label, color, n, len(days)))
        return out

    @property
    def has_voltage(self) -> bool:
        return self.voltage_message is None

    @property
    def has_energy(self) -> bool:
        return self.energy_message is None


# Tension haute : seuil selon le montage ; montage 24 V si la tension max atteint 20 V (application)
MONTAGE_24V_FROM = 20.0
HIGH_VOLTAGE = {12: 14.0, 24: 28.0}


# Code couleur du nombre de tensions hautes d'un jour : (libellé de légende, couleur)
BLACK = "#1F2933"
HIGH_LEVELS = {
    "none": ("0 : batterie jamais en pleine charge", BLACK),
    "warning": ("1 : à surveiller", ORANGE),
    "ok": ("2 à 4 : correct", GREEN),
    "excess": ("5 et + : excès de charge", RED),
}


def high_level(count: int) -> str:
    """Niveau d'un jour selon son nombre de tensions hautes : none, warning, ok ou excess."""
    if count <= 0:
        return "none"
    if count == 1:
        return "warning"
    return "ok" if count <= 4 else "excess"


def high_color(count: int) -> str:
    return HIGH_LEVELS[high_level(count)][1]


def detect_montage(max_voltage: float) -> int | None:
    """12 ou 24 (V) d'après la tension max ; None sans mesure."""
    if max_voltage <= 0:
        return None
    return 12 if max_voltage < MONTAGE_24V_FROM else 24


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


@dataclass
class KitShare:
    name: str
    low: float | None         # Wh ; borne basse exclue (None : depuis 0)
    limit: float              # Wh ; borne haute incluse
    color: str
    days: int                 # jours dont l'énergie tombe dans cette tranche
    cumulative_days: int      # jours dont l'énergie est ≤ la limite de ce kit
    total_days: int           # jours avec des mesures d'énergie

    @property
    def percent(self) -> float:
        """Part cumulée des jours couverts par ce kit."""
        return self.cumulative_days / self.total_days * 100 if self.total_days else 0.0

    @property
    def range_label(self) -> str:
        return f"≤ {self.limit:.0f} Wh"


def kit_distribution(days: list[TechDay]) -> list[KitShare]:
    """Répartition des jours par kit, sur les kits visibles dans le graphique d'énergie (même règle :
    ``visible_kits`` du max des données). Le Kit 4 est le dernier : les jours au-delà de 1080 Wh ne
    sont dans aucun kit, sa part cumulée reste alors sous 100 %.
    Part cumulée : Kit 2 = jours ≤ 540 Wh, donc Kit 0 + Kit 1 + Kit 2."""
    energies = [d.sum_max_e for d in days if d.has_e]
    if not energies:
        return []
    data_max = max(d.sum_max_e for d in days)          # comme le graphique
    out, cumul, low = [], 0, None
    for name, limit, color in visible_kits(data_max):
        n = sum(1 for e in energies if (low is None or e > low) and e <= limit)
        cumul += n
        out.append(KitShare(name, low, limit, color, n, cumul, len(energies)))
        low = limit
    return out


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


def _daily_rows(releve: ReleveV2) -> tuple[list[TechDay], int | None]:
    """Résumé de chaque jour présent dans les fichiers E et T, du plus récent au plus ancien, et
    montage détecté sur toute la relève."""
    client_max: dict[str, dict[str, int]] = defaultdict(dict)   # date -> client -> max
    tensions: dict[str, list[float]] = defaultdict(list)
    lows: dict[str, list[float]] = defaultdict(list)     # min relevé de chaque mesure (V1), sinon la valeur
    highs: dict[str, list[float]] = defaultdict(list)    # max relevé de chaque mesure (V1), sinon la valeur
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
        low, high = getattr(r, "low", None), getattr(r, "high", None)
        lows[r.date].append((low if low is not None else r.value) / 1000.0)
        highs[r.date].append((high if high is not None else r.value) / 1000.0)
        days[r.date] = r.ts

    montage = detect_montage(max((v for t in highs.values() for v in t), default=0.0))
    threshold = HIGH_VOLTAGE.get(montage, float("inf")) if montage else float("inf")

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
            max_t=max(highs[date]) if t else 0.0,          # max des max
            avg_t=sum(t) / len(t) if t else 0.0,           # moyenne des valeurs instantanées
            min_t=min(lows[date]) if t else 0.0,           # min des min
            high_t=sum(1 for v in t if v >= threshold),
            clients=tuple(sorted(cm)),
            has_e=date in client_max,
        ))
    out.sort(key=lambda d: d.day, reverse=True)
    return out, montage


def build_tech_summary(releve: ReleveV2, days: int | None) -> TechSummary:
    """Résumé technique sur les ``days`` derniers jours de la relève (None : tous les jours)."""
    rows, montage = _daily_rows(releve)
    if days is not None:
        # Comme l'application : début du dernier jour de la relève − (N − 1) jours
        limit = datetime.combine(releve.end.date(), datetime.min.time()) - timedelta(days=days - 1)
        rows = [d for d in rows if d.day >= limit]

    summary = TechSummary(period=displayed_period(releve, days), days=rows, montage=montage)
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
    # Jours des extrêmes (le plus récent en cas d'égalité : les jours sont du plus récent au plus ancien)
    summary.max_daily_e_date = max(rows, key=lambda d: d.sum_max_e).date
    with_t = [d for d in rows if d.max_t > 0]
    if with_t:
        summary.max_t_date = max(with_t, key=lambda d: d.max_t).date
        summary.min_t_date = min(with_t, key=lambda d: d.min_t).date
    summary.client_count = len({c for d in rows for c in d.clients})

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


# Types d'évènement NR affichés : (nom, clé dans l'état décodé, couleur)
NR_EVENT_TYPES = (("Délestage Partiel", "Partiel", EVENT_COLORS["Délestage Partiel"]),
                  ("Délestage Total", "Total", EVENT_COLORS["Délestage Total"]))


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

    # Même affichage que les évènements clients : épisodes, frise, tension relevée
    summary.nr_events = [
        build_event_summary(name, [(e.ts, e.voltage) for e in events if key in e.etat and e.ts is not None],
                            total_days, color, "V")
        for name, key, color in NR_EVENT_TYPES
    ]
    dated = sorted(datetime.strptime(d, "%d/%m/%Y") for d in active_dates)
    summary.nr_event_days = event_calendar(dated[0].strftime("%d/%m/%Y"), dated[-1].strftime("%d/%m/%Y"))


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
