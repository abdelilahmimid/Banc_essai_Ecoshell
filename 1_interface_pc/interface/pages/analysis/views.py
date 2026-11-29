"""Vues ajoutées à la page Analyse : bandeau d'indicateurs et comparaison de deux essais
(calculs : services/trial_analysis.py)."""

from __future__ import annotations

from pathlib import Path

import pyqtgraph as pg
import qtawesome as qta
from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStyledItemDelegate,
    QVBoxLayout,
)

from communication.protocol import MAX_SPEED_KMH, format_decimal_fr
from interface.graphs.analysis_graph import (
    CURVE_WIDTH,
    ZoomView,
    apply_supervision_look,
    set_axis_scale,
    supervision_axes,
)
from interface.i18n.language import tr
from interface.pages.analysis import tables as analysis_tables
from interface.theme import FONT_FAMILY, Colors, SeriesColors, Spacing, Typography
from interface.widgets.accessibility import describe_chart
from services import trial_analysis as ta



def extra_signal_colors() -> dict[str, str]:
    """Couleurs des courbes ajoutées (clés hors protocole), relues à chaque thème."""
    return {
        "SPEED_KMH": SeriesColors.SPEED,
        "SPEED_SETPOINT": SeriesColors.EFFICIENCY,
        "V_RAMP": "#FCD34D",
        "DUTY_PCT": SeriesColors.MOTOR_CURRENT,
    }


EXTRA_SIGNAL_LABELS = {
    "SPEED_KMH": "Vitesse mesurée (km/h)",
    "SPEED_SETPOINT": "Consigne de vitesse (km/h)",
    "V_RAMP": "Consigne en rampe (km/h)",
    "DUTY_PCT": "Rapport cyclique moteur D (%)",
}
COMPARE_COLORS = ("#2E90FF", "#F5A93B")
CURRENT_TRIAL = "__current__"
# Écart entre les panneaux de la page, le même que dans la Supervision.
PAGE_SPACING = 10


def number(value: float | None, decimals: int = 1, unit: str = "") -> str:
    """Nombre à virgule, « -- » si absent ; milliers séparés par une espace."""
    if value is None:
        return "--"
    if decimals == 0 and abs(value) >= 1000:
        text = f"{value:,.0f}".replace(",", " ")
    else:
        text = format_decimal_fr(round(float(value), decimals) + 0.0, decimals)
    return f"{text} {unit}".strip() if unit else text


def duration_text(seconds: float) -> str:
    minutes, secs = divmod(int(round(seconds)), 60)
    return f"{minutes} min {secs:02d} s" if minutes else f"{secs} s"


def _style_plot(plot: pg.PlotWidget, bottom: str, left: str) -> None:
    """Axes au style de la Supervision (fond du canevas, graduations vers l'intérieur)."""
    plot.setBackground(Colors.GRAPH_CANVAS)
    item = plot.getPlotItem()
    for name, text in (("bottom", bottom), ("left", left)):
        axis = item.getAxis(name)
        axis.setPen(pg.mkPen(Colors.DARK_SUBTITLE, width=1.2))
        axis.setTextPen(pg.mkPen(Colors.DARK_SUBTITLE))
        axis.setStyle(tickFont=QFont(FONT_FAMILY, Typography.AXIS_TICK_PT), tickTextOffset=4, tickLength=-7)
        axis.enableAutoSIPrefix(False)
        axis.setLabel(text, color=Colors.DARK_TEXT)
        axis.label.setFont(QFont(FONT_FAMILY, Typography.AXIS_TICK_PT, QFont.Bold))


