"""Archive locale des essais : un dossier par essai, mesures en CSV et résumé en JSON."""

from __future__ import annotations

import csv
import json
import shutil
from dataclasses import dataclass, field, replace
from datetime import datetime
from math import isfinite
from pathlib import Path

from communication.mega_config import snapshot_csv_lines
from communication.protocol import CSV_KEY_TO_COLUMN, to_float
from configuration.paths import application_directory
from storage.json_file import write_json


DEFAULT_ARCHIVE_DIR = application_directory() / "historique"
SUMMARY_FILE_NAME = "essai.json"
MEASUREMENTS_FILE_NAME = "mesures.csv"
ARCHIVE_FORMAT_VERSION = 1

CSV_TIME_COLUMN = "temps_s"
CSV_COLUMNS = tuple(CSV_KEY_TO_COLUMN.values())
# Métadonnées publiées par la carte, distinctes des limites V_MAX / P_MAX.
ARCHIVE_STATE_COLUMNS = {
    "SPEED_SETPOINT": "consigne_vitesse_kmh",
    "SLOPE": "pente_pct",
    "BRAKE_PWM": "frein_pwm_255",
}
COLUMN_TO_KEY = {column: key for key, column in {**CSV_KEY_TO_COLUMN, **ARCHIVE_STATE_COLUMNS}.items()}


@dataclass
class TrialSummary:
    """Ce que l'Historique affiche d'un essai, sans relire ses mesures."""

    trial_id: str
    path: Path
    started_at: datetime
    ended_at: datetime
    duration_s: float
    point_count: int
    end_reason: str
    port: str = ""
    baudrate: int | None = None
    statistics: dict[str, dict[str, float]] = field(default_factory=dict)
    journal: list[dict] = field(default_factory=list)
    note: str = ""
    # Réglages de l'essai (Mega, seuils, firmware) ; {} pour un essai d'avant cette version.
    settings: dict = field(default_factory=dict)

    @property
    def measurements_path(self) -> Path:
        return self.path / MEASUREMENTS_FILE_NAME

    @property
    def summary_path(self) -> Path:
        return self.path / SUMMARY_FILE_NAME

    def to_dict(self) -> dict:
        return {
            "format_version": ARCHIVE_FORMAT_VERSION,
            "trial_id": self.trial_id,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "ended_at": self.ended_at.isoformat(timespec="seconds"),
            "duration_s": round(self.duration_s, 3),
            "point_count": self.point_count,
            "end_reason": self.end_reason,
            "port": self.port,
            "baudrate": self.baudrate,
            "statistics": self.statistics,
            "journal": self.journal,
            "note": self.note,
            "settings": self.settings,
        }

    @classmethod
    def from_dict(cls, data: dict, path: Path) -> "TrialSummary":
        """Valide les types utilisés par la vue avant de lui confier le résumé."""
        duration = to_float(data.get("duration_s", 0.0))
        point_count = int(data.get("point_count", 0))
        if duration is None or duration < 0 or point_count < 0:
            raise ValueError("Durée ou nombre de points invalide")
        statistics = data.get("statistics") or {}
        journal = data.get("journal") or []
        settings = data.get("settings") or {}
        if not isinstance(statistics, dict) or not isinstance(settings, dict):
            raise ValueError("Statistiques ou réglages invalides")
        for stats in statistics.values():
            if not isinstance(stats, dict) or any(to_float(value) is None for value in stats.values()):
                raise ValueError("Statistique non numérique")
        if not isinstance(journal, list) or any(not isinstance(entry, dict) for entry in journal):
            raise ValueError("Journal invalide")
        for entry in journal:
            if to_float(entry.get("trial_s", 0.0)) is None:
                raise ValueError("Temps du journal invalide")
            int(entry.get("count", 1) or 1)
        for name in ("mega_settings", "thresholds"):
            values = settings.get(name) or {}
            if not isinstance(values, dict) or any(to_float(value) is None for value in values.values()):
                raise ValueError("Réglages de l'essai invalides")
        baudrate = data.get("baudrate")
        return cls(
            trial_id=str(data.get("trial_id") or path.name),
            path=path,
            started_at=datetime.fromisoformat(data["started_at"]),
            ended_at=datetime.fromisoformat(data["ended_at"]),
            duration_s=duration,
            point_count=point_count,
            end_reason=str(data.get("end_reason", "")),
            port=str(data.get("port") or ""),
            baudrate=int(baudrate) if baudrate is not None else None,
            statistics=statistics,
            journal=journal,
            note=str(data.get("note") or ""),
            settings=settings,
        )


