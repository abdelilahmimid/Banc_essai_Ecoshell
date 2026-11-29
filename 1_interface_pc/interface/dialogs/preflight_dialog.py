"""Checklist opérateur avant essai (activée par ENABLE_PREFLIGHT dans main.py)."""

from __future__ import annotations

from math import cos, pi, sin

import qtawesome as qta
from PySide6.QtCore import QDateTime, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from interface.theme import (
    CHECK_ICON_PATH,
    EMECOT_IMAGE_PATH,
    THEME_LIGHT,
    Colors,
    Spacing,
    current_theme,
    qcolor,
    rgba,
)
from interface.widgets.components import ElidedLabel


class GearAnimationWidget(QWidget):
    """Animation simple de deux engrenages pour l'ecran de pre-lancement."""

    BIG_GEAR_TEETH = 22
    SMALL_GEAR_TEETH = 20
    CONTACT_ANGLE_DEGREES = 140.0
    TOOTH_CENTER_FRACTION = 0.36
    VALLEY_CENTER_FRACTION = 0.89

    def __init__(self) -> None:
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(390, 310)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.primary_angle = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._advance)

    def set_running(self, running: bool) -> None:
        """Démarre ou arrête la rotation des engrenages."""
        if running and not self.timer.isActive():
            self.timer.start()
            return

        if not running and self.timer.isActive():
            self.timer.stop()

    def _advance(self) -> None:
        """Fait tourner l'engrenage principal d'un pas et redessine."""
        self.primary_angle = (self.primary_angle + 1.7) % 360
        self.update()

    def paintEvent(self, _event) -> None:
        """Dessine le fond, la grille, les orbites et les deux engrenages."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect()
        gear_backdrop = QRadialGradient(
            QPointF(rect.width() * 0.42, rect.height() * 0.44),
            max(rect.width(), rect.height()) * 0.66,
        )
        gear_backdrop.setColorAt(0.0, qcolor(Colors.DARK_BACKGROUND, 120))
        gear_backdrop.setColorAt(0.48, qcolor(Colors.BAR_GRADIENT_START, 48))
        gear_backdrop.setColorAt(0.82, qcolor(Colors.DARK_BACKGROUND, 0))
        gear_backdrop.setColorAt(1.0, qcolor(Colors.DARK_BACKGROUND, 0))
        painter.fillRect(rect, gear_backdrop)

        scale = max(0.72, min(rect.width() / 470.0, rect.height() / 355.0))
        big_outer = 91.0 * scale
        small_outer = 78.0 * scale

        big_center = QPointF(rect.width() * 0.62, rect.height() * 0.34)
        center_distance = (big_outer + small_outer) * 0.875
        contact_angle = self.CONTACT_ANGLE_DEGREES * pi / 180
        small_center = QPointF(
            big_center.x() + cos(contact_angle) * center_distance,
            big_center.y() + sin(contact_angle) * center_distance,
        )
        big_rotation = (
            self.primary_angle
            + self.CONTACT_ANGLE_DEGREES
            - self._tooth_center_angle(self.BIG_GEAR_TEETH)
        ) % 360
        small_rotation = (
            self.CONTACT_ANGLE_DEGREES
            + 180
            - self._valley_center_angle(self.SMALL_GEAR_TEETH)
            - self.primary_angle * self.BIG_GEAR_TEETH / self.SMALL_GEAR_TEETH
        ) % 360

        self._draw_background_glow(painter, big_center, big_outer * 2.35)
        self._draw_background_glow(painter, small_center, small_outer * 2.25)
        self._draw_particles(painter)
        self._draw_grid(painter)

        self._draw_orbit(
            painter,
            big_center,
            big_outer + 37 * scale,
            big_rotation,
            clockwise=True,
        )
        self._draw_orbit(
            painter,
            small_center,
            small_outer + 36 * scale,
            small_rotation + 35,
            clockwise=False,
        )
        self._draw_gear_shadow(
            painter,
            big_center,
            big_outer,
            self.BIG_GEAR_TEETH,
            big_rotation,
        )
        self._draw_gear_shadow(
            painter,
            small_center,
            small_outer,
            self.SMALL_GEAR_TEETH,
            small_rotation,
        )
        self._draw_gear(
            painter,
            big_center,
            big_outer,
            self.BIG_GEAR_TEETH,
            big_rotation,
        )
        self._draw_gear(
            painter,
            small_center,
            small_outer,
            self.SMALL_GEAR_TEETH,
            small_rotation,
        )

    def _tooth_center_angle(self, teeth: int) -> float:
        """Angle du milieu d'une dent, pour caler l'engrènement."""
        return self.TOOTH_CENTER_FRACTION * 360.0 / teeth

    def _valley_center_angle(self, teeth: int) -> float:
        """Angle du milieu d'un creux, pour caler l'engrènement."""
        return self.VALLEY_CENTER_FRACTION * 360.0 / teeth

    def _draw_background_glow(
        self,
        painter: QPainter,
        center: QPointF,
        radius: float,
    ) -> None:
        """Halo bleu radial derrière un engrenage."""
        glow = QRadialGradient(center, radius)
        glow.setColorAt(0.0, QColor(12, 102, 180, 78))
        glow.setColorAt(0.42, QColor(4, 45, 85, 44))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, radius, radius)

    def _draw_particles(self, painter: QPainter) -> None:
        """Petits points lumineux fixes en arrière-plan."""
        painter.setPen(Qt.NoPen)
        for index in range(56):
            x = (index * 73 + 29) % max(1, self.width())
            y = (index * 41 + 17) % max(1, self.height())
            if y > self.height() * 0.82:
                continue

            alpha = 24 + (index % 5) * 15
            radius = 0.75 + (index % 3) * 0.25
            painter.setBrush(qcolor(Colors.DARK_BLUE, alpha))
            painter.drawEllipse(QPointF(float(x), float(y)), radius, radius)

    def _draw_grid(self, painter: QPainter) -> None:
        """Grille en perspective dans le bas du panneau."""
        horizon = self.height() * 0.58
        pen = QPen(qcolor(Colors.DARK_BLUE, 32), 1)
        painter.setPen(pen)

        vanishing = QPointF(self.width() * 0.53, horizon - 38)
        columns = 12
        for index in range(columns + 1):
            bottom_x = (self.width() / columns) * index
            painter.drawLine(QPointF(bottom_x, self.height()), vanishing)

        y = horizon
        gap = 23.0
        while y < self.height():
            painter.drawLine(QPointF(0, y), QPointF(self.width(), y))
            gap *= 1.18
            y += gap

    def _draw_orbit(
        self,
        painter: QPainter,
        center: QPointF,
        radius: float,
        angle: float,
        clockwise: bool,
    ) -> None:
        """Arc lumineux autour d'un engrenage, terminé par une flèche."""
        orbit_rect = QRectF(
            center.x() - radius,
            center.y() - radius,
            radius * 2,
            radius * 2,
        )
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(qcolor(Colors.DARK_BLUE, 45), 8))
        painter.drawArc(orbit_rect, int((angle + 22) * 16), int(230 * 16))
        painter.setPen(QPen(qcolor(Colors.DARK_BLUE, 115), 2.2))
        painter.drawArc(orbit_rect, int((angle + 24) * 16), int(232 * 16))
        painter.setPen(QPen(qcolor(Colors.DARK_CYAN, 185), 1.2))
        painter.drawArc(orbit_rect, int((angle + 32) * 16), int(70 * 16))

        arrow_angle = (angle + (306 if clockwise else 148)) * pi / 180
        arrow = QPointF(
            center.x() + cos(arrow_angle) * radius,
            center.y() + sin(arrow_angle) * radius,
        )
        self._draw_arrow_head(painter, arrow, arrow_angle + (0 if clockwise else pi))

    def _draw_arrow_head(
        self,
        painter: QPainter,
        tip: QPointF,
        angle: float,
    ) -> None:
        """Pointe de flèche triangulaire au bout d'une orbite."""
        length = 15.0
        width = 8.0
        back = QPointF(tip.x() - cos(angle) * length, tip.y() - sin(angle) * length)
        normal = QPointF(-sin(angle), cos(angle))
        arrow = QPolygonF(
            (
                tip,
                QPointF(back.x() + normal.x() * width, back.y() + normal.y() * width),
                QPointF(back.x() - normal.x() * width, back.y() - normal.y() * width),
            )
        )
        painter.setBrush(qcolor(Colors.DARK_CYAN, 190))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(arrow)

    def _gear_polygon(
        self,
        outer_radius: float,
        teeth: int,
    ) -> QPolygonF:
        """Contour d'un engrenage centré sur l'origine."""
        root_radius = outer_radius * 0.76
        flank_radius = outer_radius * 0.89
        points = QPolygonF()
        for tooth in range(teeth):
            base_angle = (tooth / teeth) * 2 * pi
            for fraction, radius in (
                (0.00, root_radius),
                (0.14, flank_radius),
                (0.24, outer_radius),
                (0.48, outer_radius),
                (0.62, flank_radius),
                (0.78, root_radius),
            ):
                point_angle = base_angle + fraction * (2 * pi / teeth)
                points.append(
                    QPointF(
                        cos(point_angle) * radius,
                        sin(point_angle) * radius,
                    )
                )
        return points

    def _draw_gear_shadow(
        self,
        painter: QPainter,
        center: QPointF,
        outer_radius: float,
        teeth: int,
        angle: float,
    ) -> None:
        """Ombre portée, décalée, d'un engrenage."""
        painter.save()
        painter.translate(center + QPointF(8, 9))
        painter.rotate(angle)
        painter.setBrush(QColor(0, 0, 0, 95))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(self._gear_polygon(outer_radius, teeth))
        painter.restore()

    def _draw_gear(
        self,
        painter: QPainter,
        center: QPointF,
        outer_radius: float,
        teeth: int,
        angle: float,
    ) -> None:
        """Dessine un engrenage : dents, anneau, moyeu et alésage."""
        ring_radius = outer_radius * 0.64
        hub_radius = outer_radius * 0.36
        hole_radius = outer_radius * 0.17
        points = self._gear_polygon(outer_radius, teeth)

        painter.save()
        painter.translate(center)
        painter.rotate(angle)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(qcolor(Colors.DARK_CYAN, 44), 18))
        painter.drawPolygon(points)
        painter.setPen(QPen(qcolor(Colors.DARK_BLUE, 78), 9))
        painter.drawPolygon(points)

        body_gradient = QRadialGradient(QPointF(0, 0), outer_radius)
        body_gradient.setColorAt(0.0, QColor(Colors.GEAR_BODY_CENTER))
        body_gradient.setColorAt(0.62, QColor(Colors.GEAR_BODY_MIDDLE))
        body_gradient.setColorAt(1.0, QColor(Colors.GEAR_BODY_EDGE))
        painter.setBrush(body_gradient)
        painter.setPen(QPen(qcolor(Colors.DARK_CYAN, 235), 2.5))
        painter.drawPolygon(points)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(qcolor(Colors.DARK_BLUE, 90), 9))
        painter.drawEllipse(QPointF(0, 0), ring_radius, ring_radius)
        painter.setPen(QPen(qcolor(Colors.DARK_BLUE, 150), 1.4))
        painter.drawEllipse(QPointF(0, 0), ring_radius, ring_radius)

        hub_gradient = QRadialGradient(QPointF(-hub_radius * 0.25, -hub_radius * 0.25), hub_radius)
        hub_gradient.setColorAt(0.0, QColor(Colors.GEAR_HUB_LIGHT))
        hub_gradient.setColorAt(1.0, QColor(Colors.GEAR_HUB_DARK))
        painter.setBrush(hub_gradient)
        painter.setPen(QPen(qcolor(Colors.DARK_CYAN, 210), 1.9))
        painter.drawEllipse(QPointF(0, 0), hub_radius, hub_radius)

        painter.setBrush(QColor(Colors.DARK_BACKGROUND))
        painter.setPen(QPen(qcolor(Colors.DARK_BLUE, 210), 1.5))
        painter.drawEllipse(QPointF(0, 0), hole_radius, hole_radius)

        painter.restore()


