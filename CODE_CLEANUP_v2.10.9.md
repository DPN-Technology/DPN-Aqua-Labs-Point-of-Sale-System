# v2.10.9 Code Cleanup Summary

- Removed runtime synthetic aquarium telemetry and simulator controls.
- Removed simulation-only HIL runner/report/test files.
- Removed fake fresh-database employees/products/livestock/tanks/devices/automation seeds.
- Added first-run Owner / Executive creation instead of default shared credentials.
- Made integration tests isolated from operational data.
- Added shared `retail.py` tax/loyalty calculations.
- Added `retail_hardware.py` scanner/payment integration boundary.
- Added protected payment API-token storage.
- Added `RetailSetting` and `PaymentRecord` data models.
- Added exact customer loyalty/store-credit/tier/credit-limit/tax-exempt editing.
- Modernized the Register for barcode-first workflows and real payment-terminal states.
- Removed destructive whole-config replacement during first-run/System Setup saves.
- Reduced avoidable N+1 queries in the modern product, customer and loyalty views.
- Preserved the v2.10.8 consolidated Terminal Command Center instead of reintroducing duplicate terminal controllers.
- Removed unused imports, dead image-tile helpers, obsolete terminal-era helper functions, the unused static permissions module, and the fake notification queue shim.
- Replaced bare `except:` handlers in production app modules with bounded exception handlers.
- Backups/restores now fail closed if encryption support is unavailable instead of ever falling back to plaintext.
- Hardened MQTT threshold parsing so malformed numeric values are ignored rather than crashing the telemetry path.
- Hardened integrated card payments so an approval without a provider transaction ID cannot be recorded as paid.
- Added `tools/code_audit.py` and wired it into the Windows release build.

- Removed all statically unused explicit imports from production/test Python modules.
- Replaced silent `except Exception: pass` compatibility handlers with debug diagnostics; no bare/silent pass handlers remain in production app modules.
- Added a small rotating `%LOCALAPPDATA%\DPN Aqua Labs\runtime.log` diagnostic log for optional UI/network failures without changing normal user flow.
- Register shortcuts finalized: F6 scan focus, F9 cash, F10 card; successful sales return focus to barcode scanning.
- Final startup callback audit: 458 active UI methods with no unresolved callbacks.
- Final core suite: 17/17 tests passing, plus all Store Hub/pairing/terminal regression checks.
