"""Format des mesures : décimales à la résolution du capteur, axes en pas ronds 1-2-5."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor, isfinite, log10

from communication.protocol import format_decimal_fr


# Decimales fixes : resolution reelle de chaque mesure.
MEASUREMENT_DECIMALS = {
    "TOR": 3,       # couplemetre : 0,001 N·m (registre MODBUS 08H = 3)
    "SPD": 1,       # couplemetre : 0,1 tr/min
    "BAT_VOLT": 1,
    "BAT_CURR": 1,
    "MOT_VOLT": 1,
    "MOT_CURR": 1,
    "TEMP": 1,
    "EFF": 1,
}

# Puissances : trois chiffres significatifs (au plus deux décimales).
AUTO_RANGE_KEYS = frozenset({"MECH_PWR", "ELEC_PWR", "BAT_PWR", "MOT_PWR"})


def measurement_decimals(key: str, value: float | None = None) -> int:
    """Nombre de decimales a afficher pour cette mesure."""
    if key in AUTO_RANGE_KEYS:
        magnitude = abs(float(value)) if value is not None and isfinite(value) else 0.0
        if magnitude < 10.0:
            return 2
        if magnitude < 100.0:
            return 1
        return 0
    return MEASUREMENT_DECIMALS.get(key, 1)


def format_number(value: float, decimals: int) -> str:
    """Virgule decimale, et jamais de « -0,000 » pour une valeur nulle."""
    rounded = round(float(value), decimals)
    if rounded == 0:
        rounded = 0.0
    return format_decimal_fr(rounded, decimals)


def format_measurement(key: str, value: float) -> str:
    """Valeur d'une mesure, avec les decimales de sa resolution."""
    return format_number(value, measurement_decimals(key, value))


# --- Échelles d'axes ---

def nice_number(value: float, round_result: bool) -> float:
    """Nombre « rond » 1, 2 ou 5 x 10^n proche de ``value`` (Heckbert)."""
    if value <= 0 or not isfinite(value):
        return 1.0
    exponent = floor(log10(value))
    fraction = value / 10 ** exponent
    if round_result:
        nice = 1 if fraction < 1.5 else 2 if fraction < 3 else 5 if fraction < 7 else 10
    else:
        nice = 1 if fraction <= 1 else 2 if fraction <= 2 else 5 if fraction <= 5 else 10
    return nice * 10 ** exponent


@dataclass(frozen=True)
class AxisScale:
    """Etendue d'un axe et son pas de graduation."""

    minimum: float
    maximum: float
    step: float
    decimals: int

    @property
    def span(self) -> float:
        """Étendue de l'axe (maximum - minimum)."""
        return self.maximum - self.minimum

    def ticks(self) -> list[list[tuple[float, str]]]:
        """Graduations principales numerotees et secondaires, pour setTicks."""
        count = int(round(self.span / self.step))
        major = [self.minimum + index * self.step for index in range(count + 1)]

        # Pas secondaire : 1 -> 5 intervalles, 2 -> 4, 5 -> 5.
        mantissa = round(self.step / 10 ** floor(log10(self.step)))
        minor_step = self.step / (4 if mantissa == 2 else 5)
        minor_count = int(round(self.span / minor_step))
        major_keys = {round(value / minor_step) for value in major}
        minor = [
            self.minimum + index * minor_step
            for index in range(minor_count + 1)
            if round((self.minimum + index * minor_step) / minor_step) not in major_keys
        ]
        return [
            [(value, format_number(value, self.decimals)) for value in major],
            [(value, "") for value in minor],
        ]


def nice_scale(low: float, high: float, target_ticks: int = 5) -> AxisScale:
    """Echelle graduee en pas ronds couvrant [low, high] (loose labels)."""
    if high <= low:
        high = low + 1.0
    span = nice_number(high - low, round_result=False)
    step = nice_number(span / (target_ticks - 1), round_result=True)
    # L'epsilon évite une graduation vide due à l'arrondi flottant.
    minimum = floor(low / step + 1e-9) * step
    maximum = ceil(high / step - 1e-9) * step
    decimals = max(0, -floor(log10(step)))
    return AxisScale(
        round(minimum, decimals + 3),
        round(maximum, decimals + 3),
        step,
        decimals,
    )


class AutoAxis:
    """Échelle automatique stable : s'élargit vite, se resserre peu, bornée à la plage."""

    SHRINK_RATIO = 0.4
    HEADROOM = 0.08

    def __init__(
        self,
        min_span: float,
        limits: tuple[float, float],
        include_zero: bool = True,
        target_ticks: int = 5,
    ) -> None:
        self.min_span = float(min_span)
        self.limits = (float(limits[0]), float(limits[1]))
        self.include_zero = include_zero
        self.target_ticks = target_ticks
        self.scale = self._scale_for(0.0, 0.0)

    def reset(self) -> None:
        """Revient à l'échelle initiale, autour de zéro."""
        self.scale = self._scale_for(0.0, 0.0)

    def update(self, values) -> bool:
        """Adapte l'echelle aux valeurs visibles ; True si elle a change."""
        finite = [float(value) for value in values if isfinite(value)]
        if not finite:
            return False

        low = max(self.limits[0], min(self.limits[1], min(finite)))
        high = max(self.limits[0], min(self.limits[1], max(finite)))
        target = self._scale_for(low, high)
        current = self.scale

        outside = low < current.minimum or high > current.maximum
        too_loose = target.span < self.SHRINK_RATIO * current.span
        if (outside or too_loose) and target != current:
            self.scale = target
            return True
        return False

    def _scale_for(self, low: float, high: float) -> AxisScale:
        """Échelle graduée couvrant [low, high] : marge, étendue minimale et limites."""
        low = max(self.limits[0], min(self.limits[1], low))
        high = max(self.limits[0], min(self.limits[1], high))
        if self.include_zero and self.limits[0] <= 0 <= self.limits[1]:
            low = min(low, 0.0)
            high = max(high, 0.0)

        padding = (high - low) * self.HEADROOM
        if low < 0:
            low -= padding
        if high > 0:
            high += padding

        missing = self.min_span - (high - low)
        if missing > 0:
            if low >= 0:
                high = low + self.min_span
            elif high <= 0:
                low = high - self.min_span
            else:
                low -= missing / 2
                high += missing / 2

        scale = nice_scale(low, high, self.target_ticks)
        minimum = max(scale.minimum, self.limits[0])
        maximum = min(scale.maximum, self.limits[1])
        if maximum <= minimum:
            minimum, maximum = self.limits
        if (minimum, maximum) != (scale.minimum, scale.maximum):
            scale = AxisScale(minimum, maximum, scale.step, scale.decimals)
        return scale


def nice_axis_steps(minimum: float, maximum: float) -> tuple[float, float]:
    """Pas de graduation (principal, secondaire) lisibles pour une plage quelconque.

    3 à 6 graduations principales sur un pas « rond » (1, 2 ou 5 × 10^n), et un
    pas secondaire cinq (ou quatre) fois plus fin.
    """
    span = float(maximum) - float(minimum)
    if not isfinite(span) or span <= 0:
        return 1.0, 0.2
    magnitude = 10.0 ** floor(log10(span / 4.0))
    for factor in (1.0, 2.0, 5.0, 10.0):
        major = factor * magnitude
        if span / major <= 6.0:
            break
    minor = major / (4.0 if factor == 2.0 else 5.0)
    return major, minor
