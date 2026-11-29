"""Surveillance des mesures : assemblage des responsabilités spécialisées."""

from .monitoring_common import (
    EMERGENCY_UNKNOWN_TEXT,
    MEASUREMENT_FRENCH_LABELS,
    MEASUREMENT_IS_FEMININE,
    SETPOINT_ECHO_LABELS,
    duration_text,
)
from .monitoring_freshness import MonitoringFreshnessMixin, _FreshnessWatch
from .monitoring_measurements import MonitoringMeasurementsMixin
from .monitoring_protocol import MonitoringProtocolMixin


class Monitoring(
    MonitoringProtocolMixin,
    MonitoringMeasurementsMixin,
    MonitoringFreshnessMixin,
):
    """Façade de surveillance utilisée par la fenêtre principale."""


__all__ = [
    "Monitoring",
    "_FreshnessWatch",
    "EMERGENCY_UNKNOWN_TEXT",
    "MEASUREMENT_FRENCH_LABELS",
    "MEASUREMENT_IS_FEMININE",
    "SETPOINT_ECHO_LABELS",
    "duration_text",
]
