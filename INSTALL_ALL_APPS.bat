@echo off
setlocal
title MRvidh STB Sideload All APKs
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

color 0A
echo ========================================================
echo       MRvidh_STB Sideload All Bundled APKs
echo               Created by : MRVIDH
echo       YouTube : www.youtube.com/@mrvidh
echo ========================================================
echo.

REM Setup Environment Paths
set "PATH=%~dp0bin;C:\Program Files\Python312;C:\Program Files\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

REM Check Python Installation
where python >nul 2>&1
if errorlevel 1 goto :no_python

echo [*] Launching Universal APK Batch Sideload...
echo.
python "%~dp0install_all_apks.py" %*

echo.
echo Press any key to exit...
pause >nul
exit /b 0

:no_python
echo [!] Python 3 is not detected in your system PATH.
echo     Please install Python from https://www.python.org/
echo.
pause
exit /b 1
