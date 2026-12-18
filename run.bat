@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Fractal Rubik - Stage 04.1

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "scripts\bootstrap.py"
    if errorlevel 1 goto :FAIL
    goto :START
)

where py >nul 2>&1
if not errorlevel 1 (
    py -3.13 -c "import sys; assert sys.maxsize>2**32" >nul 2>&1
    if not errorlevel 1 (
        py -3.13 "scripts\bootstrap.py"
        if errorlevel 1 goto :FAIL
        goto :START
    )
    py -3.12 -c "import sys; assert sys.maxsize>2**32" >nul 2>&1
    if not errorlevel 1 (
        py -3.12 "scripts\bootstrap.py"
        if errorlevel 1 goto :FAIL
        goto :START
    )
    py -3.11 -c "import sys; assert sys.maxsize>2**32" >nul 2>&1
    if not errorlevel 1 (
        py -3.11 "scripts\bootstrap.py"
        if errorlevel 1 goto :FAIL
        goto :START
    )
)

where python >nul 2>&1
if not errorlevel 1 (
    python "scripts\bootstrap.py"
    if errorlevel 1 goto :FAIL
    goto :START
)

echo ERROR: Install 64-bit Python 3.11 - 3.13 and enable Python Launcher.
goto :FAIL

:START
".venv\Scripts\python.exe" "main.py" %*
if errorlevel 1 goto :FAIL
exit /b 0

:FAIL
echo.
echo Fractal Rubik could not start. Read README.fa.md and logs\last_error.log.
pause
exit /b 1
