"""Réglages persistants (config/settings.json) ; valeurs par défaut du Calcul.xlsx."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from math import isfinite
from pathlib import Path

from communication.mega_config import MEGA_PARAMETERS
from configuration.paths import data_directory
from storage.json_file import write_json

SETTINGS_PATH = data_directory() / "config" / "settings.json"

# Débits fiables sur l'ATmega2560 (instable au-delà de 115200 bauds).
SUPPORTED_BAUDRATES = (9600, 19200, 38400, 57600, 115200)

# Pesanteur, la même que dans le firmware (config.h).
GRAVITY = 9.81


# Historique des réglages, rangé à côté de settings.json.
HISTORY_FILE_NAME = "settings_history.json"
HISTORY_MAX_ENTRIES = 200


@dataclass
class BenchSettings:
    """Constantes du banc (Calcul.xlsx), envoyées aussi à la Mega (R_ROULEAU_M, I_COURROIE)."""

    # Rouleau D=160 mm : 0,080 m (le Calcul.xlsx disait 0,078 m, corrigé le 07/12/2026).
    roller_radius_m: float = 0.080   # rouleau D=160 mm (manuel de maintenance, code testé au labo)
    # Feuille « Frein_électromagnetique » : rapport de transmission k = 4 (arbre 1 / arbre 2).
    transmission_ratio: float = 4.0


@dataclass
class LinkSettings:
    """Liaison série et délais de fraîcheur par source."""

    default_port: str = ""
    baudrate: int = 115200
    # Au-delà de ce silence, la liaison PC / carte est déclarée muette.
    link_silence_seconds: float = 5.0
    # Le couplemètre publie 25 fois par seconde : 500 ms de silence = anomalie.
    torque_silence_seconds: float = 0.5
    # Le prototype répond toutes les 100 ms sur le bus RS-485.
    proto_silence_seconds: float = 1.0


@dataclass
class ThresholdSettings:
    """Seuils d'alerte pour l'opérateur, distincts des plages de mesure matérielles."""

    # Écart consigne/couple mesuré au-delà duquel la boucle de freinage décroche.
    brake_torque_gap_nm: float = 0.15


@dataclass
class RecordingSettings:
    """Enregistrement et rythme d'affichage."""

    csv_directory: str = ""
    filename_pattern: str = "essai_%Y-%m-%d_%H-%M-%S"
    # Fenêtre glissante partagée avec Supervision, restaurée au démarrage.
    graph_window_seconds: float = 60.0
    # Rafraîchissement de l'affichage (la carte ne publie pas plus vite que 100 ms).
    display_refresh_ms: int = 200


@dataclass
class MegaSettings:
    """Réglages envoyés à la Mega (SET_CFG) ; bornes dans communication/mega_config.py."""

    # Prototype
    masse_kg: float = 115.0
    r_roue_m: float = 0.254
    i_pignons: float = 8.25
    k_moteur: float = 0.0604
    r_moteur: float = 0.344
    # Frein à hystérésis
    k_frein: float = 3.75
    r_bobine: float = 64.0
    u_frein: float = 24.0
    # Ventilateurs : consigne de mise en marche (clé T_CRITIQUE du firmware, 10 à 95 °C)
    t_ventilation_c: float = 90.0
    # Régulation de vitesse (mode expert)
    kp: float = 1.97
    ki: float = 0.272
    rampe_cons: float = 1.0
    rampe_d_cycle: float = 0.02
    # Plages des cartes (maxi réglés, jamais au-dessus du maxi matériel)
    v_max: float = 30.0
    p_max: float = 6.0
    u_mot_max: float = 36.0
    i_mot_max: float = 20.0
    d_max: float = 0.95
    alpha_max: float = 0.95


@dataclass
class DisplaySettings:
    """Apparence de l'interface."""

    # « dark » (foncé) ou « light » (clair), changé en direct (Paramètres > Affichage).
    theme: str = "dark"
    # « fr » (français) ou « en » (anglais), changé en direct (Paramètres > Affichage).
    language: str = "fr"


