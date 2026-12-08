"""Connexion USB, lecture des trames et réglages de la Mega."""

from time import monotonic

from .mega_settings import MegaSettingsMixin
from typing import Callable

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QMessageBox,
)

from communication.mega_config import parse_reply
from communication.protocol import (
    COMMAND_PING,
    COMMAND_STOP,
    COMMAND_VERSION,
    is_data_line,
    parse_data_line,
)
from configuration.settings import Settings, save_settings
from interface.dialogs.connection_dialog import CommunicationDialog, SerialSettings
from interface.theme import (
    Colors,
)


class ConnectionService(MegaSettingsMixin):
    """Connexion, lecture des trames et réglages de la Mega (méthodes de MainWindow)."""

    def on_connect_clicked(self) -> None:
        """Bouton Connecter : ouvre la configuration COM, ou déconnecte."""
        if self.connection_in_progress:
            return

        if self.is_connected:
            self.handle_connection_lost(
                "Déconnexion demandée par l'opérateur",
                expected=True,
            )
            return

        # Port et débit de Paramètres ; le port qui répond y est enregistré (_remember_link_settings).
        last = self.serial_settings
        current_settings = SerialSettings(
            port=self.settings.link.default_port or (last.port if last else ""),
            baudrate=self.settings.link.baudrate,
        )
        dialog = CommunicationDialog(
            self,
            current_settings,
            serial_manager=self.serial_manager,
        )
        if dialog.exec() == QDialog.Accepted:
            self.serial_settings = dialog.selected_settings()
            self._begin_connection()

    def _begin_connection(self) -> None:
        """Ouvre le port dans le worker puis attend le redémarrage avant le PING."""
        if self.serial_settings is None:
            return

        self.add_log_message(
            "Connexion demandée sur "
            f"{self.serial_settings.port} à {self.serial_settings.baudrate} bauds"
        )

        self._serial_generation += 1
        self._pending_serial_commands.clear()
        self.connection_in_progress = True
        self._serial_port_open = False
        self._ping_pending = False
        self._last_ping_time = 0.0
        self._connect_attempt_id += 1
        attempt_id = self._connect_attempt_id

        self.header.set_connection_status("Connexion...", connected=False)
        self._apply_run_state()
        self.serial_open_requested.emit(
            attempt_id,
            self.serial_settings.port,
            self.serial_settings.baudrate,
        )

    @staticmethod
    def _looks_like_port_busy(error_message: str) -> bool:
        """Détecte un port déjà ouvert par une autre application."""
        normalized = error_message.lower()
        return any(
            keyword in normalized
            for keyword in (
                "permissionerror",
                "accès refusé",
                "acces refuse",
                "access is denied",
                "in use",
                "busy",
            )
        )

    def _start_ping_phase(self, attempt_id: int) -> None:
        """Envoie le premier PING et lance l'attente du PONG."""
        if attempt_id != self._connect_attempt_id:
            return

        if not self._serial_port_open:
            self._fail_connection(
                "Connexion impossible",
                "Le port s'est fermé pendant le démarrage de la carte.",
                "Connexion échouée : le port ne répond pas",
            )
            return

        self.serial_clear_requested.emit()
        now = monotonic()
        self._ping_pending = False
        self._ping_deadline = now + self.serial_manager.PING_TIMEOUT_SECONDS
        self._send_connection_ping()
        self.connect_poll_timer.start()

    def _poll_for_pong(self) -> None:
        """Attend PONG en relançant PING ; échec après PING_TIMEOUT_SECONDS."""
        if not self._serial_port_open:
            self.connect_poll_timer.stop()
            self._fail_connection(
                "Connexion impossible",
                "Le port s'est fermé pendant la vérification PING/PONG.",
                "Connexion échouée : le port ne répond pas",
            )
            return

        now = monotonic()
        if now >= self._ping_deadline:
            self.connect_poll_timer.stop()
            self._fail_connection(
                "Carte non détectée",
                "Le port est ouvert, mais la carte ne répond pas à PING.",
                "Connexion échouée : le port ne répond pas",
            )
            return

        if (
            not self._ping_pending
            and now - self._last_ping_time
            >= self.serial_manager.PING_RETRY_INTERVAL_SECONDS
        ):
            self._send_connection_ping()

    def _send_connection_ping(self) -> None:
        """Envoie un PING sans empiler les tentatives si l'écriture est encore en cours."""
        self._ping_pending = True

        def completed(success: bool) -> None:
            self._ping_pending = False
            if success:
                self._last_ping_time = monotonic()

        if not self.send_command(COMMAND_PING, on_complete=completed):
            self._ping_pending = False

    def _on_serial_connection_opened(
        self, attempt_id: int, ok: bool, error_message: str
    ) -> None:
        """Applique le résultat d'ouverture émis par le worker série."""
        if attempt_id != self._connect_attempt_id:
            if ok:
                self.serial_close_requested.emit()
            return
        if not ok:
            journal_message = (
                "Connexion échouée : port déjà utilisé par une autre application"
                if self._looks_like_port_busy(error_message)
                else "Connexion échouée : le port ne répond pas"
            )
            self._fail_connection(
                "Connexion impossible", error_message, journal_message
            )
            return

        self._serial_port_open = True
        startup_delay_ms = int(self.serial_manager.ARDUINO_STARTUP_DELAY_SECONDS * 1000)
        QTimer.singleShot(
            startup_delay_ms,
            lambda: self._start_ping_phase(attempt_id),
        )

    def _on_serial_connection_lost(self, reason: str) -> None:
        """Réagit à une perte détectée par le worker (lecture ou port retiré)."""
        self._serial_port_open = False
        if self.connection_in_progress:
            self.connect_poll_timer.stop()
            self._fail_connection(
                "Connexion impossible",
                reason,
                "Connexion échouée : le port ne répond pas",
            )
        elif self.is_connected:
            self.handle_connection_lost(reason)

    def _on_serial_port_closed(self) -> None:
        self._serial_port_open = False
        if self._serial_shutdown_pending:
            self._serial_thread.quit()

    def _fail_connection(
        self,
        title: str,
        error_message: str,
        journal_message: str,
    ) -> None:
        """Ferme le port, journalise l'échec et affiche l'erreur."""
        self._connect_attempt_id += 1
        self._serial_generation += 1
        self._pending_serial_commands.clear()
        self.connection_in_progress = False
        self.is_connected = False
        self._ping_pending = False
        self._serial_port_open = False
        self.serial_close_requested.emit()
        self.connect_poll_timer.stop()
        self.header.set_connection_status("Non connecté", connected=False)
        self.add_log_message(journal_message, "defaut")
        self.set_message_status(
            "link",
            "Liaison carte : non connectée",
            Colors.STATE_UNAVAILABLE,
            active=False,
        )
        self._apply_run_state()
        QMessageBox.critical(self, title, error_message)

    def _finish_connection_success(self) -> None:
        """PONG reçu : lance la lecture des trames et la surveillance."""
        self.connection_in_progress = False
        self.is_connected = True
        self._ping_pending = False
        self._serial_port_open = True
        self.last_data_time = monotonic()
        self._link_state = "established"

        self.header.set_connection_status("Connecté", connected=True)
        self._reset_protocol_diagnostics()
        self.communication_watchdog_timer.start()
        self.keepalive_timer.start()

        round_trip_text = (
            f"{self._ping_round_trip_ms:.0f}"
            if self._ping_round_trip_ms is not None
            else "?"
        )
        self.add_log_message(
            f"Carte connectée, réponse reçue en {round_trip_text} ms",
            "succes",
        )
        self.set_message_status(
            "link",
            "Liaison carte : établie, "
            f"{self.serial_settings.port} à {self.serial_settings.baudrate} bauds",
            Colors.STATE_NORMAL,
        )
        self._apply_run_state()
        self._remember_link_settings()
        # Version du firmware, puis réglages de la Mega (Paramètres, contrôle avant l'essai).
        self.send_command(COMMAND_VERSION)
        self._request_mega_config(fill_fields=False)

    def _remember_link_settings(self) -> None:
        """Connexion réussie : port et débit deviennent ceux de Paramètres (enregistrés)."""
        if self.serial_settings is None:
            return
        port = str(self.serial_settings.port or "").strip()
        baudrate = int(self.serial_settings.baudrate)
        link = self.settings.link
        if not port or (link.default_port == port and int(link.baudrate) == baudrate):
            return
        before = f"{link.default_port or 'aucun'} à {link.baudrate} bauds"
        updated = Settings.from_dict(self.settings.to_dict())
        updated.link.default_port = port
        updated.link.baudrate = baudrate
        if not save_settings(updated, self.settings_path):
            self.add_log_message(
                "Port par défaut non enregistré : écriture de settings.json impossible",
                "avertissement",
            )
            return
        self.settings = updated
        self.settings_page.set_saved_link(port, baudrate)
        text = f"Port par défaut : {before} → {port} à {baudrate} bauds (connexion réussie)"
        self.settings_page.add_history_entry(text)
        self.add_log_message(text, "information")

    def handle_connection_lost(
        self,
        message: str = "Liaison perdue : le port n'est plus disponible",
        *,
        expected: bool = False,
    ) -> None:
        """Coupe la liaison, arrête l'essai et vide l'affichage (données CSV gardées)."""
        if (
            not self.is_connected
            and not self.connection_in_progress
            and not self._serial_port_open
        ):
            return

        # Lue avant la remise à zéro de l'affichage, pour l'archive de l'essai.
        interrupted_duration = self._elapsed_seconds()
        trial_was_active = self.is_running or self.is_paused
        stop_could_be_written = self._serial_port_open
        self._serial_generation += 1
        self._pending_serial_commands.clear()
        # STOP avant de fermer le port : le firmware ne surveille pas le silence du PC.
        if trial_was_active and stop_could_be_written:
            self.send_command(
                COMMAND_STOP,
                on_complete=self._log_disconnect_stop_write,
            )
        self.connection_in_progress = False
        self.is_connected = False
        self._serial_port_open = False
        self._trial_action_pending = None
        self._mega_sender.cancel()
        self._mega_save_after_stop = False
        self._mega_values = None
        self._config_requested_at = None
        self._link_test_started_at = None
        self._reset_protocol_diagnostics()
        self.serial_close_requested.emit()
        self.connect_poll_timer.stop()
        self.communication_watchdog_timer.stop()
        self.keepalive_timer.stop()
        self.duration_timer.stop()

        self.is_running = False
        self.is_paused = False
        self.last_data_time = None
        self._frame_times.clear()
        self.settings_page.set_measured_rate(None)
        self.trial_anchor_time = None
        self.emergency_state = None
        self.fan_in_state = None
        self.fan_out_state = None
        self.measurement_range_faults.clear()
        self.status_blink_visible = True
        self._applied_slope_percent = None
        self._reset_message_tracking_state()
        # Liaison coupée : affichage remis à zéro, données gardées pour l'export CSV.
        self._reset_measurement_display()

        self._refresh_status_indicators()
        self.header.set_connection_status("Non connecté", connected=False)
        self.add_log_message(message, "information" if expected else "defaut")
        if trial_was_active and not stop_could_be_written:
            self.add_log_message(
                "Essai actif lors de la perte de liaison : STOP n'a pas été envoyé. "
                "L'arrêt physique du banc n'est pas confirmé.",
                "defaut",
            )
        self._archive_trial(
            "Déconnexion pendant l'essai" if expected else "Liaison perdue",
            interrupted_duration,
        )

        if expected:
            self.set_message_status(
                "link",
                "Liaison carte : non connectée",
                Colors.STATE_UNAVAILABLE,
                active=False,
            )
        else:
            self.set_message_status(
                "link",
                "Liaison carte : perdue",
                Colors.STATE_CRITICAL,
            )

        self._apply_run_state()

    def _log_disconnect_stop_write(self, success: bool) -> None:
        """Distingue l'écriture série de STOP de la confirmation d'un arrêt physique."""
        if success:
            self.add_log_message(
                "Commande STOP écrite sur le port série avant la déconnexion ; "
                "l'arrêt physique du banc reste non confirmé.",
                "avertissement",
            )
        else:
            self.add_log_message(
                "Écriture de STOP impossible avant la déconnexion : "
                "arrêt physique du banc non confirmé.",
                "defaut",
            )

    def send_command(
        self,
        command: str,
        description: str | None = None,
        on_complete: Callable[[bool], None] | None = None,
    ) -> bool:
        """Place une commande dans le worker série sans attendre son écriture."""
        if not self._serial_port_open:
            if self.is_connected:
                self.handle_connection_lost("Liaison série indisponible")
            elif self.connection_in_progress:
                self._fail_connection(
                    "Connexion impossible",
                    "Le port série n'est pas ouvert.",
                    "Connexion échouée : le port ne répond pas",
                )
            else:
                self.add_log_message(
                    "Commande impossible : carte non connectée", "defaut"
                )
            if on_complete is not None:
                on_complete(False)
            return False

        if not (self.is_connected or self.connection_in_progress):
            self.add_log_message("Commande impossible : carte non connectée", "defaut")
            if on_complete is not None:
                on_complete(False)
            return False

        self._serial_command_id += 1
        self._last_command_queued_at = monotonic()
        command_id = self._serial_command_id
        self._pending_serial_commands[command_id] = (
            command,
            description,
            on_complete,
            self._serial_generation,
        )
        self.serial_send_requested.emit(command_id, command)
        return True

    def _on_serial_command_completed(
        self, command_id: int, command: str, success: bool
    ) -> None:
        """Applique le résultat d'écriture reçu du worker sur le fil Qt principal."""
        pending = self._pending_serial_commands.pop(command_id, None)
        if pending is None:
            return
        expected_command, description, on_complete, generation = pending
        if generation != self._serial_generation:
            return
        if expected_command != command:
            success = False

        if success and description:
            self.add_log_message(f"Commande envoyée : {description}", "information")
        if on_complete is not None:
            on_complete(success)
        if success:
            return

        self._serial_port_open = False
        if self.connection_in_progress:
            self._fail_connection(
                "Connexion impossible",
                "Écriture impossible sur le port série pendant la connexion.",
                "Connexion échouée : le port ne répond pas",
            )
        elif self.is_connected:
            self.handle_connection_lost("Écriture série impossible : liaison perdue")

    def _on_serial_lines_received(self, lines: list[str]) -> None:
        """Traite sur le fil graphique les lignes remontées par le worker série."""
        try:
            self._process_serial_lines(lines)
        finally:
            self.serial_lines_processed.emit()

    def _process_serial_lines(self, lines: list[str]) -> None:
        """Traite les réponses et trames sans accéder directement au port série."""
        if self.connection_in_progress:
            for index, line in enumerate(lines):
                if line.strip().upper() == "PONG":
                    self.connect_poll_timer.stop()
                    self._ping_round_trip_ms = (
                        (monotonic() - self._last_ping_time) * 1000.0
                        if self._last_ping_time
                        else None
                    )
                    self._finish_connection_success()
                    self._process_connected_serial_lines(lines[index + 1 :])
                    return
            return

        if not self.is_connected:
            return
        self._process_connected_serial_lines(lines)

    def _process_connected_serial_lines(self, lines: list[str]) -> None:
        """Traite les lignes reçues après la poignée de main PING/PONG."""
        for line in lines:
            if not self.is_connected:
                break
            if not line:
                continue
            if self._handle_mega_reply(line):
                continue
            if is_data_line(line):
                measurements, unknown_keys = parse_data_line(line)
                if unknown_keys:
                    self._report_unknown_keys(unknown_keys)
                if measurements:
                    self.handle_received_data(measurements)
                continue
            self._handle_other_line(line)

    def _handle_other_line(self, line: str) -> None:
        """Ni trame DATA ni réponse attendue : accusé OK, refus ERR, ou ligne inconnue."""
        reply = parse_reply(line)
        if reply is not None:
            kind, detail, _value = reply
            if kind == "err":
                self.add_log_message(
                    f"La Mega a refusé une commande : ERR:{detail}", "avertissement"
                )
            return
        if line.strip().upper().startswith("OK"):
            return  # accusé de réception d'une commande
        if line.strip().upper() == "WARN:PC_SILENCE":
            self.add_log_message(
                "Mega : plus de commande du PC depuis 2 s, essai arrêté par son chien "
                "de garde (moteur coupé, frein ramené à zéro)",
                "defaut",
            )
            return
        self._note_unrecognized_line(line)
