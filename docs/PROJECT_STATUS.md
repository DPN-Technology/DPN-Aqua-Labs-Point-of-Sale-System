# DPN Aqua Labs Project Status

**Status:** Merge candidate with explicit environment-dependent validation remaining
**Branch:** `feature/register-hardware-diagnostics-v1`
**Target:** `main`

## Implemented and verified

- Windows POS startup initializes the database before UI overlays import.
- Desktop, mobile, and website checkout protect inventory with conditional updates.
- Cash, Safe Cash, drawer, deposit, refund, and end-of-day operations include audit and concurrency controls.
- Website and mobile retry keys protect lost-response submissions.
- Store Hub, terminal presence, mobile API, PWA, and remote SQLite transport are implemented.
- Android Gradle 9.6 wrapper and SDK 36 debug build are reproducible.
- Register hardware diagnostics compose read-only scanner, receipt, drawer, and payment status.
- Full-history secret scanning, core tests, JavaScript syntax, documentation links, and runtime-assurance tests are in the repository gates.

## Not yet production-verified

- Physical payment, printer, drawer, scanner, and sensor devices.
- Android emulator and physical-device workflows.
- PostgreSQL and multi-Hub concurrency in production-like environments.
- Release APK signing and distribution.
- Inno Setup 6 installer generation in this local environment.
- Windows visual validation across multiple resolutions and display scaling.

## Merge gate

Do not merge until the final PR head has passed every required GitHub Actions check. A local green suite is necessary but not sufficient.
