"""Surveillance : silences de la liaison et des sources (couplemètre, prototype, frein, ventilateurs)."""

from time import monotonic
from communication.protocol import (
    FAN_KEYS,
    FAN_LABELS,
    FAN_MESSAGE_KEYS,
    fan_unknown_text,
)
from interface.theme import Colors

from .monitoring_common import EMERGENCY_UNKNOWN_TEXT, duration_text


class _FreshnessWatch:
    """Suit la fraîcheur d'une source et ne signale que ses changements d'état."""

    def __init__(self, stale_after_seconds: float) -> None:
        self.stale_after_seconds = stale_after_seconds
        self.last_seen: float | None = None
        self.is_stale: bool | None = None

    def mark_seen(self, now: float) -> None:
        """Note l'instant où la source a publié."""
        self.last_seen = now

    def reset(self) -> None:
        """Oublie l'historique : la source redevient « jamais vue »."""
        self.last_seen = None
        self.is_stale = None

    def evaluate(self, now: float) -> str | None:
        """Retourne 'became_stale', 'became_fresh', ou None si rien ne change."""
        if self.last_seen is None:
            return None

        currently_stale = (now - self.last_seen) >= self.stale_after_seconds
        if currently_stale == self.is_stale:
            return None

        previous_state = self.is_stale
        self.is_stale = currently_stale
        if previous_state is None:
            # Première évaluation : état initial, rien à journaliser.
            return None

        return "became_stale" if currently_stale else "became_fresh"


