@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto py
python -B scripts\studio.py %*
if errorlevel 1 pause
exit /b
:py
py -3 -B scripts\studio.py %*
if errorlevel 1 pause
