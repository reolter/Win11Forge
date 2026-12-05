@echo off
setlocal
title Jio STB Ad-Killer & DNS Verifier
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

color 0A
echo ========================================================
echo       Jio STB Ad-Killer & DNS Verifier
echo               Created by : MRVIDH
echo       YouTube : www.youtube.com/@mrvidh
echo ========================================================
echo.

set "PATH=%~dp0bin;C:\Program Files\Python312;C:\Program Files\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

where python >nul 2>&1
if errorlevel 1 goto :no_python

echo [*] Launching Jio STB Ad-Killer...
echo.
python "%~dp0stb_adblock_setup.py" %*

echo.
echo Press any key to exit...
pause >nul
exit /b 0

:no_python
echo [!] Python 3 not detected in PATH. Please install Python.
pause
exit /b 1
