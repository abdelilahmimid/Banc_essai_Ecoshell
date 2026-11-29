"""Graphe d’Analyse à deux axes et curseur, au même aspect que les graphes de Supervision."""

import math
from bisect import bisect_left
from html import escape

import pyqtgraph as pg
import qtawesome as qta
from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from interface.display_format import format_decimal_fr
from interface.graphs.axes import IndustrialGridItem, ShiftedAxisItem
from interface.i18n import language
from interface.pages.analysis import tables as analysis_tables
from interface.theme import (
    CURSOR_MARKER_SIZE,
    CURSOR_TOOLTIP_BACKGROUND,
    Colors,
    FONT_FAMILY,
    Spacing,
    Typography,
    lighter_color,
)
from interface.widgets.accessibility import describe_chart


# --- Aspect « Supervision » partagé par les graphes de l'Analyse ----------------
# Fond du canevas, grille fine (traits mineurs) + grille principale alignée sur les
# graduations, axes bornés à des valeurs rondes (0 compris) au lieu d'une échelle
# automatique qui bougeait avec chaque point.
CURVE_WIDTH = 1.55          # même épaisseur que les courbes de la Supervision
GRID_MINOR_DIVISIONS = 5    # 5 traits fins entre deux graduations
NICE_FACTORS = (1.0, 2.0, 2.5, 5.0, 10.0)


def nice_scale(low: float, high: float, divisions: int = 5) -> tuple[float, float, float]:
    """Bornes rondes et pas de graduation : (minimum, maximum, pas)."""
    if not math.isfinite(low) or not math.isfinite(high):
        low, high = 0.0, 1.0
    if high <= low:
        high = low + 1.0
    raw_step = (high - low) / max(1, divisions)
    magnitude = 10.0 ** math.floor(math.log10(raw_step))
    step = next(f * magnitude for f in NICE_FACTORS if f * magnitude >= raw_step - 1e-12)
    minimum = math.floor(low / step + 1e-9) * step
    maximum = math.ceil(high / step - 1e-9) * step
    return minimum, maximum, step


def scale_ticks(minimum: float, maximum: float, step: float) -> list[list[tuple[float, str]]]:
    """Graduations principales à virgule décimale (format setTicks de pyqtgraph)."""
    decimals = max(0, -math.floor(math.log10(step) + 1e-9)) if step < 1 else 0
    if decimals == 0 and abs(step - round(step)) > 1e-9:
        decimals = 1
    count = int(round((maximum - minimum) / step))
    english = language.current_language() == language.LANGUAGE_EN
    ticks = []
    for index in range(count + 1):
        value = minimum + index * step
        text = format_decimal_fr(0.0 if abs(value) < step * 1e-6 else value, decimals)
        ticks.append((value, language.english_decimals(text) if english else text))
    return [ticks, []]


def supervision_axes(sides: tuple[str, ...] = ("left", "right", "bottom")) -> dict[str, pg.AxisItem]:
    """Axes de la Supervision : la graduation du haut reste lisible dans le cadre."""
    return {side: ShiftedAxisItem(side) for side in sides}


def apply_supervision_look(plot_widget: pg.PlotWidget, y_color: str | None = None) -> IndustrialGridItem:
    """Fond et grille fine des graphes de Supervision ; renvoie la grille à recaler."""
    plot_widget.setBackground(Colors.GRAPH_CANVAS)
    plot_widget.showGrid(x=False, y=False)
    grid = IndustrialGridItem(
        x_major_step=10.0,
        x_minor_step=2.0,
        y_major_step=10.0,
        y_minor_step=2.0,
        major_color=Colors.GRAPH_GRID_MAJOR,
        minor_color=Colors.GRAPH_GRID_MINOR,
        y_major_color=y_color,
        y_minor_color=y_color,
    )
    grid.setZValue(-100)
    plot_widget.addItem(grid, ignoreBounds=True)
    plot_item = plot_widget.getPlotItem()
    plot_item.hideButtons()
    plot_item.setMenuEnabled(False)
    plot_item.vb.setMouseEnabled(x=False, y=False)
    for side in ("left", "right", "bottom"):
        if plot_item.getAxis(side).isVisible():
            plot_item.getAxis(side).setStyle(tickLength=-7)
    return grid


