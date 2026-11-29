"""Widgets réutilisables : boutons, libellés, pastilles, jauges et cartes de mesure."""

from math import isfinite

import qtawesome as qta
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from interface.i18n.language import tr
from interface.theme import Colors, Spacing, Typography


class CommandButton(QPushButton):
    """Bouton compact utilise dans la barre de commandes."""

    def __init__(
        self,
        text: str,
        icon_name: str,
        variant: str,
        icon_color: str,
        width: int,
    ) -> None:
        super().__init__(qta.icon(icon_name, color=icon_color), text)
        self.setProperty("variant", variant)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(width, 34)
        self.setIconSize(QSize(15, 15))
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)


class ElidedLabel(QLabel):
    """Libellé tronqué avec « … » à sa largeur ; le texte complet reste en infobulle."""

    # Texte d'origine géré ici (le texte affiché est tronqué) : voir interface/i18n/language.py.
    _texte_gere = True

    def __init__(self, text: str = "") -> None:
        super().__init__(tr(text))
        self._texte_source = text
        self._full_text = tr(text)
        self.setToolTip(text)

    def full_text(self) -> str:
        """Texte complet, non tronqué."""
        return self._full_text

    def sizeHint(self) -> QSize:
        """La taille souhaitée dépend du texte entier, jamais de sa troncature."""
        hint = super().sizeHint()
        text = getattr(self, "_full_text", "")
        margins = self.contentsMargins()
        width = (
            self.fontMetrics().horizontalAdvance(text)
            + margins.left() + margins.right() + 2 * self.margin()
        )
        return QSize(width, hint.height())

    def minimumSizeHint(self) -> QSize:
        """Autorise le raccourcissement sans imposer la largeur du texte tronqué."""
        return QSize(0, super().minimumSizeHint().height())

    def setText(self, text: str) -> None:
        """Mémorise le texte complet (infobulle) et l'affiche tronqué si besoin."""
        self._texte_source = text
        self._full_text = tr(text)
        self.setToolTip(text)
        self._apply_elision()

    def resizeEvent(self, event) -> None:
        """Recalcule la troncature quand la largeur change."""
        super().resizeEvent(event)
        self._apply_elision()

    def _apply_elision(self) -> None:
        """Tronque le texte avec « … » pour tenir dans la largeur."""
        width = max(8, self.contentsRect().width())
        metrics = QFontMetrics(self.font())
        super().setText(metrics.elidedText(self._full_text, Qt.ElideRight, width))


class StatusPill(QFrame):
    """Indicateur d'etat en lecture seule : icône colorée et libellé dans une pilule."""

    HEIGHT = 32

    def __init__(self, text: str, icon_name: str) -> None:
        super().__init__()
        self.setObjectName("StatusPill")
        self.setFixedHeight(self.HEIGHT)
        # Indicateur seulement : les clics traversent la pastille.
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.icon_name = icon_name

        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 0, 6, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignVCenter)

        self.led_label = QLabel()
        self.led_label.setObjectName("StatusPillLed")
        self.led_label.setFixedSize(14, 14)
        self.led_label.setAlignment(Qt.AlignCenter)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(0)
        text_column.setAlignment(Qt.AlignVCenter)

        self.text_label = QLabel(text)
        self.text_label.setObjectName("StatusPillText")
        text_column.addWidget(self.text_label)

        layout.addWidget(self.led_label)
        layout.addLayout(text_column)

    def apply_state(
        self,
        background: str,
        border: str,
        text_color: str,
        led_color: str,
    ) -> None:
        """Applique les couleurs de fond, bordure, texte et icône."""
        self.led_label.setPixmap(
            qta.icon(self.icon_name, color=led_color).pixmap(14, 14)
        )
        self.setStyleSheet(
            f"""
            #StatusPill {{
                background-color: {background};
                border: 1px solid {border};
                border-radius: {self.HEIGHT // 2}px;
            }}

            #StatusPillText {{
                color: {text_color};
                font-size: 10px;
                font-weight: 760;
                border: none;
                background: transparent;
            }}

            #StatusPillLed {{
                background-color: transparent;
                border: none;
            }}
            """
        )


