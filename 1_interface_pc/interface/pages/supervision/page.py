"""Page « Supervision » : cartes de mesure, graphes temps réel, commande, Messages et Journal."""

import re
from time import monotonic

import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from communication.protocol import (
    FAN_KEYS,
    FAN_MESSAGE_KEYS,
    HARDWARE_LIMITS,
    MEASUREMENT_LIMITS,
    measurement_title,
)
from configuration.display_ranges import DEFAULT_MEASUREMENT_LIMITS
from interface.display_format import (
    AutoAxis,
    format_measurement,
    format_number,
)
from interface.pages.supervision.cursor import GraphCursor
from interface.pages.supervision.graphs import SupervisionGraphs
from interface.pages.supervision.panels import SupervisionPanels
from interface.theme import (
    CHECK_ICON_PATH,
    CURSOR_COLOR,
    CURSOR_MARKER_SIZE,
    CURSOR_TOOLTIP_BACKGROUND,
    DROP_DOWN_ARROW_DARK_PATH,
    SERIES_COLOR_BY_KEY,
    Colors,
    SeriesColors,
    Spacing,
    Typography,
    button_role_styles,
    lighter_color,
    graph_tabs_style,
    spin_buttons_style,
)
from interface.widgets.components import SensorCard
from interface.widgets.accessibility import describe_chart

pg.setConfigOptions(antialias=True)


