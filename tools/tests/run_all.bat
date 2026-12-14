@echo off
REM Regression tests for the custom Toon colors / glove shop feature.
REM Run from anywhere; paths resolve relative to this script.
setlocal
set "PPYTHON=%~dp0..\..\Panda3D-1.11.0-x64\python\ppython.exe"
set "TESTS=%~dp0."

echo === ToonDNA custom color round-trip ===
"%PPYTHON%" "%TESTS%\test_custom_colors_dna.py"
if errorlevel 1 goto fail

echo.
echo === Custom color security (clothing shop bypass) ===
"%PPYTHON%" "%TESTS%\test_custom_colors_security.py"
if errorlevel 1 goto fail

echo.
echo === Glove shop NPC registration ===
"%PPYTHON%" "%TESTS%\test_glove_shop.py"
if errorlevel 1 goto fail

echo.
echo === Building startup reset ===
"%PPYTHON%" "%TESTS%\test_building_startup_reset.py"
if errorlevel 1 goto fail

echo.
echo === Quiet-zone interest ordering ===
"%PPYTHON%" "%TESTS%\test_quiet_zone_interest.py"
if errorlevel 1 goto fail

echo.
echo === Cogdominium Field Offices ===
"%PPYTHON%" "%TESTS%\test_field_office.py"
if errorlevel 1 goto fail

echo.
echo === Toon spectating ===
"%PPYTHON%" "%TESTS%\test_spectate.py"
if errorlevel 1 goto fail

echo.
echo === Elevator lifecycle ===
"%PPYTHON%" "%TESTS%\test_elevator_lifecycle.py"
if errorlevel 1 goto fail

echo.
echo === Door reset and battle-request recovery ===
"%PPYTHON%" "%TESTS%\test_door_battle_request_recovery.py"
if errorlevel 1 goto fail

echo === Linux server controller ===
"%PPYTHON%" "%TESTS%\test_linux_server_control.py"
if errorlevel 1 goto fail

echo ALL SUITES PASSED
exit /b 0

:fail
echo.
echo A SUITE FAILED
exit /b 1
