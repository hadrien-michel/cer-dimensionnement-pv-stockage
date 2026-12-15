@echo off
rem ======================================================================
rem  Installation de l'environnement Python du projet Gestener (Windows)
rem  - cherche un Python >= 3.12 (lanceur "py" puis "python")
rem  - cree un environnement isole .venv dans ce dossier
rem  - installe les versions EXACTES de requirements.txt
rem  Usage : double-clic, ou "installer.bat --no-pause" en ligne de commande
rem ======================================================================
setlocal
cd /d "%~dp0"
set "NOPAUSE=%~1"

set "PY="
for %%C in ("py -3.14" "py -3.13" "py -3.12" "python" "python3") do (
  if not defined PY (
    %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1 && set "PY=%%~C"
  )
)
if not defined PY (
  echo.
  echo [ERREUR] Python 3.12 ou plus recent est introuvable.
  echo          Installez-le depuis https://www.python.org/downloads/
  echo          en cochant "Add python.exe to PATH", puis relancez ce script.
  goto :fin_erreur
)
echo Python utilise : %PY%
%PY% --version

if not exist ".venv\Scripts\python.exe" (
  echo Creation de l'environnement .venv ...
  %PY% -m venv .venv || goto :fin_erreur
)
echo Installation des bibliotheques (quelques minutes la premiere fois) ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip || goto :fin_erreur
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "requirements.txt" || goto :fin_erreur

echo.
echo Installation terminee. Lancez maintenant lancer.bat
if /i not "%NOPAUSE%"=="--no-pause" pause
exit /b 0

:fin_erreur
echo.
echo [ERREUR] L'installation a echoue (voir le message ci-dessus).
if /i not "%NOPAUSE%"=="--no-pause" pause
exit /b 1
