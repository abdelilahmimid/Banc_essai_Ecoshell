"""Page Paramètres : réglages du PC et réglages envoyés aux cartes (Mega, par l'USB)."""

from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from communication.mega_config import (
    LIVE_KEYS,
    MEGA_PARAMETERS,
    differences,
    values_from_settings,
)
from communication.serial_link import SerialManager
from configuration.settings import Settings
from interface.pages.settings.sections import ZONE_MEGA, ZONE_PC, SettingsSections
from interface.theme import Colors

from .controls import SettingsControlsMixin
from .history import SettingsHistoryMixin
from .link import SettingsLinkMixin
from .persistence import SettingsPersistenceMixin
from .style import SettingsStyleMixin


class SettingsPage(
    SettingsSections,
    SettingsPersistenceMixin,
    SettingsLinkMixin,
    SettingsControlsMixin,
    SettingsHistoryMixin,
    SettingsStyleMixin,
    QWidget,
):
    """Réglages du PC (settings.json) et réglages envoyés à la Mega (SET_CFG)."""

    settings_applied = Signal(object)
    settings_saved = Signal(object)
    graph_window_restore_requested = Signal(float)
    # Réglages à envoyer à la Mega après « Enregistrer et envoyer » (clé SET_CFG → valeur).
    mega_send_requested = Signal(object)
    # « Lire la Mega » : GET_CFG, puis les valeurs reçues remplissent les champs.
    mega_read_requested = Signal()
    # Commande immédiate des ventilateurs (SET_FAN:AUTO, SET_FAN:1:ON, SET_FAN:2:OFF...).
    fan_command_requested = Signal(str)
    # « Tester la liaison » : PING, délai jusqu'au PONG.
    link_test_requested = Signal()
    # Foncé / Clair choisi : la fenêtre recolore toutes les vues tout de suite.
    theme_change_requested = Signal(str)
    # Français / English choisi : la fenêtre retraduit toutes les vues tout de suite.
    language_change_requested = Signal(str)

    # Champs compacts, alignés juste après leur libellé.
    FIELD_WIDTH = 96
    FIELD_HEIGHT = 22
    # Tableaux serrés (Plages d'affichage, régulation expert) : champs plus bas.
    COMPACT_FIELD_HEIGHT = 20
    UNIT_WIDTH = 58
    # Plages des cartes : l'unité porte aussi le maxi matériel (« km/h ≤ 30 »).
    RANGE_UNIT_WIDTH = 80
    # Plages d'affichage : deux boîtes (min, max) par ligne.
    RANGE_FIELD_WIDTH = 96
    STATE_WIDTH = 88
    # Port et débit un peu plus larges : « Aucun COM » entier à côté de la flèche.
    LINK_FIELD_WIDTH = 112
    SECTION_SPACING = 5
    # Zone Interface (PC) : section_order se lit ligne par ligne sur ce nombre de colonnes
    # (la zone Carte du banc garde toujours une seule colonne).
    COLUMNS = 2
    # Bordure, marges et barre de défilement d'une zone, en plus de ses panneaux.
    ZONE_CHROME = 40
    # Largeur sous laquelle un libellé de réglage se termine par « … ».
    LABEL_MIN_WIDTH = 110
    TITLE_MIN_WIDTH = 140

    def __init__(
        self,
        settings: Settings | None = None,
        settings_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName("SettingsPage")
        self.settings = settings if settings is not None else Settings()
        # None : chemin par defaut, config/settings.json a la racine du projet.
        self.settings_path = settings_path
        self._editors: dict[str, QWidget] = {}
        # Libellé et unité de chaque champ, pour l'historique des réglages.
        self._labels: dict[str, tuple[str, str]] = {}
        # Champs envoyés à la Mega (clé SET_CFG → champ) : pendant un essai, seuls ceux
        # de LIVE_KEYS (régulation, ventilation, limites) restent modifiables.
        self._mega_editors: dict[str, QAbstractSpinBox] = {}
        # État de chaque réglage de la Mega (✓ synchronisé ou valeur dans la Mega).
        self._mega_state_labels: dict[str, QLabel] = {}
        # Texte d'un état de réglage Mega tant que la Mega n'est pas lue (rangée des températures).
        self._mega_idle_texts: dict[str, str] = {}
        self._expert_keys = ("KP", "KI", "RAMPE_CONS", "RAMPE_D")
        # Constantes de calcul de la Mega (prototype, banc, frein) : verrouillées par défaut.
        self._bench_keys = tuple(
            parameter.key
            for parameter in MEGA_PARAMETERS
            if parameter.group in ("prototype", "bench", "brake")
        )
        # Modifications non enregistrées, zone par zone (carte du banc, interface).
        self._dirty_zones = {ZONE_MEGA: False, ZONE_PC: False}
        # Réglages de l'interface appliqués (« Appliquer ») mais pas encore enregistrés.
        self._applied_pc: Settings | None = None
        # Choix direct dans Supervision, sans appliquer les autres champs PC.
        self._session_graph_window: float | None = None
        # Faux tant que la page se construit : les champs ne calculent pas encore l'état.
        self._ready = False
        self._connected = False
        self._running = False
        # Dernière commande de ventilateur envoyée : la Mega l'applique au cycle suivant.
        self._fan_command_time = 0.0
        self._mega_values: dict[str, float] | None = None
        # État de la liaison publié par la fenêtre principale (texte, couleur), sinon None.
        self._link_status: tuple[str, str] | None = None
        self._board_port: str | None = None
        self._serial_manager = SerialManager()
        # Ports COM relus toutes les 2 s tant que la page est affichée (comme « Connecter »).
        self._detected_ports: list[str] = []
        self._port_timer = QTimer(self)
        self._port_timer.setInterval(2000)
        self._port_timer.timeout.connect(self.refresh_ports)

        self._build_ui()
        self._apply_style()
        self._ready = True
        self.load_from(self.settings)
        self.refresh_ports()
        self.refresh_history()
        self.set_board_state(False, False)

    def _build_ui(self) -> None:
        """Deux zones côte à côte, chacune avec ses panneaux et ses boutons en bas.

        Carte du banc (Arduino Mega) : une colonne, dans l'ordre de la chaîne physique.
        Interface (PC) : deux colonnes (une seule si la page est étroite).
        """
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(self.SECTION_SPACING)
        self._zones_layout = outer

        # Construits en premier : les champs y écrivent leur état dès leur création.
        mega_footer = self._build_mega_actions()
        pc_footer = self._build_pc_actions()

        link = self._build_link_section()
        bench = self._build_bench_section()
        ranges = self._build_ranges_section()
        arduino = self._build_arduino_section()
        thresholds = self._build_threshold_section()
        display_ranges = self._build_display_ranges_section()
        recording = self._build_recording_section()
        display = self._build_display_section()
        history = self._build_history_section()

        # Zone 1 : carte du banc. Configuration, puis limites, puis ventilation et régulation.
        self.mega_sections = [bench, ranges, arduino]
        mega_content = QWidget()
        mega_content.setObjectName("SettingsContent")
        mega_column = QVBoxLayout(mega_content)
        mega_column.setContentsMargins(0, 0, 0, 0)
        mega_column.setSpacing(self.SECTION_SPACING)
        for position, section in enumerate(self.mega_sections):
            last = position == len(self.mega_sections) - 1
            mega_column.addWidget(section, 1 if last else 0)
        self.mega_scroll = self._zone_scroll(mega_content)
        self.mega_zone = self._build_zone(
            ZONE_MEGA,
            "fa5s.microchip",
            "Carte du banc · Arduino Mega",
            self.mega_scroll,
            mega_footer,
        )

        # Zone 2 : interface (PC), lue ligne par ligne sur deux colonnes :
        #   Communication et acquisition | Plages d'affichage
        #   Seuils d'alerte              | Enregistrement des essais
        #   Affichage de l'interface     | Historique des réglages
        self.section_order = [
            link,
            display_ranges,
            thresholds,
            recording,
            display,
            history,
        ]
        content = QWidget()
        content.setObjectName("SettingsContent")
        self._columns_layout = QHBoxLayout(content)
        self._columns_layout.setContentsMargins(0, 0, 0, 0)
        self._columns_layout.setSpacing(self.SECTION_SPACING)
        self._column_count = 0
        self._arrange_sections(self.COLUMNS)
        self.scroll = self._zone_scroll(content)
        self.pc_zone = self._build_zone(
            ZONE_PC,
            "fa5s.desktop",
            "Interface · PC",
            self.scroll,
            pc_footer,
        )

        outer.addWidget(self.mega_zone, 1)
        outer.addWidget(self.pc_zone, self.COLUMNS)

    @staticmethod
    def _zone_scroll(content: QWidget) -> QScrollArea:
        """Panneaux d'une zone : ils défilent, les boutons de la zone restent visibles."""
        scroll = QScrollArea()
        scroll.setObjectName("SettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        return scroll

    def _build_zone(
        self, zone: str, icon_name: str, title: str, scroll: QScrollArea, footer: QFrame
    ) -> QFrame:
        """Zone : en-tête (titre, rôle, état), panneaux qui défilent, boutons en bas."""
        frame = QFrame()
        frame.setObjectName("SettingsZone")
        frame.setProperty("zone", zone)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        header = QFrame()
        header.setObjectName("SettingsZoneHeader")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(6, 0, 6, 0)
        header_layout.setSpacing(1)
        title_line = QHBoxLayout()
        title_line.setSpacing(8)
        icon = QLabel()
        icon.setObjectName("ZoneIcon")
        icon.setPixmap(qta.icon(icon_name, color=Colors.DARK_CYAN).pixmap(18, 18))
        icon.setFixedSize(22, 22)
        icon.setAlignment(Qt.AlignCenter)
        title_label = QLabel(title)
        title_label.setObjectName("ZoneTitle")
        title_line.addWidget(icon)
        title_line.addWidget(title_label)
        if zone == ZONE_MEGA:
            title_line.addWidget(self._mega_badge("Envoyé à la Mega"))
            title_line.addStretch(1)
            # Version du firmware, lue à la connexion (commande VERSION).
            self.firmware_label = QLabel("Firmware : non lu")
            self.firmware_label.setObjectName("ZoneNote")
            title_line.addWidget(self.firmware_label)
            note = self.sync_label
        else:
            title_line.addStretch(1)
            note = QLabel(
                "Réglages du PC (settings.json) : ils ne partent jamais à la carte du banc."
            )
            note.setObjectName("ZoneNote")
            note.setWordWrap(True)
        header_layout.addLayout(title_line)
        header_layout.addWidget(note)
        # Même hauteur pour les deux en-têtes : les panneaux commencent à la même ligne.
        header.setMinimumHeight(46)

        layout.addWidget(header)
        layout.addWidget(scroll, 1)
        layout.addWidget(footer)
        return frame

    # --- Colonnes : les panneaux se répartissent selon la largeur de la page ----

    def resizeEvent(self, event) -> None:
        """Recalcule le nombre de colonnes et la forme des boutons d'outils."""
        super().resizeEvent(event)
        self._update_responsive_layout()

    def _update_responsive_layout(self) -> None:
        """Interface en 2 colonnes ; 1 seule si la page est trop étroite pour 1 + 2 colonnes."""
        spacing = self.SECTION_SPACING
        sections = self.mega_sections + self.section_order
        widest = max(section.minimumSizeHint().width() for section in sections)
        # Place de la zone Carte du banc (1 colonne), puis des colonnes de l'Interface.
        available = self.width() - 2 * self.ZONE_CHROME - spacing
        count = 1
        if available >= (1 + self.COLUMNS) * widest + self.COLUMNS * spacing:
            count = self.COLUMNS
        self._arrange_sections(count)
        # Largeur des zones proportionnelle à leur nombre de colonnes.
        self._zones_layout.setStretch(0, 1)
        self._zones_layout.setStretch(1, count)
        self._update_tool_texts()

    def _update_tool_texts(self) -> None:
        """Boutons d'outils : libellé caché si la zone est trop étroite (l'infobulle le rappelle)."""
        for zone, frame in ((ZONE_MEGA, self.mega_zone), (ZONE_PC, self.pc_zone)):
            buttons = self._tool_buttons[zone]
            for button, text in buttons:
                button.setText(text)
            needed = sum(button.sizeHint().width() for button, _text in buttons)
            needed += 6 * (len(buttons) - 1) + 2 * 10 + 2 * 6
            if frame.width() < needed:
                for button, _text in buttons:
                    button.setText("")

    def _arrange_sections(self, count: int) -> None:
        """Répartit les panneaux en colonnes : la 1re ligne dans l'ordre, la suite au plus court."""
        if count == self._column_count:
            return
        self._column_count = count

        while self._columns_layout.count():
            column = self._columns_layout.takeAt(0).layout()
            if column is None:
                continue
            # removeWidget détruit l'élément de mise en page : le panneau se rattache
            # au nouveau, qui suit ensuite ses changements de hauteur (lignes
            # montrées ou cachées). Avec takeAt seul, l'ancien élément restait lié
            # au panneau et la colonne gardait l'ancienne hauteur.
            while column.count():
                widget = column.itemAt(0).widget()
                if widget is not None:
                    column.removeWidget(widget)
                else:
                    column.takeAt(0)
            column.deleteLater()

        if count == self.COLUMNS:
            # Disposition fixe : la colonne i reçoit les panneaux i, i + 2, i + 4.
            groups = [
                list(range(column, len(self.section_order), count))
                for column in range(count)
            ]
        else:
            # Une colonne : la 1re colonne de la disposition à deux, puis la 2e.
            groups = [
                [
                    index
                    for column in range(self.COLUMNS)
                    for index in range(column, len(self.section_order), self.COLUMNS)
                ]
            ]
        for group in groups:
            column = QVBoxLayout()
            column.setSpacing(self.SECTION_SPACING)
            # Le dernier panneau de chaque colonne descend jusqu'en bas : les trois
            # colonnes finissent à la même hauteur, sans trou sous les panneaux.
            for position, index in enumerate(group):
                column.addWidget(
                    self.section_order[index], 1 if position == len(group) - 1 else 0
                )
            self._columns_layout.addLayout(column, 1)

    # --- Panneaux ---------------------------------------------------------------

    # Rangée des températures : (chemin, légende, libellé d'historique, clé Mega ou None,
    # minimum, maximum, pas, décimales, infobulle des champs de l'interface).
    TEMPERATURE_STRIP = (
        (
            "mega.t_ventilation_c",
            "Consigne · °C",
            "Consigne de ventilation",
            "T_CRITIQUE",
            10.0,
            95.0,
            1.0,
            0,
            "",
        ),
    )

    def _update_action_states(self) -> None:
        """Boutons du bas de chaque zone : actifs seulement quand ils ont quelque chose à faire."""
        pc_dirty = self._dirty_zones[ZONE_PC]
        mega_dirty = self._dirty_zones[ZONE_MEGA]
        for button, dirty in (
            (self.discard_button, pc_dirty),
            (self.mega_discard_button, mega_dirty),
        ):
            button.setEnabled(dirty)
            button.setToolTip(
                "Revient aux réglages enregistrés de cette zone."
                if dirty
                else "Aucune modification à annuler."
            )
        self.apply_button.setEnabled(pc_dirty)
        self.apply_button.setToolTip(
            "Applique les réglages de l'interface à la session, sans les enregistrer."
            if pc_dirty
            else "Aucune modification à appliquer."
        )
        self.save_button.setEnabled(pc_dirty)
        self.save_button.setToolTip(
            "Enregistre les réglages de l'interface dans le PC (settings.json)."
            if pc_dirty
            else "Rien à enregistrer : les réglages de l'interface sont enregistrés."
        )

        # À envoyer : carte connectée dont les réglages sont inconnus ou différents du PC
        # (pendant un essai, seuls comptent ceux modifiables en cours d'essai).
        local = values_from_settings(self.settings)
        if self._running:
            local = {key: value for key, value in local.items() if key in LIVE_KEYS}
        to_send = self._connected and (
            self._mega_values is None or bool(differences(local, self._mega_values))
        )
        self.mega_save_button.setEnabled(mega_dirty or to_send)
        if (mega_dirty or to_send) and self._running:
            self.mega_save_button.setToolTip(
                "Essai en cours : régulation, ventilation et limites partent à la Mega\n"
                "et s'appliquent tout de suite ; elles sont enregistrées dans sa mémoire\n"
                "à l'arrêt. Les constantes physiques restent figées jusqu'à la fin de l'essai."
            )
        elif mega_dirty or to_send:
            self.mega_save_button.setToolTip(
                "Enregistre les réglages de la carte du banc dans le PC (settings.json)\n"
                "puis les envoie à la Mega, banc à l'arrêt."
            )
        else:
            self.mega_save_button.setToolTip(
                "Rien à envoyer : les réglages de la carte du banc sont enregistrés"
                + (" et la Mega est synchronisée." if self._connected else ".")
            )

        if not self._connected:
            read_tip = (
                "Carte non connectée : connectez la carte pour lire ses réglages."
            )
        elif self._running:
            read_tip = "Essai en cours : lecture possible banc à l'arrêt."
        else:
            read_tip = "Lit les réglages de la Mega (GET_CFG) et remplit les champs."
        self.read_mega_button.setToolTip(read_tip)

    def set_measured_rate(
        self, hz: float | None, lost_frames: int | None = None
    ) -> None:
        """Fréquence des trames mesurée ; None = carte non connectée.

        lost_frames : trames perdues depuis la connexion d'après le compteur SEQ de la
        Mega ; None si la Mega ne publie pas SEQ.
        """
        if hz is None:
            self.acquisition_label.setText("carte non connectée")
            self.acquisition_label.setStyleSheet("")
            return
        text = f"{hz:.1f}".replace(".", ",") + " Hz mesurés"
        problem = hz <= 0
        if lost_frames is not None:
            text += f" · {lost_frames} trame(s) perdue(s)"
            problem = problem or lost_frames > 0
        self.acquisition_label.setText(text)
        color = Colors.STATE_WARNING if problem else Colors.STATE_NORMAL
        self.acquisition_label.setStyleSheet(f"color: {color}; font-style: normal;")

    def set_link_status(self, text: str, color: str) -> None:
        """État de la liaison, le même que la ligne « Liaison carte » des Messages."""
        self._link_status = (text, color)
        self._refresh_board_label()

    def _refresh_board_label(self) -> None:
        """« Carte du banc » : état publié par la fenêtre, sinon connectée / non connectée."""
        if self._link_status is not None:
            text, color = self._link_status
        elif self._connected:
            port = self._board_port
            text = (
                f"Carte du banc : connectée sur {port}"
                if port
                else "Carte du banc : connectée"
            )
            color = Colors.STATE_NORMAL
        else:
            text, color = "Carte du banc : non connectée", Colors.STATE_UNAVAILABLE
        self.board_label.setText(text)
        self.board_led.setStyleSheet(
            f"background-color: {color}; border-radius: 5px; border: none;"
        )

    def _browse_directory(self, editor: QLineEdit) -> None:
        """Ouvre le sélecteur de dossier et recopie le choix dans le champ."""
        directory = QFileDialog.getExistingDirectory(self, "Dossier CSV", editor.text())
        if directory:
            editor.setText(directory)
