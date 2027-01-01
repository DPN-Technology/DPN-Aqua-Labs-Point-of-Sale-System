@echo off
rem ---------------------------------------------------------------------------
rem DPN Aqua Labs Windows builder safety host
rem
rem A double-clicked .bat normally runs under CMD /C, so an unexpected parser or
rem child-process failure can make the console vanish before the user can read it.
rem The outer invocation immediately enters a nested CMD /K host.  /K stays open
rem even after this batch returns, which guarantees build errors remain visible.
rem ---------------------------------------------------------------------------
if /I "%~1"=="--dpn-build-inner" goto :dpn_build_inner

echo Starting DPN Aqua Labs Windows Release Builder...
echo This build console is protected from silently closing.
echo When the build finishes, type EXIT to close the protected console.
echo.
"%ComSpec%" /D /K ""%~f0" --dpn-build-inner"
exit /b %errorlevel%

:dpn_build_inner
@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "DPN_BUILD_LOG=%CD%\BUILD_LOGS\last_build.log"
if not exist "%CD%\BUILD_LOGS" mkdir "%CD%\BUILD_LOGS" >nul 2>&1
if exist "%DPN_BUILD_LOG%" copy /Y "%DPN_BUILD_LOG%" "%CD%\BUILD_LOGS\previous_build.log" >nul 2>&1
>"%DPN_BUILD_LOG%" echo DPN Aqua Labs v2.21.7 Windows build log
>>"%DPN_BUILD_LOG%" echo Project: %CD%
>>"%DPN_BUILD_LOG%" echo Started: %DATE% %TIME%
>>"%DPN_BUILD_LOG%" echo.

cls
echo ============================================================
echo DPN Aqua Labs v2.21.7 - Verified Windows Release Builder
echo ============================================================
echo.
echo IMPORTANT:
echo   This build is pinned to CPython 3.12 x64 for release stability.
echo   Do NOT run anything from a PyInstaller build/work directory.
echo   Only use the EXE in RELEASE or the generated installer.
echo.
echo Build log:
echo   %DPN_BUILD_LOG%
echo.

set "PYTHON="
set "PYTHON_ARGS="
rem PySide6 ships deeply nested QML build artifacts. Putting the virtual
rem environment inside the downloaded project can exceed the classic Windows
rem MAX_PATH limit and makes pip report misleading "No such file or directory"
rem errors. Keep every temporary build path deliberately short.
set "BUILDROOT=%TEMP%\DPNAL2200"
set "VENV=%BUILDROOT%\venv"
set "PYIWORK=%BUILDROOT%\pyiwork"
set "PYISPEC=%BUILDROOT%\spec"
set "DIST=%BUILDROOT%\dist"
set "RELEASE=%CD%\RELEASE"
set "PROJECT_ROOT=%CD%"
set "APP_LOGO=%PROJECT_ROOT%\assets\dpn_aqua_labs_logo.png"
set "APP_ICON=%PROJECT_ROOT%\assets\dpn_aqua_labs.ico"
set "PYINSTALLER_SPEC=%PROJECT_ROOT%\installer\windows_version_info.txt"

rem ------------------------------------------------------------
rem Locate CPython 3.12 specifically. Python 3.14 is intentionally
rem rejected here because the previous build was created with 3.14 and
rem could produce a package referencing python314.dll from a work tree.
rem ------------------------------------------------------------
where py.exe >nul 2>&1
if not errorlevel 1 (
    py.exe -3.12 -c "import struct,sys; assert struct.calcsize('P')*8 == 64; assert sys.version_info[:2] == (3,12)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON=py.exe"
        set "PYTHON_ARGS=-3.12"
    )
)

if not defined PYTHON (
    for /f "delims=" %%P in ('dir /b /s "%LocalAppData%\Programs\Python\Python312\python.exe" 2^>nul') do (
        "%%P" -c "import struct,sys; assert struct.calcsize('P')*8 == 64; assert sys.version_info[:2] == (3,12)" >nul 2>&1
        if not errorlevel 1 (
            set "PYTHON=%%P"
            set "PYTHON_ARGS="
        )
    )
)

if not defined PYTHON (
    for /f "delims=" %%P in ('dir /b /s "%ProgramFiles%\Python312\python.exe" 2^>nul') do (
        "%%P" -c "import struct,sys; assert struct.calcsize('P')*8 == 64; assert sys.version_info[:2] == (3,12)" >nul 2>&1
        if not errorlevel 1 (
            set "PYTHON=%%P"
            set "PYTHON_ARGS="
        )
    )
)

