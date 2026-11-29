"""Axes et grille des graphes de Supervision."""

import pyqtgraph as pg
from PySide6.QtCore import QLineF, QRectF, Qt
from PySide6.QtGui import QColor

from interface import theme as theme_module


class ShiftedAxisItem(pg.AxisItem):
    """AxisItem avec un petit decalage horizontal controle pour son label."""

    def __init__(
        self,
        orientation: str,
        label_shift_x: int = 0,
    ) -> None:
        self.label_shift_x = label_shift_x
        self._label_shift_applied = False
        super().__init__(orientation)

    def resizeEvent(self, event=None) -> None:
        """Réapplique le décalage du libellé d'axe après redimensionnement."""
        if (
            self.label_shift_x
            and self._label_shift_applied
            and self.label is not None
        ):
            position = self.label.pos()
            self.label.setPos(position.x() - self.label_shift_x, position.y())
            self._label_shift_applied = False

        super().resizeEvent(event)

        if self.label_shift_x and self.label is not None:
            position = self.label.pos()
            self.label.setPos(position.x() + self.label_shift_x, position.y())
            self._label_shift_applied = True

    def generateDrawSpecs(self, painter):
        """Garde les graduations des axes verticaux à l'intérieur de l'axe."""
        specs = super().generateDrawSpecs(painter)
        if specs is None or self.orientation not in ("left", "right"):
            return specs

        axis_spec, tick_specs, text_specs = specs
        axis_rect = self.mapRectFromParent(self.geometry())
        top_limit = axis_rect.top() + 1
        bottom_limit = axis_rect.bottom() - 1
        adjusted_text_specs = []
        for text_rect, flags, text in text_specs:
            adjusted_rect = QRectF(text_rect)
            if adjusted_rect.top() < top_limit:
                adjusted_rect.moveTop(top_limit)
            if adjusted_rect.bottom() > bottom_limit:
                adjusted_rect.moveBottom(bottom_limit)
            adjusted_text_specs.append((adjusted_rect, flags, text))

        return axis_spec, tick_specs, adjusted_text_specs


class IndustrialGridItem(pg.GraphicsObject):
    """Grille sombre a traits fins, stable et lisible pour les graphes."""

    MAX_GRID_LINES = 900

    def __init__(
        self,
        x_major_step: float,
        x_minor_step: float,
        y_major_step: float,
        y_minor_step: float,
        major_color: str,
        minor_color: str,
        y_major_color: str | None = None,
        y_minor_color: str | None = None,
    ) -> None:
        super().__init__()
        self.x_major_step = x_major_step
        self.x_minor_step = x_minor_step
        self.y_major_step = y_major_step
        self.y_minor_step = y_minor_step
        # Couleurs gardées : la grille se recolore au changement de thème.
        self._colors = (major_color, minor_color, y_major_color, y_minor_color)
        self._make_pens()
        self._bounds = QRectF(-1_000_000, -1_000_000, 2_000_000, 2_000_000)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setAcceptHoverEvents(False)

    def _make_pens(self) -> None:
        """Stylos de la grille à partir des couleurs gardées."""
        major_color, minor_color, y_major_color, y_minor_color = self._colors
        self.major_pen = self._make_pen(major_color, alpha=150)
        self.minor_pen = self._make_pen(minor_color, alpha=95)
        # Lignes horizontales à la couleur de l'axe, atténuées derrière les courbes.
        self.y_major_pen = (
            self._make_pen(y_major_color, alpha=80)
            if y_major_color is not None
            else self.major_pen
        )
        self.y_minor_pen = (
            self._make_pen(y_minor_color, alpha=45)
            if y_minor_color is not None
            else self.minor_pen
        )

    def refresh_colors(self) -> None:
        """Thème changé : couleurs du thème en service, grille redessinée."""
        self._colors = tuple(theme_module.recolor(color) for color in self._colors)
        self._make_pens()
        self.update()

    def set_x_steps(self, major_step: float, minor_step: float) -> None:
        """Synchronise la grille temporelle avec le niveau de zoom courant."""
        if major_step <= 0 or minor_step <= 0:
            return

        if (
            self.x_major_step == major_step
            and self.x_minor_step == minor_step
        ):
            return

        self.x_major_step = major_step
        self.x_minor_step = minor_step
        self.update()

    def boundingRect(self) -> QRectF:
        """Zone de dessin très large : la grille couvre toute la vue."""
        return self._bounds

    def paint(self, painter, _option, _widget=None) -> None:
        """Dessine la grille fine puis la grille principale dans la zone visible."""
        view_box = self.getViewBox()
        if view_box is None:
            return

        rect = view_box.viewRect()
        if rect.isNull():
            return

        painter.setClipRect(rect)
        self._draw_grid_level(
            painter,
            rect,
            x_step=self.x_minor_step,
            y_step=self.y_minor_step,
            pen=self.minor_pen,
            y_pen=self.y_minor_pen,
            skip_x_step=self.x_major_step,
            skip_y_step=self.y_major_step,
        )
        self._draw_grid_level(
            painter,
            rect,
            x_step=self.x_major_step,
            y_step=self.y_major_step,
            pen=self.major_pen,
            y_pen=self.y_major_pen,
        )

    def _draw_grid_level(
        self,
        painter,
        rect,
        x_step: float,
        y_step: float,
        pen,
        y_pen=None,
        skip_x_step: float | None = None,
        skip_y_step: float | None = None,
    ) -> None:
        """Trace un niveau de grille : verticales puis horizontales."""
        painter.setPen(pen)

        for x_value in self._grid_values(rect.left(), rect.right(), x_step):
            if self._is_major_line(x_value, skip_x_step):
                continue
            painter.drawLine(
                QLineF(x_value, rect.top(), x_value, rect.bottom())
            )

        painter.setPen(pen if y_pen is None else y_pen)
        for y_value in self._grid_values(rect.top(), rect.bottom(), y_step):
            if self._is_major_line(y_value, skip_y_step):
                continue
            painter.drawLine(
                QLineF(rect.left(), y_value, rect.right(), y_value)
            )

    def _grid_values(self, start: float, end: float, step: float):
        """Positions des lignes de grille entre start et end."""
        if step <= 0:
            return

        value = (start // step) * step
        if value < start:
            value += step

        line_count = 0
        while value <= end and line_count < self.MAX_GRID_LINES:
            yield value
            value += step
            line_count += 1

    @staticmethod
    def _is_major_line(value: float, major_step: float | None) -> bool:
        """Vrai si la valeur tombe sur une ligne principale (déjà tracée)."""
        if major_step is None or major_step <= 0:
            return False

        ratio = value / major_step
        return abs(ratio - round(ratio)) < 0.000001

    @staticmethod
    def _make_pen(color: str, alpha: int):
        """Stylo fin et cosmétique, de couleur et d'opacité données."""
        grid_color = QColor(color)
        grid_color.setAlpha(alpha)
        pen = pg.mkPen(grid_color, width=1)
        pen.setCosmetic(True)
        return pen
