"""Plages d'affichage réglées dans Paramètres, appliquées aux plages de mesure au démarrage."""

from __future__ import annotations

from math import isfinite

from communication.protocol import MEASUREMENT_LIMITS

# Plages d'origine (matériel V1), relevées à l'import, avant toute modification.
DEFAULT_MEASUREMENT_LIMITS: dict[str, tuple[float, float]] = dict(MEASUREMENT_LIMITS)


def apply_measurement_limits(limits: dict[str, tuple[float, float]]) -> None:
    """Remplace les plages de mesure AVANT de construire les pages."""
    for key, (minimum, maximum) in limits.items():
        if key not in DEFAULT_MEASUREMENT_LIMITS:
            continue
        minimum, maximum = float(minimum), float(maximum)
        if isfinite(minimum) and isfinite(maximum) and minimum < maximum:
            MEASUREMENT_LIMITS[key] = (minimum, maximum)
