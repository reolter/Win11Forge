@echo off
setlocal
title MRvidh_STB - Direct Ethernet P2P ADB Unlock & Repurpose
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

REM [1] Ensure Administrator Privileges (Required for Direct Ethernet 192.168.50.1 IP & Firewall)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo ======================================================================
    echo  [!] Requesting Administrator Privileges...
    echo      Windows requires administrator rights to configure the Ethernet
    echo      adapter IP (192.168.50.1) and allow inbound STB handshake ports.
    echo ======================================================================
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process cmd.exe -ArgumentList '/c \"\"%~f0\"\" %*' -Verb RunAs"
    exit /b
)

color 0B
echo ======================================================================
echo    MRvidh_STB: DIRECT P2P ETHERNET ADB UNLOCK & REPURPOSE
echo               Created by : MRVIDH (YouTube: @mrvidh)
echo ======================================================================
echo.
echo [*] Mode: Direct RJ45 Ethernet cable connected between PC and Jio STB.
echo [*] Subnet: 192.168.50.1 (PC Lab) ^<-^> 192.168.50.2 (STB)
echo.

REM [2] Setup Environment Paths
set "PATH=%~dp0bin;C:\Program Files\Python312;C:\Program Files\Python312\Scripts;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

REM [3] Check Python Installation
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python 3 not detected in system PATH!
    echo         Please install Python 3.10+ from https://www.python.org/
    pause
    exit /b 1
)

REM Check and Auto-Install Python Dependencies
python -c "import Crypto, requests" >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo [*] Checking and installing required Python libraries...
    python -m pip install -r "%~dp0requirements.txt" --disable-pip-version-check
)

REM [4] Launch Master Workstation in Direct Ethernet Mode
python "%~dp0mrvidh_stb_aio.py" --ethernet %*

echo.
echo ======================================================================
echo  Direct Ethernet session finished.
echo ======================================================================
pause
