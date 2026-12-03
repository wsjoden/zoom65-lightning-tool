@echo off
rem Builds a standalone dist\Zoom65Lighting.exe that runs on any Windows PC without Python.
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python 3 was not found. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || (pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt pyinstaller || (pause & exit /b 1)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed ^
  --name Zoom65Lighting --hidden-import hid zoom65_lighting.py || (pause & exit /b 1)

echo.
echo Done: dist\Zoom65Lighting.exe
pause
