# DPN Aqua Labs Testing

## Core regression suite

Install the root and website requirements in an isolated Python environment, then run `python tools/run_tests.py`. The runner discovers `tests/test_*.py`; it does not automatically run the root-level `QA_*.py` scripts. For manual test runs, set `DPN_FORCE_LOCAL_DATABASE=1`, point `LOCALAPPDATA` to a new temporary directory, and use `QT_QPA_PLATFORM=offscreen` where an interactive display is unavailable. Do not point tests at a store database.

The startup regression uses temporary application data and mocks Hub, mobile server, scheduler, and dialog execution. The website regression uses a temporary SQLite database and tests guest-order isolation and template rendering. Neither substitutes for interactive UI, real-device, or production-network validation.

Checkout regressions synchronize competing desktop, mobile, and website requests against temporary SQLite inventory. Payment references and desktop dialogs are simulated; no physical payment, receipt, or drawer action is performed. A separate website test exercises a local Store Hub transport. These tests do not establish PostgreSQL concurrency behavior or cover every inventory-changing workflow.

The website checkout JavaScript regression uses Node.js and isolated browser API doubles; unittest reports a skip when Node.js is unavailable. The website order tests cover retry keys, changed payloads, additive schema creation, and a sequential local Hub transport. Fulfillment tests exercise concurrent completion/cancellation and injected database failures without real payment or hardware actions.

## Register and Overview UI smoke

Run `python tools/ui_redesign_smoke.py` with `QT_QPA_PLATFORM=offscreen` and an isolated `LOCALAPPDATA`. The runner uses a temporary database, temporary owner account, and temporary inventory only. It verifies Register and Overview visibility at 1920x1080, 1600x900, 1440x900, 1366x768, 1280x720, 1024x768, 768x1024, 2560x1440, and 3840x2160, and saves offscreen screenshots outside the repository. It also exercises temporary add, duplicate-add, quantity, and remove-cart interactions. This is a layout and binding smoke test, not certification of physical devices or production databases. The v2.30 implementation and compatibility architecture are described in `docs/REGISTER_OVERVIEW_REDESIGN_V230.md`.

Mobile checkout tests cover matching and conflicting retry keys, cash-audit replay, additive schema creation, authenticated loopback HTTP, and sequential local Hub transport. The mobile checkout JavaScript regression also requires Node.js and uses a simulated timeout. No real card authorization or physical cash operation is performed.

Cash integrity regressions use temporary databases and mocked dialogs/hardware. They cover tender classification, drawer and refund attribution, pickup payment evidence, incomplete closed drawers, current safe counts, end-of-day duplicate-post claims, rollback, and sequential local Hub transport. An initialized operating safe requires a count even at zero balance; later safe transactions or voids require a recount. These tests do not prove that every business operation is serialized against end-of-day readiness.

Additional cash tests exercise concurrent safe withdrawals, safe transfers and counts, deposit claims and voids, drawer drops and closes, and terminal drawer opening. They include loopback Hub coverage and failure injection. The additive guard tables coordinate only updated clients; older clients can bypass them. Invalid historical safe or custody amounts stop affected operations without changing the records and require manager/support investigation.

Release builds run production-safe checks before PyInstaller packaging:

1. Isolated in-memory database/bootstrap integration test.
2. Unit tests for safety classification and retail rules.
3. Barcode normalization and payment-bridge security tests.
4. Startup/UI callback regression audit.
5. Store Hub encrypted RPC, pairing, persistent-connection, presence, terminal-command and lock/sign-out regression tests.
6. v2.10.9 source audit verifying runtime simulator/demo seeds remain removed.

The automated suite must not write synthetic telemetry, alerts, device commands, products, employees, or other test data into the configured Store Hub database.

Real card-reader certification/integration must also be tested with the selected provider's approved test environment and hardware. DPN Aqua Labs' generic payment bridge tests verify the local integration contract; they do not replace provider certification.
