"""Supervision : panneaux du bas (Journal, Commande du banc, Messages) et Signaux visibles."""

from math import ceil

import qtawesome as qta
from PySide6.QtCore import QEvent, QObject, Qt, QTime, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QDoubleSpinBox,
    QVBoxLayout,
    QWidget,
)

from communication.protocol import (
    MAX_SLOPE_PERCENT,
    MAX_SPEED_KMH,
    SLOPE_STEP_PERCENT,
    SPEED_STEP_KMH,
    format_decimal_fr,
)
from interface.i18n.language import source_text
from interface.theme import (
    Colors,
    rgba,
)
from interface.widgets.components import ElidedLabel


class _BottomRightPin(QObject):
    """Garde un bouton dans le coin bas droit de son panneau, à l'intérieur des marges."""

    def __init__(self, panel: QWidget, button: QWidget) -> None:
        super().__init__(panel)
        self._panel = panel
        self._button = button
        button.setParent(panel)
        panel.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if watched is self._panel and event.type() in (QEvent.Resize, QEvent.Show):
            self.place()
        return False

    def place(self) -> None:
        layout = self._panel.layout()
        margins = layout.contentsMargins() if layout is not None else None
        right = margins.right() if margins is not None else 0
        bottom = margins.bottom() if margins is not None else 0
        self._button.move(
            self._panel.width() - right - self._button.width(),
            self._panel.height() - bottom - self._button.height(),
        )
        self._button.raise_()


