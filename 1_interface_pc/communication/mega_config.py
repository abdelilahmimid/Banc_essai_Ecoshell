"""Réglages de la Mega : liste, commandes SET_CFG / GET_CFG et envoi pas à pas."""

from __future__ import annotations

import time
from dataclasses import dataclass
from math import isfinite
from typing import Callable


@dataclass(frozen=True)
class MegaParameter:
    """Un réglage de la Mega : clé de SET_CFG, champ dans settings.json, bornes du firmware."""

    key: str            # clé de la commande SET_CFG (firmware parametres.cpp)
    path: str           # « section.champ » dans les réglages de l'interface
    label: str
    unit: str
    minimum: float      # bornes acceptées par la Mega (le maxi est le maxi matériel)
    maximum: float
    decimals: int
    step: float
    group: str


# Même ordre et mêmes bornes que la table REGLAGES de parametres.cpp du firmware.
MEGA_PARAMETERS: tuple[MegaParameter, ...] = (
    MegaParameter("MASSE_KG", "mega.masse_kg", "Masse véhicule + pilote", "kg", 40.0, 250.0, 1, 1.0, "prototype"),
    MegaParameter("R_ROUE_M", "mega.r_roue_m", "Rayon de la roue", "m", 0.10, 0.40, 3, 0.001, "prototype"),
    MegaParameter("I_PIGNONS", "mega.i_pignons", "Rapport des pignons", ":1", 1.0, 30.0, 2, 0.05, "prototype"),
    MegaParameter("K_MOTEUR", "mega.k_moteur", "Constante du moteur", "N·m/A", 0.005, 0.5, 4, 0.0001, "prototype"),
    MegaParameter("R_MOTEUR", "mega.r_moteur", "Résistance moteur + carte", "Ω", 0.01, 5.0, 3, 0.001, "prototype"),
    MegaParameter("R_ROULEAU_M", "bench.roller_radius_m", "Rayon du rouleau", "m", 0.03, 0.15, 3, 0.001, "bench"),
    MegaParameter("I_COURROIE", "bench.transmission_ratio", "Rapport de la courroie", ":1", 1.0, 10.0, 2, 0.01, "bench"),
    MegaParameter("K_FREIN", "mega.k_frein", "Couple du frein par ampère", "N·m/A", 0.5, 20.0, 2, 0.01, "brake"),
    MegaParameter("R_BOBINE", "mega.r_bobine", "Résistance de la bobine", "Ω", 20.0, 200.0, 1, 0.5, "brake"),
    MegaParameter("U_FREIN", "mega.u_frein", "Tension d'alimentation du frein", "V", 12.0, 30.0, 1, 0.5, "brake"),
    # T_CRITIQUE = consigne des ventilateurs ; le seuil critique de l'interface est un réglage du PC.
    MegaParameter("T_CRITIQUE", "mega.t_ventilation_c", "Consigne de ventilation", "°C", 10.0, 95.0, 0, 1.0, "fans"),
    MegaParameter("KP", "mega.kp", "Kp", "V/(km/h)", 0.0, 20.0, 3, 0.01, "regulation"),
    MegaParameter("KI", "mega.ki", "Ki", "V/(km/h·s)", 0.0, 10.0, 3, 0.001, "regulation"),
    MegaParameter("RAMPE_CONS", "mega.rampe_cons", "Rampe de consigne", "km/h/s", 0.1, 5.0, 1, 0.1, "regulation"),
    MegaParameter("RAMPE_D", "mega.rampe_d_cycle", "Rampe de D", "/cycle", 0.005, 0.2, 3, 0.005, "regulation"),
    MegaParameter("V_MAX", "mega.v_max", "Consigne de vitesse", "km/h", 1.0, 30.0, 0, 1.0, "limits"),
    # Pente en % entier : SET_SLOPE n'envoie que des entiers.
    MegaParameter("P_MAX", "mega.p_max", "Pente", "%", 0.0, 6.0, 0, 1.0, "limits"),
    MegaParameter("U_MOT_MAX", "mega.u_mot_max", "Tension moteur", "V", 1.0, 36.0, 1, 0.5, "limits"),
    MegaParameter("I_MOT_MAX", "mega.i_mot_max", "Courant moteur", "A", 1.0, 20.0, 1, 0.5, "limits"),
    MegaParameter("D_MAX", "mega.d_max", "Rapport cyclique D", "", 0.05, 0.95, 2, 0.01, "limits"),
    MegaParameter("ALPHA_MAX", "mega.alpha_max", "Commande du frein α", "", 0.0, 0.95, 2, 0.01, "limits"),
)

