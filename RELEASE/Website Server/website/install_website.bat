@echo off
setlocal
cd /d "%~dp0\.."
echo ===============================================================
echo        DPN AQUA LABS - SELF-HOSTED WEBSITE INSTALLER
echo ===============================================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher not found. Install Python 3.12 x64 first or use winget:
  echo winget install Python.Python.3.12
  pause
  exit /b 1
)
if not exist website\.web_env py -3.12 -m venv website\.web_env
call website\.web_env\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r website\requirements.txt
python website\configure_website.py
if errorlevel 1 pause & exit /b 1
echo.
echo Setup complete. Run website\start_website.bat
pause
