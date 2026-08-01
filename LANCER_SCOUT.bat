@echo off
setlocal
cd /d "%~dp0"
title Scout - Assistant d'acquisition
if not exist .venv\Scripts\python.exe (
  echo Scout n'est pas encore installe. Lancement de l'installateur...
  call INSTALLER_SCOUT.bat
  exit /b
)
.venv\Scripts\python.exe -m streamlit run app.py --server.headless=true
if errorlevel 1 pause
