@echo off
setlocal

rem Current public Toontown server address
rem Set this to your server's public address.
set "GAME_SERVER=127.0.0.1:7198"

rem Launch start_game.bat relative to THIS batch file, not the current CMD folder.
if exist "%~dp0start_game.bat" (
    call "%~dp0start_game.bat" login
    exit /b %ERRORLEVEL%
)

rem Also support this launcher being one folder below start_game.bat.
if exist "%~dp0..\start_game.bat" (
    call "%~dp0..\start_game.bat" login
    exit /b %ERRORLEVEL%
)

echo ERROR: Could not find start_game.bat.
echo Put ConnectTTServer.bat in the same folder as start_game.bat,
echo or one folder below it.
pause
exit /b 1
