# Interface PC

Pilote le banc par USB, affiche les mesures en direct, archive et compare les essais.

| Checklist avant essai | Supervision en direct |
|---|---|
| ![Checklist avant essai](docs/captures/01_checklist.png) | ![Supervision en direct](docs/captures/02_supervision.png) |
| **Analyse d'un essai** | **Paramètres de la carte et du PC** |
| ![Analyse d'un essai](docs/captures/04_analyse.png) | ![Paramètres](docs/captures/06_parametres.png) |

## Lancer

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Tests, avec une fausse carte (sans matériel) :

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest tests
```

## Construire le .exe

Double-clic sur `packaging\construire_exe_unique.bat` → `dist_installateur\Banc_testV1.0.exe`.