class PhotoBackgroundFrame(QFrame):
    """Photo avec un voile adapté au thème pour garder les contrôles lisibles."""

    def __init__(self, image_path) -> None:
        super().__init__()
        self._pixmap = QPixmap(str(image_path))

    def paintEvent(self, _event) -> None:
        """Dessine la photo en plein cadre puis un voile léger en clair, sombre en foncé."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = self.rect()

        painter.fillRect(rect, qcolor(Colors.DARK_BACKGROUND))
        if not self._pixmap.isNull() and rect.width() > 0 and rect.height() > 0:
            scaled = self._pixmap.scaled(
                rect.size(),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            x = int((rect.width() - scaled.width()) / 2)
            y = int((rect.height() - scaled.height()) / 2)
            painter.drawPixmap(x, y, scaled)

        overlay = QLinearGradient(0, 0, rect.width(), rect.height())
        start_alpha, middle_alpha, end_alpha = (
            (56, 24, 64) if current_theme() == THEME_LIGHT else (132, 76, 142)
        )
        overlay.setColorAt(0.0, qcolor(Colors.DARK_BACKGROUND, start_alpha))
        overlay.setColorAt(0.48, qcolor(Colors.BAR_GRADIENT_START, middle_alpha))
        overlay.setColorAt(1.0, qcolor(Colors.DARK_BACKGROUND, end_alpha))
        painter.fillRect(rect, overlay)


class PreflightCheckRow(QFrame):
    """Ligne de confirmation opérateur : case à cocher et état de confirmation."""
    validated_changed = Signal()

    def __init__(self, title: str, accent_color: str) -> None:
        super().__init__()
        self.setObjectName("PreflightCheckRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setProperty("validated", False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 7, 16, 7)
        layout.setSpacing(7)

        self.checkbox = QCheckBox()
        self.checkbox.setObjectName("PreflightCheckBox")
        self.checkbox.setCursor(Qt.PointingHandCursor)
        self.checkbox.toggled.connect(self._sync_state)
        self.checkbox.toggled.connect(lambda _checked=False: self.validated_changed.emit())

        accent = QFrame()
        accent.setFixedSize(3, 42)
        accent.setStyleSheet(
            f"""
            background-color: {accent_color};
            border: none;
            border-radius: 2px;
            """
        )

        title_label = ElidedLabel(title)
        title_label.setObjectName("PreflightCheckTitle")
        title_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.status_label = QLabel("À confirmer")
        self.status_label.setObjectName("PreflightStatusPill")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setFixedSize(86, 25)

        layout.addWidget(self.checkbox)
        layout.addWidget(accent)
        layout.addWidget(title_label)
        layout.addWidget(self.status_label)

        self._sync_state(False)

    def is_validated(self) -> bool:
        """Vrai si le contrôle est coché."""
        return self.checkbox.isChecked()

    def reset(self) -> None:
        """Décoche le contrôle."""
        self.checkbox.setChecked(False)

    def mousePressEvent(self, event) -> None:
        """Un clic n'importe où sur la ligne coche ou décoche."""
        if event.button() == Qt.LeftButton:
            self.checkbox.toggle()
            event.accept()
            return

        super().mousePressEvent(event)

    def _sync_state(self, checked: bool) -> None:
        """Met à jour le style et l'état de confirmation manuelle."""
        self.setProperty("validated", checked)
        self.status_label.setProperty("validated", checked)
        self.status_label.setText("Confirmé" if checked else "À confirmer")

        self.style().unpolish(self)
        self.style().polish(self)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)


