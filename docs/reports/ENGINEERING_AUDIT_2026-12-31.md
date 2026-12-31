# Engineering Audit Final Report: 2026-12-31

## Status

This report records implementation and verification completed on `feature/register-hardware-diagnostics-v1`. It is a merge-candidate report, not a claim that every physical workflow or production environment has been validated.

## Defects fixed

- Fresh database startup now initializes the schema before desktop UI overlays import.
- Website guest checkout no longer overwrites existing customer records matched by contact data.
- Website taxes, repeated lines, quantities, fulfillment, stock reservation, idempotency, and template rendering were hardened.
- Desktop, mobile, and website checkout inventory races now use conditional stock updates.
- Mobile and desktop cash checkout lock the open drawer before sale/audit writes.
- Drawer close, deposit, safe-cash, and terminal-open operations use transactional guards.
- Tender labels, refund safeguards, drawer attribution, and end-of-day readiness were corrected.
- End-of-day posting uses a duplicate-day claim and store-revision fence.
- Mobile and website retry responses use transaction-bound idempotency records.
- Mobile and website unexpected exceptions no longer expose internal database details.
- Ubuntu CI runners now install required Qt/EGL runtime libraries.
- Runtime assurance now installs website dependencies.
- Windows Hub concurrency tests use a longer isolated-subprocess timeout.
- The Android project now has a Gradle 9.6 wrapper and a successful SDK 36 debug build.
- Android WebView mixed content is denied and backup is disabled.
- A register hardware diagnostics service and manager-facing view were added.
- Documentation link validation is now available locally and in CI.

## Files created

- `app/register_hardware_diagnostics.py`
- `.github/copilot-instructions.md`
- `docs/DEVELOPMENT.md`
- `docs/decisions/2026-12-31-android-hub-connectivity.md`
- `tests/test_android_project.py`
- `tests/test_pwa_project.py`
- `tools/check_documentation_links.py`

## Android evidence

- AGP build: successful.
- Gradle: 9.6.0 wrapper.
- Android SDK: 36.
- Debug artifact: `mobile_android/DPN_Aqua_Labs_Mobile/app/build/outputs/apk/debug/app-debug.apk`.
- Debug APK size: approximately 1.62 MB.
- Android project source/resource tests: passing.

No release APK, emulator interaction, physical camera test, or physical LAN reconnection test was performed.

## Website evidence

- FastAPI/Uvicorn startup: successful with an isolated temporary SQLite database.
- `/health`: HTTP 200.
- `/`, `/shop`, `/cart`, `/checkout`, and `/openapi.json`: HTTP 200.
- OpenAPI route inventory: 18 routes.

No production deployment or public browser account was used.

## Test evidence

- Full core suite: 96 tests passed in 166.811 seconds.
- Python compilation: passed.
- JavaScript syntax: passed for the mobile PWA and website scripts.
- Documentation link validation: passed across 96 Markdown files.
- Gitleaks full-history scan: no leaks found with the narrow UUID example allowlist.
- Existing startup, cash-dialog, and cash-office QA scripts: passed in isolated data.
- Android debug and release variants: passed local Gradle builds.
- Windows CPython 3.12 PyInstaller build: passed 96 tests and all reachable QA scripts, produced a packaged EXE, and passed the packaged-runtime smoke test.
- Android, PWA, core, and documentation source tests: 9 tests passed.

## CI and workflow status

Final commit `0d665b681eabc81d87861c9bd8b33bf4ec420465` passed Android debug build, CI, cross-platform Windows/Linux matrices, runtime recovery, Gitleaks/full-history secret scanning, CodeQL, repository health, security gates, dependency audit, and supply-chain validation on the exact PR head. The Supply Chain inventory context may remain neutral while required validation checks are successful.

## Remaining environment limitations

- PostgreSQL concurrency has not been validated against a live PostgreSQL server.
- Real payment providers, card readers, printers, drawers, scanners, and sensors were not activated.
- Android release builds, emulator workflows, and physical-device camera/LAN behavior remain manual checks.
- Physical workstation scaling and dialog behavior at 1280x720, 1366x768, 1920x1080, and 2560x1440 require Windows visual verification.
- Older clients can bypass some additive guards; compatible clients must be deployed together.
- Production backup locations and live store databases were not modified.
- Release publication was not performed.
- Inno Setup 6 was not installed, so the portable application was validated but an `.exe` installer was not generated.

## Merge readiness

Local implementation, regression, security, documentation, website startup, Android build, and exact-head GitHub CI evidence is green. Merge and release should wait for:

1. A commit containing all verified work on the feature branch.
2. A fresh GitHub Actions run for the commit.
3. PR review against the remaining hardware/database limitations.
4. Any required manual Windows, Android, and payment/hardware validation.
