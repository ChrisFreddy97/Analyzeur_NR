"""Graphiques simples dessinés avec QPainter (QtCharts n'est pas dans PySide6-Essentials).

Valeurs en ordre chronologique. Survol : info-bulle avec la date et les valeurs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import theme


@dataclass
class Series:
    name: str
    color: str
    values: list[float]


@dataclass
class RefLine:
    value: float
    color: str
    label: str


def _nice_step(span: float, ticks: int = 5) -> float:
    raw = span / max(ticks, 1)
    if raw <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _fmt(v: float, decimals: int) -> str:
    return f"{v:.{decimals}f}" if decimals else f"{v:.0f}"


class _ChartBase(QWidget):
    """Axes, grille, étiquettes et survol communs aux graphiques."""

    LEFT, RIGHT, TOP, BOTTOM = 52, 16, 30, 34

    def __init__(self, unit: str = "", decimals: int = 0, parent=None) -> None:
        super().__init__(parent)
        self.unit = unit
        self.decimals = decimals
        self.labels: list[str] = []
        self.ref_lines: list[RefLine] = []
        self._hover: int | None = None
        # Style de l'application : axe 0 → y_max imposé, 4 graduations, grille pointillée
        self.y_max: float | None = None
        self.divisions: int | None = None
        self.dashed_grid = False
        self.vertical_grid = False
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)

    # À fournir par les sous-classes
    def _all_values(self) -> list[float]:
        raise NotImplementedError

    def _legend(self) -> list[tuple[str, str]]:
        return []

    def _tooltip(self, i: int) -> str:
        raise NotImplementedError

    def _draw_data(self, p: QPainter, plot: QRectF, x_of, y_of) -> None:
        raise NotImplementedError

    def _x_positions(self, plot: QRectF) -> list[float]:
        raise NotImplementedError

    # ----------------------------------------------------------------
    def _y_range(self) -> tuple[float, float]:
        if self.y_max is not None:
            return 0.0, max(self.y_max, 1e-9)
        values = [v for v in self._all_values() if v is not None] + [r.value for r in self.ref_lines]
        lo, hi = (min(values), max(values)) if values else (0.0, 1.0)
        lo = min(lo, 0.0) if self._starts_at_zero() else lo
        if hi == lo:
            hi = lo + 1.0
        if not self._starts_at_zero():
            pad = (hi - lo) * 0.15
            lo, hi = lo - pad, hi + pad
        step = _nice_step(hi - lo)
        return math.floor(lo / step) * step, math.ceil(hi / step) * step

    def _starts_at_zero(self) -> bool:
        return True

    def _plot_rect(self) -> QRectF:
        return QRectF(self.LEFT, self.TOP, self.width() - self.LEFT - self.RIGHT,
                      self.height() - self.TOP - self.BOTTOM)

    def paintEvent(self, _event) -> None:  # noqa: N802 (API Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = self._plot_rect()
        if not self.labels or plot.width() <= 10 or plot.height() <= 10:
            return
        lo, hi = self._y_range()

        def y_of(v: float) -> float:
            return plot.bottom() - (v - lo) / (hi - lo) * plot.height()

        xs = self._x_positions(plot)
        small = QFont(self.font())
        small.setPointSizeF(max(self.font().pointSizeF() - 1.5, 7))
        p.setFont(small)
        fm = p.fontMetrics()

        # Grille horizontale et graduations
        if self.divisions:
            levels = [lo + (hi - lo) * i / self.divisions for i in range(self.divisions + 1)]
        else:
            step = _nice_step(hi - lo)
            levels, v = [], lo
            while v <= hi + step / 2:
                levels.append(v)
                v += step
        grid_pen = QPen(QColor("#D5DDD8" if self.dashed_grid else theme.GRID), 1,
                        Qt.PenStyle.DashLine if self.dashed_grid else Qt.PenStyle.SolidLine)
        for v in levels:
            y = y_of(v)
            p.setPen(grid_pen)
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(theme.MUTED))
            label = str(int(v)) if self.divisions and not self.decimals else _fmt(v, self.decimals)
            p.drawText(QRectF(0, y - 8, self.LEFT - 8, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
        if self.unit:
            p.drawText(QRectF(4, 4, self.LEFT + 60, 18), Qt.AlignmentFlag.AlignLeft, self.unit)

        self._draw_x_axis(p, plot, xs, fm, grid_pen)

        # Repère de survol
        if self._hover is not None and self._hover < len(xs):
            p.setPen(QPen(QColor("#BDBDBD"), 1.2, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(xs[self._hover], plot.top()), QPointF(xs[self._hover], plot.bottom()))

        self._draw_data(p, plot, xs, y_of)

        # Lignes de référence (seuils)
        # (étiquettes après toutes les lignes, décalées vers le haut si deux lignes sont trop proches)
        refs = sorted(self.ref_lines, key=lambda r: r.value)
        for ref in refs:
            y = y_of(ref.value)
            p.setPen(QPen(QColor(ref.color), 1.3, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        label_bottom = math.inf
        for ref in refs:
            label_bottom = min(y_of(ref.value) - 1, label_bottom - fm.height())
            box = QRectF(plot.right() - fm.horizontalAdvance(ref.label) - 8, label_bottom - fm.height(),
                         fm.horizontalAdvance(ref.label) + 8, fm.height())
            p.fillRect(box, QColor(255, 255, 255, 220))
            p.setPen(QColor(ref.color))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, ref.label)

        # Légende
        x = plot.right()
        for name, color in reversed(self._legend()):
            w = fm.horizontalAdvance(name)
            x -= w
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(x, 4, w + 2, 18), Qt.AlignmentFlag.AlignLeft, name)
            x -= 14
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x, 8, 9, 9), 2, 2)
            x -= 14
        p.end()

    def _draw_x_axis(self, p: QPainter, plot: QRectF, xs: list[float], fm, grid_pen: QPen) -> None:
        """Étiquettes de l'axe des dates (une sur n si elles se chevauchent)."""
        label_w = fm.horizontalAdvance("00/00") + 10
        every = max(1, math.ceil(len(self.labels) * label_w / max(plot.width(), 1)))
        p.setPen(QColor(theme.MUTED))
        for i, (x, lab) in enumerate(zip(xs, self.labels)):
            if i % every == 0:
                if self.vertical_grid:
                    p.setPen(grid_pen)
                    p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
                    p.setPen(QColor(theme.MUTED))
                p.drawText(QRectF(x - label_w / 2, plot.bottom() + 6, label_w, 18),
                           Qt.AlignmentFlag.AlignHCenter, lab[:5])

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        plot = self._plot_rect()
        xs = self._x_positions(plot)
        if not xs:
            return
        x = event.position().x()
        i = min(range(len(xs)), key=lambda k: abs(xs[k] - x))
        if i != self._hover:
            self._hover = i
            self.update()
        QToolTip.showText(event.globalPosition().toPoint(), self._tooltip(i), self)

    def leaveEvent(self, _event) -> None:  # noqa: N802
        self._hover = None
        QToolTip.hideText()
        self.update()


