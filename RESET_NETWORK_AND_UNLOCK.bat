@echo off
setlocal enabledelayedexpansion
title MRvidh_STB - Reset Network to Router & Unlock
cd /d "%~dp0"

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

echo ========================================================
echo       MRvidh_STB: Reset Network to Router & Unlock
echo ========================================================
echo.

REM [1/4] Check Admin Privileges
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] Requesting Administrator Privileges...
    powershell -Command "Start-Process cmd -ArgumentList '/c \"\"%~f0\"\"' -Verb RunAs"
    exit /b
)
echo [OK] Running with Administrator Privileges.

REM [2/4] Clear any leftover firewall isolation rules from direct P2P lab
echo [*] Removing leftover firewall block rules...
netsh advfirewall firewall delete rule name="LocalLab-Isolate-Subnet" >nul 2>&1
netsh advfirewall firewall delete rule name="LocalLab-Block-Port443" >nul 2>&1
netsh advfirewall firewall delete rule name="LocalLab-Allow-Inbound-UDP" >nul 2>&1
netsh advfirewall firewall delete rule name="LocalLab-Allow-Inbound-TCP" >nul 2>&1
netsh advfirewall firewall delete rule name="Block 443 Noise" >nul 2>&1
powershell -NoProfile -Command "Get-NetFirewallRule -DisplayName 'LocalLab*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule" >nul 2>&1

REM Ensure ports 53, 80, 8443, 9443, 5555 are open inbound
netsh advfirewall firewall add rule name="MRvidh_AIO_Inbound_TCP" dir=in action=allow protocol=TCP localport=53,80,7443,7547,8080,8443,9443,5555 profile=any >nul 2>&1
netsh advfirewall firewall add rule name="MRvidh_AIO_Inbound_UDP" dir=in action=allow protocol=UDP localport=53,67,123 profile=any >nul 2>&1

REM [3/4] Reset Ethernet Adapter from static 192.168.50.1 back to Router DHCP
echo [*] Resetting Ethernet Adapter back to Router DHCP...
python "%~dp0direct_ethernet.py" --restore >nul 2>&1
netsh interface ipv4 set address "Ethernet" dhcp >nul 2>&1
netsh interface ipv4 set dns "Ethernet" dhcp >nul 2>&1
netsh interface portproxy reset >nul 2>&1

REM Free port 53 from Windows ICS
echo [*] Stopping Windows ICS (SharedAccess) to free Port 53...
net stop SharedAccess >nul 2>&1

REM [4/4] Launch Workstation in Router Mode
echo.
echo [✓] Network successfully restored to your Router!
echo [*] Launching Master All-in-One Workstation...
echo.
set "PATH=%~dp0bin;%PATH%"
python "%~dp0mrvidh_stb_aio.py"

pause
