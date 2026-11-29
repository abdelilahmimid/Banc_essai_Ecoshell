"""Dossier persistant de l'application, y compris dans un exécutable PyInstaller."""

import sys
from pathlib import Path


def application_directory() -> Path:
    """Racine du projet en Python, dossier de l'exécutable en version distribuée."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
