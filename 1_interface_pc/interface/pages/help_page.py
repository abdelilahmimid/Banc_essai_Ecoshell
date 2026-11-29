"""Page « Aide » : démarrage rapide, chaîne de mesure, commandes, code couleurs et procédure détaillée."""

from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from communication.protocol import MAX_SLOPE_PERCENT, MAX_SPEED_KMH
from communication.serial_link import SerialManager
from interface.dialogs.preflight_dialog import PreflightDialog
from interface.theme import Colors, Spacing, Typography, button_role_styles

PING_TIMEOUT_TEXT = f"{SerialManager.PING_TIMEOUT_SECONDS:g}".replace(".", ",")

# Démarrage rapide : (icône, titre, texte, page ouverte par un clic sur la carte).
QUICK_STEPS = (
    ("fa5s.link", "Connecter la carte",
     "Bouton Connecter, port COM et débit, puis Valider.", "CONNECT"),
    ("fa5s.clipboard-check", "Vérifier les états",
     "Lignes des Messages au vert, frein mécanique relâché.", "SUPERVISION"),
    ("fa5s.sliders-h", "Régler vitesse et pente",
     "Commande du banc : consignes, puis Appliquer.", "SUPERVISION"),
    ("fa5s.play", "Démarrer l'essai",
     "Démarrer lance la durée et l'enregistrement.", "SUPERVISION"),
)

# Procédure détaillée : (icône, titre, explication, points).
PROCEDURE_STEPS = (
    (
        "fa5s.clipboard-check",
        "Contrôler le banc avant l'essai",
        "Au lancement de l'application, la fenêtre de vérification liste les points "
        "à confirmer. « Lancer » ne s'active qu'une fois tous les points cochés.",
        tuple(text for text, _color in PreflightDialog.CHECKS),
    ),
    (
        "fa5s.link",
        "Connecter la carte",
        "Cliquez sur Connecter, choisissez le port COM et le débit (115200 bauds par "
        "défaut), puis validez.",
        (
            "L'interface envoie PING et attend PONG pendant "
            f"{PING_TIMEOUT_TEXT} s au plus.",
            "Carte reconnue : la ligne « Liaison carte » des Messages passe au vert "
            "et le bouton devient Déconnecter.",
            "Pas de réponse : vérifiez le câble USB, le port choisi et que la carte "
            "est alimentée, puis recommencez.",
        ),
    ),
    (
        "fa5s.sliders-h",
        "Régler les consignes",
        "Dans le panneau « Commande du banc » de la Supervision, saisissez la "
        "consigne de vitesse et la pente, puis cliquez sur Appliquer.",
        (
            "Vitesse et pente bornées aux plages réglées dans Paramètres > Plages des "
            f"cartes (au plus {MAX_SPEED_KMH} km/h et {MAX_SLOPE_PERCENT} %).",
            "Une valeur trop grande est ramenée au maximum et signalée au Journal.",
            "Effacer remet les deux consignes à zéro, sur la carte aussi.",
        ),
    ),
    (
        "fa5s.play",
        "Démarrer l'essai",
        "Cliquez sur Démarrer : la carte reçoit START, la durée d'essai démarre et "
        "les mesures s'enregistrent.",
        (
            "Avant un nouvel essai, l'interface vérifie que la Mega a les réglages "
            "du PC ; sinon une fenêtre propose d'envoyer les réglages.",
            "Cartes de mesure, graphes, page Analyse et Journal se remplissent en "
            "temps réel.",
            "Un nouvel essai efface l'affichage du précédent, déjà rangé dans "
            "l'Historique.",
        ),
    ),
    (
        "fa5s.pause",
        "Suspendre puis reprendre",
        "Suspendre envoie PAUSE : graphes et enregistrement se figent, la durée "
        "s'arrête. Démarrer reprend l'essai là où il s'était arrêté.",
        ("La durée d'essai et l'axe des temps ne comptent pas les pauses.",),
    ),
    (
        "fa5s.stop",
        "Arrêter l'essai",
        "Arrêter envoie STOP et fige l'affichage. Le Journal indique la durée et le "
        "nombre de points enregistrés.",
        (
            "L'essai est archivé automatiquement dans l'Historique : mesures "
            "complètes, journal de l'essai et note libre.",
            "Une perte de liaison, un Réinitialiser ou une fermeture de l'application "
            "pendant l'essai l'archivent aussi, avec la cause.",
        ),
    ),
    (
        "fa5s.file-csv",
        "Exporter les mesures",
        "Exporter ouvre le choix des colonnes et de la plage de temps, puis "
        "l'emplacement du fichier.",
        (
            "Fichier CSV séparé par « ; », première colonne temps_s en secondes.",
            "Un essai archivé se réexporte à tout moment depuis l'Historique.",
        ),
    ),
    (
        "fa5s.redo-alt",
        "Réinitialiser",
        "Réinitialiser envoie RESET si la carte est connectée, puis vide l'affichage, "
        "les consignes et les mesures en mémoire.",
        ("Un essai encore en cours est d'abord archivé, rien n'est perdu.",),
    ),
)

