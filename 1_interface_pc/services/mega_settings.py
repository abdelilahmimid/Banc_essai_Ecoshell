"""Réglages de la Mega : envoi, lecture (GET_CFG), version, ventilateurs et test de la liaison."""

from time import monotonic
from communication.mega_config import (
    COMMAND_GET_CFG,
    LIVE_KEYS,
    MEGA_PARAMETERS_BY_KEY,
    describe_error,
    differences,
    mega_readiness,
    parse_cfg_line,
    parse_fan_mode,
    parse_reply,
)
from communication.protocol import COMMAND_PING


class MegaSettingsMixin:
    def _mega_readiness(self):
        """Synchronisation de la Mega par rapport aux réglages enregistrés."""
        return mega_readiness(self.settings, self._mega_values)

    def _send_mega_line(self, command: str) -> None:
        """Écrit une commande de réglage sur la liaison (sans ligne au Journal)."""
        accepted = self.send_command(
            command,
            on_complete=lambda success: self._mega_sender.on_write_complete(
                command, success
            ),
        )
        if not accepted:
            self._mega_sender.on_write_complete(command, False)

    def _request_mega_config(self, fill_fields: bool) -> None:
        """GET_CFG : compare (ou recopie si fill_fields) les réglages de la Mega."""
        if not self.is_connected:
            return
        self._config_fill_fields = fill_fields
        self._config_requested_at = None
        self.send_command(
            COMMAND_GET_CFG,
            on_complete=lambda success: setattr(
                self,
                "_config_requested_at",
                monotonic() if success else None,
            ),
        )

    def on_mega_send_requested(self, values: dict) -> None:
        """« Enregistrer et envoyer » : réglages envoyés un par un, écho vérifié, puis SAVE_CFG."""
        if not self.is_connected:
            self.settings_page.set_sync_message(
                "Mega non connectée : réglages enregistrés dans le PC, "
                "à envoyer quand la carte sera connectée",
                "warning",
            )
            return
        if self._mega_sender.busy:
            return
        if self.is_running or self.is_paused:
            self._send_live_mega_changes(values)
            return

        self.settings_page.set_sync_message(
            f"Envoi de {len(values)} réglages à la Mega...", "busy"
        )
        self.add_log_message(
            f"Envoi de {len(values)} réglages à la Mega", "information"
        )
        self._mega_sender.start(values)

    def _send_live_mega_changes(self, values: dict) -> None:
        """Pendant un essai : seuls les réglages de LIVE_KEYS qui ont changé partent."""
        known = self._mega_values or {}
        changed = {
            key: value
            for key, value in values.items()
            if key in LIVE_KEYS
            and (key not in known or differences({key: value}, known))
        }
        if not changed:
            self.settings_page.set_sync_message(
                "Essai en cours : aucun réglage modifiable pendant l'essai n'a changé "
                "(régulation, ventilation, limites)",
                "idle",
            )
            return
        parts = []
        for key, value in changed.items():
            parameter = MEGA_PARAMETERS_BY_KEY[key]
            new = f"{value:.{parameter.decimals}f}".replace(".", ",")
            if key in known:
                old = f"{known[key]:.{parameter.decimals}f}".replace(".", ",")
                parts.append(
                    f"{parameter.label} : {old} → {new} {parameter.unit}".rstrip()
                )
            else:
                parts.append(f"{parameter.label} : {new} {parameter.unit}".rstrip())
        self.add_log_message(
            "Réglage changé pendant l'essai : " + " ; ".join(parts), "avertissement"
        )
        self._mega_save_after_stop = True
        self.settings_page.set_sync_message(
            f"Envoi de {len(changed)} réglage(s) à la Mega pendant l'essai...", "busy"
        )
        self._mega_sender.start(changed, save=False)

    def _save_live_mega_changes(self) -> None:
        """Fin d'essai (Arrêter, Réinitialiser) : SAVE_CFG des réglages changés pendant l'essai."""
        if not self._mega_save_after_stop or not self.is_connected:
            return
        if self.is_running or self.is_paused or self._mega_sender.busy:
            return  # repris à la fin de l'envoi en cours
        self._mega_save_after_stop = False
        self._mega_sender.start({}, save=True)

    def _on_mega_send_done(self, success: bool, message: str) -> None:
        """Fin de l'envoi : résultat au Journal, à l'historique, puis relecture."""
        self.add_log_message(message, "succes" if success else "defaut")
        self.settings_page.set_sync_message(message, "ok" if success else "warning")
        self.settings_page.add_history_entry(
            ("Envoyé à la Mega : " if success else "Envoi à la Mega refusé : ")
            + message
        )
        if self.is_connected:
            self._request_mega_config(fill_fields=False)
            # Essai arrêté pendant un envoi : l'enregistrement en attente part maintenant.
            self._save_live_mega_changes()

    def on_mega_read_requested(self) -> None:
        """« Lire la Mega » : les valeurs de la Mega remplissent les champs."""
        self._request_mega_config(fill_fields=True)

    def on_fan_command_requested(self, command: str) -> None:
        """Ventilateurs automatique / marche / arrêt : commande immédiate."""
        descriptions = {
            "SET_FAN:AUTO": "ventilateurs en automatique",
            "SET_FAN:ON": "ventilateurs en marche (manuel)",
            "SET_FAN:OFF": "ventilateurs à l'arrêt (manuel)",
            "SET_FAN:1:ON": "ventilateur 1 en marche (manuel)",
            "SET_FAN:1:OFF": "ventilateur 1 à l'arrêt (manuel)",
            "SET_FAN:2:ON": "ventilateur 2 en marche (manuel)",
            "SET_FAN:2:OFF": "ventilateur 2 à l'arrêt (manuel)",
        }
        self.send_command(command, descriptions.get(command, command))

    def on_link_test_requested(self) -> None:
        """« Tester la liaison » : PING, et délai jusqu'au PONG."""
        if not self.is_connected:
            return
        self._link_test_started_at = None
        self.help_page.set_diagnostic_result("Test en cours : PING envoyé...", None)
        self.send_command(
            COMMAND_PING,
            on_complete=lambda success: setattr(
                self,
                "_link_test_started_at",
                monotonic() if success else None,
            ),
        )

    def on_help_diagnostic_requested(self) -> None:
        """« Lancer le diagnostic » (Aide) : le même test que dans Paramètres."""
        if not self.is_connected:
            self._show_link_test_result(
                "Carte non connectée : utilisez « Connecter » dans la barre de commandes.",
                False,
            )
            return
        self.settings_page.set_link_test_result("Test en cours : PING envoyé...", None)
        self.on_link_test_requested()

    def _show_link_test_result(self, text: str, ok: bool | None) -> None:
        """Résultat du test de la liaison, dans Paramètres et dans l'Aide."""
        self.settings_page.set_link_test_result(text, ok)
        self.help_page.set_diagnostic_result(text, ok)

    def _handle_mega_reply(self, line: str) -> bool:
        """Réponses aux demandes de la page Paramètres ; True si la ligne est traitée."""
        text = line.strip()
        upper = text.upper()

        if upper.startswith("DATA"):
            fan_mode = parse_fan_mode(text)
            if fan_mode is not None:
                self.settings_page.set_fan_mode(fan_mode)
            return False

        if self._mega_sender.handle_line(text):
            return True

        if upper.startswith("VERSION:"):
            self._on_firmware_version(text.split(":", 1)[1].strip())
            return True

        if upper == "PONG":
            if self._keepalive_pongs_expected > 0:
                self._keepalive_pongs_expected -= 1
                return True
            if self._link_test_started_at is not None:
                delay_ms = (monotonic() - self._link_test_started_at) * 1000.0
                self._link_test_started_at = None
                self._show_link_test_result(
                    f"Liaison correcte : PONG en {delay_ms:.0f} ms", True
                )
            return True

        values = parse_cfg_line(text)
        if values is not None:
            self._on_mega_config(values)
            return True

        reply = parse_reply(text)
        if (
            reply is not None
            and reply[0] == "err"
            and reply[1] == "UNKNOWN"
            and self._config_requested_at is not None
        ):
            # Firmware sans réglages (1.0) : GET_CFG inconnu.
            self._config_requested_at = None
            self.settings_page.set_sync_message(describe_error(reply[1]), "warning")
            return True
        return False

    def _on_mega_config(self, values: dict[str, float]) -> None:
        """CFG;... reçu : synchronisation, et champs remplis après « Lire la Mega »."""
        self._config_requested_at = None
        self._mega_values = values
        if self._config_fill_fields:
            self._config_fill_fields = False
            applied = self.settings_page.load_mega_values(values)
            self.add_log_message(
                f"{len(applied)} réglages lus dans la Mega (à enregistrer pour les garder)",
                "information",
            )
        else:
            self.settings_page.set_mega_values(values)

    def _check_mega_replies(self, now: float) -> None:
        """Délais des réponses de la Mega (envoi, lecture, test de la liaison)."""
        self._mega_sender.check_timeout()
        if (
            self._config_requested_at is not None
            and now - self._config_requested_at > self.MEGA_CONFIG_TIMEOUT_SECONDS
        ):
            self._config_requested_at = None
            self._config_fill_fields = False
            self.settings_page.set_sync_message(
                "Mega : pas de réponse à GET_CFG, réglages non lus", "warning"
            )
        if (
            self._link_test_started_at is not None
            and now - self._link_test_started_at > self.LINK_TEST_TIMEOUT_SECONDS
        ):
            self._link_test_started_at = None
            self._show_link_test_result(
                "Pas de PONG en 2 s : la carte ne répond pas", False
            )