if not defined PYTHON goto :install_python

goto :python_found

:install_python
echo ERROR: CPython 3.12 x64 was not found.
echo.
echo This builder intentionally will NOT use Python 3.14.
echo DPN Aqua Labs v2.21.7 is built with Python 3.12 x64 to prevent
echo packaged-runtime/DLL problems.
echo.
where winget.exe >nul 2>&1
if not errorlevel 1 (
    choice /C YN /N /M "Install Python 3.12 x64 with WinGet now? [Y/N]: "
    if errorlevel 2 goto :manual_python
    winget.exe install --id Python.Python.3.12 -e --architecture x64 --scope user --accept-package-agreements --accept-source-agreements
    if errorlevel 1 goto :manual_python
    echo.
    echo Python 3.12 was installed. Close this window, then run this
    echo build_windows.bat again so the Python launcher refreshes.
    pause
    exit /b 0
)

:manual_python
echo.
echo Install Python 3.12 x64 from python.org and enable the Python launcher.
echo Then run build_windows.bat again.
pause
exit /b 1

:python_found
echo [OK] CPython 3.12 x64 detected.
"%PYTHON%" %PYTHON_ARGS% --version
if errorlevel 1 goto :test_fail

rem ------------------------------------------------------------
rem Build in a clean isolated virtual environment.
rem ------------------------------------------------------------
echo.
echo [1/8] Creating clean short-path release environment...
echo       Temporary build root: %BUILDROOT%
if exist "%BUILDROOT%" rmdir /s /q "%BUILDROOT%"
mkdir "%BUILDROOT%" >nul 2>&1
if errorlevel 1 (
    echo ERROR: Could not create the short temporary build directory: %BUILDROOT%
    echo Check TEMP permissions or security software, then try again.
    goto :fail
)
if exist "%VENV%" rmdir /s /q "%VENV%"
if exist "%PYIWORK%" rmdir /s /q "%PYIWORK%"
if exist "%PYISPEC%" rmdir /s /q "%PYISPEC%"
if exist "%DIST%" rmdir /s /q "%DIST%"
if exist "%RELEASE%" rmdir /s /q "%RELEASE%"
if exist build rmdir /s /q build

rem Keep pip/wheel temporary extraction under the same short root too.
set "TMP=%BUILDROOT%\tmp"
set "TEMP=%BUILDROOT%\tmp"
mkdir "%TEMP%" >nul 2>&1

"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%PYTHON%" %PYTHON_ARGS% -m venv "%VENV%"
if errorlevel 1 goto :test_fail
set "VPY=%VENV%\Scripts\python.exe"

"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" -m pip install --upgrade --retries 5 --timeout 60 pip setuptools wheel
if errorlevel 1 goto :test_fail

echo.
echo [2/8] Installing pinned build/runtime dependencies...
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" -m pip install --prefer-binary --retries 5 --timeout 60 -r "%CD%\requirements.txt"
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" -m pip install --prefer-binary --retries 5 --timeout 60 -r "%CD%\website\requirements.txt"
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" -m pip install --prefer-binary --retries 5 --timeout 60 "pyinstaller>=6.11,<7"
if errorlevel 1 goto :test_fail

"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" -c "import sys,struct; assert sys.version_info[:2]==(3,12); assert struct.calcsize('P')*8==64"
if errorlevel 1 goto :test_fail

echo.
echo [3/8] Running source and regression tests...
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" tools\integration_test.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" tools\code_audit.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" tools\run_tests.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_STARTUP_REGRESSION.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V27.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V28.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_1.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_2.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_3.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_4.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_5.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_6.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_7.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_8.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V29_9.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V210.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2102.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2106.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2108.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2109.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2110.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2111.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2112.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2113.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2116.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2120.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2130.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2130_1.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2131.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2140.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2150.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2160.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2161.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2170.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2171.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2180.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2190.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2200.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2210.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2211.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2212.py
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2213.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2214.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2215.py
if errorlevel 1 goto :test_fail
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2216_CASH_LIVE_INSTALL_RECOVERY.py
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" QA_V2217_CASH_DIALOG_RUNTIME_FIX.py
if errorlevel 1 goto :test_fail

