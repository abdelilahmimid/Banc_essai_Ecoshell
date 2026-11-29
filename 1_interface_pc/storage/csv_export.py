"""Préparation et écriture des exports CSV, sans dépendance à Qt."""

import csv
import os
from datetime import datetime

from communication.mega_config import snapshot_csv_lines
from communication.protocol import CSV_KEY_TO_COLUMN
from configuration.paths import exports_directory

CSV_COLUMN_ORDER = tuple(CSV_KEY_TO_COLUMN.values())

def default_csv_path(recording) -> str:
    """Nom propose a l'export, d'apres le dossier et le format regles."""
    pattern = recording.filename_pattern.strip() or "essai_%Y-%m-%d_%H-%M-%S"
    try:
        name = datetime.now().strftime(pattern)
    except ValueError:
        name = datetime.now().strftime("essai_%Y-%m-%d_%H-%M-%S")

    # Windows refuse ces caracteres dans un nom de fichier (ex. %H:%M).
    for forbidden in '<>:"/\\|?*':
        name = name.replace(forbidden, "-")
    if not name.lower().endswith(".csv"):
        name += ".csv"

    directory = recording.csv_directory.strip()
    if directory and os.path.isdir(directory):
        return os.path.join(directory, name)
    # Aucun dossier choisi : dossier exports des données (pas le dossier courant,
    # qui est Program Files dans la version installée).
    fallback = exports_directory()
    try:
        fallback.mkdir(parents=True, exist_ok=True)
    except OSError:
        return name
    return os.path.join(str(fallback), name)


def columns_for_selection(selected_columns: list[str]) -> list[str]:
    """Colonnes cochées, dans l'ordre du protocole."""
    selected = set(selected_columns)
    return [column for column in CSV_COLUMN_ORDER if column in selected]


def filtered_rows(
    recorded_data,
    time_range: tuple[int, int] | None,
) -> list[dict[str, float | str]]:
    """Lignes enregistrées dans la plage de temps (toutes si None)."""
    if time_range is None:
        return list(recorded_data)

    start_seconds, end_seconds = time_range
    return [
        row
        for row in recorded_data
        if start_seconds <= float(row.get("time", 0.0)) <= end_seconds
    ]


def write_csv(path, rows: list[dict], columns: list[str], snapshot: dict) -> None:
    """Écrit les réglages de l’essai puis les colonnes sélectionnées."""
    with open(path, "w", newline="", encoding="utf-8") as csv_file:
        # En-tête « # » : réglages de l'essai (Mega, seuils, firmware).
        for line in snapshot_csv_lines(snapshot):
            csv_file.write(line + "\r\n")
        writer = csv.writer(csv_file, delimiter=";")
        writer.writerow(["temps_s", *columns])
        for row in rows:
            writer.writerow([row.get("time", ""), *[row.get(column, "") for column in columns]])
