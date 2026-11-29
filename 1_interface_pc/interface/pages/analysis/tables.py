"""Tableaux de la page Analyse : tableau des données et panneaux de droite
(Inspection, Comparaison des essais), construits et remplis de la même façon."""

from bisect import bisect_left

import qtawesome as qta
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from communication.protocol import (
    MEASUREMENT_LABELS,
    measurement_title,
)
from interface import theme
from interface.i18n.language import ACCESSIBLE_SOURCE_ROLE, set_accessibility_text, tr
from interface.display_format import (
    AUTO_RANGE_KEYS,
    format_measurement,
    format_number,
)
from interface.theme import (
    SERIES_COLOR_BY_KEY,
    Colors,
)

CURSOR_COLOR = theme.CURSOR_COLOR
DROP_DOWN_ARROW_DARK_PATH = theme.DROP_DOWN_ARROW_DARK_PATH


TABLE_COLUMNS = (
    ("time", "t", "(s)"),
    ("TOR", "Couple", "(N·m)"),
    ("SPD", "Vitesse", "(tr/min)"),
    ("MECH_PWR", "P méca", "(W)"),
    ("BAT_VOLT", "V", "(V)"),
    ("BAT_CURR", "I", "(A)"),
    ("BAT_PWR", "P", "(W)"),
    ("MOT_VOLT", "V", "(V)"),
    ("MOT_CURR", "I", "(A)"),
    ("MOT_PWR", "P", "(W)"),
    ("SLOPE", "Pente", "(%)"),
    ("PWM", "PWM frein", "(%)"),
    ("TEMP", "Temp.", "(°C)"),
    ("EFF", "Rendement", "(%)"),
)
TABLE_COLUMN_BY_KEY = {key: (label, unit) for key, label, unit in TABLE_COLUMNS}
HEADER_GROUPS = (
    ("Temps", 0, 1),
    ("Roue", 1, 3),
    ("Batterie", 4, 3),
    ("Moteur", 7, 3),
    ("Charge", 10, 2),
    ("Frein", 12, 1),
    ("Rendement", 13, 1),
)

TABLE_BACKGROUND = Colors.DARK_PANEL

TABLE_ALTERNATE_BACKGROUND = Colors.TABLE_ALTERNATE

TABLE_HEADER_BACKGROUND = Colors.DARK_PANEL_SOFT

TABLE_GROUP_BACKGROUND = Colors.TABLE_GROUP

TABLE_GRID_COLOR = Colors.DARK_GRID

SIGNAL_COLORS = {
    **SERIES_COLOR_BY_KEY,
    "time": Colors.DARK_TEXT,
}

SIGNAL_LABELS = {
    key: measurement_title(key)
    for key in MEASUREMENT_LABELS
}
SIGNAL_LABELS.update({
    "BAT_PWR": "Puissance batterie (W)",
    "MOT_PWR": "Puissance moteur (W)",
    "SLOPE": "Pente (%)",
    "PWM": "Rapport cyclique frein (%)",
})
ACCESSIBLE_SIGNAL_LABELS = {
    key: MEASUREMENT_LABELS.get(key, label)
    for key, label in SIGNAL_LABELS.items()
}
ACCESSIBLE_SIGNAL_LABELS.update({
    "BAT_PWR": "Puissance batterie",
    "MOT_PWR": "Puissance moteur",
    "SLOPE": "Pente",
    "PWM": "Rapport cyclique frein",
    "time": "Temps",
})
VALUE_DECIMALS = {
    "time": 1,
    # Resolution du couplemetre : 0,001 N·m et 0,1 tr/min (interface.display_format).
    "TOR": 3,
    "SPD": 1,
    "MECH_PWR": 0,
    "ELEC_PWR": 0,
    "BAT_VOLT": 1,
    "BAT_CURR": 1,
    "BAT_PWR": 0,
    "MOT_VOLT": 1,
    "MOT_CURR": 1,
    "MOT_PWR": 0,
    "SLOPE": 1,
    "PWM": 0,
    "TEMP": 1,
    "EFF": 1,
}

