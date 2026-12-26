@echo off
setlocal
cd /d "%~dp0"
set "PY="
py -3.15 -c "import sys" >nul 2>nul && set "PY=py -3.15"
if not defined PY (
  python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 15) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python 3.15 was not found.
  echo Install Python 3.15 from https://www.python.org/downloads/ first.
  echo Select "Add python.exe to PATH" during setup, then run this file again.
  pause
  exit /b 1
)
if not exist "dev\requirements-win.lock" (
  echo The file dev\requirements-win.lock was not found.
  pause
  exit /b 1
)
if not exist "dev\.venv\Scripts\python.exe" (
  echo Creating the Python environment...
  %PY% -m venv "dev\.venv"
  if errorlevel 1 (
    echo Unable to create the Python environment.
    pause
    exit /b 1
  )
)
echo Installing URV dependencies...
"dev\.venv\Scripts\python.exe" -m pip install --require-hashes --only-binary=:all: -r "dev\requirements-win.lock"
if errorlevel 1 (
  echo Unable to install the URV dependencies.
  echo Check your internet connection and run this file again.
  pause
  exit /b 1
)
wscript.exe //B //Nologo "%~dp0create_shortcut.vbs"
echo Setup is complete. Use the URV Dev shortcut on your desktop.
pause
exit /b 0
