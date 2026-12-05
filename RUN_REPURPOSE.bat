@echo off
setlocal
cd /d "%~dp0"
title MRvidh STB AIO Repurposing Workstation
color 0B

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

echo ==============================================================================
echo                MRvidh STB All-in-One Repurposing Workstation
echo                 Created by : MRVIDH (www.youtube.com/@mrvidh)
echo ==============================================================================
echo.
if "%~1"=="" (
    python finalize_setup.py
) else (
    python finalize_setup.py %*
)
echo.
pause