def _refresh_theme_tokens() -> None:
    """Relit les couleurs pouvant changer pendant la session."""
    global TABLE_BACKGROUND, TABLE_ALTERNATE_BACKGROUND, TABLE_HEADER_BACKGROUND
    global TABLE_GROUP_BACKGROUND, TABLE_GRID_COLOR, CURSOR_COLOR
    global DROP_DOWN_ARROW_DARK_PATH

    TABLE_BACKGROUND = Colors.DARK_PANEL
    TABLE_ALTERNATE_BACKGROUND = Colors.TABLE_ALTERNATE
    TABLE_HEADER_BACKGROUND = Colors.DARK_PANEL_SOFT
    TABLE_GROUP_BACKGROUND = Colors.TABLE_GROUP
    TABLE_GRID_COLOR = Colors.DARK_GRID
    CURSOR_COLOR = theme.CURSOR_COLOR
    DROP_DOWN_ARROW_DARK_PATH = theme.DROP_DOWN_ARROW_DARK_PATH
    SIGNAL_COLORS.update(SERIES_COLOR_BY_KEY)
    SIGNAL_COLORS["time"] = Colors.DARK_TEXT

def format_tracer_value(key: str, value: float) -> str:
    """Écrit une valeur comme la Supervision (puissances à 3 chiffres significatifs)."""
    if key in AUTO_RANGE_KEYS:
        return format_measurement(key, value)
    return format_number(value, VALUE_DECIMALS.get(key, 1))

# Unité de la colonne temps : secondes ou minutes:secondes (bouton horloge du tableau).
TIME_UNITS = {"s": "(s)", "mmss": "(mn:s)"}
TABLE_COLLAPSED_HEIGHT = 220
# Sur un petit écran, le tableau réduit peut descendre jusqu'à cette hauteur
# plutôt que de faire apparaître une barre de défilement.
TABLE_MIN_HEIGHT = 150


# Signaux de l'Inspection, dans l'ordre des lignes, avec un nom court qui tient
# dans la colonne (« Vitesse (tr/min) » était coupé).
INSPECTION_KEYS = ("TOR", "SPD", "ELEC_PWR", "MECH_PWR", "TEMP", "EFF")
INSPECTION_LABELS = {
    "TOR": "Couple N·m",
    "SPD": "Vitesse tr/min",
    "ELEC_PWR": "P élec W",
    "MECH_PWR": "P méca W",
    "TEMP": "Temp. °C",
    "EFF": "Rendement %",
}
INSPECTION_HEADER = ("Signal", "Valeur", "Min", "Moy.", "Max")
SIDE_ROW_HEIGHT = 24