class SupervisionPanels:
    """Bloc de méthodes utilisé par SupervisionPage sur la même instance.

    Cette composition conserve les signaux et l’état existants pendant
    la réorganisation des fichiers.
    """

    # Messages : lignes dont le point clignote tant que l'état dure, comme la pastille du
    # bandeau (clé → nom de la couleur de l'état actif dans Colors).
    # Commande du banc : largeur des boutons Effacer / Appliquer et écart entre eux (px).
    COMMAND_BUTTON_WIDTH = 120
    COMMAND_BUTTON_GAP = 54

    MESSAGE_BLINK_WHILE = {
        "emergency": "STATE_ATTENTION",
        "fan_in": "STATE_INFO",
        "fan_out": "STATE_INFO",
    }

    def add_log_message(
        self,
        message: str,
        level: str = "information",
        time_text: str | None = None,
    ) -> None:
        """Ajoute un événement horodaté au Journal (×N si identique au précédent)."""
        if message == self._last_log_message and self._last_log_message_label is not None:
            self._last_log_repeat_count += 1
            self._last_log_message_label.setText(
                f"{message} ×{self._last_log_repeat_count}"
            )
            self._handle_new_journal_row()
            return

        time_text = time_text or QTime.currentTime().toString("HH:mm:ss")
        row_widget, message_label = self._build_log_row(time_text, message, level)

        insert_index = max(0, self.log_rows_layout.count() - 1)
        self.log_rows_layout.insertWidget(insert_index, row_widget)
        self.log_items.append(row_widget)
        self._last_log_message = message
        self._last_log_repeat_count = 1
        self._last_log_message_label = message_label

        while len(self.log_items) > self.SYSTEM_LOG_MAX_ROWS:
            old_row = self.log_items.pop(0)
            self.log_rows_layout.removeWidget(old_row)
            old_row.deleteLater()

        self._handle_new_journal_row()

    def _handle_new_journal_row(self) -> None:
        """Suit le bas de la liste, sauf si l'operateur a remonte manuellement."""
        if self._journal_autoscroll:
            self._scroll_journal_to_bottom()
        else:
            self._journal_pending_new_entries += 1
            self._refresh_journal_new_entries_badge()

    def _scroll_journal_to_bottom(self) -> None:
        """Descend le Journal tout en bas et efface le compteur de nouveautés."""
        scrollbar = self.journal_scroll_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        self._journal_pending_new_entries = 0
        self.journal_new_entries_badge.hide()

    def _handle_journal_scroll_changed(self, value: int) -> None:
        """Détecte si l'opérateur suit le direct ou a remonté le Journal."""
        scrollbar = self.journal_scroll_area.verticalScrollBar()
        at_bottom = value >= scrollbar.maximum() - self.JOURNAL_AUTOSCROLL_TOLERANCE_PIXELS
        self._journal_autoscroll = at_bottom
        if at_bottom:
            self._journal_pending_new_entries = 0
            self.journal_new_entries_badge.hide()

    def _refresh_journal_new_entries_badge(self) -> None:
        """Affiche le nombre de nouvelles entrées arrivées hors de vue."""
        count = self._journal_pending_new_entries
        if count <= 0:
            self.journal_new_entries_badge.hide()
            return

        label = "1 nouvelle entrée" if count == 1 else f"{count} nouvelles entrées"
        self.journal_new_entries_badge.setText(label)
        self.journal_new_entries_badge.show()

    def set_status_badge(
        self,
        key: str,
        text: str,
        color: str,
        active: bool = True,
    ) -> None:
        """Met à jour une ligne fixe de la zone Messages ; un changement d'état est mis en évidence."""
        badge = self.status_badges.get(key)
        if badge is None:
            return

        # Texte français d'origine (le texte affiché peut être traduit).
        previous_text = source_text(badge)
        if text != previous_text:
            badge.setText(text)
            time_label = self.status_times.get(key)
            if time_label is not None:
                time_label.setText(QTime.currentTime().toString("HH:mm:ss"))

        # Une valeur qui bouge (47,3 → 47,4 °C) n'est pas un changement d'état :
        # la ligne n'est mise en évidence que si l'état, sans ses chiffres, change.
        signature = (color, active, self._MESSAGE_NUMBER_PATTERN.sub("#", text))
        previous_signature = self.status_signatures.get(key)
        self.status_signatures[key] = signature
        if previous_text and previous_signature is not None and signature != previous_signature:
            self._highlight_status_row(key, color if active else Colors.STATE_UNAVAILABLE)

        # Feuille de style refaite seulement si la couleur ou l'état a changé.
        style_unchanged = (
            self.status_colors.get(key) == color
            and self.status_active.get(key) == active
        )
        self.status_colors[key] = color
        self.status_active[key] = active
        if style_unchanged:
            return

        dot = self.status_dots.get(key)
        if dot is not None:
            dot_color = color if active else Colors.STATE_UNAVAILABLE
            dot.setStyleSheet(
                f"color: {dot_color}; font-size: 10px; border: none;"
            )
        # Frein mécanique serré, ventilateur en marche : le point clignote tant que l'état dure.
        blink_color = self.MESSAGE_BLINK_WHILE.get(key)
        if active and blink_color is not None and color == getattr(Colors, blink_color):
            self._persistent_blink_keys.add(key)
            self._blinking_dots[key] = color
        elif key in self._persistent_blink_keys:
            self._persistent_blink_keys.discard(key)
            timer = self.status_highlight_timers.get(key)
            if timer is None or not timer.isActive():
                self._blinking_dots.pop(key, None)
        self._update_dot_blink_timer()

        text_color = Colors.DARK_TEXT if active else Colors.DARK_SUBTITLE

        badge.setStyleSheet(
            f"""
            background-color: transparent;
            border: none;
            color: {text_color};
            font-size: 10px;
            font-weight: 650;
            padding: 0;
            """
        )

    def _highlight_status_row(self, key: str, color: str) -> None:
        """Changement d'état : le point de la ligne clignote quelques secondes, sans fond."""
        timer = self.status_highlight_timers.get(key)
        if key not in self.status_dots or timer is None:
            return
        self._blinking_dots[key] = color
        timer.start(self.MESSAGE_HIGHLIGHT_MS)
        self._update_dot_blink_timer()

    def _clear_status_highlight(self, key: str) -> None:
        """Fin de la mise en évidence : le point redevient fixe (sauf état qui clignote)."""
        timer = self.status_highlight_timers.get(key)
        if timer is not None:
            timer.stop()
        if key in self._persistent_blink_keys:
            return
        if self._blinking_dots.pop(key, None) is not None:
            self._restore_status_dot(key)
        self._update_dot_blink_timer()

    def _restore_status_dot(self, key: str) -> None:
        """Point fixe, à la couleur de l'état de sa ligne."""
        dot = self.status_dots.get(key)
        if dot is None:
            return
        color = self.status_colors.get(key, Colors.STATE_UNAVAILABLE)
        dot_color = color if self.status_active.get(key) else Colors.STATE_UNAVAILABLE
        dot.setStyleSheet(f"color: {dot_color}; font-size: 10px; border: none;")

    def _update_dot_blink_timer(self) -> None:
        """La minuterie des points ne tourne que si un point clignote."""
        if self._blinking_dots and not self._dot_blink_timer.isActive():
            self._dot_blink_visible = True
            self._dot_blink_timer.start()
        elif not self._blinking_dots and self._dot_blink_timer.isActive():
            self._dot_blink_timer.stop()

    def _toggle_message_dots(self) -> None:
        """Allume / éteint les points qui clignotent, au rythme des pastilles du bandeau."""
        self._dot_blink_visible = not self._dot_blink_visible
        for key, color in self._blinking_dots.items():
            dot = self.status_dots.get(key)
            if dot is not None:
                shown = color if self._dot_blink_visible else rgba(color, 40)
                dot.setStyleSheet(f"color: {shown}; font-size: 10px; border: none;")

    def clear_log_messages(self) -> None:
        """Vide le Journal système et réactive le défilement automatique."""
        for row_widget in self.log_items:
            self.log_rows_layout.removeWidget(row_widget)
            row_widget.deleteLater()

        self.log_items.clear()
        self._last_log_message = None
        self._last_log_repeat_count = 1
        self._last_log_message_label = None
        self._journal_autoscroll = True
        self._journal_pending_new_entries = 0
        self.journal_new_entries_badge.hide()

    def clear_messages_panel(self) -> None:
        """Remet la zone Messages a « inconnu » sans modifier le Journal."""
        self._persistent_blink_keys.clear()
        for key in self.status_rows:
            self._clear_status_highlight(key)
        self.status_signatures.clear()

        for time_label in self.status_times.values():
            time_label.setText("")

        for dot in self.status_dots.values():
            dot.setStyleSheet(
                f"color: {Colors.STATE_UNAVAILABLE}; font-size: 10px; border: none;"
            )

        for key in self.status_badges:
            self.status_colors[key] = Colors.STATE_UNAVAILABLE
            self.status_active[key] = False

        for badge in self.status_badges.values():
            badge.setText("")
            badge.setStyleSheet(
                f"""
                background-color: transparent;
                border: none;
                color: {Colors.DARK_SUBTITLE};
                font-size: 10px;
                font-weight: 650;
                padding: 0;
                """
            )

    def set_command_controls_enabled(self, enabled: bool) -> None:
        """Active ou grise les champs et boutons de « Commande du banc »."""
        self.speed_spin.setEnabled(enabled)
        self.slope_spin.setEnabled(enabled)
        self.apply_button.setEnabled(enabled)
        self.clear_command_button.setEnabled(enabled)

    def _build_visible_signals_panel(self) -> QFrame:
        """Panneau « Signaux visibles » : fenêtre de temps et cases par graphe."""
        panel = QFrame()
        panel.setObjectName("SignalsPanel")
        panel.setFixedWidth(self.SIGNALS_PANEL_WIDTH)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 6, 8)
        layout.setSpacing(2)

        title = QLabel("Signaux visibles")
        title.setObjectName("SignalsTitle")
        layout.addWidget(title)

        window_row = QWidget()
        window_row.setObjectName("SignalsWindowRow")
        window_row.setFixedHeight(28)
        window_layout = QHBoxLayout(window_row)
        window_layout.setContentsMargins(4, 0, 0, 2)
        window_layout.setSpacing(4)

        window_label = QLabel("Fenêtre")
        window_label.setObjectName("SignalsWindowLabel")

        self.graph_window_combo = QComboBox()
        self.graph_window_combo.setObjectName("GraphWindowCombo")
        self.graph_window_combo.setFixedSize(80, 24)
        self.graph_window_combo.setCursor(Qt.PointingHandCursor)
        self.graph_window_combo.setToolTip(
            "Durée affichée sur les deux graphes de la Supervision"
        )
        for label, seconds in self.GRAPH_WINDOW_OPTIONS:
            self.graph_window_combo.addItem(label, seconds)

        default_index = self.graph_window_combo.findData(self.graph_window_seconds)
        self.graph_window_combo.setCurrentIndex(max(0, default_index))
        self.graph_window_combo.currentIndexChanged.connect(
            self._handle_graph_window_changed
        )

        window_layout.addWidget(window_label)
        window_layout.addStretch(1)
        window_layout.addWidget(self.graph_window_combo)
        layout.addWidget(window_row)

        separator = QFrame()
        separator.setObjectName("SignalsWindowSeparator")
        separator.setFixedHeight(1)
        layout.addWidget(separator)

        self.signal_checkboxes: dict[str, QCheckBox] = {}
        # Widgets de chaque groupe : seuls ceux de l'onglet affiché restent visibles.
        self._signal_group_widgets: dict[str, list[QWidget]] = {}
        for group_title, signals in self.VISIBLE_SIGNAL_GROUPS:
            group_label = QLabel(group_title)
            group_label.setObjectName("SignalsGroupTitle")
            layout.addWidget(group_label)
            group_widgets = self._signal_group_widgets.setdefault(group_title, [])
            group_widgets.append(group_label)

            for key, label in signals:
                row_widget = QWidget()
                row_widget.setObjectName("SignalOptionRow")
                row_widget.setFixedHeight(20)
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(4, 0, 0, 0)
                row_layout.setSpacing(4)

                checkbox = QCheckBox(label)
                checkbox.setCursor(Qt.PointingHandCursor)
                checkbox.setChecked(self.visible_graphs.get(key, True))
                checkbox.toggled.connect(
                    lambda checked, signal_key=key: self._set_signal_visibility(
                        signal_key,
                        checked,
                    )
                )

                swatch = QLabel()
                swatch.setFixedSize(10, 10)
                swatch.setStyleSheet(
                    f"background-color: {self.sensor_colors[key]}; "
                    f"border: 1px solid {Colors.GRAPH_LEGEND_BORDER}; border-radius: 1px;"
                )

                row_layout.addWidget(checkbox, 1)
                row_layout.addWidget(swatch)
                layout.addWidget(row_widget)
                group_widgets.append(row_widget)
                self.signal_checkboxes[key] = checkbox

        layout.addStretch(1)
        return panel

    def _handle_graph_window_changed(self, _index: int) -> None:
        """Applique la fenêtre de temps choisie dans la liste."""
        self.graph_window_seconds = float(self.graph_window_combo.currentData())
        self.freeze_latest_graph_window()
        self.graph_window_changed.emit(self.graph_window_seconds)

    def _build_system_log_panel(self) -> QFrame:
        """Panneau « Journal système » : historique horodaté défilant."""
        panel = QFrame()
        panel.setObjectName("SystemLogPanel")
        panel.setFixedHeight(self.BOTTOM_PANEL_HEIGHT)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 6, 10, 7)
        layout.setSpacing(3)

        title = QLabel("Journal système")
        title.setObjectName("BottomTitle")
        title.setFixedHeight(18)

        clear_button = self._panel_clear_button("Vide le Journal système.")
        clear_button.clicked.connect(self.journal_clear_requested.emit)

        separator = QFrame()
        separator.setObjectName("PanelSeparator")
        separator.setFixedHeight(1)

        # Badge « nouvelles entrées » quand l'opérateur a remonté le Journal.
        self.journal_new_entries_badge = QPushButton("")
        self.journal_new_entries_badge.setObjectName("JournalNewEntriesBadge")
        self.journal_new_entries_badge.setCursor(Qt.PointingHandCursor)
        self.journal_new_entries_badge.setFixedHeight(16)
        self.journal_new_entries_badge.clicked.connect(self._scroll_journal_to_bottom)
        self.journal_new_entries_badge.hide()

        self.log_rows_layout = QVBoxLayout()
        self.log_rows_layout.setContentsMargins(0, 0, 0, 0)
        self.log_rows_layout.setSpacing(0)
        self.log_rows_layout.addStretch(1)

        log_rows_container = QWidget()
        log_rows_container.setObjectName("JournalRowsContainer")
        log_rows_container.setLayout(self.log_rows_layout)

        self.journal_scroll_area = QScrollArea()
        self.journal_scroll_area.setObjectName("JournalScrollArea")
        self.journal_scroll_area.setWidgetResizable(True)
        self.journal_scroll_area.setFrameShape(QFrame.NoFrame)
        self.journal_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.journal_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.journal_scroll_area.setWidget(log_rows_container)
        self.journal_scroll_area.verticalScrollBar().valueChanged.connect(
            self._handle_journal_scroll_changed
        )

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.journal_new_entries_badge)

        # « Effacer » en bas à droite du panneau.
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch(1)
        footer.addWidget(clear_button)

        layout.addLayout(header)
        layout.addWidget(separator)
        layout.addWidget(self.journal_scroll_area, 1)
        layout.addLayout(footer)

        return panel

    def _panel_clear_button(self, tooltip: str) -> QPushButton:
        """Petit bouton « Effacer » rangé en bas à droite d'un panneau du bas."""
        button = QPushButton("Effacer")
        button.setObjectName("PanelClearButton")
        button.setFixedSize(62, 18)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(tooltip)
        return button

    def _build_log_row(
        self,
        time_text: str,
        message: str,
        level: str,
    ) -> tuple[QWidget, QLabel]:
        """Ligne du Journal : icône du niveau, heure et message."""
        icon_name, color = self.JOURNAL_LEVEL_STYLES.get(
            level, self.JOURNAL_LEVEL_STYLES["information"]
        )

        row_widget = QWidget()
        row_widget.setObjectName("TimelineLogRow")

        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 1, 0, 1)
        row.setSpacing(5)

        marker = QWidget()
        marker.setObjectName("TimelineMarker")
        marker.setFixedWidth(16)
        marker_layout = QVBoxLayout(marker)
        marker_layout.setContentsMargins(0, 0, 0, 0)
        marker_layout.setSpacing(0)
        marker_layout.setAlignment(Qt.AlignHCenter)

        top_line = QFrame()
        top_line.setObjectName("TimelineLine")
        top_line.setFixedSize(1, 2)

        icon_label = QLabel()
        icon_label.setObjectName("LogEventIcon")
        icon_label.setFixedSize(12, 12)
        icon_label.setPixmap(qta.icon(icon_name, color=color).pixmap(12, 12))
        icon_label.setAlignment(Qt.AlignCenter)

        bottom_line = QFrame()
        bottom_line.setObjectName("TimelineLine")
        bottom_line.setFixedSize(1, 2)

        marker_layout.addWidget(top_line, 0, Qt.AlignHCenter)
        marker_layout.addWidget(icon_label, 0, Qt.AlignHCenter)
        marker_layout.addWidget(bottom_line, 0, Qt.AlignHCenter)

        time_label = QLabel(time_text)
        time_label.setObjectName("LogTime")
        time_label.setFixedWidth(54)

        # Texte complet, jamais tronqué (valeur et limite doivent rester lisibles).
        message_label = QLabel(message)
        message_label.setObjectName("LogMessage")
        message_label.setWordWrap(True)
        message_label.setStyleSheet(
            f"""
            color: {color};
            font-size: 9px;
            font-weight: 650;
            border: none;
            """
        )

        row.addWidget(marker, 0, Qt.AlignTop)
        row.addWidget(time_label, 0, Qt.AlignTop)
        row.addWidget(message_label, 1)

        return row_widget, message_label

    def _build_command_panel(self) -> QFrame:
        """Panneau « Commande du banc » : consignes vitesse et pente."""
        panel = QFrame()
        panel.setObjectName("CommandPanel")
        panel.setFixedHeight(self.BOTTOM_PANEL_HEIGHT)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 6, 10, 7)
        layout.setSpacing(3)

        title = QLabel("Commande du banc")
        title.setObjectName("BottomTitle")
        title.setFixedHeight(18)

        title_icon = QLabel()
        title_icon.setFixedSize(16, 18)
        title_icon.setPixmap(qta.icon("fa5s.sliders-h", color=Colors.DARK_CYAN).pixmap(14, 14))
        title_icon.setAlignment(Qt.AlignCenter)
        header = QHBoxLayout()
        header.setSpacing(6)
        header.addWidget(title_icon)
        header.addWidget(title, 1)

        separator = QFrame()
        separator.setObjectName("PanelSeparator")
        separator.setFixedHeight(1)

        # Deux lignes compactes : vitesse au-dessus de la pente, champs alignés.
        form_layout = QGridLayout()
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setHorizontalSpacing(8)
        form_layout.setVerticalSpacing(14)

        speed_label = QLabel("Consigne vitesse (km/h)")
        speed_label.setObjectName("FormLabel")
        speed_icon = QLabel()
        speed_icon.setFixedSize(16, 18)
        speed_icon.setPixmap(qta.icon("fa5s.tachometer-alt", color=Colors.DARK_CYAN).pixmap(14, 14))
        speed_icon.setAlignment(Qt.AlignCenter)

        # Pas de 0,5 km/h et de 0,1 % : la pente tenable du prototype est sous 1 %.
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setObjectName("CommandSpin")
        self.speed_spin.setDecimals(1)
        self.speed_spin.setSingleStep(SPEED_STEP_KMH)
        self.speed_spin.setRange(0, MAX_SPEED_KMH)
        speed_label.setBuddy(self.speed_spin)

        slope_label = QLabel("Pente (%)")
        slope_label.setObjectName("FormLabel")
        slope_icon = QLabel()
        slope_icon.setFixedSize(16, 18)
        slope_icon.setPixmap(qta.icon("fa5s.mountain", color=Colors.DARK_CYAN).pixmap(14, 14))
        slope_icon.setAlignment(Qt.AlignCenter)

        self.slope_spin = QDoubleSpinBox()
        self.slope_spin.setObjectName("CommandSpin")
        self.slope_spin.setDecimals(1)
        self.slope_spin.setSingleStep(SLOPE_STEP_PERCENT)
        self.slope_spin.setRange(0, MAX_SLOPE_PERCENT)
        slope_label.setBuddy(self.slope_spin)

        form_layout.addWidget(speed_icon, 0, 0)
        form_layout.addWidget(speed_label, 0, 1)
        form_layout.addWidget(self.speed_spin, 0, 2)
        form_layout.addWidget(slope_icon, 1, 0)
        form_layout.addWidget(slope_label, 1, 1)
        form_layout.addWidget(self.slope_spin, 1, 2)
        form_layout.setColumnStretch(1, 1)
        form_layout.setColumnStretch(2, 1)

        # Boutons étroits, centrés, avec un écart entre eux.
        actions_row = QHBoxLayout()
        actions_row.setSpacing(self.COMMAND_BUTTON_GAP)

        self.apply_button = QPushButton("Appliquer")
        self.apply_button.setObjectName("ApplyButton")
        self.apply_button.setFixedSize(self.COMMAND_BUTTON_WIDTH, 28)
        self.apply_button.clicked.connect(self._emit_apply_command)

        self.clear_command_button = QPushButton("Effacer")
        self.clear_command_button.setObjectName("ClearButton")
        self.clear_command_button.setFixedSize(self.COMMAND_BUTTON_WIDTH, 28)
        self.clear_command_button.clicked.connect(self._emit_clear_command)

        actions_row.addStretch(1)
        actions_row.addWidget(self.clear_command_button)
        actions_row.addWidget(self.apply_button)
        actions_row.addStretch(1)

        # Une seule réserve d'espace avant les boutons ; les consignes restent groupées.
        layout.addLayout(header)
        layout.addWidget(separator)
        layout.addSpacing(6)
        layout.addLayout(form_layout)
        layout.addStretch(1)
        layout.addLayout(actions_row)

        self.set_command_limits(MAX_SPEED_KMH, MAX_SLOPE_PERCENT)

        return panel

    def set_command_limits(self, max_speed: float, max_slope: float) -> None:
        """Bornes des consignes : plages réglées dans Paramètres, jamais au-dessus du protocole."""
        max_speed = max(0.0, min(float(max_speed), float(MAX_SPEED_KMH)))
        max_slope = max(0.0, min(float(max_slope), float(MAX_SLOPE_PERCENT)))
        self.speed_spin.setRange(0, max_speed)
        self.slope_spin.setRange(0, max_slope)
        speed_text = format_decimal_fr(max_speed, 0 if max_speed.is_integer() else 1)
        slope_text = format_decimal_fr(max_slope, 0 if max_slope.is_integer() else 1)
        tooltip = (
            f"Plages réglées : 0 à {speed_text} km/h  ·  0 à {slope_text} %\n"
            "Maxi réglés dans Paramètres > Plages des cartes (V_MAX, P_MAX).\n"
            f"Maxi du protocole : {MAX_SPEED_KMH} km/h et {MAX_SLOPE_PERCENT} %."
        )
        for widget in (self.speed_spin, self.slope_spin):
            widget.setToolTip(tooltip)

    def _build_messages_panel(self) -> QFrame:
        """Panneau « Messages » : lignes d'état fixes sur deux colonnes (liaison, freins, température...)."""
        panel = QFrame()
        panel.setObjectName("MessagesPanel")
        panel.setFixedHeight(self.BOTTOM_PANEL_HEIGHT)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 6, 10, 7)
        layout.setSpacing(3)

        title = QLabel("Messages")
        title.setObjectName("BottomTitle")
        title.setFixedHeight(18)

        clear_button = self._panel_clear_button(
            "Remet les lignes à « inconnu » jusqu'à la prochaine trame."
        )
        clear_button.clicked.connect(self.messages_clear_requested.emit)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        header.addWidget(title)
        header.addStretch(1)

        separator = QFrame()
        separator.setObjectName("PanelSeparator")
        separator.setFixedHeight(1)

        # Deux colonnes, remplies de haut en bas : liaisons à gauche, banc à droite.
        self.status_rows_layout = QGridLayout()
        self.status_rows_layout.setContentsMargins(0, 2, 0, 0)
        self.status_rows_layout.setHorizontalSpacing(10)
        self.status_rows_layout.setVerticalSpacing(2)
        rows_per_column = ceil(len(self.MESSAGE_ROW_KEYS) / self.MESSAGE_COLUMNS)
        for index, key in enumerate(self.MESSAGE_ROW_KEYS):
            self.status_rows_layout.addWidget(
                self._build_status_row(key),
                index % rows_per_column,
                index // rows_per_column,
            )
        for column in range(self.MESSAGE_COLUMNS):
            self.status_rows_layout.setColumnStretch(column, 1)

        # « Effacer » tout en bas à droite : posé dans le coin du panneau, sous la case libre
        # de la dernière colonne (le panneau garde sa hauteur) ; sinon sur une ligne à part.
        footer = None
        if len(self.MESSAGE_ROW_KEYS) < rows_per_column * self.MESSAGE_COLUMNS:
            self._messages_clear_pin = _BottomRightPin(panel, clear_button)
        else:
            footer = QHBoxLayout()
            footer.setContentsMargins(0, 0, 0, 0)
            footer.addStretch(1)
            footer.addWidget(clear_button)

        layout.addLayout(header)
        layout.addWidget(separator)
        layout.addLayout(self.status_rows_layout)
        layout.addStretch(1)
        if footer is not None:
            layout.addLayout(footer)

        self.clear_messages_panel()

        return panel

    def _build_status_row(self, key: str) -> QWidget:
        """Ligne de Messages : point coloré, heure et texte tronqué si besoin."""
        row_widget = QFrame()
        row_widget.setObjectName("MessageRow")
        row_widget.setFixedHeight(self.MESSAGE_ROW_HEIGHT)
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(5, 0, 5, 0)
        row.setSpacing(5)

        dot = QLabel("•")

        time_label = QLabel()
        time_label.setObjectName("LogTime")
        time_label.setFixedWidth(44)

        # Texte tronqué avec « … » si trop long, complet en infobulle.
        message_label = ElidedLabel()
        message_label.setObjectName("LogMessage")

        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda key=key: self._clear_status_highlight(key))

        self.status_rows[key] = row_widget
        self.status_highlight_timers[key] = timer
        self.status_dots[key] = dot
        self.status_times[key] = time_label
        self.status_badges[key] = message_label

        row.addWidget(dot)
        row.addWidget(time_label)
        row.addWidget(message_label, 1)

        return row_widget

    def reset_command_values(self) -> None:
        """Remet les consignes à leur valeur de départ."""
        self.speed_spin.setValue(0)
        self.slope_spin.setValue(0)

    def _emit_apply_command(self) -> None:
        """Demande l'envoi des consignes au prototype."""
        self.apply_requested.emit(
            self.speed_spin.value(),
            self.slope_spin.value(),
        )

    def _emit_clear_command(self) -> None:
        """Remet les consignes à zéro et prévient la fenêtre principale."""
        self.reset_command_values()
        self.clear_requested.emit()
