@echo off
setlocal
title Jio STB Extract TR-069 Credentials
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

color 0E
echo ========================================================
echo   Extracting Jio STB Device Profile & TR-069 Credentials
echo               Created by : MRVIDH
echo ========================================================
echo.

set "PATH=%~dp0bin;C:\Program Files\Python312;C:\Program Files\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

where python >nul 2>&1
if errorlevel 1 goto :no_python

python "%~dp0dump_credentials.py" %*

echo.
echo Press any key to exit...
pause >nul
exit /b 0

:no_python
echo [!] Python 3 not detected in PATH. Please install Python.
pause
exit /b 1
