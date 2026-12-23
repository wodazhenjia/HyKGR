@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "src\menu.py" %*
) else (
  python "src\menu.py" %*
)
if errorlevel 1 pause