class LineChart(_ChartBase):
    """Courbes (ex. tension max / moyenne / min, crédit)."""

    def __init__(self, unit: str = "", decimals: int = 1, zero_based: bool = False, parent=None) -> None:
        super().__init__(unit, decimals, parent)
        self.series: list[Series] = []
        self.zero_based = zero_based
        self.break_gaps = False      # True : la courbe s'interrompt là où une valeur manque

    def set_data(self, labels: list[str], series: list[Series], ref_lines: list[RefLine] | None = None) -> None:
        self.labels, self.series, self.ref_lines = labels, series, ref_lines or []
        self._hover = None
        self.update()

    def _starts_at_zero(self) -> bool:
        return self.zero_based

    def _all_values(self) -> list[float]:
        return [v for s in self.series for v in s.values if v is not None]

    def _legend(self) -> list[tuple[str, str]]:
        return [(s.name, s.color) for s in self.series] if len(self.series) > 1 else []

    def _x_positions(self, plot: QRectF) -> list[float]:
        n = len(self.labels)
        if n == 1:
            return [plot.center().x()]
        return [plot.left() + 8 + i * (plot.width() - 16) / (n - 1) for i in range(n)]

    def _draw_data(self, p: QPainter, plot: QRectF, xs, y_of) -> None:
        for s in self.series:
            color = QColor(s.color)
            pts = [QPointF(x, y_of(v)) for x, v in zip(xs, s.values) if v is not None]
            # Segments continus (un seul si les valeurs manquantes sont enjambées)
            segments: list[list[QPointF]] = [[]]
            for i, (x, v) in enumerate(zip(xs, s.values)):
                if self._breaks_before(i) and segments[-1]:
                    segments.append([])
                if v is None:
                    if self.break_gaps and segments[-1]:
                        segments.append([])
                else:
                    segments[-1].append(QPointF(x, y_of(v)))
            path = QPainterPath()
            for seg in segments:
                if len(seg) > 1:
                    path.moveTo(seg[0])
                    for pt in seg[1:]:
                        path.lineTo(pt)
            p.setPen(QPen(color, 2.2 if len(pts) <= 60 else 1.8, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setPen(QPen(QColor(theme.WHITE), 1.5))
            p.setBrush(color)
            # Tous les points, plus petits s'il y en a beaucoup
            radius = 3.5 if len(pts) <= 40 else 2.8 if len(pts) <= 120 else 0
            for seg in segments if radius else []:     # au-delà de 120 points : la courbe seule
                for pt in seg:
                    p.drawEllipse(pt, radius, radius)
            if self._hover is not None and self._hover < len(s.values) and s.values[self._hover] is not None:
                p.drawEllipse(QPointF(xs[self._hover], y_of(s.values[self._hover])), 4.5, 4.5)

    def _breaks_before(self, i: int) -> bool:
        """True : la courbe ne relie pas le point i au précédent."""
        return False

    def _tooltip(self, i: int) -> str:
        lines = [f"<b>{self.labels[i]}</b>"]
        for s in self.series:
            if i < len(s.values) and s.values[i] is not None:
                lines.append(f"<span style='color:{s.color}'>●</span> {s.name} : "
                             f"{_fmt(s.values[i], self.decimals)} {self.unit}")
        return "<br>".join(lines)


class BarChart(_ChartBase):
    """Barres, une couleur par barre (ex. énergie journalière colorée selon le forfait)."""

    def __init__(self, unit: str = "", decimals: int = 0, parent=None) -> None:
        super().__init__(unit, decimals, parent)
        self.values: list[float] = []
        self.colors: list[str] = []
        self.legend: list[tuple[str, str]] = []
        self.value_label = ""          # ex. « Crédit » dans l'info-bulle
        self.bar_ratio = 0.62          # largeur des barres / place disponible
        self.rounded = True
        self.zero_stub = 0.0           # hauteur (px) d'une barre à 0, pour que sa couleur se voie
        self.notes: list[str] = []     # texte ajouté à l'info-bulle de chaque barre

    def set_data(self, labels: list[str], values: list[float], colors: list[str] | str,
                 ref_lines: list[RefLine] | None = None, legend: list[tuple[str, str]] | None = None) -> None:
        self.labels, self.values = labels, values
        self.colors = [colors] * len(values) if isinstance(colors, str) else colors
        self.ref_lines = ref_lines or []
        self.legend = legend or []
        self._hover = None
        self.update()

    def _all_values(self) -> list[float]:
        return self.values

    def _legend(self) -> list[tuple[str, str]]:
        return self.legend

    def _x_positions(self, plot: QRectF) -> list[float]:
        n = len(self.labels)
        slot = plot.width() / max(n, 1)
        return [plot.left() + slot * (i + 0.5) for i in range(n)]

    def _draw_data(self, p: QPainter, plot: QRectF, xs, y_of) -> None:
        slot = plot.width() / max(len(xs), 1)
        w = max(slot * self.bar_ratio if not self.rounded else min(slot * self.bar_ratio, 46), 2)
        base = y_of(0)
        p.setPen(Qt.PenStyle.NoPen)
        for i, (x, v) in enumerate(zip(xs, self.values)):
            color = QColor(self.colors[i] if i < len(self.colors) else theme.GREEN)
            if self._hover is not None and i != self._hover:
                color.setAlpha(170)
            p.setBrush(color)
            top = y_of(v) if v or not self.zero_stub else base - self.zero_stub
            rect = QRectF(x - w / 2, min(top, base), w, max(abs(base - top), 1))
            if self.rounded:
                p.drawRoundedRect(rect, min(4, w / 3), min(4, w / 3))
            else:
                p.drawRect(rect)
        if self._hover is not None and self._hover < len(xs):
            v = self.values[self._hover]
            x, top = xs[self._hover], y_of(v) if v or not self.zero_stub else base - self.zero_stub
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 150), 2))
            p.drawRect(QRectF(x - w / 2, min(top, base), w, max(abs(base - top), 1)))

    def _tooltip(self, i: int) -> str:
        label = f"{self.value_label} : " if self.value_label else ""
        text = f"<b>{self.labels[i]}</b><br>{label}{_fmt(self.values[i], self.decimals)} {self.unit}"
        if i < len(self.notes) and self.notes[i]:
            text += f"<br>{self.notes[i]}"
        return text


