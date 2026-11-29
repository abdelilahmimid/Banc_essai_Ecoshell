"""Constantes partagées par la surveillance."""

from communication.protocol import MEASUREMENT_LABELS

MEASUREMENT_IS_FEMININE = {
    "TOR": False,
    "SPD": True,
    "BAT_VOLT": True,
    "BAT_CURR": False,
    "MOT_VOLT": True,
    "MOT_CURR": False,
    "TEMP": True,
    "ELEC_PWR": True,
    "MECH_PWR": True,
    "EFF": False,
}

MEASUREMENT_FRENCH_LABELS = {
    key: (MEASUREMENT_LABELS[key], MEASUREMENT_IS_FEMININE[key])
    for key in MEASUREMENT_IS_FEMININE
}


def duration_text(seconds: float) -> str:
    """Durée d'un silence : « 500 ms » sous la seconde, sinon « 1,5 s » ou « 5 s »."""
    seconds = float(seconds)
    if seconds < 1.0:
        return f"{seconds * 1000:.0f} ms"
    return f"{seconds:g}".replace(".", ",") + " s"


EMERGENCY_UNKNOWN_TEXT = "Frein mécanique : inconnu"

SETPOINT_ECHO_LABELS = {
    "SPEED_SETPOINT": ("consigne de vitesse", "km/h"),
    "SLOPE": ("consigne de pente", "%"),
}
