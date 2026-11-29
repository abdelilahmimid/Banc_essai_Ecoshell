"""Analyse d'un essai au format Shell Eco-marathon, sans dépendance à Qt."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite, pi

# --- Réglages de l'analyse ---
MAX_GAP_S = 1.0                  # trou dans les mesures : on n'intègre pas au-delà
STABLE_HALF_WINDOW_S = 1.0       # régime établi jugé sur ± 1 s
STABLE_MAX_ACCEL_KMH_S = 0.3     # variation de vitesse tolérée en régime établi
MIN_STABLE_SPEED_KMH = 2.0
MOVING_SPEED_KMH = 1.0           # au-dessus : le rouleau tourne (couple moyen « en roulage »)


def _number(sample: dict, key: str) -> float | None:
    value = sample.get(key)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def speed_kmh(sample: dict, roller_radius_m: float | None) -> float | None:
    """Vitesse linéaire du rouleau (km/h) depuis SPD (tr/min) et le rayon du rouleau."""
    direct = _number(sample, "SPEED_KMH")
    if direct is not None:
        return direct
    rpm = _number(sample, "SPD")
    if rpm is None or not roller_radius_m or roller_radius_m <= 0:
        return None
    return rpm * 2.0 * pi * roller_radius_m * 60.0 / 1000.0


def sample_powers(sample: dict) -> dict[str, float]:
    """Puissances électriques U × I (batterie, moteur) présentes dans un point."""
    powers: dict[str, float] = {}
    for name, voltage_key, current_key in (("bat", "BAT_VOLT", "BAT_CURR"), ("mot", "MOT_VOLT", "MOT_CURR")):
        voltage, current = _number(sample, voltage_key), _number(sample, current_key)
        if voltage is not None and current is not None:
            powers[name] = voltage * current
    return powers


@dataclass
class TrialReport:
    """Indicateurs d'un essai, comparables à une tentative de course."""

    duration_s: float = 0.0
    speed_time_s: float = 0.0
    distance_km: float = 0.0
    energy_wh: dict = field(default_factory=lambda: {"bat": 0.0, "mot": 0.0})
    energy_time_s: dict = field(default_factory=lambda: {"bat": 0.0, "mot": 0.0})
    torque_sum: float = 0.0          # ∫ |couple| dt en roulage (N·m·s)
    torque_time_s: float = 0.0
    tracking_abs_sum: float = 0.0
    tracking_time_s: float = 0.0
    tracking_max: float | None = None

    # --- Indicateurs dérivés ---
    def has_energy(self, source: str = "bat") -> bool:
        """La source a des intervalles mesurés, même si l'énergie cumulée vaut zéro."""
        return self.energy_time_s.get(source, 0.0) > 0.0

    @property
    def energy_source(self) -> str | None:
        """« bat » (comme le joulemètre), sinon « mot » faute de mesure batterie."""
        if self.has_energy("bat"):
            return "bat"
        if self.has_energy("mot"):
            return "mot"
        return None

    @property
    def energy_coverage(self) -> float:
        """Part du temps de roulage couverte par la mesure d'énergie retenue (0 à 1)."""
        source = self.energy_source
        if source is None or self.speed_time_s <= 0:
            return 0.0
        return min(1.0, self.energy_time_s[source] / self.speed_time_s)

    @property
    def km_per_kwh(self) -> float | None:
        source = self.energy_source
        if source is None or self.distance_km <= 0:
            return None
        energy_wh = self.energy_wh.get(source, 0.0)
        if energy_wh <= 0.0:
            return None
        return self.distance_km / (energy_wh / 1000.0)

    @property
    def average_speed_kmh(self) -> float | None:
        if self.speed_time_s <= 0:
            return None
        return self.distance_km / (self.speed_time_s / 3600.0)

    @property
    def mean_torque_nm(self) -> float | None:
        """Couple moyen du DYN-200 rouleau en rotation, en valeur absolue."""
        return None if self.torque_time_s <= 0 else self.torque_sum / self.torque_time_s

    @property
    def tracking_mean_abs(self) -> float | None:
        return None if self.tracking_time_s <= 0 else self.tracking_abs_sum / self.tracking_time_s


