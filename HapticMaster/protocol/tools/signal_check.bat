@echo off
title Signal check
mode con: cols=90 lines=38 >nul 2>&1
rem Step 2.9 of the session protocol: signal check on every muscle. Double-click this file.
cd /d "%~dp0..\..\emg"
".venv\Scripts\python.exe" signal_check.py
echo.
pause
