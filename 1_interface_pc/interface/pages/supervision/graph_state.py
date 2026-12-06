"""Supervision : fenêtre de temps, plages, repères d'événements et historique des courbes."""

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from communication.protocol import (
    HARDWARE_LIMITS,
    MEASUREMENT_LIMITS,
    MEASUREMENT_UNITS,
    format_decimal_fr,
)
from configuration.display_ranges import DEFAULT_MEASUREMENT_LIMITS


GRAPH_SECONDS_PER_MINUTE = 60.0
GRAPH_Y_TOP_HEADROOM_FRACTION = 0.06


class SupervisionGraphStateMixin:
    SECONDS_PER_MINUTE = GRAPH_SECONDS_PER_MINUTE
    Y_TOP_HEADROOM_FRACTION = GRAPH_Y_TOP_HEADROOM_FRACTION

    def _lock_y_range(self, view_box, y_min: float, y_max: float) -> None:
        """Verrouille une vue sur [y_min, y_max], plus une petite marge en haut."""
        y_min = float(y_min)
        y_max = float(y_max)
        top = y_max + (y_max - y_min) * self.Y_TOP_HEADROOM_FRACTION
        span = top - y_min
        view_box.setLimits(yMin=y_min, yMax=top, minYRange=span, maxYRange=span)
        view_box.setYRange(y_min, top, padding=0)
        view_box.setMouseEnabled(x=True, y=False)

    def _set_electrical_y_ranges(self) -> None:
        """Verrouille chaque vue de Tensions et courants sur la plage de sa grandeur."""
        for key, view_box in self.electrical_view_boxes.items():
            y_min, y_max = self.sensor_limits[key]
            self._lock_y_range(view_box, y_min, y_max)

    def update_plots(self) -> None:
        """Rafraîchit l'affichage du graphe selon la sélection courante."""
        for key, curve in self.curves.items():
            curve.setVisible(self.visible_graphs.get(key, True))

        self.temperature_curve.setVisible(
            self.visible_graphs.get(self.SECONDARY_GRAPH_KEY, True)
        )

        for key, curve in self.electrical_curves.items():
            curve.setVisible(self.visible_graphs.get(key, True))

        for axes in (
            self.performance_axes,
            self.temperature_energy_axes,
            self.electrical_axes,
        ):
            for key, axis in axes.items():
                # show()/hide() de pyqtgraph libèrent aussi la largeur de l'axe.
                if self.visible_graphs.get(key, True):
                    axis.show()
                else:
                    axis.hide()

        self.temperature_setpoint_line.setVisible(self.visible_graphs.get("TEMP", True))
        for key, line in self.motor_limit_lines.items():
            line.setVisible(
                self._motor_limit_set and self.visible_graphs.get(key, True)
            )

        self._hide_all_graph_cursors()

        self._refresh_graph()

    def clear_plots(self) -> None:
        """Vide toutes les courbes du graphe et retire les repères d'événements."""
        for key in self.history:
            self.history[key] = []

        for plot_widget, line, label in self.event_markers:
            plot_widget.removeItem(line)
            plot_widget.removeItem(label)
        self.event_markers.clear()

        for curve in self.curves.values():
            curve.setData([], [])

        self.temperature_curve.setData([], [])
        for curve in self.electrical_curves.values():
            curve.setData([], [])

        self._hide_all_graph_cursors()
        self.torque_axis.reset()
        self._apply_torque_axis_scale()
        self.power_axis_scale.reset()
        self._apply_power_axis_scale()
        self.graph_sample_index = 0
        self._last_graph_refresh_time = 0.0
        self._force_next_graph_refresh = True
        self._update_graph_x_limits(self.graph_window_seconds)
        self._set_graph_x_range(0, self.graph_window_seconds)

    def add_event_marker(
        self,
        time_seconds: float,
        label: str,
        on_electrical_graph: bool = False,
    ) -> None:
        """Pose un repère vertical daté sur le Bilan mécanique (et Tensions et courants si demandé)."""
        plot_widgets = [self.plot_widget]
        if on_electrical_graph:
            plot_widgets.append(self.electrical_plot_widget)

        for plot_widget in plot_widgets:
            y_min, y_max = plot_widget.getPlotItem().vb.viewRange()[1]
            # Deux hauteurs d'étiquette en alternance : deux repères proches restent lisibles.
            row = (
                sum(
                    1
                    for widget, _line, _label in self.event_markers
                    if widget is plot_widget
                )
                % 2
            )
            line = pg.InfiniteLine(
                pos=time_seconds,
                angle=90,
                movable=False,
                pen=pg.mkPen(self.EVENT_MARKER_COLOR, width=1.0, style=Qt.DashLine),
            )
            text = pg.TextItem(label, color=self.EVENT_MARKER_COLOR, anchor=(0, 0))
            text.setFont(QFont("Segoe UI", 8))
            text.setPos(
                time_seconds + self.graph_window_seconds * 0.006,
                y_max - (y_max - y_min) * (0.02 + 0.08 * row),
            )
            line.setZValue(10)
            text.setZValue(11)
            plot_widget.addItem(line, ignoreBounds=True)
            plot_widget.addItem(text, ignoreBounds=True)
            self.event_markers.append((plot_widget, line, text))

    def reset_graph_window(self) -> None:
        """Restaure la fenetre temporelle de la Supervision a sa valeur par defaut."""
        self.graph_window_seconds = float(self.GRAPH_WINDOW_SECONDS)

        previous_state = self.graph_window_combo.blockSignals(True)
        self.graph_window_combo.setCurrentIndex(
            self.graph_window_combo.findText("60 s")
        )
        self.graph_window_combo.blockSignals(previous_state)

        self._update_graph_x_limits(self.graph_window_seconds)
        self._set_graph_x_range(0.0, self.graph_window_seconds)

        self.graph_window_changed.emit(self.graph_window_seconds)

    def _temperature_line(
        self, value: float, color: str, name: str, position: float, style
    ) -> pg.InfiniteLine:
        """Trait horizontal de température, étiqueté « nom 85 °C » à sa position le long de l'axe."""
        line = pg.InfiniteLine(
            pos=value,
            angle=0,
            movable=False,
            pen=pg.mkPen(color, width=1.1, style=style),
            label=name + " {value:.0f}\u00a0°C",
            labelOpts={
                "position": position,
                "color": color,
                "anchors": [(0.5, 1.0), (0.5, 1.0)],
                "movable": False,
            },
        )
        line.setZValue(5)
        line.label.setFont(QFont("Segoe UI", 8))
        self._performance_view_box_for_key("TEMP").addItem(line)
        return line

    def set_ventilation_setpoint(self, setpoint: float) -> None:
        """Consigne de ventilation (Paramètres, envoyée à la Mega) : seul trait du graphe.

        La carte Température passe en orange au-dessus de la consigne ; au-dessus de
        la plage d'affichage, elle affiche « -- » et le Journal signale le hors plage.
        """
        setpoint = float(setpoint)
        self.temperature_setpoint_line.setValue(setpoint)
        card = self.sensor_cards.get("TEMP")
        if card is not None:
            card.set_alert_thresholds(setpoint, HARDWARE_LIMITS["TEMP"][1])
            card.secondary_formatter = lambda value: (
                "au-dessus de la consigne" if value >= setpoint else ""
            )

    def set_motor_limits(self, voltage_max: float, current_max: float) -> None:
        """Maxi de la Mega (U_MOT_MAX, I_MOT_MAX) : ligne pointillée et couleur des cartes.

        La carte passe en orange à 90 % du maxi et en rouge au maxi : la régulation
        de la Mega se limite au-delà.
        """
        self._motor_limit_set = True
        for key, limit in (("MOT_VOLT", voltage_max), ("MOT_CURR", current_max)):
            line = self.motor_limit_lines[key]
            line.setValue(float(limit))
            line.setVisible(self.visible_graphs.get(key, True))
            unit = MEASUREMENT_UNITS.get(key, "")
            line.setToolTip(f"Maxi de la Mega : {format_decimal_fr(limit, 1)} {unit}")
            card = self.sensor_cards.get(key)
            if card is not None:
                card.set_alert_thresholds(0.9 * float(limit), float(limit))

    def apply_measurement_limits(self) -> None:
        """Plages d'affichage (Paramètres) appliquées tout de suite : cartes, axes et grilles."""
        for key, card in self.sensor_cards.items():
            minimum, maximum = MEASUREMENT_LIMITS.get(key, self.sensor_limits[key])
            self.sensor_limits[key] = (float(minimum), float(maximum))
            card.set_range(minimum, maximum)

        # Bilan mécanique : vitesse et température, puis couple (échelle automatique bornée).
        for key, axis in self.performance_axes.items():
            if key != "TOR":
                axis.setTicks(self._performance_axis_ticks(key))
        self._set_performance_y_ranges()
        self.torque_axis.limits = tuple(
            float(value) for value in MEASUREMENT_LIMITS["TOR"]
        )
        self.torque_axis.reset()
        self._apply_torque_axis_scale()
        self._set_grid_y_steps(
            self.performance_grid,
            **self._grid_steps(
                MEASUREMENT_LIMITS["TEMP"],
                DEFAULT_MEASUREMENT_LIMITS["TEMP"],
                self.PERFORMANCE_GRID_MAJOR_Y_STEP,
                self.PERFORMANCE_GRID_MINOR_Y_STEP,
            ),
        )

        # Bilan électrique : tensions et courants.
        for key, axis in self.electrical_axes.items():
            axis.setTicks(self._energy_axis_ticks(key))
        self._set_electrical_y_ranges()
        self._set_grid_y_steps(
            self.electrical_grid,
            **self._grid_steps(
                MEASUREMENT_LIMITS["BAT_VOLT"],
                DEFAULT_MEASUREMENT_LIMITS["BAT_VOLT"],
                self.ELECTRICAL_GRID_MAJOR_Y_STEP,
                self.ELECTRICAL_GRID_MINOR_Y_STEP,
            ),
        )

        # Bilan de puissance : la plus grande des deux plages de puissance, et le rendement.
        self.POWER_AXIS_MAX_W = float(
            max(MEASUREMENT_LIMITS["ELEC_PWR"][1], MEASUREMENT_LIMITS["MECH_PWR"][1])
        )
        self.temperature_energy_axes[self.SECONDARY_GRAPH_KEY].setTicks(
            self._axis_ticks(0, int(self.POWER_AXIS_MAX_W), 250, 50)
            if self.POWER_AXIS_MAX_W == self.DEFAULT_POWER_AXIS_MAX_W
            else self._range_ticks(0.0, self.POWER_AXIS_MAX_W)
        )
        self.temperature_energy_axes["EFF"].setTicks(
            self._axis_ticks(0, 100, 50, 10)
            if self.sensor_limits["EFF"] == DEFAULT_MEASUREMENT_LIMITS["EFF"]
            else self._range_ticks(*self.sensor_limits["EFF"])
        )
        self._set_temperature_energy_y_ranges()
        self._set_grid_y_steps(
            self.temperature_grid,
            **self._grid_steps(
                (0.0, self.POWER_AXIS_MAX_W),
                (0.0, self.DEFAULT_POWER_AXIS_MAX_W),
                self.POWER_GRID_MAJOR_Y_STEP,
                self.POWER_GRID_MINOR_Y_STEP,
            ),
        )
        # Puissance : échelle automatique (0-20 W au départ, au plus 0-POWER_AXIS_MAX_W).
        self.power_axis_scale.limits = (0.0, self.POWER_AXIS_MAX_W)
        self.power_axis_scale.reset()
        self._apply_power_axis_scale()

        # Les anciennes positions étaient bornées aux anciennes plages.
        # Repartir des données brutes évite de garder une courbe écrêtée après
        # l'élargissement d'une plage, ou hors de l'axe après son rétrécissement.
        for key, points in self.history.items():
            self.history[key] = [
                (timestamp, self._normalize_value(key, raw), raw)
                for timestamp, _normalized, raw in points
            ]
        self._refresh_graph()

    @staticmethod
    def _set_grid_y_steps(grid, y_major_step: float, y_minor_step: float) -> None:
        """Pas horizontaux d'une grille de graphe, redessinée tout de suite."""
        grid.y_major_step = y_major_step
        grid.y_minor_step = y_minor_step
        grid.update()
