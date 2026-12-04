@echo off
title Force zero check
rem Step S2 of the session protocol: how far off zero is the force sensor? Hands off the handle, double-click this file.
cd /d "%~dp0..\.."
python hm_force_zero_check.py
echo.
pause
