@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DPN Aqua Labs Mobile - Android APK Builder
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_android.ps1"
echo.
echo ============================================================
echo Android build finished. Review the messages above.
echo ============================================================
pause