class BipolarGauge(QFrame):
    """Jauge dont le remplissage part du zéro vers la valeur signée."""

    TRACK_COLOR = Colors.GAUGE_TRACK
    ZERO_MARKER_COLOR = Colors.GAUGE_ZERO

    def __init__(
        self,
        minimum: float,
        maximum: float,
        color: str,
    ) -> None:
        super().__init__()
        self.minimum = float(minimum)
        self.maximum = float(maximum)
        self.color = color
        self.measurement = 0.0

        self.setFixedHeight(5)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_measurement(self, value: float | None) -> None:
        """Met à jour la valeur, bornée à la plage de la jauge."""
        numeric_value = 0.0 if value is None else float(value)
        if not isfinite(numeric_value):
            numeric_value = 0.0
        self.measurement = max(self.minimum, min(self.maximum, numeric_value))
        self.update()

    def fill_values(self) -> tuple[float, float]:
        """Bornes du remplissage : de zéro jusqu'à la mesure."""
        return min(0.0, self.measurement), max(0.0, self.measurement)

    def paintEvent(self, event) -> None:
        """Dessine le rail, le remplissage depuis zéro et le repère du zéro."""
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)

        track = QRectF(self.rect())
        painter.setBrush(QColor(self.TRACK_COLOR))
        painter.drawRoundedRect(track, 2.0, 2.0)

        span = self.maximum - self.minimum
        if span <= 0:
            return

        start_value, end_value = self.fill_values()
        start_ratio = (start_value - self.minimum) / span
        end_ratio = (end_value - self.minimum) / span
        start_x = track.left() + start_ratio * track.width()
        end_x = track.left() + end_ratio * track.width()

        if end_x > start_x:
            fill_rect = QRectF(start_x, track.top(), end_x - start_x, track.height())
            painter.setBrush(QColor(self.color))
            painter.drawRoundedRect(fill_rect, 2.0, 2.0)

        zero_ratio = (0.0 - self.minimum) / span
        zero_x = track.left() + zero_ratio * track.width()
        painter.setPen(QColor(self.ZERO_MARKER_COLOR))
        painter.drawLine(round(zero_x), 0, round(zero_x), self.height())