def build_side_panel(
    title: str,
    column_count: int,
    *,
    keyboard_accessible: bool = True,
) -> tuple[QFrame, QTableWidget]:
    """Panneau de droite : titre + tableau dont la 1re ligne sert d'en-tête.

    Même construction pour l'Inspection et pour la Comparaison des essais.
    """
    panel = QFrame()
    panel.setObjectName("SidePanel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(12, 10, 12, 10)
    layout.setSpacing(8)
    title_label = QLabel(title)
    title_label.setObjectName("SidePanelTitle")
    layout.addWidget(title_label)

    table = QTableWidget(0, column_count)
    table.setObjectName("InspectionTable")
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    if keyboard_accessible:
        table.setSelectionBehavior(QAbstractItemView.SelectItems)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setFocusPolicy(Qt.StrongFocus)
        set_accessibility_text(
            table,
            name=title,
            description="Tableau navigable au clavier. Utilisez les flèches pour parcourir les cellules.",
        )
    else:
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
    table.setFrameShape(QFrame.NoFrame)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    # Tableau un peu au-dessus du centre : 1 part de la place libre dessus, 2 dessous
    # (sa hauteur suit ses lignes, voir fill_side_table).
    layout.addStretch(1)
    layout.addWidget(table)
    layout.addStretch(2)
    return panel, table


def fill_side_table(
    table: QTableWidget,
    header: tuple[str, ...],
    rows: list[tuple[str, ...]],
    *,
    first_column_colors: list[str] | None = None,
    header_colors: dict[int, str] | None = None,
    tooltips: list[str] | None = None,
    accessible_cells: bool = True,
) -> None:
    """Remplit un panneau de droite : en-tête, puis lignes à fond alterné.

    Les cellules existantes sont mises à jour sur place (pas recréées) : rapide à
    chaque mesure, et un simple rappel suffit pour recolorer au changement de thème.
    tooltips : explication de chaque ligne, au survol de son libellé.
    """
    table.setRowCount(1 + len(rows))
    for row, values in enumerate((header, *rows)):
        for column, text in enumerate(values):
            item = table.item(row, column)
            if item is None:
                item = QTableWidgetItem()
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(row, column, item)
            item.setText(text)
            if accessible_cells:
                item.setData(ACCESSIBLE_SOURCE_ROLE, (header[column], text))
                item.setData(Qt.AccessibleTextRole, f"{tr(header[column])} : {text}")
            if row == 0:
                item.setTextAlignment(Qt.AlignCenter)
                item.setBackground(QColor(TABLE_GROUP_BACKGROUND))
                color = (header_colors or {}).get(column, Colors.DARK_TEXT)
            else:
                item.setTextAlignment(Qt.AlignCenter if column else Qt.AlignLeft | Qt.AlignVCenter)
                item.setBackground(QColor(TABLE_BACKGROUND if row % 2 else TABLE_ALTERNATE_BACKGROUND))
                if column == 0:
                    color = (first_column_colors[row - 1] if first_column_colors
                             else Colors.DARK_SUBTITLE)
                    item.setToolTip(tooltips[row - 1] if tooltips else "")
                else:
                    color = Colors.DARK_TEXT
            item.setForeground(QColor(color))
        table.setRowHeight(row, SIDE_ROW_HEIGHT)
    # Hauteur juste égale aux lignes : le panneau peut centrer le tableau.
    # Hauteur réelle des lignes (Windows peut les agrandir selon la police et le zoom
    # de l'écran) : sinon la dernière ligne serait coupée.
    table.setFixedHeight(table.verticalHeader().length() + 2 * table.frameWidth() + 2)


def format_minutes_seconds(seconds: float) -> str:
    """533,4 s -> « 8:53,4 » (minutes:secondes, un dixième)."""
    sign = "-" if seconds < 0 else ""
    # Arrondi au dixième AVANT le découpage : 59,96 s donne « 1:00,0 », pas « 0:60,0 ».
    tenths = round(abs(float(seconds)) * 10)
    minutes, rest_tenths = divmod(tenths, 600)
    return f"{sign}{int(minutes)}:{format_number(rest_tenths / 10, 1).zfill(4)}"


class AnalysisTables:
    """Bloc de méthodes utilisé par TracerPage sur la même instance.

    Cette composition conserve les signaux et l’état existants pendant
    la réorganisation des fichiers.
    """

    def _build_inspection_panel(self) -> QFrame:
        """Panneau « Inspection » : valeur, min, moyenne et max par signal."""
        panel, self.inspection_table = build_side_panel(
            "Inspection : dernière mesure", len(INSPECTION_HEADER), keyboard_accessible=False
        )
        self.inspection_title = panel.findChild(QLabel, "SidePanelTitle")
        # Échantillon sous le curseur du graphe ; None = dernière mesure.
        self._cursor_sample: dict[str, float] | None = None
        self.inspection_table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._reset_inspection_stats()
        self._refresh_inspection_table(None)
        return panel

    def _build_table_panel(self) -> QFrame:
        """Panneau du tableau des données (en-têtes groupés + lignes)."""
        panel = QFrame()
        panel.setObjectName("TracerTablePanel")
        panel.setMinimumHeight(TABLE_MIN_HEIGHT)
        panel.setMaximumHeight(TABLE_COLLAPSED_HEIGHT)
        self.table_panel = panel
        self.time_format = "s"

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        title_row = QHBoxLayout()
        title = QLabel("Tableau des données")
        title.setObjectName("TablePanelTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        self.summary_label = QLabel("Aucune donnée")
        self.summary_label.setObjectName("TracerSummary")
        self.summary_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        title_row.addWidget(self.summary_label)
        title_row.addSpacing(6)
        # ⌄⌄ : le tableau prend toute la hauteur de la page (graphes masqués) ou revient.
        self.expand_table_button = self._table_icon_button("fa5s.angle-double-down", "Agrandir le tableau")
        self.expand_table_button.toggled.connect(self.set_table_expanded)
        title_row.addWidget(self.expand_table_button)
        # Horloge : colonne temps en secondes ou en minutes:secondes.
        self.time_format_button = self._table_icon_button("fa5.clock", "Afficher le temps en minutes:secondes")
        self.time_format_button.toggled.connect(
            lambda checked: self.set_time_format("mmss" if checked else "s"))
        title_row.addWidget(self.time_format_button)
        layout.addLayout(title_row)

        layout.addWidget(self._build_header_table())
        layout.addWidget(self._build_table(), 1)
        return panel

    def _table_icon_button(self, icon_name: str, tooltip: str) -> QPushButton:
        """Petit bouton carré à bascule, icône seule (barre du tableau)."""
        button = QPushButton(qta.icon(icon_name, color=Colors.DARK_TEXT), "")
        button.setObjectName("TracerToolButton")
        button.setProperty("icon_name", icon_name)
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(28, 28)
        button.setIconSize(QSize(14, 14))
        button.setToolTip(tooltip)
        return button

    def set_table_expanded(self, expanded: bool) -> None:
        """Agrandit le tableau sur la hauteur des graphes, ou le remet à sa taille."""
        self.table_panel.setMaximumHeight(16777215 if expanded else TABLE_COLLAPSED_HEIGHT)
        self.analysis_area.setVisible(not expanded)
        self.layout().setStretchFactor(self.table_panel, 1 if expanded else 0)
        icon_name = "fa5s.angle-double-up" if expanded else "fa5s.angle-double-down"
        self.expand_table_button.setProperty("icon_name", icon_name)
        self.expand_table_button.setIcon(qta.icon(icon_name, color=Colors.DARK_TEXT))
        self.expand_table_button.setToolTip("Réduire le tableau" if expanded else "Agrandir le tableau")
        self.table.scrollToBottom()

    def set_time_format(self, time_format: str) -> None:
        """Colonne temps en secondes (« s ») ou en minutes:secondes (« mmss »).

        Seule la colonne temps est réécrite, sur place : avant, les 900 lignes étaient
        reconstruites (lent, surtout en direct).
        """
        self.time_format = time_format
        unit = self.header_table.cellWidget(1, 0).findChild(QLabel, "HeaderUnitText")
        if unit is not None:
            unit.setText(TIME_UNITS[time_format])
        self.time_format_button.setToolTip(
            "Afficher le temps en secondes" if time_format == "mmss"
            else "Afficher le temps en minutes:secondes")
        shown = self.samples[-self.table.rowCount():] if self.table.rowCount() else []
        for row, sample in enumerate(shown):
            item = self.table.item(row, 0)
            if item is not None:
                item.setText(self._format_value("time", sample.get("time")))
        self._update_summary(self.samples[-1] if self.samples else None)

    def _build_header_table(self) -> QTableWidget:
        """Configure le tableau d'en-têtes fixe (groupes et unités)."""
        table = self.header_table
        table.setObjectName("TracerHeaderTable")
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(False)
        table.setShowGrid(True)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        set_accessibility_text(
            table,
            name="En-têtes du tableau des mesures",
            description="Les valeurs et intitulés de colonnes sont disponibles dans le tableau des mesures.",
        )
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setFrameShape(QFrame.NoFrame)
        table.setRowHeight(0, 24)
        table.setRowHeight(1, 28)
        table.setFixedHeight(52)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        return table

    def _build_table(self) -> QTableWidget:
        """Configure le tableau défilant des mesures."""
        self.table.setObjectName("TracerTable")
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setFocusPolicy(Qt.StrongFocus)
        set_accessibility_text(
            self.table,
            name="Tableau des mesures",
            description="Tableau navigable au clavier. Utilisez les flèches pour parcourir les lignes et colonnes.",
        )
        self.table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.table.setFrameShape(QFrame.NoFrame)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(58)
        self.table.horizontalHeader().sectionResized.connect(self._sync_header_column_widths)
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.installEventFilter(self)
        return self.table

    def _sync_header_column_widths(self, *_args) -> None:
        """Aligne les colonnes de l'en-tête sur celles du tableau."""
        for column_index in range(len(TABLE_COLUMNS)):
            self.header_table.setColumnWidth(
                column_index,
                self.table.columnWidth(column_index),
            )

    def _build_static_headers(self) -> None:
        """Remplit l'en-tête : ligne des groupes, puis colonnes avec unités."""
        self.header_table.clearSpans()
        for title, start_column, span in HEADER_GROUPS:
            if span > 1:
                self.header_table.setSpan(0, start_column, 1, span)
            data_key = TABLE_COLUMNS[start_column][0]
            self._set_header_widget(0, start_column, title, "", data_key, level="group")

        for column_index, (data_key, label, unit) in enumerate(TABLE_COLUMNS):
            if data_key == "time":
                unit = TIME_UNITS[self.time_format]
            self._set_header_widget(1, column_index, label, unit, data_key, level="column")

        self._sync_header_column_widths()

    def _set_header_widget(
        self,
        row: int,
        column: int,
        label_text: str,
        unit_text: str,
        data_key: str,
        level: str,
    ) -> None:
        """Crée une cellule d'en-tête colorée (libellé + unité)."""
        accent = SIGNAL_COLORS.get(data_key, Colors.DARK_TEXT)
        header_bg = TABLE_GROUP_BACKGROUND if level == "group" else TABLE_HEADER_BACKGROUND
        container = QFrame()
        container.setObjectName("HeaderGroup" if level == "group" else "HeaderColumn")
        container.setStyleSheet(
            f"""
            QFrame#{container.objectName()} {{
                background-color: {header_bg};
                border: none;
            }}
            QLabel {{
                color: {accent};
                background-color: transparent;
                border: none;
            }}
            """
        )

        layout = QVBoxLayout(container)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)
        title = QLabel(label_text)
        title.setObjectName("HeaderMainText")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        if unit_text:
            unit = QLabel(unit_text)
            unit.setObjectName("HeaderUnitText")
            unit.setAlignment(Qt.AlignCenter)
            layout.addWidget(unit)
        self.header_table.setCellWidget(row, column, container)

    def _append_table_sample(self, sample: dict[str, float]) -> None:
        """Ajoute une ligne au tableau (MAX_TABLE_ROWS lignes au plus)."""
        row_index = self.table.rowCount()
        self.table.insertRow(row_index)
        self.table.setRowHeight(row_index, 22)

        for column_index, (data_key, _label, _unit) in enumerate(TABLE_COLUMNS):
            text = self._format_value(data_key, sample.get(data_key))
            item = self._make_table_item(text, data_key, row_index)
            self.table.setItem(row_index, column_index, item)

        while self.table.rowCount() > self.MAX_TABLE_ROWS:
            self.table.removeRow(0)
        self.table.scrollToBottom()

    def _rebuild_table(self) -> None:
        """Reconstruit le tableau à partir des derniers échantillons, en une passe.

        Nombre de lignes fixé une fois, dessin suspendu, un seul défilement en bas.
        """
        shown = self.samples[-self.MAX_TABLE_ROWS:]
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(shown))
            for row_index, sample in enumerate(shown):
                self.table.setRowHeight(row_index, 22)
                for column_index, (data_key, _label, _unit) in enumerate(TABLE_COLUMNS):
                    text = self._format_value(data_key, sample.get(data_key))
                    self.table.setItem(row_index, column_index,
                                       self._make_table_item(text, data_key, row_index))
        finally:
            self.table.setUpdatesEnabled(True)
        self.table.scrollToBottom()

    def _make_table_item(
        self,
        text: str,
        data_key: str,
        row_index: int,
    ) -> QTableWidgetItem:
        """Cellule centrée, à la couleur du signal, sur fond alterné."""
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignCenter)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        label, unit = TABLE_COLUMN_BY_KEY[data_key]
        if data_key == "time":
            label = "Temps"
            unit = TIME_UNITS[self.time_format]
        else:
            label = ACCESSIBLE_SIGNAL_LABELS.get(data_key, label)
        accessible_value = "donnée absente" if text == "--" else text
        item.setData(ACCESSIBLE_SOURCE_ROLE, (label, unit, accessible_value))
        item.setData(
            Qt.AccessibleTextRole,
            f"{tr(label)} {unit} : {accessible_value}".strip(),
        )
        row_bg = TABLE_BACKGROUND if row_index % 2 == 0 else TABLE_ALTERNATE_BACKGROUND
        item.setBackground(QColor(row_bg))
        item.setForeground(QColor(SIGNAL_COLORS.get(data_key, Colors.DARK_TEXT)))
        return item

    def _format_value(self, key: str, value: float | None) -> str:
        """Met en forme une valeur du tableau ; « -- » si absente."""
        if value is None:
            return "--"
        if key == "time" and self.time_format == "mmss":
            return format_minutes_seconds(value)
        return format_tracer_value(key, value)

    def _reset_inspection_stats(self) -> None:
        """Min, max, somme et nombre par signal, recalculés sur les échantillons affichés."""
        self._inspection_stats: dict[str, list[float]] = {}
        for sample in self.samples:
            self._add_inspection_stats(sample)

    def _add_inspection_stats(self, sample: dict[str, float]) -> None:
        """Ajoute une mesure aux statistiques (coût fixe, au lieu de tout relire)."""
        for key in INSPECTION_KEYS:
            value = sample.get(key)
            if value is None:
                continue
            stats = self._inspection_stats.get(key)
            if stats is None:
                self._inspection_stats[key] = [value, value, value, 1]
            else:
                stats[0] = min(stats[0], value)
                stats[1] = max(stats[1], value)
                stats[2] += value
                stats[3] += 1

    def _on_graph_cursor_moved(self, sample_time: float | None) -> None:
        """Curseur sur le graphe : colonne « Valeur » = l'échantillon sous le curseur."""
        if sample_time is None or not self.samples:
            self._cursor_sample = None
            self.inspection_title.setText("Inspection : dernière mesure")
            self._refresh_inspection_table(self.samples[-1] if self.samples else None)
            return
        times = [sample["time"] for sample in self.samples]
        index = min(max(bisect_left(times, sample_time), 0), len(times) - 1)
        if index > 0 and abs(times[index - 1] - sample_time) <= abs(times[index] - sample_time):
            index -= 1
        self._cursor_sample = self.samples[index]
        self.inspection_title.setText(
            f"Inspection au curseur : t = {self._format_value('time', times[index])} s"
            if self.time_format == "s"
            else f"Inspection au curseur : t = {self._format_value('time', times[index])}"
        )
        self._refresh_inspection_table(self._cursor_sample)

    def _refresh_inspection_table(self, latest_sample: dict[str, float] | None) -> None:
        """Valeur (curseur ou dernière mesure), min, moyenne et max de chaque signal."""
        if self._cursor_sample is not None:
            latest_sample = self._cursor_sample
        rows = []
        for key in INSPECTION_KEYS:
            stats = self._inspection_stats.get(key)
            current = None if latest_sample is None else latest_sample.get(key)
            rows.append((
                INSPECTION_LABELS[key],
                self._format_value(key, current),
                self._format_value(key, stats[0] if stats else None),
                self._format_value(key, stats[2] / stats[3] if stats else None),
                self._format_value(key, stats[1] if stats else None),
            ))
        fill_side_table(self.inspection_table, INSPECTION_HEADER, rows,
                        first_column_colors=[SIGNAL_COLORS.get(key, Colors.DARK_TEXT) for key in INSPECTION_KEYS],
                        accessible_cells=False)

    def _update_summary(self, sample: dict[str, float] | None) -> None:
        """Résumé au-dessus du tableau : temps, vitesse et rendement ; « Aucune donnée » sinon."""
        if sample is None:
            self.summary_label.setText("Aucune donnée")
            return
        time_text = self._format_value("time", sample.get("time"))
        if self.time_format == "s":
            time_text += " s"
        speed_text = self._format_value("SPD", sample.get("SPD"))
        eff_text = self._format_value("EFF", sample.get("EFF"))
        self.summary_label.setText(f"t {time_text} | SPD {speed_text} | Eff {eff_text} %")