echo.
echo [4/8] Building application...
rem IMPORTANT: --specpath changes the working base PyInstaller uses when it
rem writes the generated .spec file. Relative asset paths can then be resolved
rem against .pyinstaller_spec instead of the project root. Use absolute paths
rem for every bundled asset so the build is independent of spec location.
if exist "%APP_LOGO%" goto :logo_found
 echo ERROR: Required asset is missing: %APP_LOGO%
 goto :package_fail
:logo_found
if exist "%APP_ICON%" goto :icon_found
 echo ERROR: Required icon is missing: %APP_ICON%
 goto :package_fail
:icon_found
echo [OK] Application assets verified.

"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%VPY%" -m PyInstaller --noconfirm --clean --windowed --onedir --noupx ^
  --name "DPN Aqua Labs" ^
  --paths "%PROJECT_ROOT%" ^
  --add-data "%PROJECT_ROOT%\assets;assets" ^
  --add-data "%PROJECT_ROOT%\mobile_web;mobile_web" ^
  --collect-all psycopg ^
  --collect-all psycopg_binary ^
  --icon "%APP_ICON%" ^
  --version-file "%PYINSTALLER_SPEC%" ^
  --workpath "%PYIWORK%" ^
  --specpath "%PYISPEC%" ^
  --distpath "%DIST%" ^
  launcher.py
if errorlevel 1 goto :pyinstaller_fail

if not exist "%DIST%\DPN Aqua Labs\DPN Aqua Labs.exe" goto :package_fail
if not exist "%DIST%\DPN Aqua Labs\_internal\python312.dll" goto :package_fail

echo [OK] EXE and python312.dll are present in the release package.

echo.
echo [5/8] Running packaged-runtime smoke test...
"%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%DIST%\DPN Aqua Labs\DPN Aqua Labs.exe" --runtime-smoke-test
if errorlevel 1 (
    echo ERROR: The packaged EXE could not load its embedded Python/Qt runtime.
    echo The release has been rejected and will not be copied to RELEASE.
    goto :package_fail
)
echo [OK] Packaged EXE launched and loaded its runtime successfully.

echo.
echo [6/8] Creating clean RELEASE folder...
mkdir "%RELEASE%" >nul 2>&1
xcopy "%DIST%\DPN Aqua Labs" "%RELEASE%\DPN Aqua Labs\" /E /I /H /Y >nul
if errorlevel 1 goto :package_fail

rem Self-hosted website bundle. This is intentionally separate from the
rem PyInstaller runtime so it can be copied to any always-on store PC/server.
mkdir "%RELEASE%\Website Server" >nul 2>&1
xcopy "%CD%\website" "%RELEASE%\Website Server\website\" /E /I /H /Y >nul
if errorlevel 1 goto :package_fail
xcopy "%CD%\app" "%RELEASE%\Website Server\app\" /E /I /H /Y >nul
if errorlevel 1 goto :package_fail
copy /Y "%CD%\VERSION" "%RELEASE%\Website Server\VERSION" >nul
copy /Y "%CD%\WEBSITE_SELF_HOSTING.md" "%RELEASE%\Website Server\WEBSITE_SELF_HOSTING.md" >nul

rem v2.21.7: ship the flashable DPN AquaNode firmware/source with every release.
mkdir "%RELEASE%\Controller Firmware" >nul 2>&1
xcopy "%CD%\controller_firmware" "%RELEASE%\Controller Firmware\" /E /I /H /Y >nul

rem v2.14: ship native Android project + one-click APK builder.
mkdir "%RELEASE%\Mobile Android" >nul 2>&1
robocopy "%CD%\mobile_android" "%RELEASE%\Mobile Android" /E /XD .gradle build intermediates outputs /XF *.apk *.aab >nul
if errorlevel 8 goto :package_fail
copy /Y "%CD%\MOBILE_ANDROID_SETUP.md" "%RELEASE%\Mobile Android\MOBILE_ANDROID_SETUP.md" >nul
copy /Y "%CD%\MOBILE_UI_v2.18.0.md" "%RELEASE%\Mobile Android\MOBILE_UI_v2.18.0.md" >nul
copy /Y "%CD%\MOBILE_COMMAND_CENTER_v2.21.0.md" "%RELEASE%\Mobile Android\MOBILE_COMMAND_CENTER_v2.21.0.md" >nul
copy /Y "%CD%\MOBILE_INVENTORY_UI_v2.21.0.md" "%RELEASE%\Mobile Android\MOBILE_INVENTORY_UI_v2.21.0.md" >nul
copy /Y "%CD%\RELEASE_NOTES_v2.21.7.md" "%RELEASE%\Mobile Android\RELEASE_NOTES_v2.21.7.md" >nul