def trial_statistics(rows: list[dict]) -> dict[str, dict[str, float]]:
    """Minimum, moyenne et maximum de chaque mesure présente dans l'essai."""
    statistics: dict[str, dict[str, float]] = {}
    for key, column in {**CSV_KEY_TO_COLUMN, **ARCHIVE_STATE_COLUMNS}.items():
        values = [
            number
            for number in (to_float(row.get(column)) for row in rows)
            if number is not None and isfinite(number)
        ]
        if not values:
            continue

        statistics[key] = {
            "min": min(values),
            "mean": sum(values) / len(values),
            "max": max(values),
            "count": len(values),
        }
    return statistics


def save_trial(
    directory: Path,
    *,
    started_at: datetime,
    ended_at: datetime,
    duration_s: float,
    rows: list[dict],
    end_reason: str,
    port: str = "",
    baudrate: int | None = None,
    journal: list[dict] | None = None,
    settings: dict | None = None,
) -> TrialSummary:
    """Écrit un essai dans son propre dossier ; lève OSError si le disque refuse."""
    trial_dir = _unique_trial_dir(Path(directory), started_at)
    trial_dir.mkdir(parents=True)

    summary = TrialSummary(
        trial_id=trial_dir.name,
        path=trial_dir,
        started_at=started_at,
        ended_at=ended_at,
        duration_s=float(duration_s),
        point_count=len(rows),
        end_reason=end_reason,
        port=port,
        baudrate=baudrate,
        statistics=trial_statistics(rows),
        journal=list(journal or []),
        settings=dict(settings or {}),
    )

    with open(summary.measurements_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file, delimiter=";")
        optional_columns = [column for column in ARCHIVE_STATE_COLUMNS.values()
                            if any(row.get(column, "") != "" for row in rows)]
        columns = (*CSV_COLUMNS, *optional_columns)
        writer.writerow([CSV_TIME_COLUMN, *columns])
        for row in rows:
            writer.writerow(
                [row.get("time", ""), *[row.get(column, "") for column in columns]]
            )

    # Le résumé est écrit en dernier : sa présence marque un essai complet.
    _write_summary(summary)
    return summary


def export_trial_csv(summary: TrialSummary, target: Path) -> None:
    """Copie mesures.csv vers target, précédé des réglages de l'essai (lignes « # »)."""
    header = "".join(line + "\r\n" for line in snapshot_csv_lines(summary.settings))
    # Octets recopiés tels quels : mêmes fins de ligne que mesures.csv.
    measurements = summary.measurements_path.read_bytes()
    Path(target).write_bytes(header.encode("utf-8") + measurements)


def list_trials(directory: Path) -> list[TrialSummary]:
    """Essais archivés, du plus récent au plus ancien ; dossiers illisibles ignorés."""
    directory = Path(directory)
    if not directory.is_dir():
        return []

    trials: list[TrialSummary] = []
    for trial_dir in directory.iterdir():
        summary_path = trial_dir / SUMMARY_FILE_NAME
        if not summary_path.is_file():
            continue
        try:
            data = json.loads(summary_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            trials.append(TrialSummary.from_dict(data, trial_dir))
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            continue

    trials.sort(key=lambda trial: trial.started_at.timestamp(), reverse=True)
    return trials


def load_measurements(summary: TrialSummary) -> list[dict[str, float]]:
    """Relit les mesures d'un essai : une ligne {"time", "TOR", "SPD", ...} par point."""
    samples: list[dict[str, float]] = []
    with open(summary.measurements_path, newline="", encoding="utf-8") as csv_file:
        for row in csv.DictReader(csv_file, delimiter=";"):
            time_value = to_float(row.get(CSV_TIME_COLUMN))
            if time_value is None or time_value < 0:
                continue

            sample = {"time": time_value}
            for column, key in COLUMN_TO_KEY.items():
                value = to_float(row.get(column))
                if value is not None and isfinite(value):
                    sample[key] = value
            samples.append(sample)
    return samples


def save_note(summary: TrialSummary, note: str) -> None:
    """Enregistre la note de l'opérateur dans le résumé de l'essai."""
    _write_summary(replace(summary, note=note))
    summary.note = note


def delete_trial(summary: TrialSummary) -> None:
    """Efface définitivement le dossier de l'essai."""
    shutil.rmtree(summary.path)


def _write_summary(summary: TrialSummary) -> None:
    """Écrit le JSON via un fichier temporaire : jamais de résumé à moitié écrit."""
    write_json(summary.summary_path, summary.to_dict())


def _unique_trial_dir(directory: Path, started_at: datetime) -> Path:
    """Dossier « essai_AAAA-MM-JJ_HH-MM-SS », suffixé si deux essais partagent la seconde."""
    base_name = started_at.strftime("essai_%Y-%m-%d_%H-%M-%S")
    candidate = directory / base_name
    suffix = 2
    while candidate.exists():
        candidate = directory / f"{base_name}_{suffix}"
        suffix += 1
    return candidate
