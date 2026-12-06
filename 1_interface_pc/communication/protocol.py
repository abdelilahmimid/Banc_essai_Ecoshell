"""Protocole série PC ↔ carte : trames texte, commandes et grandeurs dérivées.

Trame de mesures acceptée (une ligne, terminée par un saut de ligne) :
    DATA;CLE=valeur;CLE=valeur;...
ou un objet JSON sur une ligne. Toute autre ligne (debug, texte libre) n'est
jamais lue comme une mesure : l'interface la signale au Journal et l'ignore.
"""

from __future__ import annotations

import json
import re
from math import isfinite, pi
from typing import Any
from unicodedata import combining, normalize


ParsedValue = float | str

COMMAND_PING = "PING"
COMMAND_VERSION = "VERSION"
COMMAND_START = "START"
COMMAND_PAUSE = "PAUSE"
COMMAND_STOP = "STOP"
COMMAND_RESET = "RESET"
COMMAND_SET_SPEED = "SET_SPEED"
COMMAND_SET_SLOPE = "SET_SLOPE"

MAX_SPEED_KMH = 30
MAX_SLOPE_PERCENT = 6
# Pas des consignes : 0,5 km/h et 0,1 % (la pente tenable peut être inférieure à 1 %).
SPEED_STEP_KMH = 0.5
SLOPE_STEP_PERCENT = 0.1

# Rendement calculé seulement au-dessus de cette puissance électrique : en dessous,
# le bruit des mesures domine (ex. 0,2 W / 1 W affiché 20 % alors que rien ne tourne).
EFFICIENCY_MIN_ELECTRICAL_POWER_W = 5.0

# Température : une seule référence, la consigne de ventilation envoyée à la Mega
# (T_CRITIQUE, Paramètres). Au-dessus de la plage d'affichage TEMP : alarme rouge.

MEASUREMENT_KEYS = {
    "TOR",
    "SPD",
    "BAT_VOLT",
    "BAT_CURR",
    "MOT_VOLT",
    "MOT_CURR",
    "TEMP",
    "ELEC_PWR",
    "MECH_PWR",
    "EFF",
}

# Plages de mesure, partagées par le décodage, les cartes et les graphes.
MEASUREMENT_LIMITS: dict[str, tuple[float, float]] = {
    # Couplemetre de 5 N·m : au-dela de sa pleine echelle, la mesure sature.
    "TOR": (-5.0, 5.0),
    # 995 tr/min à 30 km/h (arbre 1) : 1200 laisse 20 % de marge.
    "SPD": (0.0, 1200.0),
    "BAT_VOLT": (0.0, 50.0),
    "BAT_CURR": (0.0, 10.0),
    "MOT_VOLT": (0.0, 36.0),
    "MOT_CURR": (0.0, 7.07),
    "TEMP": (0.0, 120.0),
    "ELEC_PWR": (0.0, 600.0),
    "MECH_PWR": (0.0, 1000.0),
    "EFF": (0.0, 100.0),
}

# Plages du matériel, pour les alarmes « hors plage » : fixes, elles ne suivent PAS les
# plages d'affichage réglées dans Paramètres (une plage de graphe n'est pas un seuil).
# Courant moteur : jusqu'au maxi de I_MOT_MAX (20 A), pas les 7,07 A de l'affichage.
HARDWARE_LIMITS: dict[str, tuple[float, float]] = {
    **MEASUREMENT_LIMITS,
    "MOT_CURR": (0.0, 20.0),
}

# Libellé long de chaque grandeur : le seul nom affiché à l'opérateur.
MEASUREMENT_LABELS = {
    "TOR": "Couple",
    "SPD": "Vitesse",
    "BAT_VOLT": "Tension batterie",
    "BAT_CURR": "Courant batterie",
    "MOT_VOLT": "Tension moteur",
    "MOT_CURR": "Courant moteur",
    "TEMP": "Température",
    "ELEC_PWR": "Puissance électrique",
    "MECH_PWR": "Puissance mécanique",
    "EFF": "Rendement",
}

# Libellés courts pour les légendes, en-têtes de colonnes et infobulles.
MEASUREMENT_SHORT_LABELS = {
    "TOR": "Couple",
    "SPD": "Vitesse",
    "BAT_VOLT": "U bat",
    "BAT_CURR": "I bat",
    "MOT_VOLT": "U mot",
    "MOT_CURR": "I mot",
    "TEMP": "Température",
    "ELEC_PWR": "P élec",
    "MECH_PWR": "P méca",
    "EFF": "Rendement",
}

