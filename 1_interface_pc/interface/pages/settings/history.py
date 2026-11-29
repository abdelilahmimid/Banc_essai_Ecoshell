"""Paramètres : historique des réglages et aperçu du nom des fichiers CSV."""

from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import QLabel
from configuration.settings import append_history, history_path
from interface.pages.settings.sections import HISTORY_ROWS_SHOWN


class SettingsHistoryMixin:
    def _update_filename_preview(self, *_args) -> None:
        """Nom que prendra le prochain fichier CSV."""
        pattern = (
            self._editors["recording.filename_pattern"].text().strip()
            or "essai_%Y-%m-%d_%H-%M-%S"
        )
        try:
            name = datetime.now().strftime(pattern)
        except ValueError:
            self.filename_preview.setText("Nom invalide")
            return
        for character in '<>:"/\\|?*':
            name = name.replace(character, "-")
        self.filename_preview.setText(f"{name}.csv")

    def _history_file(self) -> Path:
        """Fichier d'historique, à côté de settings.json."""
        return history_path(self.settings_path)

    def add_history_entry(self, text: str, write: bool = True) -> None:
        """Ajoute une ligne datée à l'historique des réglages (et au fichier si write).

        Le panneau ne montre que les actions faites depuis l'ouverture de
        l'interface ; le fichier garde tout l'historique (traçabilité).
        """
        entry = {"time": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "text": text}
        if write:
            append_history(self._history_file(), entry)
        self._show_history([*self._history_entries, entry])

    def refresh_history(self) -> None:
        """Panneau vide à l'ouverture : il se remplit au fil des actions de la session."""
        self._show_history(list(self._history_entries))

    def _show_history(self, entries: list[dict]) -> None:
        """Affiche les HISTORY_ROWS_SHOWN dernières entrées, la plus récente en haut."""
        self._history_entries = entries
        for label in self._history_rows:
            self.history_container.removeWidget(label)
            label.hide()
            label.setParent(None)
            label.deleteLater()
        self._history_rows = []
        for entry in reversed(entries[-HISTORY_ROWS_SHOWN:]):
            label = QLabel(f"{entry.get('time', '')}  ·  {entry.get('text', '')}")
            label.setObjectName("HistoryRow")
            label.setWordWrap(True)
            self.history_container.addWidget(label)
            self._history_rows.append(label)
