@echo off
cd /d "%~dp0"
echo Cette operation supprime toutes les annonces et tous les reglages locaux.
choice /M "Continuer"
if errorlevel 2 exit /b
if exist data\scout.db del data\scout.db
echo Base reinitialisee.
pause
