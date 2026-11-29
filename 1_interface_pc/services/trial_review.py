"""Lecture métier d'un essai archivé, indépendante de Qt et des réglages actuels."""

from dataclasses import dataclass
from math import pi
from statistics import median

from communication.protocol import to_float
from configuration.settings import BenchSettings
from storage.trial_archive import TrialSummary


def trial_status(trial: TrialSummary) -> str:
    """Une alarme du journal reste visible même après un arrêt opérateur normal."""
    if any(entry.get("level") in {"defaut", "erreur", "critique"} for entry in trial.journal):
        return "alarm"
    return "completed" if trial.end_reason == "Arrêt opérateur" else "interrupted"


STATUS_LABELS = {"completed": "Terminé", "interrupted": "Interrompu", "alarm": "Avec alarme"}


# Rayon du rouleau du banc (Calcul.xlsx) : pour les essais archivés avant que les
# réglages soient enregistrés avec l'essai (09/11), afin que l'Historique soit en km/h partout.
BENCH_ROLLER_RADIUS_M = BenchSettings().roller_radius_m


def roller_radius(trial: TrialSummary) -> float:
    """Rayon archivé avec l'essai, sinon celui du banc."""
    value = to_float((trial.settings.get("mega_settings") or {}).get("R_ROULEAU_M"))
    return value if value is not None and value > 0 else BENCH_ROLLER_RADIUS_M


def speed_from_rpm(trial: TrialSummary, rpm: float) -> float:
    return rpm * 2 * pi * roller_radius(trial) * 60 / 1000


def speed_unit(_trial: TrialSummary) -> str:
    """Toujours km/h : la même unité pour tous les essais de l'Historique."""
    return "km/h"


def numeric_range(trial: TrialSummary, key: str) -> tuple[float, float] | None:
    stats = trial.statistics.get(key, {})
    low, high = to_float(stats.get("min")), to_float(stats.get("max"))
    return (low, high) if low is not None and high is not None else None


def number_text(value: float, decimals: int = 1) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


def range_text(trial: TrialSummary, key: str, unit: str) -> str:
    bounds = numeric_range(trial, key)
    if bounds is None:
        return "--"
    low, high = bounds
    text = number_text(low) if abs(high - low) < 0.05 else f"{number_text(low)} à {number_text(high)}"
    return f"{text} {unit}"


@dataclass(frozen=True)
class BatteryEnergy:
    wh: float | None
    covered_seconds: float


def battery_energy(samples: list[dict[str, float]]) -> BatteryEnergy:
    """Trapèzes sur des couples U/I contigus ; aucune interpolation des trous."""
    periods = [b["time"] - a["time"] for a, b in zip(samples, samples[1:])
               if b["time"] > a["time"]]
    max_gap = max(1.0, 5 * median(periods)) if periods else 1.0
    joules, covered, segments = 0.0, 0.0, 0
    for a, b in zip(samples, samples[1:]):
        dt = b["time"] - a["time"]
        if not 0 < dt <= max_gap:
            continue
        numbers = [to_float(s.get(key)) for s in (a, b) for key in ("BAT_VOLT", "BAT_CURR")]
        if any(value is None for value in numbers):
            continue
        u0, i0, u1, i1 = numbers
        p0, p1 = to_float(u0 * i0), to_float(u1 * i1)
        if p0 is None or p1 is None:
            continue
        # Consommation positive ; la récupération éventuelle n'est pas ajoutée.
        increment = (max(0, p0) / 2 + max(0, p1) / 2) * dt
        if to_float(joules + increment) is None:
            continue
        joules += increment
        covered += dt
        segments += 1
    return BatteryEnergy(joules / 3600 if segments else None, covered)


def review_samples(trial: TrialSummary, samples: list[dict[str, float]]) -> list[dict[str, float]]:
    """Signaux du graphe : pas de puissance moteur présentée comme puissance batterie."""
    reviewed = []
    for sample in samples:
        point = {"time": sample["time"]}
        if "SPD" in sample:
            point["SPEED"] = speed_from_rpm(trial, sample["SPD"])
        if "BAT_VOLT" in sample and "BAT_CURR" in sample:
            power = to_float(sample["BAT_VOLT"] * sample["BAT_CURR"])
            if power is not None:
                point["BAT_PWR"] = power
        if "SPEED_SETPOINT" in sample:
            point["SETPOINT"] = sample["SPEED_SETPOINT"]
        reviewed.append(point)
    return reviewed
