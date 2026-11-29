"""Barre de navigation latérale : Supervision, Analyse, Historique, Paramètres, Aide."""

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from interface import theme as theme_module
from interface.theme import Colors, Spacing


class SidebarButton(QToolButton):
    """Bouton de navigation compact pour la barre verticale."""

    def __init__(self, text: str, icon_name: str) -> None:
        super().__init__()
        self.full_text = text
        self.icon_name = icon_name
        self.setText(text)
        self.setIcon(qta.icon(icon_name, color=Colors.DARK_SUBTITLE))
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)
        self.setIconSize(QSize(21, 21))
        self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(62)

    def set_collapsed(self, collapsed: bool) -> None:
        """Masque le texte quand la barre est repliée (icône seule)."""
        self.setText("" if collapsed else self.full_text)
        self.setToolButtonStyle(
            Qt.ToolButtonIconOnly if collapsed else Qt.ToolButtonTextUnderIcon
        )


class SidebarWidget(QFrame):
    """Navigation gauche pliable."""

    supervision_requested = Signal()
    tracer_requested = Signal()
    settings_requested = Signal()
    history_requested = Signal()
    help_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("SidebarWidget")
        self.collapsed = False
        self.setFixedWidth(Spacing.SIDEBAR_WIDTH)

        self._build_ui()
        self._apply_style()
        self.set_current_mode("SUPERVISION")

    def _build_ui(self) -> None:
        """Crée le bouton de repli, les boutons de navigation et le logo."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 8, 5, 12)
        layout.setSpacing(4)

        self.toggle_button = QPushButton()
        self.toggle_button.setObjectName("SidebarToggle")
        self.toggle_button.setCursor(Qt.PointingHandCursor)
        self.toggle_button.setFixedSize(32, 28)
        self.toggle_button.clicked.connect(self.toggle_collapsed)

        toggle_row = QWidget()
        toggle_layout = QVBoxLayout(toggle_row)
        toggle_layout.setContentsMargins(0, 0, 0, 6)
        toggle_layout.addWidget(self.toggle_button, 0, Qt.AlignRight)
        layout.addWidget(toggle_row)

        self.supervision_button = SidebarButton("Supervision", "fa5s.tachometer-alt")
        self.tracer_button = SidebarButton("Analyse", "fa5s.chart-line")
        self.history_button = SidebarButton("Historique", "fa5s.history")
        self.settings_button = SidebarButton("Paramètres", "fa5s.cog")
        self.help_button = SidebarButton("Aide", "fa5s.question-circle")
        self.buttons = (
            self.supervision_button,
            self.tracer_button,
            self.settings_button,
            self.history_button,
            self.help_button,
        )

        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        for button in self.buttons:
            self.button_group.addButton(button)
            button.toggled.connect(lambda _checked=False: self._sync_button_icons())

        self.supervision_button.clicked.connect(self.supervision_requested.emit)
        self.tracer_button.clicked.connect(self.tracer_requested.emit)
        self.settings_button.clicked.connect(self.settings_requested.emit)
        self.history_button.clicked.connect(self.history_requested.emit)
        self.help_button.clicked.connect(self.help_requested.emit)

        for button in self.buttons:
            layout.addWidget(button)

        layout.addStretch(1)

        self.brand_frame = QFrame()
        self.brand_frame.setObjectName("SidebarBrandFrame")
        brand_layout = QVBoxLayout(self.brand_frame)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(0)

        self.brand_label = QLabel()
        self.brand_label.setObjectName("SidebarBrand")
        self.brand_label.setAlignment(Qt.AlignCenter)
        self.brand_label.setFixedHeight(156)
        self._load_brand_image()
        brand_layout.addWidget(self.brand_label)
        layout.addWidget(self.brand_frame)

        self._update_toggle_icon()

    def _load_brand_image(self) -> None:
        """Charge la variante Shell/voiture du thème (texte de secours si absent)."""
        pixmap = QPixmap(str(theme_module.SHELL_ECO_IMAGE_PATH))
        if pixmap.isNull():
            self.brand_label.setText("Shell\nEco-marathon")
            return

        scaled_pixmap = pixmap.scaled(
            QSize(114, 154),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.brand_label.setPixmap(scaled_pixmap)

    def refresh_theme(self) -> None:
        self._load_brand_image()

    def toggle_collapsed(self) -> None:
        """Replie ou déplie la barre latérale."""
        self.collapsed = not self.collapsed
        self.setFixedWidth(
            Spacing.SIDEBAR_COLLAPSED_WIDTH
            if self.collapsed
            else Spacing.SIDEBAR_WIDTH
        )

        for button in self.buttons:
            button.set_collapsed(self.collapsed)

        self.brand_frame.setVisible(not self.collapsed)
        self._update_toggle_icon()

    def set_current_mode(self, mode: str) -> None:
        """Coche le bouton de la page affichée."""
        mode = mode.upper()
        self.button_group.setExclusive(False)
        for button in self.buttons:
            button.setChecked(False)
        self.button_group.setExclusive(True)

        mapping = {
            "SUPERVISION": self.supervision_button,
            "TRACER": self.tracer_button,
            "SETTINGS": self.settings_button,
            "HISTORY": self.history_button,
            "HELP": self.help_button,
        }
        selected = mapping.get(mode)
        if selected is not None:
            selected.setChecked(True)

        self._sync_button_icons()

    def _sync_button_icons(self) -> None:
        """Éclaircit l'icône du bouton actif, assombrit les autres."""
        for button in self.buttons:
            icon_color = Colors.DARK_TEXT if button.isChecked() else Colors.DARK_SUBTITLE
            button.setIcon(qta.icon(button.icon_name, color=icon_color))

    def _update_toggle_icon(self) -> None:
        """Oriente le chevron selon l'état replié ou déplié."""
        icon_name = "fa5s.chevron-right" if self.collapsed else "fa5s.chevron-left"
        self.toggle_button.setIcon(qta.icon(icon_name, color=Colors.DARK_TEXT))

    def _apply_style(self) -> None:
        """Applique la feuille de style de la barre latérale."""
        self.setStyleSheet(
            f"""
            #SidebarWidget {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 0,
                    stop: 0 {Colors.SIDEBAR_GRADIENT_START},
                    stop: 1 {Colors.DARK_SIDEBAR}
                );
                border-right: 1px solid {Colors.DARK_BORDER};
            }}

            #SidebarToggle {{
                background-color: {Colors.DARK_PANEL_SOFT};
                border: none;
                border-radius: 8px;
            }}

            #SidebarToggle:hover {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
            }}

            QToolButton {{
                background-color: transparent;
                border: none;
                border-radius: 4px;
                color: {Colors.DARK_TEXT};
                font-size: 7.5pt;
                font-weight: 500;
                padding: 5px 3px;
            }}

            QToolButton:hover {{
                background-color: {Colors.DARK_SIDEBAR_HOVER};
            }}

            QToolButton:checked {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 0,
                    stop: 0 {Colors.DARK_SIDEBAR_SELECTED},
                    stop: 1 {Colors.SELECTED_GRADIENT_END}
                );
                border: 1px solid {Colors.DARK_BLUE};
                border-left: 3px solid {Colors.DARK_BLUE};
                color: {Colors.SELECTION_TEXT};
            }}

            #SidebarBrandFrame {{
                background-color: transparent;
                border: none;
                border-radius: 0;
            }}

            #SidebarBrand {{
                background-color: transparent;
                color: {Colors.DARK_TEXT};
                font-size: 12px;
                font-weight: 700;
                padding: 6px 0;
            }}
            """
        )