class SensorCard(QFrame):
    """Carte compacte affichant une mesure du banc."""

    def __init__(
        self,
        title: str,
        icon_name: str,
        min_value: float,
        max_value: float,
        color: str,
        decimals: int,
        height: int,
        formatter,
    ) -> None:
        super().__init__()
        self.min_value = min_value
        self.max_value = max_value
        # Plage du matériel (alarme) : fixée par la page ; sinon la plage d'affichage.
        self.hardware_range: tuple[float, float] | None = None
        self.color = color
        self.decimals = decimals
        # Formateur fourni par la page (display_format).
        self.formatter = formatter
        self.is_bipolar = min_value < 0 < max_value
        self.value_text_width = self._value_text_width()
        self.out_of_range = False
        # Seconde lecture de la même mesure (ex. tr/min → km/h) ; None = aucune.
        self.secondary_formatter = None
        # Seuils d'alerte (Paramètres) : valeur orange au-dessus de high, rouge au-dessus de critical.
        self.alert_thresholds: tuple[float, float] | None = None
        self._alert_state = "normal"
        self._last_value: float | None = None

        self.setObjectName("SensorCard")
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._build_ui(title, icon_name)
        self._apply_style()
        self.set_value(None)

    def set_alert_thresholds(self, high: float, critical: float) -> None:
        """Seuils de la page Paramètres ; la couleur de la valeur suit sans redémarrer."""
        self.alert_thresholds = (float(high), float(critical))
        self._update_alert_color(self._last_value)

    def _update_alert_color(self, value: float | None) -> None:
        """Couleur de la valeur : couleur de la mesure, orange (élevée) ou rouge (critique)."""
        state = "normal"
        if self.alert_thresholds is not None and value is not None and isfinite(value):
            high, critical = self.alert_thresholds
            if value >= critical:
                state = "critical"
            elif value >= high:
                state = "high"
        if state == self._alert_state:
            return
        self._alert_state = state
        colors = {"high": Colors.STATE_WARNING, "critical": Colors.STATE_CRITICAL}
        self.value_label.setStyleSheet(
            f"color: {colors[state]};" if state in colors else ""
        )

    def set_value(self, value: float | None) -> None:
        """Affiche la mesure et sa jauge ; « -- » seulement si absente.

        Hors de la plage d'affichage, la valeur reste lue (jauge en butée) ; la carte
        passe en défaut seulement hors de la plage du matériel.
        """
        self._last_value = None if value is None else float(value)
        self._update_alert_color(self._last_value)
        if value is None:
            self._set_range_fault(False)
            self.value_label.setText("--")
            self.secondary_label.setText("")
            self._reset_gauge()
            self.setToolTip("")
            return

        numeric_value = float(value)
        if not isfinite(numeric_value):
            self._set_range_fault(True)
            self.value_label.setText("--")
            self.secondary_label.setText("")
            self._reset_gauge()
            return
        hardware_min, hardware_max = (
            self.hardware_range
            if self.hardware_range is not None
            else (self.min_value, self.max_value)
        )
        hardware_fault = not hardware_min <= numeric_value <= hardware_max
        outside_display = not self.min_value <= numeric_value <= self.max_value
        self._set_range_fault(hardware_fault)
        self.secondary_label.setText(
            self.secondary_formatter(numeric_value)
            if self.secondary_formatter is not None
            else ""
        )
        self.value_label.setText(self.formatter(numeric_value))
        if hardware_fault:
            self.setToolTip(
                "Hors de la plage du matériel : "
                f"{self._format_limit(hardware_min)} à {self._format_limit(hardware_max)}."
            )
        elif outside_display:
            self.setToolTip(
                "Hors de la plage d'affichage "
                f"({self._format_limit(self.min_value)} à "
                f"{self._format_limit(self.max_value)}) : jauge en butée."
            )
        else:
            self.setToolTip("")

        span = self.max_value - self.min_value
        if span <= 0:
            self._reset_gauge()
            return

        if not isfinite(numeric_value):
            self._reset_gauge()
            return

        if self.is_bipolar:
            self.gauge.set_measurement(numeric_value)
            return

        ratio = (numeric_value - self.min_value) / span
        self.gauge.setValue(round(max(0.0, min(1.0, ratio)) * 1000))

    def _reset_gauge(self) -> None:
        """Remet la jauge à zéro."""
        if self.is_bipolar:
            self.gauge.set_measurement(0.0)
        else:
            self.gauge.setValue(0)

    def _set_range_fault(self, active: bool) -> None:
        """Marque la carte en défaut de plage (propriété rangeFault)."""
        if self.out_of_range == active:
            return

        self.out_of_range = active
        self.setProperty("rangeFault", active)

    def _build_ui(self, title: str, icon_name: str) -> None:
        """Construit la carte : icône et titre, valeur, jauge et bornes."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(3)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(7)

        icon_label = QLabel()
        icon_label.setObjectName("SensorIcon")
        icon_label.setPixmap(qta.icon(icon_name, color=self.color).pixmap(20, 20))

        title_label = QLabel(title)
        title_label.setObjectName("SensorTitle")

        self.secondary_label = QLabel("")
        self.secondary_label.setObjectName("SensorSecondary")

        top_row.addWidget(icon_label)
        top_row.addWidget(title_label)
        top_row.addStretch(1)
        top_row.addWidget(self.secondary_label)

        self.value_label = QLabel("--")
        self.value_label.setObjectName("SensorValue")
        self.value_label.setAlignment(Qt.AlignCenter)
        self.value_label.setMinimumWidth(max(56, self.value_text_width * 9))

        layout.addLayout(top_row)
        layout.addWidget(self.value_label)
        self.gauge_area = self._build_gauge_area()
        layout.addWidget(self.gauge_area)

    def set_range(self, min_value: float, max_value: float) -> None:
        """Nouvelle plage (Paramètres > Plages d'affichage), appliquée sans redémarrer."""
        min_value, max_value = float(min_value), float(max_value)
        if (min_value, max_value) == (self.min_value, self.max_value):
            return
        self.min_value = min_value
        self.max_value = max_value
        self.is_bipolar = min_value < 0 < max_value
        self.value_text_width = self._value_text_width()
        self.value_label.setMinimumWidth(max(56, self.value_text_width * 9))
        # Jauge et bornes reconstruites : une plage peut passer de signée à positive.
        old_area = self.gauge_area
        self.gauge_area = self._build_gauge_area()
        self.layout().replaceWidget(old_area, self.gauge_area)
        old_area.deleteLater()
        self.set_value(self._last_value)

    def _build_gauge_area(self) -> QWidget:
        """Jauge et bornes min. / max. de la plage en service."""
        area = QWidget()
        area.setObjectName("SensorGaugeArea")
        layout = QVBoxLayout(area)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        min_label = QLabel(self._format_limit(self.min_value))
        min_label.setObjectName("SensorLimit")
        min_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        max_label = QLabel(self._format_limit(self.max_value))
        max_label.setObjectName("SensorLimit")
        max_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        if self.is_bipolar:
            self.gauge = BipolarGauge(
                self.min_value,
                self.max_value,
                self.color,
            )
            self.zero_label = QLabel("0")
            self.zero_label.setObjectName("SensorLimit")
            self.zero_label.setAlignment(Qt.AlignCenter)

            bipolar_layout = QGridLayout()
            bipolar_layout.setContentsMargins(0, 0, 0, 0)
            bipolar_layout.setHorizontalSpacing(0)
            bipolar_layout.setVerticalSpacing(0)
            bipolar_layout.addWidget(self.gauge, 0, 0, 1, 3)
            bipolar_layout.addWidget(min_label, 1, 0)
            bipolar_layout.addWidget(self.zero_label, 1, 1)
            bipolar_layout.addWidget(max_label, 1, 2)
            bipolar_layout.setColumnStretch(0, 1)
            bipolar_layout.setColumnStretch(1, 1)
            bipolar_layout.setColumnStretch(2, 1)
            layout.addLayout(bipolar_layout)
        else:
            bottom_row = QHBoxLayout()
            bottom_row.setContentsMargins(0, 0, 0, 0)
            bottom_row.setSpacing(7)

            self.gauge = QProgressBar()
            self.gauge.setObjectName("SensorGauge")
            self.gauge.setRange(0, 1000)
            self.gauge.setTextVisible(False)
            self.gauge.setFixedHeight(5)

            bottom_row.addWidget(min_label)
            bottom_row.addWidget(self.gauge, 1)
            bottom_row.addWidget(max_label)
            layout.addLayout(bottom_row)
        return area

    def _apply_style(self) -> None:
        """Applique la feuille de style, à la couleur de la mesure."""
        self.setStyleSheet(
            f"""
            #SensorCard {{
                background-color: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 {Colors.DARK_PANEL_SOFT},
                    stop: 1 {Colors.DARK_PANEL}
                );
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #SensorIcon, #SensorGaugeArea {{
                background: transparent;
                border: none;
            }}

            #SensorTitle {{
                color: {self.color};
                font-size: 10px;
                font-weight: 760;
                border: none;
            }}

            #SensorValue {{
                color: {self.color};
                font-size: {Typography.VALUE_SIZE}px;
                font-weight: {Typography.VALUE_WEIGHT};
                border: none;
            }}

            #SensorLimit {{
                color: {Colors.DARK_TEXT};
                font-size: 9px;
                font-weight: 500;
                border: none;
            }}

            #SensorSecondary {{
                color: {Colors.DARK_SUBTITLE};
                font-size: 11px;
                font-weight: 650;
                border: none;
            }}

            #SensorGauge {{
                background-color: {Colors.GAUGE_TRACK};
                border: none;
                border-radius: 2px;
            }}

            #SensorGauge::chunk {{
                background-color: {self.color};
                border-radius: 2px;
            }}
            """
        )

    def _format_limit(self, value: float) -> str:
        """Écrit une borne sans décimales inutiles, avec virgule."""
        if float(value).is_integer():
            return f"{value:.0f}"
        return f"{value:g}".replace(".", ",")

    def _value_text_width(self) -> int:
        """Nombre de caractères maximal de la valeur, pour fixer la largeur."""
        max_abs_value = max(abs(self.min_value), abs(self.max_value), 1)
        integer_digits = len(str(int(max_abs_value)))
        sign_width = 1 if self.min_value < 0 else 0
        decimal_width = 1 + self.decimals if self.decimals > 0 else 0
        return sign_width + integer_digits + decimal_width
