@echo off
title Signal check PRACTICE
mode con: cols=90 lines=38 >nul 2>&1
rem Rehearse the signal check at home: made-up signals, no Porti7, nothing saved in recordings.
cd /d "%~dp0..\..\emg"
".venv\Scripts\python.exe" signal_check.py --practice --participant P00
echo.
pause
