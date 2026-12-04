@echo off
title Signal check PRACTICE
mode con: cols=90 lines=38 >nul 2>&1
rem Rehearse what a problem looks like: here the biceps pair is noisy. Other kinds: --bad loose, flat, hum, swap.
cd /d "%~dp0..\..\emg"
".venv\Scripts\python.exe" signal_check.py --practice --participant P00 --bad noisy
echo.
pause
