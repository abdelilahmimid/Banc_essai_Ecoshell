"""Fenêtre principale : pages, connexion à la carte, commandes d'essai, messages et export CSV."""

import csv
from collections.abc import Callable
from collections import deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, QThread, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from communication.mega_config import (
    MegaConfigSender,
    settings_snapshot,
)
from communication.protocol import (
    COMMAND_STOP,
    CSV_KEY_TO_COLUMN,
    FAN_KEYS,
    MEASUREMENT_LIMITS,
)
from communication.serial_link import SerialManager
from communication.serial_worker import SerialWorker
from configuration.display_ranges import apply_measurement_limits
from configuration.settings import Settings, load_settings
from interface.dialogs.connection_dialog import SerialSettings
from interface.dialogs.csv_export_dialog import CsvExportDialog
from interface.i18n.language import LANGUAGE_LABELS, apply_language_live
from interface.pages.analysis.page import TracerPage
from interface.pages.help_page import HelpPage
from interface.pages.history_page import HistoryPage
from interface.pages.settings.page import SettingsPage
from interface.pages.supervision.page import SupervisionPage
from interface.theme import (
    SPIN_DOWN_ARROW_WHITE_PATH,
    SPIN_UP_ARROW_WHITE_PATH,
    THEME_LABELS,
    Colors,
    apply_theme_live,
)
from interface.widgets.header import HeaderWidget
from interface.widgets.sidebar import SidebarWidget
from interface.widgets.toolbar import ToolbarWidget
from services.connection_service import ConnectionService
from services.monitoring import Monitoring, _FreshnessWatch
from services.trial_session import TrialSession
from storage.csv_export import (
    columns_for_selection,
    default_csv_path,
    filtered_rows,
    write_csv,
)
from storage.trial_archive import DEFAULT_ARCHIVE_DIR, TrialSummary, load_measurements


class PageStack(QStackedWidget):
    """Pile des pages dont la taille minimale est celle de la page affichée.

    Sans cela, la page la plus haute (Analyse) impose sa hauteur à toutes les
    autres : Paramètres, Historique et Aide montraient deux barres de défilement.
    """

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        if page is None:
            return super().minimumSizeHint()
        hint = page.minimumSizeHint().expandedTo(page.minimumSize())
        return QSize(max(0, hint.width()), max(0, hint.height()))

    def sizeHint(self) -> QSize:
        page = self.currentWidget()
        if page is None:
            return super().sizeHint()
        return page.sizeHint().expandedTo(self.minimumSizeHint())

    def heightForWidth(self, width: int) -> int:
        """Hauteur minimale de la page affichée à cette largeur (textes sur plusieurs lignes)."""
        page = self.currentWidget()
        if page is None:
            return super().heightForWidth(width)
        height = self.minimumSizeHint().height()
        layout = page.layout()
        if layout is not None and layout.hasHeightForWidth():
            height = max(height, layout.totalMinimumHeightForWidth(width))
        return height


