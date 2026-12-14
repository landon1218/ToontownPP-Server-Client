@echo off
setlocal
title Open Toontown - Game Client

rem Resolve the folder containing this script.
set "SCRIPT_DIR=%~dp0"

rem Find the Open Toontown project root by looking for the bundled Panda3D.
set "PROJECT_ROOT="

if exist "%SCRIPT_DIR%Panda3D-1.11.0-x64\python\ppython.exe" set "PROJECT_ROOT=%SCRIPT_DIR%"
if not defined PROJECT_ROOT if exist "%SCRIPT_DIR%..\Panda3D-1.11.0-x64\python\ppython.exe" set "PROJECT_ROOT=%SCRIPT_DIR%.."
if not defined PROJECT_ROOT if exist "%SCRIPT_DIR%..\..\Panda3D-1.11.0-x64\python\ppython.exe" set "PROJECT_ROOT=%SCRIPT_DIR%..\.."


if not defined PROJECT_ROOT (
    echo ERROR: Could not locate bundled Panda3D.
    echo Expected to find:
    echo   Panda3D-1.11.0-x64\python\ppython.exe
    echo.
    echo Script location:
    echo   %SCRIPT_DIR%
    pause
    exit /b 1
)

for %%I in ("%PROJECT_ROOT%") do set "PROJECT_ROOT=%%~fI"
set "PPYTHON_PATH=%PROJECT_ROOT%\Panda3D-1.11.0-x64\python\ppython.exe"

if not exist "%PPYTHON_PATH%" (
    echo ERROR: Panda3D executable still not found:
    echo   %PPYTHON_PATH%
    pause
    exit /b 1
)

pushd "%PROJECT_ROOT%"

if /i "%~1"=="login" (
    echo Starting at the login screen ^(no auto-login^).
) else (
    set "LOGIN_TOKEN=dev"
)

echo Project root: %CD%
echo Panda3D:     %PPYTHON_PATH%
echo Game server: %GAME_SERVER%
echo.

"%PPYTHON_PATH%" -m toontown.launcher.QuickStartLauncher
set "EXITCODE=%ERRORLEVEL%"

popd
echo.
echo Launcher exited with code %EXITCODE%.
pause
exit /b %EXITCODE%