rem Work directories are deliberately removed so there is no temporary
rem build EXE for a user to accidentally launch.
if exist "%PYIWORK%" rmdir /s /q "%PYIWORK%"
if exist "%PYISPEC%" rmdir /s /q "%PYISPEC%"
if exist build rmdir /s /q build

echo.
echo [7/8] Building Windows installer...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"

if defined ISCC (
    if not exist installer_output mkdir installer_output
    "%PYTHON%" %PYTHON_ARGS% tools\build_stream.py --log "%DPN_BUILD_LOG%" -- "%ISCC%" "%CD%\installer\DPN_Aqua_Labs.iss"
    if errorlevel 1 goto :inno_fail
    copy /Y "installer_output\DPN_Aqua_Labs_Setup_v2.21.7.exe" "%RELEASE%\DPN_Aqua_Labs_Setup_v2.21.7.exe" >nul
    echo [OK] Installer created and copied to RELEASE.
) else (
    echo [WARN] Inno Setup 6 is not installed. Portable application is ready.
)

echo.
echo [8/8] Final release validation...
if not exist "%RELEASE%\DPN Aqua Labs\DPN Aqua Labs.exe" goto :package_fail
if not exist "%RELEASE%\DPN Aqua Labs\_internal\python312.dll" goto :package_fail
if not exist "%RELEASE%\Website Server\website\start_website.bat" goto :package_fail
if not exist "%RELEASE%\Controller Firmware\DPN_AquaNode_ESP32\platformio.ini" goto :package_fail

rem Release is now self-contained; delete short-path build internals.
cd /d "%~dp0"
if exist "%BUILDROOT%" rmdir /s /q "%BUILDROOT%"

echo.
echo ============================================================
echo RELEASE SUCCESSFUL
echo ============================================================
>>"%DPN_BUILD_LOG%" echo.
>>"%DPN_BUILD_LOG%" echo RELEASE SUCCESSFUL: %DATE% %TIME%
echo.
echo USE ONLY THESE OUTPUTS:
echo.
echo Portable application:
echo   %RELEASE%\DPN Aqua Labs\DPN Aqua Labs.exe
echo.
if defined ISCC echo Installer: & echo   %RELEASE%\DPN_Aqua_Labs_Setup_v2.21.7.exe
echo Website Server: & echo   %RELEASE%\Website Server\website\install_website.bat
echo AquaNode Firmware: & echo   %RELEASE%\Controller Firmware\DPN_AquaNode_ESP32\BUILD_FIRMWARE_WINDOWS.bat
echo.
echo DO NOT run files from build, .pyinstaller_work, or .build_env.
echo Those folders are temporary build internals and are not applications.
echo.
echo Build log saved to:
echo   %DPN_BUILD_LOG%
echo.
explorer "%RELEASE%"
echo The protected CMD host will remain open after this script returns.
pause
exit /b 0

:test_fail
echo ERROR: A project regression test failed. No release was produced.
goto :fail
:pyinstaller_fail
echo ERROR: PyInstaller failed. No release was produced.
goto :fail
:package_fail
echo ERROR: Packaged runtime validation failed. No valid release was produced.
goto :fail
:inno_fail
echo ERROR: Inno Setup failed. Portable RELEASE remains available.
goto :fail
:fail
echo.
echo ============================================================
echo BUILD FAILED - no release should be distributed.
echo ============================================================
echo Temporary build files were stored under: %BUILDROOT%
echo.
echo Full diagnostic log:
echo   %DPN_BUILD_LOG%
>>"%DPN_BUILD_LOG%" echo.
>>"%DPN_BUILD_LOG%" echo BUILD FAILED: %DATE% %TIME%
>>"%DPN_BUILD_LOG%" echo Temporary build root: %BUILDROOT%
echo.
where powershell.exe >nul 2>&1
if not errorlevel 1 (
    echo ---------------- LAST BUILD LOG LINES ----------------
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Get-Content -LiteralPath $env:DPN_BUILD_LOG -Tail 80"
    echo ------------------------------------------------------
)
echo.
echo The protected CMD host will remain open after this script returns.
echo You can copy the error above or open BUILD_LOGS\last_build.log.
pause
exit /b 1
