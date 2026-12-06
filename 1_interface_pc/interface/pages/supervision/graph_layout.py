"""Supervision : construction des graphes (bandes tensions / courants, axes, légendes)."""

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout
from communication.protocol import MEASUREMENT_LIMITS
from configuration.display_ranges import DEFAULT_MEASUREMENT_LIMITS
from interface.graphs.axes import IndustrialGridItem
from interface.theme import (
    CURSOR_COLOR,
    CURSOR_MARKER_SIZE,
    CURSOR_TOOLTIP_BACKGROUND,
    Colors,
    lighter_color,
)
from interface.widgets.accessibility import describe_chart


class SupervisionGraphLayoutMixin:
    def _configure_plot_canvas(
        self,
        plot_widget: pg.PlotWidget,
        y_major_step: float,
        y_minor_step: float,
        y_major_color: str | None = None,
        y_minor_color: str | None = None,
    ) -> IndustrialGridItem:
        """Applique le fond et la grille fine commune aux graphes de la Supervision."""
        plot_widget.setBackground(self.GRAPH_CANVAS_BACKGROUND)
        plot_widget.showGrid(x=False, y=False)

        grid_item = IndustrialGridItem(
            x_major_step=self.GRAPH_TIME_MAJOR_STEP_SECONDS,
            x_minor_step=self.GRAPH_TIME_MINOR_STEP_SECONDS,
            y_major_step=y_major_step,
            y_minor_step=y_minor_step,
            major_color=self.GRAPH_GRID_MAJOR_COLOR,
            minor_color=self.GRAPH_GRID_MINOR_COLOR,
            y_major_color=y_major_color,
            y_minor_color=y_minor_color,
        )
        grid_item.setZValue(-100)
        plot_widget.addItem(grid_item, ignoreBounds=True)
        return grid_item

    def _configure_performance_axes(self) -> None:
        """Configure les axes verticaux du Bilan mécanique (un axe par grandeur)."""
        plot_item = self.plot_widget.getPlotItem()
        main_view_box = plot_item.vb
        self._remove_native_performance_axes(plot_item)

        self.performance_left_axes_layout = pg.GraphicsLayout()
        self.performance_right_axes_layout = pg.GraphicsLayout()
        self.performance_axes = {}
        for axes_layout in (
            self.performance_left_axes_layout,
            self.performance_right_axes_layout,
        ):
            axes_layout.setSpacing(self.MECHANICAL_AXIS_COLUMN_GAP)
            axes_layout.setContentsMargins(0, 0, 0, 0)

        plot_item.layout.addItem(self.performance_left_axes_layout, 2, 0)
        plot_item.layout.addItem(self.performance_right_axes_layout, 2, 2)

        self.performance_view_boxes = {
            "TEMP": main_view_box,
        }

        self.performance_view_boxes["TOR"] = self._add_performance_axis(
            key="TOR",
            orientation="left",
            label="Couple (N·m)",
            color=self.sensor_colors["TOR"],
            axes_layout=self.performance_left_axes_layout,
            axis_column=0,
            # Graduations a deux ou trois decimales (« 0,05 », « -0,02 »).
            width=42,
            label_shift_x=self.AXIS_LABEL_COMPACT_INSET,
        )
        self.performance_axes["TEMP"] = self._add_axis_for_view(
            main_view_box,
            orientation="left",
            label="Température (°C)",
            color=self.sensor_colors["TEMP"],
            axes_layout=self.performance_left_axes_layout,
            axis_column=1,
            width=44,
            label_shift_x=12 + self.AXIS_LABEL_COMPACT_INSET,
        )

        # SPD à droite, dans la colonne libérée par l'ancien axe P méca.
        self.performance_view_boxes["SPD"] = self._add_performance_axis(
            key="SPD",
            orientation="right",
            label="Vitesse (tr/min)",
            color=self.sensor_colors["SPD"],
            axes_layout=self.performance_right_axes_layout,
            axis_column=0,
            width=42,
            label_shift_x=-self.AXIS_LABEL_COMPACT_INSET,
        )

        for key, axis in self.performance_axes.items():
            axis.setTicks(self._performance_axis_ticks(key))

        self._set_performance_y_ranges()
        self._apply_torque_axis_scale()
        main_view_box.sigResized.connect(self._update_performance_view_boxes)
        self._update_performance_view_boxes()

    def _build_electrical_bands_panel(self, axis_pen, text_pen) -> QFrame:
        """Construit le graphe Tensions et courants : quatre courbes, chacune avec son axe."""
        panel = QFrame()
        panel.setObjectName("GraphPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(
            self.GRAPH_PANEL_HORIZONTAL_MARGIN,
            8,
            self.GRAPH_PANEL_HORIZONTAL_MARGIN,
            8,
        )
        layout.setSpacing(4)

        title = QLabel("Tensions et courants")
        title.setObjectName("GraphTitle")
        layout.addWidget(title)

        self.electrical_curves = {}

        plot_widget = pg.PlotWidget()
        self.electrical_grid = self._configure_plot_canvas(
            plot_widget,
            **self._grid_steps(
                MEASUREMENT_LIMITS["BAT_VOLT"],
                DEFAULT_MEASUREMENT_LIMITS["BAT_VOLT"],
                self.ELECTRICAL_GRID_MAJOR_Y_STEP,
                self.ELECTRICAL_GRID_MINOR_Y_STEP,
            ),
            y_major_color=self.VOLTAGE_AXIS_COLOR,
            y_minor_color=self.VOLTAGE_AXIS_COLOR,
        )
        plot_item = plot_widget.getPlotItem()
        plot_item.hideButtons()
        plot_item.setMenuEnabled(False)
        plot_widget.setMinimumHeight(self.BAND_PLOT_MIN_HEIGHT)

        # Un axe par grandeur : tensions à gauche, courants à droite.
        self._remove_native_performance_axes(plot_item)
        main_view_box = plot_item.vb

        self.electrical_left_axes_layout = pg.GraphicsLayout()
        self.electrical_right_axes_layout = pg.GraphicsLayout()
        for axes_layout in (
            self.electrical_left_axes_layout,
            self.electrical_right_axes_layout,
        ):
            # Petit écart entre les deux axes d'un même côté.
            axes_layout.setSpacing(self.ENERGY_AXIS_COLUMN_GAP)
            axes_layout.setContentsMargins(0, 0, 0, 0)

        plot_item.layout.addItem(self.electrical_left_axes_layout, 2, 0)
        plot_item.layout.addItem(self.electrical_right_axes_layout, 2, 2)

        # U bat garde la vue principale ; les trois autres ont une vue liée en X.
        self.electrical_view_boxes = {"BAT_VOLT": main_view_box}
        self.electrical_axes = {
            "BAT_VOLT": self._add_axis_for_view(
                main_view_box,
                orientation="left",
                label="U bat (V)",
                color=self.sensor_colors["BAT_VOLT"],
                axes_layout=self.electrical_left_axes_layout,
                axis_column=0,
                width=32,
                label_shift_x=self.ENERGY_AXIS_LABEL_COMPACT_INSET,
            ),
        }
        for key, orientation, axes_layout, axis_column, label, width in (
            (
                "MOT_VOLT",
                "left",
                self.electrical_left_axes_layout,
                1,
                "U mot (V)",
                32,
            ),
            (
                "BAT_CURR",
                "right",
                self.electrical_right_axes_layout,
                0,
                "I bat (A)",
                32,
            ),
            (
                "MOT_CURR",
                "right",
                self.electrical_right_axes_layout,
                1,
                "I mot (A)",
                # « 7,07 » est la plus large des graduations electriques.
                36,
            ),
        ):
            view_box = pg.ViewBox()
            plot_item.scene().addItem(view_box)
            view_box.setXLink(main_view_box)
            if key == "BAT_CURR":
                label_shift = -self.BAT_CURRENT_AXIS_LABEL_INSET
            else:
                label_shift = (
                    self.ENERGY_AXIS_LABEL_COMPACT_INSET
                    if orientation == "left"
                    else -self.ENERGY_AXIS_LABEL_COMPACT_INSET
                )
            self.electrical_axes[key] = self._add_axis_for_view(
                view_box,
                orientation=orientation,
                label=label,
                color=self.sensor_colors[key],
                axes_layout=axes_layout,
                axis_column=axis_column,
                width=width,
                label_shift_x=label_shift,
            )
            self.electrical_view_boxes[key] = view_box

        for key, axis in self.electrical_axes.items():
            axis.setTicks(self._energy_axis_ticks(key))

        # Chaque vue est verrouillée sur la plage matérielle de sa grandeur.
        self._set_electrical_y_ranges()

        bottom_axis = plot_widget.getAxis("bottom")
        bottom_axis.setPen(axis_pen)
        bottom_axis.setTextPen(text_pen)
        bottom_axis.enableAutoSIPrefix(False)
        bottom_axis.setHeight(40)
        bottom_axis.setStyle(
            showValues=True,
            tickTextOffset=7,
            autoExpandTextSpace=True,
            tickFont=QFont("Segoe UI", 9),
            textFillLimits=[(0, 0.95)],
        )
        plot_widget.setLabel(
            "bottom",
            "Temps (s)",
            color=Colors.DARK_TEXT,
            size="10pt",
        )

        for key in (*self.VOLTAGE_BAND_KEYS, *self.CURRENT_BAND_KEYS):
            curve = pg.PlotDataItem(
                [],
                [],
                pen=pg.mkPen(
                    color=self.sensor_colors[key],
                    width=self.GRAPH_CURVE_WIDTH,
                ),
            )
            curve.setZValue(6)
            self.electrical_view_boxes[key].addItem(curve)
            self.electrical_curves[key] = curve

        # Tension et courant moteur maxi de la Mega (Paramètres > Plages des cartes).
        self.motor_limit_lines: dict[str, pg.InfiniteLine] = {}
        for key in ("MOT_VOLT", "MOT_CURR"):
            line = pg.InfiniteLine(
                angle=0,
                movable=False,
                pen=pg.mkPen(self.sensor_colors[key], width=1.0, style=Qt.DashLine),
            )
            line.setZValue(5)
            line.hide()
            self.electrical_view_boxes[key].addItem(line)
            self.motor_limit_lines[key] = line

        # Un repère de curseur par courbe, dans la vue de sa grandeur.
        self.electrical_cursor_marker_items = {}
        for key in (*self.VOLTAGE_BAND_KEYS, *self.CURRENT_BAND_KEYS):
            color = self.sensor_colors[key]
            marker = pg.ScatterPlotItem(
                [],
                [],
                size=CURSOR_MARKER_SIZE,
                brush=pg.mkBrush(color),
                pen=pg.mkPen(lighter_color(color), width=1.5),
            )
            marker.setZValue(24)
            marker.hide()
            self.electrical_view_boxes[key].addItem(marker)
            self.electrical_cursor_marker_items[key] = marker

        self.electrical_cursor_v_line = pg.InfiniteLine(
            angle=90,
            movable=False,
            pen=pg.mkPen(CURSOR_COLOR, width=1.0),
        )
        self.electrical_cursor_label = pg.TextItem(
            "",
            color=Colors.DARK_TEXT,
            anchor=(0, 0),
            border=pg.mkPen(CURSOR_COLOR, width=1),
            fill=pg.mkBrush(CURSOR_TOOLTIP_BACKGROUND),
        )
        self.electrical_cursor_label.setFont(
            QFont("Consolas", self.CURSOR_LABEL_FONT_SIZE)
        )
        self.electrical_cursor_v_line.setZValue(20)
        self.electrical_cursor_label.setZValue(21)
        self.electrical_cursor_v_line.hide()
        self.electrical_cursor_label.hide()
        plot_widget.addItem(self.electrical_cursor_v_line)
        plot_widget.addItem(self.electrical_cursor_label)
        self.electrical_mouse_proxy = pg.SignalProxy(
            plot_widget.scene().sigMouseMoved,
            rateLimit=30,
            slot=self._handle_electrical_graph_mouse_moved,
        )

        self.electrical_plot_widget = plot_widget
        describe_chart(
            plot_widget,
            "Tensions et courants",
            "Abscisse : temps en minutes et secondes. Les tensions et les courants mesurés sont présentés dans deux bandes avec leurs échelles respectives.",
        )

        plot_item.vb.sigResized.connect(self._update_electrical_view_box)
        self._update_electrical_view_box()
        # Un zoom ici recale aussi les deux autres graphes.
        plot_item.vb.sigXRangeChanged.connect(self._handle_time_range_changed)

        layout.addWidget(plot_widget, 1)
        return panel

    def _update_electrical_view_box(self) -> None:
        """Aligne les vues superposées (U mot, I bat, I mot) sur la vue principale."""
        main_view_box = self.electrical_plot_widget.getPlotItem().vb
        for view_box in self.electrical_view_boxes.values():
            if view_box is main_view_box:
                continue

            view_box.setGeometry(main_view_box.sceneBoundingRect())
            view_box.linkedViewChanged(main_view_box, view_box.XAxis)

    def _configure_temperature_energy_axes(self) -> None:
        """Relie les vues du Bilan de puissance (puissance, rendement) et des bandes."""
        plot_item = self.temperature_plot_widget.getPlotItem()
        main_view_box = plot_item.vb
        self._remove_native_performance_axes(plot_item)
        # Marge haute pour ne pas couper l'étiquette la plus haute (1000 W, 100 %).
        plot_item.layout.setContentsMargins(0, 10, 0, 0)

        self.temperature_left_axes_layout = pg.GraphicsLayout()
        self.temperature_right_axes_layout = pg.GraphicsLayout()
        for axes_layout in (
            self.temperature_left_axes_layout,
            self.temperature_right_axes_layout,
        ):
            axes_layout.setSpacing(self.ENERGY_AXIS_COLUMN_GAP)
            axes_layout.setContentsMargins(0, 0, 0, 0)

        plot_item.layout.addItem(self.temperature_left_axes_layout, 2, 0)
        plot_item.layout.addItem(self.temperature_right_axes_layout, 2, 2)

        self.temperature_energy_view_boxes = {
            self.SECONDARY_GRAPH_KEY: main_view_box,
        }
        for key in (*self.VOLTAGE_BAND_KEYS, *self.CURRENT_BAND_KEYS):
            self.temperature_energy_view_boxes[key] = self.electrical_view_boxes[key]

        # Le rendement (%) a sa propre graduation, à droite.
        self.efficiency_view_box = pg.ViewBox()
        plot_item.scene().addItem(self.efficiency_view_box)
        self.efficiency_view_box.setXLink(main_view_box)
        self.temperature_energy_view_boxes["EFF"] = self.efficiency_view_box

        power_axis = self._add_axis_for_view(
            main_view_box,
            orientation="left",
            label="Puissance (W)",
            # Axe partagé par trois séries : teinte de famille.
            color=self.POWER_AXIS_COLOR,
            axes_layout=self.temperature_left_axes_layout,
            axis_column=0,
            width=44,
            label_shift_x=self.ENERGY_AXIS_LABEL_COMPACT_INSET,
        )
        power_axis.setTicks(
            self._axis_ticks(0, int(self.POWER_AXIS_MAX_W), 250, 50)
            if self.POWER_AXIS_MAX_W == self.DEFAULT_POWER_AXIS_MAX_W
            else self._range_ticks(0.0, self.POWER_AXIS_MAX_W)
        )
        efficiency_axis = self._add_axis_for_view(
            self.efficiency_view_box,
            orientation="right",
            label="Rendement (%)",
            color=self.sensor_colors["EFF"],
            axes_layout=self.temperature_right_axes_layout,
            axis_column=0,
            width=44,
            label_shift_x=-self.ENERGY_AXIS_LABEL_COMPACT_INSET,
        )
        efficiency_axis.setTicks(
            self._axis_ticks(0, 100, 50, 10)
            if self.sensor_limits["EFF"] == DEFAULT_MEASUREMENT_LIMITS["EFF"]
            else self._range_ticks(*self.sensor_limits["EFF"])
        )
        self.temperature_energy_axes = {
            self.SECONDARY_GRAPH_KEY: power_axis,
            "EFF": efficiency_axis,
        }

        self._set_temperature_energy_y_ranges()
        self._apply_power_axis_scale()
        main_view_box.sigResized.connect(self._update_temperature_energy_view_boxes)
        self._update_temperature_energy_view_boxes()
