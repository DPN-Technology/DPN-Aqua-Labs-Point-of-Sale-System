@echo off
setlocal
cd /d "%~dp0\.."
if not exist website\.web_env\Scripts\python.exe (
  echo Website environment not installed. Run website\install_website.bat first.
  pause
  exit /b 1
)
for /f "tokens=2 delims==" %%A in ('findstr /b "DPN_WEB_HOST=" website\.env') do set WEBHOST=%%A
for /f "tokens=2 delims==" %%A in ('findstr /b "DPN_WEB_PORT=" website\.env') do set WEBPORT=%%A
if "%WEBHOST%"=="" set WEBHOST=0.0.0.0
if "%WEBPORT%"=="" set WEBPORT=8088
website\.web_env\Scripts\python.exe -m uvicorn website.app:app --host %WEBHOST% --port %WEBPORT%
pause
