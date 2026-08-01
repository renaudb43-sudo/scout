@echo off
setlocal
cd /d "%~dp0"
title Installation de Scout
where py >nul 2>nul
if %errorlevel%==0 (
  set PY=py
) else (
  where python >nul 2>nul
  if %errorlevel% neq 0 (
    echo Python n'est pas installe.
    echo Ouvrez https://www.python.org/downloads/windows/ puis installez Python 3.12.
    echo IMPORTANT : cochez "Add python.exe to PATH" pendant l'installation.
    pause
    exit /b 1
  )
  set PY=python
)
if not exist .venv (
  echo Creation de l'environnement Scout...
  %PY% -m venv .venv
  if errorlevel 1 goto :error
)
echo Installation ou mise a jour des composants...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :error
echo.
echo Installation terminee. Scout va demarrer.
call LANCER_SCOUT.bat
exit /b 0
:error
echo.
echo Une erreur est survenue. Copiez le texte affiche et transmettez-le pour diagnostic.
pause
exit /b 1
