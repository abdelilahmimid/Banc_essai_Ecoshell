"""Surveillance du protocole : état publié par la Mega, consignes confirmées, trames perdues, maintien de liaison."""

from time import monotonic
from communication.protocol import COMMAND_PING, format_decimal_fr, to_float
from interface.theme import Colors

from .monitoring_common import SETPOINT_ECHO_LABELS


class MonitoringProtocolMixin:
    SETPOINT_ECHO_TIMEOUT_SECONDS = 1.5

    SETPOINT_ECHO_TOLERANCE = 0.05

    UNRECOGNIZED_REPORT_SECONDS = 10.0

    UNKNOWN_KEYS_REPORT_LIMIT = 10

    LOST_FRAMES_REPORT_SECONDS = 5.0

    MAX_PLAUSIBLE_SEQ_GAP = 1000

    # Délai pour que la Mega publie status=RUNNING après START.
    START_CONFIRM_TIMEOUT_SECONDS = 2.0

    # PING de maintien. La FAT V3 (test 3.1) demande la traction coupée en 1 s au plus si
    # l'USB est perdu : un PING toutes les 0,25 s laisse la Mega couper à 1 s sans arrêt
    # intempestif (4 PING perdus de suite).
    KEEPALIVE_INTERVAL_SECONDS = 0.25

    # Causes publiées par la Mega dans faults= : texte affiché à l'opérateur.
    FAULT_TEXTS = {
        "RS485_LOST": "couplemètre perdu sur le bus RS-485",
        "DYN_LOST": "couplemètre perdu pendant l'essai",
        "VEHICLE_LOST": "carte du moteur muette",
        "OVERSPEED": "survitesse du rouleau",
        "STALL": "moteur calé (rouleau arrêté, courant en limite)",
        "MOT_HOT": "moteur trop chaud (température estimée)",
        "BRAKE_HOT": "frein à hystérésis trop chaud",
        "MECH_BRAKE": "frein mécanique serré",
        "ESTOP": "arrêt d'urgence enfoncé",
        "PC_SILENCE": "plus de commande du PC (chien de garde)",
    }

    # Firmware à partir duquel la Mega surveille le silence du PC (chien de garde).
    WATCHDOG_FIRMWARE = (1, 4, 2)

    # Limite active du régulateur de vitesse (reg_lim) : texte, couleur, ligne au Journal ?
    REGULATION_LIMIT_TEXTS = {
        "NONE": ("normale", "STATE_NORMAL", False),
        "OFF": ("à l'arrêt", "STATE_OFF", False),
        "RAMP_D": ("rampe du rapport cyclique", "STATE_INFO", False),
        "U_MIN": ("tension mini (le moteur ne freine pas)", "STATE_INFO", False),
        "U_MAX": ("limitée par la tension maxi", "STATE_WARNING", True),
        "I_MAX": ("limitée par le courant maxi", "STATE_WARNING", True),
        "D_MAX": ("limitée par le rapport cyclique maxi", "STATE_WARNING", True),
        "NO_MEAS": ("sans mesure de vitesse", "STATE_WARNING", True),
    }

    def _reset_protocol_diagnostics(self) -> None:
        """Oublie lignes inconnues, compteur SEQ et consignes en attente (nouvelle liaison)."""
        self._unrecognized_count = 0
        self._unrecognized_last = ""
        self._unrecognized_reported_at: float | None = None
        self._unknown_keys_reported: set[str] = set()
        self._last_frame_seq: int | None = None
        self._lost_frames_total: int | None = None
        self._lost_frames_pending = 0
        self._lost_frames_reported_at = 0.0
        self._pending_setpoints: dict[str, tuple[float, float]] = {}
        self._setpoint_last_published: dict[str, float] = {}
        self._published_setpoint_keys: set[str] = set()
        self._unverifiable_setpoint_keys: set[str] = set()
        self._board_status: str | None = None
        self._start_confirm_deadline: float | None = None
        self._rs485_lost = False
        self._board_faults: tuple[str, ...] = ()
        self._regulation_limit: str | None = None
        self._firmware_version: str | None = None
        self._keepalive_pongs_expected = 0
        self._last_command_queued_at = 0.0

    def _update_board_state(self, data: dict[str, float | str]) -> None:
        """État publié par la Mega : essai (status), couplemètre (rs485), régulation (reg_lim)."""
        status = data.get("STATUS")
        if isinstance(status, str):
            status = status.strip().upper()
            previous = self._board_status
            self._board_status = status
            if status == "RUNNING":
                self._start_confirm_deadline = None
            elif (
                status in ("STOPPED", "IDLE")
                and previous in ("RUNNING", "PAUSED")
                and (self.is_running or self.is_paused)
                and self._trial_action_pending is None
                and self._start_confirm_deadline is None
            ):
                self._stop_trial_from_board(status)

        link = data.get("LINK_RS485")
        if isinstance(link, str):
            lost = link.strip().upper() == "LOST"
            if lost:
                self.set_message_status(
                    "torque_link",
                    "Couplemètre RS-485 : perdu (signalé par la Mega)",
                    Colors.STATE_CRITICAL,
                )
            if lost != self._rs485_lost:
                self._rs485_lost = lost
                self.add_log_message(
                    "Mega : couplemètre DYN-200 perdu sur le bus RS-485"
                    if lost
                    else "Mega : couplemètre DYN-200 de nouveau lu",
                    "defaut" if lost else "succes",
                )

        limit = data.get("REG_LIM")
        if isinstance(limit, str):
            self._show_regulation_limit(limit.strip().upper())

        faults = data.get("FAULTS")
        if isinstance(faults, str):
            self._show_board_faults(faults)

    def _show_board_faults(self, raw: str) -> None:
        """Causes publiées par la Mega (faults=) : au Journal, en rouge, à chaque changement."""
        codes = tuple(
            code
            for code in (part.strip().upper() for part in raw.replace("|", ",").replace("+", ",").split(","))
            if code and code != "NONE"
        )
        if codes == self._board_faults:
            return

        new_codes = [code for code in codes if code not in self._board_faults]
        self._board_faults = codes
        if not codes:
            self.add_log_message("Mega : plus aucun défaut publié", "succes")
            return
        for code in new_codes:
            if code == "RS485_LOST":
                continue                    # déjà signalé par la clé rs485
            self.add_log_message(
                f"Mega : défaut « {self.board_fault_text(code)} » ({code})",
                "defaut",
            )

    def board_fault_text(self, code: str) -> str:
        """Texte d'un code de défaut ; un code inconnu est affiché tel quel."""
        return self.FAULT_TEXTS.get(code, code)

    def board_faults_summary(self) -> str:
        """Causes en cours, en clair (vide s'il n'y en a pas)."""
        return ", ".join(self.board_fault_text(code) for code in self._board_faults)

    def _show_regulation_limit(self, limit: str) -> None:
        """Ligne « Régulation de vitesse » de Messages ; limitations notées au Journal."""
        text, color_name, logged = self.REGULATION_LIMIT_TEXTS.get(
            limit, (limit.lower(), "STATE_INFO", False)
        )
        self.set_message_status(
            "regulation",
            f"Régulation de vitesse : {text}",
            getattr(Colors, color_name),
            active=limit != "OFF",
        )
        previous = self._regulation_limit
        self._regulation_limit = limit
        if limit == previous or not self.is_running:
            return
        if logged:
            self.add_log_message(f"Régulation de vitesse {text}", "avertissement")
        elif previous is not None and self.REGULATION_LIMIT_TEXTS.get(
            previous, ("", "", False)
        )[2]:
            self.add_log_message("Régulation de vitesse : plus limitée", "succes")

    def _check_start_confirmation(self, now: float) -> None:
        """START écrit mais la Mega ne publie pas RUNNING : signalé (si elle publie son état)."""
        deadline = self._start_confirm_deadline
        if deadline is None or now < deadline:
            return
        self._start_confirm_deadline = None
        if self._board_status is None or self._board_status == "RUNNING":
            return
        self.add_log_message(
            "La Mega n'a pas confirmé le démarrage : état publié "
            f"« {self._board_status} » au lieu de RUNNING",
            "defaut",
        )

    def _tick_keepalive(self) -> None:
        """Minuterie de 50 ms (keepalive_timer) : PING si la liaison est ouverte."""
        if self.is_connected:
            self._send_keepalive(monotonic())

    def _send_keepalive(self, now: float) -> None:
        """PING de maintien si rien n'est parti depuis KEEPALIVE_INTERVAL_SECONDS."""
        if (
            self.connection_in_progress
            or self._link_test_started_at is not None
            or now - self._last_command_queued_at < self.KEEPALIVE_INTERVAL_SECONDS
        ):
            return
        if self.send_command(COMMAND_PING):
            self._keepalive_pongs_expected += 1

    def _on_firmware_version(self, version: str) -> None:
        """Réponse à VERSION : affichée dans Paramètres, chien de garde vérifié."""
        self._firmware_version = version
        self.settings_page.set_firmware_version(version)
        self.add_log_message(f"Firmware de la Mega : {version}", "information")
        try:
            numbers = tuple(int(part) for part in version.split(".")[:3])
        except ValueError:
            return
        if numbers < self.WATCHDOG_FIRMWARE:
            self.add_log_message(
                f"Firmware {version} sans chien de garde du PC : si le PC s'arrête "
                "pendant un essai, le banc continue. Flasher la version 1.4.2.",
                "avertissement",
            )

    def _note_unrecognized_line(self, line: str) -> None:
        """Ligne ni trame DATA ni réponse connue (debug, texte libre) : jamais une mesure."""
        text = line.strip()
        if len(text) > 80:
            text = text[:77] + "..."
        if self._unrecognized_reported_at is None:
            self._unrecognized_reported_at = monotonic()
            self.add_log_message(
                f"Ligne de la Mega non reconnue, ignorée : « {text} »", "avertissement"
            )
            return
        self._unrecognized_count += 1
        self._unrecognized_last = text

    def _report_unrecognized_lines(self, now: float) -> None:
        """Résumé périodique des lignes ignorées (le Journal ne se remplit pas)."""
        if not self._unrecognized_count or self._unrecognized_reported_at is None:
            return
        if now - self._unrecognized_reported_at < self.UNRECOGNIZED_REPORT_SECONDS:
            return
        self.add_log_message(
            f"{self._unrecognized_count} ligne(s) de la Mega non reconnue(s) ignorée(s), "
            f"dernière : « {self._unrecognized_last} »",
            "avertissement",
        )
        self._unrecognized_count = 0
        self._unrecognized_reported_at = now

    def _report_unknown_keys(self, keys: list[str]) -> None:
        """Champ d'une trame DATA que l'interface ne connaît pas : signalé une fois."""
        for key in keys:
            if key in self._unknown_keys_reported:
                continue
            if len(self._unknown_keys_reported) >= self.UNKNOWN_KEYS_REPORT_LIMIT:
                return
            self._unknown_keys_reported.add(key)
            if len(self._unknown_keys_reported) == self.UNKNOWN_KEYS_REPORT_LIMIT:
                self.add_log_message(
                    "Trop de champs inconnus dans les trames : flux corrompu ou noms à "
                    "aligner avec le firmware, signalement arrêté",
                    "avertissement",
                )
                return
            self.add_log_message(
                f"Champ inconnu dans les trames de la Mega, ignoré : {key}",
                "avertissement",
            )

    def _track_frame_sequence(self, data: dict[str, float | str]) -> None:
        """Compte les trames sautées d'après SEQ ; rien si la Mega ne publie pas SEQ."""
        seq = to_float(data.get("SEQ"))
        if seq is None or seq != int(seq):
            return
        seq = int(seq)
        last = self._last_frame_seq
        self._last_frame_seq = seq
        if self._lost_frames_total is None:
            self._lost_frames_total = 0
        if last is None:
            return
        gap = seq - last - 1
        # gap < 0 : compteur revenu à zéro (débordement, redémarrage) ; on se recale.
        if 0 < gap <= self.MAX_PLAUSIBLE_SEQ_GAP:
            self._lost_frames_total += gap
            self._lost_frames_pending += gap

    def _report_lost_frames(self, now: float) -> None:
        """Trames perdues depuis le dernier résumé, au Journal."""
        if not self._lost_frames_pending:
            return
        if now - self._lost_frames_reported_at < self.LOST_FRAMES_REPORT_SECONDS:
            return
        self.add_log_message(
            f"{self._lost_frames_pending} trame(s) perdue(s) entre la Mega et le PC "
            f"(compteur SEQ), {self._lost_frames_total} depuis la connexion",
            "avertissement",
        )
        self._lost_frames_pending = 0
        self._lost_frames_reported_at = now

    def _expect_setpoint_echo(self, key: str, value: float) -> None:
        """Consigne envoyée : la Mega doit la republier dans ses trames sous 1,5 s."""
        self._pending_setpoints[key] = (
            float(value),
            monotonic() + self.SETPOINT_ECHO_TIMEOUT_SECONDS,
        )

    def _check_setpoint_echoes(self, data: dict[str, float | str]) -> None:
        """Compare la consigne republiée par la Mega à celle envoyée."""
        for key in SETPOINT_ECHO_LABELS:
            published = to_float(data.get(key))
            if published is None:
                continue
            self._published_setpoint_keys.add(key)
            self._setpoint_last_published[key] = published
            pending = self._pending_setpoints.get(key)
            if pending is None:
                continue
            expected, _deadline = pending
            if abs(published - expected) <= self.SETPOINT_ECHO_TOLERANCE:
                del self._pending_setpoints[key]
                label, unit = SETPOINT_ECHO_LABELS[key]
                self.add_log_message(
                    f"Mega : {label} {format_decimal_fr(expected, 0 if float(expected).is_integer() else 1)} {unit} confirmée",
                    "succes",
                )

    def _check_setpoint_deadlines(self, now: float) -> None:
        """Consigne non republiée à temps : écart signalé, ou Mega muette sur cette clé."""
        for key, (expected, deadline) in list(self._pending_setpoints.items()):
            if now < deadline:
                continue
            del self._pending_setpoints[key]
            label, unit = SETPOINT_ECHO_LABELS[key]
            if key not in self._published_setpoint_keys:
                if key not in self._unverifiable_setpoint_keys:
                    self._unverifiable_setpoint_keys.add(key)
                    self.add_log_message(
                        f"La Mega ne publie pas {key} dans ses trames : {label} "
                        "non vérifiable",
                        "information",
                    )
                continue
            published = self._setpoint_last_published.get(key)
            published_text = (
                "rien"
                if published is None
                else f"{format_decimal_fr(published, 1)} {unit}"
            )
            self.add_log_message(
                f"{label.capitalize()} non confirmée par la Mega : "
                f"{format_decimal_fr(expected, 0 if float(expected).is_integer() else 1)} {unit} envoyée, {published_text} publiée",
                "avertissement",
            )

    def _reset_message_tracking_state(self) -> None:
        """Remet à zéro le suivi des transitions Messages / Journal."""
        self._link_state = "disconnected"
        self._torque_freshness.reset()
        self._proto_freshness.reset()
        self._emergency_freshness.reset()
        for watch in self._fan_freshness.values():
            watch.reset()
        self._temperature_alarm_state = "unknown"
        self._last_valid_temperature = None
        self._brake_hysteresis_last_logged_percent = None
        self._brake_hysteresis_last_state = None
        self._brake_pwm_out_of_scale = False
        self._published_brake_torque = None
        self._board_faults = ()
        self._reset_brake_gap_tracking()

    def _reset_brake_gap_tracking(self) -> None:
        """Oublie l'écart couple / consigne en cours d'évaluation."""
        self._brake_gap_setpoint = None
        self._brake_gap_since = None
        self._brake_gap_fault = False
