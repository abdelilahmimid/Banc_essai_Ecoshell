"""Supervision : tracé des courbes à partir de l'historique, et axe des temps."""

from bisect import bisect_left
from math import ceil, isfinite
from communication.protocol import bounded_measurement_value, format_decimal_fr
from interface.theme import Colors



class SupervisionGraphDataMixin:
    def _normalize_value(self, key: str, value: float) -> float:
        """Valeur tracée : bornée pour les tendances, sinon en % de la plage."""
        bounded_value = bounded_measurement_value(key, value)
        if key in self.TREND_GRAPH_KEYS:
            return bounded_value

        min_value, max_value = self.sensor_limits[key]
        span = max_value - min_value
        if span <= 0:
            return 0.0

        normalized = ((bounded_value - min_value) / span) * 100.0
        return max(0.0, min(100.0, normalized))

    def _display_points_for_key(self, key: str) -> list[tuple[float, float, float]]:
        """Retourne les points avec leur vraie position temporelle en secondes."""
        return self.history.get(key, [])

    def _trim_graph_history(self, key: str) -> None:
        """Garde les dernières secondes utiles à la fenêtre choisie, quel que soit le débit."""
        points = self.history.get(key)
        if not points:
            return

        # Durée gardée : 5 min + marge, ou plus si Paramètres demande une fenêtre plus longue.
        kept_seconds = max(
            self.GRAPH_HISTORY_SECONDS,
            self.graph_window_seconds + self.GRAPH_HISTORY_MARGIN_SECONDS,
        )
        oldest_kept_time = points[-1][0] - kept_seconds
        if points[0][0] < oldest_kept_time:
            # Points triés par temps : recherche dichotomique du premier point à garder.
            first_kept = bisect_left(points, oldest_kept_time, key=lambda point: point[0])
            del points[:first_kept]

        # Filet de sécurité : jamais plus de GRAPH_MAX_HISTORY_POINTS points par courbe.
        if len(points) > self.GRAPH_MAX_HISTORY_POINTS:
            del points[: len(points) - self.GRAPH_MAX_HISTORY_POINTS]

    def _refresh_graph(self) -> None:
        """Redessine les trois graphes sur la fenêtre de temps glissante."""
        for key, curve in self.curves.items():
            if not self.visible_graphs.get(key, True):
                curve.setData([], [])
                continue

            points = self._display_points_for_key(key)
            if not points:
                curve.setData([], [])
                continue

            x_values = [timestamp for timestamp, _normalized, _raw in points]
            y_values = [normalized for _timestamp, normalized, _raw in points]
            curve.setData(x_values, y_values)

        x_min, x_max, data_x_max = self._latest_graph_window()

        self._update_torque_axis(x_min, x_max)
        self._update_power_axis(x_min, x_max)

        self._refresh_temperature_graph()
        self._refresh_energy_graph()

        self._update_graph_x_limits(data_x_max)

        self._set_graph_x_range(x_min, x_max)

    def freeze_latest_graph_window(self) -> None:
        """Garde Pause/Arrêt centré sur les dernières données, sans auto-zoom large."""
        # Pause ou arrêt : les cartes montrent la toute dernière valeur reçue.
        self.flush_card_values()
        x_min, x_max, data_x_max = self._latest_graph_window()
        self._update_graph_x_limits(data_x_max)
        self._set_graph_x_range(x_min, x_max)
        self._refresh_energy_graph()
        self._hide_all_graph_cursors()

    def _latest_graph_window(self) -> tuple[float, float, float]:
        """Fenêtre de temps à afficher : début, fin et limite des données."""
        right_padding = self.GRAPH_RIGHT_PADDING_SECONDS
        current_time = self._latest_graph_time()
        data_x_max = max(self.graph_window_seconds, current_time + right_padding)

        if current_time <= self.graph_window_seconds:
            return 0.0, data_x_max, data_x_max

        x_max = current_time + right_padding
        x_min = max(0.0, x_max - self.graph_window_seconds)
        return x_min, x_max, data_x_max

    def _refresh_temperature_graph(self) -> None:
        """Redessine le Bilan de puissance : électrique, mécanique, pertes, rendement."""
        key = self.SECONDARY_GRAPH_KEY
        if not self.visible_graphs.get(key, True):
            self._clear_power_graph()
            return

        points = self._display_points_for_key(key)
        if not points:
            # Sans P élec (batterie non mesurée sur le banc actuel), P méca reste tracée
            # seule : le graphe n'est plus vide alors que le couplemètre mesure.
            self._clear_power_graph()
            mechanical = self._display_points_for_key("MECH_PWR")
            mech_x = [timestamp for timestamp, _normalized, _raw in mechanical]
            self.power_mech_curve.setData(
                mech_x,
                [self._power_axis_value(raw) for _timestamp, _normalized, raw in mechanical],
            )
            self.power_zero_curve.setData(mech_x, [0.0] * len(mech_x))
            return

        timestamps = [timestamp for timestamp, _normalized, _raw in points]
        electrical = [
            self._power_axis_value(raw) for _timestamp, _normalized, raw in points
        ]
        self.temperature_curve.setData(timestamps, electrical)

        # P méca seulement aux instants où P élec existe (sommet de la pile).
        mechanical_by_time = {
            timestamp: self._power_axis_value(raw)
            for timestamp, _normalized, raw in self._display_points_for_key("MECH_PWR")
        }
        mech_x = []
        mech_y = []
        for timestamp, electrical_value in zip(timestamps, electrical):
            mechanical_value = mechanical_by_time.get(timestamp)
            if mechanical_value is None:
                continue

            mech_x.append(timestamp)
            # P méca bornée à P élec pour éviter des pertes négatives à l'écran.
            mech_y.append(min(mechanical_value, electrical_value))

        self.power_mech_curve.setData(mech_x, mech_y)
        self.power_zero_curve.setData(mech_x, [0.0] * len(mech_x))

        efficiency_points = self._display_points_for_key("EFF")
        self.efficiency_curve.setData(
            [timestamp for timestamp, _normalized, _raw in efficiency_points],
            [
                max(0.0, min(100.0, float(raw)))
                for _timestamp, _normalized, raw in efficiency_points
            ],
        )

    def _power_axis_value(self, raw_value: float) -> float:
        """Borne a l'axe du graphe, pas a la limite theorique de 2000 W."""
        return max(0.0, min(self.POWER_AXIS_MAX_W, float(raw_value)))

    def _clear_power_graph(self) -> None:
        """Vide toutes les courbes du Bilan de puissance."""
        for item in (
            self.temperature_curve,
            self.power_mech_curve,
            self.power_zero_curve,
            self.efficiency_curve,
        ):
            item.setData([], [])

    def _refresh_energy_graph(self) -> None:
        """Trace les quatre grandeurs electriques dans leurs deux bandes."""
        if not hasattr(self, "electrical_curves"):
            return

        for key, curve in self.electrical_curves.items():
            if not self.visible_graphs.get(key, True):
                curve.setData([], [])
                continue

            points = self._display_points_for_key(key)
            if not points:
                curve.setData([], [])
                continue

            # Valeur brute, bornée à la plage de la bande pour rester visible.
            curve.setData(
                [timestamp for timestamp, _normalized, _raw in points],
                [
                    self._band_bounded_value(key, raw)
                    for _timestamp, _normalized, raw in points
                ],
            )

    def _band_bounded_value(self, key: str, raw_value: float) -> float:
        """Borne la valeur affichee a la plage materielle de sa grandeur."""
        y_min, y_max = self.sensor_limits[key]
        return max(float(y_min), min(float(y_max), float(raw_value)))

    def _update_secondary_time_axis_ticks(self, x_min: float, x_max: float) -> None:
        """Aligne les axes de temps des graphes électrique et de puissance."""
        ticks, major_step = self._time_axis_ticks(x_min, x_max)
        self._sync_time_grid_steps(major_step)
        label = self._time_axis_label(ticks)

        for attribute in ("temperature_plot_widget", "electrical_plot_widget"):
            plot_widget = getattr(self, attribute, None)
            if plot_widget is None:
                continue

            plot_widget.getAxis("bottom").setTicks([ticks])
            plot_widget.setLabel(
                "bottom",
                label,
                color=Colors.DARK_TEXT,
                size="10pt",
            )

    def _set_graph_x_range(
        self,
        x_min: float,
        x_max: float,
    ) -> tuple[float, float]:
        """Synchronise et borne la plage de temps des deux bilans."""
        x_min, x_max = self._bounded_graph_x_range(x_min, x_max)
        if self._syncing_time_range:
            return x_min, x_max

        self._syncing_time_range = True
        try:
            self.plot_widget.setXRange(x_min, x_max, padding=0)
            if hasattr(self, "temperature_plot_widget"):
                self.temperature_plot_widget.setXRange(x_min, x_max, padding=0)
            # Le graphe électrique partage la même base de temps.
            if hasattr(self, "electrical_plot_widget"):
                self.electrical_plot_widget.setXRange(x_min, x_max, padding=0)
        finally:
            self._syncing_time_range = False

        self._update_time_axis_ticks(x_min, x_max)
        self._update_secondary_time_axis_ticks(x_min, x_max)
        return x_min, x_max

    def _bounded_graph_x_range(
        self,
        x_min: float,
        x_max: float,
    ) -> tuple[float, float]:
        """Borne la plage de temps demandée entre 0 et la fin des données."""
        max_range = max(
            self.graph_window_seconds,
            float(self._graph_x_max_limit),
        )
        if not isfinite(x_min) or not isfinite(x_max) or x_max <= x_min:
            return 0.0, max_range

        visible_range = max(
            self.GRAPH_MIN_X_RANGE_SECONDS,
            min(float(x_max - x_min), max_range),
        )
        if visible_range >= max_range:
            return 0.0, max_range

        bounded_min = max(0.0, min(float(x_min), max_range - visible_range))
        return bounded_min, bounded_min + visible_range

    def _update_graph_x_limits(self, data_x_max: float) -> None:
        """Empêche le zoom/pan de partir dans une zone vide du graphe."""
        max_range = max(self.graph_window_seconds, data_x_max)
        self._graph_x_max_limit = max_range
        view_boxes = [self.plot_widget.getViewBox()]
        view_boxes.extend(getattr(self, "performance_view_boxes", {}).values())
        if hasattr(self, "temperature_plot_widget"):
            view_boxes.append(self.temperature_plot_widget.getViewBox())
        view_boxes.extend(getattr(self, "temperature_energy_view_boxes", {}).values())

        configured_view_boxes = set()
        for view_box in view_boxes:
            identity = id(view_box)
            if identity in configured_view_boxes:
                continue
            configured_view_boxes.add(identity)
            view_box.setLimits(
                xMin=0.0,
                xMax=max_range,
                minXRange=self.GRAPH_MIN_X_RANGE_SECONDS,
                maxXRange=max_range,
            )

    def _latest_graph_time(self) -> float:
        """Retourne le dernier temps réellement affiché dans l'historique."""
        latest_time = 0.0

        for points in self.history.values():
            if points:
                latest_time = max(latest_time, points[-1][0])

        return latest_time

    def _update_time_axis_ticks(self, x_min: float, x_max: float) -> None:
        """Graduations et titre de l'axe du temps du Bilan mécanique."""
        ticks, major_step = self._time_axis_ticks(x_min, x_max)
        self._sync_time_grid_steps(major_step)
        bottom_axis = self.plot_widget.getAxis("bottom")
        bottom_axis.setTicks([ticks])
        self.plot_widget.setLabel(
            "bottom",
            self._time_axis_label(ticks),
            color=Colors.DARK_TEXT,
            size="11pt",
        )

    def _time_axis_ticks(
        self,
        x_min: float,
        x_max: float,
    ) -> tuple[list[tuple[float, str]], float]:
        """Graduations de temps adaptées à la largeur visible."""
        x_min, x_max = self._bounded_graph_x_range(x_min, x_max)
        visible_range = max(self.GRAPH_MIN_X_RANGE_SECONDS, x_max - x_min)
        major_step = self._time_tick_step(visible_range)
        first_tick = ceil((x_min - 0.0000001) / major_step) * major_step
        ticks = []
        for index in range(self.TIME_AXIS_MAX_TICKS):
            value = first_tick + index * major_step
            if value > x_max + 0.000001:
                break
            ticks.append(
                (
                    value,
                    self._format_time_tick(value, major_step),
                )
            )

        return ticks, major_step

    def _sync_time_grid_steps(self, major_step: float) -> None:
        """Garde les deux grilles alignees sur les graduations temporelles."""
        minor_step = major_step / self.GRAPH_GRID_MINOR_DIVISIONS
        for grid_item in (
            getattr(self, "performance_grid", None),
            getattr(self, "temperature_grid", None),
        ):
            if grid_item is not None:
                grid_item.set_x_steps(major_step, minor_step)

    def _handle_time_range_changed(self, _view_box, view_range) -> None:
        """Recale les trois graphes sur la même plage de temps après un zoom."""
        if self._syncing_time_range:
            return

        self._set_graph_x_range(view_range[0], view_range[1])
        self._refresh_energy_graph()

    def _time_tick_step(self, visible_range: float) -> float:
        """Pas de graduation lisible selon le zoom (5 s sous la minute)."""
        if visible_range <= 0.10:
            target_labels = 10
        elif visible_range <= self.SECONDS_PER_MINUTE:
            target_labels = 12
        else:
            target_labels = 7
        desired_step = visible_range / target_labels

        for step in (
            0.005,
            0.01,
            0.02,
            0.05,
            0.1,
            0.2,
            0.5,
            1,
            2,
            5,
            10,
            15,
            30,
            60,
            120,
            300,
            600,
        ):
            if step >= desired_step:
                return float(step)

        return max(900.0, ceil(desired_step / 900.0) * 900.0)

    @staticmethod
    def _time_axis_label(ticks) -> str:
        """Titre de l'axe du temps : « min:s » seulement si une graduation l'affiche."""
        # L'intitulé suit ce que les graduations écrivent réellement (5, 10… ou 1:30).
        if any(":" in str(text) for _value, text in ticks):
            return "Temps (min:s)"
        return "Temps (s)"

    @staticmethod
    def _time_tick_decimals(major_step: float) -> int:
        """Nombre de décimales des graduations selon le pas."""
        if major_step < 0.01:
            return 3
        if major_step < 0.1:
            return 2
        if major_step < 1.0:
            return 1
        return 0

    def _format_time_tick(self, value: float, major_step: float) -> str:
        """Écrit une graduation de temps : secondes sous la minute, min:s au-delà."""
        decimals = self._time_tick_decimals(major_step)
        scale = 10**decimals
        rounded_value = round(max(0.0, value) * scale) / scale

        if rounded_value < self.SECONDS_PER_MINUTE:
            if decimals == 0:
                return str(int(rounded_value))
            return format_decimal_fr(rounded_value, decimals)

        minutes = int(rounded_value // 60)
        seconds = rounded_value - minutes * 60
        if decimals == 0:
            return f"{minutes}:{int(seconds):02d}"

        seconds_width = 3 + decimals
        seconds_text = f"{seconds:0{seconds_width}.{decimals}f}".replace(".", ",")
        return f"{minutes}:{seconds_text}"