# Pages de l'interface : (icône, nom, rôle, mode ouvert par « Ouvrir »).
PAGE_ROLES = (
    ("fa5s.tachometer-alt", "Supervision", "Mesures, graphes, commande du banc, Messages", "SUPERVISION"),
    ("fa5s.chart-line", "Analyse", "Courbes détaillées et tableau des mesures", "TRACER"),
    ("fa5s.cog", "Paramètres", "Réglages du PC et réglages envoyés à la Mega", "SETTINGS"),
    ("fa5s.history", "Historique", "Essais archivés : courbe, journal, note, export", "HISTORY"),
)


def _button_roles() -> tuple[tuple[str, str, str, str, str], ...]:
    """(icône, couleur, bouton, effet, disponible quand) ; couleurs lues au thème en service."""
    return (
        ("fa5s.link", Colors.DARK_TEXT, "Connecter",
         "Ouvre ou ferme la liaison avec la carte", "Toujours, sauf pendant une connexion"),
        ("fa5s.play", Colors.START_ICON, "Démarrer",
         "Lance un essai ou reprend après une pause", "Carte connectée, essai à l'arrêt ou suspendu"),
        ("fa5s.pause", Colors.DARK_BLUE, "Suspendre",
         "Met l'essai en pause et fige les graphes", "Essai en cours"),
        ("fa5s.stop", Colors.STOP_ICON, "Arrêter",
         "Termine l'essai et l'archive dans l'Historique", "Essai en cours ou suspendu"),
        ("fa5s.redo-alt", Colors.DARK_TEXT, "Réinitialiser",
         "Remet l'interface à zéro (RESET si connecté)", "Toujours"),
        ("fa5s.file-csv", Colors.DARK_CYAN, "Exporter",
         "Écrit les mesures choisies dans un fichier CSV", "Toujours (prévient s'il n'y a aucune mesure)"),
        ("fa5s.check", Colors.DARK_BLUE, "Appliquer",
         "Envoie les consignes de vitesse et de pente", "Carte connectée"),
        ("fa5s.eraser", Colors.DARK_TEXT, "Effacer",
         "Remet les consignes de vitesse et de pente à zéro", "Carte connectée"),
        ("fa5s.exclamation-triangle", Colors.STATE_ATTENTION, "Frein mécanique",
         "Voyant : état du frein mécanique (jamais commandé)", "Indicateur, non cliquable"),
        ("fa5s.fan", Colors.STATE_INFO, "Ventilateur 1 / 2",
         "Voyants : relais K1 et K2 (réglage dans Paramètres)", "Indicateurs, non cliquables"),
    )


def _color_legend() -> tuple[tuple[str, str, str], ...]:
    """(couleur, nom, sens) : le même code dans toutes les pages."""
    return (
        (Colors.DARK_BLUE, "Bleu", "commande ou information"),
        (Colors.STATE_NORMAL, "Vert", "état normal confirmé"),
        (Colors.STATE_WARNING, "Orange", "attention"),
        (Colors.STATE_CRITICAL, "Rouge", "défaut ou sécurité"),
        (Colors.STATE_UNAVAILABLE, "Gris", "indisponible ou inconnu"),
    )


