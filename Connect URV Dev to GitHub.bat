@echo off
setlocal
cd /d "%~dp0"
if exist ".git" (
  echo This folder is already connected to GitHub.
  echo Use "Update URV Dev.bat" to get updates.
  pause
  exit /b 0
)
where git >nul 2>nul
if errorlevel 1 (
  echo Git was not found. Install Git for Windows first, then run this file again.
  echo Download: https://git-scm.com/download/win
  pause
  exit /b 1
)
echo Connecting this folder to GitHub...
git init
git remote add origin https://github.com/mmatthews0836-hue/URV.git
git fetch origin
if errorlevel 1 (
  echo Could not read GitHub. Sign in to GitHub when asked, then run this file again.
  pause
  exit /b 1
)
git reset --hard origin/main
if errorlevel 1 (
  echo Could not update the files from GitHub.
  pause
  exit /b 1
)
echo Connected. Use "Update URV Dev.bat" from now on.
pause
exit /b 0
