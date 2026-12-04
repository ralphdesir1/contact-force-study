@echo off
title Study session: keep this window open (closing it ends the program at once)
rem The study's session program at the robot (study\README.md). Double-click, type the code, Enter.
rem Switches pass on from a terminal: START_SESSION.bat --one-of-each (the first robot run, alone: one round of each
rem kind), START_SESSION.bat --approve-build (approve a changed version again).
rem Keep this window open while a session runs (the final review's M7): closing it ends the program at once. A round
rem still on is not killed with it: its robot loop has left this window (study\round_proc.py, leave_console), ends the
rem build's way once the program is gone, and saves; starting the same code again resumes the session.
cd /d "%~dp0.."
set "CODE="
:ask
set /p "CODE=Code (P01 to P12, PILOT1 to PILOT4, REH1 to REH4): "
if not defined CODE goto ask
echo Do not close this window while the session runs: that ends the program at once (a round still on then ends
echo by itself and saves, and starting the same code again resumes the session). Q, then Y, in the laptop window ends it.
python study\session.py "%CODE%" %*
echo.
pause
