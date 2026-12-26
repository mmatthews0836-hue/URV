@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>nul
if errorlevel 1 (
  echo Git was not found. Install Git for Windows first, then run this file again.
  echo Download: https://git-scm.com/download/win
  pause
  exit /b 1
)
if exist ".git" (
  echo This folder is already connected to GitHub.
  echo Checking the main branch and upstream setting...
  git remote get-url origin >nul 2>nul
  if errorlevel 1 (
    git remote add origin https://github.com/mmatthews0836-hue/URV.git
  ) else (
    git remote set-url origin https://github.com/mmatthews0836-hue/URV.git
  )
  if errorlevel 1 (
    echo Could not configure the GitHub remote.
    pause
    exit /b 1
  )
  git fetch origin
  if errorlevel 1 (
    echo Could not read GitHub. Sign in to GitHub when asked, then run this file again.
    pause
    exit /b 1
  )
  git checkout -B main
  if errorlevel 1 (
    echo Could not switch to the main branch.
    pause
    exit /b 1
  )
  git branch --set-upstream-to=origin/main main
  if errorlevel 1 (
    echo Could not set the upstream branch to origin/main.
    pause
    exit /b 1
  )
  echo The folder is ready on branch main. Use "Update URV Dev.bat" to get updates.
  pause
  exit /b 0
)
echo Connecting this folder to GitHub...
echo GitHub files will replace tracked URV files. The dev\.venv folder stays intact.
git init
if errorlevel 1 (
  echo Could not create the Git repository.
  pause
  exit /b 1
)
git remote get-url origin >nul 2>nul
if errorlevel 1 (
  git remote add origin https://github.com/mmatthews0836-hue/URV.git
) else (
  git remote set-url origin https://github.com/mmatthews0836-hue/URV.git
)
if errorlevel 1 (
  echo Could not configure the GitHub remote.
  pause
  exit /b 1
)
git fetch origin
if errorlevel 1 (
  echo Could not read GitHub. Sign in to GitHub when asked, then run this file again.
  pause
  exit /b 1
)
git checkout -B main
if errorlevel 1 (
  echo Could not create the main branch.
  pause
  exit /b 1
)
git reset --hard origin/main
if errorlevel 1 (
  echo Could not update the files from GitHub.
  pause
  exit /b 1
)
git branch --set-upstream-to=origin/main main
if errorlevel 1 (
  echo Could not set the upstream branch to origin/main.
  pause
  exit /b 1
)
echo Connected on branch main, tracking origin/main.
echo Use "Update URV Dev.bat" from now on.
pause
exit /b 0
