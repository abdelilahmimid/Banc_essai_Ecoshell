# Interface PC

Pilote le banc par USB, affiche les mesures en direct, archive et compare les essais.

| | |
|---|---|
| ![](docs/captures/01_checklist.png) | ![](docs/captures/02_supervision.png) |
| ![](docs/captures/04_analyse.png) | ![](docs/captures/06_parametres.png) |

## Lancer

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Tests : `python -m pytest tests` (avec une fausse carte, sans matériel).

## Construire le .exe

Double-clic sur `packaging\construire_exe_unique.bat` → `dist_installateur\Banc_testV1.0.exe`.
