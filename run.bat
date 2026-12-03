@echo off
setlocal
cd /d "%~dp0"

rem Prefer the Python launcher (py) that python.org installs; fall back to python.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python 3 was not found.
  echo Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^),
  echo then double-click run.bat again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Setting up a local Python environment - first run only...
  %PY% -m venv .venv || (pause & exit /b 1)
)

".venv\Scripts\python.exe" -c "import hid" >nul 2>nul
if errorlevel 1 (
  echo Installing dependencies...
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
  ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || (pause & exit /b 1)
)

start "" ".venv\Scripts\pythonw.exe" zoom65_lighting.py %*
