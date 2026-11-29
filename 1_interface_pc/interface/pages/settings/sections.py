"""Paramètres : construction des panneaux et des lignes de réglage."""

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from communication.mega_config import (
    MEGA_EFFECTS,
    MEGA_PARAMETERS,
    MEGA_PARAMETERS_BY_KEY,
)
from communication.protocol import (
    MEASUREMENT_LABELS,
    MEASUREMENT_UNITS,
)
from configuration.settings import (
    RANGE_FIELD_BY_KEY,
    SUPPORTED_BAUDRATES,
)
from interface.i18n.language import (
    LANGUAGE_EN,
    LANGUAGE_FR,
    LANGUAGE_LABELS,
    source_text,
)
from interface.pages.settings.editors import DecimalSpinBox, FieldLabel, SegmentedChoice
from interface.theme import (
    THEME_DARK,
    THEME_LABELS,
    THEME_LIGHT,
    Colors,
)

HISTORY_ROWS_SHOWN = 6

DISPLAY_RANGE_ROWS = (
    ("BAT_VOLT", 0, 1.0),
    ("BAT_CURR", 1, 0.5),
    ("MOT_VOLT", 0, 1.0),
    ("MOT_CURR", 2, 0.5),
    ("TOR", 1, 0.5),
    ("SPD", 0, 100.0),
    ("TEMP", 0, 5.0),
    ("ELEC_PWR", 0, 50.0),
    ("MECH_PWR", 0, 50.0),
    ("EFF", 0, 5.0),
)

MEGA_PATHS = frozenset(parameter.path for parameter in MEGA_PARAMETERS)

IMMEDIATE_PATHS = frozenset({"display.theme", "display.language"})

ZONE_MEGA = "mega"

ZONE_PC = "pc"

def zone_of(path: str) -> str:
    """Zone d'un réglage « section.champ » : ZONE_MEGA s'il part à la Mega, sinon ZONE_PC."""
    return ZONE_MEGA if path in MEGA_PATHS else ZONE_PC

