"""Supervision : échelles des axes des trois graphes (couple auto, tensions, courants, puissance)."""

from math import ceil, floor, log10
import pyqtgraph as pg
from PySide6.QtGui import QColor, QFont
from configuration.display_ranges import DEFAULT_MEASUREMENT_LIMITS
from interface import theme as theme_module
from interface.display_format import nice_axis_steps
from interface.graphs.axes import ShiftedAxisItem
from interface.theme import Colors, lighter_color


class SupervisionGraphAxesMixin:
    @staticmethod
    def _axis_ticks(
        start: float,
        end: float,
        major_step: float,
        minor_step: float,
    ) -> list[list[tuple[float, str]]]:
        """Graduations principales numérotées et secondaires vides entre start et end."""

        def tick_values(step: float) -> list[float]:
            """Valeurs espacées de step entre start et end."""
            count = int(round((end - start) / step))
            return [start + index * step for index in range(count + 1)]

        major_ticks = [(value, f"{value:g}") for value in tick_values(major_step)]
        major_positions = {round(value, 6) for value, _ in major_ticks}
        minor_ticks = [
            (value, "")
            for value in tick_values(minor_step)
            if round(value, 6) not in major_positions
        ]
        return [major_ticks, minor_ticks]

    @staticmethod
    def _grid_steps(
        limits: tuple[float, float],
        default_limits: tuple[float, float],
        default_major: float,
        default_minor: float,
    ) -> dict[str, float]:
        """Pas de la grille : ceux d'origine pour la plage d'origine, sinon des pas « ronds »."""
        if tuple(limits) == tuple(default_limits):
            return {"y_major_step": default_major, "y_minor_step": default_minor}
        major, minor = nice_axis_steps(*limits)
        return {"y_major_step": major, "y_minor_step": minor}

    @staticmethod
    def _range_ticks(minimum: float, maximum: float) -> list[list[tuple[float, str]]]:
        """Graduations d'une plage réglée dans Paramètres : multiples d'un pas « rond »."""
        major_step, minor_step = nice_axis_steps(minimum, maximum)

        def multiples(step: float) -> list[float]:
            first = ceil(minimum / step - 1e-9)
            last = floor(maximum / step + 1e-9)
            return [index * step for index in range(first, last + 1)]

        major_ticks = [
            (value, f"{value:g}".replace(".", ",")) for value in multiples(major_step)
        ]
        major_positions = {round(value, 6) for value, _ in major_ticks}
        minor_ticks = [
            (value, "")
            for value in multiples(minor_step)
            if round(value, 6) not in major_positions
        ]
        return [major_ticks, minor_ticks]

    def _performance_axis_ticks(
        self,
        key: str,
    ) -> list[list[tuple[int, str]]]:
        """Graduations des axes du Bilan mécanique (fixes pour les plages d'origine)."""
        if key != "TOR" and self.sensor_limits[key] != DEFAULT_MEASUREMENT_LIMITS[key]:
            return self._range_ticks(*self.sensor_limits[key])
        tick_specs = {
            "TOR": (-10, 10, 5, 1),
            "SPD": (0, 1200, 400, 100),
            "TEMP": (0, 120, 20, 5),
        }
        start, end, major_step, minor_step = tick_specs[key]
        return self._axis_ticks(start, end, major_step, minor_step)

    def _energy_axis_ticks(self, key: str) -> list[list[tuple[float, str]]]:
        """Graduations des axes tension, courant et puissance."""
        if self.sensor_limits[key] != DEFAULT_MEASUREMENT_LIMITS[key]:
            return self._range_ticks(*self.sensor_limits[key])
        if key == "MOT_CURR":
            return [
                [
                    (0.0, "0"),
                    (2.0, "2"),
                    (4.0, "4"),
                    (6.0, "6"),
                    (7.07, "7,07"),
                ],
                [(1.0, ""), (3.0, ""), (5.0, ""), (7.0, "")],
            ]
        if key == "BAT_CURR":
            return self._axis_ticks(0, 10, 2, 1)
        if key == "MOT_VOLT":
            return self._axis_ticks(0, 36, 6, 2)
        return self._axis_ticks(0, 50, 10, 2)  # BAT_VOLT

    def _set_temperature_energy_y_ranges(self) -> None:
        """Verrouille les échelles verticales du Bilan de puissance."""
        # Rendement verrouillé sur 0-100 % ; puissance sur 0-POWER_AXIS_MAX_W.
        range_overrides = {
            id(self.temperature_plot_widget.getViewBox()): (
                0.0,
                self.POWER_AXIS_MAX_W,
            ),
        }

        for key, view_box in self.temperature_energy_view_boxes.items():
            y_min, y_max = range_overrides.get(id(view_box), self.sensor_limits[key])
            y_min = float(y_min)
            y_max = float(y_max)
            span = y_max - y_min
            view_box.setYRange(y_min, y_max, padding=0)
            view_box.setMouseEnabled(x=True, y=False)
            view_box.setLimits(
                yMin=y_min,
                yMax=y_max,
                minYRange=span,
                maxYRange=span,
            )

    def _update_temperature_energy_view_boxes(self) -> None:
        """Aligne les vues superposées du Bilan de puissance."""
        # Les vues électriques sont recalées par _update_electrical_view_box.
        main_view_box = self.temperature_plot_widget.getPlotItem().vb
        electrical_view_boxes = {
            id(view_box) for view_box in self.electrical_view_boxes.values()
        }
        for view_box in self.temperature_energy_view_boxes.values():
            if view_box is main_view_box or id(view_box) in electrical_view_boxes:
                continue

            view_box.setGeometry(main_view_box.sceneBoundingRect())
            view_box.linkedViewChanged(main_view_box, view_box.XAxis)

    def _add_performance_axis(
        self,
        key: str,
        orientation: str,
        label: str,
        color: str,
        axes_layout,
        axis_column: int,
        width: int = 60,
        label_shift_x: int = 0,
    ) -> pg.ViewBox:
        """Ajoute au Bilan mécanique une vue superposée avec son axe."""
        plot_item = self.plot_widget.getPlotItem()
        view_box = pg.ViewBox()
        plot_item.scene().addItem(view_box)
        view_box.setXLink(plot_item.vb)
        axis = self._add_axis_for_view(
            view_box,
            orientation=orientation,
            label=label,
            color=color,
            axes_layout=axes_layout,
            axis_column=axis_column,
            width=width,
            label_shift_x=label_shift_x,
        )
        self.performance_axes[key] = axis
        return view_box

    def _remove_native_performance_axes(self, plot_item) -> None:
        """Libere les cellules gauche/droite natives de PyQtGraph."""
        for axis_name in ("left", "right"):
            axis = plot_item.getAxis(axis_name)
            axis.hide()
            try:
                plot_item.layout.removeItem(axis)
            except RuntimeError:
                pass

    def _add_axis_for_view(
        self,
        view_box,
        orientation: str,
        label: str,
        color: str,
        axes_layout,
        axis_column: int,
        width: int,
        label_shift_x: int = 0,
    ) -> pg.AxisItem:
        """Crée un axe stylé, le place dans sa colonne et le lie à la vue."""
        axis = ShiftedAxisItem(orientation, label_shift_x=label_shift_x)
        self._style_performance_axis(axis, label, color, width=width)
        axes_layout.addItem(axis, 0, axis_column)
        axis.linkToView(view_box)
        return axis

    def _style_performance_axis(
        self,
        axis,
        label: str,
        color: str,
        width: int,
    ) -> None:
        """Couleur, libellé, largeur et police d'un axe vertical."""
        axis.setPen(pg.mkPen(color, width=1.2))
        axis.setTextPen(pg.mkPen(color))
        axis.setLabel(label, color=color)
        axis.setWidth(width)
        axis.setStyle(
            tickLength=-7,
            tickTextOffset=1,
            autoExpandTextSpace=False,
            tickFont=QFont("Segoe UI", self.AXIS_TICK_FONT_SIZE),
        )
        axis.label.setFont(QFont("Segoe UI", self.AXIS_LABEL_FONT_SIZE, QFont.Bold))

    def _update_torque_axis(self, x_min: float, x_max: float) -> None:
        """Adapte l'axe du couple aux points visibles dans la fenetre."""
        visible = [
            value
            for timestamp, value, _raw in self.history.get("TOR", [])
            if x_min <= timestamp <= x_max
        ]
        if self.torque_axis.update(visible):
            self._apply_torque_axis_scale()

    def _update_power_axis(self, x_min: float, x_max: float) -> None:
        """Adapte l'axe du Bilan de puissance aux P élec et P méca visibles."""
        visible = [
            raw
            for key in (self.SECONDARY_GRAPH_KEY, "MECH_PWR")
            for timestamp, _normalized, raw in self.history.get(key, [])
            if x_min <= timestamp <= x_max
        ]
        if self.power_axis_scale.update(visible):
            self._apply_power_axis_scale()

    def _apply_power_axis_scale(self) -> None:
        """Applique l'échelle automatique courante à l'axe, à la vue et à la grille."""
        axes = getattr(self, "temperature_energy_axes", None)
        if not axes:
            return

        scale = self.power_axis_scale.scale
        axis = axes[self.SECONDARY_GRAPH_KEY]
        axis.enableAutoSIPrefix(False)
        self._lock_y_range(
            self.temperature_plot_widget.getViewBox(), scale.minimum, scale.maximum
        )
        axis.setTicks(scale.ticks())
        grid = getattr(self, "temperature_grid", None)
        if grid is not None:
            # Grille alignée sur les graduations (pas secondaire comme AxisScale.ticks).
            mantissa = round(scale.step / 10 ** floor(log10(scale.step)))
            self._set_grid_y_steps(grid, scale.step, scale.step / (4 if mantissa == 2 else 5))

    def _apply_torque_axis_scale(self) -> None:
        """Applique au couple l'échelle automatique courante."""
        view_box = self.performance_view_boxes.get("TOR")
        axis = self.performance_axes.get("TOR")
        if view_box is None or axis is None:
            return

        # Graduations déjà en N·m : pas de préfixe « (x0.001) » automatique.
        axis.enableAutoSIPrefix(False)
        scale = self.torque_axis.scale
        self._lock_y_range(view_box, scale.minimum, scale.maximum)
        axis.setTicks(scale.ticks())

    def _performance_view_box_for_key(self, key: str):
        """Vue du Bilan mécanique d'une grandeur (vue principale par défaut)."""
        return self.performance_view_boxes.get(
            key,
            self.plot_widget.getPlotItem().vb,
        )

    def _set_performance_y_ranges(self) -> None:
        """Verrouille l'échelle verticale de chaque vue du Bilan mécanique."""
        for key, view_box in self.performance_view_boxes.items():
            y_min, y_max = self._performance_axis_range(key)
            self._lock_y_range(view_box, y_min, y_max)

    def _performance_axis_range(self, key: str) -> tuple[float, float]:
        """Plage verticale d'une grandeur du Bilan mécanique."""
        y_min, y_max = self.sensor_limits.get(key, (0.0, 100.0))
        if key == "TOR":
            return min(0.0, y_min), max(2.0, y_max)
        return y_min, y_max

    def _update_performance_view_boxes(self) -> None:
        """Aligne les vues superposées du Bilan mécanique."""
        plot_item = self.plot_widget.getPlotItem()
        main_view_box = plot_item.vb

        for view_box in self.performance_view_boxes.values():
            if view_box is main_view_box:
                continue

            view_box.setGeometry(main_view_box.sceneBoundingRect())
            view_box.linkedViewChanged(main_view_box, view_box.XAxis)

    @staticmethod
    def _recolor_line(line: pg.InfiniteLine, color: str) -> None:
        """Trait (température, maxi, repère) : même style, nouvelle couleur, étiquette comprise."""
        pen = pg.mkPen(line.pen)
        pen.setColor(QColor(color))
        line.setPen(pen)
        label = getattr(line, "label", None)
        if label is not None:
            label.setColor(color)

    @staticmethod
    def _recolor_axis(axis, color: str | None = None, pen=None, text_pen=None) -> None:
        """Axe : traits, graduations et libellé (couleur du thème en service).

        Axe coloré : color ; axe neutre : pen et text_pen. Le style du libellé est lu
        avant setTextPen, qui le remplacerait par la couleur des graduations.
        """
        style = theme_module.recolor(dict(axis.labelStyle))
        if color is not None:
            pen, text_pen = pg.mkPen(color, width=1.2), pg.mkPen(color)
            if "color" in style:
                style["color"] = color
        if pen is not None:
            axis.setPen(pen)
        if text_pen is not None:
            axis.setTextPen(text_pen)
        axis.labelStyle = style
        axis._updateLabel()

    def refresh_theme(self) -> None:
        """Thème changé en direct : fonds, grilles, axes, courbes, curseurs et repères
        recolorés ; mesures, zoom et journal gardés.

        Feuilles de style, icônes et cartes de mesure suivent seuls (theme.apply_theme_live).
        """
        axis_pen = pg.mkPen(Colors.DARK_BORDER)
        text_pen = pg.mkPen(Colors.DARK_SUBTITLE)
        for plot_widget in (
            self.plot_widget,
            self.temperature_plot_widget,
            self.electrical_plot_widget,
        ):
            plot_widget.setBackground(self.GRAPH_CANVAS_BACKGROUND)
            self._recolor_axis(
                plot_widget.getAxis("bottom"), pen=axis_pen, text_pen=text_pen
            )
        for grid in (
            self.performance_grid,
            self.temperature_grid,
            self.electrical_grid,
        ):
            grid.refresh_colors()

        for key, axis in self.performance_axes.items():
            self._recolor_axis(axis, self.sensor_colors[key])
        for key, axis in self.electrical_axes.items():
            self._recolor_axis(axis, self.sensor_colors[key])
        self._recolor_axis(
            self.temperature_energy_axes[self.SECONDARY_GRAPH_KEY],
            self.POWER_AXIS_COLOR,
        )
        self._recolor_axis(
            self.temperature_energy_axes["EFF"], self.sensor_colors["EFF"]
        )

        for curves in (self.curves, self.electrical_curves):
            for key, curve in curves.items():
                curve.setPen(
                    pg.mkPen(
                        color=self.sensor_colors[key], width=self.GRAPH_CURVE_WIDTH
                    )
                )
        self.power_mech_curve.setPen(
            pg.mkPen(color=self.sensor_colors["MECH_PWR"], width=self.GRAPH_CURVE_WIDTH)
        )
        self.temperature_curve.setPen(
            pg.mkPen(
                color=self.sensor_colors[self.SECONDARY_GRAPH_KEY],
                width=self.GRAPH_CURVE_WIDTH + 0.8,
            )
        )
        self.efficiency_curve.setPen(
            pg.mkPen(color=self.sensor_colors["EFF"], width=1.6)
        )
        self.power_mech_fill.setBrush(pg.mkBrush(QColor(self.MECHANICAL_AREA_BRUSH)))
        self.power_losses_fill.setBrush(pg.mkBrush(QColor(self.LOSSES_AREA_BRUSH)))

        for markers in (
            self.cursor_marker_items,
            self.temperature_cursor_marker_items,
            self.electrical_cursor_marker_items,
        ):
            for key, marker in markers.items():
                color = self.sensor_colors[key]
                marker.setBrush(pg.mkBrush(color))
                marker.setPen(pg.mkPen(lighter_color(color), width=1.5))
        for line, label in (
            (self.cursor_v_line, self.cursor_label),
            (self.temperature_cursor_v_line, self.temperature_cursor_label),
            (self.electrical_cursor_v_line, self.electrical_cursor_label),
        ):
            line.setPen(pg.mkPen(theme_module.CURSOR_COLOR, width=1.0))
            label.setColor(Colors.DARK_TEXT)
            label.border = pg.mkPen(theme_module.CURSOR_COLOR, width=1)
            label.fill = pg.mkBrush(theme_module.CURSOR_TOOLTIP_BACKGROUND)
            label.update()

        self._recolor_line(self.temperature_setpoint_line, Colors.STATE_INFO)
        for key, line in self.motor_limit_lines.items():
            self._recolor_line(line, self.sensor_colors[key])
        for _plot_widget, line, text in self.event_markers:
            self._recolor_line(line, self.EVENT_MARKER_COLOR)
            text.setColor(self.EVENT_MARKER_COLOR)
