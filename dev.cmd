@echo off
setlocal
cd /d "%~dp0desktop" || exit /b 1
if not exist ".venv\Scripts\pythonw.exe" (
    echo Python environment missing. Follow INSTALL.md to install desktop dependencies.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "desktop.py"
