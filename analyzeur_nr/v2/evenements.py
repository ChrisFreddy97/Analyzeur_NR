"""Résumé d'un type d'évènement (alerte client ou délestage NR), sans interface.

Commun aux vues Commerciale (évènements du client) et Technique (évènements NR) :
  * épisodes : évènements du même type rapprochés regroupés, car le boîtier répète l'alerte tant
    qu'elle dure ;
  * détail par jour pour la frise ;
  * valeur relevée avec l'évènement (courant en A, énergie en Wh, tension en V) : min, moyenne, max.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

# Deux évènements du même type séparés de moins de cet écart font partie du même épisode
EPISODE_GAP = timedelta(minutes=15)
# Une couleur distincte par type d'évènement, partout (liste, frise, tableaux de détails)
EVENT_COLORS = {
    "Crédit Nul": "#7C3AED",            # violet
    "Énergie Épuisée": "#2563EB",       # bleu
    "Surcharge": "#DC2626",             # rouge
    "Puissance Dépassée": "#EA580C",    # orange
    "Délestage Partiel": "#F59E0B",     # ambre
    "Délestage Total": "#B91C1C",       # rouge foncé
}
STATE_COLORS = {"ACTIF": "#16A34A", "INACTIF": "#6B7280", "NORMAL": "#16A34A"}


def state_color(etat: str) -> str | None:
    """Couleur d'un état (« Surcharge, Puissance Dépassée » : celle de la première alerte)."""
    for name in etat.replace(" + ", ", ").split(", "):
        color = EVENT_COLORS.get(name) or STATE_COLORS.get(name)
        if color:
            return color
    return None


# Nom de la valeur relevée, selon son unité
VALUE_NAMES = {"A": "Courant", "Wh": "Énergie", "V": "Tension batterie"}


@dataclass
class Values:
    """Valeurs relevées avec les évènements d'un groupe (épisode ou jour)."""
    unit: str = ""
    n: int = 0
    low: float = 0.0
    high: float = 0.0
    total: float = 0.0

    def add(self, v: float | None) -> None:
        if v is None:
            return
        if self.n == 0:
            self.low = self.high = v
        else:
            self.low, self.high = min(self.low, v), max(self.high, v)
        self.n += 1
        self.total += v

    @property
    def average(self) -> float:
        return self.total / self.n if self.n else 0.0

    def fmt(self, v: float) -> str:
        decimals = {"A": 2, "V": 2}.get(self.unit, 0)
        return f"{v:.{decimals}f} {self.unit}".strip()

    def label(self) -> str:
        """« 1.34 A », ou « moy. 1.34 A (0.55 – 2.01 A) » s'il y a plusieurs valeurs différentes."""
        if not self.n:
            return ""
        if self.low == self.high:
            return self.fmt(self.low)
        return f"moy. {self.fmt(self.average)} ({self.fmt(self.low).split()[0]} – {self.fmt(self.high)})"

    def described(self) -> str:
        """« Courant : 1.34 A », vide sans valeur."""
        return f"{VALUE_NAMES.get(self.unit, 'Valeur')} : {self.label()}" if self.n else ""


@dataclass
class Episode:
    start: datetime
    end: datetime
    count: int                # évènements enregistrés pendant l'épisode
    values: Values = field(default_factory=Values)

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


@dataclass
class DayEvents:
    count: int                # évènements de ce type ce jour-là
    first: str                # heure du premier (HH:MM)
    last: str                 # heure du dernier
    values: Values = field(default_factory=Values)


@dataclass
class EventSummary:
    name: str                 # ex. « Crédit Nul », « Délestage Partiel »
    days: int                 # jours avec cet évènement
    total_days: int
    color: str
    count: int = 0            # évènements enregistrés
    episodes: list[Episode] = field(default_factory=list)          # du plus ancien au plus récent
    per_day: dict[str, DayEvents] = field(default_factory=dict)    # JJ/MM/AAAA -> détail du jour
    unit: str = ""            # unité de la valeur relevée (A, Wh, V), vide si aucune
    values: Values = field(default_factory=Values)                 # sur toute la période

    @property
    def percent(self) -> float:
        return min(self.days / self.total_days * 100, 100.0) if self.total_days else 0.0

    @property
    def last(self) -> datetime | None:
        return self.episodes[-1].end if self.episodes else None

    @property
    def longest(self) -> Episode | None:
        return max(self.episodes, key=lambda e: e.duration, default=None)


def build_event_summary(name: str, events: list[tuple[datetime, float | None]], total_days: int,
                        color: str, unit: str = "") -> EventSummary:
    """Résumé d'un type d'évènement à partir de ses (horodatage, valeur ou None)."""
    events = sorted(events, key=lambda e: e[0])
    episodes: list[Episode] = []
    per_day: dict[str, DayEvents] = {}
    overall = Values(unit)
    for t, v in events:
        if episodes and t - episodes[-1].end <= EPISODE_GAP:
            ep = episodes[-1]
            ep.end, ep.count = t, ep.count + 1
        else:
            ep = Episode(t, t, 1, Values(unit))
            episodes.append(ep)
        ep.values.add(v)
        date, hm = t.strftime("%d/%m/%Y"), t.strftime("%H:%M")
        d = per_day.get(date)
        if d is None:
            d = per_day[date] = DayEvents(0, hm, hm, Values(unit))
        d.count, d.last = d.count + 1, hm
        d.values.add(v)
        overall.add(v)
    return EventSummary(name, len(per_day), total_days, color, len(events), episodes, per_day, unit, overall)


def format_duration(d: timedelta) -> str:
    """« ponctuel » (< 1 min), « 12 min », « 5 h 27 »."""
    minutes = int(d.total_seconds() // 60)
    if minutes < 1:
        return "ponctuel"
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d}"


def event_calendar(first: str, last: str) -> list[str]:
    """Tous les jours (JJ/MM/AAAA) du premier au dernier inclus."""
    a, b = datetime.strptime(first, "%d/%m/%Y"), datetime.strptime(last, "%d/%m/%Y")
    return [(a + timedelta(days=k)).strftime("%d/%m/%Y") for k in range((b - a).days + 1)]
