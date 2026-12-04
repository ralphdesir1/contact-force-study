@echo off
title MVC guide PRACTICE
mode con: cols=90 lines=38 >nul 2>&1
rem Rehearse the MVC at home: made-up signals, no Porti7, rests of 5 s, nothing saved in recordings.
cd /d "%~dp0..\..\emg"
".venv\Scripts\python.exe" mvc_guide.py --practice --fast --participant P00
echo.
pause
