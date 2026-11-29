"""Page « Analyse » (Tracer) : tableau des mesures, consigne et mesure, comparaison d'essais."""

import pyqtgraph as pg
import qtawesome as qta
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from communication.protocol import MAX_SPEED_KMH
from interface.graphs.analysis_graph import AnalysisGraphPanel
from interface.pages.analysis import tables as analysis_tables
from interface.pages.analysis import views as analysis_views
from interface.pages.analysis.tables import AnalysisTables
from interface.pages.analysis.views import PAGE_SPACING
from interface.theme import (
    Colors,
    Spacing,
    Typography,
    graph_tabs_style,
)

from services.trial_analysis import (
    TrialAccumulator,
    analyse_samples,
    speed_kmh,
    trial_roller_radius,
)

pg.setConfigOptions(antialias=True)

analysis_tables.SIGNAL_COLORS.update(analysis_views.extra_signal_colors())
analysis_tables.SIGNAL_LABELS.update(analysis_views.EXTRA_SIGNAL_LABELS)

# Onglets de la zone des graphes, sans icône (comme en Supervision).
ANALYSIS_VIEWS = ("Consigne et mesure", "Comparer deux essais")
VIEW_COMPARE = 1
# Fenêtre de temps des graphes : 60 s en direct, tout l'essai pour une archive.
LIVE_WINDOW_SECONDS = 60.0


