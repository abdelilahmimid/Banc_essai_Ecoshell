# -*- mode: python ; coding: utf-8 -*-
"""Programme en UN SEUL fichier .exe, à partager tel quel (pas d'installation).

Lancé par packaging/construire_exe_unique.bat. Produit dist_installateur/Banc_testV<version>.exe.
Au lancement, Windows décompresse le programme dans un dossier temporaire (quelques
secondes de démarrage) ; les données restent dans Documents\\Banc d'essai.
"""

import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT))
from configuration.version import APP_VERSION  # noqa: E402

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "assets"), "assets")],
    hiddenimports=[],
    excludes=[
        "tkinter", "pytest", "matplotlib", "numpy.tests", "IPython", "scipy", "pandas",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQuick",
        "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=f"Banc_testV{APP_VERSION}",
    console=False,
    icon=str(ROOT / "assets" / "app_icon.ico"),
    upx=False,
    runtime_tmpdir=None,
)