class SettingsSections:
    """Bloc de méthodes utilisé par SettingsPage sur la même instance.

    Cette composition conserve les signaux et l’état existants pendant
    la réorganisation des fichiers.
    """

    def _build_section(
        self, icon_name: str, title: str, mega: bool = False, help_text: str = ""
    ) -> tuple[QFrame, QGridLayout]:
        """Crée un panneau (icône, titre, « Envoyé à la Mega », aide en infobulle) et retourne sa grille."""
        panel = QFrame()
        panel.setObjectName("SettingsSection")
        panel.setProperty("sectionTitle", title)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 4, 10, 5)
        layout.setSpacing(3)

        header = QHBoxLayout()
        header.setSpacing(8)
        icon = QLabel()
        icon.setObjectName("SectionIcon")
        icon.setPixmap(qta.icon(icon_name, color=Colors.DARK_CYAN).pixmap(16, 16))
        icon.setFixedSize(20, 20)
        icon.setAlignment(Qt.AlignCenter)
        label = FieldLabel(title)
        label.setObjectName("SectionTitle")
        label.setMinimumWidth(self.TITLE_MIN_WIDTH)
        header.addWidget(icon)
        header.addWidget(label)
        header.addStretch(1)
        # Panneau de la carte du banc : la pastille « Envoyé à la Mega » est dans
        # l'en-tête de la zone, une seule fois.
        panel.setProperty("mega", bool(mega))
        if help_text:
            header.addWidget(self._info_icon(help_text))
        layout.addLayout(header)

        separator = QFrame()
        separator.setObjectName("SettingsSeparator")
        separator.setFixedHeight(1)
        layout.addWidget(separator)

        # Libellé, champ, unité, état : le champ suit son libellé, le reste de
        # la largeur part à droite (colonne d'état).
        rows = QGridLayout()
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setHorizontalSpacing(8)
        rows.setVerticalSpacing(2)
        rows.setColumnStretch(3, 1)
        layout.addLayout(rows)
        # Panneau étiré (bas de colonne) : la place en trop reste sous les lignes.
        layout.addStretch(1)
        return panel, rows

    def _info_icon(self, text: str) -> QLabel:
        """Petit « i » : l'explication s'affiche au survol, sans encombrer le panneau."""
        info = QLabel()
        info.setObjectName("SectionInfo")
        info.setPixmap(qta.icon("fa5s.info-circle", color=Colors.DARK_MUTED).pixmap(13, 13))
        info.setFixedSize(18, 18)
        info.setAlignment(Qt.AlignCenter)
        info.setToolTip(text)
        info.setCursor(Qt.WhatsThisCursor)
        return info

    def _build_link_section(self) -> QFrame:
        """Communication et acquisition : port, débit, silences, test de la liaison."""
        panel, rows = self._build_section(
            "fa5s.plug", "Communication et acquisition",
            help_text="Liaison USB entre le PC et la carte du banc : port, débit\n"
                      "et délais au-delà desquels un silence est signalé.",
        )

        self._add_port_row(rows, 0)
        self._add_choice_row(
            rows, 1, "link.baudrate", "Débit",
            [(f"{value}", value) for value in SUPPORTED_BAUDRATES],
            unit="bauds",
            tooltip="L'ATmega2560 devient instable au-delà de 115200 bauds :\n"
                    "les débits supérieurs ne sont volontairement pas proposés.",
        )
        self._editors["link.baudrate"].setFixedWidth(self.LINK_FIELD_WIDTH)
        # Fréquence réellement reçue (et trames perdues si la Mega publie SEQ).
        self.acquisition_label = self._add_readonly_row(
            rows, 2, "Fréquence des trames", "carte non connectée",
        )
        self._add_decimal_row(
            rows, 3, "link.link_silence_seconds", "Silence liaison carte", "s",
            minimum=1.0, maximum=30.0, step=0.5, decimals=1,
            tooltip="Au-delà de ce silence, la liaison PC/carte est signalée.",
        )
        self._add_decimal_row(
            rows, 4, "link.torque_silence_seconds", "Silence couplemètre", "s",
            minimum=0.1, maximum=5.0, step=0.1, decimals=1,
            tooltip="Le DYN-200 est lu par la Mega toutes les 100 ms (RS-485) :\n"
                    "500 ms de silence est déjà une anomalie franche.",
        )
        self._add_decimal_row(
            rows, 5, "link.proto_silence_seconds", "Silence prototype (RS-485)", "s",
            minimum=0.2, maximum=10.0, step=0.1, decimals=1,
            tooltip="La carte du véhicule répond toutes les 100 ms sur le bus RS-485.",
        )

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.refresh_ports_button = self._icon_button(
            "Actualiser les ports", "fa5s.sync-alt", "SettingsNeutralButton"
        )
        self.refresh_ports_button.setToolTip("Relit les ports COM présents sur le PC.")
        self.refresh_ports_button.clicked.connect(self.refresh_ports)
        self.link_test_button = self._icon_button(
            "Tester la liaison", "fa5s.heartbeat", "SettingsNeutralButton"
        )
        self.link_test_button.setToolTip(
            "Envoie PING à la carte et affiche le délai de réponse."
        )
        self.link_test_button.clicked.connect(self._on_link_test)
        buttons.addWidget(self.refresh_ports_button)
        buttons.addWidget(self.link_test_button)
        buttons.addStretch(1)
        rows.addLayout(buttons, 7, 0, 1, 4)

        board = QHBoxLayout()
        board.setSpacing(8)
        self.board_led = QLabel()
        self.board_led.setFixedSize(10, 10)
        self.board_label = QLabel("Carte du banc : non connectée")
        self.board_label.setObjectName("FieldLabel")
        board.addWidget(self.board_led)
        board.addWidget(self.board_label, 1)
        rows.addLayout(board, 8, 0, 1, 4)

        self.link_test_label = QLabel("Test de la liaison : pas encore fait")
        self.link_test_label.setObjectName("FieldReadonly")
        self.link_test_label.setWordWrap(True)
        rows.addWidget(self.link_test_label, 9, 0, 1, 4)
        return panel

    def _build_bench_section(self) -> QFrame:
        """Configuration du banc : les valeurs avec lesquelles l'Arduino calcule."""
        panel, rows = self._build_section(
            "fa5s.cogs", "Configuration du banc", mega=True,
            help_text="La Mega calcule avec ces valeurs la vitesse du rouleau,\n"
                      "l'anticipation du moteur et la commande du frein à hystérésis (pente).\n"
                      "Verrouillées par défaut, modifiables banc à l'arrêt.",
        )

        # Constantes physiques : verrouillées par défaut, comme la régulation de vitesse.
        lock_line = QHBoxLayout()
        lock_line.setSpacing(8)
        lock_note = QLabel("Valeurs de calcul de la Mega : verrouillées par défaut.")
        lock_note.setObjectName("SectionNote")
        self.bench_lock_button = self._icon_button(
            "Déverrouiller", "fa5s.lock", "SettingsNeutralButton"
        )
        self.bench_lock_button.setFixedHeight(22)
        self.bench_lock_button.setCheckable(True)
        self.bench_lock_button.setToolTip(
            "Masse, rayons, rapports, constantes du moteur et du frein.\n"
            "À changer seulement si le prototype ou le banc change, banc à l'arrêt."
        )
        self.bench_lock_button.toggled.connect(self._on_bench_lock_toggled)
        # Le bouton garde la largeur de « Déverrouiller » ; la note passe à la ligne.
        self.bench_lock_button.setMinimumWidth(self.bench_lock_button.sizeHint().width())
        lock_note.setWordWrap(True)
        lock_line.addWidget(lock_note, 1)
        lock_line.addStretch(1)
        lock_line.addWidget(self.bench_lock_button)
        rows.addLayout(lock_line, 0, 0, 1, 4)

        row = 1
        for group, title in (
            ("prototype", "Prototype"),
            ("bench", "Banc"),
            ("brake", "Frein à hystérésis"),
        ):
            self._add_subsection(rows, row, title)
            row += 1
            for parameter in MEGA_PARAMETERS:
                if parameter.group == group:
                    self._add_mega_row(rows, row, parameter)
                    row += 1
        return panel

    def _build_recording_section(self) -> QFrame:
        """Enregistrement des essais : dossier, nom automatique et son aperçu."""
        panel, rows = self._build_section(
            "fa5s.save", "Enregistrement des essais",
            help_text="Dossier et nom proposés par l'export CSV\n(réglages gardés dans le PC).",
        )

        self._add_path_row(rows, 0, "recording.csv_directory", "Dossier CSV")
        self._add_text_row(
            rows, 1, "recording.filename_pattern", "Nom automatique",
            placeholder="essai_%Y-%m-%d_%H-%M-%S",
            tooltip="Codes de date Python : %Y année, %m mois, %d jour,\n"
                    "%H heure, %M minute, %S seconde.",
            wide=True,
        )
        self._add_label(rows, 2, "Aperçu")
        self.filename_preview = QLabel()
        self.filename_preview.setObjectName("FieldReadonly")
        rows.addWidget(self.filename_preview, 2, 1, 1, 3)
        self._editors["recording.filename_pattern"].textChanged.connect(
            self._update_filename_preview
        )
        return panel

    def _build_display_section(self) -> QFrame:
        """Affichage de l'interface : thème clair ou foncé, graphes et cartes."""
        panel, rows = self._build_section(
            "fa5s.adjust", "Affichage de l'interface",
            help_text="Apparence et cadence d'affichage (réglages gardés dans le PC).\n"
                      "Le thème s'applique à toutes les fenêtres : graphes, bandeau,\n"
                      "barre de commandes, barre latérale, pages et dialogues.",
        )

        self._add_label(
            rows, 0, "Thème",
            "Foncé ou clair, pour toutes les fenêtres.\n"
            "Appliqué tout de suite, sans redémarrer, et enregistré.",
        )
        self._labels["display.theme"] = ("Thème", "")
        theme_choice = SegmentedChoice(
            [(THEME_LABELS[THEME_DARK], THEME_DARK), (THEME_LABELS[THEME_LIGHT], THEME_LIGHT)],
            height=self.FIELD_HEIGHT,
        )
        theme_choice.changed.connect(self._on_theme_chosen)
        self._editors["display.theme"] = theme_choice

        theme_line = QHBoxLayout()
        theme_line.setSpacing(8)
        theme_line.addWidget(theme_choice)
        theme_line.addStretch(1)
        rows.addLayout(theme_line, 0, 1, 1, 3)

        self._add_label(
            rows, 1, "Langue",
            "Français ou anglais, pour toutes les fenêtres.\n"
            "Appliquée tout de suite, sans redémarrer, et enregistrée.\n"
            "En anglais, les nombres prennent le point décimal (0.254).",
        )
        self._labels["display.language"] = ("Langue", "")
        language_choice = SegmentedChoice(
            [
                (LANGUAGE_LABELS[LANGUAGE_FR], LANGUAGE_FR),
                (LANGUAGE_LABELS[LANGUAGE_EN], LANGUAGE_EN),
            ],
            height=self.FIELD_HEIGHT,
        )
        language_choice.changed.connect(self._on_language_chosen)
        self._editors["display.language"] = language_choice
        language_line = QHBoxLayout()
        language_line.setSpacing(8)
        language_line.addWidget(language_choice)
        language_line.addStretch(1)
        rows.addLayout(language_line, 1, 1, 1, 3)

        self.theme_note = QLabel("Thème et langue : appliqués tout de suite à toutes les fenêtres.")
        self.theme_note.setObjectName("SectionNote")
        self.theme_note.setWordWrap(True)
        rows.addWidget(self.theme_note, 2, 0, 1, 4)

        self._add_decimal_row(
            rows, 3, "recording.graph_window_seconds", "Fenêtre de graphe", "s",
            minimum=10.0, maximum=1800.0, step=10.0, decimals=0,
            tooltip="Largeur de la fenêtre glissante des graphes de Supervision\n"
                    "Le choix de Supervision est repris ici. Enregistrer le conserve au prochain démarrage.",
        )
        self._add_integer_row(
            rows, 4, "recording.display_refresh_ms",
            "Rafraîchissement de l'affichage", "ms",
            minimum=100, maximum=2000, step=50,
            tooltip="Cadence des chiffres affichés sur les cartes de mesure.\n"
                    "Graphes, Analyse et CSV reçoivent toujours toutes les trames.",
        )
        return panel

    def _build_threshold_section(self) -> QFrame:
        """Seuils d'alerte de l'interface pour le frein à hystérésis (hors températures)."""
        panel, rows = self._build_section(
            "fa5s.bell", "Seuils d'alerte",
            help_text="Alertes de l'interface (Journal, Messages) pour le frein à hystérésis.\n"
                      "Température : seule la consigne de ventilation compte\n"
                      "(Ventilation et régulation). Réglages du PC.",
        )

        self._add_decimal_row(
            rows, 0, "thresholds.brake_torque_gap_nm",
            "Écart de couple toléré (DYN-200)", "N·m",
            minimum=0.01, maximum=2.00, step=0.01, decimals=2,
            tooltip="Écart entre le couple mesuré au DYN-200 et le couple attendu\n"
                    "pour la pente (m × g / 100 × rayon du rouleau, environ\n"
                    "0,88 N·m par %) ; au-delà pendant plus de 2 s, l'écart est\n"
                    "signalé au Journal et dans les Messages.",
        )
        return panel

    def _build_display_ranges_section(self) -> QFrame:
        """Plages d'affichage : minimum et maximum de chaque carte de mesure et de son graphe."""
        panel, rows = self._build_section(
            "fa5s.ruler-horizontal", "Plages d'affichage",
            help_text="Minimum et maximum de chaque carte de mesure, de sa jauge et de\n"
                      "l'axe de son graphe. Une mesure hors de sa plage s'affiche « -- »\n"
                      "et est signalée au Journal. Réglages gardés dans le PC :\n"
                      "« Appliquer les plages » ou « Enregistrer » les applique tout de suite.",
        )

        rows.setVerticalSpacing(1)
        for column, text in enumerate(("Carte / unité", "Min.", "Max.")):
            header = QLabel(text)
            header.setObjectName("TableHeader")
            if column:
                header.setAlignment(Qt.AlignCenter)
            rows.addWidget(header, 0, column)

        self._range_editors: dict[str, tuple[DecimalSpinBox, DecimalSpinBox]] = {}
        for row, (key, decimals, step) in enumerate(DISPLAY_RANGE_ROWS, start=1):
            label = MEASUREMENT_LABELS[key]
            unit = MEASUREMENT_UNITS[key]
            name = QLabel(
                f"{label} <span style='color: {Colors.DARK_MUTED};'>{unit}</span>"
            )
            name.setObjectName("FieldLabel")
            name.setTextFormat(Qt.RichText)
            rows.addWidget(name, row, 0)

            editors = []
            for column, (suffix, bound) in enumerate((("min", "minimum"), ("max", "maximum")), start=1):
                path = f"ranges.{RANGE_FIELD_BY_KEY[key]}_{suffix}"
                editor = self._make_decimal_editor(
                    -100000.0, 100000.0, step, decimals,
                    tooltip=f"{label} : {bound} affiché ({unit}).",
                    width=self.RANGE_FIELD_WIDTH,
                    height=self.COMPACT_FIELD_HEIGHT,
                )
                editor.valueChanged.connect(self._update_ranges_note)
                rows.addWidget(editor, row, column)
                self._editors[path] = editor
                self._labels[path] = (f"{label} {suffix}", unit)
                editors.append(editor)
            self._range_editors[key] = (editors[0], editors[1])

        last = len(DISPLAY_RANGE_ROWS) + 1
        self.ranges_apply_button = self._icon_button(
            "Appliquer les plages", "fa5s.redo", "SettingsApplyButton"
        )
        self.ranges_apply_button.setFixedHeight(self.FIELD_HEIGHT)
        self.ranges_apply_button.clicked.connect(self._on_ranges_apply)
        apply_line = QHBoxLayout()
        apply_line.addWidget(self.ranges_apply_button)
        apply_line.addStretch(1)
        rows.addLayout(apply_line, last, 0, 1, 4)

        self.ranges_note = QLabel()
        self.ranges_note.setObjectName("SectionNote")
        self.ranges_note.setWordWrap(True)
        rows.addWidget(self.ranges_note, last + 1, 0, 1, 4)
        return panel

    def _build_arduino_section(self) -> QFrame:
        """Ventilation et régulation : ventilateurs (auto / manuel) et régulation (expert)."""
        panel, rows = self._build_section(
            "fa5s.fan", "Ventilation et régulation", mega=True,
            help_text="Ventilateurs du banc (relais K1 et K2) et régulation\n"
                      "de vitesse de la Mega.",
        )

        self._add_subsection(
            rows, 0, "Ventilateurs",
            help_text="Ventilateur 1 = relais K1 (J6), ventilateur 2 = relais K2 (J7).\n"
                      "Automatique : la Mega les met en marche d'après la sonde de\n"
                      "température du disque, au-dessus de la consigne, et les arrête\n"
                      "sous la consigne moins l'hystérésis.\n"
                      "Manuel : l'opérateur met les deux ventilateurs en marche ou à l'arrêt.\n"
                      "Sécurité du firmware : au-dessus de la consigne, la Mega les\n"
                      "remet en marche même en manuel.\n"
                      "Carte actuelle : un seul fil (D42) pour K1 et K2, d'où une seule\n"
                      "commande Marche / Arrêt pour les deux.\n"
                      "Arrêter un essai remet le mode automatique.",
        )
        # Mode : Automatique | Manuel. Choix possible carte non connectée : envoyé à la connexion.
        self._add_label(rows, 1, "Mode")
        modes = QHBoxLayout()
        modes.setSpacing(0)
        self.fan_auto_button = QPushButton("Automatique")
        self.fan_auto_button.setToolTip(
            "La Mega commande les ventilateurs d'après la température du disque."
        )
        self.fan_manual_button = QPushButton("Manuel")
        self.fan_manual_button.setToolTip(
            "L'opérateur met les deux ventilateurs en marche ou à l'arrêt."
        )
        self.fan_mode_group = QButtonGroup(self)
        self.fan_mode_group.setExclusive(True)
        for index, button in enumerate((self.fan_auto_button, self.fan_manual_button)):
            button.setObjectName("SettingsSegmentLeft" if index == 0 else "SettingsSegmentRight")
            button.setCheckable(True)
            button.setFixedHeight(self.FIELD_HEIGHT)
            button.setCursor(Qt.PointingHandCursor)
            self.fan_mode_group.addButton(button, index)
            modes.addWidget(button)
        self.fan_auto_button.setChecked(True)
        self.fan_mode_group.idClicked.connect(self._on_fan_mode_clicked)
        modes.addStretch(1)
        rows.addLayout(modes, 1, 1, 1, 3)

        # Manuel : une seule commande Marche | Arrêt, car K1 et K2 sont sur le même
        # fil D42 de la carte (ligne cachée en automatique).
        self.fan_rows: list[tuple[QLabel, QWidget]] = []
        label = self._add_label(
            rows, 2, "Ventilateurs 1 et 2",
            "Relais K1 (J6) et K2 (J7), commandés ensemble par le fil D42.",
        )
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        self.fan_on_button = QPushButton("Marche")
        self.fan_on_button.setToolTip("Met les ventilateurs 1 et 2 en marche.")
        self.fan_off_button = QPushButton("Arrêt")
        self.fan_off_button.setToolTip(
            "Arrête les ventilateurs 1 et 2.\n"
            "Au-dessus de la consigne, la Mega les remet en marche (sécurité)."
        )
        self._fan_switch_group = QButtonGroup(self)
        self._fan_switch_group.setExclusive(True)
        for index, button in enumerate((self.fan_on_button, self.fan_off_button)):
            button.setObjectName(
                "SettingsSegmentLeft" if index == 0 else "SettingsSegmentRight"
            )
            button.setCheckable(True)
            button.setFixedHeight(self.FIELD_HEIGHT)
            button.setCursor(Qt.PointingHandCursor)
            self._fan_switch_group.addButton(button, index)
            line.addWidget(button)
        self.fan_off_button.setChecked(True)
        self._fan_switch_group.idClicked.connect(self._on_fan_switch_clicked)
        line.addStretch(1)
        rows.addWidget(box, 2, 1, 1, 3)
        label.hide()
        box.hide()
        self.fan_rows.append((label, box))

        # Disque du frein : consigne et hystérésis des ventilateurs (Mega). La consigne
        # est aussi la seule référence de température de l'interface (graphe, alarmes).
        self._add_temperature_strip(rows, 4)
        self.fan_state_label = QLabel()
        self.fan_state_label.setObjectName("FieldReadonly")
        self.fan_state_label.setWordWrap(True)
        rows.addWidget(self.fan_state_label, 5, 0, 1, 4)

        expert_header = QHBoxLayout()
        expert_header.setSpacing(8)
        expert_title = FieldLabel("Régulation de vitesse")
        expert_title.setObjectName("SubsectionTitle")
        expert_title.setMinimumWidth(self.TITLE_MIN_WIDTH)
        expert_title.setToolTip(
            "Régulation de vitesse\n"
            "Mode expert : Kp, Ki et rampes, verrouillés par défaut."
        )
        self.expert_button = self._icon_button(
            "Déverrouiller", "fa5s.lock", "SettingsNeutralButton"
        )
        self.expert_button.setFixedHeight(22)
        self.expert_button.setCheckable(True)
        self.expert_button.setToolTip(
            "Verrouillé par défaut : à changer seulement pour la mise au point,\n"
            "banc à l'arrêt. Déverrouillé, « Valeurs par défaut » remet aussi\n"
            "les valeurs du firmware."
        )
        self.expert_button.toggled.connect(self._on_expert_toggled)
        expert_header.addWidget(expert_title)
        expert_header.addStretch(1)
        expert_header.addWidget(self.expert_button)
        rows.addLayout(expert_header, 7, 0, 1, 4)

        row = 8
        for key in self._expert_keys:
            self._add_mega_row(rows, row, MEGA_PARAMETERS_BY_KEY[key])
            editor = self._mega_editors[key]
            editor.setFixedHeight(self.COMPACT_FIELD_HEIGHT)
            editor.setProperty("compact", True)
            row += 1
        return panel

    def _add_temperature_strip(self, rows: QGridLayout, row: int) -> None:
        """Températures côte à côte : légende, champ, puis état Mega ou « interface »."""
        strip = QGridLayout()
        strip.setContentsMargins(0, 2, 0, 0)
        strip.setHorizontalSpacing(8)
        strip.setVerticalSpacing(2)
        for column, cell in enumerate(self.TEMPERATURE_STRIP):
            path, caption, label, mega_key, minimum, maximum, step, decimals, tooltip = cell
            if mega_key is not None:
                tooltip = self._mega_tooltip(MEGA_PARAMETERS_BY_KEY[mega_key])

            caption_label = FieldLabel(caption)
            caption_label.setObjectName("StripCaption")
            # Jamais plus large que son champ : « Avertissement · °C » devient « Avertisse… ».
            caption_label.setMinimumWidth(self.FIELD_WIDTH)
            caption_label.setToolTip(f"{caption}\n{tooltip}" if tooltip else caption)
            editor = self._make_decimal_editor(minimum, maximum, step, decimals, tooltip)
            editor.valueChanged.connect(self._update_fan_controls)
            self._editors[path] = editor
            self._labels[path] = (label, "°C")

            state = QLabel()
            if mega_key is not None:
                state.setObjectName("MegaFieldState")
                self._mega_editors[mega_key] = editor
                self._mega_state_labels[mega_key] = state
                self._mega_idle_texts[mega_key] = "→ Mega"
                editor.valueChanged.connect(self._update_field_states)
            else:
                state.setObjectName("FieldUnit")
                state.setText("interface")
                state.setToolTip("Réglage de l'interface (PC) : il ne part pas à la Mega.")

            strip.addWidget(caption_label, 0, column)
            strip.addWidget(editor, 1, column)
            strip.addWidget(state, 2, column)
        strip.setColumnStretch(len(self.TEMPERATURE_STRIP), 1)
        rows.addLayout(strip, row, 0, 1, 4)

    def _build_ranges_section(self) -> QFrame:
        """Plages des cartes : maxi réglés, bornés au maxi matériel par la Mega."""
        panel, rows = self._build_section(
            "fa5s.sliders-h", "Plages des cartes", mega=True,
            help_text="Limites appliquées par la Mega ; la Supervision borne aussi les\n"
                      "consignes à la vitesse et à la pente maxi. Le maxi réglé ne peut\n"
                      "pas dépasser le maxi matériel, noté « ≤ » (sinon ERR:RANGE).",
        )

        row = 0
        for parameter in MEGA_PARAMETERS:
            if parameter.group != "limits":
                continue
            hardware = self._format_number(parameter.maximum, parameter.decimals)
            self._add_mega_row(
                rows, row, parameter,
                unit_text=f"{parameter.unit} ≤ {hardware}".strip(),
                unit_width=self.RANGE_UNIT_WIDTH,
            )
            row += 1
        return panel

    def _build_history_section(self) -> QFrame:
        """Historique des réglages : qui a changé quoi, et la réponse de la Mega."""
        panel, rows = self._build_section(
            "fa5s.history", "Historique des réglages",
            help_text="Derniers réglages enregistrés, importés ou envoyés,\net réponse de la Mega.",
        )

        self.history_container = QVBoxLayout()
        self.history_container.setSpacing(2)
        rows.addLayout(self.history_container, 0, 0, 1, 4)
        # Vide à l'ouverture : seules les actions de la session s'affichent.
        self.history_empty_label = QLabel("")
        self.history_empty_label.setObjectName("FieldReadonly")
        self.history_empty_label.hide()
        self.history_container.addWidget(self.history_empty_label)
        self._history_rows: list[QLabel] = []
        self._history_entries: list[dict] = []
        return panel

    def _footer(self, tools: list[QPushButton], status: QLabel, actions: list[QPushButton]) -> QFrame:
        """Bas d'une zone : outils sur la 1re ligne, état et boutons d'action sur la 2e."""
        bar = QFrame()
        bar.setObjectName("SettingsActions")
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(6)
        tools_line = QHBoxLayout()
        tools_line.setSpacing(6)
        for button in tools:
            tools_line.addWidget(button)
        tools_line.addStretch(1)
        actions_line = QHBoxLayout()
        actions_line.setSpacing(6)
        actions_line.addWidget(status, 1)
        for button in actions:
            actions_line.addWidget(button)
        for button in tools + actions:
            button.setFixedHeight(30)
            button.setCursor(Qt.PointingHandCursor)
        layout.addLayout(tools_line)
        layout.addLayout(actions_line)
        return bar

    def _build_mega_actions(self) -> QFrame:
        """Boutons de la zone Carte du banc : défaut, importer, exporter, lire, annuler, envoyer."""
        self.mega_restore_button = self._icon_button(
            "Valeurs par défaut", "fa5s.undo", "SettingsNeutralButton"
        )
        self.mega_restore_button.setToolTip(
            "Remet les valeurs par défaut dans les champs de la carte du banc\n"
            "(à enregistrer et envoyer ensuite). Les champs verrouillés gardent leur valeur."
        )
        self.mega_restore_button.clicked.connect(lambda: self._on_restore_defaults(ZONE_MEGA))

        self.mega_import_button = self._icon_button(
            "Importer", "fa5s.file-import", "SettingsNeutralButton"
        )
        self.mega_import_button.setToolTip(
            "Charge les réglages de la carte du banc depuis un fichier\n"
            "(à enregistrer et envoyer ensuite)."
        )
        self.mega_import_button.clicked.connect(lambda: self._on_import(ZONE_MEGA))

        self.mega_export_button = self._icon_button(
            "Exporter", "fa5s.file-export", "SettingsNeutralButton"
        )
        self.mega_export_button.setToolTip(
            "Écrit les réglages de la carte du banc affichés dans un fichier."
        )
        self.mega_export_button.clicked.connect(lambda: self._on_export(ZONE_MEGA))

        self.read_mega_button = self._icon_button(
            "Lire la Mega", "fa5s.download", "SettingsNeutralButton"
        )
        self.read_mega_button.clicked.connect(self._on_read_mega)

        # État de la carte : synchronisation, affichée dans l'en-tête de la zone.
        self.sync_label = QLabel()
        self.sync_label.setObjectName("SettingsSyncIdle")
        self.sync_label.setWordWrap(True)
        self.mega_status_label = QLabel("Réglages enregistrés")
        self.mega_status_label.setObjectName("SettingsStatusSaved")

        self.mega_discard_button = QPushButton("Annuler")
        self.mega_discard_button.setObjectName("SettingsNeutralButton")
        self.mega_discard_button.clicked.connect(lambda: self._on_discard(ZONE_MEGA))

        self.mega_save_button = QPushButton("Enregistrer et envoyer")
        self.mega_save_button.setObjectName("SettingsSaveButton")
        self.mega_save_button.setIcon(qta.icon("fa5s.upload", color=Colors.ON_ACCENT))
        self.mega_save_button.clicked.connect(self._on_mega_save)

        tools = [
            self.mega_restore_button, self.mega_import_button,
            self.mega_export_button, self.read_mega_button,
        ]
        self._tool_buttons = {ZONE_MEGA: [(button, source_text(button)) for button in tools]}
        return self._footer(
            tools, self.mega_status_label, [self.mega_discard_button, self.mega_save_button]
        )

    def _build_pc_actions(self) -> QFrame:
        """Boutons de la zone Interface : défaut, importer, exporter, annuler, appliquer, enregistrer."""
        self.restore_button = self._icon_button(
            "Valeurs par défaut", "fa5s.undo", "SettingsNeutralButton"
        )
        self.restore_button.setToolTip(
            "Remet les valeurs par défaut dans les champs de l'interface (à enregistrer ensuite).\n"
            "Le thème et la langue ne changent pas."
        )
        self.restore_button.clicked.connect(lambda: self._on_restore_defaults(ZONE_PC))

        self.import_button = self._icon_button(
            "Importer", "fa5s.file-import", "SettingsNeutralButton"
        )
        self.import_button.setToolTip(
            "Charge les réglages de l'interface depuis un fichier (à enregistrer ensuite)."
        )
        self.import_button.clicked.connect(lambda: self._on_import(ZONE_PC))

        self.export_button = self._icon_button(
            "Exporter", "fa5s.file-export", "SettingsNeutralButton"
        )
        self.export_button.setToolTip("Écrit les réglages de l'interface affichés dans un fichier.")
        self.export_button.clicked.connect(lambda: self._on_export(ZONE_PC))

        self.status_label = QLabel("Réglages enregistrés")
        self.status_label.setObjectName("SettingsStatusSaved")

        self.discard_button = QPushButton("Annuler")
        self.discard_button.setObjectName("SettingsNeutralButton")
        self.discard_button.clicked.connect(lambda: self._on_discard(ZONE_PC))

        self.apply_button = QPushButton("Appliquer")
        self.apply_button.setObjectName("SettingsApplyButton")
        self.apply_button.clicked.connect(self._on_apply)

        self.save_button = QPushButton("Enregistrer")
        self.save_button.setObjectName("SettingsSaveButton")
        self.save_button.setIcon(qta.icon("fa5s.save", color=Colors.ON_ACCENT))
        self.save_button.clicked.connect(self._on_save)

        tools = [self.restore_button, self.import_button, self.export_button]
        self._tool_buttons[ZONE_PC] = [(button, source_text(button)) for button in tools]
        return self._footer(
            tools, self.status_label, [self.discard_button, self.apply_button, self.save_button]
        )

    def _icon_button(self, text: str, icon_name: str, object_name: str) -> QPushButton:
        """Bouton avec icône qtawesome, comme la barre de commandes."""
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setIcon(qta.icon(icon_name, color=Colors.DARK_TEXT))
        button.setFixedHeight(28)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _mega_badge(self, text: str) -> QLabel:
        """Pastille « Envoyé à la Mega » : le réglage part à la carte du banc."""
        badge = QLabel(text)
        badge.setObjectName("SectionMegaBadge")
        badge.setToolTip(
            "Envoyé à la carte du banc (Arduino Mega) par l'USB avec\n"
            "« Enregistrer et envoyer », et gardé dans sa mémoire (EEPROM)."
        )
        return badge

    def _add_subsection(self, rows: QGridLayout, row: int, title: str, help_text: str = "") -> None:
        """Sous-titre à l'intérieur d'un panneau (Prototype, Banc, Frein...), aide en infobulle."""
        label = FieldLabel(title)
        label.setObjectName("SubsectionTitle")
        label.setMinimumWidth(self.TITLE_MIN_WIDTH)
        if not help_text:
            rows.addWidget(label, row, 0, 1, 4)
            return
        line = QHBoxLayout()
        line.setSpacing(6)
        line.addWidget(label)
        line.addWidget(self._info_icon(help_text))
        line.addStretch(1)
        rows.addLayout(line, row, 0, 1, 4)

    def _add_mega_row(
        self,
        rows: QGridLayout,
        row: int,
        parameter,
        unit_text: str | None = None,
        unit_width: int | None = None,
    ) -> None:
        """Ligne d'un réglage envoyé à la Mega, bornée comme dans le firmware."""
        tooltip = self._mega_tooltip(parameter)
        self._add_decimal_row(
            rows, row, parameter.path, parameter.label, parameter.unit,
            minimum=parameter.minimum, maximum=parameter.maximum,
            step=parameter.step, decimals=parameter.decimals, tooltip=tooltip,
            unit_text=unit_text, unit_width=unit_width,
        )
        self._mega_editors[parameter.key] = self._editors[parameter.path]
        state = QLabel()
        state.setObjectName("MegaFieldState")
        state.setMinimumWidth(self.STATE_WIDTH)
        rows.addWidget(state, row, 3)
        self._mega_state_labels[parameter.key] = state
        self._editors[parameter.path].valueChanged.connect(self._update_field_states)

    def _mega_tooltip(self, parameter) -> str:
        """Infobulle d'un réglage Mega : son effet, sa plage et sa commande SET_CFG."""
        effect = MEGA_EFFECTS.get(parameter.key, "")
        return (
            (f"{effect}\n" if effect else "")
            + f"Plage acceptée par la Mega : "
            f"{self._format_number(parameter.minimum, parameter.decimals)} à "
            f"{self._format_number(parameter.maximum, parameter.decimals)} {parameter.unit}".rstrip()
            + f"\nEnvoyé à la Mega : SET_CFG:{parameter.key}"
        )

    def _make_decimal_editor(
        self,
        minimum: float,
        maximum: float,
        step: float,
        decimals: int,
        tooltip: str = "",
        width: int | None = None,
        height: int | None = None,
    ) -> DecimalSpinBox:
        """Boîte décimale compacte, à flèches, qui signale toute modification."""
        editor = DecimalSpinBox()
        editor.setObjectName("SettingsField")
        # Petites flèches pour monter ou descendre la valeur d'un pas.
        editor.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
        editor.setRange(minimum, maximum)
        editor.setSingleStep(step)
        editor.setDecimals(decimals)
        editor.setFixedSize(width or self.FIELD_WIDTH, height or self.FIELD_HEIGHT)
        editor.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if height is not None and height < self.FIELD_HEIGHT:
            editor.setProperty("compact", True)
        if tooltip:
            editor.setToolTip(tooltip)
        editor.valueChanged.connect(self._mark_dirty)
        return editor

    def _add_port_row(self, rows: QGridLayout, row: int) -> None:
        """Port COM : liste des ports présents, modifiable à la main."""
        self._add_label(
            rows, row, "Port COM",
            "Port proposé par « Connecter ». Le port qui répond à la connexion\n"
            "est enregistré ici automatiquement. La liste est relue toutes les 2 s.",
        )
        editor = QComboBox()
        editor.setObjectName("SettingsField")
        editor.setEditable(True)
        editor.setFixedSize(self.LINK_FIELD_WIDTH, self.FIELD_HEIGHT)
        editor.lineEdit().setPlaceholderText("Aucun COM")
        editor.currentTextChanged.connect(self._mark_dirty)
        editor.currentTextChanged.connect(self._update_port_state)
        rows.addWidget(editor, row, 1)
        self._editors["link.default_port"] = editor
        self._labels["link.default_port"] = ("Port COM", "")
        # Détecté / non détecté / connecté : la même information que la fenêtre « Connecter ».
        self.port_state_label = QLabel()
        self.port_state_label.setObjectName("MegaFieldState")
        self.port_state_label.setMinimumWidth(self.STATE_WIDTH)
        rows.addWidget(self.port_state_label, row, 2, 1, 2)

    @staticmethod
    def _format_number(value: float, decimals: int) -> str:
        """Nombre à la française (virgule décimale)."""
        return f"{value:.{decimals}f}".replace(".", ",")

    def _add_label(self, rows: QGridLayout, row: int, text: str, tooltip: str = ""):
        """Ajoute le libellé d'une ligne de réglage (tronqué avec « … » si le panneau est étroit)."""
        label = FieldLabel(text)
        label.setObjectName("FieldLabel")
        label.setMinimumWidth(self.LABEL_MIN_WIDTH)
        if tooltip:
            label.setToolTip(f"{text}\n{tooltip}")
        rows.addWidget(label, row, 0)
        return label

    def _add_unit(
        self, rows: QGridLayout, row: int, unit: str, width: int | None = None
    ) -> None:
        """Ajoute l'unité à droite du champ, si elle existe."""
        if not unit:
            return

        label = QLabel(unit)
        label.setObjectName("FieldUnit")
        label.setFixedWidth(width or self.UNIT_WIDTH)
        rows.addWidget(label, row, 2)

    def _add_decimal_row(
        self,
        rows: QGridLayout,
        row: int,
        path: str,
        text: str,
        unit: str,
        minimum: float,
        maximum: float,
        step: float,
        decimals: int,
        tooltip: str = "",
        unit_text: str | None = None,
        unit_width: int | None = None,
    ) -> None:
        """Ligne de réglage décimal liée au chemin « section.champ » (unit_text : unité affichée)."""
        self._add_label(rows, row, text, tooltip)
        self._labels[path] = (text, unit)
        editor = self._make_decimal_editor(minimum, maximum, step, decimals, tooltip)
        rows.addWidget(editor, row, 1)
        self._add_unit(rows, row, unit if unit_text is None else unit_text, unit_width)
        self._editors[path] = editor

    def _add_integer_row(
        self,
        rows: QGridLayout,
        row: int,
        path: str,
        text: str,
        unit: str,
        minimum: int,
        maximum: int,
        step: int,
        tooltip: str = "",
    ) -> None:
        """Ligne de réglage entier liée au chemin « section.champ »."""
        self._add_label(rows, row, text, tooltip)
        self._labels[path] = (text, unit)
        editor = QSpinBox()
        editor.setObjectName("SettingsField")
        editor.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
        editor.setRange(minimum, maximum)
        editor.setSingleStep(step)
        editor.setFixedSize(self.FIELD_WIDTH, self.FIELD_HEIGHT)
        editor.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if tooltip:
            editor.setToolTip(tooltip)
        editor.valueChanged.connect(self._mark_dirty)
        rows.addWidget(editor, row, 1)
        self._add_unit(rows, row, unit)
        self._editors[path] = editor

    def _add_text_row(
        self,
        rows: QGridLayout,
        row: int,
        path: str,
        text: str,
        placeholder: str = "",
        tooltip: str = "",
        wide: bool = False,
    ) -> None:
        """Ligne de réglage texte liée au chemin « section.champ » (wide : sur deux colonnes)."""
        self._add_label(rows, row, text, tooltip)
        self._labels[path] = (text, "")
        editor = QLineEdit()
        editor.setObjectName("SettingsField")
        editor.setPlaceholderText(placeholder)
        if tooltip:
            editor.setToolTip(tooltip)
        editor.textChanged.connect(self._mark_dirty)
        editor.setFixedHeight(self.FIELD_HEIGHT)
        if wide:
            rows.addWidget(editor, row, 1, 1, 3)
        else:
            editor.setFixedWidth(self.FIELD_WIDTH)
            rows.addWidget(editor, row, 1)
        self._editors[path] = editor

    def _add_choice_row(
        self,
        rows: QGridLayout,
        row: int,
        path: str,
        text: str,
        options: list[tuple[str, object]],
        unit: str = "",
        tooltip: str = "",
    ) -> None:
        """Ligne de réglage à liste déroulante liée au chemin « section.champ »."""
        self._add_label(rows, row, text, tooltip)
        self._labels[path] = (text, unit)
        editor = QComboBox()
        editor.setObjectName("SettingsField")
        editor.setFixedSize(self.FIELD_WIDTH, self.FIELD_HEIGHT)
        for label, value in options:
            editor.addItem(label, value)
        if tooltip:
            editor.setToolTip(tooltip)
        editor.currentIndexChanged.connect(self._mark_dirty)
        rows.addWidget(editor, row, 1)
        self._add_unit(rows, row, unit)
        self._editors[path] = editor

    def _add_path_row(
        self, rows: QGridLayout, row: int, path: str, text: str
    ) -> None:
        """Dossier : libellé, champ sur le reste de la largeur et « Parcourir »."""
        self._add_label(rows, row, text)
        self._labels[path] = (text, "")
        container = QWidget()
        line = QHBoxLayout(container)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)

        editor = QLineEdit()
        editor.setObjectName("SettingsField")
        editor.setMinimumWidth(140)
        editor.setFixedHeight(self.FIELD_HEIGHT)
        editor.setPlaceholderText("Dossier des fichiers CSV")
        editor.textChanged.connect(self._mark_dirty)
        # Chemin complet en infobulle, même s'il dépasse la largeur du champ.
        editor.textChanged.connect(
            lambda value: editor.setToolTip(value or "Aucun dossier choisi")
        )
        browse = QPushButton("Parcourir")
        browse.setObjectName("SettingsNeutralButton")
        browse.setFixedSize(84, self.FIELD_HEIGHT)
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(lambda: self._browse_directory(editor))

        line.addWidget(editor, 1)
        line.addWidget(browse)
        rows.addWidget(container, row, 1, 1, 3)
        self._editors[path] = editor

    def _add_readonly_row(
        self, rows: QGridLayout, row: int, text: str, value: str
    ) -> None:
        """Ligne d'information non modifiable ; retourne le libellé de la valeur."""
        self._add_label(rows, row, text)
        label = QLabel(value)
        label.setObjectName("FieldReadonly")
        label.setFixedHeight(self.FIELD_HEIGHT)
        rows.addWidget(label, row, 1, 1, 3)
        return label
