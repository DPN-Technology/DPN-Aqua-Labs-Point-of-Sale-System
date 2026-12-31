# DPN Aqua Labs coding instructions

## Architecture

- `launcher.py` owns desktop startup and initializes the database before desktop UI overlays import.
- `app/db.py` owns SQLAlchemy models and schema initialization.
- `app/modern_ui_v*.py` are active compatibility overlays. Map imports and applied overlays before editing or deleting one.
- `app/retail.py`, `app/returns_cash_office.py`, and `app/end_of_day.py` own retail, cash, and closeout rules.
- `app/mobile_api.py` hosts the mobile API and PWA, and uses the shared store database through the Store Hub.
- `app/remote_sqlite.py` implements the Store Hub database transport.
- `website/app.py` owns the FastAPI web store and uses shared POS database models.
- `mobile_android/DPN_Aqua_Labs_Mobile/` is the native Android WebView/camera client.
- `mobile_web/` is the Hub-served PWA.

## Safety rules

- Never run tests against a real store database or production credentials.
- Never perform real card charges, refunds, settlements, printer tests, drawer pulses, or sensor actions in automated tests.
- Preserve server-side authorization, financial transaction checks, inventory guards, idempotency, and audit records.
- Do not rewrite or recreate existing databases in tests.
- Preserve backward compatibility with older clients and additive schema upgrades.
- Do not commit secrets, database copies, signing keys, or runtime state.

## Validation

- Run `python tools/run_tests.py` in an isolated environment.
- Run `python -m compileall -q app tools tests website .github/scripts launcher.py`.
- Run `node --check mobile_web/app.js` and `node --check website/static/site.js`.
- Run the relevant `QA_*.py` script for cash, startup, mobile, or release-specific work.
- Android changes require `mobile_android/DPN_Aqua_Labs_Mobile/gradlew.bat assembleDebug` with `ANDROID_HOME` set to the SDK.
- Update [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), [docs/TESTING.md](../docs/TESTING.md), and subsystem documentation with implementation changes.