class SmoothAreaChart(_ChartBase):
    """Courbe lissée avec aire en dégradé (graphique d'énergie de l'onglet Technique de l'application)."""

    LINE = "#2E7D32"
    AREA = "#4CAF50"

    def __init__(self, unit: str = "", value_label: str = "", parent=None) -> None:
        super().__init__(unit, 0, parent)
        self.values: list[float] = []
        self.value_label = value_label
        self.divisions = 4
        self.dashed_grid = True
        self.vertical_grid = True

    def set_data(self, labels: list[str], values: list[float], y_max: float,
                 ref_lines: list[RefLine] | None = None) -> None:
        self.labels, self.values, self.y_max = labels, values, y_max
        self.ref_lines = ref_lines or []
        self._hover = None
        self.update()

    def _all_values(self) -> list[float]:
        return self.values

    def _x_positions(self, plot: QRectF) -> list[float]:
        n = len(self.labels)
        if n == 1:
            return [plot.center().x()]
        return [plot.left() + i * plot.width() / (n - 1) for i in range(n)]

    def _draw_data(self, p: QPainter, plot: QRectF, xs, y_of) -> None:
        pts = [QPointF(x, y_of(v)) for x, v in zip(xs, self.values)]
        if len(pts) > 1:
            # Bézier : points de contrôle à mi-distance horizontale (comme l'application)
            line = QPainterPath(pts[0])
            for a, b in zip(pts, pts[1:]):
                cx = (a.x() + b.x()) / 2
                line.cubicTo(QPointF(cx, a.y()), QPointF(cx, b.y()), b)
            area = QPainterPath(line)
            area.lineTo(pts[-1].x(), plot.bottom())
            area.lineTo(pts[0].x(), plot.bottom())
            area.closeSubpath()
            grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
            top = QColor(self.AREA)
            top.setAlpha(80)
            bottom = QColor(self.AREA)
            bottom.setAlpha(0)
            grad.setColorAt(0, top)
            grad.setColorAt(1, bottom)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawPath(area)
            p.setPen(QPen(QColor(self.LINE), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(line)
        many = len(pts) > 120                    # beaucoup de jours : point seulement au survol
        for i, pt in enumerate(pts):
            big = i == self._hover
            if many and not big:
                continue
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.WHITE))
            p.drawEllipse(pt, 6.5 if big else 5, 6.5 if big else 5)
            p.setBrush(QColor(self.LINE))
            p.drawEllipse(pt, 4.5 if big else 3.6, 4.5 if big else 3.6)

    def _tooltip(self, i: int) -> str:
        label = f"{self.value_label} : " if self.value_label else ""
        return f"<b>{self.labels[i]}</b><br>{label}{int(self.values[i])} {self.unit}"


