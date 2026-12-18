@echo off
title Hardware Gauntlet (Portable)
cd /d "%~dp0"

echo ==========================================================
echo       HARDWARE GAUNTLET - ONE-OFF PORTABLE INSTANCE
echo ==========================================================
echo Starting Hardware Gauntlet immediately without installation...
echo.

if exist "%~dp0HardwareGauntlet.exe" (
    start "" "%~dp0HardwareGauntlet.exe"
    exit
)

if exist "%~dp0hwscan-windows-x64.exe" (
    start "" "%~dp0hwscan-windows-x64.exe"
    exit
)

if exist "%~dp0dist\HardwareGauntlet.exe" (
    start "" "%~dp0dist\HardwareGauntlet.exe"
    exit
)

if exist "%~dp0dist\hwscan-windows-x64.exe" (
    start "" "%~dp0dist\hwscan-windows-x64.exe"
    exit
)

where python >nul 2>&1
if errorlevel 1 (
    echo [!] Error: Python 3.11 or newer was not found on PATH.
    echo     Install Python 3.11+ or place HardwareGauntlet.exe or hwscan-windows-x64.exe beside this launcher.
    pause
    exit /b 1
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [!] Error: Hardware Gauntlet requires Python 3.11 or newer when running from source.
    python --version
    pause
    exit /b 1
)

start "" pythonw -m hwscan.gui
exit