MEGA_PARAMETERS_BY_KEY = {parameter.key: parameter for parameter in MEGA_PARAMETERS}

# Commandes immédiates des ventilateurs (acceptées pendant un essai).
FAN_COMMAND_AUTO = "SET_FAN:AUTO"


def fans_command(on: bool) -> str:
    """Les deux ventilateurs ensemble (K1 et K2 sur le seul fil D42) : SET_FAN:ON / SET_FAN:OFF."""
    return f"SET_FAN:{'ON' if on else 'OFF'}"


COMMAND_GET_CFG = "GET_CFG"

# Écart toléré entre la valeur envoyée et l'écho de la Mega (elle répond avec 4 décimales).
ECHO_TOLERANCE = 0.00051
# Délai maximal d'une réponse de la Mega à une commande de réglage.
REPLY_TIMEOUT_S = 1.0


def values_from_settings(settings) -> dict[str, float]:
    """Valeurs des réglages Mega lues dans un objet Settings (clé SET_CFG → valeur)."""
    values = {}
    for parameter in MEGA_PARAMETERS:
        section, name = parameter.path.split(".")
        values[parameter.key] = float(getattr(getattr(settings, section), name))
    return values


def apply_values(settings, values: dict[str, float]) -> list[str]:
    """Recopie dans settings les valeurs lues dans la Mega ; rend les clés reprises."""
    applied = []
    for key, value in values.items():
        parameter = MEGA_PARAMETERS_BY_KEY.get(key)
        if parameter is None:
            continue                          # K_SPD, C_V… : calculés par la Mega
        if not isfinite(value):
            continue
        section, name = parameter.path.split(".")
        setattr(getattr(settings, section), name, float(value))
        applied.append(key)
    return applied


def parse_fan_mode(line: str) -> str | None:
    """Mode des ventilateurs publié dans une ligne DATA (« AUTO » ou « MANUAL »)."""
    for item in line.split(";"):
        key, sep, value = item.partition("=")
        if sep and key.strip().lower() == "fan_mode":
            return value.strip().upper()
    return None


def build_set_command(key: str, value: float) -> str:
    """Commande d'un réglage : « SET_CFG:MASSE_KG=115 », « SET_CFG:RAMPE_CONS=0.1 »."""
    if not isfinite(value):
        raise ValueError("Un réglage envoyé à la Mega doit être fini.")
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return f"SET_CFG:{key}={'0' if text in ('', '-0') else text}"


def parse_cfg_line(line: str) -> dict[str, float] | None:
    """Décode « CFG;MASSE_KG=115.0000;... » ; None si la ligne n'est pas une ligne CFG."""
    text = line.strip()
    if not text.upper().startswith("CFG;"):
        return None
    values: dict[str, float] = {}
    for item in text[4:].split(";"):
        key, sep, raw = item.partition("=")
        if not sep:
            continue
        try:
            value = float(raw)
        except ValueError:
            continue
        if isfinite(value):
            values[key.strip().upper()] = value
    return values


def parse_reply(line: str) -> tuple[str, str, float | None] | None:
    """Réponse à un réglage : (« ok », clé, valeur), (« saved », « », None), (« err », raison, None) ou None."""
    text = line.strip().upper()
    if text in ("OK:SAVED", "OK:DEFAULT"):
        return ("saved", text[3:], None)
    if text.startswith("OK:") and "=" in text:
        key, _, raw = text[3:].partition("=")
        try:
            value = float(raw)
        except ValueError:
            return None
        return ("ok", key, value) if isfinite(value) else None
    if text.startswith("ERR:"):
        return ("err", text[4:], None)
    return None


