"""Surveillance : états (frein, ventilateurs, température), écart de couple et hors plage du matériel."""

from time import monotonic
from communication.protocol import (
    FAN_KEYS,
    FAN_LABELS,
    FAN_MESSAGE_KEYS,
    HARDWARE_LIMITS,
    MEASUREMENT_LIMITS,
    MEASUREMENT_UNITS,
    fan_unknown_text,
    format_decimal_fr,
    measurement_range_violations,
    to_binary_state,
    to_float,
)
from interface.theme import Colors

from .monitoring_common import MEASUREMENT_FRENCH_LABELS


class MonitoringMeasurementsMixin:
    def _update_state_indicators(self, data: dict[str, float | str]) -> None:
        """Met à jour frein mécanique, ventilation, frein à hystérésis et température."""
        temperature = to_float(data.get("TEMP"))
        temperature_out_of_range = False
        if temperature is not None:
            # Comparaison directe aux bornes (trame à ~50 Hz).
            minimum, maximum = HARDWARE_LIMITS["TEMP"]
            temperature_out_of_range = not minimum <= temperature <= maximum

        # BRAKE_CONTACT ; EMERGENCY reste accepté pour les anciennes cartes.
        emergency = to_binary_state(data.get("EMERGENCY", data.get("BRAKE_CONTACT")))
        if emergency is not None:
            previous_emergency_state = self.emergency_state
            self.emergency_state = bool(emergency)
            if (
                previous_emergency_state is not None
                and previous_emergency_state != self.emergency_state
            ):
                self.add_log_message(
                    "Frein mécanique serré"
                    if self.emergency_state
                    else "Frein mécanique relâché",
                    "avertissement" if self.emergency_state else "information",
                )
            self.toolbar.set_emergency_indicator(
                self.emergency_state,
                self.status_blink_visible,
            )
            # Frein serré : couleur attention, jamais rouge.
            self.set_message_status(
                "emergency",
                "Frein mécanique : serré" if emergency else "Frein mécanique : relâché",
                Colors.STATE_ATTENTION if emergency else Colors.STATE_OFF,
            )

        fans_were_on = self.fan_in_state is True or self.fan_out_state is True
        fan_switched_on = False
        for key in FAN_KEYS:
            message_key = FAN_MESSAGE_KEYS[key]
            label = FAN_LABELS[key]
            # Clé absente = état non republié ; « inconnu » après 5 s de silence.
            if key not in data:
                continue

            state = to_binary_state(data.get(key))
            fan_state = None if state is None else bool(state)
            previous_fan_state = (
                self.fan_in_state if key == "FAN_IN" else self.fan_out_state
            )
            if key == "FAN_IN":
                self.fan_in_state = fan_state
            else:
                self.fan_out_state = fan_state
            if previous_fan_state is False and fan_state is True:
                fan_switched_on = True

            self.toolbar.set_fan_indicator(key, fan_state, self.status_blink_visible)

            if fan_state is None:
                self.set_message_status(
                    message_key,
                    fan_unknown_text(key),
                    Colors.STATE_UNAVAILABLE,
                    active=False,
                )
                continue

            self.set_message_status(
                message_key,
                f"{label} : " + ("en marche" if fan_state else "à l'arrêt"),
                Colors.STATE_INFO if fan_state else Colors.STATE_OFF,
            )

            if previous_fan_state is None or previous_fan_state == fan_state:
                continue

            state_text = "en marche" if fan_state else "à l'arrêt"
            if (
                key == "FAN_IN"
                and temperature is not None
                and not self._is_temperature_diagnostic(temperature)
            ):
                temperature_text = format_decimal_fr(temperature, 1)
                self.add_log_message(
                    f"{label} {state_text}, "
                    f"température {temperature_text} °C",
                    "information",
                )
            else:
                self.add_log_message(f"{label} {state_text}", "information")

        # Repère « Ventilation » quand la ventilation démarre pendant l'essai.
        if fan_switched_on and not fans_were_on and self.is_running:
            self.supervision_page.add_event_marker(
                self._elapsed_seconds(), "Ventilation en marche"
            )

        self._update_brake_pwm_indicator(data)
        self._update_brake_torque_setpoint(data)

        if temperature is not None:
            state = self._classify_temperature_state(
                temperature, temperature_out_of_range
            )
            self._apply_temperature_state(state, temperature)
            if state not in ("probe_absent", "probe_uninitialized"):
                self._last_valid_temperature = temperature

    def _brake_torque_setpoint(self) -> tuple[float, bool] | None:
        """Consigne de freinage et sa source : (N·m, publiée par la carte ?)."""
        if self._published_brake_torque is not None:
            return self._published_brake_torque, True
        if self._applied_slope_percent is None:
            return None
        # Carte muette sur la consigne : Mb = coefficient × pente (Paramètres).
        return self.settings.brake_torque_setpoint_nm(
            self._applied_slope_percent
        ), False

    def _update_brake_torque_setpoint(self, data: dict[str, float | str]) -> None:
        """Ligne « Consigne de freinage » et surveillance de l'écart au couple mesuré."""
        published = to_float(data.get("BRAKE_TORQUE"))
        if published is not None:
            self._published_brake_torque = published

        setpoint = self._brake_torque_setpoint()
        if setpoint is None:
            return

        setpoint_nm, is_published = setpoint
        # Le DYN-200 est sur l'arbre 1 : il voit le couple du frein (arbre 2) × courroie.
        self._evaluate_brake_torque_gap(
            setpoint_nm * self.settings.bench.transmission_ratio,
            to_float(data.get("TOR")),
        )

        text = f"Consigne de freinage : {format_decimal_fr(setpoint_nm, 2)} N·m"
        if not is_published:
            text += " (calculée)"
        if self._brake_gap_fault:
            text += ", couple mesuré hors tolérance"
        self.set_message_status(
            "brake_torque",
            text,
            Colors.STATE_WARNING if self._brake_gap_fault else Colors.STATE_INFO,
        )

    def _evaluate_brake_torque_gap(
        self, setpoint_nm: float, torque: float | None
    ) -> None:
        """Journalise un couple DYN-200 écarté du couple attendu (arbre 1) au-delà de la tolérance."""
        if not self.is_running or self.is_paused or setpoint_nm <= 0:
            # Frein relâché ou essai figé : rien à comparer.
            self._reset_brake_gap_tracking()
            return
        if torque is None:
            # Trame partielle sans couple : on attend la suivante.
            return

        if self._brake_gap_setpoint != setpoint_nm:
            # Nouvelle consigne : le délai de tolérance repart de zéro.
            self._brake_gap_setpoint = setpoint_nm
            self._brake_gap_since = None

        # Le signe du couple dépend du sens de montage du couplemètre.
        gap = abs(abs(torque) - setpoint_nm)
        if gap <= self.BRAKE_TORQUE_GAP_NM:
            self._brake_gap_since = None
            if self._brake_gap_fault:
                self._brake_gap_fault = False
                self.add_log_message(
                    "Couple mesuré revenu sur le couple attendu au couplemètre",
                    "succes",
                )
            return

        now = monotonic()
        if self._brake_gap_since is None:
            self._brake_gap_since = now
        if (
            not self._brake_gap_fault
            and now - self._brake_gap_since >= self.BRAKE_GAP_PERSISTENCE_SECONDS
        ):
            self._brake_gap_fault = True
            self.add_log_message(
                "Couple mesuré écarté du couple attendu au couplemètre : "
                f"{format_decimal_fr(abs(torque), 3)} N·m pour "
                f"{format_decimal_fr(setpoint_nm, 3)} N·m attendus, "
                f"écart {format_decimal_fr(gap, 3)} N·m "
                f"(toléré {format_decimal_fr(self.BRAKE_TORQUE_GAP_NM, 2)} N·m)",
                "avertissement",
            )

    def _update_brake_pwm_indicator(self, data: dict[str, float | str]) -> None:
        """Convertit le PWM du frein à hystérésis (0-255) en % et l'affiche."""
        pwm_value = to_float(data.get("PWM"))
        if pwm_value is None:
            pwm_value = to_float(data.get("BRAKE_PWM"))
        if pwm_value is None:
            return

        out_of_scale = pwm_value < 0 or pwm_value > self.BRAKE_PWM_FULL_SCALE
        if out_of_scale and not self._brake_pwm_out_of_scale:
            self.add_log_message(
                "Rapport cyclique publié hors échelle : "
                f"{format_decimal_fr(pwm_value, 0)} sur "
                f"{format_decimal_fr(self.BRAKE_PWM_FULL_SCALE, 0)}",
                "avertissement",
            )
        self._brake_pwm_out_of_scale = out_of_scale

        pwm_percent = max(
            0.0, min(100.0, pwm_value / self.BRAKE_PWM_FULL_SCALE * 100.0)
        )
        is_active = pwm_percent > 0
        percent_text = format_decimal_fr(pwm_percent, 0)
        # Au-delà d'ALPHA_MAX, la Mega ne freine pas plus fort : la pente n'est plus tenue.
        alpha_max_percent = float(self.settings.mega.alpha_max) * 100.0
        at_limit = is_active and pwm_percent >= alpha_max_percent - 0.5

        self.set_message_status(
            "brake_pwm",
            f"Frein à hystérésis : {percent_text} %"
            + (
                f", au maxi ({format_decimal_fr(alpha_max_percent, 0)} %)"
                if at_limit
                else ""
            ),
            # Freiner est le fonctionnement normal d'une pente : bleu (information) ;
            # orange seulement en butée (ALPHA_MAX), gris quand il est relâché.
            Colors.STATE_WARNING if at_limit
            else Colors.STATE_INFO if is_active
            else Colors.STATE_OFF,
        )

        current_state = "active" if is_active else "relache"
        if self._brake_hysteresis_last_state is None:
            # Premiere lecture : etablit la reference, rien a journaliser.
            self._brake_hysteresis_last_state = current_state
            self._brake_hysteresis_last_logged_percent = pwm_percent
            return

        state_changed = current_state != self._brake_hysteresis_last_state
        percent_changed_enough = (
            abs(pwm_percent - self._brake_hysteresis_last_logged_percent)
            >= self.BRAKE_HYSTERESIS_LOG_STEP_PERCENT
        )
        if not (state_changed or (is_active and percent_changed_enough)):
            return

        self.add_log_message(f"Frein à hystérésis : {percent_text} %", "information")
        self._brake_hysteresis_last_logged_percent = pwm_percent
        self._brake_hysteresis_last_state = current_state

    def _is_temperature_diagnostic(self, temperature: float) -> bool:
        """Vrai pour les valeurs de diagnostic du DS18B20 (-127 / +85 °C)."""
        if (
            abs(temperature - self.DS18B20_DISCONNECTED_C)
            <= self.DS18B20_SENTINEL_TOLERANCE_C
        ):
            return True

        if (
            abs(temperature - self.DS18B20_UNINITIALIZED_C)
            > self.DS18B20_UNINITIALIZED_TOLERANCE_C
        ):
            return False

        # 85,0 °C exact = reset, sauf si la lecture précédente était déjà proche.
        last = self._last_valid_temperature
        return (
            last is None
            or abs(last - self.DS18B20_UNINITIALIZED_C) > self.DS18B20_PLAUSIBLE_STEP_C
        )

    def _ventilation_setpoint_c(self) -> float:
        """Consigne de ventilation (Paramètres, T_CRITIQUE) : seule référence de température."""
        return float(self.settings.mega.t_ventilation_c)

    def _classify_temperature_state(
        self,
        temperature: float,
        out_of_range: bool,
    ) -> str:
        """Classe la température : sonde absente, hors plage (rouge), au-dessus de la consigne."""
        if self._is_temperature_diagnostic(temperature):
            if (
                abs(temperature - self.DS18B20_DISCONNECTED_C)
                <= self.DS18B20_SENTINEL_TOLERANCE_C
            ):
                return "probe_absent"
            return "probe_uninitialized"
        if out_of_range:
            return "out_of_range"
        if temperature >= self._ventilation_setpoint_c():
            return "high"
        return "normal"

    def _apply_temperature_state(self, state: str, temperature: float) -> None:
        """Met à jour la ligne Messages et journalise seulement les changements."""
        value_text = format_decimal_fr(temperature, 1)
        minimum, maximum = HARDWARE_LIMITS["TEMP"]

        if state == "probe_absent":
            self.set_message_status(
                "temperature",
                "Température : sonde absente",
                Colors.STATE_CRITICAL,
            )
        elif state == "probe_uninitialized":
            # +85 °C : sonde présente mais conversion jamais aboutie (message distinct).
            self.set_message_status(
                "temperature",
                "Température : sonde non initialisée",
                Colors.STATE_CRITICAL,
            )
        elif state == "out_of_range":
            self.set_message_status(
                "temperature",
                f"Température : hors plage {value_text} °C",
                Colors.STATE_CRITICAL,
            )
        elif state == "high":
            self.set_message_status(
                "temperature",
                f"Température : {value_text} °C, au-dessus de la consigne",
                Colors.STATE_WARNING,
            )
        else:
            self.set_message_status(
                "temperature",
                f"Température : {value_text} °C",
                Colors.STATE_NORMAL,
            )

        if state == self._temperature_alarm_state:
            return

        previous_state = self._temperature_alarm_state
        self._temperature_alarm_state = state
        if previous_state == "unknown":
            # Premiere lecture : rien a journaliser, seulement une reference.
            return

        if state == "probe_absent":
            self.add_log_message(
                "Sonde de température absente ou en court-circuit", "defaut"
            )
        elif state == "probe_uninitialized":
            self.add_log_message(
                "Sonde de température non initialisée", "avertissement"
            )
        elif state == "out_of_range":
            self.add_log_message(
                f"Température hors plage : {value_text} °C, plage "
                f"{format_decimal_fr(minimum, 0)} à "
                f"{format_decimal_fr(maximum, 0)} °C",
                "defaut",
            )
        elif state == "high":
            self.add_log_message(
                f"Température au-dessus de la consigne de ventilation : {value_text} °C, "
                f"consigne {format_decimal_fr(self._ventilation_setpoint_c(), 0)} °C",
                "avertissement",
            )
        elif state == "normal" and previous_state in (
            "high",
            "out_of_range",
            "probe_absent",
            "probe_uninitialized",
        ):
            self.add_log_message(
                f"Température revenue sous la consigne : {value_text} °C",
                "succes",
            )

    def _update_measurement_range_faults(
        self,
        measurements: dict[str, float],
    ) -> None:
        """Journalise une seule fois l'apparition et la fin d'un hors-plage."""
        violations = measurement_range_violations(measurements)

        # Libellés résolus seulement quand une ligne de Journal s'écrit.
        for key in measurements:
            if key not in MEASUREMENT_LIMITS:
                continue

            if key in violations:
                if key not in self.measurement_range_faults:
                    label, _is_feminine = MEASUREMENT_FRENCH_LABELS.get(
                        key, (key, False)
                    )
                    unit = MEASUREMENT_UNITS.get(key, "")
                    value, minimum, maximum = violations[key]
                    # Même précision que les cartes de Supervision.
                    decimals = self.supervision_page.sensor_decimals.get(key, 2)
                    self.add_log_message(
                        f"{label} hors plage : "
                        f"{format_decimal_fr(value, decimals)} {unit}, attendu "
                        f"{format_decimal_fr(minimum, decimals)} à "
                        f"{format_decimal_fr(maximum, decimals)} {unit}",
                        "defaut",
                    )
                self.measurement_range_faults.add(key)
                continue

            if key in self.measurement_range_faults:
                self.measurement_range_faults.remove(key)
                label, is_feminine = MEASUREMENT_FRENCH_LABELS.get(key, (key, False))
                participle = "revenue" if is_feminine else "revenu"
                self.add_log_message(
                    f"{label} {participle} dans la plage autorisée", "succes"
                )