class SupervisionPage(SupervisionPanels, SupervisionGraphs, GraphCursor, QWidget):
    """Page « Supervision » : affichage temps réel du banc d'essai."""

    apply_requested = Signal(float, float)
    graph_window_changed = Signal(float)
    clear_requested = Signal()
    messages_clear_requested = Signal()
    journal_clear_requested = Signal()

    SENSOR_CONFIG = (
        (
            "TOR", measurement_title("TOR"), "fa5s.sync-alt",
            *MEASUREMENT_LIMITS["TOR"], 3, SERIES_COLOR_BY_KEY["TOR"],
        ),
        (
            "SPD", measurement_title("SPD"), "fa5s.tachometer-alt",
            *MEASUREMENT_LIMITS["SPD"], 1, SERIES_COLOR_BY_KEY["SPD"],
        ),
        (
            "BAT_VOLT", measurement_title("BAT_VOLT"), "fa5s.car-battery",
            *MEASUREMENT_LIMITS["BAT_VOLT"], 1, SERIES_COLOR_BY_KEY["BAT_VOLT"],
        ),
        (
            "BAT_CURR", measurement_title("BAT_CURR"), "fa5s.battery-half",
            *MEASUREMENT_LIMITS["BAT_CURR"], 1, SERIES_COLOR_BY_KEY["BAT_CURR"],
        ),
        (
            "TEMP", measurement_title("TEMP"), "fa5s.thermometer-half",
            *MEASUREMENT_LIMITS["TEMP"], 1, SERIES_COLOR_BY_KEY["TEMP"],
        ),
        (
            "MOT_VOLT", measurement_title("MOT_VOLT"), "fa5s.microchip",
            *MEASUREMENT_LIMITS["MOT_VOLT"], 1, SERIES_COLOR_BY_KEY["MOT_VOLT"],
        ),
        (
            "MOT_CURR", measurement_title("MOT_CURR"), "fa5s.bolt",
            *MEASUREMENT_LIMITS["MOT_CURR"], 1, SERIES_COLOR_BY_KEY["MOT_CURR"],
        ),
        (
            "ELEC_PWR", measurement_title("ELEC_PWR"), "fa5s.plug",
            *MEASUREMENT_LIMITS["ELEC_PWR"], 1, SERIES_COLOR_BY_KEY["ELEC_PWR"],
        ),
        (
            "MECH_PWR", measurement_title("MECH_PWR"), "fa5s.cog",
            *MEASUREMENT_LIMITS["MECH_PWR"], 1, SERIES_COLOR_BY_KEY["MECH_PWR"],
        ),
        (
            "EFF", measurement_title("EFF"), "fa5s.chart-pie",
            *MEASUREMENT_LIMITS["EFF"], 1, SERIES_COLOR_BY_KEY["EFF"],
        ),
    )
    # Courbes du Bilan mécanique (P méca est dans le Bilan de puissance).
    TREND_GRAPH_KEYS = ("TOR", "SPD", "TEMP")
    SECONDARY_GRAPH_KEY = "ELEC_PWR"
    # Grandeurs électriques, tracées en courbes dans deux bandes (tensions, courants).
    VOLTAGE_BAND_KEYS = ("BAT_VOLT", "MOT_VOLT")
    CURRENT_BAND_KEYS = ("BAT_CURR", "MOT_CURR")
    # Couleurs des axes partagés (teinte de famille) ; courbes : voir SENSOR_CONFIG.
    VOLTAGE_AXIS_COLOR = SeriesColors.VOLTAGE_AXIS
    POWER_AXIS_COLOR = SeriesColors.POWER_AXIS
    # Hauteurs mini des graphes : la page tient sans défiler dès 1366 × 768.
    BAND_PLOT_MIN_HEIGHT = 120
    # Échelle du bilan de puissance : 1000 W (capacité du frein), 300 W pour le proto 200 W.
    POWER_AXIS_MAX_W = 1000.0
    DEFAULT_POWER_AXIS_MAX_W = 1000.0
    # Échelle automatique du Bilan de puissance : au moins 0-20 W, au plus 0-POWER_AXIS_MAX_W.
    # Avec une échelle fixe 0-1000 W, les quelques watts de la maquette (et la zone rouge
    # des pertes entre P méca et P élec) étaient invisibles.
    POWER_AXIS_MIN_SPAN_W = 20.0
    # Étendue minimale de l'axe auto du couple : le bruit ne remplit jamais le cadre.
    TORQUE_AXIS_MIN_SPAN_NM = 0.05
    # Sous une minute, l'axe du temps reste en secondes (au-delà : min:s).
    SECONDS_PER_MINUTE = 60.0
    LOSSES_COLOR = SeriesColors.LOSSES
    MECHANICAL_AREA_BRUSH = SeriesColors.MECHANICAL_AREA
    LOSSES_AREA_BRUSH = SeriesColors.LOSSES_AREA
    # Fenetre glissante affichee par defaut, en secondes d'acquisition reelle.
    GRAPH_WINDOW_SECONDS = 60.0
    GRAPH_WINDOW_OPTIONS = (
        ("30 s", 30.0),
        ("60 s", 60.0),
        ("90 s", 90.0),
        ("2 min", 120.0),
        ("3 min", 180.0),
        ("5 min", 300.0),
    )
    # Repères d'événements (pente appliquée, ventilation ON) : tirets clairs.
    EVENT_MARKER_COLOR = Colors.GRAPH_EVENT_MARKER
    # Zoom minimal autorisé sur l'axe du temps.
    GRAPH_MIN_X_RANGE_SECONDS = 0.05
    CURSOR_TIME_STEP_SECONDS = 0.1
    GRAPH_REFRESH_INTERVAL_SECONDS = 0.05
    # Historique des courbes gardé en secondes, pas en nombre de points : la plus grande
    # fenêtre proposée (5 min) plus une marge. Avant : 4000 points, soit 200 s seulement
    # à 20 trames/s, et la fenêtre de 5 min restait vide à gauche.
    GRAPH_HISTORY_MARGIN_SECONDS = 30.0
    GRAPH_HISTORY_SECONDS = max(seconds for _label, seconds in GRAPH_WINDOW_OPTIONS) + GRAPH_HISTORY_MARGIN_SECONDS
    # Filet de sécurité si la Mega publiait beaucoup plus vite que prévu (60 trames/s × 330 s).
    GRAPH_MAX_HISTORY_POINTS = 20000
    # Petite marge à droite du dernier point, en secondes.
    GRAPH_RIGHT_PADDING_SECONDS = 0.2
    # Cartes compactes : la hauteur gagnée va au graphe « Bilan mécanique ».
    SENSOR_CARD_HEIGHT = 70
    GRAPH_MIN_HEIGHT = 120
    # Hauteur commune des trois panneaux du bas (Messages sur deux colonnes).
    BOTTOM_PANEL_HEIGHT = 154
    # Messages : nombre de colonnes et durée de la mise en évidence d'un changement.
    MESSAGE_COLUMNS = 2
    MESSAGE_ROW_HEIGHT = 21
    MESSAGE_HIGHLIGHT_MS = 4000
    # Rythme du point qui clignote dans Messages : le même que les pastilles du bandeau.
    MESSAGE_DOT_BLINK_MS = 600
    CURSOR_LABEL_FONT_SIZE = 7
    CURSOR_LABEL_MARGIN_PIXELS = 6.0
    CURSOR_LABEL_OFFSET_PIXELS = 8.0
    # Le Journal garde au plus 500 entrées.
    SYSTEM_LOG_MAX_ROWS = 500
    # Icône et couleur par niveau d'événement (niveau fourni par la fenêtre principale).
    JOURNAL_LEVEL_STYLES = {
        "information": ("fa5s.info-circle", Colors.DARK_BLUE),
        "succes": ("fa5s.check-circle", Colors.STATE_NORMAL),
        "avertissement": ("fa5s.exclamation-triangle", Colors.STATE_WARNING),
        "defaut": ("fa5s.exclamation-circle", Colors.STATE_CRITICAL),
    }
    # Marge (px) pour considérer que l'opérateur suit encore le bas du Journal.
    JOURNAL_AUTOSCROLL_TOLERANCE_PIXELS = 4
    # Lignes fixes de la zone Messages, dans cet ordre (seul leur texte change).
    MESSAGE_ROW_KEYS = (
        "link",
        "torque_link",
        "proto_link",
        "emergency",
        *(FAN_MESSAGE_KEYS[key] for key in FAN_KEYS),
        "temperature",
        "brake_pwm",
        "brake_torque",
        "regulation",
    )
    GRAPH_CANVAS_BACKGROUND = Colors.GRAPH_CANVAS
    GRAPH_GRID_MAJOR_COLOR = Colors.GRAPH_GRID_MAJOR
    GRAPH_GRID_MINOR_COLOR = Colors.GRAPH_GRID_MINOR
    GRAPH_TIME_MAJOR_STEP_SECONDS = 5.0
    GRAPH_TIME_MINOR_STEP_SECONDS = 1.0
    GRAPH_GRID_MINOR_DIVISIONS = 5
    # La grille verticale du bilan mecanique suit l'axe temperature (0-120).
    PERFORMANCE_GRID_MAJOR_Y_STEP = 20.0
    PERFORMANCE_GRID_MINOR_Y_STEP = 5.0
    # Pas de grille alignés sur les graduations (tension 0-50 V, puissance).
    ELECTRICAL_GRID_MAJOR_Y_STEP = 10.0
    ELECTRICAL_GRID_MINOR_Y_STEP = 2.0
    POWER_GRID_MAJOR_Y_STEP = 250.0
    POWER_GRID_MINOR_Y_STEP = 50.0
    GRAPH_CURVE_WIDTH = 1.55
    AXIS_TICK_FONT_SIZE = 7
    AXIS_LABEL_FONT_SIZE = 8
    AXIS_LABEL_COMPACT_INSET = 4
    MECHANICAL_AXIS_COLUMN_GAP = 4
    ENERGY_AXIS_LABEL_COMPACT_INSET = 4
    BAT_CURRENT_AXIS_LABEL_INSET = 14
    ENERGY_AXIS_COLUMN_GAP = 4
    TIME_AXIS_MAX_TICKS = 12
    GRAPH_PANEL_HORIZONTAL_MARGIN = 4
    SIGNALS_PANEL_WIDTH = 150
    # Onglets de la zone des graphes : (libellé, infobulle) et groupes de cases affichés.
    GRAPH_TABS = (
        ("Bilan mécanique", "Couple, vitesse et température du frein mécanique"),
        (
            "Électrique et puissance",
            "Tensions et courants de la batterie et du moteur, bilan de puissance",
        ),
    )
    GRAPH_TAB_GROUPS = (
        ("Bilan mécanique",),
        ("Tensions et courants", "Bilan de puissance"),
    )
    # Groupes de cases à cocher, un par graphe de la page.
    VISIBLE_SIGNAL_GROUPS = (
        (
            "Bilan mécanique",
            (
                ("TOR", measurement_title("TOR")),
                ("SPD", measurement_title("SPD")),
                ("TEMP", measurement_title("TEMP")),
            ),
        ),
        (
            "Tensions et courants",
            (
                ("BAT_VOLT", measurement_title("BAT_VOLT")),
                ("BAT_CURR", measurement_title("BAT_CURR")),
                ("MOT_VOLT", measurement_title("MOT_VOLT")),
                ("MOT_CURR", measurement_title("MOT_CURR")),
            ),
        ),
        (
            "Bilan de puissance",
            (
                ("ELEC_PWR", measurement_title("ELEC_PWR")),
                ("EFF", measurement_title("EFF")),
            ),
        ),
    )

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("SupervisionPage")
        self.sensor_decimals = {
            key: decimals for key, _title, _icon, _min, _max, decimals, _color in self.SENSOR_CONFIG
        }
        self.sensor_colors = {
            key: color for key, _title, _icon, _min, _max, _decimals, color in self.SENSOR_CONFIG
        }
        self.sensor_cards: dict[str, SensorCard] = {}
        self.sensor_limits: dict[str, tuple[float, float]] = {}
        self.curves = {}
        self.cursor_marker_items = {}
        # Repères posés pendant l'essai : (graphe, ligne, étiquette).
        self.event_markers: list[tuple[pg.PlotWidget, pg.InfiniteLine, pg.TextItem]] = []
        self.history = {}
        self.graph_sample_index = 0
        self.visible_graphs: dict[str, bool] = {}
        # Limites moteur reçues des Paramètres (lignes cachées tant qu'elles sont inconnues).
        self._motor_limit_set = False
        self.log_items = []
        # Message répété : compteur « ×N » au lieu d'une nouvelle ligne.
        self._last_log_message: str | None = None
        self._last_log_repeat_count = 1
        self._last_log_message_label: QLabel | None = None
        # Le Journal suit le bas tant que l'opérateur ne remonte pas.
        self._journal_autoscroll = True
        self._journal_pending_new_entries = 0
        self.status_badges: dict[str, QLabel] = {}
        self.status_dots: dict[str, QLabel] = {}
        self.status_colors: dict[str, str] = {}
        self.status_active: dict[str, bool] = {}
        self.status_times: dict[str, QLabel] = {}
        # Ligne de Messages (cadre) et minuterie de mise en évidence, par clé.
        self.status_rows: dict[str, QFrame] = {}
        self.status_highlight_timers: dict[str, QTimer] = {}
        # État d'une ligne sans ses chiffres : il ne change que sur une vraie transition.
        self.status_signatures: dict[str, tuple] = {}
        # Points de Messages qui clignotent (clé → couleur) : quelques secondes après un
        # changement d'état, et tant que le frein mécanique est serré ou un ventilateur en marche.
        self._blinking_dots: dict[str, str] = {}
        self._persistent_blink_keys: set[str] = set()
        self._dot_blink_visible = True
        self._dot_blink_timer = QTimer(self)
        self._dot_blink_timer.setInterval(self.MESSAGE_DOT_BLINK_MS)
        self._dot_blink_timer.timeout.connect(self._toggle_message_dots)
        self._last_graph_refresh_time = 0.0
        self._force_next_graph_refresh = True
        # Cadence des chiffres des cartes (Paramètres) ; 0 = à chaque trame.
        self.card_refresh_interval_seconds = 0.0
        self._last_card_refresh_time = 0.0
        self._pending_card_values: dict[str, float] = {}
        self._syncing_time_range = False
        self.graph_window_seconds = float(self.GRAPH_WINDOW_SECONDS)
        self._graph_x_max_limit = self.graph_window_seconds
        self.torque_axis = AutoAxis(
            self.TORQUE_AXIS_MIN_SPAN_NM,
            MEASUREMENT_LIMITS["TOR"],
            include_zero=True,
        )
        # Axe du Bilan de puissance : la plus grande des deux plages de puissance.
        self.POWER_AXIS_MAX_W = float(
            max(MEASUREMENT_LIMITS["ELEC_PWR"][1], MEASUREMENT_LIMITS["MECH_PWR"][1])
        )
        self.power_axis_scale = AutoAxis(
            self.POWER_AXIS_MIN_SPAN_W,
            (0.0, self.POWER_AXIS_MAX_W),
            include_zero=True,
        )
        self._build_ui()
        self._apply_style()

    def update_measurements(
        self,
        values: dict[str, float],
        elapsed_seconds: float,
    ) -> None:
        """Met à jour cartes et historiques ; elapsed_seconds = temps réel d'acquisition."""
        self.graph_sample_index += 1
        sample_time = float(elapsed_seconds)

        for key, value in values.items():
            if key in self.sensor_cards:
                self._pending_card_values[key] = value

            if key in self.history:
                normalized_value = self._normalize_value(key, value)
                self.history[key].append(
                    (sample_time, normalized_value, value)
                )
                self._trim_graph_history(key)

        now = monotonic()
        if now - self._last_card_refresh_time >= self.card_refresh_interval_seconds:
            self.flush_card_values(now)

        if (
            self._force_next_graph_refresh
            or self.graph_sample_index == 1
            or now - self._last_graph_refresh_time >= self.GRAPH_REFRESH_INTERVAL_SECONDS
        ):
            self._force_next_graph_refresh = False
            self._last_graph_refresh_time = now
            self._refresh_graph()

    def show_live_values(self, values: dict[str, float]) -> None:
        """Hors essai ou essai suspendu : cartes en direct, sans graphe ni enregistrement."""
        for key, value in values.items():
            if key in self.sensor_cards:
                self._pending_card_values[key] = value
        now = monotonic()
        if now - self._last_card_refresh_time >= self.card_refresh_interval_seconds:
            self.flush_card_values(now)

    def flush_card_values(self, now: float | None = None) -> None:
        """Affiche sur les cartes la dernière valeur reçue de chaque mesure."""
        for key, value in self._pending_card_values.items():
            self.sensor_cards[key].set_value(value)
        self._pending_card_values.clear()
        self._last_card_refresh_time = monotonic() if now is None else now

    def set_card_refresh_interval(self, seconds: float) -> None:
        """Cadence des chiffres des cartes ; graphes et CSV gardent toutes les trames."""
        self.card_refresh_interval_seconds = max(0.0, float(seconds))

    def set_speed_converter(self, rpm_to_kmh) -> None:
        """Affiche la vitesse linéaire du rouleau à côté des tr/min de la carte Vitesse."""
        card = self.sensor_cards.get("SPD")
        if card is None:
            return

        card.secondary_formatter = (
            None
            if rpm_to_kmh is None
            else lambda rpm: f"{format_number(rpm_to_kmh(rpm), 1)} km/h"
        )

    def set_visible_graphs(self, visible_graphs: dict[str, bool]) -> None:
        """Met à jour les courbes visibles sans supprimer leur historique."""
        self.visible_graphs.update(visible_graphs)
        for key, checkbox in self.signal_checkboxes.items():
            previous_state = checkbox.blockSignals(True)
            checkbox.setChecked(self.visible_graphs.get(key, True))
            checkbox.blockSignals(previous_state)
        self.update_plots()

    def reset_signal_visibility(self) -> None:
        """Rend tous les signaux disponibles visibles pour un nouvel essai."""
        all_signals_visible = {
            key: True
            for _group_title, signals in self.VISIBLE_SIGNAL_GROUPS
            for key, _label in signals
        }
        self.set_visible_graphs(all_signals_visible)

    def _set_signal_visibility(self, key: str, visible: bool) -> None:
        """Affiche ou masque une courbe (case de « Signaux visibles »)."""
        self.visible_graphs[key] = visible
        self.update_plots()


    def reset_measure_cards(self) -> None:
        """Remet toutes les cartes à leur affichage vide."""
        self._pending_card_values.clear()
        self._last_card_refresh_time = 0.0
        for card in self.sensor_cards.values():
            card.set_value(None)


    # Nombres d'un texte de Messages (« 47,3 », « -127 », « 55.7 »).
    _MESSAGE_NUMBER_PATTERN = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


    def _build_ui(self) -> None:
        """Construit la page : cartes de mesure, trois graphes et panneaux du bas."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # --- Cartes de mesure (deux rangées de cinq) ---
        cards_panel = QFrame()
        cards_panel.setObjectName("CardsPanel")

        cards_layout = QGridLayout(cards_panel)
        cards_layout.setContentsMargins(8, 8, 8, 8)
        cards_layout.setHorizontalSpacing(10)
        cards_layout.setVerticalSpacing(8)

        for index, config in enumerate(self.SENSOR_CONFIG):
            key, title, icon_name, min_value, max_value, decimals, color = config
            # Plage en service (Paramètres > Plages d'affichage), lue à la construction.
            min_value, max_value = MEASUREMENT_LIMITS.get(key, (min_value, max_value))
            row = index // 5
            column = index % 5

            card = SensorCard(
                title,
                icon_name,
                min_value,
                max_value,
                color,
                decimals,
                height=self.SENSOR_CARD_HEIGHT,
                formatter=lambda value, key=key: format_measurement(key, value),
            )
            card.hardware_range = HARDWARE_LIMITS.get(key)
            self.sensor_cards[key] = card
            self.sensor_limits[key] = (min_value, max_value)
            cards_layout.addWidget(card, row, column)

        for column in range(5):
            cards_layout.setColumnStretch(column, 1)

        # --- Graphe « Bilan mécanique » : couple, vitesse, température ---
        graph_panel = QFrame()
        graph_panel.setObjectName("GraphPanel")

        graph_layout = QVBoxLayout(graph_panel)
        graph_layout.setContentsMargins(
            self.GRAPH_PANEL_HORIZONTAL_MARGIN,
            8,
            self.GRAPH_PANEL_HORIZONTAL_MARGIN,
            8,
        )
        graph_layout.setSpacing(6)

        # Page « Bilan mécanique » de la zone des graphes : son nom est sur l'onglet.
        graph_panel.setObjectName("GraphPage")

        self.plot_widget = pg.PlotWidget()
        self.performance_grid = self._configure_plot_canvas(
            self.plot_widget,
            **self._grid_steps(
                MEASUREMENT_LIMITS["TEMP"],
                DEFAULT_MEASUREMENT_LIMITS["TEMP"],
                self.PERFORMANCE_GRID_MAJOR_Y_STEP,
                self.PERFORMANCE_GRID_MINOR_Y_STEP,
            ),
        )
        self.plot_widget.setLabel(
            "bottom",
            "Temps (s)",
            color=Colors.DARK_TEXT,
            size="11pt",
        )
        self.plot_widget.getPlotItem().hideButtons()
        self.plot_widget.getPlotItem().setMenuEnabled(False)
        self.plot_widget.setMinimumHeight(self.GRAPH_MIN_HEIGHT)
        describe_chart(
            self.plot_widget,
            "Bilan mécanique",
            "Abscisse : temps en minutes et secondes. Le couple et la température utilisent l’axe de gauche ; la vitesse utilise l’axe de droite. Les cases Signaux visibles contrôlent les courbes.",
        )
        self.plot_widget.getViewBox().sigXRangeChanged.connect(
            self._handle_time_range_changed
        )

        axis_pen = pg.mkPen(Colors.DARK_BORDER)
        text_pen = pg.mkPen(Colors.DARK_SUBTITLE)
        self._configure_performance_axes()

        bottom_axis = self.plot_widget.getAxis("bottom")
        bottom_axis.setPen(axis_pen)
        bottom_axis.setTextPen(text_pen)
        bottom_axis.enableAutoSIPrefix(False)
        bottom_axis.setHeight(44)
        bottom_axis.setStyle(
            showValues=True,
            tickTextOffset=7,
            autoExpandTextSpace=True,
            tickFont=QFont("Segoe UI", 9),
            textFillLimits=[(0, 0.95)],
        )

        self._update_time_axis_ticks(0, self.graph_window_seconds)

        for config in self.SENSOR_CONFIG:
            key, title, _icon_name, _min_value, _max_value, _decimals, color = config
            if key not in self.TREND_GRAPH_KEYS:
                continue

            curve = pg.PlotDataItem(
                [],
                [],
                pen=pg.mkPen(
                    color=color,
                    width=self.GRAPH_CURVE_WIDTH,
                    style=Qt.SolidLine,
                ),
            )
            self._performance_view_box_for_key(key).addItem(curve)

            cursor_marker_item = pg.ScatterPlotItem(
                [],
                [],
                size=CURSOR_MARKER_SIZE,
                brush=pg.mkBrush(color),
                pen=pg.mkPen(lighter_color(color), width=1.5),
            )
            cursor_marker_item.setZValue(24)
            cursor_marker_item.hide()
            self._performance_view_box_for_key(key).addItem(cursor_marker_item)

            self.curves[key] = curve
            self.cursor_marker_items[key] = cursor_marker_item
            self.history[key] = []

        # Un seul trait de température : la consigne de ventilation (Paramètres,
        # envoyée à la Mega). Valeur provisoire, remplacée au démarrage.
        self.temperature_setpoint_line = self._temperature_line(
            90.0, Colors.STATE_INFO, "Consigne ventilation", 0.74, Qt.DotLine
        )

        for key, *_rest in self.SENSOR_CONFIG:
            self.history.setdefault(key, [])

        self.cursor_v_line = pg.InfiniteLine(
            angle=90,
            movable=False,
            pen=pg.mkPen(CURSOR_COLOR, width=1.0),
        )
        self.cursor_label = pg.TextItem(
            "",
            color=Colors.DARK_TEXT,
            anchor=(0, 0),
            border=pg.mkPen(CURSOR_COLOR, width=1),
            fill=pg.mkBrush(CURSOR_TOOLTIP_BACKGROUND),
        )
        self.cursor_label.setFont(QFont("Consolas", self.CURSOR_LABEL_FONT_SIZE))
        self.cursor_v_line.setZValue(20)
        self.cursor_label.setZValue(21)
        self.cursor_v_line.hide()
        self.cursor_label.hide()
        self.plot_widget.addItem(self.cursor_v_line)
        self.plot_widget.addItem(self.cursor_label)
        self.mouse_proxy = pg.SignalProxy(
            self.plot_widget.scene().sigMouseMoved,
            rateLimit=30,
            slot=self._handle_graph_mouse_moved,
        )

        self.visible_graphs = {
            key: True
            for key in (
                *self.curves.keys(),
                self.SECONDARY_GRAPH_KEY,
                *self.VOLTAGE_BAND_KEYS,
                *self.CURRENT_BAND_KEYS,
            )
        }

        performance_content = QWidget()
        performance_content_layout = QHBoxLayout(performance_content)
        performance_content_layout.setContentsMargins(0, 0, 0, 0)
        performance_content_layout.setSpacing(6)
        performance_content_layout.addWidget(self.plot_widget, 1)

        # « Signaux visibles » : à droite de la zone des graphes, commun aux deux onglets.
        self.signals_panel = self._build_visible_signals_panel()
        graph_layout.addWidget(performance_content, 1)

        # --- Graphes « Tensions et courants » et « Bilan de puissance » ---
        secondary_graphs = QFrame()
        secondary_layout = QHBoxLayout(secondary_graphs)
        secondary_layout.setContentsMargins(0, 0, 0, 0)
        secondary_layout.setSpacing(4)

        electrical_panel = self._build_electrical_bands_panel(axis_pen, text_pen)
        secondary_layout.addWidget(electrical_panel, 65)

        temperature_panel = QFrame()
        temperature_panel.setObjectName("GraphPanel")
        temperature_layout = QVBoxLayout(temperature_panel)
        temperature_layout.setContentsMargins(
            self.GRAPH_PANEL_HORIZONTAL_MARGIN,
            8,
            self.GRAPH_PANEL_HORIZONTAL_MARGIN,
            8,
        )
        temperature_layout.setSpacing(6)
        temperature_title = QLabel("Bilan de puissance")
        temperature_title.setObjectName("GraphTitle")
        temperature_layout.addWidget(temperature_title)

        self.temperature_plot_widget = pg.PlotWidget()
        self.temperature_grid = self._configure_plot_canvas(
            self.temperature_plot_widget,
            **self._grid_steps(
                (0.0, self.POWER_AXIS_MAX_W),
                (0.0, self.DEFAULT_POWER_AXIS_MAX_W),
                self.POWER_GRID_MAJOR_Y_STEP,
                self.POWER_GRID_MINOR_Y_STEP,
            ),
            y_major_color=self.POWER_AXIS_COLOR,
            y_minor_color=self.POWER_AXIS_COLOR,
        )
        self.temperature_plot_widget.setLabel(
            "bottom",
            "Temps (s)",
            color=Colors.DARK_TEXT,
            size="10pt",
        )
        self.temperature_plot_widget.getPlotItem().hideButtons()
        self.temperature_plot_widget.getPlotItem().setMenuEnabled(False)
        self.temperature_plot_widget.setMinimumHeight(self.GRAPH_MIN_HEIGHT)
        describe_chart(
            self.temperature_plot_widget,
            "Bilan de puissance",
            "Abscisse : temps en minutes et secondes. Les puissances électrique et mécanique sont en watts à gauche ; le rendement est en pourcentage à droite.",
        )
        secondary_bottom_axis = self.temperature_plot_widget.getAxis("bottom")
        secondary_bottom_axis.setPen(axis_pen)
        secondary_bottom_axis.setTextPen(text_pen)
        secondary_bottom_axis.enableAutoSIPrefix(False)
        secondary_bottom_axis.setHeight(42)
        secondary_bottom_axis.setStyle(
            showValues=True,
            tickTextOffset=7,
            autoExpandTextSpace=True,
            tickFont=QFont("Segoe UI", 9),
            textFillLimits=[(0, 0.95)],
        )
        self._configure_temperature_energy_axes()
        self.temperature_plot_widget.getViewBox().sigXRangeChanged.connect(
            self._handle_time_range_changed
        )
        # Graduations initiales des axes de temps secondaires.
        self._update_secondary_time_axis_ticks(0.0, self.graph_window_seconds)

        secondary_color = self.sensor_colors["ELEC_PWR"]
        # Aires empilées : vert = puissance utile, rouge = pertes, sommet cyan = électrique.
        self.power_zero_curve = pg.PlotDataItem(
            [],
            [],
            pen=pg.mkPen(QColor(0, 0, 0, 0)),
        )
        self.power_mech_curve = pg.PlotDataItem(
            [],
            [],
            pen=pg.mkPen(
                color=self.sensor_colors["MECH_PWR"],
                width=self.GRAPH_CURVE_WIDTH,
            ),
        )
        self.temperature_curve = pg.PlotDataItem(
            [],
            [],
            pen=pg.mkPen(color=secondary_color, width=self.GRAPH_CURVE_WIDTH + 0.8),
        )
        self.power_mech_fill = pg.FillBetweenItem(
            self.power_zero_curve,
            self.power_mech_curve,
            brush=pg.mkBrush(QColor(self.MECHANICAL_AREA_BRUSH)),
        )
        self.power_losses_fill = pg.FillBetweenItem(
            self.power_mech_curve,
            self.temperature_curve,
            brush=pg.mkBrush(QColor(self.LOSSES_AREA_BRUSH)),
        )
        self.power_mech_fill.setZValue(-6)
        self.power_losses_fill.setZValue(-5)
        self.power_mech_curve.setZValue(5)
        self.temperature_curve.setZValue(6)
        for item in (
            self.power_zero_curve,
            self.power_mech_fill,
            self.power_losses_fill,
            self.power_mech_curve,
            self.temperature_curve,
        ):
            self.temperature_plot_widget.addItem(item)

        self.efficiency_curve = pg.PlotDataItem(
            [],
            [],
            pen=pg.mkPen(
                color=self.sensor_colors["EFF"],
                width=1.6,
            ),
        )
        self.efficiency_curve.setZValue(7)
        self.efficiency_view_box.addItem(self.efficiency_curve)
        # Repères du curseur : électrique et mécanique, rendement dans sa propre vue.
        self.temperature_cursor_marker_items = {}
        for key, target in (
            (self.SECONDARY_GRAPH_KEY, self.temperature_plot_widget),
            ("MECH_PWR", self.temperature_plot_widget),
            ("EFF", self.efficiency_view_box),
        ):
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
            target.addItem(marker)
            self.temperature_cursor_marker_items[key] = marker

        self.temperature_cursor_v_line = pg.InfiniteLine(
            angle=90,
            movable=False,
            pen=pg.mkPen(CURSOR_COLOR, width=1.0),
        )
        self.temperature_cursor_label = pg.TextItem(
            "",
            color=Colors.DARK_TEXT,
            anchor=(0, 0),
            border=pg.mkPen(CURSOR_COLOR, width=1),
            fill=pg.mkBrush(CURSOR_TOOLTIP_BACKGROUND),
        )
        self.temperature_cursor_label.setFont(
            QFont("Consolas", self.CURSOR_LABEL_FONT_SIZE)
        )
        self.temperature_cursor_v_line.setZValue(20)
        self.temperature_cursor_label.setZValue(21)
        self.temperature_cursor_v_line.hide()
        self.temperature_cursor_label.hide()
        self.temperature_plot_widget.addItem(self.temperature_cursor_v_line)
        self.temperature_plot_widget.addItem(self.temperature_cursor_label)
        self.temperature_mouse_proxy = pg.SignalProxy(
            self.temperature_plot_widget.scene().sigMouseMoved,
            rateLimit=30,
            slot=self._handle_temperature_graph_mouse_moved,
        )

        temperature_layout.addWidget(self.temperature_plot_widget, 1)

        secondary_layout.addWidget(temperature_panel, 35)

        # --- Bas de page : Journal, Commande du banc, Messages ---
        bottom_area = QFrame()
        bottom_area.setObjectName("BottomAreaFrame")

        bottom_row = QHBoxLayout(bottom_area)
        bottom_row.setContentsMargins(8, 8, 8, 8)
        bottom_row.setSpacing(10)

        self.system_log_panel = self._build_system_log_panel()
        self.command_panel = self._build_command_panel()
        self.messages_panel = self._build_messages_panel()

        bottom_row.addWidget(self.system_log_panel, 3)
        bottom_row.addWidget(self.command_panel, 2)
        bottom_row.addWidget(self.messages_panel, 4)

        # --- Zone des graphes : un onglet à la fois, pour que la page tienne sans
        # défiler de 1366 × 768 à 1920 × 1080 (commande du banc toujours visible).
        graph_area = QFrame()
        graph_area.setObjectName("GraphPanel")
        graph_area_layout = QVBoxLayout(graph_area)
        graph_area_layout.setContentsMargins(8, 6, 0, 0)
        graph_area_layout.setSpacing(4)

        tabs_row = QHBoxLayout()
        tabs_row.setContentsMargins(0, 0, 8, 0)
        tabs_row.setSpacing(6)
        self.graph_tab_group = QButtonGroup(self)
        self.graph_tab_group.setExclusive(True)
        for index, (label, tooltip) in enumerate(self.GRAPH_TABS):
            button = QPushButton(label)
            button.setObjectName("GraphTab")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(tooltip)
            button.setChecked(index == 0)
            self.graph_tab_group.addButton(button, index)
            tabs_row.addWidget(button)
        tabs_row.addStretch(1)
        graph_area_layout.addLayout(tabs_row)

        self.graph_stack = QStackedWidget()
        self.graph_stack.setObjectName("GraphStack")
        self.graph_stack.addWidget(graph_panel)
        self.graph_stack.addWidget(secondary_graphs)
        graph_body = QHBoxLayout()
        graph_body.setContentsMargins(0, 0, 0, 0)
        graph_body.setSpacing(6)
        graph_body.addWidget(self.graph_stack, 1)
        graph_body.addWidget(self.signals_panel)
        graph_area_layout.addLayout(graph_body, 1)
        self.graph_tab_group.idClicked.connect(self._show_graph_tab)
        self._show_graph_tab(0)

        layout.addWidget(cards_panel, 0)
        layout.addWidget(graph_area, 1)
        layout.addWidget(bottom_area, 0)

        # Curseurs de lecture : graphe, grandeurs lues, lignes de l'étiquette, ligne, étiquette, repères.
        self._mechanical_cursor = (
            self.plot_widget,
            self.TREND_GRAPH_KEYS,
            self._performance_cursor_rows,
            self.cursor_v_line,
            self.cursor_label,
            self.cursor_marker_items,
        )
        self._power_cursor = (
            self.temperature_plot_widget,
            (self.SECONDARY_GRAPH_KEY, "MECH_PWR", "EFF"),
            self._temperature_cursor_rows,
            self.temperature_cursor_v_line,
            self.temperature_cursor_label,
            self.temperature_cursor_marker_items,
        )
        self._electrical_cursor = (
            self.electrical_plot_widget,
            (*self.VOLTAGE_BAND_KEYS, *self.CURRENT_BAND_KEYS),
            self._electrical_cursor_rows,
            self.electrical_cursor_v_line,
            self.electrical_cursor_label,
            self.electrical_cursor_marker_items,
        )
        self._graph_cursors = (
            self._mechanical_cursor,
            self._power_cursor,
            self._electrical_cursor,
        )

        self._update_graph_x_limits(self.graph_window_seconds)
        self._set_graph_x_range(0.0, self.graph_window_seconds)


    def _show_graph_tab(self, index: int) -> None:
        """Onglet des graphes : la page, et seulement ses cases dans « Signaux visibles »."""
        self.graph_stack.setCurrentIndex(index)
        shown_groups = self.GRAPH_TAB_GROUPS[index]
        for group_title, widgets in self._signal_group_widgets.items():
            for widget in widgets:
                widget.setVisible(group_title in shown_groups)

    def _apply_style(self) -> None:
        """Applique la feuille de style de la page."""
        buttons = button_role_styles(
            primary=("ApplyButton",),
            neutral=("ClearButton",),
            font_size=Typography.BUTTON_SIZE,
            font_weight=Typography.BUTTON_WEIGHT,
            radius=7,
        )
        self.setStyleSheet(
            f"""
            #SupervisionPage {{
                background-color: {Colors.DARK_BACKGROUND};
            }}

            #CardsPanel {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_ALT},
                    stop: 1 {Colors.PANEL_GRADIENT_END}
                );
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: {Spacing.RADIUS}px;
            }}

            #BottomAreaFrame {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_ALT},
                    stop: 1 {Colors.PANEL_GRADIENT_END}
                );
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: {Spacing.RADIUS + 2}px;
            }}

            #SystemLogPanel,
            #CommandPanel,
            #MessagesPanel {{
                background-color: {Colors.DARK_PANEL};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #GraphPanel {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_PANEL}
                );
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: {Spacing.RADIUS}px;
            }}

            #GraphPage,
            #GraphStack,
            #GraphStack #GraphPanel {{
                background: transparent;
                border: none;
            }}

            {graph_tabs_style()}

            #SignalsPanel {{
                background-color: {Colors.MESSAGE_ROW_BG};
                border: none;
                border-left: 1px solid {Colors.DARK_BORDER_SOFT};
            }}

            #SignalsTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.PANEL_TITLE_SIZE}px;
                font-weight: {Typography.PANEL_TITLE_WEIGHT};
                border: none;
                padding: 0 0 4px 0;
            }}

            #SignalsGroupTitle {{
                color: {Colors.LABEL_SOFT};
                font-size: 9px;
                font-weight: 750;
                border: none;
                padding: 3px 0 1px 0;
            }}

            #SignalOptionRow {{
                background-color: transparent;
                border: none;
            }}

            #SignalsPanel QCheckBox {{
                color: {Colors.DARK_TEXT};
                font-size: 9px;
                font-weight: 600;
                spacing: 7px;
                border: none;
                background-color: transparent;
            }}

            #SignalsPanel QCheckBox::indicator {{
                width: 13px;
                height: 13px;
                border: 1px solid {Colors.CHECKBOX_BORDER};
                border-radius: 2px;
                background-color: {Colors.CHECKBOX_BG};
            }}

            #SignalsPanel QCheckBox::indicator:hover {{
                border-color: {Colors.CHECKBOX_HOVER_BORDER};
            }}

            #SignalsPanel QCheckBox::indicator:checked {{
                image: url({CHECK_ICON_PATH.as_posix()});
                background-color: {Colors.CHECKBOX_CHECKED_BG};
                border-color: {Colors.CHECKBOX_CHECKED_BORDER};
            }}

            #SignalsWindowSeparator {{
                background-color: {Colors.DARK_BORDER_SOFT};
                border: none;
            }}

            #SignalsWindowRow {{
                background-color: transparent;
                border: none;
            }}

            #SignalsWindowLabel {{
                color: {Colors.LABEL_SOFT};
                font-size: 9px;
                font-weight: 650;
                border: none;
                background-color: transparent;
            }}

            #GraphWindowCombo {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 6px;
                color: {Colors.DARK_TEXT};
                padding: 0 24px 0 8px;
                font-size: 10px;
                font-weight: 650;
            }}

            #GraphWindowCombo:hover,
            #GraphWindowCombo:focus {{
                border-color: {Colors.DARK_CYAN};
            }}

            #GraphWindowCombo::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 22px;
                border-left: 1px solid {Colors.DARK_BORDER_SOFT};
            }}

            #GraphWindowCombo::down-arrow {{
                image: url("{DROP_DOWN_ARROW_DARK_PATH.as_posix()}");
                width: 9px;
                height: 9px;
            }}

            #GraphWindowCombo QAbstractItemView {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                color: {Colors.DARK_TEXT};
                selection-background-color: {Colors.DARK_SIDEBAR_SELECTED};
                selection-color: {Colors.SELECTION_TEXT};
                outline: none;
            }}

            #GraphTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TITLE_SIZE}px;
                font-weight: {Typography.TITLE_WEIGHT};
                border: none;
            }}

            #BottomTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.PANEL_TITLE_SIZE}px;
                font-weight: {Typography.PANEL_TITLE_WEIGHT};
                border: none;
            }}

            #PanelSeparator {{
                background-color: {Colors.DARK_BORDER_SOFT};
                border: none;
            }}

            #TimelineLogRow,
            #TimelineMarker,
            #LogEventIcon {{
                background-color: transparent;
                border: none;
            }}

            #TimelineLine {{
                background-color: {Colors.DARK_BORDER_SOFT};
                border: none;
            }}

            #LogTime {{
                color: {Colors.DARK_SUBTITLE};
                font-size: 9px;
                font-weight: 750;
                border: none;
            }}

            #JournalScrollArea,
            #JournalRowsContainer {{
                background-color: transparent;
                border: none;
            }}

            #JournalScrollArea QScrollBar:vertical {{
                background-color: transparent;
                width: 6px;
                margin: 0;
            }}

            #JournalScrollArea QScrollBar::handle:vertical {{
                background-color: {Colors.DARK_BORDER};
                border-radius: 3px;
                min-height: 20px;
            }}

            #JournalScrollArea QScrollBar::handle:vertical:hover {{
                background-color: {Colors.DARK_BLUE};
            }}

            #JournalScrollArea QScrollBar::add-line:vertical,
            #JournalScrollArea QScrollBar::sub-line:vertical {{
                height: 0;
                border: none;
                background: none;
            }}

            #JournalScrollArea QScrollBar::add-page:vertical,
            #JournalScrollArea QScrollBar::sub-page:vertical {{
                background: none;
            }}

            #JournalNewEntriesBadge {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
                border: 1px solid {Colors.DARK_BLUE};
                border-radius: 8px;
                color: {Colors.DARK_TEXT};
                font-size: 8px;
                font-weight: 750;
                padding: 0 10px;
            }}

            #JournalNewEntriesBadge:hover {{
                background-color: {Colors.DARK_BLUE};
            }}

            #FormLabel {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.BODY_SIZE}px;
                border: none;
            }}

            #CommandSpin {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 6px;
                min-height: 26px;
                padding: 0 28px 0 8px;
                font-size: {Typography.BODY_SIZE}px;
                color: {Colors.DARK_TEXT};
            }}

            #CommandSpin:hover {{
                border-color: {Colors.DARK_BLUE};
            }}

            {spin_buttons_style("#CommandSpin", button_height=14, button_width=22)}

            QPushButton {{
                border-radius: 7px;
                font-size: 10px;
                font-weight: 800;
            }}

            {buttons}

            #ClearButton {{
                min-width: 82px;
            }}

            #PanelClearButton {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 5px;
                color: {Colors.DARK_SUBTITLE};
                font-size: 9px;
                font-weight: 750;
                padding: 0;
            }}

            #PanelClearButton:hover {{
                background-color: {Colors.SPIN_BUTTON_BG};
                border-color: {Colors.DARK_BLUE};
                color: {Colors.DARK_TEXT};
            }}

            #MessageRow {{
                background-color: transparent;
                border: none;
                border-left: 2px solid transparent;
                border-radius: 3px;
            }}


            """
        )

    # --- Changement de thème en direct ----------------------------------------------