class TrialAccumulator:
    """Reçoit les points d'un essai un par un ; report donne l'état à tout instant."""

    def __init__(self, roller_radius_m: float | None) -> None:
        self.roller_radius_m = roller_radius_m
        self.reset()

    def reset(self) -> None:
        self.report = TrialReport()
        self._previous: tuple | None = None
        self._buffer: list[tuple] = []     # (t, v, torque, powers, setpoint, current)
        self._next_center = 0
        self._first_time: float | None = None

    def add(self, sample: dict) -> None:
        time = _number(sample, "time")
        if time is None:
            return
        if self._previous is not None and time < self._previous[0]:
            self.reset()                   # nouvel essai : le temps repart de zéro
        if self._first_time is None:
            self._first_time = time
        self.report.duration_s = time - self._first_time

        speed = speed_kmh(sample, self.roller_radius_m)
        powers = sample_powers(sample)
        setpoint = _number(sample, "SPEED_SETPOINT")
        point = (time, speed, _number(sample, "TOR"), powers, setpoint)

        if self._previous is not None:
            self._integrate(self._previous, point)
        self._previous = point
        self._buffer.append(point)
        self._process_stable()

    def add_all(self, samples) -> "TrialAccumulator":
        for sample in samples:
            self.add(sample)
        return self

    # --- Intégrations (trapèzes, sans franchir les trous de mesure) ---
    def _integrate(self, a: tuple, b: tuple) -> None:
        dt = b[0] - a[0]
        if not 0.0 < dt <= MAX_GAP_S:
            return
        report = self.report
        if a[1] is not None and b[1] is not None:
            report.distance_km += (a[1] + b[1]) / 2.0 * dt / 3600.0
            report.speed_time_s += dt
            if a[2] is not None and b[2] is not None and (a[1] + b[1]) / 2.0 > MOVING_SPEED_KMH:
                report.torque_sum += (abs(a[2]) + abs(b[2])) / 2.0 * dt
                report.torque_time_s += dt
        for source in ("bat", "mot"):
            p0, p1 = a[3].get(source), b[3].get(source)
            if p0 is None or p1 is None:
                continue
            # Consommation : une éventuelle récupération n'est pas déduite (shunt à sens unique).
            p0, p1 = max(0.0, p0), max(0.0, p1)
            report.energy_wh[source] += (p0 + p1) / 2.0 * dt / 3600.0
            report.energy_time_s[source] += dt

    # --- Régime établi : vitesse stable sur ± STABLE_HALF_WINDOW_S ---
    def _process_stable(self) -> None:
        buffer = self._buffer
        latest = buffer[-1][0]
        while self._next_center < len(buffer) and latest - buffer[self._next_center][0] >= STABLE_HALF_WINDOW_S:
            index = self._next_center
            self._next_center += 1
            self._evaluate_center(index)
        # Ne garde que l'historique utile à la fenêtre.
        keep_from = 0
        if self._next_center < len(buffer):
            limit = buffer[self._next_center][0] - STABLE_HALF_WINDOW_S - MAX_GAP_S
            while keep_from < self._next_center and buffer[keep_from][0] < limit:
                keep_from += 1
        if keep_from > 200:
            del buffer[:keep_from]
            self._next_center -= keep_from

    def _evaluate_center(self, index: int) -> None:
        buffer = self._buffer
        center = buffer[index]
        time, speed = center[0], center[1]
        if speed is None or speed < MIN_STABLE_SPEED_KMH or index + 1 >= len(buffer):
            return
        dt = buffer[index + 1][0] - time
        if not 0.0 < dt <= MAX_GAP_S:
            return
        first = index
        while first > 0 and buffer[first - 1][0] >= time - STABLE_HALF_WINDOW_S and buffer[first - 1][1] is not None:
            first -= 1
        last = index
        while last + 1 < len(buffer) and buffer[last + 1][0] <= time + STABLE_HALF_WINDOW_S and buffer[last + 1][1] is not None:
            last += 1
        span = buffer[last][0] - buffer[first][0]
        if span < STABLE_HALF_WINDOW_S:
            return
        accel = (buffer[last][1] - buffer[first][1]) / span
        if abs(accel) > STABLE_MAX_ACCEL_KMH_S:
            return
        report = self.report
        setpoint = center[4]
        if setpoint is not None and setpoint > 0:
            error = speed - setpoint
            report.tracking_abs_sum += abs(error) * dt
            report.tracking_time_s += dt
            report.tracking_max = abs(error) if report.tracking_max is None else max(report.tracking_max, abs(error))


def analyse_samples(samples, roller_radius_m: float | None) -> TrialReport:
    return TrialAccumulator(roller_radius_m).add_all(samples).report


def trial_roller_radius(settings: dict, fallback: float | None) -> float | None:
    """Rayon du rouleau enregistré avec l'essai, sinon celui des réglages actuels."""
    value = _number((settings or {}).get("mega_settings") or {}, "R_ROULEAU_M")
    return value if value is not None and value > 0 else fallback
