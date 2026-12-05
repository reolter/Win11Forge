@echo off
setlocal
title MRvidh STB All-in-One Master Repurposing Workstation
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

color 0B
echo ========================================================
echo       MRvidh_STB All-in-One Master Workstation
echo               Created by : MRVIDH
echo       YouTube : www.youtube.com/@mrvidh
echo ========================================================
echo.

REM Setup Environment Paths
set "PATH=%~dp0bin;C:\Program Files\Python312;C:\Program Files\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

REM Check Administrator Status (Informational)
net session >nul 2>&1
if errorlevel 1 (
    echo [i] Running in standard user mode.
    echo     (Note: For Direct P2P Ethernet mode, right-click and 'Run as Administrator')
) else (
    echo [✓] Running with Administrator privileges.
    net stop SharedAccess >nul 2>&1
    netsh advfirewall firewall delete rule name="LocalLab-Isolate-Subnet" >nul 2>&1
)

REM Check Python Installation
where python >nul 2>&1
if errorlevel 1 (
    echo.
    echo [!] Python 3 not detected in system PATH.
    echo     Please install Python 3.10+ from https://www.python.org/
    echo.
    pause
    exit /b 1
)

REM Check and Auto-Install Python Dependencies
python -c "import Crypto, requests" >nul 2>&1
if errorlevel 1 (
    echo.
    echo [*] Checking and installing required Python libraries...
    python -m pip install -r "%~dp0requirements.txt" --disable-pip-version-check
)

echo.
echo [*] Starting All-in-One Repurposing Workstation...
echo.
python "%~dp0mrvidh_stb_aio.py" %*

if errorlevel 1 (
    echo.
    echo [!] Workstation stopped with code %errorlevel%.
)

echo.
echo Press any key to close this window...
pause >nul
