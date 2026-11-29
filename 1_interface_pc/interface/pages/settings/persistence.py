"""Paramètres : chargement, lecture des champs, zones (Mega / PC), enregistrement, import et export."""

import json
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFileDialog, QSpinBox
from communication.mega_config import values_from_settings
from configuration.settings import Settings, save_settings
from interface.pages.settings.editors import SegmentedChoice
from interface.pages.settings.sections import (
    IMMEDIATE_PATHS,
    ZONE_MEGA,
    ZONE_PC,
    zone_of,
)
from interface.theme import THEME_LABELS


class SettingsPersistenceMixin:
    def load_from(self, settings: Settings) -> None:
        """Recopie les réglages dans les champs sans lever le drapeau « modifié »."""
        self.settings = settings
        for path in self._editors:
            self._set_editor_value(path, settings)
        self._update_filename_preview()
        self._update_sync_label()
        self._refresh_dirty()

    def _set_editor_value(self, path: str, settings: Settings) -> None:
        """Met dans le champ « section.champ » la valeur lue dans settings."""
        editor = self._editors[path]
        section, name = path.split(".")
        value = getattr(getattr(settings, section), name)
        if isinstance(editor, SegmentedChoice):
            editor.setCurrentData(value)
        elif isinstance(editor, QComboBox) and editor.isEditable():
            editor.setEditText(str(value))
        elif isinstance(editor, QComboBox):
            index = editor.findData(value)
            editor.setCurrentIndex(index if index >= 0 else 0)
        elif isinstance(editor, (QSpinBox, QDoubleSpinBox)):
            editor.setValue(value)
        else:
            editor.setText(str(value))
            editor.setCursorPosition(0)

    def set_session_graph_window(self, seconds: float) -> None:
        """Reporte le choix actif sans appliquer les autres champs encore en cours d'édition."""
        editor = self._editors["recording.graph_window_seconds"]
        with QSignalBlocker(editor):
            editor.setValue(seconds)
        self._session_graph_window = float(seconds)
        self._refresh_dirty()

    def _zone_paths(self, zone: str) -> list[str]:
        """Champs d'une zone, dans l'ordre de la page."""
        return [path for path in self._editors if zone_of(path) == zone]

    def _load_zone(
        self, settings: Settings, zone: str, paths: list[str] | None = None
    ) -> None:
        """Recopie dans les champs d'une zone seulement (thème et langue exceptés)."""
        for path in paths if paths is not None else self._zone_paths(zone):
            if path not in IMMEDIATE_PATHS:
                self._set_editor_value(path, settings)
        self._update_filename_preview()
        self._update_sync_label()
        self._refresh_dirty()

    def _zone_settings(self, zone: str) -> Settings:
        """Réglages enregistrés, avec les champs de la zone tels qu'ils sont affichés."""
        edited = self.collect()
        merged = Settings.from_dict(self.settings.to_dict())
        for path in self._zone_paths(zone):
            section, name = path.split(".")
            setattr(
                getattr(merged, section), name, getattr(getattr(edited, section), name)
            )
        return merged

    def collect(self) -> Settings:
        """Construit un objet Settings à partir de l'état des champs."""
        collected = Settings.from_dict(self.settings.to_dict())
        for path, editor in self._editors.items():
            section, name = path.split(".")
            target = getattr(collected, section)
            if isinstance(editor, SegmentedChoice):
                value = editor.currentData()
            elif isinstance(editor, QComboBox) and editor.isEditable():
                value = editor.currentText().strip()
            elif isinstance(editor, QComboBox):
                value = editor.currentData()
            elif isinstance(editor, (QSpinBox, QDoubleSpinBox)):
                value = editor.value()
            else:
                value = editor.text().strip()

            setattr(target, name, value)

        return collected

    def _mark_dirty(self, *_args) -> None:
        """Un champ a changé (branché sur chaque champ) : état de sa zone recalculé."""
        self._refresh_dirty()

    def _refresh_dirty(self) -> None:
        """Compare chaque champ aux réglages enregistrés, zone par zone."""
        if not self._ready:
            return
        edited = self.collect()
        changed = [
            path for path in self._editors if self._differs(self.settings, edited, path)
        ]
        self._dirty_zones = {
            ZONE_MEGA: any(zone_of(path) == ZONE_MEGA for path in changed),
            ZONE_PC: any(zone_of(path) == ZONE_PC for path in changed),
        }
        for zone, dirty in self._dirty_zones.items():
            if dirty:
                self._show_status(
                    "Modifications non enregistrées", "SettingsStatusDirty", zone
                )
            else:
                self._show_status("Réglages enregistrés", "SettingsStatusSaved", zone)
        self._update_action_states()

    @staticmethod
    def _differs(before: Settings, after: Settings, path: str) -> bool:
        """Vrai si le champ « section.champ » n'a pas la même valeur des deux côtés."""
        section, name = path.split(".")
        old = getattr(getattr(before, section), name)
        new = getattr(getattr(after, section), name)
        if isinstance(old, float) or isinstance(new, float):
            try:
                return abs(float(old) - float(new)) >= 1e-9
            except (TypeError, ValueError):
                return old != new
        return old != new

    def _show_status(self, text: str, object_name: str, zone: str = ZONE_PC) -> None:
        """Texte et couleur (via le nom d'objet) de l'état d'enregistrement d'une zone."""
        label = self.mega_status_label if zone == ZONE_MEGA else self.status_label
        label.setText(text)
        label.setObjectName(object_name)
        label.style().unpolish(label)
        label.style().polish(label)

    def _on_restore_defaults(self, zone: str = ZONE_PC) -> None:
        """Valeurs par défaut dans les champs d'une zone, sans enregistrer.

        Carte du banc : les champs verrouillés (constantes, régulation) gardent leur valeur.
        """
        if zone != ZONE_MEGA:
            self._load_zone(Settings(), zone)
            return
        locked = self._locked_paths()
        self._load_zone(
            Settings(),
            zone,
            [path for path in self._zone_paths(zone) if path not in locked],
        )

    def _on_discard(self, zone: str = ZONE_PC) -> None:
        """Annule les modifications d'une zone (retour aux réglages enregistrés)."""
        self._load_zone(self.settings, zone)
        if zone == ZONE_PC:
            self.graph_window_restore_requested.emit(
                self.settings.recording.graph_window_seconds
            )

    def _on_apply(self) -> None:
        """Applique les réglages de l'interface à la session, sans les écrire sur disque."""
        self._applied_pc = self._zone_settings(ZONE_PC)
        self._session_graph_window = self._applied_pc.recording.graph_window_seconds
        self.settings_applied.emit(self._applied_pc)

    def _with_session_graph_window(self, settings: Settings) -> Settings:
        """Conserve la fenêtre active lors d'une sauvegarde partielle d'autres réglages."""
        if self._session_graph_window is None:
            return settings
        session = Settings.from_dict(settings.to_dict())
        session.recording.graph_window_seconds = self._session_graph_window
        return session

    def _session_settings(self, saved: Settings) -> Settings:
        """Réglages en service : les enregistrés, plus ceux de l'interface appliqués
        sans être enregistrés (enregistrer la carte du banc ne les annule pas)."""
        if self._applied_pc is None:
            return self._with_session_graph_window(saved)
        session = Settings.from_dict(saved.to_dict())
        for path in self._zone_paths(ZONE_PC):
            section, name = path.split(".")
            setattr(
                getattr(session, section),
                name,
                getattr(getattr(self._applied_pc, section), name),
            )
        return self._with_session_graph_window(session)

    def _save_zone(self, zone: str) -> bool:
        """Écrit les champs d'une zone dans settings.json ; l'autre zone reste en attente."""
        settings = self._zone_settings(zone)
        # « Réglages enregistrés » ne s'affiche que si le fichier est écrit.
        if not save_settings(settings, self.settings_path):
            self._show_status("Échec de l'enregistrement", "SettingsStatusDirty", zone)
            return False

        changes = self._describe_changes(self.settings, settings)
        if changes:
            self.add_history_entry("Enregistré : " + " ; ".join(changes))
        self.settings = settings
        if zone == ZONE_PC:
            self._applied_pc = None
            self._session_graph_window = None
        self.settings_saved.emit(self._session_settings(settings))
        self._refresh_dirty()
        self._update_sync_label()
        return True

    def _on_save(self) -> None:
        """« Enregistrer » (interface) : réglages du PC écrits dans settings.json."""
        self._save_zone(ZONE_PC)

    def _on_mega_save(self) -> None:
        """« Enregistrer et envoyer » (carte du banc) : enregistrés, puis envoyés à la Mega."""
        if self._save_zone(ZONE_MEGA):
            self.mega_send_requested.emit(values_from_settings(self.settings))

    def _describe_changes(self, before: Settings, after: Settings) -> list[str]:
        """« Masse véhicule + pilote : 110 → 115 kg » pour chaque champ modifié."""
        return [text for _path, text in self._changed_fields(before, after)]

    def _changed_fields(
        self, before: Settings, after: Settings
    ) -> list[tuple[str, str]]:
        """(chemin, description) de chaque champ dont la valeur diffère."""
        changes = []
        for path, (label, unit) in self._labels.items():
            section, name = path.split(".")
            old = getattr(getattr(before, section), name)
            new = getattr(getattr(after, section), name)
            if old == new:
                continue
            if isinstance(old, float) or isinstance(new, float):
                if abs(float(old) - float(new)) < 1e-9:
                    continue
                old_text = f"{float(old):g}".replace(".", ",")
                new_text = f"{float(new):g}".replace(".", ",")
            else:
                old_text = (
                    THEME_LABELS.get(old, str(old))
                    if path == "display.theme"
                    else str(old)
                )
                new_text = (
                    THEME_LABELS.get(new, str(new))
                    if path == "display.theme"
                    else str(new)
                )
            suffix = f" {unit}" if unit else ""
            changes.append(
                (
                    path,
                    f"{label} : {old_text or '(vide)'} → {new_text or '(vide)'}{suffix}",
                )
            )
        return changes

    ZONE_FILES = {
        ZONE_MEGA: ("réglages de la carte du banc", "reglages_carte_banc"),
        ZONE_PC: ("réglages de l'interface", "reglages_interface"),
    }

    def _on_import(self, zone: str = ZONE_PC) -> None:
        """Charge un fichier de réglages exporté dans une zone (sans l'enregistrer)."""
        what, _stem = self.ZONE_FILES[zone]
        path, _filter = QFileDialog.getOpenFileName(
            self, f"Importer les {what}", "", "Réglages (*.json)"
        )
        if path:
            self.import_from(Path(path), zone)

    def import_from(self, path: Path, zone: str = ZONE_PC) -> bool:
        """Recopie dans les champs de la zone les réglages présents dans le fichier."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            data = None
        if not isinstance(data, dict):
            self._show_status(
                "Fichier de réglages illisible", "SettingsStatusDirty", zone
            )
            return False

        # Seuls les champs écrits dans le fichier changent : un fichier de l'autre
        # zone, ou un ancien fichier incomplet, ne remet rien à la valeur par défaut.
        def present(path_name: str) -> bool:
            section, name = path_name.split(".")
            return isinstance(data.get(section), dict) and name in data[section]

        paths = [
            path_name
            for path_name in self._zone_paths(zone)
            if path_name not in IMMEDIATE_PATHS and present(path_name)
        ]
        if not paths:
            self._show_status(
                "Aucun réglage de cette zone dans le fichier",
                "SettingsStatusDirty",
                zone,
            )
            return False
        self._load_zone(Settings.from_dict(data), zone, paths)
        self.add_history_entry(
            f"Importé depuis {Path(path).name} (à enregistrer)", write=False
        )
        return True

    def _on_export(self, zone: str = ZONE_PC) -> None:
        """Écrit les réglages affichés d'une zone dans un fichier choisi par l'opérateur."""
        what, stem = self.ZONE_FILES[zone]
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        path, _filter = QFileDialog.getSaveFileName(
            self, f"Exporter les {what}", f"{stem}_{stamp}.json", "Réglages (*.json)"
        )
        if path:
            self.export_to(Path(path), zone)

    def export_to(self, path: Path, zone: str = ZONE_PC) -> bool:
        """Exporte les réglages affichés d'une zone (même forme que settings.json)."""
        data = self.collect().to_dict()
        subset: dict[str, dict] = {}
        for path_name in self._zone_paths(zone):
            section, name = path_name.split(".")
            subset.setdefault(section, {})[name] = data[section][name]
        try:
            Path(path).write_text(
                json.dumps(subset, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        except OSError:
            self._show_status("Échec de l'export", "SettingsStatusDirty", zone)
            return False
        self.add_history_entry(f"Exporté vers {Path(path).name}")
        return True
