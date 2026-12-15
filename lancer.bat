@echo off
rem ======================================================================
rem  Recalcule tout le projet Gestener HORS LIGNE a partir de data :
rem  etapes 1 a 4 (courbes de charge, PV, optimisation, bilans, figures).
rem  Usage : double-clic, ou "lancer.bat --no-pause"
rem ======================================================================
setlocal
cd /d "%~dp0"
set "NOPAUSE=%~1"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

if not exist ".venv\Scripts\python.exe" (
  echo [ERREUR] Environnement absent : lancez d'abord installer.bat
  goto :fin_erreur
)
".venv\Scripts\python.exe" "calcul\main.py" || goto :fin_erreur

echo.
echo Termine. Resultats : data\resultats   Figures : figures
if /i not "%NOPAUSE%"=="--no-pause" pause
exit /b 0

:fin_erreur
echo.
echo [ERREUR] Le calcul s'est arrete (voir le message ci-dessus).
if /i not "%NOPAUSE%"=="--no-pause" pause
exit /b 1
