"""Archives : filtres, journal, énergie, notes et ouverture dans Analyse."""

from __future__ import annotations

import csv
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QDate, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QCalendarWidget, QComboBox, QDateEdit, QFileDialog, QFrame,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem,
    QToolButton, QVBoxLayout, QWidget,
)

from communication.mega_config import snapshot_summary_lines
from interface.graphs.history_graph import HistoryGraph
from interface.theme import Colors, DROP_DOWN_ARROW_DARK_PATH, Typography, button_role_styles
from services.trial_review import (
    STATUS_LABELS, battery_energy, number_text, range_text, review_samples,
    speed_from_rpm, speed_unit, trial_status,
)
from storage.trial_archive import (
    TrialSummary, delete_trial, export_trial_csv, list_trials, load_measurements, save_note,
)


def format_duration(seconds: float) -> str:
    total = int(round(max(0, float(seconds))))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class HistoryPage(QWidget):
    log_requested = Signal(str, str)
    analysis_requested = Signal(object)
    TRIAL_HEADERS = ("Essai", "Date / heure", "Durée", "Vitesse", "Pente", "État")
    JOURNAL_HEADERS = ("Heure", "Type", "Événement")
    STATUS_STYLES = {
        "completed": ("fa5s.check-circle", "DARK_BLUE"),
        "interrupted": ("fa5s.exclamation-triangle", "STATE_WARNING"),
        "alarm": ("fa5s.exclamation-triangle", "STATE_CRITICAL"),
    }
    LEVEL_STYLES = {
        "information": ("INFO", "fa5s.info-circle", "DARK_CYAN"),
        "succes": ("INFO", "fa5s.check-circle", "STATE_NORMAL"),
        "avertissement": ("AVERT.", "fa5s.exclamation-triangle", "STATE_WARNING"),
        "defaut": ("ALARME", "fa5s.exclamation-triangle", "STATE_CRITICAL"),
    }

    def __init__(self, archive_dir: Path):
        super().__init__()
        self.setObjectName("HistoryPage")
        self.setMinimumHeight(570)
        self.archive_dir = Path(archive_dir)
        self.export_directory = ""
        self.trials: list[TrialSummary] = []
        self.current_trial: TrialSummary | None = None
        self._samples: list[dict[str, float]] = []
        self._drafts: dict[str, str] = {}
        self._date_bounds = None
        self._icons = []
        self._compact = False
        self._build_ui()
        self._apply_style()
        self.refresh()

    def _panel(self):
        panel = QFrame()
        panel.setObjectName("HistoryPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        return panel, layout

    def _heading(self, layout, text, icon):
        row = QHBoxLayout()
        mark = QLabel()
        mark.setFixedSize(22, 22)
        self._icons.append((mark, icon))
        mark.setPixmap(qta.icon(icon, color=Colors.DARK_CYAN).pixmap(20, 20))
        label = QLabel(text)
        label.setObjectName("HistorySection")
        row.addWidget(mark)
        row.addWidget(label, 1)
        layout.addLayout(row)
        return label, row

    def _button(self, text, icon, primary=False):
        button = QPushButton(qta.icon(icon, color=Colors.DARK_TEXT), text)
        button.setProperty("historyIcon", icon)
        button.setObjectName("HistoryPrimaryButton" if primary else "HistoryButton")
        button.setMinimumHeight(36)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _table(self, headers, stretch):
        table = QTableWidget(0, len(headers))
        table.setObjectName("HistoryTable")
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(34)
        table.setShowGrid(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setTextElideMode(Qt.ElideRight)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column in range(len(headers)):
            header.setSectionResizeMode(column, QHeaderView.Stretch if column == stretch else QHeaderView.ResizeToContents)
        return table

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)
        root.addWidget(self._build_filters())
        self.columns = QBoxLayout(QBoxLayout.LeftToRight)
        self.columns.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(self._build_list(), 3)
        left.addWidget(self._build_journal(), 2)
        self.columns.addLayout(left, 53)
        self.columns.addWidget(self._build_detail(), 47)
        root.addLayout(self.columns, 1)

    def resizeEvent(self, event):
        compact = self.width() < 1100
        if compact != self._compact:
            self._compact = compact
            self.columns.setDirection(QBoxLayout.TopToBottom if compact else QBoxLayout.LeftToRight)
            self.updateGeometry()
        super().resizeEvent(event)

    def _build_filters(self):
        panel = QFrame()
        panel.setObjectName("HistoryPanel")
        row = QHBoxLayout(panel)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(10)
        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("HistoryField")
        self.search_edit.setMinimumHeight(30)
        self.search_edit.setMinimumWidth(150)
        self.search_edit.setPlaceholderText("Rechercher un essai…")
        self.search_edit.addAction(qta.icon("fa5s.search", color=Colors.DARK_SUBTITLE), QLineEdit.LeadingPosition)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filter)
        row.addWidget(self.search_edit, 3)
        self.date_from, self.date_to = QDateEdit(), QDateEdit()
        for caption, field in (("Du", self.date_from), ("Au", self.date_to)):
            row.addWidget(QLabel(caption))
            field.setObjectName("HistoryField")
            field.setDisplayFormat("dd/MM/yyyy")
            field.setCalendarPopup(True)
            field.setMinimumHeight(30)
            field.setMinimumWidth(112)
            field.dateChanged.connect(self._apply_filter)
            row.addWidget(field, 1)
        self.status_combo = QComboBox()
        self.status_combo.setObjectName("HistoryField")
        self.status_combo.setMinimumHeight(30)
        self.status_combo.addItem("Statut : Tous", "all")
        for key, label in STATUS_LABELS.items():
            self.status_combo.addItem(label, key)
        self.status_combo.currentIndexChanged.connect(self._apply_filter)
        row.addWidget(self.status_combo, 1)
        self.refresh_button = self._button("", "fa5s.sync-alt")
        self.refresh_button.setFixedWidth(36)
        self.refresh_button.setToolTip("Actualiser les essais archivés")
        self.refresh_button.clicked.connect(lambda: self.refresh())
        row.addWidget(self.refresh_button)
        return panel

    def _build_list(self):
        panel, layout = self._panel()
        _, row = self._heading(layout, "Essais archivés", "fa5s.list-ul")
        self.count_label = QLabel()
        self.count_label.setObjectName("HistoryMuted")
        row.addWidget(self.count_label)
        self.trials_table = self._table(self.TRIAL_HEADERS, 0)
        self.trials_table.setMinimumHeight(155)
        self.trials_table.horizontalHeader().setMinimumSectionSize(55)
        self.trials_table.setToolTip("Vitesse moyenne mesurée. Les consignes et la pente sont celles publiées par la carte.")
        self.trials_table.itemSelectionChanged.connect(self._on_trial_selected)
        self.trials_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.trials_table.customContextMenuRequested.connect(self._trial_menu)
        layout.addWidget(self.trials_table, 1)
        self.empty_label = QLabel()
        self.empty_label.setObjectName("HistoryMuted")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label, 1)
        foot = QHBoxLayout()
        self.shown_label = QLabel()
        self.shown_label.setObjectName("HistoryMuted")
        foot.addWidget(self.shown_label)
        foot.addStretch(1)
        self.folder_button = self._button("Dossier", "fa5s.folder-open")
        self.folder_button.setToolTip("Ouvrir le dossier des archives")
        self.folder_button.clicked.connect(self._open_archive_folder)
        foot.addWidget(self.folder_button)
        layout.addLayout(foot)
        return panel

    def _build_journal(self):
        panel, layout = self._panel()
        self.journal_title, _ = self._heading(layout, "Journal de l'essai", "fa5s.clipboard-list")
        self.journal_table = self._table(self.JOURNAL_HEADERS, 2)
        self.journal_table.setMinimumHeight(110)
        self.journal_table.setSelectionMode(QAbstractItemView.NoSelection)
        layout.addWidget(self.journal_table, 1)
        self.journal_empty = QLabel("Sélectionnez un essai pour consulter son journal.")
        self.journal_empty.setObjectName("HistoryMuted")
        self.journal_empty.setWordWrap(True)
        layout.addWidget(self.journal_empty)
        return panel

    def _build_detail(self):
        panel, layout = self._panel()
        self.detail_placeholder = QLabel("Sélectionnez un essai dans la liste.")
        self.detail_placeholder.setObjectName("HistoryMuted")
        self.detail_placeholder.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.detail_placeholder, 1)
        self.detail_content = QWidget()
        detail = QVBoxLayout(self.detail_content)
        detail.setContentsMargins(0, 0, 0, 0)
        detail.setSpacing(8)
        layout.addWidget(self.detail_content, 1)
        self.detail_title, head = self._heading(detail, "", "fa5s.flag-checkered")
        self.detail_title.setWordWrap(True)
        self.status_label = QLabel()
        self.status_label.setObjectName("HistoryStatus")
        head.addWidget(self.status_label)
        self.detail_meta = QLabel()
        self.detail_meta.setObjectName("HistoryMuted")
        detail.addWidget(self.detail_meta)
        kpis = QHBoxLayout()
        kpis.setSpacing(0)
        self.kpi_values = {}
        for key, caption in (("duration", "Durée"), ("setpoint", "Consigne"),
                             ("slope", "Pente"), ("energy", "Énergie consommée")):
            box = QFrame()
            box.setObjectName("HistoryKpi")
            tile = QVBoxLayout(box)
            tile.setContentsMargins(5, 6, 5, 6)
            tile.setSpacing(4)
            label = QLabel(caption)
            label.setAlignment(Qt.AlignCenter)
            label.setObjectName("HistoryMuted")
            value = QLabel("--")
            value.setAlignment(Qt.AlignCenter)
            value.setObjectName("HistoryValue")
            value.setWordWrap(True)
            tile.addWidget(label)
            tile.addWidget(value)
            kpis.addWidget(box, 1)
            self.kpi_values[key] = value
        detail.addLayout(kpis)
        self._heading(detail, "Vitesse et consommation", "fa5s.chart-line")
        self.graph = HistoryGraph()
        detail.addWidget(self.graph, 1)
        self.curve_message = QLabel()
        self.curve_message.setObjectName("HistoryMuted")
        self.curve_message.setWordWrap(True)
        detail.addWidget(self.curve_message)
        self._heading(detail, "Notes de l'essai", "fa5s.comment-alt")
        note_row = QHBoxLayout()
        self.note_edit = QPlainTextEdit()
        self.note_edit.setObjectName("HistoryField")
        self.note_edit.setPlaceholderText("Ajouter une observation à cet essai…")
        self.note_edit.setFixedHeight(66)
        self.note_edit.textChanged.connect(self._on_note_edited)
        self.save_note_button = self._button("Enregistrer la note", "fa5s.save")
        self.save_note_button.clicked.connect(self._save_note)
        note_row.addWidget(self.note_edit, 1)
        note_row.addWidget(self.save_note_button)
        detail.addLayout(note_row)
        self.note_status = QLabel()
        self.note_status.setObjectName("HistoryMuted")
        detail.addWidget(self.note_status)
        self.settings_button = self._button("Réglages archivés", "fa5s.sliders-h")
        self.settings_button.setCheckable(True)
        self.detail_settings = QLabel()
        self.detail_settings.setObjectName("HistoryMuted")
        self.detail_settings.setWordWrap(True)
        self.detail_settings.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.detail_settings.hide()
        self.settings_button.toggled.connect(self.detail_settings.setVisible)
        detail.addWidget(self.detail_settings)
        # Une seule ligne en bas : fichier, réglages archivés, Analyse et export.
        actions = QHBoxLayout()
        self.file_label = QLabel()
        self.file_label.setObjectName("HistoryMuted")
        # Colonne étroite : le nom du fichier se coupe avant les boutons.
        self.file_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        actions.addWidget(self.file_label, 1)
        actions.addWidget(self.settings_button)
        self.analysis_button = self._button("Ouvrir dans Analyse", "fa5s.chart-line")
        self.analysis_button.clicked.connect(self._open_analysis)
        self.export_button = self._button("Exporter CSV", "fa5s.file-export", primary=True)
        self.export_button.clicked.connect(self.export_selected_trial)
        actions.addWidget(self.analysis_button)
        actions.addWidget(self.export_button)
        detail.addLayout(actions)
        return panel

    def refresh(self, select_trial_id=None):
        wanted = select_trial_id or (self.current_trial.trial_id if self.current_trial else None)
        self.trials = list_trials(self.archive_dir)
        dates = [QDate(trial.started_at.date()) for trial in self.trials]
        bounds = (min(dates), max(dates)) if dates else (QDate.currentDate(), QDate.currentDate())
        default_period = self._date_bounds is None or (self.date_from.date(), self.date_to.date()) == self._date_bounds
        if default_period:
            for field, value in zip((self.date_from, self.date_to), bounds):
                field.blockSignals(True)
                field.setDate(value)
                field.blockSignals(False)
        self._date_bounds = bounds
        self.trials_table.blockSignals(True)
        self.trials_table.setRowCount(len(self.trials))
        for row, trial in enumerate(self.trials):
            mean_rpm = trial.statistics.get("SPD", {}).get("mean")
            speed = "--" if mean_rpm is None else f"{number_text(speed_from_rpm(trial, mean_rpm))} {speed_unit(trial)}"
            status = trial_status(trial)
            values = (trial.trial_id, trial.started_at.strftime("%d/%m/%Y %H:%M"),
                      format_duration(trial.duration_s), speed,
                      range_text(trial, "SLOPE", "%"), STATUS_LABELS[status])
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(f"{trial.trial_id}\n{trial.end_reason}\n{trial.note}")
                self.trials_table.setItem(row, column, item)
            self._style_status(self.trials_table.item(row, 5), status)
        self.trials_table.clearSelection()
        row = next((i for i, trial in enumerate(self.trials) if trial.trial_id == wanted), 0)
        if self.trials:
            self.trials_table.selectRow(row)
        self.trials_table.blockSignals(False)
        self._apply_filter(force_reload=True)

    def _apply_filter(self, *_args, force_reload=False):
        needle = self.search_edit.text().strip().casefold()
        status = self.status_combo.currentData()
        visible = []
        for row, trial in enumerate(self.trials):
            date = QDate(trial.started_at.date())
            haystack = f"{trial.trial_id} {trial.started_at:%d/%m/%Y %H:%M} {trial.end_reason} {trial.note} {STATUS_LABELS[trial_status(trial)]}"
            matches = (needle in haystack.casefold() and self.date_from.date() <= date <= self.date_to.date()
                       and (status == "all" or trial_status(trial) == status))
            self.trials_table.setRowHidden(row, not matches)
            if matches:
                visible.append(row)
        count = len(self.trials)
        self.count_label.setText("Aucun essai archivé" if count == 0 else "1 essai" if count == 1 else f"{count} essais")
        shown = len(visible)
        self.shown_label.setText("1 essai affiché" if shown == 1 else f"{shown} essais affichés")
        self.trials_table.setVisible(bool(visible))
        self.empty_label.setVisible(not visible)
        self.empty_label.setText("Aucun essai ne correspond aux filtres." if count else
                                "Aucun essai archivé.\nDémarrez puis arrêtez un essai pour retrouver ici ses mesures et son journal.")
        selected = self.trials_table.currentRow()
        if selected not in visible:
            self.trials_table.blockSignals(True)
            self.trials_table.clearSelection()
            if visible:
                self.trials_table.selectRow(visible[0])
            self.trials_table.blockSignals(False)
            selected = visible[0] if visible else -1
        trial = self.trials[selected] if selected in visible else None
        if force_reload or trial is not self.current_trial:
            self._show_trial(trial)

    def _style_status(self, item, status):
        icon, token = self.STATUS_STYLES[status]
        color = getattr(Colors, token)
        item.setForeground(QColor(color))
        item.setIcon(qta.icon(icon, color=color))

    def _on_trial_selected(self):
        selected = self.trials_table.selectionModel().selectedRows()
        if selected:
            self._show_trial(self.trials[selected[0].row()])

    def _show_trial(self, trial):
        self.current_trial = trial
        self.detail_content.setVisible(trial is not None)
        self.detail_placeholder.setVisible(trial is None)
        self.journal_table.setRowCount(0)
        self.journal_empty.setVisible(True)
        self.journal_title.setText("Journal de l'essai")
        self._samples = []
        if trial is None:
            self.journal_empty.setText("Sélectionnez un essai pour consulter son journal.")
            return
        self.detail_title.setText(f"Essai du {trial.started_at:%d/%m/%Y à %H:%M:%S}")
        self.detail_title.setToolTip(trial.trial_id)
        self.detail_meta.setText(f"{trial.point_count} points · {trial.end_reason}")
        self.detail_meta.setToolTip(f"{trial.port} · {trial.baudrate or '--'} bauds")
        status = trial_status(trial)
        self.status_label.setText(STATUS_LABELS[status])
        self.status_label.setStyleSheet(f"color: {getattr(Colors, self.STATUS_STYLES[status][1])}; padding: 5px;")
        self.kpi_values["duration"].setText(format_duration(trial.duration_s))
        self.kpi_values["setpoint"].setText(range_text(trial, "SPEED_SETPOINT", "km/h"))
        self.kpi_values["slope"].setText(range_text(trial, "SLOPE", "%"))
        self.kpi_values["setpoint"].setToolTip("Consigne publiée par la carte pendant l'essai ; -- si elle n'a pas été archivée.")
        self.kpi_values["slope"].setToolTip("Pente publiée par la carte pendant l'essai ; -- si elle n'a pas été archivée.")
        self.detail_settings.setText("\n".join(snapshot_summary_lines(trial.settings)))
        self.curve_message.clear()
        try:
            self._samples = load_measurements(trial)
        except (OSError, ValueError, csv.Error) as error:
            self.curve_message.setText(f"Mesures illisibles : {error}")
        if not self._samples and not self.curve_message.text():
            self.curve_message.setText("Aucune mesure exploitable dans cet essai.")
        # Sans message, la ligne ne prend pas de place (pas de barre de défilement).
        self.curve_message.setVisible(bool(self.curve_message.text()))
        self.graph.set_samples(review_samples(trial, self._samples), speed_unit(trial))
        energy = battery_energy(self._samples)
        partial = energy.covered_seconds + 1 < trial.duration_s
        energy_text = "--" if energy.wh is None else f"{number_text(energy.wh)} Wh" + (" *" if partial else "")
        self.kpi_values["energy"].setText(energy_text)
        self.kpi_values["energy"].setToolTip(
            f"Intégration de U batterie × I batterie sur {number_text(energy.covered_seconds)} s mesurées.\n"
            "* : couverture partielle ; les mesures absentes et les interruptions ne sont pas interpolées.")
        self.analysis_button.setEnabled(bool(self._samples))
        self.export_button.setEnabled(trial.measurements_path.is_file())
        self._fill_journal(trial)
        self.note_edit.blockSignals(True)
        self.note_edit.setPlainText(self._drafts.get(trial.trial_id, trial.note))
        self.note_edit.blockSignals(False)
        self._on_note_edited()
        self.file_label.setText("Fichier : mesures.csv")
        self.file_label.setToolTip(str(trial.measurements_path))

    def _fill_journal(self, trial):
        self.journal_title.setText(f"Journal du {trial.started_at:%d/%m à %H:%M:%S}")
        self.journal_table.setRowCount(len(trial.journal))
        self.journal_empty.setVisible(not trial.journal)
        self.journal_empty.setText("Aucun événement enregistré pour cet essai.")
        for row, entry in enumerate(trial.journal):
            level, icon, token = self.LEVEL_STYLES.get(entry.get("level"), self.LEVEL_STYLES["information"])
            message = str(entry.get("message", ""))
            count = int(entry.get("count", 1) or 1)
            if count > 1:
                message += f"  ×{count}"
            time = QTableWidgetItem(str(entry.get("time", "")))
            time.setToolTip(f"Temps d'essai : {format_duration(entry.get('trial_s', 0))}")
            kind = QTableWidgetItem(qta.icon(icon, color=getattr(Colors, token)), level)
            kind.setForeground(QColor(getattr(Colors, token)))
            for column, item in enumerate((time, kind, QTableWidgetItem(message))):
                item.setToolTip(item.toolTip() or item.text())
                self.journal_table.setItem(row, column, item)

    def _on_note_edited(self):
        trial = self.current_trial
        edited = trial is not None and self.note_edit.toPlainText() != trial.note
        self.save_note_button.setEnabled(edited)
        self.note_status.setText("Note modifiée, non enregistrée" if edited else "")
        if trial:
            if edited:
                self._drafts[trial.trial_id] = self.note_edit.toPlainText()
            else:
                self._drafts.pop(trial.trial_id, None)

    def _save_note(self):
        trial = self.current_trial
        if trial is None:
            return
        try:
            save_note(trial, self.note_edit.toPlainText())
        except OSError as error:
            self.note_status.setText(f"Échec de l'enregistrement : {error}")
            return
        self._drafts.pop(trial.trial_id, None)
        self.save_note_button.setEnabled(False)
        self._apply_filter()
        if self.current_trial is trial:
            self.note_status.setText("Note enregistrée")

    def _open_analysis(self):
        if self.current_trial and self._samples:
            self.analysis_requested.emit(self.current_trial)

    def export_selected_trial(self):
        trial = self.current_trial
        if trial is None:
            return
        directory = Path(self.export_directory) if self.export_directory else Path.home()
        if not directory.is_dir():
            directory = Path.home()
        target, _ = QFileDialog.getSaveFileName(self, "Exporter les mesures de l'essai",
                                              str(directory / f"{trial.trial_id}.csv"), "Fichiers CSV (*.csv)")
        if not target:
            return
        if Path(target).resolve() == trial.measurements_path.resolve():
            QMessageBox.warning(self, "Export impossible", "Choisissez un fichier en dehors des mesures originales de l'essai.")
            return
        try:
            export_trial_csv(trial, Path(target))
        except OSError as error:
            QMessageBox.warning(self, "Export impossible", str(error))
            return
        self.log_requested.emit(f"Essai réexporté en CSV : {target}", "information")

    def _trial_menu(self, point):
        item = self.trials_table.itemAt(point)
        if item is None:
            return
        self.trials_table.selectRow(item.row())
        menu = QMenu(self)
        menu.addAction("Ouvrir le dossier de l'essai", self._open_trial_folder)
        menu.addSeparator()
        menu.addAction("Supprimer l'essai…", self._delete_trial)
        menu.exec(self.trials_table.viewport().mapToGlobal(point))

    def _delete_trial(self):
        trial = self.current_trial
        if trial is None:
            return
        answer = QMessageBox.question(self, "Supprimer l'essai",
            f"Supprimer définitivement l'essai du {trial.started_at:%d/%m/%Y à %H:%M:%S} ?\n\n"
            "Ses mesures, son journal et sa note seront effacés.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            delete_trial(trial)
        except OSError as error:
            QMessageBox.warning(self, "Suppression impossible", str(error))
            return
        self._drafts.pop(trial.trial_id, None)
        self.log_requested.emit(f"Essai supprimé de l'Historique : {trial.trial_id}", "avertissement")
        self.refresh()

    def _open_archive_folder(self):
        try:
            self.archive_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.log_requested.emit(f"Dossier des archives inaccessible : {error}", "defaut")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.archive_dir)))

    def _open_trial_folder(self):
        if self.current_trial:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.current_trial.path)))

    def refresh_theme(self):
        self._apply_style()
        self.graph.refresh_theme()
        for label, icon in self._icons:
            label.setPixmap(qta.icon(icon, color=Colors.DARK_CYAN).pixmap(20, 20))
        for button in self.findChildren(QPushButton):
            icon = button.property("historyIcon")
            if icon:
                button.setIcon(qta.icon(icon, color=Colors.DARK_TEXT))
        for row, trial in enumerate(self.trials):
            self._style_status(self.trials_table.item(row, 5), trial_status(trial))
        if self.current_trial:
            self._fill_journal(self.current_trial)
            status = trial_status(self.current_trial)
            self.status_label.setStyleSheet(f"color: {getattr(Colors, self.STATUS_STYLES[status][1])}; padding: 5px;")

    def _style_calendars(self):
        """Calendrier des deux dates aux couleurs du thème.

        Les couleurs de fond viennent de la feuille de style (_apply_style) ; ce qui
        n'y passe pas est réglé ici : jours de la semaine et week-end (formats de
        texte, rouges par défaut) et flèches mois précédent / suivant (icônes Windows).
        """
        days = QTextCharFormat()
        days.setForeground(QColor(Colors.DARK_TEXT))
        header = QTextCharFormat()
        header.setForeground(QColor(Colors.DARK_SUBTITLE))
        header.setBackground(QColor(Colors.DARK_PANEL_SOFT))
        for field in (self.date_from, self.date_to):
            calendar = field.calendarWidget()
            calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
            calendar.setHeaderTextFormat(header)
            for day in (Qt.Saturday, Qt.Sunday):
                calendar.setWeekdayTextFormat(day, days)
            for name, icon in (("qt_calendar_prevmonth", "fa5s.chevron-left"),
                               ("qt_calendar_nextmonth", "fa5s.chevron-right")):
                button = calendar.findChild(QToolButton, name)
                if button is not None:
                    button.setIcon(qta.icon(icon, color=Colors.DARK_TEXT))

    def _apply_style(self):
        self._style_calendars()
        buttons = button_role_styles(primary=("HistoryPrimaryButton",), neutral=("HistoryButton",), padding="0 12px")
        arrow = DROP_DOWN_ARROW_DARK_PATH.as_posix()
        self.setStyleSheet(f"""
            #HistoryPage {{ background: transparent; font-size: {Typography.BODY_SIZE}px; }}
            #HistoryPage QLabel {{ background: transparent; color: {Colors.DARK_TEXT}; }}
            #HistoryPanel {{ background: {Colors.DARK_PANEL}; border: 1px solid {Colors.DARK_BORDER_SOFT}; border-radius: 7px; }}
            #HistoryPage #HistorySection {{ font-size: {Typography.TITLE_SIZE}px; font-weight: {Typography.TITLE_WEIGHT}; }}
            #HistoryPage #HistoryMuted {{ color: {Colors.DARK_SUBTITLE}; font-size: {Typography.BODY_SIZE}px; }}
            #HistoryPage #HistoryValue {{ font-size: {Typography.VALUE_SIZE}px; font-weight: {Typography.VALUE_WEIGHT}; }}
            #HistoryKpi {{ border-top: 1px solid {Colors.DARK_BORDER_SOFT}; border-bottom: 1px solid {Colors.DARK_BORDER_SOFT}; }}
            #HistoryStatus {{ font-size: {Typography.BODY_SIZE}px; font-weight: {Typography.INPUT_WEIGHT}; border: 1px solid {Colors.DARK_BORDER}; border-radius: 6px; }}
            #HistoryTable {{ background: transparent; color: {Colors.DARK_TEXT}; border: none; font-size: {Typography.BODY_SIZE}px; selection-background-color: {Colors.DARK_SIDEBAR_SELECTED}; selection-color: {Colors.DARK_TEXT}; }}
            #HistoryTable::item {{ padding: 4px 6px; border-bottom: 1px solid {Colors.DARK_BORDER_SOFT}; }}
            #HistoryTable::item:selected {{ background: {Colors.DARK_SIDEBAR_SELECTED}; color: {Colors.DARK_TEXT}; }}
            #HistoryTable QHeaderView::section {{ background: {Colors.DARK_PANEL_SOFT}; color: {Colors.DARK_TEXT}; border: none; padding: 7px 6px; font-size: {Typography.TABLE_HEADER_SIZE}px; font-weight: {Typography.TABLE_HEADER_WEIGHT}; }}
            #HistoryField {{ background: {Colors.DARK_INPUT}; color: {Colors.DARK_TEXT}; border: 1px solid {Colors.DARK_BORDER}; border-radius: 5px; padding: 3px 7px; font-size: {Typography.BODY_SIZE}px; selection-background-color: {Colors.DARK_SIDEBAR_SELECTED}; }}
            #HistoryField:focus {{ border: 1px solid {Colors.DARK_CYAN}; }}
            QComboBox#HistoryField::drop-down, QDateEdit#HistoryField::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; border: none; width: 20px; }}
            QComboBox#HistoryField::down-arrow, QDateEdit#HistoryField::down-arrow {{ image: url({arrow}); width: 9px; height: 6px; }}
            QComboBox#HistoryField QAbstractItemView {{ background: {Colors.DARK_INPUT}; color: {Colors.DARK_TEXT}; selection-background-color: {Colors.DARK_SIDEBAR_SELECTED}; }}
            #HistoryPage QCalendarWidget {{ background: {Colors.DARK_INPUT}; border: 1px solid {Colors.DARK_BORDER}; }}
            #HistoryPage QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {Colors.DARK_PANEL_SOFT}; border-bottom: 1px solid {Colors.DARK_BORDER_SOFT}; }}
            #HistoryPage QCalendarWidget QToolButton {{ background: transparent; color: {Colors.DARK_TEXT}; border: none; border-radius: 5px; padding: 4px 8px; font-size: {Typography.BODY_SIZE}px; font-weight: 700; }}
            #HistoryPage QCalendarWidget QToolButton:focus {{ background: transparent; }}
            #HistoryPage QCalendarWidget QToolButton:hover {{ background: {Colors.DARK_SIDEBAR_SELECTED}; }}
            #HistoryPage QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
            #HistoryPage QCalendarWidget QMenu {{ background: {Colors.DARK_INPUT}; color: {Colors.DARK_TEXT}; border: 1px solid {Colors.DARK_BORDER}; }}
            #HistoryPage QCalendarWidget QMenu::item:selected {{ background: {Colors.DARK_SIDEBAR_SELECTED}; }}
            #HistoryPage QCalendarWidget QSpinBox {{ background: {Colors.DARK_INPUT}; color: {Colors.DARK_TEXT}; border: 1px solid {Colors.DARK_BORDER}; border-radius: 4px; selection-background-color: {Colors.DARK_SIDEBAR_SELECTED}; }}
            #HistoryPage QCalendarWidget QAbstractItemView {{ background: {Colors.DARK_INPUT}; color: {Colors.DARK_TEXT}; selection-background-color: {Colors.DARK_CYAN}; selection-color: {Colors.DARK_INPUT}; outline: none; font-size: {Typography.BODY_SIZE}px; }}
            #HistoryPage QCalendarWidget QAbstractItemView:disabled {{ color: {Colors.DARK_SUBTITLE}; }}
            {buttons}
        """)