# Unités affichées partout (cartes, graphes, infobulles, messages).
MEASUREMENT_UNITS = {
    "TOR": "N·m",
    "SPD": "tr/min",
    "BAT_VOLT": "V",
    "BAT_CURR": "A",
    "MOT_VOLT": "V",
    "MOT_CURR": "A",
    "TEMP": "°C",
    "ELEC_PWR": "W",
    "MECH_PWR": "W",
    "EFF": "%",
}

BINARY_STATE_KEYS = {"EMERGENCY", "FAN_IN", "FAN_OUT", "BRAKE_CONTACT", "VENT"}

# True si les deux ventilateurs partagent le net VENT (carte V1) : une seule pastille.
FANS_SHARE_ONE_SIGNAL = False

FAN_KEYS = ("FAN_IN",) if FANS_SHARE_ONE_SIGNAL else ("FAN_IN", "FAN_OUT")

FAN_LABELS = {
    "FAN_IN": "Ventilation" if FANS_SHARE_ONE_SIGNAL else "Ventilateur 1",
    "FAN_OUT": "Ventilateur 2",
}

FAN_MESSAGE_KEYS = {"FAN_IN": "fan_in", "FAN_OUT": "fan_out"}

# Accord grammatical : « ventilation inconnue » ou « ventilateur inconnu ».
FAN_UNKNOWN_SUFFIX = "inconnue" if FANS_SHARE_ONE_SIGNAL else "inconnu"


def fan_unknown_text(fan_key: str) -> str:
    return f"{FAN_LABELS[fan_key]} : {FAN_UNKNOWN_SUFFIX}"


# États texte publiés par la carte dans les trames de mesures.
TEXT_STATE_KEYS = {"STATUS", "LINK_RS485", "LINK_SPI", "FAULTS", "REG_LIM", "BRAKE_MODE"}

ELECTRICAL_POWER_PAIRS = (
    ("BAT_VOLT", "BAT_CURR"),
    ("MOT_VOLT", "MOT_CURR"),
)

CSV_KEY_TO_COLUMN = {
    "TOR": "torque",
    "SPD": "speed",
    "BAT_VOLT": "bat_volt",
    "BAT_CURR": "bat_curr",
    "MOT_VOLT": "mot_volt",
    "MOT_CURR": "mot_curr",
    "TEMP": "temp",
    "ELEC_PWR": "elec_power",
    "MECH_PWR": "mech_power",
    "EFF": "efficiency",
}

