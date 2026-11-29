"""Paramètres : langue, thème, plages d'affichage et commandes des ventilateurs."""

import time
import qtawesome as qta
from communication.mega_config import (
    FAN_COMMAND_AUTO,
    LIVE_KEYS,
    MEGA_PARAMETERS_BY_KEY,
    fans_command,
)
from communication.protocol import MEASUREMENT_LABELS, MEASUREMENT_LIMITS
from configuration.settings import Settings, save_settings
from interface.i18n.language import LANGUAGE_LABELS
from interface.theme import THEME_LABELS, Colors


class SettingsControlsMixin:
    def _on_language_chosen(self, language: str) -> None:
        """Français / English : enregistré seul, puis appliqué tout de suite partout."""
        saved = Settings.from_dict(self.settings.to_dict())
        before = saved.display.language
        if before != language:
            saved.display.language = language
            if not save_settings(saved, self.settings_path):
                self._show_status(
                    "Échec de l'enregistrement de la langue", "SettingsStatusDirty"
                )
            else:
                self.settings = saved
                self.add_history_entry(
                    f"Enregistré : Langue : {LANGUAGE_LABELS.get(before, before)} → "
                    f"{LANGUAGE_LABELS.get(language, language)}"
                )
        self._refresh_dirty()
        self.language_change_requested.emit(language)

    def _on_theme_chosen(self, theme: str) -> None:
        """Foncé / Clair : enregistré seul (les autres modifications restent en attente),
        puis appliqué tout de suite à toutes les fenêtres, même pendant un essai."""
        saved = Settings.from_dict(self.settings.to_dict())
        before = saved.display.theme
        if before != theme:
            saved.display.theme = theme
            if not save_settings(saved, self.settings_path):
                self._show_status(
                    "Échec de l'enregistrement du thème", "SettingsStatusDirty"
                )
            else:
                self.settings = saved
                self.add_history_entry(
                    f"Enregistré : Thème : {THEME_LABELS.get(before, before)} → "
                    f"{THEME_LABELS.get(theme, theme)}"
                )
        self._refresh_dirty()
        self.theme_change_requested.emit(theme)

    def _on_ranges_apply(self) -> None:
        """« Appliquer les plages » : enregistre les seules plages ; cartes et graphes suivent."""
        edited = self.collect()
        saved = Settings.from_dict(self.settings.to_dict())
        texts = []
        for path, text in self._changed_fields(self.settings, edited):
            if not path.startswith("ranges."):
                continue
            name = path.split(".")[1]
            setattr(saved.ranges, name, getattr(edited.ranges, name))
            texts.append(text)
        if texts:
            if not save_settings(saved, self.settings_path):
                self._show_status("Échec de l'enregistrement", "SettingsStatusDirty")
                return
            self.add_history_entry("Enregistré : " + " ; ".join(texts))
        self.settings = saved
        # Les autres champs modifiés restent à enregistrer.
        self._refresh_dirty()
        self.settings_saved.emit(self._with_session_graph_window(saved))
        self._update_ranges_note()

    def refresh_ranges_note(self) -> None:
        """Plages en service changées (fenêtre principale) : bouton et note à jour."""
        self._update_ranges_note()

    def _update_ranges_note(self, *_args) -> None:
        """« Appliquer les plages » visible si les plages affichées ne sont pas celles en service."""
        inverted = [
            MEASUREMENT_LABELS[key]
            for key, (minimum, maximum) in self._range_editors.items()
            if minimum.value() >= maximum.value()
        ]
        pending = any(
            abs(editors[index].value() - MEASUREMENT_LIMITS[key][index]) > 1e-9
            for key, editors in self._range_editors.items()
            for index in (0, 1)
        )
        self.ranges_apply_button.setVisible(pending and not inverted)
        self.ranges_apply_button.setEnabled(pending and not inverted)
        self.ranges_note.setVisible(pending or bool(inverted))
        self.ranges_note.setObjectName("SectionWarning" if inverted else "SectionNote")
        self.ranges_note.style().unpolish(self.ranges_note)
        self.ranges_note.style().polish(self.ranges_note)
        if inverted:
            self.ranges_note.setText(
                "Min. ≥ max. : " + ", ".join(inverted) + " (plage par défaut gardée)."
            )
        elif pending:
            self.ranges_note.setText(
                "Plages modifiées : « Appliquer les plages » les enregistre "
                "et les applique aux cartes et aux graphes."
            )

    FAN_ECHO_DELAY_S = 1.0

    def _fans_on(self) -> bool:
        """Choix de l'opérateur pour les deux ventilateurs (mode manuel)."""
        return self.fan_on_button.isChecked()

    def _emit_fan_command(self, command: str) -> None:
        self._fan_command_time = time.monotonic()
        self.fan_command_requested.emit(command)

    def _send_fan_commands(self) -> None:
        """Mode choisi envoyé à la Mega : automatique, ou Marche / Arrêt des deux ventilateurs."""
        if self.fan_manual_button.isChecked():
            self._emit_fan_command(fans_command(self._fans_on()))
        else:
            self._emit_fan_command(FAN_COMMAND_AUTO)

    def _on_fan_mode_clicked(self, _button_id: int) -> None:
        """Automatique ou manuel : envoyé tout de suite, ou à la connexion de la carte."""
        self._update_fan_controls()
        if self._connected:
            self._send_fan_commands()

    def _on_fan_switch_clicked(self, button_id: int) -> None:
        """Marche (0) ou Arrêt (1) des deux ventilateurs, en mode manuel."""
        if self.fan_manual_button.isChecked() and self._connected:
            self._emit_fan_command(fans_command(button_id == 0))
        self._update_fan_controls()

    def set_fan_mode(self, mode: str | None) -> None:
        """Mode publié par la Mega (fan_mode=AUTO / MANUAL dans DATA), sans renvoyer de commande."""
        if mode not in ("AUTO", "MANUAL") or not self._connected:
            return  # carte non connectée : le choix attend la connexion
        if time.monotonic() - self._fan_command_time < self.FAN_ECHO_DELAY_S:
            return  # commande pas encore appliquée par la Mega
        button = self.fan_manual_button if mode == "MANUAL" else self.fan_auto_button
        if not button.isChecked():
            self.fan_mode_group.blockSignals(True)
            button.setChecked(True)
            self.fan_mode_group.blockSignals(False)
            if mode == "AUTO":
                # Fin d'essai (STOP) : la Mega repasse en automatique, ventilateurs à l'arrêt.
                self._fan_switch_group.blockSignals(True)
                self.fan_off_button.setChecked(True)
                self._fan_switch_group.blockSignals(False)
            self._update_fan_controls()

    def _update_fan_controls(self, *_args) -> None:
        """Commandes des ventilateurs actives seulement carte connectée, et leur résumé."""
        if getattr(self, "fan_state_label", None) is None:
            return  # page encore en construction
        manual = self.fan_manual_button.isChecked()
        for label, box in self.fan_rows:
            label.setVisible(manual)
            box.setVisible(manual)

        # Sans hystérésis (firmware 1.4.1) : marche au-dessus de la consigne, arrêt dessous.
        setpoint = self._format_number(self._editors["mega.t_ventilation_c"].value(), 0)
        automatic = f"marche au-dessus de {setpoint} °C, arrêt en dessous"
        if not self._connected and manual:
            text = (
                "Carte non connectée : le mode manuel sera envoyé à la connexion "
                f"(sécurité : marche au-dessus de {setpoint} °C)."
            )
        elif not self._connected:
            text = f"Carte non connectée. En automatique : {automatic}."
        elif manual:
            state = "en marche" if self._fans_on() else "à l'arrêt"
            text = (
                f"Mode manuel : ventilateurs 1 et 2 {state} "
                f"(sécurité : marche au-dessus de {setpoint} °C)."
            )
        else:
            text = f"Mode automatique : {automatic}."
        self.fan_state_label.setText(text)

    def _is_locked(self, key: str) -> bool:
        """Réglage Mega verrouillé : régulation (mode expert) ou constantes de calcul."""
        if key in self._expert_keys:
            return not self.expert_button.isChecked()
        if key in self._bench_keys:
            return not self.bench_lock_button.isChecked()
        return False

    def _locked_paths(self) -> set[str]:
        """Champs verrouillés : « Valeurs par défaut » ne les touche pas."""
        return {
            MEGA_PARAMETERS_BY_KEY[key].path
            for key in (*self._expert_keys, *self._bench_keys)
            if self._is_locked(key)
        }

    def _apply_lock(self, button, keys: tuple[str, ...], unlocked: bool) -> None:
        """Texte et icône du bouton, puis champs actifs seulement déverrouillés (et, pendant
        un essai, seulement ceux de LIVE_KEYS)."""
        button.setText("Verrouiller" if unlocked else "Déverrouiller")
        button.setIcon(
            qta.icon(
                "fa5s.lock-open" if unlocked else "fa5s.lock", color=Colors.DARK_TEXT
            )
        )
        for key in keys:
            self._mega_editors[key].setEnabled(
                unlocked and (not self._running or key in LIVE_KEYS)
            )

    def _on_expert_toggled(self, unlocked: bool) -> None:
        """Mode expert : déverrouille Kp, Ki et les rampes (banc à l'arrêt)."""
        self._apply_lock(self.expert_button, self._expert_keys, unlocked)

    def _on_bench_lock_toggled(self, unlocked: bool) -> None:
        """Constantes de calcul (prototype, banc, frein) : déverrouillées banc à l'arrêt."""
        self._apply_lock(self.bench_lock_button, self._bench_keys, unlocked)
