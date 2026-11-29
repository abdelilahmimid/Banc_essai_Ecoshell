@echo off
rem Construit UN SEUL fichier a partager : dist_installateur\Banc_testV<version>.exe
rem (sans installation : double-clic pour lancer). Double-clic sur ce fichier pour le construire.
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [ERREUR] Environnement .venv introuvable. Voir README.md, section Installation.
  pause
  exit /b 1
)

echo === 1/3 Outils de construction ===
"%PY%" -m pip install --quiet -r requirements.txt -r packaging\requirements-construction.txt || goto :erreur

echo === 2/3 Tests automatiques ===
"%PY%" -m pytest -q tests || goto :erreur

echo === 3/3 Fichier unique (PyInstaller) ===
"%PY%" -m PyInstaller --noconfirm --clean --distpath dist_installateur --workpath build\exe_unique packaging\banc_essai_exe_unique.spec || goto :erreur

echo.
echo Termine : le fichier a partager est dans dist_installateur
dir /b dist_installateur\*.exe
pause
exit /b 0

:erreur
echo.
echo [ERREUR] La construction s'est arretee : lire le message ci-dessus.
pause
exit /b 1
