"""Supervision : curseur de lecture des trois graphes (ligne, étiquette, repères)."""

from bisect import bisect_left
from html import escape
from math import ceil, floor

import pyqtgraph as pg

from communication.protocol import (
    MEASUREMENT_SHORT_LABELS,
    MEASUREMENT_UNITS,
)
from interface.display_format import (
    format_measurement,
)
from interface.theme import (
    Colors,
)


class GraphCursor:
    """Bloc de méthodes utilisé par SupervisionPage sur la même instance.

    Cette composition conserve les signaux et l’état existants pendant
    la réorganisation des fichiers.
    """

    def _handle_graph_mouse_moved(self, event) -> None:
        """Survol du Bilan mécanique."""
        self._move_graph_cursor(self._mechanical_cursor, event)

    def _handle_temperature_graph_mouse_moved(self, event) -> None:
        """Survol du Bilan de puissance."""
        self._move_graph_cursor(self._power_cursor, event)

    def _handle_electrical_graph_mouse_moved(self, event) -> None:
        """Survol du graphe Tensions et courants."""
        self._move_graph_cursor(self._electrical_cursor, event)

    def _move_graph_cursor(self, cursor, event) -> None:
        """Place le curseur d'un graphe sur l'échantillon survolé et affiche ses valeurs."""
        if not event:
            return

        plot_widget, keys, rows_at, v_line, label, marker_items = cursor
        view_box = plot_widget.plotItem.vb
        position = event[0]
        if not view_box.sceneBoundingRect().contains(position):
            self._hide_cursor(cursor)
            return

        cursor_time = view_box.mapSceneToView(position).x()
        x_min, x_max = plot_widget.viewRange()[0]
        sample_time = self._nearest_visible_sample_time(keys, cursor_time, x_min, x_max)
        rows = [] if sample_time is None else rows_at(sample_time)
        if not rows:
            self._hide_cursor(cursor)
            return

        v_line.setPos(sample_time)
        label.setHtml(self._cursor_tooltip_html(sample_time, rows))
        _y_min, y_max = plot_widget.viewRange()[1]
        # Étiquette collée en haut du graphe : elle ne cache plus les courbes du bas.
        self._position_cursor_label(plot_widget, label, sample_time, y_max)

        # Un repère sur chaque courbe lue, à l'instant du curseur.
        marked_rows = {str(row["key"]): row for row in rows if row.get("marker")}
        for key, marker_item in marker_items.items():
            row = marked_rows.get(key)
            if row is None:
                marker_item.hide()
                continue

            marker_item.setData([sample_time], [float(row["display_value"])])
            marker_item.show()

        # Un seul curseur affiché à la fois.
        for other_cursor in self._graph_cursors:
            if other_cursor is not cursor:
                self._hide_cursor(other_cursor)
        v_line.show()
        label.show()

    @staticmethod
    def _hide_cursor(cursor) -> None:
        """Masque la ligne, l'étiquette et les repères d'un curseur."""
        _plot_widget, _keys, _rows_at, v_line, label, marker_items = cursor
        v_line.hide()
        label.hide()
        for marker_item in marker_items.values():
            marker_item.hide()

    def _hide_all_graph_cursors(self) -> None:
        """Masque les trois curseurs (mécanique, puissance, électrique)."""
        for cursor in self._graph_cursors:
            self._hide_cursor(cursor)

    def _electrical_cursor_rows(self, cursor_time: float) -> list[dict[str, object]]:
        """Lignes de l'étiquette du curseur pour les tensions et courants."""
        rows: list[dict[str, object]] = []
        for key in (*self.VOLTAGE_BAND_KEYS, *self.CURRENT_BAND_KEYS):
            if not self.visible_graphs.get(key, True):
                continue

            point = self._interpolated_curve_point(key, cursor_time)
            if point is None:
                continue

            _time_value, _normalized_value, raw_value = point
            rows.append(
                self._cursor_row(
                    key,
                    raw_value,
                    self._band_bounded_value(key, raw_value),
                    marker=True,
                )
            )

        return rows

    def _nearest_visible_sample_time(
        self,
        keys: tuple[str, ...],
        cursor_time: float,
        x_min: float,
        x_max: float,
    ) -> float | None:
        """Instant du curseur, au pas de 0,1 s, dans les données visibles."""
        visible_timestamps: list[float] = []
        for key in keys:
            if not self.visible_graphs.get(key, True):
                continue

            visible_timestamps.extend(
                timestamp
                for timestamp, _normalized, _raw in self._display_points_for_key(key)
                if x_min <= timestamp <= x_max
            )

        if not visible_timestamps:
            return None

        step = self.CURSOR_TIME_STEP_SECONDS
        first_index = ceil(min(visible_timestamps) / step - 0.000001)
        last_index = floor(max(visible_timestamps) / step + 0.000001)
        if first_index > last_index:
            return None

        cursor_index = floor(cursor_time / step + 0.5)
        cursor_index = max(first_index, min(last_index, cursor_index))
        return round(cursor_index * step, 10)

    def _performance_cursor_rows(self, cursor_time: float) -> list[dict[str, object]]:
        """Lignes de l'étiquette du curseur pour le Bilan mécanique."""
        rows: list[dict[str, object]] = []

        for key in self.TREND_GRAPH_KEYS:
            if not self.visible_graphs.get(key, True):
                continue

            point = self._interpolated_curve_point(key, cursor_time)
            if point is None:
                continue

            _time_value, normalized_value, raw_value = point
            rows.append(
                self._cursor_row(
                    key,
                    raw_value,
                    normalized_value,
                    marker=True,
                )
            )

        return rows

    def _temperature_cursor_rows(self, cursor_time: float) -> list[dict[str, object]]:
        """Compose la lecture du bilan : electrique, mecanique, pertes, rendement."""
        rows: list[dict[str, object]] = []

        secondary_key = self.SECONDARY_GRAPH_KEY
        elec_raw: float | None = None
        mech_raw: float | None = None

        # Valeurs rondes, sans décimale inutile (« 144 W », « 83 % »).
        if self.visible_graphs.get(secondary_key, True):
            point = self._interpolated_curve_point(secondary_key, cursor_time)
            if point is not None:
                elec_raw = point[2]
                rows.append(
                    {
                        "key": secondary_key,
                        "label": "électrique",
                        "value": f"{elec_raw:.0f} W",
                        "color": self.sensor_colors[secondary_key],
                        "display_value": elec_raw,
                        "marker": True,
                    }
                )

        if self.visible_graphs.get("MECH_PWR", True):
            point = self._interpolated_curve_point("MECH_PWR", cursor_time)
            if point is not None:
                mech_raw = point[2]
                rows.append(
                    {
                        "key": "MECH_PWR",
                        "label": "mécanique",
                        "value": f"{mech_raw:.0f} W",
                        "color": self.sensor_colors["MECH_PWR"],
                        "display_value": mech_raw,
                        "marker": True,
                    }
                )

        # Pertes = écart entre les deux courbes (aire rouge, sans repère).
        if elec_raw is not None and mech_raw is not None:
            losses = max(0.0, elec_raw - mech_raw)
            rows.append(
                {
                    "key": "LOSSES",
                    "label": "pertes",
                    "value": f"{losses:.0f} W",
                    "color": self.LOSSES_COLOR,
                    "display_value": losses,
                    "marker": False,
                }
            )

        if self.visible_graphs.get("EFF", True):
            point = self._interpolated_curve_point("EFF", cursor_time)
            if point is not None:
                eff_raw = point[2]
                rows.append(
                    {
                        "key": "EFF",
                        "label": "rendement",
                        "value": f"{eff_raw:.0f} %",
                        "color": self.sensor_colors["EFF"],
                        "display_value": eff_raw,
                        "marker": True,
                    }
                )

        return rows

    def _cursor_row(
        self,
        key: str,
        raw_value: float,
        display_value: float,
        marker: bool,
    ) -> dict[str, object]:
        """Ligne d'étiquette du curseur : libellé court, valeur et couleur."""
        return {
            "key": key,
            "label": MEASUREMENT_SHORT_LABELS.get(key, key),
            "value": self._format_graph_value(key, raw_value),
            "color": self.sensor_colors.get(key, Colors.DARK_TEXT),
            "display_value": display_value,
            "marker": marker,
        }

    def _cursor_time_text(self, cursor_time: float) -> str:
        """Meme convention que l'axe du temps : secondes, puis mn:s."""
        if cursor_time < self.SECONDS_PER_MINUTE:
            return f"{cursor_time:.1f} s".replace(".", ",")

        minutes = int(cursor_time // 60)
        seconds = cursor_time - minutes * 60
        if abs(seconds - round(seconds)) < 0.05:
            return f"{minutes}:{int(round(seconds)):02d}"
        return f"{minutes}:{seconds:04.1f}".replace(".", ",")

    def _cursor_tooltip_html(
        self,
        cursor_time: float,
        rows: list[dict[str, object]],
    ) -> str:
        """Contenu HTML de l'étiquette du curseur (temps puis valeurs)."""
        time_text = self._cursor_time_text(cursor_time)
        label_width = max(
            10,
            *(len(str(row["label"])) for row in rows),
        )
        html_lines = [
            (
                "<div style=\"font-family: Consolas, 'Cascadia Mono', monospace; "
                f"font-size: 10px; line-height: 1.5; color: {Colors.CURSOR_TEXT}; "
                "padding: 8px 10px; white-space: pre;\">"
            ),
            (
                "<div style=\"font-weight: 800; margin-bottom: 6px;\">"
                f"{escape(time_text)}</div>"
            ),
        ]
        for row in rows[:6]:
            label = f"{str(row['label']):<{label_width}}"
            value = str(row["value"])
            color = str(row["color"])
            html_lines.append(
                f"<div style=\"color: {color}; font-weight: 800;\">"
                f"{escape(label)} {escape(value)}</div>"
            )
        html_lines.append("</div>")
        return "".join(html_lines)

    def _position_cursor_label(
        self,
        plot_widget,
        label_item: pg.TextItem,
        cursor_time: float,
        preferred_y: float,
    ) -> None:
        """Place l'étiquette du curseur sans sortir du graphe.

        L'étiquette est ancrée par son coin HAUT gauche (anchor=(0, 0)) : sa position y est
        son bord haut, et elle s'étend vers le bas. L'ancien calcul retirait en plus sa
        hauteur, ce qui la faisait descendre au milieu ou en bas du graphe.
        """
        y_min, y_max = plot_widget.viewRange()[1]
        y_span = max(self.GRAPH_MIN_X_RANGE_SECONDS, y_max - y_min)
        values_per_pixel = y_span / max(1.0, float(plot_widget.getViewBox().height()))
        margin_y = self.CURSOR_LABEL_MARGIN_PIXELS * values_per_pixel
        label_height = max(1.0, float(label_item.boundingRect().height())) * values_per_pixel
        label_y = max(
            y_min + label_height + margin_y,
            min(preferred_y, y_max - margin_y),
        )
        label_item.setPos(
            self._cursor_label_x(cursor_time, plot_widget, label_item),
            label_y,
        )

    def _interpolated_curve_point(
        self,
        key: str,
        cursor_time: float,
    ) -> tuple[float, float, float] | None:
        """Calcule la valeur d'une courbe entre deux points voisins."""
        points = self._display_points_for_key(key)
        if not points:
            return None

        if len(points) == 1:
            time_value, normalized_value, raw_value = points[0]
            if abs(cursor_time - time_value) <= self.GRAPH_MIN_X_RANGE_SECONDS:
                return time_value, normalized_value, raw_value
            return None

        first_time = points[0][0]
        last_time = points[-1][0]
        if cursor_time < first_time or cursor_time > last_time:
            return None

        # Recherche dichotomique (timestamps triés).
        timestamps = [timestamp for timestamp, _normalized, _raw in points]
        right_index = bisect_left(timestamps, cursor_time)
        right_index = max(1, min(right_index, len(points) - 1))
        left_time, left_normalized, left_raw = points[right_index - 1]
        right_time, right_normalized, right_raw = points[right_index]

        if not left_time <= cursor_time <= right_time:
            return None

        if right_time == left_time:
            return left_time, left_normalized, left_raw

        ratio = (cursor_time - left_time) / (right_time - left_time)
        normalized_value = left_normalized + (right_normalized - left_normalized) * ratio
        raw_value = left_raw + (right_raw - left_raw) * ratio
        return cursor_time, normalized_value, raw_value

    def _cursor_label_x(
        self,
        cursor_time: float,
        plot_widget,
        label_item: pg.TextItem,
    ) -> float:
        """Abscisse de l'étiquette : à droite du curseur si possible, sinon à gauche."""
        x_min, x_max = plot_widget.viewRange()[0]
        visible_range = max(self.GRAPH_MIN_X_RANGE_SECONDS, x_max - x_min)
        view_width = max(1.0, float(plot_widget.getViewBox().width()))
        seconds_per_pixel = visible_range / view_width
        margin = self.CURSOR_LABEL_MARGIN_PIXELS * seconds_per_pixel
        label_offset = self.CURSOR_LABEL_OFFSET_PIXELS * seconds_per_pixel
        label_width = max(
            1.0,
            float(label_item.boundingRect().width()),
        ) * seconds_per_pixel

        right_x = cursor_time + label_offset
        if right_x + label_width <= x_max - margin:
            return max(x_min + margin, right_x)

        left_x = cursor_time - label_offset - label_width
        return max(x_min + margin, left_x)

    def _format_graph_value(self, key: str, value: float) -> str:
        """Valeur mise en forme suivie de son unité."""
        unit = MEASUREMENT_UNITS.get(key, "")
        return f"{format_measurement(key, value)} {unit}".strip()
