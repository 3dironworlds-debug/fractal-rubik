@echo off
cd /d "%~dp0"
call "%~dp0run.bat" --self-test
if errorlevel 1 exit /b 1
echo Tests passed.
pause
