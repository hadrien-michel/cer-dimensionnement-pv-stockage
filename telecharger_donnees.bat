@echo off
rem ======================================================================
rem  OPTIONNEL : retelecharge les donnees externes (Enedis, PVGIS, IGN, CRE,
rem  RTE) dans data. Necessite internet. Les donnees fournies dans
rem  data suffisent : ne lancez ceci que pour rafraichir les sources.
rem  ATTENTION : les API publiques peuvent evoluer et changer les resultats.
rem ======================================================================
setlocal
cd /d "%~dp0"
set "NOPAUSE=%~1"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist ".venv\Scripts\python.exe" (
  echo [ERREUR] Environnement absent : lancez d'abord installer.bat
  if /i not "%NOPAUSE%"=="--no-pause" pause
  exit /b 1
)
".venv\Scripts\python.exe" "acquisition\telecharger_tout.py"
if /i not "%NOPAUSE%"=="--no-pause" pause