class PreflightDialog(QDialog):
    """Checklist opérateur obligatoire avant l'ouverture de la supervision."""

    # Ordre du travail sur le banc : mécanique, câblage, secteur, PC, sécurité.
    # La liaison USB elle-même est vérifiée ensuite par l'interface (Connecter).
    CHECKS = (
        ("Véhicule bien serré et bloqué sur le banc", Colors.ORANGE),
        ("Roue motrice posée et alignée sur le rouleau", Colors.STATE_ATTENTION),
        ("Frein mécanique essayé : il serre et se desserre", Colors.STATE_CRITICAL),
        ("Carte du véhicule reliée à la carte du banc (câble RS-485)", Colors.DARK_BLUE),
        ("Banc branché sur le secteur 230 V / 50 Hz, alimentation stable", Colors.DARK_CYAN),
        ("Câble USB branché entre la carte du banc et ce PC", Colors.STATE_INFO),
        ("Éléments tournants sous protection, personne à côté", Colors.STATE_NORMAL),
    )

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("PreflightDialog")
        self.setWindowTitle("Checklist opérateur avant essai")
        self.resize(1280, 720)
        self.setMinimumSize(980, 620)

        self.check_rows: list[PreflightCheckRow] = []
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(1000)
        self.clock_timer.timeout.connect(self._update_clock)

        self._build_ui()
        self._apply_style()
        self._update_clock()
        self._update_progress()
        self.clock_timer.start()

    def _build_ui(self) -> None:
        """Assemble l'en-tête, le panneau photo (animation + contrôles) et les boutons."""
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        container = QFrame()
        container.setObjectName("PreflightContainer")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(14, 14, 14, 14)
        container_layout.setSpacing(12)

        container_layout.addLayout(self._build_header())

        content_panel = PhotoBackgroundFrame(EMECOT_IMAGE_PATH)
        content_panel.setObjectName("PreflightContentPanel")

        content_layout = QHBoxLayout(content_panel)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self._build_animation_panel(), 30)
        content_layout.addWidget(self._build_checks_panel(), 70)
        container_layout.addWidget(content_panel, 1)

        container_layout.addLayout(self._build_actions())
        root.addWidget(container)

    def _build_header(self) -> QHBoxLayout:
        """Titre centré et horloge à droite."""
        header = QHBoxLayout()
        header.setSpacing(12)

        title_block = QVBoxLayout()
        title_block.setSpacing(0)
        title = QLabel("Checklist opérateur avant essai")
        title.setObjectName("PreflightTitle")
        title.setAlignment(Qt.AlignCenter)
        subtitle = QLabel("Confirmations manuelles — l'interface ne vérifie pas physiquement les équipements.")
        subtitle.setObjectName("PreflightSubtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        title_block.addWidget(title, 0, Qt.AlignCenter)
        title_block.addWidget(subtitle, 0, Qt.AlignCenter)

        self.date_label = QLabel()
        self.date_label.setObjectName("PreflightDate")
        self.time_label = QLabel()
        self.time_label.setObjectName("PreflightDate")

        left_balance = QWidget()
        left_balance.setFixedWidth(180)

        clock_block = QWidget()
        clock_block.setObjectName("PreflightClockBlock")
        clock_block.setFixedWidth(180)

        date_block = QVBoxLayout()
        date_block.setContentsMargins(0, 0, 0, 0)
        date_block.setSpacing(6)
        date_block.addWidget(
            self._icon_text("fa5s.calendar-alt", self.date_label),
            0,
            Qt.AlignRight,
        )
        date_block.addWidget(
            self._icon_text("fa5s.clock", self.time_label),
            0,
            Qt.AlignRight,
        )

        clock_block.setLayout(date_block)

        header.addWidget(left_balance)
        header.addStretch(1)
        header.addLayout(title_block)
        header.addStretch(1)
        header.addWidget(clock_block)
        return header

    def _icon_text(self, icon_name: str, label: QLabel) -> QWidget:
        """Petite ligne icône + texte pour l'horloge."""
        widget = QWidget()
        widget.setFixedWidth(124)
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        icon_label = QLabel()
        icon_label.setFixedWidth(18)
        icon_label.setPixmap(qta.icon(icon_name, color=Colors.DARK_SUBTITLE).pixmap(18, 18))
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(icon_label)
        layout.addWidget(label)
        return widget

    def _build_animation_panel(self) -> QFrame:
        """Panneau gauche : engrenages animés et barre de progression."""
        panel = QFrame()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 10, 8, 12)
        layout.setSpacing(8)

        self.gears = GearAnimationWidget()

        self.progress_caption = QLabel(
            f"0 / {len(self.CHECKS)} confirmations opérateur cochées."
        )
        self.progress_caption.setObjectName("PreflightProgressCaption")
        self.progress_caption.setAlignment(Qt.AlignCenter)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(8)
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("PreflightProgressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)
        self.progress_value = QLabel("0%")
        self.progress_value.setObjectName("PreflightProgressValue")
        self.progress_value.setFixedWidth(38)
        progress_row.addWidget(self.progress_bar, 1)
        progress_row.addWidget(self.progress_value)

        layout.addWidget(self.gears, 1)
        layout.addWidget(self.progress_caption)
        layout.addLayout(progress_row)
        return panel

    def _build_checks_panel(self) -> QFrame:
        """Panneau droit : note de portée et confirmations de CHECKS."""
        panel = QFrame()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        checklist_note = QLabel(
            "Cochez chaque ligne après vérification manuelle. Ces cases ne déclenchent aucun test des équipements."
        )
        checklist_note.setObjectName("PreflightChecklistNote")
        checklist_note.setWordWrap(True)
        layout.addWidget(checklist_note)

        for title, accent_color in self.CHECKS:
            row = PreflightCheckRow(title, accent_color)
            row.validated_changed.connect(self._update_progress)
            self.check_rows.append(row)
            layout.addWidget(row)

        layout.addStretch(1)
        return panel

    def _build_actions(self) -> QHBoxLayout:
        """Boutons Quitter, Relancer et Lancer."""
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(18)

        self.quit_button = QPushButton(
            qta.icon("fa5s.power-off", color=Colors.DARK_TEXT),
            "Quitter",
        )
        self.quit_button.setObjectName("PreflightQuitButton")
        self.quit_button.clicked.connect(self.reject)

        self.retry_button = QPushButton(
            qta.icon("fa5s.sync-alt", color=Colors.DARK_BLUE),
            "Relancer",
        )
        self.retry_button.setObjectName("PreflightRetryButton")
        self.retry_button.clicked.connect(self._reset_checks)

        self.launch_button = QPushButton(
            qta.icon("fa5s.play", color=Colors.DARK_TEXT),
            "Lancer",
        )
        self.launch_button.setObjectName("PreflightLaunchButton")
        self.launch_button.clicked.connect(self.accept)

        for button in (self.quit_button, self.retry_button, self.launch_button):
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedWidth(145)
            button.setMinimumHeight(40)
            button.setIconSize(QSize(18, 18))

        actions.addStretch(1)
        actions.addWidget(self.quit_button)
        actions.addWidget(self.retry_button)
        actions.addWidget(self.launch_button)
        return actions

    def _update_clock(self) -> None:
        """Rafraîchit la date et l'heure."""
        now = QDateTime.currentDateTime()
        self.date_label.setText(now.toString("dd/MM/yyyy"))
        self.time_label.setText(now.toString("HH:mm:ss"))

    def _update_progress(self) -> None:
        """Met à jour le nombre de confirmations ; « Lancer » exige toutes les cases cochées."""
        total = len(self.check_rows)
        checked = sum(row.is_validated() for row in self.check_rows)
        percent = round((checked / total) * 100) if total else 0
        complete = checked == total

        self.progress_bar.setValue(percent)
        self.progress_value.setText(f"{percent}%")
        self.gears.set_running(checked > 0)
        self.launch_button.setEnabled(complete)
        self.launch_button.setProperty("ready", complete)
        self.progress_caption.setText(
            f"{checked} / {total} confirmations opérateur cochées."
        )

        self.launch_button.style().unpolish(self.launch_button)
        self.launch_button.style().polish(self.launch_button)

    def _reset_checks(self) -> None:
        """Décoche tous les contrôles."""
        for row in self.check_rows:
            row.reset()
        self._update_progress()

    def _apply_style(self) -> None:
        """Applique la feuille de style de l'écran."""
        check_icon = CHECK_ICON_PATH.as_posix()
        self.setStyleSheet(
            f"""
            #PreflightDialog {{
                background-color: {Colors.DARK_BACKGROUND};
            }}

            #PreflightContainer {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 1,
                    stop: 0 {Colors.DARK_BACKGROUND},
                    stop: 0.54 {Colors.PREFLIGHT_PANEL_MID},
                    stop: 1 {Colors.DARK_BACKGROUND}
                );
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 12px;
            }}

            #PreflightTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 21px;
                font-weight: 760;
                border: none;
            }}

            #PreflightSubtitle {{
                color: {Colors.DARK_CYAN};
                font-size: 14px;
                font-weight: 450;
                border: none;
            }}

            #PreflightChecklistNote {{
                color: {Colors.DARK_TEXT};
                font-size: 13px;
                font-weight: 650;
                padding: 4px 2px 8px 2px;
                border: none;
                background: transparent;
            }}

            #PreflightClockBlock {{
                background-color: transparent;
                border: none;
                border-radius: 0;
                padding: 8px 12px;
            }}

            #PreflightDate {{
                color: {Colors.PREFLIGHT_DATE};
                font-size: 13px;
                font-weight: 650;
                border: none;
            }}

            #PreflightContentPanel {{
                background-color: transparent;
                border: none;
                border-radius: {Spacing.RADIUS}px;
            }}

            #PreflightCheckRow {{
                background-color: {rgba(Colors.PREFLIGHT_ROW, 152)};
                border: none;
                border-radius: 8px;
            }}

            #PreflightCheckRow[validated="true"] {{
                background-color: {rgba(Colors.PREFLIGHT_ROW_OK, 160)};
            }}

            #PreflightCheckBox::indicator {{
                width: 28px;
                height: 28px;
                border: 2px solid {Colors.DARK_MUTED};
                border-radius: 6px;
                background-color: {rgba(Colors.PREFLIGHT_CHECK_BG, 210)};
            }}

            #PreflightCheckBox::indicator:hover {{
                border-color: {Colors.DARK_BLUE};
            }}

            #PreflightCheckBox::indicator:checked {{
                image: url({check_icon});
                border-color: {Colors.PREFLIGHT_CHECK_OK};
                background-color: {Colors.PREFLIGHT_CHECK_FILL};
            }}

            #PreflightCheckTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 15px;
                font-weight: 850;
                border: none;
            }}

            #PreflightStatusPill {{
                color: {Colors.PREFLIGHT_PENDING};
                background-color: transparent;
                border: 1px solid {Colors.PREFLIGHT_PENDING_BORDER};
                border-radius: 7px;
                font-size: 12px;
                font-weight: 800;
            }}

            #PreflightStatusPill[validated="true"] {{
                color: {Colors.START_ICON};
                background-color: {Colors.DARK_SUCCESS_BG};
                border-color: {Colors.DARK_SUCCESS_BORDER};
            }}

            #PreflightProgressCaption {{
                color: {Colors.DARK_TEXT};
                font-size: 14px;
                font-weight: 650;
                border: none;
            }}

            #PreflightProgressValue {{
                color: {Colors.DARK_TEXT};
                font-size: 16px;
                font-weight: 850;
                border: none;
            }}

            #PreflightProgressBar {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 8px;
                height: 16px;
            }}

            #PreflightProgressBar::chunk {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 0,
                    stop: 0 {Colors.DARK_BLUE},
                    stop: 1 {Colors.DARK_CYAN}
                );
                border-radius: 7px;
            }}

            QPushButton {{
                border-radius: 8px;
                font-size: 12px;
                font-weight: 850;
                padding: 4px 10px;
                text-align: center;
            }}

            #PreflightQuitButton {{
                color: {Colors.DARK_TEXT};
                background-color: {rgba(Colors.DARK_PANEL, 170)};
                border: 1px solid {Colors.DARK_BORDER};
            }}

            #PreflightRetryButton {{
                color: {Colors.DARK_BLUE};
                background-color: {rgba(Colors.DARK_PANEL, 190)};
                border: 1px solid {Colors.DARK_BLUE};
            }}

            #PreflightLaunchButton {{
                color: {Colors.DARK_MUTED};
                background-color: {rgba(Colors.DARK_PANEL, 170)};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
            }}

            #PreflightLaunchButton[ready="true"] {{
                color: {Colors.DARK_TEXT};
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 0,
                    stop: 0 {Colors.PREFLIGHT_LAUNCH_START},
                    stop: 1 {Colors.PREFLIGHT_LAUNCH_END}
                );
                border: 1px solid {Colors.DARK_SUCCESS_BORDER};
            }}

            #PreflightLaunchButton:disabled {{
                color: {Colors.DARK_MUTED};
                background-color: {rgba(Colors.DARK_PANEL, 130)};
                border-color: {Colors.DARK_BORDER_SOFT};
            }}

            QPushButton:hover:enabled {{
                border-color: {Colors.DARK_CYAN};
            }}
            """
        )


class MegaReadinessDialog(QDialog):
    """Avant Démarrer : les réglages de la Mega ne sont pas lus ou diffèrent de ceux du PC.

    choice vaut « send » (envoyer les réglages), « start » (démarrer quand même)
    ou « cancel » (fenêtre fermée ou Annuler).
    """

    def __init__(self, readiness, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("MegaReadinessDialog")
        self.setWindowTitle("Vérification de la Mega avant l'essai")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.choice = "cancel"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(
            qta.icon("fa5s.exclamation-triangle", color=Colors.STATE_WARNING).pixmap(30, 30)
        )
        icon.setFixedSize(34, 34)
        title = QLabel("La Mega n'est pas prête pour l'essai")
        title.setObjectName("ReadinessTitle")
        header.addWidget(icon)
        header.addWidget(title, 1)
        layout.addLayout(header)

        self.problem_labels: list[QLabel] = []
        for text in readiness.problems():
            label = QLabel(f"•  {text}")
            label.setObjectName("ReadinessProblem")
            label.setWordWrap(True)
            layout.addWidget(label)
            self.problem_labels.append(label)

        advice = QLabel(
            "Les calculs de la Mega (vitesse du rouleau, couple de la pente, "
            "limites) utilisent ses propres réglages. « Envoyer les réglages » "
            "recopie ceux du PC dans la Mega (banc à l'arrêt), puis relancez Démarrer."
        )
        advice.setObjectName("ReadinessAdvice")
        advice.setWordWrap(True)
        layout.addWidget(advice)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.send_button = QPushButton("Envoyer les réglages")
        self.send_button.setObjectName("ReadinessSendButton")
        self.send_button.setIcon(qta.icon("fa5s.upload", color=Colors.ON_ACCENT))
        self.start_button = QPushButton("Démarrer quand même")
        self.start_button.setObjectName("ReadinessStartButton")
        self.cancel_button = QPushButton("Annuler")
        self.cancel_button.setObjectName("ReadinessCancelButton")
        for button in (self.send_button, self.start_button, self.cancel_button):
            button.setFixedHeight(34)
            button.setCursor(Qt.PointingHandCursor)
        self.send_button.clicked.connect(lambda: self._finish("send"))
        self.start_button.clicked.connect(lambda: self._finish("start"))
        self.cancel_button.clicked.connect(lambda: self._finish("cancel"))
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.send_button)
        layout.addSpacing(4)
        layout.addLayout(buttons)

        self.setStyleSheet(
            f"""
            #MegaReadinessDialog {{
                background-color: {Colors.DARK_PANEL};
            }}
            #ReadinessTitle {{
                color: {Colors.DARK_TEXT};
                font-size: 16px;
                font-weight: 800;
            }}
            #ReadinessProblem {{
                color: {Colors.STATE_WARNING};
                font-size: 12px;
                font-weight: 650;
            }}
            #ReadinessAdvice {{
                color: {Colors.DARK_SUBTITLE};
                font-size: 12px;
            }}
            QPushButton {{
                border-radius: 7px;
                font-size: 12px;
                font-weight: 750;
                padding: 4px 14px;
            }}
            #ReadinessSendButton {{
                color: {Colors.ON_ACCENT};
                background-color: {Colors.PRIMARY_BUTTON};
                border: 1px solid {Colors.PRIMARY_BUTTON};
            }}
            #ReadinessSendButton:hover {{
                background-color: {Colors.PRIMARY_BUTTON_HOVER};
            }}
            #ReadinessSendButton:disabled {{
                color: {Colors.DISABLED_TEXT};
                background-color: {Colors.DISABLED_BG};
                border-color: {Colors.DISABLED_BORDER};
            }}
            #ReadinessStartButton {{
                color: {Colors.STATE_WARNING};
                background-color: transparent;
                border: 1px solid {Colors.STATE_WARNING};
            }}
            #ReadinessCancelButton {{
                color: {Colors.DARK_TEXT};
                background-color: {Colors.DARK_PANEL_SOFT};
                border: 1px solid {Colors.DARK_BORDER};
            }}
            QPushButton:hover:enabled {{
                border-color: {Colors.DARK_CYAN};
            }}
            """
        )

    def _finish(self, choice: str) -> None:
        """Garde le choix de l'opérateur et ferme la fenêtre."""
        self.choice = choice
        if choice == "cancel":
            self.reject()
        else:
            self.accept()
