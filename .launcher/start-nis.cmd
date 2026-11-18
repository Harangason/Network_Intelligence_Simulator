@echo off
title NIS - NetworkIS
cd /d "%~dp0.."
call "%~dp0..\start-networkis.bat"
set "RC=%ERRORLEVEL%"
echo.
echo NIS-Start beendet mit Code %RC%
pause