def describe_error(reason: str) -> str:
    """Texte de l'opérateur pour une erreur de la Mega (ERR:BUSY, ERR:RANGE:KP...)."""
    code, _, key = reason.partition(":")
    label = MEGA_PARAMETERS_BY_KEY[key].label if key in MEGA_PARAMETERS_BY_KEY else key
    if code == "BUSY":
        return "La Mega refuse : un essai est en cours (réglages modifiables banc à l'arrêt)."
    if code == "RANGE":
        return f"La Mega refuse « {label} » : valeur hors de sa plage."
    if code == "KEY":
        return f"La Mega ne connaît pas le réglage « {label} » : firmware trop ancien ?"
    if code == "EEPROM":
        return "La Mega n'a pas pu écrire sa mémoire (EEPROM)."
    if code == "UNKNOWN":
        return "La Mega ne connaît pas les commandes de réglage (GET_CFG, SET_CFG) : firmware à mettre à jour."
    return f"La Mega a répondu ERR:{reason}."


def differences(local: dict[str, float], mega: dict[str, float]) -> list[str]:
    """Clés dont la valeur du PC diffère de celle lue dans la Mega."""
    return [
        key for key, value in local.items()
        if key not in mega
        or not isfinite(value)
        or not isfinite(mega[key])
        or abs(mega[key] - value) > ECHO_TOLERANCE + 1e-9 * abs(value)
    ]


# Modifiables pendant un essai (firmware 1.4.1) : même liste que EN_ESSAI de parametres.cpp.
LIVE_KEYS = frozenset({
    "T_CRITIQUE", "KP", "KI", "RAMPE_CONS", "RAMPE_D",
    "V_MAX", "P_MAX", "U_MOT_MAX", "I_MOT_MAX", "D_MAX", "ALPHA_MAX",
})


# Effet de chaque réglage dans le firmware (infobulle de la vue Paramètres).
MEGA_EFFECTS: dict[str, str] = {
    "MASSE_KG": "Calcul de la pente : couple de freinage = m × g × pente / 100 × rayon.",
    "R_ROUE_M": "Conversion vitesse du rouleau → vitesse du véhicule.",
    "I_PIGNONS": "Anticipation du moteur : vitesse du moteur pour une vitesse donnée.",
    "K_MOTEUR": "Anticipation du moteur : tension à vide pour la vitesse demandée.",
    "R_MOTEUR": "Anticipation du moteur : chute de tension due au courant.",
    "R_ROULEAU_M": "Vitesse du rouleau en km/h et couple de pente au rouleau.",
    "I_COURROIE": "Couple demandé au frein (axe 2) = couple au rouleau / rapport.",
    "K_FREIN": "Courant du frein pour le couple demandé (I = C / K).",
    "R_BOBINE": "Commande du frein : tension = courant × résistance de la bobine.",
    "U_FREIN": "Commande du frein : rapport α = tension demandée / tension d'alimentation.",
    "T_CRITIQUE": "Consigne du mode automatique : au-dessus, la Mega met K1 et K2 en marche ;\n"
                  "en dessous, elle les arrête. En manuel, ils tournent quand même au-dessus (sécurité).",
    "KP": "Gain proportionnel de la régulation de vitesse (PI).",
    "KI": "Gain intégral de la régulation de vitesse (PI).",
    "RAMPE_CONS": "Vitesse de montée de la consigne : évite les à-coups.",
    "RAMPE_D": "Variation maximale du rapport cyclique D à chaque cycle.",
    "V_MAX": "Consigne de vitesse maxi acceptée (Supervision bornée à cette valeur).",
    "P_MAX": "Pente maxi acceptée (Supervision bornée à cette valeur).",
    "U_MOT_MAX": "Tension maxi appliquée au moteur du prototype.",
    "I_MOT_MAX": "Courant maxi du moteur : la régulation se limite au-dessus.",
    "D_MAX": "Rapport cyclique maxi du hacheur du moteur.",
    "ALPHA_MAX": "Commande maxi du frein à hystérésis.",
}

def _parameter_name(key: str) -> str:
    """Nom lisible d'un réglage : « Masse véhicule + pilote », « Consigne de vitesse maxi »."""
    parameter = MEGA_PARAMETERS_BY_KEY.get(key)
    if parameter is None:
        return key
    return f"{parameter.label} maxi" if parameter.group == "limits" else parameter.label


