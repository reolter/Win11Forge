@echo off
title MRvidh_STB - Set TV Home as Default Launcher
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

cls
color 0B
echo ======================================================================
echo           MRvidh_STB: SET TV HOME AS DEFAULT LAUNCHER
echo                 Created by : MRVIDH (www.youtube.com/@mrvidh)
echo ======================================================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in system PATH!
    pause
    exit /b 1
)

python "%~dp0set_tvhome_launcher.py" %*

echo.
echo Press any key to return...
pause >nul