class MonitoringFreshnessMixin:
    def _check_communication_status(self) -> None:
        """Surveillance périodique des silences de la liaison et des sources."""
        if not self.is_connected:
            return

        now = monotonic()
        self._check_mega_replies(now)
        self._check_start_confirmation(now)
        self._send_keepalive(now)
        self._check_setpoint_deadlines(now)
        self._report_unrecognized_lines(now)
        self._report_lost_frames(now)
        self.settings_page.set_measured_rate(
            self._measured_frame_rate(now), self._lost_frames_total
        )
        self._check_link_freshness(now)
        self._check_link_source_freshness(
            self._torque_freshness,
            now,
            "torque_link",
            "Couplemètre RS-485",
            duration_text(self.TORQUE_LINK_SILENCE_SECONDS),
        )
        self._check_link_source_freshness(
            self._proto_freshness,
            now,
            "proto_link",
            "Liaison prototype RS-485",
            duration_text(self.PROTO_LINK_SILENCE_SECONDS),
        )
        self._check_emergency_freshness(now)
        self._check_fan_freshness(now)

    def _measured_frame_rate(self, now: float) -> float | None:
        """Trames reçues par seconde sur les FRAME_RATE_WINDOW_SECONDS dernières secondes."""
        window = self.FRAME_RATE_WINDOW_SECONDS
        while self._frame_times and now - self._frame_times[0] > window:
            self._frame_times.popleft()
        if not self._frame_times:
            return 0.0
        return len(self._frame_times) / window

    def _check_link_freshness(self, now: float) -> None:
        """Signale un silence de la liaison alors que le port reste ouvert."""
        if self._link_state != "established" or self.last_data_time is None:
            return

        if now - self.last_data_time <= self.COMMUNICATION_SILENCE_SECONDS:
            return

        self._link_state = "silence"
        threshold_text = duration_text(self.COMMUNICATION_SILENCE_SECONDS)
        self.set_message_status(
            "link",
            f"Liaison carte : silence depuis {threshold_text}",
            Colors.STATE_WARNING,
        )
        self.add_log_message(
            f"Aucune trame reçue depuis {threshold_text}", "avertissement"
        )

    def _check_link_source_freshness(
        self,
        watch: _FreshnessWatch,
        now: float,
        message_key: str,
        label: str,
        threshold_text: str,
    ) -> None:
        """Passe une liaison interne (couplemètre, prototype) en alerte après silence."""
        if watch.evaluate(now) != "became_stale":
            return

        self.set_message_status(
            message_key,
            f"{label} : pas de trame depuis {threshold_text}",
            Colors.STATE_WARNING,
        )
        self.add_log_message(
            f"{label} : aucune trame depuis {threshold_text}", "avertissement"
        )

    def _check_emergency_freshness(self, now: float) -> None:
        """Passe le frein mécanique à « inconnu » s'il n'est plus publié."""
        if self._emergency_freshness.evaluate(now) != "became_stale":
            return

        self.emergency_state = None
        self.add_log_message(
            "Frein mécanique : état non publié par la carte depuis "
            f"{duration_text(self.EMERGENCY_SILENCE_SECONDS)}",
            "defaut",
        )
        self.set_message_status(
            "emergency",
            EMERGENCY_UNKNOWN_TEXT,
            Colors.STATE_UNAVAILABLE,
            active=False,
        )

    def _check_fan_freshness(self, now: float) -> None:
        """Passe un ventilateur à « inconnu » après un silence prolongé."""
        for fan_key in FAN_KEYS:
            message_key = FAN_MESSAGE_KEYS[fan_key]
            label = FAN_LABELS[fan_key]
            attribute = "fan_in_state" if fan_key == "FAN_IN" else "fan_out_state"
            if self._fan_freshness[fan_key].evaluate(now) != "became_stale":
                continue

            setattr(self, attribute, None)
            self.add_log_message(
                f"{label} : état non publié par la carte", "avertissement"
            )
            self.set_message_status(
                message_key,
                fan_unknown_text(fan_key),
                Colors.STATE_UNAVAILABLE,
                active=False,
            )
            self.toolbar.set_fan_indicator(
                fan_key,
                None,
                self.status_blink_visible,
            )

    def _mark_source_freshness(self, data: dict[str, float | str], now: float) -> None:
        """Note la dernière publication de chaque source (fraîcheur des liaisons)."""
        if "TOR" in data:
            self._mark_and_refresh_freshness(
                self._torque_freshness,
                now,
                "torque_link",
                "Couplemètre RS-485 : actif",
                "Couplemètre RS-485 : trames rétablies",
            )
        if "MOT_VOLT" in data or "MOT_CURR" in data:
            self._mark_and_refresh_freshness(
                self._proto_freshness,
                now,
                "proto_link",
                "Liaison prototype RS-485 : active",
                "Liaison prototype RS-485 : trames rétablies",
            )
        if "EMERGENCY" in data or "BRAKE_CONTACT" in data:
            self._emergency_freshness.mark_seen(now)
            self._emergency_freshness.evaluate(now)
        for fan_key, watch in self._fan_freshness.items():
            if fan_key in data:
                watch.mark_seen(now)
                watch.evaluate(now)

    def _mark_and_refresh_freshness(
        self,
        watch: _FreshnessWatch,
        now: float,
        message_key: str,
        fresh_text: str,
        fresh_journal: str,
    ) -> None:
        """Marque une source comme vue et journalise son retour."""
        watch.mark_seen(now)
        transition = watch.evaluate(now)
        self.set_message_status(message_key, fresh_text, Colors.STATE_NORMAL)
        if transition == "became_fresh":
            self.add_log_message(fresh_journal, "succes")

    def reset_realtime_messages(self) -> None:
        """Remet toutes les lignes Messages à « inconnu »."""
        self.supervision_page.clear_messages_panel()
        # Lignes fixes de Messages, en gris tant que la carte n'a rien publié.
        defaults = (
            ("link", "Liaison carte : non connectée"),
            ("torque_link", "Couplemètre RS-485 : inconnu"),
            ("proto_link", "Liaison prototype RS-485 : inconnu"),
            ("emergency", EMERGENCY_UNKNOWN_TEXT),
            *((FAN_MESSAGE_KEYS[key], fan_unknown_text(key)) for key in FAN_KEYS),
            ("temperature", "Température : inconnue"),
            ("brake_pwm", "Frein à hystérésis : inconnu"),
            ("brake_torque", "Consigne de freinage : inconnue"),
            ("regulation", "Régulation de vitesse : inconnue"),
        )
        for key, text in defaults:
            self.set_message_status(key, text, Colors.STATE_UNAVAILABLE, active=False)