# Grandeur → préfixe des champs « <préfixe>_min » / « <préfixe>_max » de RangeSettings.
RANGE_FIELD_BY_KEY = {
    "BAT_VOLT": "bat_volt",
    "BAT_CURR": "bat_curr",
    "MOT_VOLT": "mot_volt",
    "MOT_CURR": "mot_curr",
    "TOR": "tor",
    "SPD": "spd",
    "TEMP": "temp",
    "ELEC_PWR": "elec_pwr",
    "MECH_PWR": "mech_pwr",
    "EFF": "eff",
}


@dataclass
class RangeSettings:
    """Plages d'affichage des cartes et des graphes (mêmes valeurs par défaut que le protocole)."""

    bat_volt_min: float = 0.0
    bat_volt_max: float = 50.0
    bat_curr_min: float = 0.0
    bat_curr_max: float = 10.0
    mot_volt_min: float = 0.0
    mot_volt_max: float = 36.0
    mot_curr_min: float = 0.0
    mot_curr_max: float = 7.07
    tor_min: float = -5.0
    tor_max: float = 5.0
    spd_min: float = 0.0
    spd_max: float = 1200.0
    temp_min: float = 0.0
    temp_max: float = 120.0
    elec_pwr_min: float = 0.0
    elec_pwr_max: float = 600.0
    mech_pwr_min: float = 0.0
    mech_pwr_max: float = 1000.0
    eff_min: float = 0.0
    eff_max: float = 100.0