def _panel(title: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    """Cadre de graphe de la page (même aspect que les graphes de temps)."""
    frame = QFrame()
    frame.setObjectName("AnalysisViewPanel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 9, 12, 10)
    layout.setSpacing(7)
    header = QHBoxLayout()
    header.setSpacing(10)
    label = QLabel(title)
    label.setObjectName("GraphTitle")
    header.addWidget(label)
    header.addStretch(1)
    layout.addLayout(header)
    return frame, layout, header


def _combo() -> QComboBox:
    combo = QComboBox()
    combo.setObjectName("TracerCombo")
    # Délégué standard : la liste suit alors le style « ::item » de la page
    # (hauteur, survol, grandeurs non mesurées grisées), le même pour les 3 listes.
    combo.setItemDelegate(QStyledItemDelegate(combo))
    return combo


def _button(text: str, icon: str) -> QPushButton:
    button = QPushButton(qta.icon(icon, color=Colors.DARK_TEXT), text)
    button.setObjectName("TracerToolButton")
    button.setCursor(Qt.PointingHandCursor)
    button.setFixedHeight(30)
    button.setProperty("icon_name", icon)
    return button


def _refresh_button_icons(*buttons: QPushButton) -> None:
    for button in buttons:
        button.setIcon(qta.icon(button.property("icon_name"), color=Colors.DARK_TEXT))


# --- Bandeau d'indicateurs ------------------------------------------------------------

class KpiCard(QFrame):
    """Carte d'indicateur : fond teinté de la couleur de la carte et motif décoratif à droite
    (vague, ou route en perspective pour la distance), dessinés par paintEvent."""

    def __init__(self, accent: str, motif: str) -> None:
        super().__init__()
        self.setObjectName("KpiCard")
        self.accent = accent
        self.motif = motif

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        frame = QPainterPath()
        frame.addRoundedRect(rect, Spacing.RADIUS, Spacing.RADIUS)
        accent = QColor(self.accent)

        # Fond : couleur du panneau, teintée de l'accent vers la droite.
        gradient = QLinearGradient(rect.topLeft(), rect.topRight())
        gradient.setColorAt(0.0, QColor(Colors.DARK_PANEL))
        tint = QColor(accent)
        tint.setAlpha(34)
        gradient.setColorAt(1.0, _over(QColor(Colors.DARK_PANEL), tint))
        painter.fillPath(frame, gradient)

        # Motif décoratif, découpé au cadre arrondi.
        painter.save()
        painter.setClipPath(frame)
        w, h = rect.width(), rect.height()
        shade = QColor(accent)
        shade.setAlpha(26)
        painter.setPen(Qt.NoPen)
        painter.setBrush(shade)
        motif = QPainterPath()
        if self.motif == "road":
            # Route qui s'éloigne vers le coin supérieur droit, avec sa ligne médiane.
            motif.moveTo(w * 0.62, h)
            motif.cubicTo(w * 0.80, h * 0.55, w * 0.90, h * 0.25, w + 2, h * 0.02)
            motif.lineTo(w + 2, h * 0.45)
            motif.cubicTo(w * 0.97, h * 0.62, w * 0.93, h * 0.82, w * 0.90, h)
            motif.closeSubpath()
            painter.drawPath(motif)
            line = QColor(Colors.DARK_PANEL)
            line.setAlpha(200)
            painter.setPen(QPen(line, 1.6, Qt.DashLine))
            centre = QPainterPath()
            centre.moveTo(w * 0.77, h)
            centre.cubicTo(w * 0.87, h * 0.65, w * 0.93, h * 0.40, w + 2, h * 0.24)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(centre)
        else:
            # Deux vagues superposées sur la moitié droite.
            for lift, alpha in ((0.30, 26), (0.55, 20)):
                shade.setAlpha(alpha)
                painter.setBrush(shade)
                wave = QPainterPath()
                wave.moveTo(w * 0.40, h)
                wave.cubicTo(w * 0.60, h * (1.0 - lift), w * 0.75, h * (0.75 - lift),
                             w + 2, h * (0.55 - lift * 0.6))
                wave.lineTo(w + 2, h)
                wave.closeSubpath()
                painter.drawPath(wave)
        painter.restore()

        painter.setPen(QPen(QColor(Colors.DARK_BORDER_SOFT), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(frame)
        painter.end()


def _over(base: QColor, overlay: QColor) -> QColor:
    """Couleur opaque d'un calque translucide posé sur un fond."""
    a = overlay.alphaF()
    return QColor(
        round(base.red() * (1 - a) + overlay.red() * a),
        round(base.green() * (1 - a) + overlay.green() * a),
        round(base.blue() * (1 - a) + overlay.blue() * a),
    )


class KpiBand(QFrame):
    """Trois indicateurs d'essai, lus comme une tentative Shell Eco-marathon.

    Cartes de taille moyenne (icône colorée, titre, valeur) ; le détail de chaque carte
    (référence, tentative, avertissement) passe dans l'infobulle au survol.
    """

    # (clé, titre, icône, couleur de la carte, motif)
    CARDS = (
        ("efficiency", "Efficacité", "fa5s.tachometer-alt", "#1E7BE6", "wave"),
        ("energy", "Énergie consommée", "fa5s.bolt", "#1FA84F", "wave"),
        ("distance", "Distance parcourue", "fa5s.map-marker-alt", None, "road"),
    )
    CARD_HEIGHT = 68
    ICON_SIZE = 30

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("AnalysisKpiBand")
        layout = QHBoxLayout(self)
        # Pas de marge propre : les cartes s'alignent sur les panneaux de la page.
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(PAGE_SPACING)
        self.cards: dict[str, KpiCard] = {}
        self.icons: dict[str, QLabel] = {}
        self.values: dict[str, QLabel] = {}
        for key, title, icon_name, accent, motif in self.CARDS:
            card = KpiCard(accent or Colors.DARK_TEXT, motif)
            card.setProperty("fixed_accent", accent)
            card.setFixedHeight(self.CARD_HEIGHT)
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(16, 8, 16, 8)
            card_layout.setSpacing(14)
            icon = QLabel()
            icon.setObjectName("KpiIcon")
            icon.setProperty("icon_name", icon_name)
            icon.setFixedSize(self.ICON_SIZE + 4, self.ICON_SIZE + 4)
            icon.setAlignment(Qt.AlignCenter)
            text_box = QVBoxLayout()
            text_box.setContentsMargins(0, 0, 0, 0)
            text_box.setSpacing(1)
            title_label = QLabel(title)
            title_label.setObjectName("KpiTitle")
            value = QLabel("--")
            value.setObjectName("KpiValue")
            text_box.addStretch(1)
            text_box.addWidget(title_label)
            text_box.addWidget(value)
            text_box.addStretch(1)
            card_layout.addWidget(icon, 0, Qt.AlignVCenter)
            card_layout.addLayout(text_box, 1)
            layout.addWidget(card, 1)
            self.cards[key], self.icons[key], self.values[key] = card, icon, value
        self.refresh_theme()
        self.set_report(None)

    def refresh_theme(self) -> None:
        """Couleurs relues au changement de thème (la carte « distance » suit le texte)."""
        for key, card in self.cards.items():
            card.accent = card.property("fixed_accent") or Colors.DARK_TEXT
            icon = self.icons[key]
            icon.setPixmap(qta.icon(icon.property("icon_name"), color=card.accent)
                           .pixmap(self.ICON_SIZE, self.ICON_SIZE))
            card.update()

    def _set(self, key: str, value: str, state: str = "") -> None:
        """Valeur affichée ; état (warning) sur la couleur de la valeur. Pas d'infobulle."""
        label = self.values[key]
        label.setText(value)
        label.setProperty("state", state)
        label.style().unpolish(label)
        label.style().polish(label)

    def set_report(self, report: ta.TrialReport | None) -> None:
        if report is None:
            report = ta.TrialReport()
        source = report.energy_source
        km_kwh = report.km_per_kwh
        if source is None:
            self._set("efficiency", "-- km/kWh")
        else:
            # Orange : énergie côté moteur seulement, ou mesurée sur moins de 90 % du roulage.
            state = "warning" if source == "mot" or report.energy_coverage < 0.9 else ""
            self._set("efficiency", number(km_kwh, 0 if km_kwh and km_kwh >= 100 else 1, "km/kWh"), state)

        energy = report.energy_wh.get(source) if source else None
        self._set("energy", number(energy, 2, "Wh") if energy is not None else "-- Wh")
        self._set("distance", number(report.distance_km, 2, "km"))


# --- Comparer deux essais -------------------------------------------------------------

class CompareView(QFrame):
    """Deux essais : courbes superposées (cette vue) et tableau A / B / écart
    (self.table_panel, posé par la page à droite, à la place de l'Inspection)."""

    # Lignes du tableau : (libellé, attribut du rapport, décimales, unité, explication
    # affichée au survol du libellé).
    ROWS = (
        ("Efficacité", "km_per_kwh", 0, "km/kWh",
         "Kilomètres parcourus par kWh de batterie : la note officielle de la course."),
        ("Énergie consommée", "energy", 2, "Wh",
         "Énergie de la batterie (U × I) sur tout l'essai, comme le joulemètre."),
        ("Distance", "distance_km", 2, "km", "Distance parcourue au rouleau."),
        ("Vitesse moyenne", "average_speed_kmh", 1, "km/h",
         "Distance / temps de roulage ; en course, au moins 24,2 km/h (14,1 km en 35 min)."),
        ("Couple moyen", "mean_torque_nm", 3, "N·m",
         "Couple moyen mesuré par le DYN-200 pendant que le rouleau tourne."),
    )
    # Courbes proposées, toutes en fonction du temps :
    # mode -> (liste, titre de l'axe Y, titre du graphe).
    GRAPHS = {
        "speed": ("Vitesse", "Vitesse (km/h)", "Vitesse du rouleau des essais A et B, et leur consigne"),
        "TOR": ("Couple", "Couple (N·m)", "Couple mesuré par le DYN-200 (arbre 1) des essais A et B"),
        "MECH_PWR": ("Puissance mécanique", "Puissance mécanique (W)",
                     "Puissance mécanique reçue par le rouleau, essais A et B"),
        "ELEC_PWR": ("Puissance électrique", "Puissance électrique (W)",
                     "Puissance électrique consommée (batterie, sinon moteur), essais A et B"),
        "TEMP": ("Température du frein", "Température (°C)", "Température du disque du frein, essais A et B"),
        "EFF": ("Rendement", "Rendement (%)", "Rendement mesuré des essais A et B"),
    }
    MAX_CURVE_POINTS = 4000
    # Hauteur minimale de l'axe Y par grandeur (comme la plage fixe de la Supervision).
    Y_MIN_SPAN = {"speed": float(MAX_SPEED_KMH), "EFF": 100.0}
    TABLE_HEADER = ("", "A", "B", "Écart B / A")

    def __init__(self, current_provider) -> None:
        super().__init__()
        self.setObjectName("AnalysisViewPanel")
        self.current_provider = current_provider     # () -> (libellé, échantillons, rapport, réglages)
        self.archive_dir: Path | None = None
        self.default_radius: float | None = None
        self._trials: dict[str, object] = {}
        self._cache: dict[str, tuple] = {}

        frame_layout = QVBoxLayout(self)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        # Une seule ligne au-dessus du graphe : titre qui dit ce qui est tracé,
        # légende et choix de la grandeur. Le choix des essais est à droite, au-dessus
        # du tableau : le graphe garde toute la hauteur.
        frame, layout, header = _panel("")
        frame.setObjectName("AnalysisInnerPanel")
        self.graph_title = frame.findChild(QLabel, "GraphTitle")
        frame_layout.addWidget(frame)

        self.legend_a = QLabel("━  Essai A")
        self.legend_b = QLabel("━  Essai B")
        self.legend_setpoint = QLabel("╌  Consigne")
        for legend in (self.legend_a, self.legend_b, self.legend_setpoint):
            legend.setObjectName("GraphLegend")
            header.addWidget(legend)
        self.graph_combo = _combo()
        self.graph_combo.setMinimumWidth(190)
        for mode, (text, *_rest) in self.GRAPHS.items():
            self.graph_combo.addItem(text, mode)
        self.graph_combo.currentIndexChanged.connect(self.refresh)
        header.addWidget(self.graph_combo)

        self.plot = pg.PlotWidget(axisItems=supervision_axes(("left", "bottom")))
        self.plot.setMinimumHeight(110)
        self.plot.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.grid = apply_supervision_look(self.plot)
        # Zoom molette, déplacement, double-clic = vue d'ensemble (comme Consigne et mesure).
        self._last_draw: tuple | None = None
        self.zoom = ZoomView(self.plot)
        self.zoom.changed.connect(self._redraw_for_zoom)
        self.zoom_button = self.zoom.make_reset_button()
        header.addWidget(self.zoom_button)
        layout.addWidget(self.plot, 1)
        describe_chart(
            self.plot,
            "Comparaison de deux essais",
            "Abscisse : temps en secondes. Les courbes pleines représentent les mesures des essais A et B ; les tirets indiquent la consigne de vitesse lorsqu’elle est disponible.",
        )
        # Message posé sur le graphe quand A et B n'ont aucune grandeur en commun.
        self.no_common_label = QLabel("Les essais A et B n'ont aucune grandeur mesurée en commun", self.plot)
        self.no_common_label.setObjectName("CompareEmptyMessage")
        self.no_common_label.setAlignment(Qt.AlignCenter)
        self.no_common_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.no_common_label.hide()
        self.plot.installEventFilter(self)

        # Panneau de droite : choix des essais A et B, puis tableau A / B / écart
        # (même panneau que l'Inspection : tables.build_side_panel).
        self.table_panel, self.table = analysis_tables.build_side_panel(
            "Comparaison des essais A et B", 4, keyboard_accessible=True
        )
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        selectors = QGridLayout()
        selectors.setHorizontalSpacing(8)
        selectors.setVerticalSpacing(6)
        self.combo_a, self.combo_b = _combo(), _combo()
        for row, (title, combo) in enumerate((("Essai A", self.combo_a), ("Essai B", self.combo_b))):
            label = QLabel(title)
            label.setObjectName("ControlLabel")
            label.setStyleSheet(f"color: {COMPARE_COLORS[row]};")
            combo.currentIndexChanged.connect(self.refresh)
            selectors.addWidget(label, row, 0)
            selectors.addWidget(combo, row, 1)
        self.reload_button = _button("", "fa5s.sync-alt")
        self.reload_button.setToolTip("Actualiser la liste des essais enregistrés")
        self.reload_button.setFixedWidth(34)
        self.reload_button.clicked.connect(self.reload_trials)
        selectors.addWidget(self.reload_button, 0, 2, 2, 1, Qt.AlignVCenter)
        selectors.setColumnStretch(1, 1)
        self.table_panel.layout().insertLayout(1, selectors)

        self.curve_a = pg.PlotDataItem([], [])
        self.curve_b = pg.PlotDataItem([], [])
        # Consigne de vitesse de chaque essai, en tirets de la couleur de l'essai.
        self.setpoint_a = pg.PlotDataItem([], [])
        self.setpoint_b = pg.PlotDataItem([], [])
        for curve in (self.setpoint_a, self.setpoint_b, self.curve_a, self.curve_b):
            self.plot.addItem(curve)
        self.refresh_theme()

    def eventFilter(self, watched, event) -> bool:
        # Le message « aucune grandeur en commun » couvre tout le graphe.
        if watched is self.plot and event.type() == QEvent.Resize:
            self.no_common_label.setGeometry(self.plot.rect())
        return super().eventFilter(watched, event)

    def refresh_theme(self) -> None:
        _refresh_button_icons(self.reload_button, self.zoom_button)
        self.grid.refresh_colors()
        for curve, color in ((self.curve_a, COMPARE_COLORS[0]), (self.curve_b, COMPARE_COLORS[1])):
            curve.setPen(pg.mkPen(color, width=CURVE_WIDTH + 0.25))
        for curve, color in ((self.setpoint_a, COMPARE_COLORS[0]), (self.setpoint_b, COMPARE_COLORS[1])):
            curve.setPen(pg.mkPen(color, width=CURVE_WIDTH, style=Qt.DashLine))
        self.legend_a.setStyleSheet(f"color: {COMPARE_COLORS[0]};")
        self.legend_b.setStyleSheet(f"color: {COMPARE_COLORS[1]};")
        self.legend_setpoint.setStyleSheet(f"color: {Colors.DARK_SUBTITLE};")
        self.refresh()

    def set_default_radius(self, radius: float | None) -> None:
        """Rayon des essais archivés sans R_ROULEAU_M : les recalcule s'il change."""
        if radius == self.default_radius:
            return
        self.default_radius = radius
        self._cache = {key: value for key, value in self._cache.items() if key == CURRENT_TRIAL}
        self.refresh()

    def set_archive_directory(self, directory, default_radius: float | None) -> None:
        self.archive_dir = Path(directory) if directory else None
        self.default_radius = default_radius
        self.reload_trials()

    def reload_trials(self) -> None:
        from storage.trial_archive import list_trials
        self._cache = {key: value for key, value in self._cache.items() if key == CURRENT_TRIAL}
        trials = []
        if self.archive_dir is not None and self.archive_dir.is_dir():
            try:
                trials = list_trials(self.archive_dir)
            except OSError:
                trials = []
        self._trials = {trial.trial_id: trial for trial in trials}
        for combo, default_index in ((self.combo_a, 0), (self.combo_b, 1)):
            previous = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("Essai affiché", CURRENT_TRIAL)
            for trial in trials:
                combo.addItem(trial.started_at.strftime("%d/%m/%Y %H:%M") + f" · {trial.trial_id}", trial.trial_id)
            index = combo.findData(previous) if previous is not None else -1
            combo.setCurrentIndex(index if index >= 0 else min(default_index, combo.count() - 1))
            combo.blockSignals(False)
        self.refresh()

    def _load(self, key: str):
        """(libellé, rapport, échantillons, réglages, rayon) d'un choix de la liste."""
        if key == CURRENT_TRIAL:
            label, samples, report, settings, radius = self.current_provider()
            return label, report, samples, settings, radius
        if key not in self._cache:
            from storage.trial_archive import load_measurements
            trial = self._trials.get(key)
            if trial is None:
                return None
            try:
                samples = load_measurements(trial)
            except (OSError, ValueError):
                return None
            radius = ta.trial_roller_radius(trial.settings, self.default_radius)
            self._cache[key] = (trial.trial_id, ta.analyse_samples(samples, radius), samples, trial.settings, radius)
        return self._cache[key]

    @staticmethod
    def _value(report: ta.TrialReport, attribute: str):
        if attribute == "energy":
            source = report.energy_source
            return report.energy_wh[source] if source else None
        return getattr(report, attribute)

    def refresh(self, *_args) -> None:
        if not hasattr(self, "curve_a"):
            return
        # Autres essais ou autre grandeur : vue d'ensemble.
        self.zoom.user_view = False
        key_a, key_b = self.combo_a.currentData(), self.combo_b.currentData()
        first = self._load(key_a) if key_a else None
        second = self._load(key_b) if key_b else None
        self._fill_table(first, second)
        common = self._offer_measured_quantities(first, second)
        self._draw(first, second, common)

    @classmethod
    def _has_quantity(cls, data, mode: str) -> bool:
        """L'essai contient-il au moins une valeur exploitable pour cette grandeur ?

        Les mesures absentes sont omises des échantillons ; une valeur numérique de
        zéro reste donc une mesure valide et doit compter pour la comparaison.
        """
        if data is None:
            return False
        _label, _report, samples, _settings, radius = data
        return bool(cls._series(samples, mode, radius))

    def _offer_measured_quantities(self, first, second) -> bool:
        """Liste des grandeurs : seules celles mesurées dans A ET dans B sont choisissables.

        Ainsi la grandeur choisie montre toujours la courbe bleue (A) et la jaune (B).
        Les autres sont grisées, avec la raison au survol. Si la grandeur affichée n'est
        plus commune, la première commune la remplace. Rend False s'il n'y en a aucune.
        """
        model = self.graph_combo.model()
        common = []
        for index in range(self.graph_combo.count()):
            mode = self.graph_combo.itemData(index)
            in_a, in_b = self._has_quantity(first, mode), self._has_quantity(second, mode)
            if in_a and in_b:
                reason = ""
                common.append(index)
            elif in_a:
                reason = "Pas mesurée dans l'essai B"
            elif in_b:
                reason = "Pas mesurée dans l'essai A"
            else:
                reason = "Pas mesurée dans les essais A et B"
            model.item(index).setEnabled(bool(not reason))
            # QStandardItem n'est pas traduit d'office (language.py) : tr() ici.
            model.item(index).setToolTip(tr(reason) if reason else "")
        if common and self.graph_combo.currentIndex() not in common:
            self.graph_combo.blockSignals(True)
            self.graph_combo.setCurrentIndex(common[0])
            self.graph_combo.blockSignals(False)
        return bool(common)

    def _fill_table(self, first, second) -> None:
        rows = []
        tooltips = []
        for label, attribute, decimals, unit, tooltip in self.ROWS:
            a = self._value(first[1], attribute) if first else None
            b = self._value(second[1], attribute) if second else None
            a_text, b_text = number(a, decimals, unit), number(b, decimals, unit)
            delta = "--"
            if a is not None and b is not None and a == 0:
                delta = "Base nulle"
                tooltip = (
                    f"{tooltip}\nÉcart en pourcentage non défini : "
                    "la valeur de référence de l'essai A est nulle."
                )
            elif a is not None and b is not None:
                change = (b - a) / abs(a) * 100
                delta = ("+" if change >= 0 else "") + number(change, 1, "%")
            tooltips.append(tooltip)
            rows.append((label, a_text, b_text, delta))
        analysis_tables.fill_side_table(self.table, self.TABLE_HEADER, rows,
                                        header_colors={1: COMPARE_COLORS[0], 2: COMPARE_COLORS[1]},
                                        tooltips=tooltips)

    @staticmethod
    def _series(samples, mode: str, radius: float | None) -> list[tuple[float, float]]:
        """Points (temps, valeur) de la grandeur choisie, au plus MAX_CURVE_POINTS."""
        stride = max(1, len(samples) // CompareView.MAX_CURVE_POINTS)
        points = []
        for sample in samples[::stride]:
            time = sample.get("time")
            if time is None:
                continue
            if mode == "speed":
                value = ta.speed_kmh(sample, radius)
            elif mode == "ELEC_PWR":
                value = sample.get("ELEC_PWR")
                if value is None:
                    powers = ta.sample_powers(sample)
                    value = powers.get("bat", powers.get("mot"))
            elif mode == "SPEED_SETPOINT":
                value = sample.get("SPEED_SETPOINT")
            else:
                value = sample.get(mode)
            if value is not None:
                points.append((float(time), float(value)))
        return points

    @staticmethod
    def _set_curve(curve: pg.PlotDataItem, points, **options) -> None:
        curve.setData([p[0] for p in points], [p[1] for p in points], **options)

    def _redraw_for_zoom(self) -> None:
        """Vue changée à la souris ou rendue : graduations (ou vue d'ensemble) recalculées."""
        if self._last_draw is not None:
            self._draw(*self._last_draw)

    def _draw(self, first, second, common: bool = True) -> None:
        self._last_draw = (first, second, common)
        mode = self.graph_combo.currentData()
        _list_text, y_title, graph_title = self.GRAPHS[mode]
        self.graph_title.setText(graph_title if common else "Choisir deux essais qui ont mesuré la même grandeur")
        _style_plot(self.plot, "Temps (s)", y_title)
        # Aucune grandeur commune : message au centre du graphe, pas de courbe.
        self.no_common_label.setVisible(not common)
        any_setpoint = False
        drawn: list[tuple[float, float]] = []
        for curve, setpoint, data in ((self.curve_a, self.setpoint_a, first),
                                      (self.curve_b, self.setpoint_b, second)):
            setpoint.setData([], [])
            if data is None or not common:
                curve.setData([], [])
                continue
            _label, _report, samples, _settings, radius = data
            points = self._series(samples, mode, radius)
            self._set_curve(curve, points)
            if mode == "speed":
                # Consigne tracée seulement si l'essai en a reçu une (non nulle).
                targets = self._series(samples, "SPEED_SETPOINT", radius)
                if any(value > 0 for _time, value in targets):
                    self._set_curve(setpoint, targets)
                    drawn.extend(targets)
                    any_setpoint = True
            drawn.extend(points)
        self.legend_setpoint.setVisible(any_setpoint)
        # Axes bornés à des valeurs rondes, 0 compris, comme dans la Supervision.
        xs = [x for x, _y in drawn] or [0.0]
        ys = [y for _x, y in drawn] or [0.0]
        y_floor = self.Y_MIN_SPAN.get(mode, 1.0)
        user_view = self.zoom.user_view
        set_axis_scale(self.plot, self.grid,
                       (min(0.0, min(xs)), max(xs) if max(xs) > 0 else 60.0),
                       (min(0.0, min(ys)), max(y_floor, max(ys))),
                       set_x=not user_view, set_y=not user_view)


def style_sheet() -> str:
    """Styles des vues ajoutées (concaténés à la feuille de style de la page)."""
    return f"""
        #AnalysisKpiBand {{
            background: transparent;
            border: none;
        }}
        #AnalysisInnerPanel {{
            background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                stop: 0 {Colors.DARK_PANEL_SOFT}, stop: 1 {Colors.DARK_PANEL});
            border: 1px solid {Colors.DARK_BORDER_SOFT};
            border-radius: {Spacing.RADIUS}px;
        }}
        #AnalysisViewPanel {{
            background: transparent;
            border: none;
        }}
        #KpiCard {{
            background: transparent;
            border: none;
        }}
        #KpiTitle {{
            color: {Colors.DARK_TEXT};
            font-size: {Typography.TITLE_SIZE}px;
            font-weight: {Typography.TITLE_WEIGHT};
            border: none;
            background: transparent;
        }}
        #KpiIcon {{
            border: none;
            background: transparent;
        }}
        #KpiValue {{
            color: {Colors.DARK_TEXT};
            font-size: {Typography.VALUE_SIZE + 6}px;
            font-weight: {Typography.TITLE_WEIGHT};
            border: none;
            background: transparent;
        }}
        #KpiValue[state="warning"] {{ color: {Colors.STATE_WARNING}; }}
        #SetpointStats {{
            color: {Colors.DARK_SUBTITLE};
            font-size: 10px;
            font-weight: 650;
            border: none;
            background: transparent;
        }}
        #GraphTitle {{
            color: {Colors.DARK_TEXT};
            font-size: {Typography.TITLE_SIZE}px;
            font-weight: {Typography.TITLE_WEIGHT};
            border: none;
            background: transparent;
        }}
        #GraphLegend {{
            font-size: 10px;
            font-weight: 700;
            border: none;
            background: transparent;
        }}
        #InspectionTable:focus {{
            border: 1px solid {Colors.DARK_CYAN};
        }}
        #InspectionTable::item:selected {{
            background-color: {Colors.DARK_SIDEBAR_SELECTED};
            color: {Colors.DARK_TEXT};
        }}
        #CompareEmptyMessage {{
            color: {Colors.DARK_SUBTITLE};
            font-size: {Typography.BODY_SIZE}px;
            font-weight: 600;
            background: transparent;
        }}
    """
