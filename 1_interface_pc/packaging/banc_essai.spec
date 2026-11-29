# -*- mode: python ; coding: utf-8 -*-
"""Construction de l'interface en programme Windows avec PyInstaller.

Lancé par packaging/construire.bat. Produit dist/BancEssai/ : BancEssai.exe et
ses bibliothèques (dossier _internal). Les données de l'opérateur ne sont pas
embarquées : en version installée elles vivent dans Documents\\Banc d'essai.
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    # Images et icônes de l'interface (lues via ASSETS_DIR dans interface/theme.py).
    datas=[(str(ROOT / "assets"), "assets")],
    hiddenimports=[],
    excludes=[
        # Inutiles au banc : allègent le programme.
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
    [],
    exclude_binaries=True,
    name="BancEssai",
    console=False,  # pas de fenêtre noire de console
    icon=str(ROOT / "assets" / "app_icon.ico"),
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="BancEssai",
    upx=False,
)
