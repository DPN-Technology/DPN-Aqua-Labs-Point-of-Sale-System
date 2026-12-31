# DPN Aqua Labs Testing Guide

## Core suite

Create an isolated environment and run:

```powershell
python tools/run_tests.py
python -m compileall -q app tools tests website .github/scripts launcher.py
node --check mobile_web/app.js
node --check website/static/site.js
python tools/check_documentation_links.py
```

Tests must use temporary `LOCALAPPDATA`, `APPDATA`, `USERPROFILE`, and `HOME` directories with `DPN_FORCE_LOCAL_DATABASE=1`. Never target a real store database or use production credentials.

## Android

```powershell
cd mobile_android/DPN_Aqua_Labs_Mobile
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat assembleDebug
.\gradlew.bat assembleRelease
```

A debug build proves compilation. Emulator and physical-device tests are separate and must cover lifecycle, pairing, login, scanner, camera permission, connectivity, and reconnection.

## Hardware

Automated diagnostics and checkout tests use mocks. The following require manual confirmation:

- Windows printer detection and test print.
- ESC/POS drawer pulse.
- Barcode/QR scanner input.
- Payment terminal configuration and provider-certified test environment.
- Camera and flashlight behavior on Android.
- Sensors and physical aquarium equipment.

Never use real payment authorizations or activate physical devices during automated tests.

## Website

Start with an ephemeral database and credentials:

```powershell
python -m uvicorn website.app:app --host 127.0.0.1 --port 8000
```

Test `/health`, public catalog/cart/checkout, order retry, admin authentication, and OpenAPI routes. Production secrets must not be reused in local tests.