@dataclass
class Settings:
    """Ensemble des réglages, regroupés par section et sauvegardés en JSON."""
    bench: BenchSettings = field(default_factory=BenchSettings)
    link: LinkSettings = field(default_factory=LinkSettings)
    thresholds: ThresholdSettings = field(default_factory=ThresholdSettings)
    recording: RecordingSettings = field(default_factory=RecordingSettings)
    mega: MegaSettings = field(default_factory=MegaSettings)
    display: DisplaySettings = field(default_factory=DisplaySettings)
    ranges: RangeSettings = field(default_factory=RangeSettings)

    def measurement_limits(self) -> dict[str, tuple[float, float]]:
        """Plages d'affichage par grandeur ; une plage vide ou inversée reprend la plage par défaut."""
        defaults = RangeSettings()
        limits = {}
        for key, name in RANGE_FIELD_BY_KEY.items():
            minimum = float(getattr(self.ranges, f"{name}_min"))
            maximum = float(getattr(self.ranges, f"{name}_max"))
            if not (isfinite(minimum) and isfinite(maximum) and minimum < maximum):
                minimum = float(getattr(defaults, f"{name}_min"))
                maximum = float(getattr(defaults, f"{name}_max"))
            limits[key] = (minimum, maximum)
        return limits

    def speed_kmh_from_rpm(self, rpm: float) -> float:
        """Vitesse linéaire du rouleau, en km/h, depuis sa vitesse de rotation."""
        return rpm * 2.0 * 3.141592653589793 * self.bench.roller_radius_m * 3.6 / 60.0

    def dyn200_torque_per_percent(self) -> float:
        """Couple attendu au DYN-200 (arbre 1) par % de pente : m × g / 100 × r_rouleau."""
        return self.mega.masse_kg * GRAVITY / 100.0 * self.bench.roller_radius_m

    def brake_torque_setpoint_nm(self, slope_percent: float) -> float:
        """Consigne du frein à hystérésis (arbre 2) pour une pente : couple DYN-200 / courroie."""
        return (
            self.dyn200_torque_per_percent()
            / self.bench.transmission_ratio
            * float(slope_percent)
        )

    def to_dict(self) -> dict:
        """Convertit les réglages en dictionnaire prêt pour le JSON."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        """Reconstruit les réglages ; clés inconnues ignorées, champs manquants par défaut."""
        settings = cls()
        for section in fields(cls):
            values = data.get(section.name)
            if not isinstance(values, dict):
                continue

            target = getattr(settings, section.name)
            for item in fields(target):
                if item.name not in values:
                    continue

                raw = values[item.name]
                # Type attendu = type de la valeur par défaut (annotations différées).
                expected = type(getattr(target, item.name))
                try:
                    converted = raw if isinstance(raw, expected) else expected(raw)
                    if expected in (int, float) and not isfinite(converted):
                        continue
                    setattr(
                        target,
                        item.name,
                        converted,
                    )
                except (TypeError, ValueError, OverflowError):
                    # Valeur illisible : on garde la valeur par défaut.
                    continue

        # Pente maxi en % entier (SET_SLOPE n'envoie que des entiers) : 2,5 devient 2.
        settings.mega.p_max = float(int(settings.mega.p_max))

        # Hors des bornes : valeur par défaut, et la raison est gardée pour le Journal.
        settings.load_warnings = _reject_out_of_bounds(settings)
        return settings


# Bornes des réglages du PC (les réglages de la Mega suivent MEGA_PARAMETERS).
PC_BOUNDS: dict[str, tuple[float, float]] = {
    "link.link_silence_seconds": (0.5, 60.0),
    "link.torque_silence_seconds": (0.1, 10.0),
    "link.proto_silence_seconds": (0.1, 10.0),
    "thresholds.brake_torque_gap_nm": (0.01, 5.0),
    "recording.graph_window_seconds": (5.0, 3600.0),
    "recording.display_refresh_ms": (20, 2000),
}


def _reject_out_of_bounds(settings: Settings) -> list[str]:
    """Remet la valeur par défaut d'un réglage hors bornes ; rend les avertissements.

    Exemple : un rapport de courroie à 0 dans settings.json ferait diviser par zéro.
    """
    bounds = {parameter.path: (parameter.minimum, parameter.maximum)
              for parameter in MEGA_PARAMETERS}
    bounds.update(PC_BOUNDS)
    defaults = Settings()
    warnings = []
    for path, (minimum, maximum) in bounds.items():
        section, name = path.split(".")
        value = getattr(getattr(settings, section), name)
        if minimum <= value <= maximum:
            continue
        default = getattr(getattr(defaults, section), name)
        setattr(getattr(settings, section), name, default)
        warnings.append(
            f"settings.json : {path} = {value:g} hors des bornes "
            f"({minimum:g} à {maximum:g}), valeur par défaut {default:g} reprise"
        )
    if settings.link.baudrate not in SUPPORTED_BAUDRATES:
        warnings.append(
            f"settings.json : débit {settings.link.baudrate} bauds non pris en charge, "
            "115200 repris"
        )
        settings.link.baudrate = 115200
    return warnings


def load_settings(path: Path | None = None) -> Settings:
    """Charge le JSON ; valeurs par défaut si le fichier est absent ou illisible."""
    target = Path(path) if path is not None else SETTINGS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return Settings()

    if not isinstance(data, dict):
        return Settings()

    return Settings.from_dict(data)


def save_settings(settings: Settings, path: Path | None = None) -> bool:
    """Écrit les réglages en JSON ; retourne False si l'écriture échoue."""
    target = Path(path) if path is not None else SETTINGS_PATH
    try:
        write_json(target, settings.to_dict())
    except (OSError, TypeError, ValueError):
        return False

    return True


def history_path(settings_path: Path | None = None) -> Path:
    """Fichier d'historique des réglages, à côté de settings.json."""
    target = Path(settings_path) if settings_path is not None else SETTINGS_PATH
    return target.parent / HISTORY_FILE_NAME


def load_history(path: Path) -> list[dict]:
    """Entrées de l'historique, plus récente en dernier ; liste vide si illisible."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    return [entry for entry in data if isinstance(entry, dict)] if isinstance(data, list) else []


def append_history(path: Path, entry: dict) -> bool:
    """Ajoute une entrée (date, changements, envoi à la Mega) ; garde les 200 dernières."""
    entries = load_history(path)
    entries.append(entry)
    try:
        write_json(Path(path), entries[-HISTORY_MAX_ENTRIES:])
    except (OSError, TypeError, ValueError):
        return False
    return True