class TracerPage(AnalysisTables, QWidget):
    """Vue TRACER : analyse synchronisée, curseur et tableau compact."""

    HEADER_ROWS = 2
    MAX_STORED_SAMPLES = 5000
    MAX_TABLE_ROWS = 900

    def __init__(self) -> None:
        super().__init__()
        analysis_tables._refresh_theme_tokens()
        self.setObjectName("TracerPage")

        self.samples: list[dict[str, float]] = []
        self.archived_trial = None
        self.archived_samples = []
        self._live_samples = []
        self.sample_interval_ms = 100
        self.graph_window_seconds = LIVE_WINDOW_SECONDS
        self.last_display_sample_time: float | None = None
        # Analyse façon Shell Eco-marathon (services/trial_analysis.py) : un seul calcul
        # pour le direct (tous les points reçus) et pour une archive (relue en entier).
        self.roller_radius_m: float | None = None
        self._active_radius: float | None = None
        self.analysis = TrialAccumulator(None)
        self._archive_report = None
        self._analysis_timer = QTimer(self)
        self._analysis_timer.setSingleShot(True)
        self._analysis_timer.setInterval(1000)
        self._analysis_timer.timeout.connect(self._refresh_analysis_views)

        self.header_table = QTableWidget(self.HEADER_ROWS, len(analysis_tables.TABLE_COLUMNS))
        self.table = QTableWidget(0, len(analysis_tables.TABLE_COLUMNS))

        self._build_ui()
        self._apply_style()
        self._build_static_headers()
        self._refresh_all_views()
        self._refresh_analysis_views()

    # --- Analyse de l'essai (bandeau, consigne, comparaison) ---
    def set_roller_radius(self, radius_m: float | None) -> None:
        """Rayon du rouleau des réglages : vitesse en km/h, distance et km/kWh."""
        self.roller_radius_m = radius_m
        self.analysis.roller_radius_m = radius_m
        self.compare_view.set_default_radius(radius_m)
        if self.archived_trial is None:
            self._active_radius = radius_m
        self._schedule_analysis()

    def set_archive_directory(self, directory) -> None:
        """Dossier des essais archivés proposés dans « Comparer deux essais »."""
        self.compare_view.set_archive_directory(directory, self.roller_radius_m)

    def current_report(self):
        """Indicateurs de l'essai affiché : archive ouverte ou essai en direct."""
        if self.archived_trial is not None and self._archive_report is not None:
            return self._archive_report
        return self.analysis.report

    def _current_provider(self):
        """Essai affiché pour la comparaison : (libellé, points, rapport, réglages, rayon)."""
        if self.archived_trial is not None:
            return (self.archived_trial.trial_id, self.archived_samples, self.current_report(),
                    self.archived_trial.settings, self._active_radius)
        return ("Essai en direct", self.samples, self.analysis.report, {}, self._active_radius)

    def showEvent(self, event) -> None:
        """Retour sur la page : vues remises à jour (langue ou thème changés entre-temps)."""
        super().showEvent(event)
        self._refresh_analysis_views()

    def _schedule_analysis(self) -> None:
        """Recalcule l'affichage au plus une fois par seconde pendant un essai."""
        if not self._analysis_timer.isActive():
            self._analysis_timer.start()

    def _select_view(self, index: int) -> None:
        """Onglet choisi : la vue à gauche et son panneau à droite changent ensemble
        (Consigne et mesure + Inspection, Comparer deux essais + Comparaison)."""
        self.view_stack.setCurrentIndex(index)
        self.side_stack.setCurrentIndex(index)
        self._refresh_analysis_views()

    def _refresh_analysis_views(self) -> None:
        """Bandeau toujours à jour ; seule la vue affichée est recalculée."""
        if not hasattr(self, "kpi_band"):
            return
        report = self.current_report()
        self.kpi_band.set_report(report)
        self._update_setpoint_stats(report)
        if self.view_stack.currentIndex() == VIEW_COMPARE:
            self.compare_view.refresh()

    def _update_setpoint_stats(self, report) -> None:
        """Écart consigne / mesure sous le graphe, seulement s'il y a eu une consigne suivie."""
        tracked = report.tracking_time_s > 0
        self.setpoint_stats.setVisible(tracked)
        if tracked:
            self.setpoint_stats.setText(
                f"Écart moyen en régime établi : {analysis_views.number(report.tracking_mean_abs, 2, 'km/h')}"
                f"  ·  écart maxi : {analysis_views.number(report.tracking_max, 2, 'km/h')}"
                f"  ·  suivi sur {analysis_views.duration_text(report.tracking_time_s)}")


    def refresh_theme(self) -> None:
        """Met à jour le thème sans effacer les mesures ou les contrôles."""
        analysis_tables._refresh_theme_tokens()
        self._apply_style()
        analysis_tables.SIGNAL_COLORS.update(analysis_views.extra_signal_colors())
        for graph in self.graph_panels:
            graph.refresh_theme()
        self.compare_view.refresh_theme()
        self.kpi_band.refresh_theme()
        self.return_live_button.setIcon(qta.icon("fa5s.undo", color=Colors.DARK_TEXT))
        for button in (self.expand_table_button, self.time_format_button):
            button.setIcon(qta.icon(button.property("icon_name"), color=Colors.DARK_TEXT))
        # En-têtes colorés : leurs feuilles de style sont recolorées sur place
        # (theme.apply_theme_live) ; les reconstruire laisserait des cellules fantômes.
        for row in range(self.table.rowCount()):
            for column, (key, _label, _unit) in enumerate(analysis_tables.TABLE_COLUMNS):
                item = self.table.item(row, column)
                if item is not None:
                    item.setBackground(QColor(analysis_tables.TABLE_BACKGROUND if row % 2 == 0 else analysis_tables.TABLE_ALTERNATE_BACKGROUND))
                    item.setForeground(QColor(analysis_tables.SIGNAL_COLORS.get(key, Colors.DARK_TEXT)))
        self._refresh_inspection_table(self.samples[-1] if self.samples else None)
        self._refresh_all_views()

    def append_measurements(
        self,
        time_seconds: float,
        values: dict[str, float],
    ) -> None:
        """Ajoute un échantillon affiché dans le tableau et les graphes."""
        # Tous les points reçus comptent pour la distance et l'énergie.
        self.analysis.add(self._prepare_sample(time_seconds, values))
        self._schedule_analysis()
        if not self._should_accept_sample(time_seconds):
            return

        sample = self._prepare_sample(time_seconds, values)
        self.samples.append(sample)
        while len(self.samples) > self.MAX_STORED_SAMPLES:
            self.samples.pop(0)

        self._add_inspection_stats(sample)
        self._update_summary(sample)
        self._refresh_inspection_table(sample)
        self._append_table_sample(sample)
        self._refresh_all_views()

    def _show_samples(self) -> None:
        """Réaffiche tout à partir de self.samples : un seul chemin pour l'archive,
        le retour au direct et la remise à zéro."""
        self._rebuild_table()
        self._reset_inspection_stats()
        self._cursor_sample = None
        self.inspection_title.setText("Inspection : dernière mesure")
        # Autres données : chaque graphe revient à sa vue d'ensemble.
        for graph in self.graph_panels:
            graph.reset_view()
        latest = self.samples[-1] if self.samples else None
        self._refresh_inspection_table(latest)
        self._update_summary(latest)
        self._refresh_all_views()
        self._refresh_analysis_views()

    def clear_tables(self) -> None:
        """Vide toutes les mesures et remet la vue Tracer à zéro."""
        self.samples.clear()
        self.archived_trial = None
        self.archived_samples = []
        self._live_samples = []
        self._show_archive_source(None)
        self.last_display_sample_time = None
        self.analysis.reset()
        self._archive_report = None
        self._active_radius = self.roller_radius_m
        self._show_samples()

    def load_archive(self, trial, samples) -> None:
        """Charge une archive sans décimer selon l'intervalle du flux en direct."""
        if self.archived_trial is None:
            self._live_samples = self.samples
        self.archived_trial = trial
        self.archived_samples = samples
        self._active_radius = trial_roller_radius(trial.settings, self.roller_radius_m)
        self._archive_report = analyse_samples(samples, self._active_radius)
        # Vue bornée, répartition sur tout l'essai ; export conservé en entier.
        count = len(samples)
        indexes = range(count) if count <= self.MAX_STORED_SAMPLES else (
            round(i * (count - 1) / (self.MAX_STORED_SAMPLES - 1))
            for i in range(self.MAX_STORED_SAMPLES))
        self.samples = [self._prepare_sample(samples[i]["time"],
                        {key: value for key, value in samples[i].items() if key != "time"}) for i in indexes]
        self._show_archive_source(f"Archive : {trial.trial_id} · {len(self.samples)} / {count} points affichés")
        self._show_samples()

    def restore_live(self) -> None:
        if self.archived_trial is None:
            return
        self.samples = self._live_samples
        self._live_samples = []
        self.archived_trial = None
        self.archived_samples = []
        self._archive_report = None
        self._active_radius = self.roller_radius_m
        self._show_archive_source(None)
        self._show_samples()

    def reset_trial_view(self) -> None:
        """Nouvel essai : graphe sur 60 s, curseur actif, mesures effacées."""
        for graph in self.graph_panels:
            graph.set_cursor_enabled(True)
        self.clear_tables()

    def _show_archive_source(self, text: str | None) -> None:
        """Archive affichée (nom + retour au direct) ou direct (rien) ; fenêtre des graphes."""
        archive = text is not None
        self.archive_label.setText(text or "")
        self.archive_label.setVisible(archive)
        self.return_live_button.setVisible(archive)
        self.graph_window_seconds = 0.0 if archive else LIVE_WINDOW_SECONDS

    def _build_ui(self) -> None:
        """Empile le bandeau, le tableau, les onglets et les vues."""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(PAGE_SPACING)

        self.kpi_band = analysis_views.KpiBand()
        root_layout.addWidget(self.kpi_band)
        root_layout.addWidget(self._build_table_panel())
        # Onglets et graphes : masqués ensemble quand le tableau est agrandi.
        # Ils prennent la hauteur restante de la fenêtre (pas de barre de défilement).
        self.analysis_area = QWidget()
        area_layout = QVBoxLayout(self.analysis_area)
        area_layout.setContentsMargins(0, 0, 0, 0)
        area_layout.setSpacing(PAGE_SPACING)
        area_layout.addLayout(self._build_analysis_body(), 1)
        root_layout.addWidget(self.analysis_area, 1)

    def _build_view_tabs(self) -> QFrame:
        """Onglets des vues (Consigne et mesure, Comparer), en haut du cadre des graphes
        comme « Bilan mécanique » en Supervision ; archive ouverte à droite."""
        bar = QWidget()
        bar.setObjectName("AnalysisGraphTabs")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(6)
        self.view_buttons = QButtonGroup(self)
        self.view_buttons.setExclusive(True)
        for index, text in enumerate(ANALYSIS_VIEWS):
            button = QPushButton(text)
            button.setObjectName("GraphTab")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            self.view_buttons.addButton(button, index)
            layout.addWidget(button)
        layout.addStretch(1)
        # Archive ouverte depuis l'Historique : son nom et le retour au direct.
        self.archive_label = QLabel()
        self.archive_label.setObjectName("TracerSummary")
        self.archive_label.hide()
        layout.addWidget(self.archive_label, 0, Qt.AlignVCenter)
        self.return_live_button = self._tool_button("Revenir aux mesures en direct", "fa5s.undo")
        self.return_live_button.clicked.connect(self.restore_live)
        self.return_live_button.hide()
        layout.addWidget(self.return_live_button, 0, Qt.AlignVCenter)
        self.view_buttons.button(0).setChecked(True)
        self.view_buttons.idClicked.connect(self._select_view)
        return bar

    def _build_analysis_body(self) -> QHBoxLayout:
        """Graphe de la vue choisie à gauche ; à droite, son tableau, sur toute la hauteur :
        Inspection pour Consigne et mesure, Comparaison pour Comparer deux essais."""
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(PAGE_SPACING)

        # Cadre des graphes : onglets en haut, vue choisie dessous (même cadre qu'en Supervision).
        graph_area = QFrame()
        graph_area.setObjectName("AnalysisGraphArea")
        area_layout = QVBoxLayout(graph_area)
        area_layout.setContentsMargins(8, 6, 0, 0)
        area_layout.setSpacing(4)
        area_layout.addWidget(self._build_view_tabs())
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(self._build_setpoint_view())
        self.compare_view = analysis_views.CompareView(self._current_provider)
        self.view_stack.addWidget(self.compare_view)
        self.graph_panels = (self.setpoint_graph,)
        self.setpoint_graph.set_embedded(True)
        area_layout.addWidget(self.view_stack, 1)
        layout.addWidget(graph_area, 2)

        self.side_stack = QStackedWidget()
        self.side_stack.addWidget(self._build_inspection_panel())
        self.side_stack.addWidget(self.compare_view.table_panel)
        layout.addWidget(self.side_stack, 1)
        return layout

    def _build_setpoint_view(self) -> QWidget:
        """Vue « Consigne et mesure » : vitesse demandée, rampe, vitesse mesurée, pente, frein, D."""
        colors = analysis_tables.SIGNAL_COLORS
        self.setpoint_graph = AnalysisGraphPanel(
            "Consigne et mesure de vitesse",
            "Vitesse",
            "km/h",
            colors["SPEED_KMH"],
            "Pente, frein et D",
            "%",
            colors["SLOPE"],
            curves=(
                {"key": "SPEED_SETPOINT", "label": "Consigne", "unit": "km/h", "color": colors["SPEED_SETPOINT"], "axis": "left", "width": 2.0},
                {"key": "V_RAMP", "label": "Rampe", "unit": "km/h", "color": colors["V_RAMP"], "axis": "left", "width": 1.5},
                {"key": "SPEED_KMH", "label": "Vitesse mesurée", "unit": "km/h", "color": colors["SPEED_KMH"], "axis": "left", "width": 2.2},
                {"key": "SLOPE", "label": "Pente", "unit": "%", "color": colors["SLOPE"], "axis": "right", "width": 1.6},
                {"key": "PWM", "label": "Frein à hystérésis", "unit": "%", "color": colors["PWM"], "axis": "right", "width": 1.4},
                {"key": "DUTY_PCT", "label": "D moteur", "unit": "%", "color": colors["DUTY_PCT"], "axis": "right", "width": 1.4},
            ),
            # Vitesse : de 0 à au moins la vitesse maxi du banc (30 km/h), plus haut
            # seulement si une mesure dépasse ; % : de 0 à 100.
            right_range=(0.0, 100.0),
            left_min_span=float(MAX_SPEED_KMH),
        )
        # Écart consigne / mesure : dans le cadre du graphe, sous la courbe.
        self.setpoint_stats = QLabel("")
        self.setpoint_stats.setObjectName("SetpointStats")
        self.setpoint_stats.hide()
        self.setpoint_graph.layout().addWidget(self.setpoint_stats)
        self.setpoint_graph.cursor_moved.connect(self._on_graph_cursor_moved)
        return self.setpoint_graph

    def _tool_button(self, text: str, icon_name: str) -> QPushButton:
        """Bouton icône + texte (retour aux mesures en direct)."""
        button = QPushButton(qta.icon(icon_name, color=Colors.DARK_TEXT), text)
        button.setObjectName("TracerToolButton")
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(30)
        return button


    def eventFilter(self, watched, event) -> bool:
        """Resynchronise les en-têtes quand le tableau change de taille."""
        if watched is self.table and event.type() == QEvent.Resize:
            QTimer.singleShot(0, self._sync_header_column_widths)
        return super().eventFilter(watched, event)

    def resizeEvent(self, event=None) -> None:
        """Resynchronise les en-têtes au redimensionnement de la page."""
        super().resizeEvent(event)
        QTimer.singleShot(0, self._sync_header_column_widths)


    def _should_accept_sample(self, time_seconds: float) -> bool:
        """Limite l'affichage à un échantillon par sample_interval_ms."""
        if self.last_display_sample_time is None:
            self.last_display_sample_time = time_seconds
            return True

        minimum_delta = self.sample_interval_ms / 1000.0
        if time_seconds - self.last_display_sample_time < minimum_delta:
            return False

        self.last_display_sample_time = time_seconds
        return True

    def _prepare_sample(
        self,
        time_seconds: float,
        values: dict[str, float],
    ) -> dict[str, float]:
        """Construit l'échantillon affiché : puissances batterie/moteur, PWM borné."""
        sample = {"time": float(time_seconds)}
        for key, value in values.items():
            sample[key] = float(value)

        bat_power = self._power(sample.get("BAT_VOLT"), sample.get("BAT_CURR"))
        mot_power = self._power(sample.get("MOT_VOLT"), sample.get("MOT_CURR"))
        if bat_power is not None:
            sample["BAT_PWR"] = bat_power
        if mot_power is not None:
            sample["MOT_PWR"] = mot_power
        if "ELEC_PWR" not in sample:
            fallback_power = bat_power if bat_power is not None else mot_power
            if fallback_power is not None:
                sample["ELEC_PWR"] = fallback_power
        # Vitesse du rouleau en km/h et D moteur en % (vue « Consigne et mesure »).
        speed = speed_kmh(sample, self._active_radius)
        if speed is not None:
            sample["SPEED_KMH"] = speed
        if "DUTY" in sample:
            sample["DUTY_PCT"] = sample["DUTY"] / 10.0      # la Mega publie D en ‰
        raw_pwm = sample.get("BRAKE_PWM", sample.get("PWM"))
        if raw_pwm is not None:
            sample["PWM"] = max(0.0, min(100.0, raw_pwm / 255.0 * 100.0))
        return sample

    def _power(self, voltage: float | None, current: float | None) -> float | None:
        """Puissance P = U × I, ou None si une mesure manque."""
        if voltage is None or current is None:
            return None
        return voltage * current


    def _refresh_all_views(self) -> None:
        """Redessine les graphes sur la fenêtre de temps, en suivant la dernière mesure."""
        for graph in self.graph_panels:
            graph.set_data(self.samples, self.graph_window_seconds, follow_latest=True)


    def _apply_style(self) -> None:
        """Applique la feuille de style de la page."""
        combo_arrow = analysis_tables.DROP_DOWN_ARROW_DARK_PATH.as_posix()
        self.setStyleSheet(
            f"""
            #TracerPage {{
                background-color: {Colors.DARK_BACKGROUND};
                font-size: {Typography.BODY_SIZE}px;
            }}

            #AnalysisGraphArea {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_PANEL}
                );
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: {Spacing.RADIUS}px;
            }}

            #AnalysisGraphTabs,
            #AnalysisGraphArea #AnalysisInnerPanel {{
                background: transparent;
                border: none;
            }}

            {graph_tabs_style()}

            #SidePanel,
            #TracerTablePanel {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_PANEL}
                );
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #TablePanelTitle,
            #SidePanelTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TITLE_SIZE}px;
                font-weight: {Typography.TITLE_WEIGHT};
                border: none;
                background: transparent;
            }}

            #ControlLabel {{
                color: {Colors.DARK_SUBTITLE};
                font-size: 10px;
                font-weight: 600;
                border: none;
                background: transparent;
            }}

            #TracerSummary {{
                color: {Colors.DARK_CYAN};
                font-size: 10px;
                font-weight: 650;
                border: none;
                background: transparent;
            }}

            #TracerCombo {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 6px;
                color: {Colors.DARK_TEXT};
                min-width: 78px;
                min-height: 29px;
                padding: 0 27px 0 9px;
                font-size: {Typography.BODY_SIZE}px;
                font-weight: {Typography.INPUT_WEIGHT};
            }}

            #TracerCombo::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 24px;
                border-left: 1px solid {Colors.DARK_BORDER_SOFT};
            }}

            #TracerCombo::down-arrow {{
                image: url("{combo_arrow}");
                width: 10px;
                height: 10px;
            }}

            #TracerCombo QAbstractItemView {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 6px;
                padding: 4px;
                outline: none;
            }}

            #TracerCombo QAbstractItemView::item {{
                min-height: 30px;
                padding: 0 10px;
                border-radius: 5px;
                color: {Colors.DARK_TEXT};
            }}

            #TracerCombo QAbstractItemView::item:selected {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
                color: {Colors.DARK_TEXT};
            }}

            #TracerCombo QAbstractItemView::item:disabled {{
                color: {Colors.DARK_SUBTITLE};
            }}

            #TracerToolButton {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 6px;
                color: {Colors.DARK_TEXT};
                padding: 0 11px;
                font-size: {Typography.BUTTON_SIZE}px;
                font-weight: {Typography.BUTTON_WEIGHT};
            }}

            #TracerToolButton:hover {{
                background-color: {Colors.DARK_SIDEBAR_HOVER};
                border-color: {Colors.DARK_BLUE};
            }}

            #TracerToolButton:checked {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
                border-color: {Colors.DARK_CYAN};
                color: {Colors.SELECTION_TEXT};
            }}

            #TracerHeaderTable {{
                background-color: {analysis_tables.TABLE_HEADER_BACKGROUND};
                border: none;
                border-bottom: 1px solid {Colors.DARK_BORDER};
                gridline-color: {analysis_tables.TABLE_GRID_COLOR};
            }}

            #HeaderMainText {{
                font-weight: {Typography.TABLE_HEADER_WEIGHT};
                font-size: {Typography.TABLE_HEADER_SIZE}px;
            }}

            #HeaderUnitText {{
                font-weight: {Typography.CAPTION_WEIGHT};
                font-size: {Typography.CAPTION_SIZE}px;
            }}

            #HeaderGroup #HeaderMainText {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TABLE_HEADER_SIZE}px;
            }}

            #TracerTable,
            #InspectionTable {{
                background-color: {analysis_tables.TABLE_BACKGROUND};
                alternate-background-color: {analysis_tables.TABLE_ALTERNATE_BACKGROUND};
                border: none;
                gridline-color: {analysis_tables.TABLE_GRID_COLOR};
                color: {Colors.DARK_TEXT};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: 600;
            }}

            #TracerTable::item,
            #InspectionTable::item {{
                padding: 1px 5px;
                border: none;
            }}

            #TracerTable::item:selected {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
                color: {Colors.DARK_TEXT};
            }}

            #TracerTable:focus,
            #InspectionTable:focus {{
                border: 1px solid {Colors.DARK_CYAN};
            }}

            #InspectionTable::item:selected {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
                color: {Colors.DARK_TEXT};
            }}

            QScrollBar:vertical {{
                background-color: {Colors.DARK_PANEL_ALT};
                width: 10px;
                margin: 0;
                border: none;
            }}

            QScrollBar::handle:vertical {{
                background-color: {Colors.DARK_BORDER};
                border-radius: 4px;
                min-height: 28px;
            }}

            QScrollBar:horizontal {{
                background-color: {Colors.DARK_PANEL_ALT};
                height: 10px;
                margin: 0;
                border: none;
            }}

            QScrollBar::handle:horizontal {{
                background-color: {Colors.DARK_BORDER};
                border-radius: 4px;
                min-width: 28px;
            }}

            QScrollBar::add-line,
            QScrollBar::sub-line {{
                width: 0;
                height: 0;
                border: none;
                background: transparent;
            }}
            """
            + analysis_views.style_sheet()
        )
