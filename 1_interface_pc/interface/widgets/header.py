"""Bandeau supérieur : logo, date et heure, titre, durée d'essai et état de connexion."""

import qtawesome as qta
from PySide6.QtCore import QDateTime, QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from interface import theme as theme_module
from interface.theme import Colors, Spacing


class HeaderWidget(QFrame):
    """Bandeau supérieur avec logo, titre et durée d'essai."""

    STATUS_WIDTH_DISCONNECTED = 112
    STATUS_WIDTH_CONNECTING = 122
    STATUS_WIDTH_CONNECTED = 96

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("HeaderWidget")
        self.setFixedHeight(Spacing.HEADER_HEIGHT)

        self._build_ui()
        self._apply_style()
        self._update_clock()
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(1000)
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start()
        self.set_connection_status("Non connecté", connected=False)

    def _build_ui(self) -> None:
        """Place le logo et l'horloge à gauche, la durée à droite, le titre au centre."""
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(18, 6, 18, 6)
        root_layout.setSpacing(14)

        left_area = self._build_logo_area()
        right_area = self._build_duration_area()

        root_layout.addWidget(left_area)
        root_layout.addStretch(1)
        root_layout.addWidget(right_area)

        self.title_area = self._build_title_area()
        self.title_area.setParent(self)
        self.title_area.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.title_area.raise_()
        self._position_title_area()

    def resizeEvent(self, event=None) -> None:
        """Recentre le titre quand la fenêtre change de taille."""
        super().resizeEvent(event)
        self._position_title_area()

    def _position_title_area(self) -> None:
        """Centre la zone de titre sur la largeur du bandeau."""
        if not hasattr(self, "title_area"):
            return

        title_width = min(620, max(360, self.width() - 700))
        title_height = self.height() - 14
        self.title_area.setGeometry(
            max(0, (self.width() - title_width) // 2),
            7,
            title_width,
            title_height,
        )

    def _build_logo_area(self) -> QWidget:
        """Zone gauche : logo Henallux (texte de secours) et horloge."""
        container = QWidget()
        container.setObjectName("HeaderSideArea")
        container.setFixedWidth(300)

        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.logo_label = QLabel()
        self.logo_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._load_logo()

        layout.addWidget(self.logo_label)
        layout.addWidget(self._build_clock_area())
        return container

    def _load_logo(self) -> None:
        """Charge la variante Hénallux du thème courant, sans recréer le bandeau."""
        pixmap = QPixmap(str(theme_module.LOGO_PATH))
        if pixmap.isNull():
            self.logo_label.setText("HENALLUX")
            self.logo_label.setObjectName("LogoFallbackLabel")
        else:
            scaled_logo = pixmap.scaled(
                QSize(110, 70),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            self.logo_label.setObjectName("HeaderLogo")
            self.logo_label.setPixmap(scaled_logo)

    def refresh_theme(self) -> None:
        self._load_logo()

    def _build_clock_area(self) -> QWidget:
        """Bloc date et heure."""
        container = QWidget()
        container.setObjectName("HeaderClockArea")

        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.date_label = QLabel()
        self.date_label.setObjectName("HeaderClockText")
        self.time_label = QLabel()
        self.time_label.setObjectName("HeaderClockText")

        layout.addWidget(self._build_clock_row("fa5s.calendar-alt", self.date_label))
        layout.addWidget(self._build_clock_row("fa5s.clock", self.time_label))
        return container

    def _build_clock_row(self, icon_name: str, value_label: QLabel) -> QWidget:
        """Ligne icône + texte de l'horloge."""
        row = QWidget()

        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        icon_label = QLabel()
        icon_label.setObjectName("HeaderClockIcon")
        icon_label.setFixedSize(17, 17)
        icon_label.setPixmap(
            qta.icon(icon_name, color=Colors.DARK_SUBTITLE).pixmap(17, 17)
        )

        value_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(icon_label)
        layout.addWidget(value_label)
        return row

    def _build_title_area(self) -> QWidget:
        """Titre et sous-titre centrés du bandeau."""
        container = QWidget()

        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)

        title_label = QLabel("Supervision du banc d'essai")
        title_label.setObjectName("HeaderTitle")
        title_label.setAlignment(Qt.AlignCenter)
        self.title_label = title_label

        subtitle_label = QLabel("Shell Eco Marathon")
        subtitle_label.setObjectName("HeaderSubtitle")
        subtitle_label.setAlignment(Qt.AlignCenter)

        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        return container

    def _build_duration_area(self) -> QWidget:
        """Zone droite : durée d'essai et état de connexion."""
        container = QWidget()
        container.setObjectName("HeaderSideArea")
        container.setFixedWidth(560)

        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        duration_box = QFrame()
        duration_box.setObjectName("DurationBox")

        duration_layout = QHBoxLayout(duration_box)
        duration_layout.setContentsMargins(12, 6, 12, 6)
        duration_layout.setSpacing(7)

        label = QLabel("Durée d'essai :")
        label.setObjectName("DurationLabel")

        self.duration_value = QLabel("00:00:00")
        self.duration_value.setObjectName("DurationValue")

        duration_layout.addWidget(label)
        duration_layout.addWidget(self.duration_value)

        self.connection_status_label = QLabel("Non connecté")
        self.connection_status_label.setAlignment(Qt.AlignCenter)
        self.connection_status_label.setFixedWidth(self.STATUS_WIDTH_DISCONNECTED)

        layout.addWidget(duration_box)
        layout.addWidget(self.connection_status_label)

        return container

    def set_page_title(self, title: str) -> None:
        """Titre du bandeau : nom de la page affichée."""
        self.title_label.setText(title)

    def set_duration(self, total_seconds: int) -> None:
        """Met à jour la durée affichée dans le header."""
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        self.duration_value.setText(f"{hours:02d}:{minutes:02d}:{seconds:02d}")

    def _update_clock(self) -> None:
        """Rafraîchit la date et l'heure (appelée chaque seconde)."""
        now = QDateTime.currentDateTime()
        weekdays = (
            "Lundi",
            "Mardi",
            "Mercredi",
            "Jeudi",
            "Vendredi",
            "Samedi",
            "Dimanche",
        )
        weekday = weekdays[now.date().dayOfWeek() - 1]
        self.date_label.setText(f"{weekday} {now.toString('dd/MM/yyyy')}")
        self.time_label.setText(now.toString("HH:mm:ss"))

    def set_connection_status(self, text: str, connected: bool = False) -> None:
        """Affiche l'état de la liaison : vert si connecté, rouge sinon."""
        self.connection_status_label.setText("Connecté" if connected else text)
        if connected:
            self.connection_status_label.setFixedWidth(self.STATUS_WIDTH_CONNECTED)
            self.connection_status_label.setStyleSheet(
                f"""
                background-color: {Colors.DARK_SUCCESS_BG};
                border: 1px solid {Colors.DARK_SUCCESS_BORDER};
                border-radius: {Spacing.RADIUS}px;
                color: {Colors.CONNECTED_TEXT};
                font-size: 12px;
                font-weight: 750;
                padding: 8px 12px;
                """
            )
            return

        status_width = (
            self.STATUS_WIDTH_CONNECTING
            if text.lower().startswith("connexion")
            else self.STATUS_WIDTH_DISCONNECTED
        )
        self.connection_status_label.setFixedWidth(status_width)
        self.connection_status_label.setStyleSheet(
            f"""
            background-color: {Colors.DARK_DANGER_BG};
            border: 1px solid {Colors.DARK_DANGER_BORDER};
            border-radius: {Spacing.RADIUS}px;
            color: {Colors.DISCONNECTED_TEXT};
            font-size: 12px;
            font-weight: 750;
            padding: 8px 12px;
            """
        )

    def _apply_style(self) -> None:
        """Applique la feuille de style du bandeau."""
        self.setStyleSheet(
            f"""
            #HeaderWidget {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.BAR_GRADIENT_START},
                    stop: 1 {Colors.DARK_BACKGROUND}
                );
                border-bottom: 1px solid {Colors.DARK_BORDER};
            }}

            #HeaderSideArea {{
                background: transparent;
            }}

            #HeaderTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 24px;
                font-weight: 760;
            }}

            #HeaderSubtitle {{
                color: {Colors.DARK_CYAN};
                font-size: 15px;
                font-weight: 450;
            }}

            #LogoFallbackLabel {{
                color: {Colors.DARK_TEXT};
                font-size: 26px;
                font-weight: 900;
            }}

            #HeaderClockArea {{
                background: transparent;
            }}

            #HeaderClockText {{
                color: {Colors.DARK_TEXT};
                font-size: 13px;
                font-weight: 760;
            }}

            #HeaderClockIcon {{
                border: none;
            }}

            #DurationBox {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS + 2}px;
            }}

            #DurationLabel {{
                color: {Colors.DARK_TEXT};
                font-size: 12px;
                font-weight: 700;
            }}

            #DurationValue {{
                color: {Colors.DARK_CYAN};
                font-size: 14px;
                font-weight: 850;
            }}
            """
        )