KEY_ALIASES = {
    "TOR": "TOR",
    "TORQUE": "TOR",
    "COUPLE": "TOR",
    "SIGOUT": "TOR",
    "COUPLEMETRE": "TOR",
    "DYN200": "TOR",
    "SPD": "SPD",
    "SPEED": "SPD",
    "VITESSE": "SPD",
    "RPM": "SPD",
    "RPMPLUS": "SPD",
    "BATVOLT": "BAT_VOLT",
    "BATV": "BAT_VOLT",
    "BATVOLTAGE": "BAT_VOLT",
    "VBAT": "BAT_VOLT",
    "BATCURR": "BAT_CURR",
    "BATCURRENT": "BAT_CURR",
    "BATA": "BAT_CURR",
    "IBAT": "BAT_CURR",
    "MOTVOLT": "MOT_VOLT",
    "MOTV": "MOT_VOLT",
    "MOTORVOLT": "MOT_VOLT",
    "VMOT": "MOT_VOLT",
    "MOTCURR": "MOT_CURR",
    "MOTA": "MOT_CURR",
    "MOTORCURRENT": "MOT_CURR",
    "IMOT": "MOT_CURR",
    "TEMP": "TEMP",
    "TEMPERATURE": "TEMP",
    "ELECPWR": "ELEC_PWR",
    "ELECPOWER": "ELEC_PWR",
    "PUISSANCEELEC": "ELEC_PWR",
    "MECHPWR": "MECH_PWR",
    "MECHPOWER": "MECH_PWR",
    "PUISSANCEMECH": "MECH_PWR",
    "WHEELPWR": "MECH_PWR",
    "WHEELPOWER": "MECH_PWR",
    "EFF": "EFF",
    "EFFICIENCY": "EFF",
    "RENDEMENT": "EFF",
    "EMERGENCY": "EMERGENCY",
    "ARRETURGENCE": "EMERGENCY",
    "ARRETDURGENCE": "EMERGENCY",
    "STOPURGENCE": "EMERGENCY",
    "FANIN": "FAN_IN",
    "VENTIN": "FAN_IN",
    "VENTILATEURENTREE": "FAN_IN",
    "FAN1": "FAN_IN",
    "FANOUT": "FAN_OUT",
    "VENTOUT": "FAN_OUT",
    "VENTILATEURSORTIE": "FAN_OUT",
    "FAN2": "FAN_OUT",
    "PWM": "PWM",
    "BRAKEPWM": "BRAKE_PWM",
    "PWMFREIN": "BRAKE_PWM",
    "FREINPWM": "BRAKE_PWM",
    "PWMACK": "BRAKE_PWM_ACK",
    "BRAKEPWMACK": "BRAKE_PWM_ACK",
    "ACKPWM": "BRAKE_PWM_ACK",
    "BRAKECONTACT": "BRAKE_CONTACT",
    "CONTACTFREIN": "BRAKE_CONTACT",
    "FREINCONTACT": "BRAKE_CONTACT",
    "VENT": "VENT",
    "VENTILATION": "VENT",
    "RS485": "LINK_RS485",
    "LINKRS485": "LINK_RS485",
    "SPI": "LINK_SPI",
    "LINKSPI": "LINK_SPI",
    "FAULTS": "FAULTS",
    "FAULT": "FAULTS",
    "DEFAUTS": "FAULTS",
    "DEFAUT": "FAULTS",
    "SEQ": "SEQ",
    "SEQUENCE": "SEQ",
    "TMS": "T_MS",
    "BRAKETORQUE": "BRAKE_TORQUE",
    "TORQUEBRAKE": "BRAKE_TORQUE",
    "COUPLEFREIN": "BRAKE_TORQUE",
    "FREINTORQUE": "BRAKE_TORQUE",
    "SLOPE": "SLOPE",
    "PENTE": "SLOPE",
    "SPEEDSETPOINT": "SPEED_SETPOINT",
    "CONSIGNEVITESSE": "SPEED_SETPOINT",
    # Régulateur de vitesse : consigne en rampe (km/h) et rapport cyclique D (‰).
    "VRAMP": "V_RAMP",
    "DUTY": "DUTY",
    # Firmware 1.2+ : vitesse véhicule, termes du régulateur PI et limite active.
    "VKMH": "V_KMH",
    "UFF": "U_FF",
    "UKP": "U_KP",
    "UKI": "U_KI",
    "UCMD": "U_CMD",
    "REGLIM": "REG_LIM",
    # Firmware 1.4 : courant visé dans la bobine, correction et mode du frein à hystérésis.
    "BRAKEI": "BRAKE_I",
    "BRAKECORR": "BRAKE_CORR",
    "BRAKEMODE": "BRAKE_MODE",
    "STATUS": "STATUS",
    "ETAT": "STATUS",
}

# Clés connues des trames, lues ailleurs que dans les mesures : jamais signalées inconnues.
HANDLED_ELSEWHERE_KEYS = {"FANMODE"}

DATA_PREFIX = "DATA;"

ON_VALUES = {"1", "ON", "TRUE", "HIGH", "ACTIVE", "ACTIF", "ACTIVATED"}
OFF_VALUES = {"0", "OFF", "FALSE", "LOW", "INACTIVE", "INACTIF", "ARRET", "STOP"}


def measurement_title(key: str) -> str:
    """Retourne le libellé complet, ex. « Couple (N·m) » : seul point d'entrée des titres."""
    label = MEASUREMENT_LABELS.get(key, key)
    unit = MEASUREMENT_UNITS.get(key)
    return f"{label} ({unit})" if unit else label


def format_set_speed_command(speed_kmh: float) -> str:
    speed = clamp_step(speed_kmh, 0.0, MAX_SPEED_KMH, SPEED_STEP_KMH)
    return f"{COMMAND_SET_SPEED}:{format_setpoint(speed)}"


def format_set_slope_command(slope_percent: float) -> str:
    slope = clamp_step(slope_percent, 0.0, MAX_SLOPE_PERCENT, SLOPE_STEP_PERCENT)
    return f"{COMMAND_SET_SLOPE}:{format_setpoint(slope)}"


