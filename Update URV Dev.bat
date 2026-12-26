@echo off
setlocal
cd /d "%~dp0"
if not exist ".git" (
  echo This URV-Dev folder is not connected to GitHub yet.
  echo Run "Connect URV Dev to GitHub.bat" first.
  pause
  exit /b 1
)
if not exist "dev\.venv\Scripts\python.exe" (
  echo The Python environment is missing.
  echo Run "Setup URV Dev.bat" first.
  pause
  exit /b 1
)
where git >nul 2>nul
if errorlevel 1 (
  echo Git was not found. Install Git for Windows first.
  pause
  exit /b 1
)
echo Fetching the latest changes from GitHub...
git fetch origin
if errorlevel 1 (
  echo Could not fetch from GitHub.
  echo Check your internet connection and GitHub sign-in. URV files were not changed.
  pause
  exit /b 1
)
echo Updating files to match origin/main...
git pull --ff-only origin main
if errorlevel 1 (
  echo Could not update from GitHub.
  echo Local changes or a branch problem blocked the update. URV files were not replaced.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$root = (Get-Location).Path; $lock = Join-Path $root 'dev\requirements-win.lock'; $stamp = Join-Path $root 'dev\.venv\.requirements-sha256'; $hash = (Get-FileHash -LiteralPath $lock -Algorithm SHA256).Hash; $old = if (Test-Path -LiteralPath $stamp) { (Get-Content -LiteralPath $stamp -Raw).Trim() } else { '' }; if ($old -ne $hash) { Write-Host 'Installing updated dependencies...'; & (Join-Path $root 'dev\.venv\Scripts\python.exe') -m pip install --require-hashes --only-binary=:all: -r $lock; if ($LASTEXITCODE -ne 0) { exit 1 }; Set-Content -LiteralPath $stamp -Value $hash -NoNewline }"
if errorlevel 1 (
  echo Could not install the updated dependencies.
  pause
  exit /b 1
)
if exist "%~dp0create_shortcut.vbs" wscript.exe //B //Nologo "%~dp0create_shortcut.vbs"
if exist "%~dp0start_urv_dev.vbs" wscript.exe //B //Nologo "%~dp0start_urv_dev.vbs"
exit /b 0