class ZoomView(QObject):
    """Zoom et déplacement à la souris sur un graphe de l'Analyse.

    Molette : zoom (sur le graphe les deux axes, sur un axe cet axe seul) ;
    glisser : déplacer la vue ; double-clic ou bouton « vue d'ensemble » : retour
    à la vue calculée (tout l'essai, ou la fenêtre qui suit la dernière mesure).
    Tant que l'opérateur a choisi sa vue (user_view), le graphe ne la change plus.
    """

    # Vue changée par l'opérateur, ou rendue : le graphe doit se redessiner.
    changed = Signal()

    def __init__(self, plot_widget: pg.PlotWidget) -> None:
        super().__init__(plot_widget)
        self.user_view = False
        view_box = plot_widget.getPlotItem().vb
        view_box.setMouseEnabled(x=True, y=True)
        view_box.setMouseMode(pg.ViewBox.PanMode)
        view_box.sigRangeChangedManually.connect(self._on_manual_change)
        plot_widget.scene().sigMouseClicked.connect(self._on_click)
        # Redessin groupé pendant que la molette tourne ou que la vue glisse.
        self._redraw_timer = QTimer(self)
        self._redraw_timer.setSingleShot(True)
        self._redraw_timer.setInterval(40)
        self._redraw_timer.timeout.connect(self.changed.emit)

    def _on_manual_change(self, *_args) -> None:
        self.user_view = True
        self._redraw_timer.start()

    def _on_click(self, event) -> None:
        if event.double():
            self.reset()

    def reset(self) -> None:
        """Retour à la vue d'ensemble."""
        self.user_view = False
        self.changed.emit()

    def make_reset_button(self) -> QPushButton:
        """Bouton « vue d'ensemble » à poser dans l'en-tête du graphe."""
        button = QPushButton()
        button.setObjectName("TracerToolButton")
        button.setProperty("icon_name", "fa5s.expand-arrows-alt")
        button.setIcon(qta.icon("fa5s.expand-arrows-alt", color=Colors.DARK_TEXT))
        button.setIconSize(QSize(13, 13))
        button.setFixedSize(30, 26)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(
            "Vue d'ensemble (ou double-clic sur le graphe).\n"
            "Molette : zoomer / dézoomer ; glisser : déplacer la vue."
        )
        button.clicked.connect(self.reset)
        return button


def set_axis_scale(
    plot_widget: pg.PlotWidget,
    grid: IndustrialGridItem,
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    *,
    set_x: bool = True,
    set_y: bool = True,
) -> None:
    """Axes X et Y gauche bornés à des valeurs rondes ; grille alignée sur les graduations.

    set_x / set_y à False : la plage choisie par l'opérateur (zoom) est gardée,
    seules les graduations et la grille suivent.
    """
    plot_item = plot_widget.getPlotItem()
    if set_y:
        y_min, y_max, y_step = nice_scale(*y_range)
        plot_item.vb.setYRange(y_min, y_max, padding=0)
        plot_item.getAxis("left").setTicks(scale_ticks(y_min, y_max, y_step))
    else:
        view_min, view_max = plot_item.vb.viewRange()[1]
        _low, _high, y_step = nice_scale(view_min, view_max)
        y_min = math.ceil(view_min / y_step - 1e-9) * y_step
        y_max = math.floor(view_max / y_step + 1e-9) * y_step
        plot_item.getAxis("left").setTicks(scale_ticks(y_min, y_max, y_step))
    grid.y_major_step, grid.y_minor_step = y_step, y_step / GRID_MINOR_DIVISIONS
    if set_x:
        x_min, x_max = x_range
        plot_item.vb.setXRange(x_min, x_max, padding=0)
    else:
        x_min, x_max = plot_item.vb.viewRange()[0]
    _start, _end, x_step = nice_scale(x_min, x_max, divisions=6)
    first = math.ceil(x_min / x_step - 1e-9) * x_step
    last = math.floor(x_max / x_step + 1e-9) * x_step
    plot_item.getAxis("bottom").setTicks(scale_ticks(first, last, x_step))
    grid.set_x_steps(x_step, x_step / GRID_MINOR_DIVISIONS)
    grid.update()


