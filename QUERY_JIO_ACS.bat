@echo off
setlocal
title Query Real Jio ACS Directly
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

color 0B
echo ========================================================
echo       QUERY REAL JIO TR-069 ACS (RESEARCH TOOL)
echo               Created by : MRVIDH
echo ========================================================
echo.
echo [i] Queries Jio upstream ACS (49.40.134.113:8443) using
echo     device_credentials.json without needing the STB.
echo.

set "PATH=%~dp0bin;C:\Program Files\Python312;C:\Program Files\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

where python >nul 2>&1
if errorlevel 1 goto :no_python

python -c "import requests" >nul 2>&1
if errorlevel 1 (
    echo [*] Installing required Python library: requests...
    python -m pip install requests --disable-pip-version-check
)

set /p SVER="Enter Software Version to spoof [Default: STB-JHSD200-11.1.0]: "
if "%SVER%"=="" set SVER=STB-JHSD200-11.1.0

echo.
echo [*] Querying Jio ACS with version: %SVER%
python "%~dp0query_acs_direct.py" "%SVER%"

echo.
echo Press any key to exit...
pause >nul
exit /b 0

:no_python
echo [!] Python 3 not detected in PATH. Please install Python.
pause
exit /b 1