def clamp_step(value: float, minimum: float, maximum: float, step: float) -> float:
    """Borne une consigne et l'arrondit au pas (0,5 km/h, 0,1 %)."""
    bounded = max(float(minimum), min(float(maximum), float(value)))
    return round(round(bounded / step) * step, 3)


def format_setpoint(value: float) -> str:
    """« 20 » pour une valeur entière (comme avant), « 0.5 » sinon : point décimal pour la carte."""
    value = round(float(value), 3)
    if value == int(value):
        return str(int(value))
    return f"{value:.3f}".rstrip("0").rstrip(".")


def clamp_int(value: int | float, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, round(float(value))))


def is_data_line(line: str | None) -> bool:
    """Vrai pour une trame de mesures : « DATA;... » ou objet JSON."""
    if not line:
        return False
    stripped = line.strip()
    return stripped.upper().startswith(DATA_PREFIX) or stripped.startswith("{")


def parse_data_line(line: str | None) -> tuple[dict[str, ParsedValue], list[str]]:
    """Décode une trame de mesures : (valeurs par clé canonique, clés inconnues).

    Une ligne qui n'est pas une trame (debug « Speed: 12 », texte libre) rend
    ({}, []) : elle ne peut jamais devenir une mesure.
    """
    if not is_data_line(line):
        return {}, []

    stripped = line.strip()
    unknown: list[str] = []
    if stripped.startswith("{"):
        return _parse_json_line(stripped, unknown), unknown
    return _parse_key_value_line(stripped[len(DATA_PREFIX):], unknown), unknown


def numeric_measurements(data: dict[str, Any]) -> dict[str, float]:
    """Garde uniquement les mesures numeriques exploitables par les graphes."""
    result: dict[str, float] = {}
    for key, value in data.items():
        if key not in MEASUREMENT_KEYS:
            continue

        converted = to_float(value)
        if converted is not None and isfinite(converted):
            result[key] = converted

    return result


def measurement_range_violations(
    measurements: dict[str, float],
) -> dict[str, tuple[float, float, float]]:
    """Retourne les mesures situées hors de leur plage matérielle (HARDWARE_LIMITS)."""
    violations: dict[str, tuple[float, float, float]] = {}
    for key, value in measurements.items():
        limits = HARDWARE_LIMITS.get(key)
        if limits is None:
            continue

        minimum, maximum = limits
        numeric_value = float(value)
        if not isfinite(numeric_value) or not minimum <= numeric_value <= maximum:
            violations[key] = (numeric_value, minimum, maximum)

    return violations


def bounded_measurement_value(key: str, value: float) -> float:
    """Borne seulement la représentation graphique, jamais la donnée brute."""
    limits = MEASUREMENT_LIMITS.get(key)
    if limits is None:
        return float(value)

    minimum, maximum = limits
    numeric_value = float(value)
    if not isfinite(numeric_value):
        return minimum
    return max(minimum, min(maximum, numeric_value))


def complete_derived_measurements(measurements: dict[str, float]) -> dict[str, float]:
    """Ajoute puissances et rendement sans melanger les paires electriques."""
    result = measurements.copy()

    published_power = to_float(result.get("MECH_PWR"))
    if published_power is not None:
        result["MECH_PWR"] = abs(published_power)

    torque = to_float(result.get("TOR"))
    speed_rpm = to_float(result.get("SPD"))
    if "MECH_PWR" not in result and torque is not None and speed_rpm is not None:
        # Puissance absorbée par le banc : toujours positive. Le signe du couple ne
        # dépend que du sens de montage du DYN-200 (et de son zéro, ±0,05 N·m à vide).
        power = abs(torque) * abs(speed_rpm) * 2.0 * pi / 60.0
        if isfinite(power):
            result["MECH_PWR"] = power

    if "ELEC_PWR" not in result:
        motor_current = to_float(result.get("MOT_CURR"))
        for voltage_key, current_key in ELECTRICAL_POWER_PAIRS:
            voltage = to_float(result.get(voltage_key))
            current = to_float(result.get(current_key))
            # Carte du véhicule en mode banc : courant batterie toujours publié à 0 (pas mesuré).
            # S'il vaut 0 alors que le moteur tire du courant, on passe au couple U, I moteur.
            if current_key == "BAT_CURR" and current == 0.0 and motor_current:
                continue
            if voltage is not None and current is not None:
                power = voltage * current
                if isfinite(power):
                    result["ELEC_PWR"] = power
                    break

    electrical_power = to_float(result.get("ELEC_PWR"))
    mechanical_power = to_float(result.get("MECH_PWR"))
    if (
        "EFF" not in result
        and electrical_power is not None
        and mechanical_power is not None
        and electrical_power >= EFFICIENCY_MIN_ELECTRICAL_POWER_W
    ):
        result["EFF"] = max(0.0, min(100.0, mechanical_power / electrical_power * 100.0))

    return result


