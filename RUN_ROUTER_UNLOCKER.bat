@echo off
setlocal
cd /d "%~dp0"
title MRvidh STB Direct Router Unlocker
color 0A

REM ========================================================
REM Script by : MRVIDH
REM YouTube   : www.youtube.com/@mrvidh
REM ========================================================

echo ==============================================================================
echo                MRvidh STB Direct Router Unlocker (AIO Zero-Dep)
echo                 Created by : MRVIDH (www.youtube.com/@mrvidh)
echo ==============================================================================
echo.
python router_unlocker.py %*
echo.
pause