class StepCard(QFrame):
    """Carte d'une étape du démarrage rapide ; un clic ouvre la page ou la fenêtre concernée."""

    clicked = Signal()

    def __init__(self, number: int, icon_name: str, title: str, text: str) -> None:
        super().__init__()
        self.setObjectName("QuickStep")
        self.setCursor(Qt.PointingHandCursor)
        self.number = number
        self.icon_name = icon_name
        self.state = "pending"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(10)

        self.badge = QLabel(str(number))
        self.badge.setObjectName("StepBadge")
        self.badge.setFixedSize(26, 26)
        self.badge.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.badge, 0, Qt.AlignVCenter)

        texts = QVBoxLayout()
        texts.setSpacing(3)
        # Textes à la ligne sur un écran étroit : pas de défilement horizontal.
        self.title_label = QLabel(title)
        self.title_label.setObjectName("QuickStepTitle")
        self.title_label.setWordWrap(True)
        self.text_label = QLabel(text)
        self.text_label.setObjectName("QuickStepText")
        self.text_label.setWordWrap(True)
        texts.addWidget(self.title_label)
        texts.addWidget(self.text_label)
        layout.addLayout(texts, 1)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(20, 20)
        layout.addWidget(self.icon_label, 0, Qt.AlignTop)
        self.set_state("pending")

    def set_state(self, state: str) -> None:
        """« pending » (à venir), « current » (à faire maintenant) ou « done » (fait)."""
        self.state = state
        self.setProperty("state", state)
        self.badge.setProperty("state", state)
        self.badge.setText("✓" if state == "done" else str(self.number))
        color = {
            "done": Colors.STATE_NORMAL,
            "current": Colors.DARK_CYAN,
        }.get(state, Colors.DARK_MUTED)
        self.icon_label.setPixmap(qta.icon(self.icon_name, color=color).pixmap(20, 20))
        for widget in (self, self.badge):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def mouseReleaseEvent(self, event) -> None:
        """Clic gauche relâché sur la carte."""
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ProcedureItem(QFrame):
    """Étape de la procédure détaillée : titre toujours visible, détail déplié au clic."""

    def __init__(self, number: int, icon_name: str, title: str, text: str, points: tuple[str, ...]) -> None:
        super().__init__()
        self.setObjectName("ProcedureItem")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header = QPushButton(f"  {number}.  {title}")
        self.header.setObjectName("ProcedureHeader")
        self.header.setIcon(qta.icon(icon_name, color=Colors.DARK_CYAN))
        self.header.setIconSize(QSize(18, 18))
        self.header.setCheckable(True)
        self.header.setCursor(Qt.PointingHandCursor)
        self.header.setFixedHeight(42)
        self.header.setToolTip("Cliquer pour afficher ou masquer le détail de l'étape.")
        self.header.toggled.connect(self.set_expanded)
        # Flèche à droite : « > » replié, « v » déplié.
        header_line = QHBoxLayout(self.header)
        header_line.setContentsMargins(0, 0, 12, 0)
        header_line.addStretch(1)
        self.chevron = QLabel()
        self.chevron.setObjectName("ProcedureChevron")
        self.chevron.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        header_line.addWidget(self.chevron)
        self._set_chevron(False)
        layout.addWidget(self.header)

        self.body = QLabel(
            f"<p style='margin: 0 0 4px 0;'>{text}</p>"
            "<ul style='margin: 0; -qt-list-indent: 1;'>"
            + "".join(f"<li style='margin-bottom: 2px;'>{point}</li>" for point in points)
            + "</ul>"
        )
        self.body.setObjectName("ProcedureBody")
        self.body.setTextFormat(Qt.RichText)
        self.body.setWordWrap(True)
        self.body.hide()
        layout.addWidget(self.body)

    def set_expanded(self, expanded: bool) -> None:
        """Affiche ou masque le détail."""
        if self.header.isChecked() != expanded:
            self.header.setChecked(expanded)
        self.body.setVisible(expanded)
        self._set_chevron(expanded)

    def _set_chevron(self, expanded: bool) -> None:
        name = "fa5s.chevron-down" if expanded else "fa5s.chevron-right"
        self.chevron.setPixmap(qta.icon(name, color=Colors.DARK_SUBTITLE).pixmap(12, 12))


