@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" if exist "offline.html" (
    start "" "%~dp0offline.html"
    exit /b 0
)
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>nul
    if not errorlevel 1 goto runpy
)
where python >nul 2>nul
if errorlevel 1 goto missing
python -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>nul
if errorlevel 1 goto missing
python -B scripts\studio.py %*
if errorlevel 1 goto failed
exit /b 0
:runpy
py -3 -B scripts\studio.py %*
if errorlevel 1 goto failed
exit /b 0
:missing
echo Python 3.9+ is not available. Open the standalone HTML in the offline package instead.
:failed
pause
exit /b 1