class AnalysisGraphPanel(QFrame):
    # Instant de l'échantillon sous le curseur (s), ou None quand le curseur sort du graphe.
    cursor_moved = Signal(object)

    """Graphe à deux axes avec curseur et courbes masquables."""

    CURSOR_FONT_SIZE = 8

    def __init__(
        self,
        title: str,
        left_label: str,
        left_unit: str,
        left_color: str,
        right_label: str,
        right_unit: str,
        right_color: str,
        curves: tuple[dict[str, object], ...],
        right_range: tuple[float, float] | None = None,
        left_min_span: float = 1.0,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.left_label = left_label
        self.left_unit = left_unit
        self.left_color = left_color
        self.right_label = right_label
        self.right_unit = right_unit
        self.right_color = right_color
        self.curve_specs = curves
        self.left_min_span = left_min_span
        self.right_range = right_range
        self.cursor_enabled = True
        self.curve_items: dict[str, pg.PlotDataItem] = {}
        self.legend_labels: dict[str, QLabel] = {}
        self.curve_points: dict[str, list[tuple[float, float]]] = {}
        self.display_points: dict[str, list[tuple[float, float]]] = {}
        self.cursor_markers: dict[str, pg.ScatterPlotItem] = {}

        self.setObjectName("TracerGraphPanel")
        self._build_ui(title)
        self._apply_style()
        self.set_data([], 60.0)

    def set_cursor_enabled(self, enabled: bool) -> None:
        """Active ou désactive le curseur de lecture."""
        self.cursor_enabled = enabled
        if not enabled:
            self._hide_cursor()

    def set_data(
        self,
        samples: list[dict[str, float]],
        window_seconds: float,
        *,
        follow_latest: bool = True,
    ) -> None:
        """Redessine les courbes sur la fenêtre de temps et recale les deux axes Y.

        Vue choisie à la souris (zoom) : elle est gardée, seules les courbes suivent.
        """
        self._last_data = (samples, window_seconds)
        user_view = self.zoom.user_view
        if follow_latest and not user_view:
            x_min, x_max = self._x_range(samples, window_seconds)
        else:
            x_min, x_max = self.plot_widget.viewRange()[0]
        self.curve_points.clear()
        self.display_points.clear()

        left_visible_values: list[tuple[float, float]] = []
        right_visible_values: list[tuple[float, float]] = []

        for spec in self.curve_specs:
            key = str(spec["key"])
            raw_points = self._points_for_key(samples, key)
            self.curve_points[key] = raw_points
            visible_raw = self._visible_points(raw_points, x_min, x_max)

            if spec["axis"] == "right":
                right_visible_values.extend(visible_raw)
            else:
                left_visible_values.extend(visible_raw)
            self._set_curve_data(key, visible_raw)
            self.display_points[key] = visible_raw

        # Axe gauche borné à des valeurs rondes, 0 compris, au moins left_min_span
        # (comme la plage fixe de la Supervision) ; jamais coupé par une pointe.
        values = [value for _time, value in left_visible_values]
        low = min([0.0, *values])
        high = max([self.left_min_span, *values])
        set_axis_scale(
            self.plot_widget, self.grid, (x_min, x_max), (low, high),
            set_x=follow_latest and not user_view, set_y=not user_view,
        )
        if not user_view:
            right_y_range = self._range_for_values(right_visible_values, self.right_range)
            right_min, right_max, right_step = nice_scale(*right_y_range)
            self.right_view_box.setYRange(right_min, right_max, padding=0)
            self.plot_widget.getPlotItem().getAxis("right").setTicks(
                scale_ticks(right_min, right_max, right_step)
            )
        self._sync_views()

    def reset_view(self) -> None:
        """Nouvelles données (archive, retour au direct) : vue d'ensemble sans redessin."""
        self.zoom.user_view = False

    def _redraw_for_zoom(self) -> None:
        """Vue changée à la souris, ou rendue : courbes recalculées pour la nouvelle vue."""
        samples, window_seconds = self._last_data
        self.set_data(samples, window_seconds, follow_latest=True)

        if self.cursor_enabled and self.cursor_line.isVisible():
            self._update_cursor(self.cursor_line.value())

    def refresh_theme(self) -> None:
        """Actualise couleurs et axes sans remplacer les courbes."""
        self._apply_style()
        self.zoom_button.setIcon(qta.icon("fa5s.expand-arrows-alt", color=Colors.DARK_TEXT))
        self.plot_widget.setBackground(Colors.GRAPH_CANVAS)
        self.grid.refresh_colors()
        self.plot_widget.setLabel("bottom", "Temps (s)", color=Colors.DARK_TEXT)
        for spec in self.curve_specs:
            key = str(spec["key"])
            color = analysis_tables.SIGNAL_COLORS[key]
            spec["color"] = color
            if spec["axis"] == "left":
                self.left_color = color
            else:
                self.right_color = color
            self.curve_items[key].setPen(pg.mkPen(color, width=CURVE_WIDTH * float(spec["width"]) / 2.0))
            self.cursor_markers[key].setBrush(pg.mkBrush(color))
            self.cursor_markers[key].setPen(pg.mkPen(lighter_color(color), width=1.5))
            self.legend_labels[key].setStyleSheet(f"color: {color};")
        self.cursor_line.setPen(pg.mkPen(analysis_tables.CURSOR_COLOR, width=1.0))
        self.cursor_label.setColor(Colors.DARK_TEXT)
        self.cursor_label.border = pg.mkPen(analysis_tables.CURSOR_COLOR, width=1)
        self.cursor_label.update()
        self._style_axes()

    def _build_ui(self, title: str) -> None:
        """Construit le titre, la légende, le graphe à deux axes Y et le curseur."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 10)
        layout.setSpacing(7)

        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        title_label = QLabel(title)
        title_label.setObjectName("GraphTitle")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        for spec in self.curve_specs:
            legend = self._legend_label(str(spec["label"]), str(spec["color"]))
            self.legend_labels[str(spec["key"])] = legend
            title_row.addWidget(legend)
        layout.addLayout(title_row)
        self._title_row = title_row

        self.plot_widget = pg.PlotWidget(axisItems=supervision_axes())
        self.plot_widget.viewport().setStyleSheet(
            f"background-color: {Colors.GRAPH_CANVAS}; border: none;"
        )
        self.plot_widget.setMinimumHeight(110)
        self.plot_widget.setLabel("bottom", "Temps (s)", color=Colors.DARK_TEXT)
        self.plot_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.grid = apply_supervision_look(self.plot_widget)
        # Zoom molette, déplacement, double-clic = vue d'ensemble.
        self._last_data: tuple[list, float] = ([], 60.0)
        self.zoom = ZoomView(self.plot_widget)
        self.zoom.changed.connect(self._redraw_for_zoom)
        self.zoom_button = self.zoom.make_reset_button()
        self._title_row.addWidget(self.zoom_button)

        plot_item = self.plot_widget.getPlotItem()
        plot_item.showAxis("right")

        # Vue de l'axe droit (%) posée sur la vue principale. Pas de setXLink : ce lien
        # marche dans les deux sens et, tant que cette vue n'a pas la taille de la vue
        # principale, il étirait l'axe des temps (graduations « 0 102030… » tassées,
        # grille trop serrée). Le temps est recopié à la main dans _sync_views.
        self.right_view_box = pg.ViewBox(enableMenu=False)
        self.right_view_box.setMouseEnabled(x=False, y=False)
        self.right_view_box.disableAutoRange()
        plot_item.scene().addItem(self.right_view_box)
        plot_item.getAxis("right").linkToView(self.right_view_box)
        plot_item.vb.sigResized.connect(self._sync_views)
        plot_item.vb.sigXRangeChanged.connect(self._sync_views)

        for spec in self.curve_specs:
            curve = pg.PlotDataItem(
                [],
                [],
                pen=pg.mkPen(str(spec["color"]), width=CURVE_WIDTH * float(spec["width"]) / 2.0),
            )
            curve.setZValue(8)
            key = str(spec["key"])
            if spec["axis"] == "right":
                self.right_view_box.addItem(curve)
            else:
                self.plot_widget.addItem(curve)
            self.curve_items[key] = curve

            marker = pg.ScatterPlotItem(
                [],
                [],
                size=CURSOR_MARKER_SIZE,
                brush=pg.mkBrush(str(spec["color"])),
                pen=pg.mkPen(lighter_color(str(spec["color"])), width=1.5),
            )
            marker.setZValue(23)
            marker.hide()
            if spec["axis"] == "right":
                self.right_view_box.addItem(marker)
            else:
                self.plot_widget.addItem(marker)
            self.cursor_markers[key] = marker

        self.cursor_line = pg.InfiniteLine(
            angle=90,
            movable=False,
            pen=pg.mkPen(analysis_tables.CURSOR_COLOR, width=1.0),
        )
        self.cursor_label = pg.TextItem(
            "",
            color=Colors.DARK_TEXT,
            anchor=(0, 0),
            border=pg.mkPen(analysis_tables.CURSOR_COLOR, width=1),
            fill=pg.mkBrush(CURSOR_TOOLTIP_BACKGROUND),
        )
        self.cursor_label.setFont(QFont("Consolas", self.CURSOR_FONT_SIZE))
        self.cursor_line.setZValue(20)
        self.cursor_label.setZValue(21)
        self.cursor_line.hide()
        self.cursor_label.hide()
        self.plot_widget.addItem(self.cursor_line)
        self.plot_widget.addItem(self.cursor_label)

        self.mouse_proxy = pg.SignalProxy(
            self.plot_widget.scene().sigMouseMoved,
            rateLimit=30,
            slot=self._handle_mouse_moved,
        )

        layout.addWidget(self.plot_widget, 1)
        describe_chart(
            self.plot_widget,
            "Graphique d’analyse temporelle",
            "Abscisse : temps en secondes. Axes verticaux : grandeur principale à gauche et grandeur secondaire à droite. Les couleurs correspondent aux signaux indiqués au-dessus du graphique.",
        )
        self._style_axes()

    def _legend_label(self, text: str, color: str) -> QLabel:
        """Légende « ━ libellé » à la couleur de la courbe."""
        label = QLabel(f"━  {text}")
        label.setObjectName("GraphLegend")
        label.setStyleSheet(f"color: {color};")
        return label

    def _style_axes(self) -> None:
        """Style des axes : temps en bas, une grandeur à gauche, une à droite."""
        plot_item = self.plot_widget.getPlotItem()
        bottom_axis = plot_item.getAxis("bottom")
        bottom_axis.setPen(pg.mkPen(Colors.DARK_BORDER, width=1))
        bottom_axis.setTextPen(pg.mkPen(Colors.DARK_SUBTITLE))
        bottom_axis.setStyle(tickFont=QFont(FONT_FAMILY, Typography.AXIS_TICK_PT), tickTextOffset=4)

        left_axis = plot_item.getAxis("left")
        left_axis.setPen(pg.mkPen(self.left_color, width=1.2))
        left_axis.setTextPen(pg.mkPen(self.left_color))
        left_axis.setLabel(f"{self.left_label} ({self.left_unit})", color=self.left_color)
        left_axis.setStyle(tickFont=QFont(FONT_FAMILY, Typography.AXIS_TICK_PT), tickTextOffset=3)
        left_axis.label.setFont(QFont(FONT_FAMILY, Typography.AXIS_TICK_PT, QFont.Bold))

        right_axis = plot_item.getAxis("right")
        right_axis.setPen(pg.mkPen(self.right_color, width=1.2))
        right_axis.setTextPen(pg.mkPen(self.right_color))
        right_axis.setLabel(
            f"{self.right_label} ({self.right_unit})",
            color=self.right_color,
        )
        right_axis.setStyle(tickFont=QFont(FONT_FAMILY, Typography.AXIS_TICK_PT), tickTextOffset=3)
        right_axis.label.setFont(QFont(FONT_FAMILY, Typography.AXIS_TICK_PT, QFont.Bold))

    def _sync_views(self, *_args) -> None:
        """Pose la vue de l'axe droit exactement sur la vue principale, même plage de temps."""
        main_view = self.plot_widget.getPlotItem().vb
        self.right_view_box.setGeometry(main_view.sceneBoundingRect())
        x_min, x_max = main_view.viewRange()[0]
        self.right_view_box.setXRange(x_min, x_max, padding=0)

    def _set_curve_data(
        self,
        key: str,
        points: list[tuple[float, float]],
    ) -> None:
        """Transmet les points à une courbe."""
        curve = self.curve_items[key]
        curve.setData([point[0] for point in points], [point[1] for point in points])

    def _handle_mouse_moved(self, event) -> None:
        """Suit la souris avec le curseur ; le masque hors du graphe."""
        if not self.cursor_enabled:
            return

        position = event[0]
        plot_item = self.plot_widget.getPlotItem()
        if not plot_item.vb.sceneBoundingRect().contains(position):
            self._hide_cursor()
            return

        cursor_time = plot_item.vb.mapSceneToView(position).x()
        self._update_cursor(cursor_time)

    def _update_cursor(self, cursor_time: float) -> None:
        """Place le curseur sur l'échantillon le plus proche et affiche les valeurs."""
        x_min, x_max = self.plot_widget.viewRange()[0]
        if cursor_time < x_min or cursor_time > x_max:
            self._hide_cursor()
            return

        sample_time = self._nearest_sample_time(cursor_time, x_min, x_max)
        if sample_time is None:
            self._hide_cursor()
            return

        rows = []
        for spec in self.curve_specs:
            key = str(spec["key"])
            value = self._interpolate(self.curve_points.get(key, []), sample_time)
            display_value = self._interpolate(
                self.display_points.get(key, []),
                sample_time,
            )
            if value is None:
                continue
            rows.append(
                {
                    "key": key,
                    "label": str(spec["label"]),
                    "value": analysis_tables.format_tracer_value(key, value),
                    "unit": str(spec["unit"]),
                    "color": str(spec["color"]),
                    "display_value": display_value,
                }
            )

        if not rows:
            self._hide_cursor()
            return

        self.cursor_line.setPos(sample_time)
        self.cursor_label.setHtml(self._cursor_tooltip_html(sample_time, rows[:4]))
        self._position_cursor_label(sample_time, rows)
        self._update_cursor_markers(sample_time, rows)
        self.cursor_line.show()
        self.cursor_label.show()
        self.cursor_moved.emit(sample_time)

    def _hide_cursor(self) -> None:
        """Masque le curseur, son étiquette et ses repères."""
        if self.cursor_line.isVisible():
            self.cursor_moved.emit(None)
        self.cursor_line.hide()
        self.cursor_label.hide()
        for marker in self.cursor_markers.values():
            marker.hide()

    def _nearest_sample_time(
        self,
        cursor_time: float,
        x_min: float,
        x_max: float,
    ) -> float | None:
        """Instant d'échantillon visible le plus proche du curseur."""
        best_time: float | None = None
        best_distance = float("inf")
        for points in self.display_points.values():
            if not points:
                continue

            timestamps = [point[0] for point in points if x_min <= point[0] <= x_max]
            if not timestamps:
                continue

            index = bisect_left(timestamps, cursor_time)
            candidate_indices = (
                index - 1,
                index,
            )
            for candidate_index in candidate_indices:
                if not 0 <= candidate_index < len(timestamps):
                    continue
                candidate_time = timestamps[candidate_index]
                distance = abs(candidate_time - cursor_time)
                if distance < best_distance:
                    best_time = candidate_time
                    best_distance = distance
        return best_time

    def _cursor_tooltip_html(
        self,
        cursor_time: float,
        rows: list[dict[str, object]],
    ) -> str:
        """Contenu HTML de l'étiquette du curseur (temps puis valeurs)."""
        time_text = f"{cursor_time:.1f} s".replace(".", ",")
        html_lines = [
            (
                "<div style=\"font-family: Consolas, 'Cascadia Mono', monospace; "
                f"font-size: 10px; line-height: 1.35; color: {Colors.CURSOR_TEXT}; "
                "padding: 8px 10px; white-space: pre;\">"
            ),
            f"<div style=\"font-weight: 800;\">{escape(time_text)}</div>",
        ]
        for row in rows:
            label = f"{str(row['label']):<8}"
            value = f"{str(row['value']):>7}"
            unit = str(row["unit"])
            color = str(row["color"])
            html_lines.append(
                f"<div style=\"color: {color}; font-weight: 800;\">"
                f"{escape(label)} {escape(value)} {escape(unit)}</div>"
            )
        html_lines.append("</div>")
        return "".join(html_lines)

    def _position_cursor_label(
        self,
        cursor_time: float,
        rows: list[dict[str, object]],
    ) -> None:
        """Place l'étiquette près du curseur sans sortir du graphe."""
        x_min, x_max = self.plot_widget.viewRange()[0]
        y_min, y_max = self.plot_widget.viewRange()[1]
        x_span = max(0.001, x_max - x_min)
        y_span = max(0.001, y_max - y_min)
        view_box = self.plot_widget.getViewBox()
        seconds_per_pixel = x_span / max(1.0, float(view_box.width()))
        values_per_pixel = y_span / max(1.0, float(view_box.height()))
        margin_x = 8 * seconds_per_pixel
        offset_x = 10 * seconds_per_pixel
        label_width = self.cursor_label.boundingRect().width() * seconds_per_pixel

        label_x = cursor_time + offset_x
        if label_x + label_width > x_max - margin_x:
            label_x = cursor_time - offset_x - label_width
        label_x = max(x_min + margin_x, min(label_x, x_max - margin_x))

        primary_value = rows[0].get("display_value")
        if isinstance(primary_value, int | float):
            label_y = float(primary_value) + y_span * 0.10
        else:
            label_y = y_max - y_span * 0.12
        label_height = self.cursor_label.boundingRect().height() * values_per_pixel
        margin_y = 8 * values_per_pixel
        if label_y + label_height > y_max - margin_y:
            label_y = y_max - label_height - margin_y
        if label_y < y_min + margin_y:
            label_y = y_min + margin_y

        self.cursor_label.setPos(label_x, label_y)

    def _update_cursor_markers(
        self,
        cursor_time: float,
        rows: list[dict[str, object]],
    ) -> None:
        """Pose un repère sur chaque courbe visible à l'instant du curseur."""
        active_keys = {str(row["key"]) for row in rows}
        for key, marker in self.cursor_markers.items():
            if key not in active_keys:
                marker.hide()
                continue

            row = next(row for row in rows if row["key"] == key)
            display_value = row.get("display_value")
            if not isinstance(display_value, int | float):
                marker.hide()
                continue

            marker.setData([cursor_time], [float(display_value)])
            marker.show()

    def _points_for_key(
        self,
        samples: list[dict[str, float]],
        key: str,
    ) -> list[tuple[float, float]]:
        """Extrait les points (temps, valeur) d'une grandeur."""
        points: list[tuple[float, float]] = []
        for sample in samples:
            timestamp = sample.get("time")
            value = sample.get(key)
            if timestamp is None or value is None:
                continue
            points.append((timestamp, value))
        return points

    def _x_range(
        self,
        samples: list[dict[str, float]],
        window_seconds: float,
    ) -> tuple[float, float]:
        """Bornes de temps affichées : fenêtre glissante, ou tout l'essai si 0."""
        if not samples:
            return 0.0, max(1.0, window_seconds)

        latest = max(float(sample.get("time", 0.0)) for sample in samples)
        if window_seconds <= 0:
            return 0.0, max(1.0, latest)

        x_max = max(window_seconds, latest)
        x_min = max(0.0, x_max - window_seconds)
        return x_min, x_max

    def _visible_points(
        self,
        points: list[tuple[float, float]],
        x_min: float,
        x_max: float,
    ) -> list[tuple[float, float]]:
        """Garde les points compris dans la fenêtre de temps."""
        return [point for point in points if x_min <= point[0] <= x_max]

    def _range_for_values(
        self,
        points: list[tuple[float, float]],
        fixed_range: tuple[float, float] | None,
    ) -> tuple[float, float]:
        """Plage Y : fixe si fournie, sinon calculée avec une marge."""
        if fixed_range is not None:
            return fixed_range
        if not points:
            return 0.0, 100.0

        values = [point[1] for point in points]
        y_min = min(0.0, min(values))
        y_max = max(values)
        if y_max <= y_min:
            y_max = y_min + 1.0
        padding = (y_max - y_min) * 0.12
        return y_min - padding * 0.3, y_max + padding

    def _interpolate(
        self,
        points: list[tuple[float, float]],
        cursor_time: float,
    ) -> float | None:
        """Valeur interpolée linéairement à l'instant donné."""
        if not points:
            return None

        times = [point[0] for point in points]
        index = bisect_left(times, cursor_time)
        if index <= 0:
            return points[0][1]
        if index >= len(points):
            return points[-1][1]

        t0, y0 = points[index - 1]
        t1, y1 = points[index]
        if t1 == t0:
            return y1
        return y0 + (y1 - y0) * ((cursor_time - t0) / (t1 - t0))

    def set_embedded(self, embedded: bool) -> None:
        """Graphe posé dans un cadre à onglets : sans fond ni bordure propres."""
        self.setProperty("embedded", embedded)
        self.style().unpolish(self)
        self.style().polish(self)

    def _apply_style(self) -> None:
        """Applique la feuille de style du graphe."""
        self.setStyleSheet(
            f"""
            #TracerGraphPanel {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_PANEL}
                );
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #TracerGraphPanel[embedded="true"] {{
                background: transparent;
                border: none;
            }}

            #GraphTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TITLE_SIZE}px;
                font-weight: {Typography.TITLE_WEIGHT};
                border: none;
                background: transparent;
            }}

            #GraphLegend {{
                font-size: 10px;
                font-weight: 700;
                border: none;
                background: transparent;
            }}
            """
        )
