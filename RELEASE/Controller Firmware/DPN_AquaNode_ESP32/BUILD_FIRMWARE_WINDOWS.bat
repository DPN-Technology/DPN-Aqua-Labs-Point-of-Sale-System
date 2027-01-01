@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DPN AquaNode ESP32 Firmware Builder
cls
echo ===============================================================
echo        DPN AQUANODE ESP32 - FIRMWARE BUILD / FLASH
echo ===============================================================
echo.
if not exist "include\dpn_config.h" (
  copy /Y "include\dpn_config.example.h" "include\dpn_config.h" >nul
  echo Created include\dpn_config.h from the example.
  echo Edit that file before flashing real hardware.
  echo.
)
where pio >nul 2>nul
if errorlevel 1 (
  echo ERROR: PlatformIO CLI ^(pio^) was not found.
  echo Install PlatformIO Core or the PlatformIO VS Code extension, then reopen this file.
  echo.
  pause
  exit /b 1
)
echo [1/2] Building firmware...
pio run
if errorlevel 1 goto :failed
echo.
choice /M "Build succeeded. Flash the connected ESP32 now"
if errorlevel 2 goto :done
echo [2/2] Uploading firmware...
pio run -t upload
if errorlevel 1 goto :failed
echo.
echo Firmware upload completed.
goto :done
:failed
echo.
echo BUILD / FLASH FAILED. Review the error above.
:done
echo.
pause
endlocal
