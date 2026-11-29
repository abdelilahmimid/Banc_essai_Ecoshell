"""Export CSV : choix des mesures et de la plage de temps à enregistrer."""

from collections.abc import Callable

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
)

from communication.protocol import CSV_KEY_TO_COLUMN
from interface.theme import (
    CHECK_ICON_PATH,
    RADIO_CHECKED_PATH,
    RADIO_UNCHECKED_PATH,
    Colors,
    Spacing,
    spin_buttons_style,
)

# Ordre des colonnes CSV = ordre du protocole.
CSV_COLUMN_ORDER = tuple(CSV_KEY_TO_COLUMN.values())

CSV_COLUMN_OPTIONS = (
    ("torque", "Couple : TOR"),
    ("speed", "Vitesse : SPD"),
    ("bat_volt", "Batterie voltage"),
    ("bat_curr", "Batterie courant"),
    ("mot_volt", "Moteur voltage"),
    ("mot_curr", "Moteur courant"),
    ("temp", "Température"),
    ("elec_power", "Puissance électrique"),
    ("mech_power", "Puissance mécanique"),
    ("efficiency", "Rendement"),
)


class DurationSpinBox(QSpinBox):
    """SpinBox de duree : les fleches ajoutent ou retirent toujours 1 seconde."""

    def __init__(self, maximum_seconds: int, parent=None) -> None:
        super().__init__(parent)
        self.setRange(0, max(0, min(maximum_seconds, 86399)))
        self.setSingleStep(1)
        self.setKeyboardTracking(False)

    def focusInEvent(self, event) -> None:
        """Sélectionne tout le texte à la prise de focus."""
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def textFromValue(self, value: int) -> str:
        """Affiche les secondes au format hh:mm:ss."""
        hours = value // 3600
        minutes = (value % 3600) // 60
        seconds = value % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def valueFromText(self, text: str) -> int:
        """Relit une saisie hh:mm:ss en secondes (inchangée si illisible)."""
        parts = text.strip().split(":")
        if len(parts) != 3:
            return self.value()

        try:
            hours, minutes, seconds = (int(part) for part in parts)
        except ValueError:
            return self.value()

        return max(0, min(hours * 3600 + minutes * 60 + seconds, self.maximum()))


