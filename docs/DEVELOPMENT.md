# DPN Aqua Labs Development

## Requirements

- Windows for the desktop application and local Windows build validation.
- Python 3.11 or 3.12 for the supported CI matrix.
- Python 3.14 is also used for isolated local validation.
- Node.js for PWA and website JavaScript regressions.
- Android SDK 36 and JDK 17 for Android debug builds.
- A temporary application-data directory for every test run.

## Desktop setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r website/requirements.txt
python launcher.py
```

Do not run tests against a live store database. Set `DPN_FORCE_LOCAL_DATABASE=1` and point `LOCALAPPDATA`, `APPDATA`, `USERPROFILE`, and `HOME` at a new temporary directory.

## Tests

Run the core suite:

```powershell
python tools/run_tests.py
```

Compile Python sources:

```powershell
python -m compileall -q app tools tests website .github/scripts launcher.py
```

Validate JavaScript:

```powershell
node --check mobile_web/app.js
node --check website/static/site.js
```

## Website

```powershell
python -m uvicorn website.app:app --host 127.0.0.1 --port 8000
```

Use an ephemeral `DPN_WEB_ADMIN_PASSWORD` and `DPN_WEB_SECRET` for local testing.

## Android

The Android project includes a Gradle 9.6 wrapper:

```powershell
cd mobile_android/DPN_Aqua_Labs_Mobile
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat assembleDebug
```

The debug APK is written under `app/build/outputs/apk/debug/app-debug.apk`. Do not add signing keys or production credentials to the repository.

## Store Hub

Use only isolated loopback databases and temporary pairing secrets for development. Physical printers, drawers, payment terminals, sensors, and Android devices require separate manual validation.

## Safe change process

1. Work on the active feature branch.
2. Map the owning module before editing layered `modern_ui_v*` overlays.
3. Add a regression test for financial, inventory, authentication, or database behavior.
4. Run the narrow test first, then the complete suite.
5. Update architecture, API, testing, or operations documentation with implementation changes.
6. Never point tests at a real store database or trigger physical hardware.
