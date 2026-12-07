"""Tableau compact des évènements (alertes client, délestages NR), commun aux vues Commerciale et
Technique. La frise jour par jour est ``charts.EventStrip``."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from ..v2.evenements import Episode, EventSummary, format_duration
from . import theme
from .widgets import clear_layout, colored, progress_bar

MAX_EPISODES_TIP = 15


def _episode_line(e: Episode) -> str:
    end = f" → {e.end:%H:%M}" if e.end.date() == e.start.date() else f" → {e.end:%d/%m %H:%M}"
    line = (f"{e.start:%d/%m/%Y %H:%M}{end if e.end != e.start else ''} · {format_duration(e.duration)}"
            f" · {e.count} évènement{'s' if e.count > 1 else ''}")
    if e.values.n:
        line += f" · {e.values.label()}"
    return line


def episodes_tooltip(ev: EventSummary) -> str:
    lines = [_episode_line(e) for e in ev.episodes[-MAX_EPISODES_TIP:]]
    more = len(ev.episodes) - MAX_EPISODES_TIP
    if more > 0:
        lines.insert(0, f"… {more} épisode{'s' if more > 1 else ''} plus ancien{'s' if more > 1 else ''}")
    head = f"<b>{ev.name} : {ev.count} évènement{'s' if ev.count > 1 else ''}</b>"
    if ev.values.n:
        head += f"<br>{ev.values.described()}"
    return head + "<br><br>" + "<br>".join(lines)


class EventTable(QWidget):
    """Une ligne compacte par type d'évènement (nom, barre, part des jours, jours, épisodes). Les types
    sans évènement restent affichés, grisés. Survol du nom ou du détail : liste des épisodes."""

    def __init__(self, show_count: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.show_count = show_count       # « N fois » dans le détail (évènements ponctuels, NR)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnStretch(1, 1)

    def set_events(self, events: list[EventSummary]) -> None:
        clear_layout(self.grid)
        for i, ev in enumerate(events):
            active = ev.count > 0
            color = ev.color if active else theme.MUTED
            name = QLabel(colored("●", color) + "&nbsp; "
                          + (f"<b>{ev.name}</b>" if active else colored(ev.name, theme.MUTED, bold=False)))
            name.setMinimumWidth(170)
            bar = progress_bar(color)
            bar.setValue(int(round(ev.percent * 10)))
            pct = QLabel(colored(f"{ev.percent:.0f} %", color))
            pct.setMinimumWidth(44)
            days = QLabel(f"{ev.days} / {ev.total_days} j")
            days.setObjectName("subtitle")
            for lbl in (pct, days):
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if active:
                n = len(ev.episodes)
                parts = [f"{ev.count} fois"] if self.show_count else []
                parts.append(f"{n} épisode{'s' if n > 1 else ''}")
                longest = ev.longest
                if longest is not None and longest.duration.total_seconds() >= 60:
                    parts.append(f"max {format_duration(longest.duration)}")
                parts.append(f"dernier {ev.last:%d/%m/%Y %H:%M}")
                detail = " · ".join(parts)
            else:
                detail = "—"
            info = QLabel(detail)
            info.setObjectName("subtitle")
            info.setMinimumWidth(260)
            if active:
                tip = episodes_tooltip(ev)
                info.setToolTip(tip)
                name.setToolTip(tip)
            for col, w in enumerate((name, bar, pct, days, info)):
                self.grid.addWidget(w, i, col)