class MainWindow(ConnectionService, TrialSession, Monitoring, QMainWindow):
    """Fenêtre principale de l'interface de supervision."""

    serial_open_requested = Signal(int, str, int)
    serial_send_requested = Signal(int, str)
    serial_clear_requested = Signal()
    serial_close_requested = Signal()
    serial_lines_processed = Signal()

    # Titre du bandeau pour chaque page.
    PAGE_TITLES = {
        "SUPERVISION": "Supervision du banc d'essai",
        "TRACER": "Analyse des essais",
        "SETTINGS": "Paramètres du banc et de l'interface",
        "HISTORY": "Historique des essais",
        "HELP": "Aide et procédure d'essai",
    }

    WATCHDOG_INTERVAL_MS = 500
    # Minuterie du PING de maintien : 50 ms, pour tenir les 0,25 s de KEEPALIVE_INTERVAL_SECONDS
    # (avec la surveillance de 500 ms, le PING ne partait que 2 fois par seconde).
    KEEPALIVE_TIMER_INTERVAL_MS = 50
    COMMUNICATION_SILENCE_SECONDS = 5.0
    STATUS_BLINK_INTERVAL_MS = 600
    # Le PWM du frein est publié sur 0-255 (analogWrite) : conversion en %.
    BRAKE_PWM_FULL_SCALE = 255.0

    # Silences tolérés pour le couplemètre et le prototype (bus RS-485) et le frein.
    TORQUE_LINK_SILENCE_SECONDS = 0.5
    PROTO_LINK_SILENCE_SECONDS = 1.0
    EMERGENCY_SILENCE_SECONDS = 3.0

    # Valeurs de diagnostic du DS18B20 (sonde absente / non initialisée), jamais tracées.
    DS18B20_DISCONNECTED_C = -127.0
    DS18B20_UNINITIALIZED_C = 85.0
    DS18B20_SENTINEL_TOLERANCE_C = 0.5
    # +85 °C = reset de la sonde (0x0550), d'où une tolérance très serrée.
    DS18B20_UNINITIALIZED_TOLERANCE_C = 0.01
    # Une vraie lecture à 85 °C suit une lecture voisine (le frein chauffe lentement).
    DS18B20_PLAUSIBLE_STEP_C = 5.0

    # Variation minimale du frein à hystérésis pour écrire au Journal (valeur fixe).
    BRAKE_HYSTERESIS_LOG_STEP_PERCENT = 10.0

    # Écart toléré entre couple mesuré et consigne de freinage (Paramètres).
    BRAKE_TORQUE_GAP_NM = 0.15
    # L'écart doit durer pour être signalé : le frein met du temps à suivre la consigne.
    BRAKE_GAP_PERSISTENCE_SECONDS = 2.0

    # Fréquence d'acquisition mesurée sur les dernières secondes (Paramètres).
    FRAME_RATE_WINDOW_SECONDS = 2.0

    # Réponses attendues de la Mega aux demandes de la page Paramètres.
    LINK_TEST_TIMEOUT_SECONDS = 2.0
    MEGA_CONFIG_TIMEOUT_SECONDS = 2.0

    def __init__(
        self,
        settings: Settings | None = None,
        settings_path: Path | None = None,
        archive_dir: Path | None = None,
    ) -> None:
        super().__init__()

        # Reglages de la page Parametres, relus depuis config/settings.json.
        self.settings_path = settings_path
        self.settings = (
            settings if settings is not None else load_settings(settings_path)
        )
        self.archive_dir = Path(archive_dir) if archive_dir is not None else DEFAULT_ARCHIVE_DIR

        self.setWindowTitle("Interface de supervision du banc d'essai")
        self.resize(1600, 950)
        self.setMinimumSize(1050, 650)

        self.serial_settings: SerialSettings | None = None
        # Cette instance ne sert qu'à découvrir les ports dans les fenêtres de dialogue.
        self.serial_manager = SerialManager()
        self._serial_port_open = False
        self._serial_command_id = 0
        self._pending_serial_commands: dict[
            int, tuple[str, str | None, Callable[[bool], None] | None, int]
        ] = {}
        self._serial_generation = 0
        self._serial_shutdown_pending = False
        self._serial_shutdown_ready = False
        self._trial_action_pending: str | None = None
        self._ping_pending = False

        self._serial_thread = QThread(self)
        self._serial_worker = SerialWorker()
        self._serial_worker.moveToThread(self._serial_thread)
        self.serial_open_requested.connect(
            self._serial_worker.open_port, Qt.QueuedConnection
        )
        self.serial_send_requested.connect(
            self._serial_worker.send_command, Qt.QueuedConnection
        )
        self.serial_clear_requested.connect(
            self._serial_worker.clear_input_buffer, Qt.QueuedConnection
        )
        self.serial_close_requested.connect(
            self._serial_worker.close_port, Qt.QueuedConnection
        )
        self.serial_lines_processed.connect(
            self._serial_worker.acknowledge_lines, Qt.QueuedConnection
        )
        self._serial_thread.started.connect(self._serial_worker.start)
        self._serial_worker.connection_opened.connect(self._on_serial_connection_opened)
        self._serial_worker.command_completed.connect(self._on_serial_command_completed)
        self._serial_worker.lines_received.connect(self._on_serial_lines_received)
        self._serial_worker.connection_lost.connect(self._on_serial_connection_lost)
        self._serial_worker.port_closed.connect(self._on_serial_port_closed)
        self._serial_thread.finished.connect(self._serial_worker.deleteLater)
        self._serial_thread.finished.connect(self._finish_serial_shutdown)
        self._serial_thread.start()
        self.connection_in_progress = False
        self._connect_attempt_id = 0
        self._ping_deadline = 0.0
        self._last_ping_time = 0.0

        self.is_connected = False
        self.is_running = False
        self.is_paused = False
        self.current_mode = "SUPERVISION"

        self.last_data_time: float | None = None
        # Heures des dernières trames reçues : fréquence d'acquisition mesurée.
        self._frame_times: deque[float] = deque()
        self.trial_anchor_time: float | None = None
        self.trial_elapsed_base = 0.0
        self.recorded_data: list[dict[str, float | str]] = []
        self.emergency_state: bool | None = None
        self.fan_in_state: bool | None = None
        self.fan_out_state: bool | None = None
        self.measurement_range_faults: set[str] = set()
        self.status_blink_visible = True
        self._ping_round_trip_ms: float | None = None
        # Dernière pente marquée sur les graphes pendant l'essai en cours.
        self._marked_slope: int | None = None
        # Essai ouvert (pas encore archivé) : heure de début et Journal recopié.
        self._trial_started_at: datetime | None = None
        self._trial_journal: list[dict] = []
        # Cause, heure et durée de fin conservées entre deux tentatives d'archivage.
        self._pending_archive: tuple[str, datetime, float] | None = None
        # Réglages au démarrage de l'essai (essai.json et en-tête du CSV).
        self._trial_settings: dict = {}

        # État de la liaison ouverte : établie ou silencieuse.
        self._link_state = "disconnected"
        self._torque_freshness = _FreshnessWatch(self.TORQUE_LINK_SILENCE_SECONDS)
        self._proto_freshness = _FreshnessWatch(self.PROTO_LINK_SILENCE_SECONDS)
        self._emergency_freshness = _FreshnessWatch(self.EMERGENCY_SILENCE_SECONDS)
        # Une surveillance par ventilateur (relais commandés séparément).
        self._fan_freshness = {
            key: _FreshnessWatch(self.COMMUNICATION_SILENCE_SECONDS)
            for key in FAN_KEYS
        }

        # Diagnostics du protocole : lignes inconnues, trames perdues, consignes à confirmer.
        self._reset_protocol_diagnostics()

        self._temperature_alarm_state = "unknown"
        self._last_valid_temperature: float | None = None
        self._brake_hysteresis_last_logged_percent: float | None = None
        self._brake_hysteresis_last_state: str | None = None
        self._brake_pwm_out_of_scale = False

        # Consigne de freinage : dernière publiée par la carte, sinon pente appliquée.
        self._applied_slope_percent: int | None = None
        self._published_brake_torque: float | None = None
        self._brake_gap_setpoint: float | None = None
        self._brake_gap_since: float | None = None
        self._brake_gap_fault = False

        # Page Paramètres : envoi des réglages à la Mega, lecture, test de la liaison.
        self._mega_sender = MegaConfigSender(
            self._send_mega_line, self._on_mega_send_done
        )
        self._mega_values: dict[str, float] | None = None
        # Réglages changés pendant un essai (en RAM dans la Mega) : SAVE_CFG à l'arrêt.
        self._mega_save_after_stop = False
        self._config_requested_at: float | None = None
        self._config_fill_fields = False
        self._link_test_started_at: float | None = None

        self.connect_poll_timer = QTimer(self)
        self.connect_poll_timer.setInterval(40)
        self.connect_poll_timer.timeout.connect(self._poll_for_pong)

        self.duration_timer = QTimer(self)
        self.duration_timer.setInterval(1000)
        self.duration_timer.timeout.connect(self._tick_duration)

        self.communication_watchdog_timer = QTimer(self)
        self.communication_watchdog_timer.setInterval(self.WATCHDOG_INTERVAL_MS)
        self.communication_watchdog_timer.timeout.connect(
            self._check_communication_status
        )

        self.keepalive_timer = QTimer(self)
        self.keepalive_timer.setInterval(self.KEEPALIVE_TIMER_INTERVAL_MS)
        self.keepalive_timer.timeout.connect(self._tick_keepalive)

        self.status_blink_timer = QTimer(self)
        self.status_blink_timer.setInterval(self.STATUS_BLINK_INTERVAL_MS)
        self.status_blink_timer.timeout.connect(self._toggle_status_blink)

        self._build_ui()
        self._connect_signals()
        self._set_initial_state()
        self.apply_settings(self.settings)
        for warning in getattr(self.settings, "load_warnings", []):
            self.add_log_message(warning, "avertissement")
        self.status_blink_timer.start()

    def _build_ui(self) -> None:
        """Assemble bandeau, barre latérale, barre de commandes et pile des pages."""
        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.header = HeaderWidget()
        root_layout.addWidget(self.header)

        body_area = QWidget()
        body_area.setObjectName("BodyArea")
        root_layout.addWidget(body_area, 1)

        body_layout = QHBoxLayout(body_area)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.sidebar = SidebarWidget()
        body_layout.addWidget(self.sidebar)

        content_area = QWidget()
        content_area.setObjectName("ContentArea")
        body_layout.addWidget(content_area, 1)

        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(12, 10, 10, 12)
        content_layout.setSpacing(8)

        self.toolbar = ToolbarWidget()
        content_layout.addWidget(self.toolbar)

        self.stack = PageStack()
        self.stack.setObjectName("MainStack")
        self.supervision_page = SupervisionPage()
        self.tracer_page = TracerPage()
        self.settings_page = SettingsPage(
            self.settings, settings_path=self.settings_path
        )
        self.history_page = HistoryPage(self.archive_dir)
        self.tracer_page.set_archive_directory(self.archive_dir)
        self.help_page = HelpPage()

        for page in (
            self.supervision_page,
            self.tracer_page,
            self.settings_page,
            self.history_page,
            self.help_page,
        ):
            self.stack.addWidget(page)

        self.content_scroll_area = QScrollArea()
        self.content_scroll_area.setObjectName("ContentScrollArea")
        self.content_scroll_area.setWidgetResizable(True)
        self.content_scroll_area.setFrameShape(QScrollArea.NoFrame)
        self.content_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.content_scroll_area.verticalScrollBar().setContextMenuPolicy(
            Qt.NoContextMenu
        )
        self.content_scroll_area.horizontalScrollBar().setContextMenuPolicy(
            Qt.NoContextMenu
        )
        self.content_scroll_area.viewport().setObjectName("ContentScrollViewport")
        self.content_scroll_area.setWidget(self.stack)
        content_layout.addWidget(self.content_scroll_area, 1)

        scroll_up_icon = SPIN_UP_ARROW_WHITE_PATH.as_posix()
        scroll_down_icon = SPIN_DOWN_ARROW_WHITE_PATH.as_posix()

        central_widget.setStyleSheet(
            f"""
            #CentralWidget,
            #BodyArea,
            #ContentArea,
            #ContentScrollArea,
            #ContentScrollViewport,
            #MainStack {{
                background-color: {Colors.DARK_BACKGROUND};
                border: none;
            }}

            QScrollBar:vertical {{
                background-color: {Colors.DARK_PANEL};
                width: 20px;
                margin: 20px 0 20px 0;
                border-left: 1px solid {Colors.DARK_BORDER_SOFT};
            }}

            QScrollBar::handle:vertical {{
                background-color: {Colors.DARK_PANEL_ALT};
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 8px;
                min-height: 56px;
                margin: 2px 4px;
            }}

            QScrollBar::handle:vertical:hover {{
                background-color: {Colors.DARK_PANEL_SOFT};
                border-color: {Colors.DARK_BLUE};
            }}

            QScrollBar::sub-line:vertical {{
                background-color: {Colors.DARK_PANEL};
                height: 20px;
                border: none;
                subcontrol-origin: margin;
                subcontrol-position: top;
            }}

            QScrollBar::add-line:vertical {{
                background-color: {Colors.DARK_PANEL};
                height: 20px;
                border: none;
                subcontrol-origin: margin;
                subcontrol-position: bottom;
            }}

            QScrollBar::sub-line:vertical:hover,
            QScrollBar::add-line:vertical:hover {{
                background-color: {Colors.DARK_PANEL_SOFT};
            }}

            QScrollBar::up-arrow:vertical {{
                image: url({scroll_up_icon});
                width: 10px;
                height: 10px;
            }}

            QScrollBar::down-arrow:vertical {{
                image: url({scroll_down_icon});
                width: 10px;
                height: 10px;
            }}

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {{
                background-color: {Colors.DARK_PANEL};
            }}
            """
        )

    def _connect_signals(self) -> None:
        """Branche boutons, navigation et signaux des pages sur leurs actions."""
        self.toolbar.connect_button.clicked.connect(self.on_connect_clicked)
        self.toolbar.start_button.clicked.connect(self.on_start_clicked)
        self.toolbar.pause_button.clicked.connect(self.on_pause_clicked)
        self.toolbar.stop_button.clicked.connect(self.on_stop_clicked)
        self.toolbar.reset_button.clicked.connect(self.on_reset_clicked)
        self.toolbar.csv_button.clicked.connect(self.on_csv_clicked)

        self.sidebar.supervision_requested.connect(lambda: self.change_mode("SUPERVISION"))
        self.sidebar.tracer_requested.connect(lambda: self.change_mode("TRACER"))
        self.sidebar.settings_requested.connect(lambda: self.change_mode("SETTINGS"))
        self.sidebar.history_requested.connect(lambda: self.change_mode("HISTORY"))
        self.sidebar.help_requested.connect(lambda: self.change_mode("HELP"))

        self.supervision_page.apply_requested.connect(self.on_apply_clicked)
        self.supervision_page.clear_requested.connect(self.on_clear_clicked)
        self.supervision_page.graph_window_changed.connect(self.on_graph_window_changed)
        self.settings_page.graph_window_restore_requested.connect(self.on_graph_window_changed)
        self.supervision_page.messages_clear_requested.connect(
            self.reset_realtime_messages
        )
        self.supervision_page.journal_clear_requested.connect(
            self.supervision_page.clear_log_messages
        )
        self.settings_page.settings_applied.connect(self.on_settings_applied)
        self.settings_page.settings_saved.connect(self.on_settings_saved)
        self.settings_page.mega_send_requested.connect(self.on_mega_send_requested)
        self.settings_page.mega_read_requested.connect(self.on_mega_read_requested)
        self.settings_page.fan_command_requested.connect(self.on_fan_command_requested)
        self.settings_page.link_test_requested.connect(self.on_link_test_requested)
        self.settings_page.theme_change_requested.connect(self.on_theme_change_requested)
        self.settings_page.language_change_requested.connect(self.on_language_change_requested)
        self.history_page.log_requested.connect(self.add_log_message)
        self.history_page.analysis_requested.connect(self._open_history_in_analysis)
        self.help_page.connect_requested.connect(self.on_connect_clicked)
        self.help_page.diagnostic_requested.connect(self.on_help_diagnostic_requested)
        self.help_page.navigate_requested.connect(self.change_mode)

    def _set_initial_state(self) -> None:
        """État de départ : déconnecté, commandes grisées, messages en gris."""
        self._apply_run_state()
        self.reset_realtime_messages()


    def apply_settings(self, settings: Settings) -> None:
        """Applique les réglages de la page Paramètres (seuils, silences, fenêtre)."""
        previous = getattr(self, "settings", None)
        # Port ou débit changés dans Paramètres : la prochaine connexion les propose
        # (sinon la fenêtre Connecter reprendrait le dernier port utilisé).
        if (
            previous is not None
            and not self.is_connected
            and (
                previous.link.default_port != settings.link.default_port
                or previous.link.baudrate != settings.link.baudrate
            )
        ):
            self.serial_settings = None
        self.settings = settings
        link = settings.link
        thresholds = settings.thresholds

        self.COMMUNICATION_SILENCE_SECONDS = float(link.link_silence_seconds)
        self.TORQUE_LINK_SILENCE_SECONDS = float(link.torque_silence_seconds)
        self.PROTO_LINK_SILENCE_SECONDS = float(link.proto_silence_seconds)
        self._torque_freshness.stale_after_seconds = self.TORQUE_LINK_SILENCE_SECONDS
        self._proto_freshness.stale_after_seconds = self.PROTO_LINK_SILENCE_SECONDS
        for watch in self._fan_freshness.values():
            watch.stale_after_seconds = self.COMMUNICATION_SILENCE_SECONDS

        self.BRAKE_TORQUE_GAP_NM = float(thresholds.brake_torque_gap_nm)
        self.supervision_page.set_ventilation_setpoint(float(settings.mega.t_ventilation_c))
        self.supervision_page.set_command_limits(*self._command_limits())
        self.supervision_page.set_motor_limits(
            float(settings.mega.u_mot_max), float(settings.mega.i_mot_max)
        )

        self.supervision_page.set_card_refresh_interval(
            settings.recording.display_refresh_ms / 1000.0
        )
        self.supervision_page.set_speed_converter(settings.speed_kmh_from_rpm)
        self.tracer_page.set_roller_radius(settings.bench.roller_radius_m)
        self._select_graph_window(settings.recording.graph_window_seconds)
        self.history_page.export_directory = settings.recording.csv_directory.strip()


    def _select_graph_window(self, seconds: float) -> None:
        """Affiche la durée exacte, même si elle n'est pas dans les raccourcis de la liste."""
        combo = self.supervision_page.graph_window_combo
        index = combo.findData(float(seconds))
        if index < 0:
            combo.addItem(f"{seconds:g} s", float(seconds))
            index = combo.count() - 1
        # Le changement d'index doit recalculer les graphes, sans être traité
        # comme un nouveau choix de l'opérateur lors d'un chargement de réglages.
        with QSignalBlocker(self.supervision_page):
            combo.setCurrentIndex(index)

    def on_graph_window_changed(self, seconds: float) -> None:
        """Fenêtre de session commune aux deux vues ; écriture sur disque via Enregistrer."""
        self._select_graph_window(seconds)
        self.settings_page.set_session_graph_window(seconds)
        session = Settings.from_dict(self.settings.to_dict())
        session.recording.graph_window_seconds = float(seconds)
        self.settings = session

    def on_settings_applied(self, settings: Settings) -> None:
        """Applique les réglages sans les enregistrer et le note au Journal."""
        self.apply_settings(settings)
        self._apply_display_ranges(settings)
        self.add_log_message("Paramètres appliqués (non enregistrés)")

    def on_settings_saved(self, settings: Settings) -> None:
        """Applique les réglages enregistrés et le note au Journal."""
        self.apply_settings(settings)
        self._apply_display_ranges(settings)
        self.add_log_message("Paramètres enregistrés et appliqués", "succes")

    def _apply_display_ranges(self, settings: Settings) -> None:
        """Plages d'affichage (Paramètres) : cartes et graphes suivent sans redémarrer.

        Au démarrage, main.py les applique avant de construire les pages.
        """
        limits = settings.measurement_limits()
        if all(tuple(MEASUREMENT_LIMITS[key]) == tuple(value) for key, value in limits.items()):
            return
        apply_measurement_limits(limits)
        self.supervision_page.apply_measurement_limits()
        self.settings_page.refresh_ranges_note()
        self.add_log_message("Plages d'affichage appliquées aux cartes et aux graphes")

    # --- Page Paramètres : réglages de la Mega par la liaison USB ---------------


    def on_language_change_requested(self, language: str) -> None:
        """Français / English (Paramètres) : tous les textes retraduits tout de suite."""
        applied = apply_language_live(language)
        self.settings.display.language = applied
        self.add_log_message(f"Langue de l'interface : {LANGUAGE_LABELS.get(applied, applied)}")

    def on_theme_change_requested(self, theme: str) -> None:
        """Foncé / Clair (Paramètres) : toutes les vues recolorées tout de suite, sans redémarrer."""
        applied = apply_theme_live(theme)
        self.settings.display.theme = applied
        self.add_log_message(f"Thème {THEME_LABELS.get(applied, applied).lower()} appliqué")


    def _refresh_status_indicators(self) -> None:
        """Redessine les pastilles frein mécanique et ventilation."""
        self.toolbar.set_emergency_indicator(
            self.emergency_state,
            self.status_blink_visible,
        )
        self.toolbar.set_fan_indicator(
            "FAN_IN",
            self.fan_in_state,
            self.status_blink_visible,
        )
        self.toolbar.set_fan_indicator(
            "FAN_OUT",
            self.fan_out_state,
            self.status_blink_visible,
        )

    def _toggle_status_blink(self) -> None:
        """Alterne la phase de clignotement des pastilles."""
        # Seules les pastilles du bandeau clignotent, pas les Messages.
        self.status_blink_visible = not self.status_blink_visible
        self._refresh_status_indicators()

    def _apply_run_state(self) -> None:
        """Active les boutons selon l'état (connecté, en essai, en pause)."""
        self.toolbar.connect_button.setEnabled(
            not self.connection_in_progress and not self._trial_action_pending
        )
        self.toolbar.connect_button.setText(
            "Déconnecter" if self.is_connected else "Connecter"
        )
        self.toolbar.start_button.setEnabled(
            self.is_connected
            and not self._trial_action_pending
            and (not self.is_running or self.is_paused)
        )
        self.toolbar.pause_button.setEnabled(
            self.is_connected
            and not self._trial_action_pending
            and self.is_running and not self.is_paused
        )
        self.toolbar.stop_button.setEnabled(
            self.is_connected
            and not self._trial_action_pending
            and (self.is_running or self.is_paused)
        )
        # Pendant un essai, on arrête d'abord (Arrêter) : un clic perdu ne clôt rien.
        self.toolbar.reset_button.setEnabled(
            not self._trial_action_pending
            and not (self.is_running or self.is_paused)
        )
        self.supervision_page.set_command_controls_enabled(self.is_connected)
        self.settings_page.set_board_state(
            self.is_connected,
            self.is_running or self.is_paused,
            self.serial_settings.port if self.serial_settings is not None else None,
        )
        self.help_page.set_system_state(
            self.is_connected,
            self.serial_settings.port if self.serial_settings is not None else None,
            self.is_running,
            self.is_paused,
        )


    def add_log_message(self, message: str, level: str = "information") -> None:
        """Ajoute une ligne au Journal système (et à celui de l'essai ouvert)."""
        self.supervision_page.add_log_message(message, level)
        if self._trial_started_at is not None:
            self._capture_trial_journal(message, level)


    def closeEvent(self, event) -> None:
        """Arrête l'essai, conserve son archive, puis libère le port et les timers."""
        if self._serial_shutdown_ready:
            super().closeEvent(event)
            return
        if self._serial_shutdown_pending:
            event.ignore()
            return

        elapsed = self._elapsed_seconds()
        previous_run_state = (
            self.is_running,
            self.is_paused,
            self.trial_anchor_time,
        )
        stop_pending_action = self._trial_action_pending in {"start", "pause"}
        stop_already_queued = self._trial_action_pending == "stop"
        stop_sent = stop_already_queued
        if self.is_connected and not stop_already_queued and (
            self.is_running or self.is_paused or stop_pending_action
        ):
            stop_sent = True
            self.send_command(
                COMMAND_STOP,
                on_complete=self._complete_stop_command,
            )
        self.is_running = False
        self.is_paused = False
        self.trial_elapsed_base = elapsed
        self.trial_anchor_time = None
        self.duration_timer.stop()
        if not self._archive_trial(
            "Fermeture de l'application pendant l'essai", elapsed
        ) and not self._confirm_close_without_archive():
            # STOP est déjà parti si l'essai tournait : l'essai reste arrêté, ses mesures
            # restent en mémoire pour l'export CSV et un nouvel archivage.
            if not stop_sent:
                self.is_running, self.is_paused, self.trial_anchor_time = previous_run_state
                if self.is_running and not self.is_paused:
                    self.duration_timer.start()
            self._apply_run_state()
            event.ignore()
            return
        self._serial_generation += 1
        self._pending_serial_commands.clear()
        self._connect_attempt_id += 1
        self.connection_in_progress = False
        self.is_connected = False
        self._trial_action_pending = None
        self._mega_sender.cancel()
        for timer in (
            self.connect_poll_timer,
            self.communication_watchdog_timer, self.status_blink_timer,
            self.keepalive_timer,
        ):
            timer.stop()
        self._serial_port_open = False
        self._serial_shutdown_pending = True
        self.serial_close_requested.emit()
        event.ignore()

    def _confirm_close_without_archive(self) -> bool:
        """Archivage impossible à la fermeture : l'opérateur choisit (rien n'est perdu sans son accord)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Essai non archivé")
        box.setText(
            "L'essai en cours n'a pas pu être enregistré dans l'Historique "
            "(disque plein, dossier en lecture seule ou synchronisation OneDrive ?)."
        )
        box.setInformativeText(
            "Rester ouvert : exportez les mesures en CSV avant de fermer.\n"
            "Fermer sans archiver : les mesures de cet essai sont perdues."
        )
        stay = box.addButton("Rester ouvert", QMessageBox.RejectRole)
        box.addButton("Fermer sans archiver", QMessageBox.DestructiveRole)
        box.setDefaultButton(stay)
        box.exec()
        if box.clickedButton() is stay:
            return False
        self._trial_started_at = None
        self._pending_archive = None
        return True

    def _finish_serial_shutdown(self) -> None:
        """Ferme la fenêtre après l'arrêt du worker et la fermeture du port."""
        if not self._serial_shutdown_pending:
            return
        self._serial_shutdown_pending = False
        self._serial_shutdown_ready = True
        self.close()

    def set_message_status(
        self,
        key: str,
        text: str,
        color: str,
        active: bool = True,
    ) -> None:
        """Met à jour une ligne du panneau Messages (la liaison aussi dans Paramètres)."""
        self.supervision_page.set_status_badge(key, text, color, active)
        if key == "link":
            self.settings_page.set_link_status(
                text, color if active else Colors.STATE_UNAVAILABLE
            )


    def on_csv_clicked(self) -> None:
        """Bouton Exporter : ouvre la fenêtre d'export CSV."""
        if self.current_mode == "HISTORY":
            self.history_page.export_selected_trial()
            return
        archive = self.tracer_page.archived_trial if self.current_mode == "TRACER" else None
        end_seconds = (int(max(sample["time"] for sample in self.tracer_page.archived_samples))
                       if archive else self._csv_default_end_seconds())
        dialog = CsvExportDialog(
            default_end_seconds=end_seconds,
            current_end_seconds_provider=(lambda: end_seconds) if archive else self._csv_default_end_seconds,
            parent=self,
        )

        if dialog.exec() == QDialog.Accepted:
            self.export_csv(
                selected_groups=dialog.selected_groups(),
                time_range=dialog.selected_time_range(),
            )

    def export_csv(
        self,
        selected_groups: list[str],
        time_range: tuple[int, int] | None = None,
    ) -> None:
        """Écrit les mesures choisies dans un fichier CSV (séparateur « ; »)."""
        archive = self.tracer_page.archived_trial if self.current_mode == "TRACER" else None
        if archive:
            rows = filtered_rows([
                {"time": sample["time"], **{column: sample.get(key, "") for key, column in CSV_KEY_TO_COLUMN.items()}}
                for sample in self.tracer_page.archived_samples], time_range)
        else:
            rows = self._filtered_rows(time_range)
        if not rows:
            QMessageBox.warning(
                self,
                "Aucune donnée",
                "Aucune donnée enregistrée n'est disponible pour l'export CSV.",
            )
            return

        columns = self._columns_for_selection(selected_groups)
        if not columns:
            QMessageBox.warning(
                self, "Sélection vide", "Sélectionnez au moins une mesure à exporter."
            )
            return
        file_path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le fichier CSV",
            self._csv_default_path(),
            "Fichiers CSV (*.csv)",
        )

        if not file_path:
            return

        if archive and Path(file_path).resolve() == archive.measurements_path.resolve():
            QMessageBox.warning(self, "Export impossible",
                                "Choisissez un fichier en dehors des mesures originales de l'essai.")
            return

        try:
            snapshot = archive.settings if archive else self._trial_settings or settings_snapshot(
                self.settings, self._mega_values
            )
            write_csv(file_path, rows, columns, snapshot)
        except OSError as error:
            self.add_log_message(f"Export CSV impossible : {error}", "defaut")
            QMessageBox.warning(self, "Export impossible", str(error))
            return

        self.add_log_message(f"Export CSV créé : {file_path}")

    def _open_history_in_analysis(self, trial: TrialSummary) -> None:
        """Relit le fichier avant de remplacer l'affichage, sans toucher au tampon d'essai."""
        if self.is_running or self.is_paused:
            self.add_log_message("Arrêtez l'essai en cours avant d'ouvrir une archive dans Analyse.", "avertissement")
            QMessageBox.information(self, "Essai en cours",
                                    "Arrêtez l'essai en cours avant d'ouvrir une archive dans Analyse.")
            return
        try:
            samples = load_measurements(trial)
        except (OSError, ValueError, csv.Error) as error:
            QMessageBox.warning(self, "Lecture impossible", str(error))
            return
        if not samples:
            QMessageBox.warning(self, "Aucune donnée", "Cet essai ne contient aucune mesure exploitable.")
            return
        self.tracer_page.load_archive(trial, samples)
        self.change_mode("TRACER")

    def _csv_default_path(self) -> str:
        """Nom propose a l'export, d'apres le dossier et le format regles."""
        if self.current_mode == "TRACER" and self.tracer_page.archived_trial:
            return str(Path(default_csv_path(self.settings.recording)).parent /
                       f"{self.tracer_page.archived_trial.trial_id}.csv")
        return default_csv_path(self.settings.recording)


    def _columns_for_selection(self, selected_columns: list[str]) -> list[str]:
        """Colonnes cochées, dans l'ordre du protocole."""
        return columns_for_selection(selected_columns)

    def _filtered_rows(
        self,
        time_range: tuple[int, int] | None,
    ) -> list[dict[str, float | str]]:
        """Lignes enregistrées dans la plage de temps (toutes si None)."""
        return filtered_rows(self.recorded_data, time_range)


    def change_mode(self, mode: str) -> None:
        """Affiche la page demandée (SUPERVISION, TRACER, SETTINGS...)."""
        mode = mode.upper()
        page_by_mode = {
            "SUPERVISION": self.supervision_page,
            "TRACER": self.tracer_page,
            "SETTINGS": self.settings_page,
            "HISTORY": self.history_page,
            "HELP": self.help_page,
        }
        page = page_by_mode.get(mode)
        if page is None:
            return

        self.current_mode = mode
        self.stack.setCurrentWidget(page)
        self.header.set_page_title(self.PAGE_TITLES[mode])
        # La pile reprend la hauteur de la page affichée (une seule barre de défilement).
        self.stack.updateGeometry()
        QApplication.postEvent(self.content_scroll_area, QEvent(QEvent.LayoutRequest))
        self.content_scroll_area.verticalScrollBar().setValue(0)
        self.sidebar.set_current_mode(self.current_mode)