def to_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        converted = (
            float(value) if isinstance(value, int | float)
            else float(str(value).strip().replace(",", "."))
        )
    except (ValueError, OverflowError):
        return None
    return converted if isfinite(converted) else None


def format_decimal_fr(value: float, decimals: int) -> str:
    """Formate un nombre à décimales fixes avec la virgule décimale française."""
    if decimals <= 0:
        return f"{value:.0f}"
    return f"{value:.{decimals}f}".replace(".", ",")


def to_binary_state(value: Any) -> int | None:
    if value is None:
        return None

    # JSON et le parseur de trames représentent aussi les états par 0.0 / 1.0.
    # Seules ces deux valeurs exactes sont valables, pas un arrondi de la mesure.
    if isinstance(value, (int, float)):
        return int(value) if value in (0, 1) else None

    text = str(value).strip().upper()
    if text in ON_VALUES:
        return 1
    if text in OFF_VALUES:
        return 0
    return None


def _parse_json_line(line: str, unknown: list[str]) -> dict[str, ParsedValue]:
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return {}

    if not isinstance(payload, dict):
        return {}

    result: dict[str, ParsedValue] = {}
    for key, value in payload.items():
        _add_converted_value(result, str(key), value, unknown)

    return result


def _parse_key_value_line(text: str, unknown: list[str]) -> dict[str, ParsedValue]:
    """Champs « CLE=valeur » séparés par « ; » (préfixe DATA; déjà retiré)."""
    result: dict[str, ParsedValue] = {}
    for part in re.split(r"\s*;\s*", text.strip()):
        if not part:
            continue

        if "=" in part:
            raw_key, raw_value = part.split("=", 1)
        elif ":" in part:
            raw_key, raw_value = part.split(":", 1)
        else:
            unknown.append(part[:24])
            continue

        _add_converted_value(result, raw_key, raw_value, unknown)

    return result


def _add_converted_value(
    result: dict[str, ParsedValue],
    raw_key: str,
    raw_value: Any,
    unknown: list[str] | None = None,
) -> None:
    canonical_key = _canonical_key(raw_key)
    if canonical_key is None:
        if unknown is not None:
            lookup = _lookup_name(raw_key)
            if lookup not in HANDLED_ELSEWHERE_KEYS:
                unknown.append(raw_key.strip()[:24])
        return

    converted = _convert_value(canonical_key, raw_value)
    if converted is None:
        return

    result[canonical_key] = converted


# Cache des noms de clés déjà normalisés (mêmes ~15 clés à chaque trame).
_CANONICAL_KEY_CACHE: dict[str, str | None] = {}


def _canonical_key(raw_key: str) -> str | None:
    if raw_key in _CANONICAL_KEY_CACHE:
        return _CANONICAL_KEY_CACHE[raw_key]

    canonical = KEY_ALIASES.get(_lookup_name(raw_key))
    # Borne le cache : un flux corrompu ne doit pas le faire grossir sans fin.
    if len(_CANONICAL_KEY_CACHE) < 512:
        _CANONICAL_KEY_CACHE[raw_key] = canonical
    return canonical


def _lookup_name(raw_key: str) -> str:
    """« Bat_Volt » → « BATVOLT » : sans accents, sans séparateurs, en majuscules."""
    decomposed = normalize("NFKD", str(raw_key))
    without_accents = "".join(char for char in decomposed if not combining(char))
    return re.sub(r"[^A-Za-z0-9]", "", without_accents).upper()


def _convert_value(key: str, value: Any) -> ParsedValue | None:
    if key in BINARY_STATE_KEYS:
        binary = to_binary_state(value)
        return float(binary) if binary is not None else None

    if key in TEXT_STATE_KEYS:
        text = str(value).strip()
        return text if text else None

    return to_float(value)
