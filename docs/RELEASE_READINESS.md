# DPN Aqua Labs Release Readiness

## Required merge gates

- Final PR head passes all required GitHub Actions checks.
  - Exact head `0d665b681eabc81d87861c9bd8b33bf4ec420465`: passed Android, CI, Ubuntu and Windows Python matrices, runtime recovery, full-history secret scanning, CodeQL, repository health, supply-chain, and elevated security gates.
- Python suite passes in the isolated CI environments.
- Android debug build passes with the pinned wrapper and SDK.
- Secret, CodeQL, supply-chain, runtime, and repository-health checks pass.
- Documentation links and JavaScript syntax pass.
- No unresolved merge conflicts or unintended generated files exist.
- PR remains open and is not merged by automation from this repository branch.

## Platform verification

### Desktop

- Fresh startup and existing-database restart.
- Login and role permissions.
- Register, inventory, cash, returns, end-of-day, PDF, and hardware diagnostics.
- 1280x720, 1366x768, 1920x1080, and 2560x1440 visual checks.

### Android

- Debug build.
- Release build configuration.
- Emulator and physical-device startup.
- Pairing, login persistence, scanner, camera permission, network interruption, and reconnection.

### Web and backend

- Development startup and health route.
- Public and administrative routes.
- Checkout, idempotency, inventory, and order fulfillment.
- Isolated database and Store Hub transport.

### External limitations

Release approval must identify every physical-hardware or provider certification item that was not exercised. A passing software build does not prove printer, drawer, card terminal, scanner, sensor, or physical Android behavior.
