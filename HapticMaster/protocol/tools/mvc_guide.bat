@echo off
title MVC guide
mode con: cols=90 lines=38 >nul 2>&1
rem Step 3 of the session protocol: the MVC, one step at a time. Double-click this file.
cd /d "%~dp0..\..\emg"
".venv\Scripts\python.exe" mvc_guide.py
echo.
pause