class CsvExportDialog(QDialog):
    """Fenetre sombre de selection, apercu et validation export CSV."""

    ACTION_BUTTON_WIDTH = 118
    ACTION_BUTTON_HEIGHT = 34

    def __init__(
        self,
        default_end_seconds: int = 0,
        current_end_seconds_provider: Callable[[], int] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.group_checkboxes: dict[str, QCheckBox] = {}
        self.default_end_seconds = max(0, min(default_end_seconds, 86399))
        self.current_end_seconds_provider = current_end_seconds_provider

        self.setWindowTitle("Mesures à exporter CSV")
        self.setModal(True)
        self.setFixedSize(520, 455)

        self._build_ui()
        self._apply_style()
        self._update_time_fields_state()

        self.time_limit_timer = QTimer(self)
        self.time_limit_timer.setInterval(500)
        self.time_limit_timer.timeout.connect(self._refresh_dynamic_time_limit)
        if self.current_end_seconds_provider is not None:
            self.time_limit_timer.start()

    def selected_groups(self) -> list[str]:
        """Retourne les colonnes cochees par l'utilisateur."""
        return [
            column_key
            for column_key, checkbox in self.group_checkboxes.items()
            if checkbox.isChecked()
        ]

    def selected_time_range(self) -> tuple[int, int] | None:
        """Retourne la plage en secondes, ou None pour toutes les données."""
        if not self.range_radio.isChecked():
            return None

        return (
            self.from_time_edit.value(),
            self.to_time_edit.value(),
        )

    def _validate_selection(self) -> bool:
        """Contrôles communs avant export : sélection non vide, plage valide."""
        if not self.selected_groups():
            QMessageBox.warning(
                self,
                "Sélection vide",
                "Sélectionnez au moins une mesure à exporter.",
            )
            return False

        if (
            self.range_radio.isChecked()
            and self.from_time_edit.value() > self.to_time_edit.value()
        ):
            QMessageBox.warning(
                self,
                "Plage invalide",
                "La valeur 'De' doit etre inferieure ou egale a la valeur 'A'.",
            )
            return False

        return True

    def accept(self) -> None:
        """Ne ferme la fenêtre que si la sélection et la plage sont valides."""
        if self._validate_selection():
            super().accept()

    def _build_ui(self) -> None:
        """Construit les cases des mesures, le choix de plage et les champs De/À."""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(18, 14, 18, 14)
        root_layout.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)

        title_icon = QLabel()
        title_icon.setPixmap(
            qta.icon("fa5s.file-csv", color=Colors.DARK_CYAN).pixmap(20, 20)
        )

        title = QLabel("Mesures à exporter CSV")
        title.setObjectName("DialogTitle")

        title_row.addWidget(title_icon)
        title_row.addWidget(title)
        title_row.addStretch(1)
        root_layout.addLayout(title_row)
        root_layout.addWidget(self._horizontal_separator())

        selection_title = QLabel("Sélectionner les mesures à exporter")
        selection_title.setObjectName("FieldTitle")
        root_layout.addWidget(selection_title)

        list_panel = QFrame()
        list_panel.setObjectName("SimpleSelectionPanel")
        checkbox_grid = QGridLayout(list_panel)
        checkbox_grid.setContentsMargins(12, 6, 12, 6)
        checkbox_grid.setHorizontalSpacing(24)
        checkbox_grid.setVerticalSpacing(2)

        for index, (column_key, text) in enumerate(CSV_COLUMN_OPTIONS):
            checkbox = QCheckBox(text)
            checkbox.setObjectName("ExportCheckBox")
            checkbox.setChecked(True)
            self.group_checkboxes[column_key] = checkbox
            checkbox_grid.addWidget(checkbox, index // 2, index % 2)

        root_layout.addWidget(list_panel)

        options_title = QLabel("Options d'export")
        options_title.setObjectName("FieldTitle")
        root_layout.addWidget(options_title)

        self.all_data_radio = QRadioButton("Exporter toutes les données")
        self.all_data_radio.setObjectName("ExportRadio")
        self.all_data_radio.setChecked(True)
        self.all_data_radio.toggled.connect(self._update_time_fields_state)

        self.range_radio = QRadioButton("Exporter une plage de la durée d'essai")
        self.range_radio.setObjectName("ExportRadio")
        self.range_radio.toggled.connect(self._update_time_fields_state)

        root_layout.addWidget(self.all_data_radio)
        root_layout.addWidget(self.range_radio)

        time_layout = QGridLayout()
        time_layout.setContentsMargins(52, 0, 74, 0)
        time_layout.setHorizontalSpacing(10)
        time_layout.setVerticalSpacing(6)

        from_label = QLabel("De :")
        from_label.setObjectName("TimeLabel")

        self.from_time_edit = DurationSpinBox(self.default_end_seconds)
        self.from_time_edit.setObjectName("TimeEdit")

        to_label = QLabel("À :")
        to_label.setObjectName("TimeLabel")

        self.to_time_edit = DurationSpinBox(self.default_end_seconds)
        self.to_time_edit.setObjectName("TimeEdit")
        self.to_time_edit.setValue(self.default_end_seconds)
        self.from_time_edit.valueChanged.connect(self._sync_time_range)
        self.to_time_edit.valueChanged.connect(self._sync_time_range)

        time_layout.addWidget(from_label, 0, 0)
        time_layout.addWidget(self.from_time_edit, 0, 1)
        time_layout.addWidget(to_label, 1, 0)
        time_layout.addWidget(self.to_time_edit, 1, 1)
        time_layout.setColumnStretch(1, 1)
        root_layout.addLayout(time_layout)

        root_layout.addStretch(1)
        root_layout.addLayout(self._build_actions())

    def _build_actions(self) -> QHBoxLayout:
        """Boutons Annuler et Enregistrer."""
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(12)

        cancel_button = QPushButton(
            qta.icon("fa5s.times", color=Colors.DARK_TEXT),
            "Annuler",
        )
        cancel_button.setObjectName("CancelButton")
        cancel_button.setCursor(Qt.PointingHandCursor)
        cancel_button.setFixedSize(
            self.ACTION_BUTTON_WIDTH,
            self.ACTION_BUTTON_HEIGHT,
        )
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton(
            qta.icon("fa5s.save", color=Colors.ON_ACCENT),
            "Enregistrer",
        )
        save_button.setObjectName("PrimaryButton")
        save_button.setCursor(Qt.PointingHandCursor)
        save_button.setFixedSize(
            self.ACTION_BUTTON_WIDTH,
            self.ACTION_BUTTON_HEIGHT,
        )
        save_button.setDefault(True)
        save_button.clicked.connect(self.accept)

        actions_layout.addWidget(cancel_button)
        actions_layout.addStretch(1)
        actions_layout.addWidget(save_button)
        return actions_layout

    def _horizontal_separator(self) -> QFrame:
        """Fine ligne de séparation horizontale."""
        separator = QFrame()
        separator.setObjectName("Separator")
        separator.setFixedHeight(1)
        return separator

    def _update_time_fields_state(self) -> None:
        """Active les champs De/À seulement en mode plage."""
        enabled = self.range_radio.isChecked()
        self.from_time_edit.setEnabled(enabled)
        self.to_time_edit.setEnabled(enabled)

    def _sync_time_range(self) -> None:
        """Empêche « De » de dépasser « À » en corrigeant l'autre champ."""
        if self.from_time_edit.value() > self.to_time_edit.value():
            sender = self.sender()
            if sender is self.from_time_edit:
                self.to_time_edit.setValue(self.from_time_edit.value())
            else:
                self.from_time_edit.setValue(self.to_time_edit.value())

    def _refresh_dynamic_time_limit(self) -> None:
        """Repousse la borne maximale pendant que l'essai continue."""
        if self.current_end_seconds_provider is None:
            return

        try:
            current_end_seconds = int(self.current_end_seconds_provider())
        except (TypeError, ValueError):
            return

        current_end_seconds = max(0, min(current_end_seconds, 86399))
        old_maximum = self.to_time_edit.maximum()
        if current_end_seconds <= old_maximum:
            return

        to_was_at_end = self.to_time_edit.value() == old_maximum
        self.from_time_edit.setMaximum(current_end_seconds)
        self.to_time_edit.setMaximum(current_end_seconds)

        if to_was_at_end:
            self.to_time_edit.setValue(current_end_seconds)

    def _apply_style(self) -> None:
        """Applique la feuille de style de la fenêtre."""
        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: {Colors.DARK_PANEL};
                color: {Colors.DARK_TEXT};
            }}

            #Separator {{
                background-color: {Colors.DARK_BORDER_SOFT};
                border: none;
            }}

            #DialogTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 18px;
                font-weight: 850;
            }}

            #SimpleSelectionPanel {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_PANEL}
                );
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: {Spacing.RADIUS}px;
            }}

            #FieldTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 12px;
                font-weight: 850;
                border: none;
            }}

            #TimeEdit {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 6px;
                min-height: 30px;
                padding: 0 26px 0 8px;
                color: {Colors.DARK_TEXT};
                font-size: 12px;
            }}

            #ExportCheckBox,
            #ExportRadio {{
                color: {Colors.DARK_TEXT};
                font-size: 12px;
                spacing: 9px;
                min-height: 23px;
            }}

            #ExportCheckBox::indicator {{
                width: 18px;
                height: 18px;
                border: 1px solid {Colors.DARK_BORDER};
                background-color: {Colors.DARK_INPUT};
                border-radius: 4px;
            }}

            #ExportCheckBox::indicator:checked {{
                background-color: {Colors.DARK_BLUE};
                border-color: {Colors.DARK_BLUE};
                image: url({CHECK_ICON_PATH.as_posix()});
            }}

            #ExportRadio::indicator {{
                width: 18px;
                height: 18px;
                border: none;
                image: url({RADIO_UNCHECKED_PATH.as_posix()});
            }}

            #ExportRadio::indicator:checked {{
                image: url({RADIO_CHECKED_PATH.as_posix()});
            }}

            #TimeLabel {{
                color: {Colors.DARK_TEXT};
                font-size: 12px;
                font-weight: 850;
            }}

            {spin_buttons_style("#TimeEdit", button_height=14, button_width=22)}

            #TimeEdit:disabled {{
                color: {Colors.DARK_MUTED};
                background-color: {Colors.INPUT_DISABLED_BG};
            }}

            QPushButton {{
                min-height: 34px;
                border-radius: {Spacing.RADIUS}px;
                padding: 0 14px;
                font-size: 12px;
                font-weight: 750;
            }}

            #CancelButton {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                color: {Colors.DARK_TEXT};
            }}

            #CancelButton:hover {{
                background-color: {Colors.DANGER_BUTTON_BG};
                border-color: {Colors.DANGER_BUTTON_BORDER};
                color: {Colors.DANGER_BUTTON_TEXT};
            }}

            #CancelButton:pressed {{
                background-color: {Colors.STOP_BG};
                border: 2px solid {Colors.STOP_TEXT};
                color: {Colors.DANGER_HOVER_TEXT};
                padding-top: 1px;
            }}

            #CancelButton:focus {{
                border: 2px solid {Colors.STOP_TEXT};
            }}

            #PrimaryButton {{
                background-color: {Colors.BLUE};
                border: 1px solid {Colors.BLUE};
                color: {Colors.ON_ACCENT};
            }}

            #PrimaryButton:hover {{
                background-color: {Colors.PRIMARY_BUTTON};
                border-color: {Colors.DARK_CYAN};
            }}

            #PrimaryButton:pressed {{
                background-color: {Colors.PRIMARY_BUTTON_HOVER};
                border: 2px solid {Colors.PRIMARY_BUTTON_HOVER_BORDER};
                padding-top: 1px;
            }}

            #PrimaryButton:focus {{
                border: 2px solid {Colors.PRIMARY_BUTTON_HOVER_BORDER};
            }}

            #PrimaryButton:disabled {{
                background-color: {Colors.DISABLED_BORDER};
                border-color: {Colors.DISABLED_BORDER};
                color: {Colors.DISABLED_TEXT};
            }}
            """
        )