class DistributionBar(QWidget):
    """Barre horizontale empilée (jours normaux / tolérance / hors tolérance)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.parts: list[tuple[float, str]] = []
        self.setFixedHeight(16)

    def set_parts(self, parts: list[tuple[float, str]]) -> None:
        self.parts = parts
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect, 8, 8)
        p.setClipPath(clip)
        p.fillRect(rect, QColor(theme.GRID))
        total = sum(v for v, _ in self.parts)
        x = rect.left()
        if total > 0:
            for v, color in self.parts:
                w = rect.width() * v / total
                p.fillRect(QRectF(x, rect.top(), w, rect.height()), QColor(color))
                x += w
        p.end()


class HourlyChart(LineChart):
    """Courbes heure par heure sur plusieurs jours, au style du graphique « Énergie max journalière » :
    courbes lissées avec aire en dégradé, grille pointillée, axe 0 → max + 10 % (arrondi).
    Séparateur et date à chaque minuit. ``zero_based=False`` (tension) : axe ajusté aux valeurs."""

    def __init__(self, unit: str = "", decimals: int = 0, zero_based: bool = True, parent=None) -> None:
        super().__init__(unit=unit, decimals=decimals, zero_based=zero_based, parent=parent)
        self.break_gaps = True
        self.break_days = False        # True : une courbe par jour (cumul remis à 0 à minuit)
        self.hours: list = []          # datetime de chaque point
        self.dashed_grid = True
        self.setMinimumHeight(400)

    def set_hours(self, hours: list, labels: list[str], series: list[Series]) -> None:
        self.hours = hours
        if not self.zero_based:
            self.y_max = None          # axe min → max avec une marge (_y_range)
            self.set_data(labels, series)
            return
        values = [v for s in series for v in s.values if v is not None]
        # max + 10 %, arrondi à une graduation ronde (ex. 93 -> 100, graduations de 20)
        top = max(max(values, default=0) * 1.1, 1.0)
        step = _nice_step(top, 4)
        self.y_max = math.ceil(top / step) * step
        self.set_data(labels, series)

    def _x_positions(self, plot: QRectF) -> list[float]:
        n = len(self.labels)
        if n == 1:
            return [plot.center().x()]
        return [plot.left() + i * plot.width() / (n - 1) for i in range(n)]

    def _segments(self, xs, values, y_of) -> list[list[QPointF]]:
        segments: list[list[QPointF]] = [[]]
        for i, (x, v) in enumerate(zip(xs, values)):
            if (self._breaks_before(i) or v is None) and segments[-1]:
                segments.append([])
            if v is not None:
                segments[-1].append(QPointF(x, y_of(v)))
        return [seg for seg in segments if seg]

    def _draw_data(self, p: QPainter, plot: QRectF, xs, y_of) -> None:
        n_points = len(xs)
        # Tous les points sont montrés ; plus petits quand l'intervalle est long (7 jours : 168 points)
        outer, inner = (4.5, 3.2) if n_points <= 48 else (3.6, 2.5) if n_points <= 96 else (3.0, 2.0)
        for s in self.series:
            color = QColor(s.color)
            for seg in self._segments(xs, s.values, y_of):
                # Bézier : points de contrôle à mi-distance horizontale (comme le graphique journalier)
                line = QPainterPath(seg[0])
                for a, b in zip(seg, seg[1:]):
                    cx = (a.x() + b.x()) / 2
                    line.cubicTo(QPointF(cx, a.y()), QPointF(cx, b.y()), b)
                if len(seg) > 1:
                    area = QPainterPath(line)
                    area.lineTo(seg[-1].x(), plot.bottom())
                    area.lineTo(seg[0].x(), plot.bottom())
                    area.closeSubpath()
                    grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
                    top = QColor(color)
                    top.setAlpha(70 if len(self.series) == 1 else 40)
                    bottom = QColor(color)
                    bottom.setAlpha(0)
                    grad.setColorAt(0, top)
                    grad.setColorAt(1, bottom)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(grad)
                    p.drawPath(area)
                    p.setPen(QPen(color, 2.6 if n_points <= 48 else 2.0, Qt.PenStyle.SolidLine,
                                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawPath(line)
                # Points cerclés de blanc
                for pt in seg:
                    self._dot(p, pt, color, outer, inner)
            if self._hover is not None and self._hover < len(s.values) and s.values[self._hover] is not None:
                self._dot(p, QPointF(xs[self._hover], y_of(s.values[self._hover])), color, 6.5, 4.5)

    @staticmethod
    def _dot(p: QPainter, pt: QPointF, color: QColor, outer: float, inner: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WHITE))
        p.drawEllipse(pt, outer, outer)
        p.setBrush(color)
        p.drawEllipse(pt, inner, inner)

    def _legend(self) -> list[tuple[str, str]]:
        return []                      # les couleurs sont sur les boutons des clients

    def _breaks_before(self, i: int) -> bool:
        return self.break_days and i < len(self.hours) and self.hours[i].hour == 0

    def _draw_x_axis(self, p: QPainter, plot: QRectF, xs: list[float], fm, grid_pen: QPen) -> None:
        if not self.hours:
            return
        step = (xs[1] - xs[0]) if len(xs) > 1 else plot.width()
        day_pen = QPen(QColor("#AEBBB3"), 1.2, Qt.PenStyle.DashLine)
        for i, (x, h) in enumerate(zip(xs, self.hours)):
            if h.hour == 0:
                # Minuit : trait plein et date
                p.setPen(day_pen)
                p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom() + 4))
                p.setPen(QColor(theme.TEXT))
                p.drawText(QRectF(x + 3, plot.bottom() + 4, 80, 16), Qt.AlignmentFlag.AlignLeft,
                           f"{h:%d/%m}")
            elif h.hour % 6 == 0 and step * 6 >= fm.horizontalAdvance("18h") + 8:
                # 6h, 12h, 18h : graduation légère si la place le permet
                p.setPen(grid_pen)
                p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
                if step * 6 >= fm.horizontalAdvance("00/00") + 30:
                    p.setPen(QColor(theme.MUTED))
                    p.drawText(QRectF(x - 20, plot.bottom() + 18, 40, 14),
                               Qt.AlignmentFlag.AlignHCenter, f"{h.hour}h")


class EventStrip(QWidget):
    """Frise des évènements : une ligne par type d'alerte, une case par jour (colorée si l'alerte a eu
    lieu ce jour-là). Survol : nombre d'évènements et heures du premier et du dernier."""

    ROW_H, ROW_GAP, AXIS_H = 16, 6, 20

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.days: list[str] = []
        self.rows: list = []          # EventSummary (nom, couleur, per_day)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, days: list[str], rows: list) -> None:
        self.days, self.rows = days, rows
        self.setFixedHeight(len(rows) * (self.ROW_H + self.ROW_GAP) + self.AXIS_H)
        self.update()

    def _label_w(self) -> int:
        fm = self.fontMetrics()
        return max((fm.horizontalAdvance(r.name) for r in self.rows), default=0) + 16

    def _cell_w(self) -> float:
        return (self.width() - self._label_w()) / max(len(self.days), 1)

    def paintEvent(self, _event) -> None:  # noqa: N802
        if not self.days:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, cw = self._label_w(), self._cell_w()
        gap = 1.0 if cw >= 4 else 0.0
        radius = min(3.0, cw / 3)
        for r_i, row in enumerate(self.rows):
            y = r_i * (self.ROW_H + self.ROW_GAP)
            active = bool(row.per_day)
            p.setPen(QColor(theme.TEXT if active else theme.MUTED))
            p.drawText(QRectF(0, y, left - 8, self.ROW_H),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), row.name)
            p.setPen(Qt.PenStyle.NoPen)
            for d_i, day in enumerate(self.days):
                rect = QRectF(left + d_i * cw, y, max(cw - gap, 1.0), self.ROW_H)
                p.setBrush(QColor(row.color if day in row.per_day else theme.GRID))
                p.drawRoundedRect(rect, radius, radius)
        # Axe des dates : environ une étiquette tous les 90 px
        small = QFont(self.font())
        small.setPointSizeF(max(self.font().pointSizeF() - 1.5, 7))
        p.setFont(small)
        p.setPen(QColor(theme.MUTED))
        y = len(self.rows) * (self.ROW_H + self.ROW_GAP)
        step = max(1, math.ceil(90 / max(cw, 0.1)))
        for d_i in range(0, len(self.days), step):
            x = left + d_i * cw
            p.drawText(QRectF(x, y, 60, self.AXIS_H),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self.days[d_i][:5])
        p.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        left, cw = self._label_w(), self._cell_w()
        d_i = int((pos.x() - left) // cw) if pos.x() >= left else -1
        r_i = int(pos.y() // (self.ROW_H + self.ROW_GAP))
        if not (0 <= d_i < len(self.days) and 0 <= r_i < len(self.rows)):
            QToolTip.hideText()
            return
        day, row = self.days[d_i], self.rows[r_i]
        info = row.per_day.get(day)
        if info is None:
            text = f"<b>{day}</b><br>{row.name} : aucun"
        else:
            hours = info.first if info.first == info.last else f"{info.first} → {info.last}"
            text = (f"<b>{day}</b><br><span style='color:{row.color}'>●</span> {row.name}<br>"
                    f"{info.count} évènement{'s' if info.count > 1 else ''} · {hours}")
            if info.values.n:
                text += f"<br>{info.values.described()}"
        QToolTip.showText(event.globalPosition().toPoint(), text, self)

    def leaveEvent(self, _event) -> None:  # noqa: N802
        QToolTip.hideText()
