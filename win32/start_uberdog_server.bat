@echo off
title Open Toontown - UberDOG Server
cd /d "%~dp0.."

rem Panda3D Python: PPYTHON_PATH (optional, absolute or repo-relative) else the bundled copy.
set "PPYTHON_PATH="
if exist PPYTHON_PATH set /P PPYTHON_PATH=<PPYTHON_PATH
if defined PPYTHON_PATH if not exist "%PPYTHON_PATH%" set "PPYTHON_PATH="
if not defined PPYTHON_PATH set "PPYTHON_PATH=%CD%\Panda3D-1.11.0-x64\python\ppython.exe"
if not exist "%PPYTHON_PATH%" (
    echo Could not find Panda3D Python at "%PPYTHON_PATH%".
    pause
    exit /b 1
)

"%PPYTHON_PATH%" -m toontown.uberdog.UDStart --base-channel 1000000 ^
               --max-channels 999999 --stateserver 4002 ^
               --messagedirector-ip 127.0.0.1:7199 ^
               --eventlogger-ip 127.0.0.1:7197
pause
