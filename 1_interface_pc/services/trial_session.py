"""Déroulement d'un essai : Démarrer, Pause, Arrêter, consignes et archivage."""

from datetime import datetime
from time import monotonic, perf_counter

from PySide6.QtCore import QTime, QTimer
from PySide6.QtWidgets import (
    QMessageBox,
)

from communication.mega_config import (
    settings_snapshot,
    values_from_settings,
)
from communication.protocol import (
    COMMAND_PAUSE,
    COMMAND_RESET,
    COMMAND_START,
    COMMAND_STOP,
    CSV_KEY_TO_COLUMN,
    MAX_SLOPE_PERCENT,
    MAX_SPEED_KMH,
    SLOPE_STEP_PERCENT,
    SPEED_STEP_KMH,
    clamp_step,
    complete_derived_measurements,
    format_decimal_fr,
    format_set_slope_command,
    format_set_speed_command,
    numeric_measurements,
    to_float,
)
from interface.theme import (
    Colors,
)
from storage.trial_archive import ARCHIVE_STATE_COLUMNS, save_trial


class TrialSession:
    """Démarrer, Pause, Arrêter, Réinitialiser et archivage des essais (méthodes de MainWindow)."""

    def _command_limits(self) -> tuple[float, float]:
        """Maxi des consignes : plages des cartes (V_MAX, P_MAX), bornées par le protocole.

        Décimales gardées : une pente maxi de 0,8 % ne devient plus 0 %.
        """
        mega = self.settings.mega
        return (
            clamp_step(float(mega.v_max), 0.0, MAX_SPEED_KMH, SPEED_STEP_KMH),
            clamp_step(float(mega.p_max), 0.0, MAX_SLOPE_PERCENT, SLOPE_STEP_PERCENT),
        )

    @staticmethod
    def _setpoint_text(value: float) -> str:
        """« 20 », « 0,5 » : consigne lisible au Journal (virgule décimale)."""
        return format_decimal_fr(value, 0 if float(value).is_integer() else 1)

    @staticmethod
    def _format_duration_minutes_seconds(total_seconds: float) -> str:
        """Écrit une durée sous la forme « 3 min 05 s »."""
        total_seconds = int(round(max(0.0, total_seconds)))
        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes} min {seconds:02d} s"

    def on_start_clicked(self) -> None:
        """Bouton Démarrer : lance un nouvel essai ou reprend après une pause."""
        if not self.is_connected:
            QMessageBox.warning(
                self,
                "Carte non connectée",
                "Veuillez connecter la carte avant de démarrer.",
            )
            return

        resuming = self.is_running and self.is_paused
        if self.is_running and not resuming:
            return
        # Archive refusée par le disque : la sauvegarder avant qu'un nouvel essai ne remplace le tampon.
        if not resuming and not self._archive_trial(
            "Nouvel essai demandé", self._elapsed_seconds()
        ):
            return
        if not resuming and not self._confirm_mega_ready():
            return
        self.add_log_message(
            "Essai repris" if resuming else "Démarrage de l'essai demandé",
            "information",
        )

        self._trial_action_pending = "start"
        if not self.send_command(
            COMMAND_START,
            on_complete=lambda success: self._complete_start_command(success, resuming),
        ):
            return
        self._apply_run_state()

    def _complete_start_command(self, success: bool, resuming: bool) -> None:
        """Ne marque l'essai démarré qu'après l'écriture réussie dans le worker."""
        self._trial_action_pending = None
        if not success:
            self._apply_run_state()
            return

        if not resuming:
            self.trial_elapsed_base = 0.0
            self.trial_anchor_time = perf_counter()
            self.header.set_duration(0)
            self.measurement_range_faults.clear()
            self.supervision_page.reset_measure_cards()
            self.supervision_page.clear_plots()
            self._marked_slope = None
            self.tracer_page.reset_trial_view()
            self.recorded_data.clear()
            self._trial_started_at = datetime.now()
            self._trial_journal = []
            self._trial_settings = settings_snapshot(self.settings, self._mega_values)
            self._reset_brake_gap_tracking()
            self.add_log_message("Acquisition démarrée", "succes")
        else:
            self.trial_anchor_time = perf_counter()

        self.is_running = True
        self.is_paused = False
        # La Mega doit publier status=RUNNING peu après (vérifié par la surveillance).
        self._start_confirm_deadline = monotonic() + self.START_CONFIRM_TIMEOUT_SECONDS
        self.duration_timer.start()
        self._apply_run_state()

    def _confirm_mega_ready(self) -> bool:
        """Avant un nouvel essai : réglages de la Mega lus et identiques à ceux du PC."""
        readiness = self._mega_readiness()
        if readiness.synced:
            return True

        choice = self._ask_mega_readiness(readiness)
        if choice == "start":
            self.add_log_message(
                "Essai démarré sans Mega synchronisée : " + " ".join(readiness.problems()),
                "avertissement",
            )
            return True
        if choice == "send":
            self.on_mega_send_requested(values_from_settings(self.settings))
        return False

    def _ask_mega_readiness(self, readiness) -> str:
        """Fenêtre d'avertissement ; rend « send », « start » ou « cancel »."""
        from interface.dialogs.preflight_dialog import MegaReadinessDialog

        dialog = MegaReadinessDialog(readiness, self)
        dialog.exec()
        return dialog.choice

    def on_pause_clicked(self) -> None:
        """Bouton Suspendre : met l'essai en pause et fige les graphes."""
        if not self.is_running or self.is_paused or self._trial_action_pending:
            return

        self._trial_action_pending = "pause"
        if not self.send_command(
            COMMAND_PAUSE,
            on_complete=self._complete_pause_command,
        ):
            return
        self._apply_run_state()

    def _complete_pause_command(self, success: bool) -> None:
        """Met l'interface en pause après l'écriture réussie de PAUSE."""
        self._trial_action_pending = None
        if not success:
            self._apply_run_state()
            return
        self.trial_elapsed_base = self._elapsed_seconds()
        self.trial_anchor_time = None
        self.is_paused = True
        self.duration_timer.stop()
        QTimer.singleShot(0, self.supervision_page.freeze_latest_graph_window)
        self.add_log_message("Essai suspendu", "information")
        self._apply_run_state()

    def on_stop_clicked(self) -> None:
        """Bouton Arrêter : termine l'essai et journalise sa durée."""
        if (not self.is_running and not self.is_paused) or self._trial_action_pending:
            return

        self._trial_action_pending = "stop"
        if not self.send_command(
            COMMAND_STOP,
            on_complete=self._complete_stop_command,
        ):
            return
        self._apply_run_state()

    def _complete_stop_command(self, success: bool) -> None:
        """Termine l'essai local après l'écriture réussie de STOP."""
        self._trial_action_pending = None
        if not success:
            self._apply_run_state()
            return
        self._end_trial_locally("Arrêt opérateur", "Essai arrêté")

    def _stop_trial_from_board(self, status: str) -> None:
        """La Mega publie STOPPED ou IDLE alors que l'essai tourne : elle s'est arrêtée seule."""
        cause = self.board_faults_summary()
        if cause:
            # Cause publiée dans faults= (survitesse, couplemètre perdu...) : l'opérateur la lit.
            self.add_log_message(
                f"La Mega a arrêté l'essai : {cause} (état publié : {status}). "
                "Lire la cause, corriger, puis Réinitialiser",
                "defaut",
            )
        else:
            self.add_log_message(
                f"La Mega a arrêté l'essai d'elle-même (état publié : {status}) : chien de "
                "garde du PC, redémarrage de la carte ou commande reçue d'ailleurs",
                "defaut",
            )
        self._end_trial_locally("Arrêt par la carte", "Essai arrêté par la carte")

    def _end_trial_locally(self, end_reason: str, journal_text: str) -> None:
        """Fin d'essai côté interface : durée figée, graphes figés, archivage."""
        self._start_confirm_deadline = None
        self.trial_elapsed_base = self._elapsed_seconds()
        self.trial_anchor_time = None
        self.is_running = False
        self.is_paused = False
        self.duration_timer.stop()
        self.header.set_duration(int(self.trial_elapsed_base))
        QTimer.singleShot(0, self.supervision_page.freeze_latest_graph_window)
        self.add_log_message(journal_text, "information")
        self.add_log_message(
            "Essai terminé, durée "
            f"{self._format_duration_minutes_seconds(self.trial_elapsed_base)}, "
            f"{len(self.recorded_data)} points enregistrés",
            "information",
        )
        self._archive_trial(end_reason, self.trial_elapsed_base)
        self._apply_run_state()
        self._save_live_mega_changes()          # réglages changés pendant l'essai → EEPROM

    def on_reset_clicked(self) -> None:
        """Bouton Réinitialiser : envoie RESET si connecté et remet l'interface à zéro."""
        if self._trial_action_pending:
            return
        # RESET remet les consignes de la carte à zéro ; sans liaison, la pente est inconnue.
        self._applied_slope_percent = None
        if self.is_connected:
            self._trial_action_pending = "reset"
            if self.send_command(
                COMMAND_RESET,
                on_complete=self._complete_reset_command,
            ):
                self._reset_local_trial_state()
                self._save_live_mega_changes()          # réglages changés pendant l'essai → EEPROM
                return
        self._reset_local_trial_state()
        self._save_live_mega_changes()          # réglages changés pendant l'essai → EEPROM

    def _complete_reset_command(self, success: bool) -> None:
        self._applied_slope_percent = 0 if success else None
        self._trial_action_pending = None
        self._apply_run_state()

    def _reset_measurement_display(self) -> None:
        """Remet à zéro cartes, graphes, durée et page Analyse (données gardées)."""
        self.trial_elapsed_base = 0.0
        self.header.set_duration(0)
        self.supervision_page.reset_measure_cards()
        self.supervision_page.clear_plots()
        self._marked_slope = None
        self.tracer_page.reset_trial_view()

    def _reset_local_trial_state(self) -> None:
        """Efface l'essai côté interface : affichage, consignes et données."""
        # Un essai non terminé est archivé avant que ses données soient effacées.
        elapsed = self._elapsed_seconds()
        archived = self._archive_trial("Réinitialisation pendant l'essai", elapsed)
        self.is_running = False
        self.is_paused = False
        self.trial_anchor_time = None
        self.duration_timer.stop()
        if not archived:
            self.trial_elapsed_base = elapsed
            self._apply_run_state()
            return
        self._reset_measurement_display()
        self.supervision_page.reset_command_values()
        self.supervision_page.reset_graph_window()
        self.supervision_page.reset_signal_visibility()
        self.recorded_data.clear()
        self.measurement_range_faults.clear()

        self.emergency_state = None
        self.fan_in_state = None
        self.fan_out_state = None
        self.status_blink_visible = True
        self._refresh_status_indicators()

        self._reset_message_tracking_state()
        if self.is_connected:
            self._link_state = "established"
        self.reset_realtime_messages()
        self.add_log_message("Affichage réinitialisé", "information")
        self._apply_run_state()

    def on_apply_clicked(self, speed: float, slope: float) -> None:
        """Envoie les consignes de vitesse et de pente, bornées aux maxima."""
        if not self.is_connected:
            self.add_log_message("Commande impossible : carte non connectée", "defaut")
            return

        # Consigne hors plage ramenée au maximum, et signalée au Journal.
        max_speed, max_slope = self._command_limits()
        applied_speed = clamp_step(speed, 0.0, max_speed, SPEED_STEP_KMH)
        applied_slope = clamp_step(slope, 0.0, max_slope, SLOPE_STEP_PERCENT)

        for requested, applied, label, unit in (
            (speed, applied_speed, "vitesse", "km/h"),
            (slope, applied_slope, "pente", "%"),
        ):
            if abs(float(requested) - applied) > 1e-6:
                self.add_log_message(
                    f"Consigne de {label} ramenée de {self._setpoint_text(requested)} {unit} "
                    f"à {self._setpoint_text(applied)} {unit}, maximum admissible",
                    "avertissement",
                )

        # Chaque consigne envoyée doit revenir dans les trames (SPEED_SETPOINT, SLOPE).
        if not self.send_command(
            format_set_speed_command(applied_speed),
            f"consigne de vitesse {self._setpoint_text(applied_speed)} km/h",
            on_complete=lambda success: (
                self._expect_setpoint_echo("SPEED_SETPOINT", applied_speed)
                if success else None
            ),
        ):
            return
        self.send_command(
            format_set_slope_command(applied_slope),
            f"consigne de pente {self._setpoint_text(applied_slope)} %",
            on_complete=lambda success: self._complete_slope_command(
                success, applied_slope
            ),
        )

    def _complete_slope_command(self, success: bool, slope_percent: float) -> None:
        if not success:
            return
        self._expect_setpoint_echo("SLOPE", slope_percent)
        self._on_slope_sent(slope_percent)

    def on_clear_clicked(self) -> None:
        """Remet les consignes à zéro (sur la carte aussi si connectée)."""
        self.supervision_page.reset_command_values()
        if self.is_connected:
            self.send_command(
                format_set_speed_command(0),
                on_complete=lambda success: (
                    self._expect_setpoint_echo("SPEED_SETPOINT", 0)
                    if success else None
                ),
            )
            self.send_command(
                format_set_slope_command(0),
                on_complete=lambda success: self._complete_slope_command(success, 0),
            )

    def _on_slope_sent(self, slope_percent: float) -> None:
        """Pente acceptée par la liaison : source de la consigne de freinage calculée."""
        self._applied_slope_percent = slope_percent
        self._mark_slope(slope_percent)

    def _mark_slope(self, slope_percent: float) -> None:
        """Repère « Pente » sur les graphes quand une nouvelle pente part pendant l'essai."""
        if not self.is_running or slope_percent == self._marked_slope:
            return

        self._marked_slope = slope_percent
        self.supervision_page.add_event_marker(
            self._elapsed_seconds(),
            f"Pente {self._setpoint_text(slope_percent)} %",
            on_electrical_graph=True,
        )

    def handle_received_data(self, data: dict[str, float | str]) -> None:
        """Traite une trame : fraîcheur, indicateurs, puis cartes, graphes et CSV."""
        now = monotonic()

        if self._link_state == "silence" and self.last_data_time is not None:
            silence_duration = now - self.last_data_time
            self._link_state = "established"
            self.add_log_message(
                "Trames à nouveau reçues après "
                f"{silence_duration:.0f} s de silence",
                "succes",
            )
            if self.serial_settings is not None:
                self.set_message_status(
                    "link",
                    "Liaison carte : établie, "
                    f"{self.serial_settings.port} à "
                    f"{self.serial_settings.baudrate} bauds",
                    Colors.STATE_NORMAL,
                )

        self.last_data_time = now
        self._frame_times.append(now)
        self.help_page.set_last_frame_time(QTime.currentTime().toString("HH:mm:ss"))
        self._mark_source_freshness(data, now)
        self._update_board_state(data)
        self._track_frame_sequence(data)
        self._check_setpoint_echoes(data)
        self._update_state_indicators(data)

        numeric_values = numeric_measurements(data)
        temperature = numeric_values.get("TEMP")
        if temperature is not None and self._is_temperature_diagnostic(temperature):
            # Diagnostic de sonde (-127/+85 °C) : ni courbe, ni CSV, ni hors plage.
            del numeric_values["TEMP"]

        measurements = complete_derived_measurements(numeric_values)
        self._update_measurement_range_faults(measurements)
        if not measurements:
            return

        if not self.is_running or self.is_paused:
            # Banc connecté hors essai (ou suspendu) : valeurs lisibles, rien d'enregistré.
            self.supervision_page.show_live_values(measurements)
            return

        elapsed_seconds = self._elapsed_seconds()
        self.supervision_page.update_measurements(measurements, elapsed_seconds)
        self._record_measurements(measurements, elapsed_seconds, data)
        self.tracer_page.append_measurements(
            elapsed_seconds,
            self._tracer_measurements(measurements, data),
        )

    def _elapsed_seconds(self) -> float:
        """Durée d'essai écoulée, pauses exclues."""
        if self.trial_anchor_time is None:
            return self.trial_elapsed_base
        return self.trial_elapsed_base + (perf_counter() - self.trial_anchor_time)

    def _tick_duration(self) -> None:
        """Rafraîchit la durée affichée (chaque seconde)."""
        self.header.set_duration(int(self._elapsed_seconds()))

    def _capture_trial_journal(self, message: str, level: str) -> None:
        """Recopie une entrée pour l'archive, datée en heure murale et en temps d'essai."""
        last = self._trial_journal[-1] if self._trial_journal else None
        if last is not None and last["message"] == message and last["level"] == level:
            last["count"] += 1
            return

        self._trial_journal.append(
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "trial_s": round(self._elapsed_seconds(), 1),
                "level": level,
                "message": message,
                "count": 1,
            }
        )

    def _archive_trial(self, end_reason: str, duration_s: float) -> bool:
        """Range l'essai ouvert dans l'Historique ; une seule fois par essai."""
        started_at = self._trial_started_at
        if started_at is None:
            return True

        if not self.recorded_data:
            self._trial_started_at = None
            self._trial_journal = []
            self._pending_archive = None
            self.add_log_message("Essai sans mesure enregistrée : rien à archiver")
            return True

        if self._pending_archive is None:
            self._pending_archive = (end_reason, datetime.now(), duration_s)
        end_reason, ended_at, duration_s = self._pending_archive
        try:
            summary = save_trial(
                self.archive_dir,
                started_at=started_at,
                ended_at=ended_at,
                duration_s=duration_s,
                rows=self.recorded_data,
                end_reason=end_reason,
                port=self.serial_settings.port if self.serial_settings else "",
                baudrate=self.serial_settings.baudrate if self.serial_settings else None,
                journal=self._trial_journal,
                settings=self._trial_settings,
            )
        except (OSError, TypeError, ValueError) as error:
            self.add_log_message(f"Archivage de l'essai impossible : {error}", "defaut")
            return False

        # Fermer seulement après succès : les données restent récupérables sinon.
        self._trial_started_at = None
        self._trial_journal = []
        self._pending_archive = None
        self.add_log_message(f"Essai archivé dans l'Historique : {summary.trial_id}", "succes")
        self.history_page.refresh(select_trial_id=summary.trial_id)
        return True

    def _tracer_measurements(
        self,
        measurements: dict[str, float],
        raw_data: dict[str, float | str],
    ) -> dict[str, float]:
        """Ajoute aux mesures la pente et le PWM frein pour la page Analyse."""
        tracer_values = measurements.copy()

        # Consigne et termes du régulateur pour la vue « Consigne et mesure ».
        for key in ("SLOPE", "PWM", "BRAKE_PWM", "SPEED_SETPOINT", "V_RAMP", "DUTY"):
            value = to_float(raw_data.get(key))
            if value is not None:
                tracer_values[key] = value

        if "PWM" not in tracer_values and "BRAKE_PWM" in tracer_values:
            tracer_values["PWM"] = tracer_values["BRAKE_PWM"]

        return tracer_values

    def _record_measurements(
        self,
        measurements: dict[str, float],
        elapsed_seconds: float,
        raw_data: dict[str, float | str] | None = None,
    ) -> None:
        """Mémorise une ligne de mesures pour l'export CSV."""
        row: dict[str, float | str] = {"time": round(elapsed_seconds, 3)}
        for key, column in CSV_KEY_TO_COLUMN.items():
            value = measurements.get(key)
            row[column] = "" if value is None else value
        for key, column in ARCHIVE_STATE_COLUMNS.items():
            value = to_float((raw_data or {}).get(key))
            if key == "BRAKE_PWM" and value is None:
                value = to_float((raw_data or {}).get("PWM"))
            if value is not None:
                row[column] = value
        self.recorded_data.append(row)

    def _csv_default_end_seconds(self) -> int:
        """Fin de plage proposée à l'export : dernier point enregistré."""
        if self.recorded_data:
            return int(max(float(row.get("time", 0.0)) for row in self.recorded_data))
        return int(self._elapsed_seconds())
