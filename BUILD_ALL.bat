@echo off
setlocal
cd /d "%~dp0"
title ClubAdmin 1.7 - Full Installer Build
powershell.exe -NoProfile -File "%~dp0build_all.ps1"
if errorlevel 1 (
  echo Build failed. See the error above.
  pause
  exit /b 1
)
explorer "%CD%\dist"
echo SUCCESS. Installer and portable EXE are in dist.
pause
