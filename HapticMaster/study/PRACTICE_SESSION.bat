@echo off
title Study session PRACTICE (stand-in): keep this window open (closing it ends the program at once)
rem The same program on the stand-in (study\README.md): no robot, made-up EMG and sync, a cartoon hand that sands by
rem itself; you press the keys. Data in study\dry_runs\<code>. Double-click, type the code, Enter.
rem Switches pass on from a terminal, for example: PRACTICE_SESSION.bat --sound (the ticks and beeps aloud).
rem Keep this window open while a session runs, as at the robot (START_SESSION.bat says why).
cd /d "%~dp0.."
set "CODE="
:ask
set /p "CODE=Code (P01 to P12, PILOT1 to PILOT4, REH1 to REH4): "
if not defined CODE goto ask
echo Do not close this window while the session runs: that ends the program at once (a round still on then ends
echo by itself and saves, and starting the same code again resumes the session). Q, then Y, in the laptop window ends it.
python study\session.py "%CODE%" --stand-in %*
echo.
pause
