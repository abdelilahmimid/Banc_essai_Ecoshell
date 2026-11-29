@echo off
rem Construit BancEssai.exe (PyInstaller) puis l'installateur Setup.exe (Inno Setup 6).
rem Double-clic sur ce fichier, ou dans un terminal : packaging\construire.bat
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [ERREUR] Environnement .venv introuvable. Voir README.md, section Installation.
  pause
  exit /b 1
)

echo === 1/4 Outils de construction ===
"%PY%" -m pip install --quiet -r requirements.txt -r packaging\requirements-construction.txt || goto :erreur

echo === 2/4 Tests automatiques ===
"%PY%" -m pytest -q tests || goto :erreur

"%PY%" -c "from configuration.version import APP_VERSION; print(APP_VERSION)" > "%TEMP%\banc_version.txt" || goto :erreur
set /p VERSION=<"%TEMP%\banc_version.txt"
echo Version : %VERSION%

echo === 3/4 Programme (PyInstaller) ===
"%PY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\banc_essai.spec || goto :erreur

echo === 4/4 Installateur (Inno Setup) ===
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo [INFO] Inno Setup 6 n'est pas installe : https://jrsoftware.org/isdl.php
  echo Le programme est quand meme pret : dist\BancEssai\BancEssai.exe
  pause
  exit /b 0
)
"%ISCC%" /Q /DAppVersion=%VERSION% packaging\installateur.iss || goto :erreur

echo.
echo Termine : dist_installateur\Banc_essai_Setup_%VERSION%.exe
pause
exit /b 0

:erreur
echo.
echo [ERREUR] La construction s'est arretee : lire le message ci-dessus.
pause
exit /b 1
