"""Fenêtre « Connexion à la carte du banc » : port COM et débit, repris de Paramètres."""

from dataclasses import dataclass

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from communication.serial_link import SerialManager
from configuration.settings import SUPPORTED_BAUDRATES
from interface.theme import DROP_DOWN_ARROW_DARK_PATH, Colors, Spacing


@dataclass(frozen=True)
class SerialSettings:
    """Configuration série choisie par l'utilisateur."""

    port: str
    baudrate: int


class CommunicationDialog(QDialog):
    """Fenetre de configuration du port COM Arduino."""

    # Mêmes débits que la vue Paramètres : l'ATmega2560 est instable au-delà de 115200.
    BAUDRATES = SUPPORTED_BAUDRATES
    ACTION_BUTTON_WIDTH = 118
    # « Actualiser les ports » : même libellé que dans Paramètres, bouton plus large.
    REFRESH_BUTTON_WIDTH = 168
    ACTION_BUTTON_HEIGHT = 34

    def __init__(
        self,
        parent=None,
        current_settings: SerialSettings | None = None,
        serial_manager: SerialManager | None = None,
    ) -> None:
        super().__init__(parent)
        self.current_settings = current_settings
        # Réutilise le SerialManager de la fenêtre principale s'il est fourni.
        self.serial_manager = serial_manager or SerialManager()

        self.setWindowTitle("Connexion à la carte du banc")
        self.setModal(True)
        self.setFixedSize(520, 318)

        self.port_refresh_timer = QTimer(self)
        self.port_refresh_timer.setInterval(1000)
        self.port_refresh_timer.timeout.connect(self.refresh_ports)

        self._build_ui()
        self._apply_style()
        self.refresh_ports()
        self._select_current_settings()
        self.port_refresh_timer.start()

    def selected_settings(self) -> SerialSettings:
        """Retourne le port et le débit choisis."""
        return SerialSettings(
            port=self.port_combo.currentData(),
            baudrate=int(self.baudrate_combo.currentText()),
        )

    def refresh_ports(self) -> None:
        """Recharge dynamiquement la liste des ports COM disponibles."""
        if self.port_combo.view().isVisible():
            return

        selected_port = self.port_combo.currentData()
        self.port_combo.clear()
        self.ok_button.setEnabled(False)

        if not self.serial_manager.pyserial_available():
            self.port_combo.addItem(
                qta.icon("fa5s.exclamation-circle", color=Colors.RED),
                "pyserial n'est pas installé",
                None,
            )
            return

        ports = self.serial_manager.list_ports()
        self._update_saved_port_note([device for device, _description in ports])
        if not ports:
            self.port_combo.addItem(
                qta.icon("fa5s.exclamation-circle", color=Colors.ORANGE),
                "Aucun port COM détecté",
                None,
            )
            return

        self.ok_button.setEnabled(True)
        for device, description in ports:
            self.port_combo.addItem(
                qta.icon("fa5s.microchip", color=Colors.BLUE_DARK),
                f"{device} - {description}",
                device,
            )

        selected_index = self.port_combo.findData(selected_port)
        if selected_index >= 0:
            self.port_combo.setCurrentIndex(selected_index)

    def _saved_port(self) -> str:
        """Port enregistré dans Paramètres (vide si aucun)."""
        if self.current_settings is None or not self.current_settings.port:
            return ""
        return str(self.current_settings.port).strip()

    def _update_saved_port_note(self, detected: list[str]) -> None:
        """Port de Paramètres absent de la liste : l'opérateur le voit tout de suite."""
        saved = self._saved_port()
        if not saved:
            text = (
                "Aucun port enregistré dans Paramètres : le port qui répond "
                "sera enregistré comme port par défaut."
            )
            warning = False
        elif saved in detected:
            text = f"Port enregistré dans Paramètres : {saved} (détecté)."
            warning = False
        else:
            text = (
                f"Port enregistré dans Paramètres : {saved}, non détecté. "
                "Branchez la carte puis « Actualiser les ports »."
            )
            warning = True
        self.saved_port_label.setText(text)
        self.saved_port_label.setProperty("warning", warning)
        self.saved_port_label.style().unpolish(self.saved_port_label)
        self.saved_port_label.style().polish(self.saved_port_label)

    def accept(self) -> None:
        """Arrête le rafraîchissement des ports puis valide."""
        self.port_refresh_timer.stop()
        super().accept()

    def reject(self) -> None:
        """Arrête le rafraîchissement des ports puis annule."""
        self.port_refresh_timer.stop()
        super().reject()

    def _build_ui(self) -> None:
        """Construit le titre, l'aide, les listes port/débit et les boutons."""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(20, 14, 20, 14)
        root_layout.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)

        title_icon = QLabel()
        title_icon.setPixmap(
            qta.icon("fa5s.plug", color=Colors.DARK_CYAN).pixmap(20, 20)
        )

        title = QLabel("Connexion à la carte du banc")
        title.setObjectName("DialogTitle")

        title_row.addWidget(title_icon)
        title_row.addWidget(title)
        title_row.addStretch(1)
        root_layout.addLayout(title_row)

        separator = QFrame()
        separator.setObjectName("Separator")
        separator.setFixedHeight(1)
        root_layout.addWidget(separator)

        info_box = QFrame()
        info_box.setObjectName("InfoBox")
        info_layout = QHBoxLayout(info_box)
        info_layout.setContentsMargins(12, 8, 12, 8)
        info_layout.setSpacing(10)

        info_icon = QLabel()
        info_icon.setPixmap(
            qta.icon("fa5s.info-circle", color=Colors.DARK_BLUE).pixmap(16, 16)
        )

        info_text = QLabel(
            "Port et débit repris de Paramètres › Communication et acquisition.\n"
            "Le port qui répond devient le port par défaut de Paramètres."
        )
        info_text.setObjectName("InfoText")

        info_layout.addWidget(info_icon, 0, Qt.AlignTop)
        info_layout.addWidget(info_text, 1)
        root_layout.addWidget(info_box)

        form_layout = QGridLayout()
        form_layout.setContentsMargins(0, 2, 0, 0)
        form_layout.setHorizontalSpacing(14)
        form_layout.setVerticalSpacing(10)

        port_label = QLabel("Port COM :")
        port_label.setObjectName("FormLabel")

        self.port_combo = QComboBox()
        self.port_combo.setObjectName("FormCombo")
        self.port_combo.setCursor(Qt.PointingHandCursor)

        baudrate_label = QLabel("Débit (bauds) :")
        baudrate_label.setObjectName("FormLabel")

        self.baudrate_combo = QComboBox()
        self.baudrate_combo.setObjectName("FormCombo")
        self.baudrate_combo.setCursor(Qt.PointingHandCursor)
        for baudrate in self.BAUDRATES:
            self.baudrate_combo.addItem(str(baudrate))
        self.baudrate_combo.setCurrentText("115200")

        form_layout.addWidget(port_label, 0, 0)
        form_layout.addWidget(self.port_combo, 0, 1)
        form_layout.addWidget(baudrate_label, 1, 0)
        form_layout.addWidget(self.baudrate_combo, 1, 1)
        form_layout.setColumnStretch(1, 1)
        root_layout.addLayout(form_layout)

        # Port de Paramètres : détecté, absent, ou aucun port enregistré.
        self.saved_port_label = QLabel()
        self.saved_port_label.setObjectName("SavedPortNote")
        self.saved_port_label.setWordWrap(True)
        root_layout.addWidget(self.saved_port_label)

        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(12)

        refresh_button = QPushButton(
            qta.icon("fa5s.sync-alt", color=Colors.DARK_BLUE),
            "Actualiser les ports",
        )
        refresh_button.setObjectName("SecondaryButton")
        refresh_button.setCursor(Qt.PointingHandCursor)
        refresh_button.setFixedSize(
            self.REFRESH_BUTTON_WIDTH,
            self.ACTION_BUTTON_HEIGHT,
        )
        refresh_button.clicked.connect(self.refresh_ports)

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

        self.ok_button = QPushButton(
            qta.icon("fa5s.plug", color=Colors.ON_ACCENT),
            "Connecter",
        )
        self.ok_button.setObjectName("PrimaryButton")
        self.ok_button.setCursor(Qt.PointingHandCursor)
        self.ok_button.setFixedSize(
            self.ACTION_BUTTON_WIDTH,
            self.ACTION_BUTTON_HEIGHT,
        )
        self.ok_button.setDefault(True)
        self.ok_button.clicked.connect(self.accept)

        actions_layout.addWidget(refresh_button)
        actions_layout.addStretch(1)
        actions_layout.addWidget(cancel_button)
        actions_layout.addWidget(self.ok_button)
        root_layout.addLayout(actions_layout)

    def _select_current_settings(self) -> None:
        """Présélectionne le port et le débit de la dernière connexion."""
        if self.current_settings is None:
            return

        port_index = self.port_combo.findData(self.current_settings.port)
        if port_index >= 0:
            self.port_combo.setCurrentIndex(port_index)

        baudrate_text = str(self.current_settings.baudrate)
        baudrate_index = self.baudrate_combo.findText(baudrate_text)
        if baudrate_index >= 0:
            self.baudrate_combo.setCurrentIndex(baudrate_index)

    def _apply_style(self) -> None:
        """Applique la feuille de style de la fenêtre."""
        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: {Colors.DARK_PANEL};
                color: {Colors.DARK_TEXT};
            }}

            #DialogTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 18px;
                font-weight: 850;
            }}

            #Separator {{
                background-color: {Colors.DARK_BORDER_SOFT};
                border: none;
            }}

            #InfoBox {{
                background-color: {Colors.INFO_BOX_BG};
                border: 1px solid {Colors.INFO_BOX_BORDER};
                border-radius: {Spacing.RADIUS}px;
            }}

            #InfoText,
            #FormLabel {{
                color: {Colors.DARK_TEXT};
                font-size: 12px;
            }}

            #FormLabel {{
                font-weight: 750;
            }}

            #SavedPortNote {{
                color: {Colors.DARK_SUBTITLE};
                font-size: 11px;
            }}

            #SavedPortNote[warning="true"] {{
                color: {Colors.STATE_WARNING};
            }}

            #FormCombo {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
                min-height: 34px;
                padding: 0 34px 0 10px;
                font-size: 12px;
                color: {Colors.DARK_TEXT};
                selection-background-color: {Colors.DARK_SIDEBAR_SELECTED};
                selection-color: {Colors.SELECTION_TEXT};
            }}

            #FormCombo::drop-down {{
                border: none;
                width: 28px;
            }}

            #FormCombo::down-arrow {{
                image: url({DROP_DOWN_ARROW_DARK_PATH.as_posix()});
                width: 10px;
                height: 6px;
            }}

            QPushButton {{
                min-height: 34px;
                border-radius: {Spacing.RADIUS}px;
                padding: 0 14px;
                font-size: 12px;
                font-weight: 750;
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

            #SecondaryButton {{
                background-color: {Colors.DARK_PANEL_SOFT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                color: {Colors.DARK_TEXT};
            }}

            #SecondaryButton:hover {{
                background-color: {Colors.DARK_SIDEBAR_HOVER};
                border-color: {Colors.DARK_BLUE};
            }}

            #SecondaryButton:pressed {{
                background-color: {Colors.DARK_INPUT};
                border: 2px solid {Colors.DARK_CYAN};
                padding-top: 1px;
            }}

            #SecondaryButton:focus {{
                border: 2px solid {Colors.DARK_CYAN};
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
            """
        )