@dataclass
class MegaReadiness:
    """État de la Mega avant un essai : réglages lus et identiques à ceux du PC."""

    values_read: bool
    different_keys: list[str]

    @property
    def synced(self) -> bool:
        """Réglages lus dans la Mega et identiques à ceux enregistrés dans le PC."""
        return self.values_read and not self.different_keys

    def problems(self) -> list[str]:
        """Phrases de la fenêtre d'avertissement avant Démarrer."""
        lines = []
        if not self.values_read:
            lines.append("Réglages de la Mega non lus : impossible de vérifier qu'ils sont ceux du PC.")
        elif self.different_keys:
            labels = [
                _parameter_name(key) for key in self.different_keys
            ]
            shown = ", ".join(labels[:6]) + (" ..." if len(labels) > 6 else "")
            lines.append(
                f"{len(labels)} réglage(s) de la Mega différent(s) du PC : {shown}."
            )
        return lines


def mega_readiness(
    settings,
    mega_values: dict[str, float] | None,
) -> MegaReadiness:
    """Compare les réglages lus dans la Mega aux réglages enregistrés du PC."""
    different = (
        differences(values_from_settings(settings), mega_values)
        if mega_values is not None
        else []
    )
    return MegaReadiness(
        values_read=mega_values is not None,
        different_keys=different,
    )


def settings_snapshot(
    settings,
    mega_values: dict[str, float] | None,
) -> dict:
    """Réglages d'un essai, gardés dans essai.json et en tête du CSV exporté."""
    readiness = mega_readiness(settings, mega_values)
    thresholds = settings.thresholds
    return {
        "sync_state": (
            "synchronisée" if readiness.synced
            else "non lue" if not readiness.values_read
            else "différente du PC"
        ),
        "different_keys": list(readiness.different_keys),
        "mega_settings": values_from_settings(settings),
        "mega_read": dict(mega_values) if mega_values is not None else None,
        "thresholds": {
            "brake_torque_gap_nm": float(thresholds.brake_torque_gap_nm),
        },
    }


def _french_number(value) -> str:
    """115.0 → « 115 », 0.254 → « 0,254 » (en-tête du CSV, lisible par l'opérateur)."""
    return f"{float(value):g}".replace(".", ",")


def snapshot_csv_lines(snapshot: dict | None) -> list[str]:
    """Lignes « # ... » placées en tête du CSV exporté ; [] pour un ancien essai sans réglages."""
    if not snapshot:
        return []
    lines = [
        "# Banc d'essai Shell Eco-Marathon - réglages de l'essai",
        f"# Synchronisation PC / Mega : {snapshot.get('sync_state', 'inconnue')}",
    ]
    settings = snapshot.get("mega_settings") or {}
    if settings:
        parts = []
        for key, value in settings.items():
            parameter = MEGA_PARAMETERS_BY_KEY.get(key)
            unit = f" {parameter.unit}" if parameter is not None and parameter.unit else ""
            parts.append(f"{key}={_french_number(value)}{unit}")
        lines.append("# Réglages Mega (PC) : " + " | ".join(parts))
    thresholds = snapshot.get("thresholds") or {}
    if thresholds:
        lines.append(
            "# Seuils : écart de couple "
            f"{_french_number(thresholds.get('brake_torque_gap_nm', 0))} N·m"
        )
    return lines


