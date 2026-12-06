@echo off
cd /d "%~dp0"
if not exist backend\dist\ClubAdminService\ClubAdminService.exe (
 echo Run build_exe.bat first.
 pause
 exit /b 1
)
call npm start
pause
