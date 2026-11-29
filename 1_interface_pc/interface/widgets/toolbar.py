"""Barre de commandes : boutons d'essai, export CSV et pastilles d'état."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy

from communication.protocol import FAN_KEYS, FAN_LABELS
from interface.theme import Colors, Spacing, blend_color, rgba
from interface.widgets.components import CommandButton, StatusPill


class ToolbarWidget(QFrame):
    """Barre de commandes horizontale sous le bandeau principal."""

    EMERGENCY_PILL_WIDTH = 120
    FAN_PILL_WIDTH = 105
    CONNECT_BUTTON_WIDTH = 110
    START_BUTTON_WIDTH = 100
    PAUSE_BUTTON_WIDTH = 100
    STOP_BUTTON_WIDTH = 90
    RESET_BUTTON_WIDTH = 110
    EXPORT_BUTTON_WIDTH = 84
    MAIN_COMMAND_GROUP_SPACE = 18
    BUTTON_SPACE = 15
    STATUS_GROUP_RIGHT_OFFSET = 38

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("ToolbarWidget")
        self.setFixedHeight(Spacing.TOOLBAR_HEIGHT)

        self._build_ui()
        self._apply_style()

        self.set_emergency_indicator(None)
        self.set_fan_indicator("FAN_IN", None)
        self.set_fan_indicator("FAN_OUT", None)

    def _build_ui(self) -> None:
        """Crée boutons et pastilles en trois groupes : liaison, commandes, états."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 5, 18, 5)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignVCenter)

        self.connect_button = CommandButton(
            "Connecter",
            "fa5s.link",
            "connect",
            Colors.DARK_TEXT,
            self.CONNECT_BUTTON_WIDTH,
        )
        self.start_button = CommandButton(
            "Démarrer",
            "fa5s.play",
            "start",
            Colors.START_ICON,
            self.START_BUTTON_WIDTH,
        )
        # « Figer » : graphes, enregistrement et durée s'arrêtent ; le banc continue
        # (le firmware garde moteur et frein en PAUSE). Démarrer reprend.
        self.pause_button = CommandButton(
            "Figer",
            "fa5s.pause",
            "pause",
            Colors.DARK_BLUE,
            self.PAUSE_BUTTON_WIDTH,
        )
        self.stop_button = CommandButton(
            "Arrêter",
            "fa5s.stop",
            "stop",
            Colors.STOP_ICON,
            self.STOP_BUTTON_WIDTH,
        )
        self.reset_button = CommandButton(
            "Réinitialiser",
            "fa5s.redo-alt",
            "reset",
            Colors.DARK_TEXT,
            self.RESET_BUTTON_WIDTH,
        )

        self.emergency_button = StatusPill(
            "Frein mécanique",
            icon_name="fa5s.exclamation-triangle",
        )
        # Une pastille par signal de ventilation réellement commandable.
        self.fan_buttons = {
            key: StatusPill(FAN_LABELS[key], icon_name="fa5s.fan")
            for key in FAN_KEYS
        }
        self.emergency_button.setFixedWidth(self.EMERGENCY_PILL_WIDTH)
        for pill in self.fan_buttons.values():
            pill.setFixedWidth(self.FAN_PILL_WIDTH)

        self.connect_button.setToolTip("Connecter la carte de commande")
        self.start_button.setToolTip("Démarrer l'essai, ou reprendre l'enregistrement figé")
        self.pause_button.setToolTip(
            "Figer les graphes, l'enregistrement et la durée : le banc continue "
            "(moteur et frein gardent leur consigne)"
        )
        self.stop_button.setToolTip("Arrêter le banc et terminer l'essai")
        self.reset_button.setToolTip(
            "Remettre l'affichage à zéro (banc à l'arrêt seulement)"
        )

        self.csv_button = CommandButton(
            "Exporter",
            "fa5s.file-csv",
            "nav",
            Colors.DARK_CYAN,
            self.EXPORT_BUTTON_WIDTH,
        )
        self.connection_group = self._button_group(
            "ToolbarConnectionGroup",
            (
                self.connect_button,
                self.csv_button,
            ),
        )
        self.command_group = self._button_group(
            "ToolbarCommandGroup",
            (
                self.start_button,
                self.pause_button,
                self.stop_button,
                self.reset_button,
            ),
        )
        self.status_group = self._button_group(
            "ToolbarStatusGroup",
            (
                self.emergency_button,
                *self.fan_buttons.values(),
            ),
        )
        layout.addWidget(self.connection_group, 0, Qt.AlignLeft)
        layout.addSpacing(self.MAIN_COMMAND_GROUP_SPACE)
        layout.addWidget(self.command_group, 0, Qt.AlignLeft)
        layout.addStretch(1)
        layout.addWidget(self.status_group, 0, Qt.AlignRight)
        layout.addSpacing(self.STATUS_GROUP_RIGHT_OFFSET)

    def _button_group(
        self,
        object_name: str,
        buttons: tuple[QFrame | QPushButton, ...],
    ) -> QFrame:
        """Encadre une série de boutons dans un groupe horizontal."""
        group = QFrame()
        group.setObjectName(object_name)
        group.setFixedHeight(Spacing.PILL_HEIGHT + 8)
        group.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

        group_layout = QHBoxLayout(group)
        group_layout.setContentsMargins(5, 3, 5, 3)
        group_layout.setSpacing(self.BUTTON_SPACE)

        for button in buttons:
            group_layout.addWidget(button)

        return group

    def set_emergency_indicator(
        self,
        active: bool | None,
        blink_visible: bool = True,
    ) -> None:
        """Colore la pastille du frein mécanique : serré, relâché ou inconnu."""
        # Libellé fixe : la couleur porte l'état, l'infobulle le détaille.
        if active is None:
            accent = Colors.STATE_UNAVAILABLE
            is_active = False
            detail = "état inconnu"
        elif active:
            accent = Colors.STATE_ATTENTION
            is_active = True
            detail = "serré"
        else:
            accent = Colors.STATE_OFF
            is_active = True
            detail = "relâché"

        self.emergency_button.setToolTip(
            f"Frein mécanique : {detail}.\n"
            "Contact de position (arbre 2). "
            "L'interface signale, elle ne commande rien."
        )
        self._apply_pill_state(
            self.emergency_button,
            is_active,
            blink_visible,
            accent,
            blink=active is True,
        )

    def set_fan_indicator(
        self,
        fan_key: str,
        active: bool | None,
        blink_visible: bool = True,
    ) -> None:
        """Colore la pastille de ventilation selon la commande du relais."""
        pill = self.fan_buttons.get(fan_key)
        if pill is None:
            # Signal non commandable séparément : rien à afficher.
            return
        label = FAN_LABELS[fan_key]

        # Libellé fixe : la couleur porte l'état ; « inconnu » et « à l'arrêt » diffèrent.
        if active is None:
            accent = Colors.STATE_UNAVAILABLE
            is_active = False
            detail = "état inconnu"
        elif active:
            accent = Colors.STATE_INFO
            is_active = True
            detail = "en marche"
        else:
            accent = Colors.STATE_OFF
            is_active = True
            detail = "à l'arrêt"

        pill.setToolTip(
            f"{label} : {detail}.\n"
            "Commande du relais. Le PCB ne dispose d'aucun retour de rotation : "
            "l'état affiché est la commande, pas la marche effective."
        )
        self._apply_pill_state(
            pill,
            is_active,
            blink_visible,
            accent,
            blink=active is True,
        )

    def _apply_pill_state(
        self,
        pill: StatusPill,
        active: bool,
        blink_visible: bool,
        accent: str,
        blink: bool = False,
    ) -> None:
        """Applique les couleurs d'une pastille, clignotement compris."""
        if not active:
            pill.apply_state(
                background="transparent",
                border=Colors.PILL_IDLE_BORDER,
                text_color=Colors.PILL_IDLE_TEXT,
                led_color=Colors.PILL_IDLE_LED,
            )
            return

        base_background = Colors.DARK_PANEL
        if blink:
            # Seuls l'icône et la teinte du fond battent : texte et bordure restent
            # pleins, la pastille ne s'efface jamais (avant, le texte tombait à 20 %
            # et la pastille disparaissait presque en thème clair à chaque battement).
            # Même logique que le point des Messages, qui seul clignote.
            fill_factor = 0.28 if blink_visible else 0.12
            led_color = accent if blink_visible else blend_color(accent, base_background, 0.35)
            background = blend_color(accent, base_background, fill_factor)
        else:
            led_color = accent
            background = rgba(Colors.DARK_PANEL, 165)

        pill.apply_state(
            background=background,
            border=accent,
            text_color=accent,
            led_color=led_color,
        )

    def _apply_style(self) -> None:
        """Applique la feuille de style de la barre de commandes."""
        self.setStyleSheet(
            f"""
            #ToolbarWidget {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.BAR_GRADIENT_START},
                    stop: 1 {Colors.DARK_BACKGROUND}
                );
                border-bottom: 1px solid {Colors.DARK_BORDER};
            }}

            #ToolbarConnectionGroup,
            #ToolbarCommandGroup,
            #ToolbarStatusGroup {{
                background-color: {rgba(Colors.TOOLBAR_GROUP_BG, 210)};
                border: 1px solid {Colors.TOOLBAR_GROUP_BORDER};
                border-radius: 8px;
            }}

            QPushButton {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_INPUT}
                );
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
                color: {Colors.DARK_TEXT};
                font-size: 11px;
                font-weight: 700;
                padding: 0 4px;
            }}

            QPushButton:hover {{
                background-color: {Colors.DARK_SIDEBAR_HOVER};
                border-color: {Colors.DARK_BLUE};
            }}

            QPushButton[variant="start"] {{
                background-color: {Colors.START_BG};
                border-color: {Colors.START_BORDER};
                color: {Colors.START_TEXT};
            }}

            QPushButton[variant="pause"] {{
                background-color: {Colors.PAUSE_BG};
                border-color: {Colors.DARK_BLUE};
                color: {Colors.PAUSE_TEXT};
            }}

            QPushButton[variant="stop"] {{
                background-color: {Colors.STOP_BG};
                border-color: {Colors.STOP_BORDER};
                color: {Colors.STOP_TEXT};
            }}

            QPushButton[variant="nav"] {{
                background-color: {Colors.PAUSE_BG};
                border-color: {Colors.DARK_BORDER_SOFT};
                color: {Colors.DARK_TEXT};
            }}

            QPushButton:disabled {{
                background-color: {Colors.DISABLED_BG};
                border-color: {Colors.DISABLED_BORDER};
                color: {Colors.DISABLED_TEXT};
            }}
            """
        )