class MegaConfigSender:
    """Envoie les réglages un par un (SET_CFG), vérifie chaque écho, puis SAVE_CFG."""

    def __init__(
        self,
        send_line: Callable[[str], None],
        on_done: Callable[[bool, str], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._send_line = send_line
        self._on_done = on_done
        self._clock = clock
        self._queue: list[tuple[str, float]] = []
        self._waiting: tuple[str, float] | None = None
        self._saving = False
        self._awaiting_write = False
        self._save = True
        self._sent_at = 0.0
        self._count = 0

    @property
    def busy(self) -> bool:
        """Vrai pendant un envoi."""
        return self._waiting is not None or self._saving

    def start(self, values: dict[str, float], save: bool = True) -> None:
        """Lance l'envoi des valeurs (dans l'ordre de MEGA_PARAMETERS)."""
        order = [p.key for p in MEGA_PARAMETERS if p.key in values]
        self._queue = [(key, float(values[key])) for key in order]
        if any(not isfinite(value) for _key, value in self._queue):
            self._finish(False, "Envoi refusé : un réglage de la Mega n'est pas un nombre fini.")
            return
        self._count = len(self._queue)
        self._save = save
        self._saving = False
        self._awaiting_write = False
        self._next()

    def cancel(self) -> None:
        """Abandonne l'envoi (liaison perdue)."""
        if self.busy:
            self._finish(False, "Envoi à la Mega interrompu : liaison perdue.")

    def _next(self) -> None:
        if self._queue:
            self._waiting = self._queue.pop(0)
            self._sent_at = 0.0
            self._awaiting_write = True
            self._send_line(build_set_command(*self._waiting))
            return
        self._waiting = None
        if not self._save:
            self._finish(True, f"{self._count} réglage(s) appliqué(s) par la Mega pendant l'essai, "
                               "enregistré(s) dans sa mémoire à l'arrêt.")
            return
        self._saving = True
        self._sent_at = 0.0
        self._awaiting_write = True
        self._send_line("SAVE_CFG")

    def _finish(self, success: bool, message: str) -> None:
        self._queue = []
        self._waiting = None
        self._saving = False
        self._awaiting_write = False
        self._on_done(success, message)

    def on_write_complete(self, command: str, success: bool) -> None:
        """Démarre le délai de réponse après l'écriture asynchrone de la commande."""
        if not self.busy or not self._awaiting_write:
            return
        expected = (
            "SAVE_CFG"
            if self._saving
            else build_set_command(*self._waiting)
            if self._waiting is not None
            else None
        )
        if command != expected:
            return
        self._awaiting_write = False
        if not success:
            self._finish(False, "Envoi à la Mega interrompu : liaison perdue.")
            return
        self._sent_at = self._clock()

    def handle_line(self, line: str) -> bool:
        """Traite une ligne reçue ; True si elle était une réponse à l'envoi."""
        if not self.busy:
            return False
        reply = parse_reply(line)
        if reply is None:
            return False                      # ligne DATA, PONG… : pas pour nous
        kind, detail, value = reply
        if kind == "err":
            self._finish(False, describe_error(detail))
            return True
        if kind == "saved" and self._saving:
            if self._count:
                self._finish(True, f"{self._count} réglages envoyés et enregistrés dans la Mega.")
            else:
                self._finish(True, "Réglages changés pendant l'essai enregistrés dans la mémoire de la Mega.")
            return True
        if kind == "ok" and self._waiting is not None:
            key, sent = self._waiting
            if detail != key or value is None or not isfinite(value) or abs(value - sent) > ECHO_TOLERANCE + 1e-6 * abs(sent):
                label = MEGA_PARAMETERS_BY_KEY[key].label
                self._finish(False, f"Écho incorrect pour « {label} » : envoyé {sent:g}, reçu {detail}={value}.")
                return True
            self._next()
            return True
        return False

    def check_timeout(self) -> None:
        """À appeler régulièrement : abandon si la Mega ne répond pas."""
        if (
            self.busy
            and not self._awaiting_write
            and self._clock() - self._sent_at > REPLY_TIMEOUT_S
        ):
            what = "SAVE_CFG" if self._saving else self._waiting[0]
            self._finish(False, f"La Mega ne répond pas ({what}).")


def snapshot_summary_lines(snapshot: dict | None) -> list[str]:
    """Résumé lisible des réglages d'un essai (détail de l'Historique)."""
    if not snapshot:
        return ["Réglages non enregistrés : essai antérieur à cette version de l'interface."]
    lines = [f"Synchronisation PC / Mega : {snapshot.get('sync_state', 'inconnue')}"]
    settings = snapshot.get("mega_settings") or {}
    if settings:
        parts = []
        for key, value in settings.items():
            parameter = MEGA_PARAMETERS_BY_KEY.get(key)
            if parameter is None:
                parts.append(f"{key} {_french_number(value)}")
                continue
            unit = f" {parameter.unit}" if parameter.unit else ""
            parts.append(f"{parameter.label} {_french_number(value)}{unit}")
        lines.append("Réglages Mega : " + "  ·  ".join(parts))
    thresholds = snapshot.get("thresholds") or {}
    if thresholds:
        lines.append(
            "Seuils : écart de couple "
            f"{_french_number(thresholds.get('brake_torque_gap_nm', 0))} N·m"
        )
    return lines
