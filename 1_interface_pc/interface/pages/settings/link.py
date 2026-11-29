"""Paramètres : ports COM, lecture de la Mega, test de la liaison, synchronisation et version du firmware."""

from PySide6.QtCore import Qt
from communication.mega_config import (
    LIVE_KEYS,
    MEGA_PARAMETERS_BY_KEY,
    apply_values,
    differences,
    values_from_settings,
)
from interface import theme as theme_module
from interface.i18n.language import current_language
from interface.theme import Colors


class SettingsLinkMixin:
    def _on_read_mega(self) -> None:
        """Demande à la fenêtre de lire les réglages de la Mega (GET_CFG)."""
        if not self._connected:
            self.set_sync_message(
                "Mega non connectée : connectez la carte pour lire ses réglages",
                "warning",
            )
            return
        self.set_sync_message("Lecture des réglages de la Mega...", "busy")
        self.mega_read_requested.emit()

    def _on_link_test(self) -> None:
        """Bouton « Tester la liaison » : PING (par la fenêtre)."""
        if not self._connected:
            self.set_link_test_result(
                "Carte non connectée : utilisez « Connecter » dans la barre de commandes.",
                False,
            )
            return
        self.set_link_test_result("Test en cours : PING envoyé...", None)
        self.link_test_requested.emit()

    def refresh_ports(self) -> None:
        """Relit les ports COM présents et garde le port saisi."""
        editor = self._editors["link.default_port"]
        if editor.view().isVisible():
            return  # liste ouverte : on ne la vide pas sous la souris
        ports = self._serial_manager.list_ports()
        devices = [device for device, _description in ports]
        if devices == self._detected_ports and editor.count() == len(devices):
            self._update_port_state()
            return
        self._detected_ports = devices
        current = editor.currentText().strip()
        editor.blockSignals(True)
        editor.clear()
        for device, description in ports:
            editor.addItem(device, device)
            editor.setItemData(editor.count() - 1, description, Qt.ToolTipRole)
        editor.setEditText(current)
        editor.blockSignals(False)
        self._update_action_states()
        self._update_port_state()

    def _update_port_state(self, *_args) -> None:
        """À droite du port : connecté, détecté ou non détecté (orange)."""
        label = getattr(self, "port_state_label", None)
        if label is None:
            return
        port = self._editors["link.default_port"].currentText().strip()
        if self._connected and self._board_port:
            same = port == self._board_port
            text = "✓ connecté" if same else f"connecté sur {self._board_port}"
            state = "ok" if same else "different"
            tip = f"Carte du banc connectée sur {self._board_port}."
        elif not port and self._detected_ports:
            text, state = "à choisir", "idle"
            tip = (
                "Aucun port enregistré : choisissez-en un dans la liste, ou utilisez\n"
                "« Connecter » : le port qui répond sera enregistré."
            )
        elif not port:
            text, state = "aucun détecté", "different"
            tip = "Aucun port COM sur le PC : branchez la carte du banc (câble USB)."
        elif port in self._detected_ports:
            text, state = "détecté", "idle"
            tip = f"{port} est présent sur le PC."
        else:
            text, state = "non détecté", "different"
            tip = f"{port} n'est pas présent sur le PC : branchez la carte du banc."
        label.setText(text)
        label.setToolTip(tip)
        label.setProperty("state", state)
        label.style().unpolish(label)
        label.style().polish(label)

    def set_saved_link(self, port: str, baudrate: int) -> None:
        """Port et débit enregistrés par la fenêtre (connexion réussie), sans toucher au reste."""
        self.settings.link.default_port = port
        self.settings.link.baudrate = int(baudrate)
        for path, value in (
            ("link.default_port", port),
            ("link.baudrate", int(baudrate)),
        ):
            editor = self._editors[path]
            editor.blockSignals(True)
            if editor.isEditable():
                editor.setEditText(str(value))
            else:
                index = editor.findData(value)
                if index >= 0:
                    editor.setCurrentIndex(index)
            editor.blockSignals(False)
        # Les autres modifications non enregistrées restent signalées.
        self._refresh_dirty()
        self._update_port_state()

    def showEvent(self, event) -> None:
        """Page affichée : colonnes à jour, ports relus tout de suite, puis toutes les 2 s."""
        super().showEvent(event)
        self._update_responsive_layout()
        self.refresh_ports()
        self._port_timer.start()

    def hideEvent(self, event) -> None:
        """Page cachée : plus de lecture des ports."""
        self._port_timer.stop()
        super().hideEvent(event)

    def set_board_state(
        self, connected: bool, running: bool, port: str | None = None
    ) -> None:
        """Connexion et essai en cours : pendant un essai, seuls la régulation, la
        ventilation et les limites restent modifiables (constantes physiques grisées)."""
        just_connected = connected and not self._connected
        self._connected = connected
        self._running = running
        self._board_port = port
        if not connected:
            self._mega_values = None
            self.set_firmware_version(None)
        self._refresh_board_label()
        self._update_port_state()
        for key, editor in self._mega_editors.items():
            editor.setEnabled(
                (not running or key in LIVE_KEYS) and not self._is_locked(key)
            )
        self.read_mega_button.setEnabled(connected and not running)
        # Pendant un essai, les champs de la carte du banc sont grisés : leurs outils aussi.
        self.mega_restore_button.setEnabled(not running)
        self.mega_import_button.setEnabled(not running)
        self.link_test_button.setEnabled(True)
        self._update_fan_controls()
        self._update_sync_label()
        # Mode manuel choisi carte non connectée : appliqué dès la connexion
        # (la Mega démarre en automatique).
        if just_connected and self.fan_manual_button.isChecked():
            self._send_fan_commands()

    def set_firmware_version(self, version: str | None) -> None:
        """Version du firmware de la Mega (réponse à VERSION), ou « non lu »."""
        label = getattr(self, "firmware_label", None)
        if label is None:
            return
        label.setText(f"Firmware {version}" if version else "Firmware : non lu")
        label.setToolTip(
            "Version lue dans la Mega à la connexion (commande VERSION)"
            if version
            else "Version lue à la connexion de la carte"
        )

    def set_link_test_result(self, text: str, ok: bool | None) -> None:
        """Résultat du test de la liaison (vert réussi, orange échec, gris en cours)."""
        color = (
            (Colors.STATE_NORMAL if ok else Colors.STATE_WARNING)
            if ok is not None
            else Colors.DARK_SUBTITLE
        )
        self.link_test_label.setText(text)
        self.link_test_label.setStyleSheet(f"color: {color}; font-style: normal;")

    def set_mega_values(self, values: dict[str, float] | None) -> None:
        """Réglages lus dans la Mega (GET_CFG) : met à jour l'indicateur de synchronisation."""
        self._mega_values = values
        self._update_sync_label()

    def load_mega_values(self, values: dict[str, float]) -> list[str]:
        """« Lire la Mega » : les valeurs de la Mega remplissent les champs (à enregistrer)."""
        current = self.settings
        edited = self.collect()
        applied = apply_values(edited, values)
        self.load_from(edited)
        self.settings = current
        self._mega_values = values
        self._update_sync_label()
        # « Modifié » si un champ (Mega OU PC) diffère des réglages enregistrés : lire la
        # Mega ne doit pas faire oublier une modification du PC pas encore enregistrée.
        self._refresh_dirty()
        return applied

    def set_sync_message(self, text: str, state: str) -> None:
        """Texte de synchronisation PC / Mega : state = ok, warning, busy ou idle."""
        names = {
            "ok": "SettingsSyncOk",
            "warning": "SettingsSyncWarning",
            "busy": "SettingsSyncBusy",
            "idle": "SettingsSyncIdle",
        }
        self.sync_label.setText(text)
        self.sync_label.setObjectName(names.get(state, "SettingsSyncIdle"))
        self.sync_label.style().unpolish(self.sync_label)
        self.sync_label.style().polish(self.sync_label)

    def _update_sync_label(self) -> None:
        """Compare les réglages enregistrés du PC à ceux lus dans la Mega."""
        self._update_theme_note()
        self._update_ranges_note()
        self._update_action_states()
        if not self._connected:
            self._update_field_states()
            self.set_sync_message("Mega : non connectée", "idle")
            return
        if self._mega_values is None:
            self._update_field_states()
            self.set_sync_message("Mega : réglages non lus", "idle")
            return
        self._update_field_states()
        different = differences(values_from_settings(self.settings), self._mega_values)
        if different:
            self.set_sync_message(
                f"Mega : {len(different)} réglage(s) différent(s) du PC, "
                "« Enregistrer et envoyer » pour la mettre à jour",
                "warning",
            )
        else:
            self.set_sync_message("Mega : synchronisée avec le PC", "ok")

    def _update_field_states(self, *_args) -> None:
        """À droite de chaque réglage Mega : « ✓ synchronisé » ou la valeur actuelle de la Mega."""
        mega = self._mega_values if self._connected else None
        for key, label in self._mega_state_labels.items():
            parameter = MEGA_PARAMETERS_BY_KEY[key]
            if mega is None or key not in mega:
                label.setText(self._mega_idle_texts.get(key, ""))
                label.setToolTip(
                    "Mega non connectée"
                    if not self._connected
                    else "Réglages de la Mega non lus (« Lire la Mega »)"
                )
                label.setProperty("state", "idle")
            else:
                shown = self._mega_editors[key].value()
                mega_value = mega[key]
                unit = f" {parameter.unit}" if parameter.unit else ""
                mega_text = self._format_number(mega_value, parameter.decimals)
                if differences({key: shown}, {key: mega_value}):
                    label.setText(f"Mega : {mega_text}")
                    label.setToolTip(
                        f"Valeur actuellement dans la Mega : {mega_text}{unit}\n"
                        f"Valeur du PC : {self._format_number(shown, parameter.decimals)}{unit}\n"
                        "« Enregistrer et envoyer » met la Mega à jour."
                    )
                    label.setProperty("state", "different")
                else:
                    label.setText("✓ synchronisé")
                    label.setToolTip(f"La Mega a la même valeur : {mega_text}{unit}")
                    label.setProperty("state", "ok")
            label.style().unpolish(label)
            label.style().polish(label)

    def _update_theme_note(self, *_args) -> None:
        """Foncé / Clair suit le thème affiché (le choix s'applique tout de suite)."""
        choice = self._editors["display.theme"]
        if choice.currentData() != theme_module.current_theme():
            choice.setCurrentData(theme_module.current_theme())

    def refresh_theme(self) -> None:
        """Thème changé en direct (par cette page ou ailleurs) : Foncé / Clair à jour."""
        self._update_theme_note()

    def refresh_language(self) -> None:
        """Langue changée en direct : choix Français / English et largeurs des libellés à jour."""
        choice = self._editors["display.language"]
        if choice.currentData() != current_language():
            choice.setCurrentData(current_language())
        # Page cachée : pas encore à sa vraie largeur, recalcul à l'affichage (showEvent).
        if self.isVisible():
            self._update_responsive_layout()
