"""Dossiers de l'application : programme d'un côté, données de l'opérateur de l'autre.

En développement (python main.py) tout reste dans le dossier du projet, comme avant.
En version installée (Setup.exe), le programme est dans C:\\Program Files, où Windows
interdit d'écrire : réglages, essais et exports vont dans Documents\\Banc d'essai.
"""

import sys
from pathlib import Path

# Nom du dossier des données dans Documents (version installée).
DATA_FOLDER_NAME = "Banc d'essai"


def is_installed() -> bool:
    """Vrai dans l'exécutable construit par PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def application_directory() -> Path:
    """Racine du projet en Python, dossier de l'exécutable en version distribuée."""
    if is_installed():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_directory() -> Path:
    """Dossier des réglages (config), des essais (historique) et des CSV (exports)."""
    if not is_installed():
        return application_directory()
    return documents_directory() / DATA_FOLDER_NAME


def documents_directory() -> Path:
    """Dossier Documents de l'utilisateur, même déplacé dans OneDrive."""
    if sys.platform == "win32":
        try:
            import ctypes

            buffer = ctypes.create_unicode_buffer(260)
            # CSIDL_PERSONAL (5) = Documents ; suit la redirection OneDrive.
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0 and buffer.value:
                return Path(buffer.value)
        except (OSError, AttributeError):
            pass
    return Path.home() / "Documents"


def exports_directory() -> Path:
    """Dossier des CSV quand aucun dossier n'est choisi dans Paramètres."""
    return data_directory() / "exports"
