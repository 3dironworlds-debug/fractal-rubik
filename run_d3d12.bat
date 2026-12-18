@echo off
cd /d "%~dp0"
call "%~dp0run.bat" --backend d3d12 %*