class HelpPage(QWidget):
    """Aide reliée à l'état du banc : étape en cours, liaison, diagnostic et accès aux pages."""

    # « Connecter » demandé depuis l'étape 1 (carte non connectée).
    connect_requested = Signal()
    # « Lancer le diagnostic » : PING, comme dans Paramètres.
    diagnostic_requested = Signal()
    # Page à ouvrir : SUPERVISION, TRACER, SETTINGS ou HISTORY.
    navigate_requested = Signal(str)
    # Largeur des boutons de « Pages de l'interface » (repère d'alignement du Code couleurs).
    PAGE_BUTTON_WIDTH = 118

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("HelpPage")
        self._connected = False
        self._last_frame_text = ""
        self.step_cards: list[StepCard] = []
        self.procedure_items: list[ProcedureItem] = []
        self._build_ui()
        self._apply_style()
        self.set_system_state(False, None, False, False)

    # --- Construction ---

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setObjectName("HelpScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Pas de barre de défilement (demande de l'opérateur) : la page tient dès
        # 1366 × 768 ; sur un écran plus bas, la molette reste possible.
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("HelpContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Disposition validée par l'opérateur (12/11/2026) :
        #   Démarrage rapide (toute la largeur)
        #   Procédure détaillée | Commandes principales | Connexion, Code couleurs, Pages
        layout.addWidget(self._build_quick_start_panel())

        columns = QHBoxLayout()
        columns.setSpacing(6)
        columns.addWidget(self._build_procedure_panel(), 1)
        columns.addWidget(self._build_commands_panel(), 1)
        side = QVBoxLayout()
        side.setSpacing(6)
        side.addWidget(self._build_system_panel())
        # Code couleurs et Pages se partagent la hauteur libre (lignes réparties).
        side.addWidget(self._build_colors_panel(), 1)
        side.addWidget(self._build_pages_panel(), 1)
        columns.addLayout(side, 1)
        # Rangée étirée jusqu'en bas de la page : pas de vide sous les panneaux.
        layout.addLayout(columns, 1)

        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

    def _panel(self, icon_name: str, title: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
        """Panneau avec icône et titre ; retourne aussi la ligne de titre (boutons à droite)."""
        panel = QFrame()
        panel.setObjectName("HelpPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 4, 10, 6)
        layout.setSpacing(4)

        header = QHBoxLayout()
        header.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(qta.icon(icon_name, color=Colors.DARK_CYAN).pixmap(16, 16))
        icon.setFixedSize(20, 20)
        icon.setAlignment(Qt.AlignCenter)
        label = QLabel(title)
        label.setObjectName("SectionTitle")
        header.addWidget(icon)
        header.addWidget(label)
        header.addStretch(1)
        layout.addLayout(header)
        return panel, layout, header

    def _build_quick_start_panel(self) -> QFrame:
        panel, layout, _header = self._panel("fa5s.rocket", "Démarrage rapide")

        steps = QHBoxLayout()
        steps.setSpacing(6)
        for number, (icon_name, title, text, target) in enumerate(QUICK_STEPS, start=1):
            if number > 1:
                arrow = QLabel()
                arrow.setPixmap(
                    qta.icon("fa5s.chevron-right", color=Colors.DARK_MUTED).pixmap(12, 12)
                )
                steps.addWidget(arrow, 0, Qt.AlignVCenter)
            card = StepCard(number, icon_name, title, text)
            card.clicked.connect(lambda target=target: self._on_step_clicked(target))
            self.step_cards.append(card)
            steps.addWidget(card, 1)
        layout.addLayout(steps, 1)

        self.quick_hint = QLabel()
        self.quick_hint.setObjectName("HelpHint")
        self.quick_hint.setWordWrap(True)
        layout.addWidget(self.quick_hint)
        return panel

    def _build_system_panel(self) -> QFrame:
        panel, layout, _header = self._panel("fa5s.project-diagram", "Connexion du système")

        chain = QHBoxLayout()
        chain.setSpacing(4)
        nodes = (
            ("fa5s.laptop", "PC / Interface", None),
            ("fa5s.microchip", "Carte du banc\n(Arduino Mega)", "USB"),
            ("fa5s.memory", "Carte EcoShell\n(carte du prototype)", "RS-485"),
        )
        for icon_name, name, link in nodes:
            if link is not None:
                chain.addWidget(self._chain_link(link))
            chain.addWidget(self._chain_node(icon_name, name), 1)
        layout.addLayout(chain)

        chips = QHBoxLayout()
        chips.setSpacing(14)
        self.board_dot, self.board_state_label = self._status_chip(chips)
        self.frames_dot, self.frames_state_label = self._status_chip(chips)
        self.last_frame_label = QLabel("Dernière trame : --")
        self.last_frame_label.setObjectName("StatusChipText")
        chips.addWidget(self.last_frame_label)
        chips.addStretch(1)
        layout.addLayout(chips)

        diagnostic = QHBoxLayout()
        diagnostic.setSpacing(10)
        self.diagnostic_button = QPushButton("  Lancer le diagnostic")
        self.diagnostic_button.setObjectName("HelpActionButton")
        self.diagnostic_button.setIcon(qta.icon("fa5s.heartbeat", color=Colors.DARK_BLUE))
        self.diagnostic_button.setFixedHeight(24)
        self.diagnostic_button.setCursor(Qt.PointingHandCursor)
        self.diagnostic_button.setToolTip(
            "Envoie PING à la carte et affiche le délai de réponse."
        )
        self.diagnostic_button.clicked.connect(self.diagnostic_requested.emit)
        self.diagnostic_label = QLabel("Diagnostic : pas encore fait")
        self.diagnostic_label.setObjectName("HelpHint")
        self.diagnostic_label.setWordWrap(True)
        diagnostic.addWidget(self.diagnostic_button)
        diagnostic.addWidget(self.diagnostic_label, 1)
        layout.addLayout(diagnostic)
        layout.addStretch(1)
        return panel

    def _chain_node(self, icon_name: str, name: str) -> QFrame:
        node = QFrame()
        node.setObjectName("ChainNode")
        layout = QVBoxLayout(node)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)
        icon = QLabel()
        icon.setPixmap(qta.icon(icon_name, color=Colors.DARK_TEXT).pixmap(22, 22))
        icon.setAlignment(Qt.AlignCenter)
        label = QLabel(name)
        label.setObjectName("ChainNodeText")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon)
        layout.addWidget(label)
        return node

    def _chain_link(self, name: str) -> QWidget:
        link = QWidget()
        layout = QVBoxLayout(link)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        label = QLabel(name)
        label.setObjectName("ChainLinkText")
        label.setAlignment(Qt.AlignCenter)
        arrow = QLabel()
        arrow.setPixmap(qta.icon("fa5s.arrows-alt-h", color=Colors.DARK_BLUE).pixmap(18, 18))
        arrow.setAlignment(Qt.AlignCenter)
        layout.addStretch(1)
        layout.addWidget(label)
        layout.addWidget(arrow)
        layout.addStretch(1)
        return link

    def _status_chip(self, row: QHBoxLayout) -> tuple[QLabel, QLabel]:
        dot = QLabel()
        dot.setFixedSize(9, 9)
        label = QLabel()
        label.setObjectName("StatusChipText")
        chip = QHBoxLayout()
        chip.setSpacing(6)
        chip.addWidget(dot)
        chip.addWidget(label)
        row.addLayout(chip)
        return dot, label

    def _build_commands_panel(self) -> QFrame:
        panel, layout, _header = self._panel("fa5s.cog", "Commandes principales")

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        # 2 + intervalle + 2 = 4 px entre deux lignes quand la page est au plus serré.
        grid.setVerticalSpacing(2)
        roles = _button_roles()
        for index, (icon_name, color, name, effect, available) in enumerate(roles):
            row = self._spread_row(grid, index)
            chip = QFrame()
            chip.setObjectName("CommandChip")
            chip.setFixedSize(160, 26)
            chip_line = QHBoxLayout(chip)
            chip_line.setContentsMargins(8, 0, 6, 0)
            chip_line.setSpacing(6)
            chip_icon = QLabel()
            chip_icon.setPixmap(qta.icon(icon_name, color=color).pixmap(16, 16))
            chip_text = QLabel(name)
            chip_text.setObjectName("CommandChipText")
            chip_line.addWidget(chip_icon)
            chip_line.addWidget(chip_text, 1)
            effect_label = QLabel(effect)
            effect_label.setObjectName("RoleEffect")
            effect_label.setWordWrap(True)
            effect_label.setToolTip(f"Disponible : {available.lower()}")
            chip.setToolTip(f"Disponible : {available.lower()}")
            grid.addWidget(chip, row, 0)
            grid.addWidget(effect_label, row, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid, 1)

        hint = QLabel("Survolez une commande pour savoir quand elle est disponible.")
        hint.setObjectName("HelpHint")
        hint.setWordWrap(True)
        layout.addSpacing(8)
        layout.addWidget(hint)
        return panel

    @staticmethod
    def _spread_row(grid: QGridLayout, index: int) -> int:
        """Ligne de la grille pour l'élément index, avec un intervalle extensible avant lui.

        Comme la procédure : les lignes se répartissent sur toute la hauteur du
        panneau, à écarts égaux, au lieu de laisser du vide en bas.
        """
        if index:
            grid.addItem(
                QSpacerItem(0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding), 2 * index - 1, 0
            )
        return 2 * index

    def _build_colors_panel(self) -> QFrame:
        panel, layout, _header = self._panel("fa5s.palette", "Code couleurs")

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)
        for index, (color, name, meaning) in enumerate(_color_legend()):
            row = self._spread_row(grid, index)
            swatch = QLabel()
            swatch.setFixedSize(14, 14)
            swatch.setStyleSheet(
                f"background-color: {color}; border: none; border-radius: 3px;"
            )
            name_label = QLabel(name)
            name_label.setObjectName("RoleName")
            meaning_label = QLabel(meaning)
            meaning_label.setObjectName("RoleEffect")
            meaning_label.setWordWrap(True)
            grid.addWidget(swatch, row, 0)
            grid.addWidget(name_label, row, 1)
            grid.addWidget(meaning_label, row, 2)
        # Significations alignées sur les textes de « Pages de l'interface » :
        # carré 14 + écart 10 + nom + écart 10 = bouton de page 118 + écart 8.
        grid.setColumnMinimumWidth(1, self.PAGE_BUTTON_WIDTH + 8 - 14 - 10 - 10)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid, 1)
        return panel

    def _build_pages_panel(self) -> QFrame:
        panel, layout, _header = self._panel("fa5s.columns", "Pages de l'interface")

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(2)
        self.page_buttons: dict[str, QPushButton] = {}
        for index, (icon_name, name, role, mode) in enumerate(PAGE_ROLES):
            row = self._spread_row(grid, index)
            button = QPushButton(f"  {name}")
            button.setObjectName("HelpLinkButton")
            button.setIcon(qta.icon(icon_name, color=Colors.DARK_TEXT))
            button.setFixedSize(self.PAGE_BUTTON_WIDTH, 26)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(f"Ouvre la page {name}.")
            button.clicked.connect(lambda _checked=False, mode=mode: self.navigate_requested.emit(mode))
            role_label = QLabel(role)
            role_label.setObjectName("RoleEffect")
            role_label.setWordWrap(True)
            grid.addWidget(button, row, 0)
            grid.addWidget(role_label, row, 1)
            self.page_buttons[mode] = button
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid, 1)
        return panel

    def _build_procedure_panel(self) -> QFrame:
        panel, layout, header = self._panel("fa5s.list-ol", "Procédure détaillée d'un essai")

        self.expand_button = QPushButton("Tout déplier")
        self.expand_button.setObjectName("HelpLinkButton")
        self.expand_button.setCheckable(True)
        self.expand_button.setFixedHeight(24)
        self.expand_button.setCursor(Qt.PointingHandCursor)
        self.expand_button.toggled.connect(self._on_expand_all)
        header.addWidget(self.expand_button)

        # Étapes réparties sur toute la hauteur du panneau (écarts égaux, sans vide en bas).
        # Dépliées, elles défilent dans le panneau seulement : la page Aide reste fixe.
        steps_widget = QWidget()
        steps_widget.setObjectName("ProcedureSteps")
        steps = QVBoxLayout(steps_widget)
        steps.setContentsMargins(0, 0, 4, 0)
        steps.setSpacing(6)
        for number, (icon_name, title, text, points) in enumerate(PROCEDURE_STEPS, start=1):
            item = ProcedureItem(number, icon_name, title, text, points)
            self.procedure_items.append(item)
            if number > 1:
                steps.addStretch(1)
            steps.addWidget(item)

        self.procedure_scroll = QScrollArea()
        self.procedure_scroll.setObjectName("ProcedureScroll")
        self.procedure_scroll.setWidgetResizable(True)
        self.procedure_scroll.setFrameShape(QFrame.NoFrame)
        self.procedure_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.procedure_scroll.setWidget(steps_widget)
        layout.addWidget(self.procedure_scroll, 1)
        return panel

    # --- Liaison avec la fenêtre principale ---

    def _on_step_clicked(self, target: str) -> None:
        """Étape 1 : fenêtre de connexion si la carte n'est pas connectée ; sinon la Supervision."""
        if target == "CONNECT" and not self._connected:
            self.connect_requested.emit()
            return
        self.navigate_requested.emit("SUPERVISION")

    def _on_expand_all(self, expanded: bool) -> None:
        self.expand_button.setText("Tout replier" if expanded else "Tout déplier")
        for item in self.procedure_items:
            item.set_expanded(expanded)

    def set_system_state(
        self, connected: bool, port: str | None, running: bool, paused: bool
    ) -> None:
        """État du banc (fenêtre principale) : étape en cours, liaison et trames."""
        self._connected = connected
        if not connected:
            states = ("current", "pending", "pending", "pending")
            hint = "Étape 1 : cliquez sur la carte « Connecter la carte » ou sur Connecter dans la barre de commandes."
        elif paused:
            states = ("done", "done", "done", "current")
            hint = "Essai suspendu : Démarrer reprend l'essai là où il s'était arrêté."
        elif running:
            states = ("done", "done", "done", "done")
            hint = "Essai en cours : Suspendre fige l'essai, Arrêter le termine et l'archive."
        else:
            states = ("done", "current", "current", "pending")
            hint = "Carte connectée : vérifiez les Messages, réglez les consignes, puis Démarrer."
        for card, state in zip(self.step_cards, states):
            card.set_state(state)
        self.step_cards[0].setToolTip(
            "Ouvre la Supervision." if connected else "Ouvre la fenêtre de connexion."
        )
        for card in self.step_cards[1:]:
            card.setToolTip("Ouvre la Supervision.")
        self.quick_hint.setText(hint)

        if connected:
            board_text = f"Carte : connectée sur {port}" if port else "Carte : connectée"
            board_color = Colors.STATE_NORMAL
        else:
            board_text, board_color = "Carte : non connectée", Colors.STATE_UNAVAILABLE
            self._last_frame_text = ""
            self.last_frame_label.setText("Dernière trame : --")
        self.board_state_label.setText(board_text)
        self._set_dot(self.board_dot, board_color)
        self._update_frames_chip()

    def set_last_frame_time(self, time_text: str) -> None:
        """Heure de la dernière trame reçue (appelée à chaque trame, écrite si elle change)."""
        if time_text == self._last_frame_text:
            return
        first = not self._last_frame_text
        self._last_frame_text = time_text
        self.last_frame_label.setText(f"Dernière trame : {time_text}")
        if first:
            self._update_frames_chip()

    def set_diagnostic_result(self, text: str, ok: bool | None) -> None:
        """Résultat du diagnostic (vert réussi, orange échec, gris en cours)."""
        color = (
            Colors.STATE_NORMAL if ok else Colors.STATE_WARNING
        ) if ok is not None else Colors.DARK_SUBTITLE
        self.diagnostic_label.setText(text)
        self.diagnostic_label.setStyleSheet(f"color: {color};")

    def _update_frames_chip(self) -> None:
        receiving = self._connected and bool(self._last_frame_text)
        self.frames_state_label.setText(
            "Trames : reçues" if receiving else "Trames : indisponibles"
        )
        self._set_dot(
            self.frames_dot,
            Colors.STATE_NORMAL if receiving else Colors.STATE_UNAVAILABLE,
        )

    @staticmethod
    def _set_dot(dot: QLabel, color: str) -> None:
        dot.setStyleSheet(f"background-color: {color}; border: none; border-radius: 4px;")

    # --- Style ---

    def _apply_style(self) -> None:
        buttons = button_role_styles(
            secondary=("HelpActionButton",),
            neutral=("HelpLinkButton",),
            padding="0 10px",
        )
        self.setStyleSheet(
            f"""
            #HelpPage, #HelpContent, #HelpScroll, #ProcedureScroll, #ProcedureSteps {{
                background-color: transparent;
                font-size: {Typography.BODY_SIZE}px;
            }}

            QLabel {{
                background-color: transparent;
                border: none;
            }}

            #HelpPanel {{
                background-color: {Colors.DARK_PANEL};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #SectionTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TITLE_SIZE}px;
                font-weight: {Typography.TITLE_WEIGHT};
            }}

            #HelpHint {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
            }}

            #QuickStep {{
                background-color: {Colors.DARK_PANEL_ALT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 7px;
            }}

            #QuickStep:hover {{
                border-color: {Colors.DARK_BLUE};
            }}

            #QuickStep[state="current"] {{
                background-color: {Colors.INFO_BOX_BG};
                border: 1px solid {Colors.DARK_CYAN};
            }}

            #QuickStep[state="done"] {{
                border: 1px solid {Colors.DARK_SUCCESS_BORDER};
            }}

            #QuickStepTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.PANEL_TITLE_SIZE}px;
                font-weight: {Typography.PANEL_TITLE_WEIGHT};
            }}

            #QuickStepText {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
            }}

            #StepBadge {{
                background-color: {Colors.DARK_PANEL_SOFT};
                color: {Colors.DARK_SUBTITLE};
                border-radius: 13px;
                font-size: 12px;
                font-weight: 800;
            }}

            #StepBadge[state="current"] {{
                background-color: {Colors.DARK_BLUE};
                color: {Colors.ON_ACCENT};
            }}

            #StepBadge[state="done"] {{
                background-color: {Colors.DARK_SUCCESS_BG};
                color: {Colors.STATE_NORMAL};
            }}

            #ChainNode {{
                background-color: {Colors.DARK_PANEL_ALT};
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 7px;
            }}

            #ChainNodeText {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: 650;
            }}

            #ChainLinkText {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.CAPTION_SIZE}px;
                font-weight: 700;
            }}

            #StatusChipText {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
            }}

            #CommandChip {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 6px;
            }}

            #CommandChipText {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: {Typography.INPUT_WEIGHT};
            }}

            #RoleName {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: {Typography.INPUT_WEIGHT};
            }}

            #RoleEffect {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
            }}

            {buttons}

            #HelpActionButton, #HelpLinkButton {{
                text-align: left;
            }}

            #ProcedureItem {{
                background-color: {Colors.DARK_PANEL_ALT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: 6px;
            }}

            #ProcedureHeader {{
                background-color: transparent;
                border: none;
                color: {Colors.DARK_TEXT};
                font-size: {Typography.PANEL_TITLE_SIZE}px;
                font-weight: {Typography.PANEL_TITLE_WEIGHT};
                padding: 0 10px;
                text-align: left;
            }}

            #ProcedureHeader:hover, #ProcedureHeader:checked {{
                color: {Colors.DARK_CYAN};
            }}

            #ProcedureBody {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
                padding: 0 12px 8px 34px;
            }}
            """
        )
