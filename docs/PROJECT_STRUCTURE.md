# Repository Structure & Code Ownership Map

**Last verified against:** `feature/register-hardware-diagnostics-v1`  
**Purpose:** Give developers and coding agents a reliable starting point for locating functionality, choosing the correct owner module, and making safe structural changes.

This document describes the repository as it exists today. It is an orientation map, not a claim that every subsystem is already cleanly layered or independently deployable. Confirm imports, call sites, runtime entry points, and tests before moving or removing code.

## 1. System at a glance

DPN Aqua Labs is a multi-client retail and aquarium operations platform:

- **Windows desktop POS:** primary register, management, cash-office, inventory, aquarium, reporting, and administration experience.
- **Store Hub and API:** shared operational services, database access, terminal presence, and mobile-facing APIs.
- **Android application:** native Android client for mobile store workflows.
- **Mobile Web/PWA:** browser-based mobile interface and service-worker assets served alongside the Hub.
- **Self-hosted web store:** separate FastAPI storefront, catalog, cart, checkout, customer order pages, and administration.
- **AquaNode firmware:** ESP32-based aquarium controller firmware and MQTT integration.
- **Quality and release tooling:** core tests, historical/version-specific QA scripts, security checks, build helpers, and GitHub Actions workflows.

At a high level, clients use the POS/Hub service boundaries for authoritative store operations. Mobile clients must not bypass API authorization by opening the operational database directly. Website order handling has its own documented API and fulfillment boundary.

## 2. Top-level directory map

| Path | Responsibility | Start here when working on... |
| --- | --- | --- |
| `.github/` | GitHub Actions workflows, repository automation, and issue templates | CI, security gates, release automation, repository health |
| `app/` | Main Python application package for desktop POS, Hub/API, business logic, persistence, hardware, and operations | Most POS or shared backend behavior |
| `assets/` | Product identity and application artwork | Desktop branding and shared visual assets |
| `controller_firmware/` | ESP32 AquaNode firmware, PlatformIO configuration, MQTT broker support files, and device documentation | Aquarium controllers, telemetry device firmware, MQTT setup |
| `docs/` | Maintained engineering, architecture, API, operational, security, decision, and audit documentation | Understanding system contracts and deployment behavior |
| `installer/` | Windows installer definition and version metadata | Windows packaging and installer behavior |
| `mobile_android/` | Native Android project, Gradle wrapper, build scripts, Java activities, and Android resources | Android build, lifecycle, scanner, native integration |
| `mobile_web/` | Hub-served mobile web/PWA HTML, JavaScript, CSS, icons, manifest, and service worker | Browser-based mobile UI and offline/cache behavior |
| `network/` | Store-network SQL assets | Network/store database provisioning and schema scripts |
| `tests/` | Core automated Python regression suite | Current automated unit/integration regressions |
| `tools/` | Developer, test, security, documentation, evidence, and build utilities | Local validation and engineering automation |
| `website/` | Separate FastAPI web store, templates, static frontend assets, and website dependencies | Public storefront, cart, checkout, website administration |

### Important root-level files and collections

| Path or pattern | Responsibility |
| --- | --- |
| `launcher.py` | Desktop application and built-in Hub startup entry point; initializes the schema before loading the desktop UI |
| `requirements.txt` | Main Python dependency set |
| `build_windows.bat`, `BUILD_WINDOWS_README.txt` | Windows packaging entry point and build guidance |
| `VERSION` | Repository version metadata |
| `README.md`, `SHOWCASE.md`, `PORTFOLIO.md` | Product overview, project presentation, and DPN ecosystem context |
| `ROADMAP.md`, `CHANGELOG.md`, `RELEASE_NOTES*.md`, `RELEASE_PROCESS.md` | Product direction and release history/process |
| `QA_*.py` | Version-specific historical/release QA checks; these are separate from the core `tests/` suite and are not all automatically run by `tools/run_tests.py` |
| `*_vX.Y.Z.md`, `*_vNNNN.md` | Often version-scoped release or feature notes; verify references before archiving or consolidating |

## 3. Python application package: `app/`

The package is currently organized as a **flat Python module collection** rather than a nested package-per-layer design. The groupings below describe functional ownership; they do not imply that these modules can be moved without import and runtime changes.

### Startup and desktop UI composition

| Module | Responsibility |
| --- | --- |
| `app/main.py` | Qt desktop application and UI composition entry point |
| `app/modern_ui.py` | Base modern UI layer |
| `app/modern_ui_v*.py` | Versioned UI overlays and compatibility layers applied by the desktop startup path |

**Refactoring warning:** `app/main.py` applies the `modern_ui*` overlays in order. A version-looking filename does not prove that a file is unused or obsolete. Before consolidating or deleting an overlay, inspect the import chain, class/function overrides, runtime references, screenshots/evidence, and relevant regression tests. Keep the current behavior intact until the replacement has equivalent coverage.

### Data, configuration, identity, and security

| Module | Responsibility |
| --- | --- |
| `app/db.py` | Shared SQLAlchemy models, database configuration, schema initialization, and additive upgrades |
| `app/config.py` | Application configuration |
| `app/auth.py` | Authentication behavior |
| `app/secrets.py` | Secret handling and protected configuration boundaries |
| `app/safety.py` | Business/application safety controls |
| `app/ui_safety.py` | UI safety helpers and interaction safeguards |

Treat database models, migrations/upgrades, permissions, authentication, and secrets as high-impact boundaries. Changes must include tests and appropriate recovery/security review.

### Retail, cash, inventory, and store operations

| Module | Responsibility |
| --- | --- |
| `app/retail.py` | Core retail workflows and sales-related business logic |
| `app/register_customer_state.py` | Register customer selection/state |
| `app/returns_cash_office.py` | Returns and cash-office workflows |
| `app/end_of_day.py` | End-of-day readiness, close, reconciliation, and related operations |
| `app/supply_chain_lifecycle.py` | Supplier, purchasing, receiving, and supply-chain lifecycle behavior |
| `app/maintenance_scheduler.py` | Recurring maintenance scheduling and work-order generation |
| `app/pdf_reports.py` | PDF report/export generation |

Do not duplicate transaction rules in UI callbacks or client code. Keep authoritative validation and mutation close to the existing business/service owners.

### Hardware, terminals, connectivity, and aquarium telemetry

| Module | Responsibility |
| --- | --- |
| `app/hardware.py` | Shared hardware integration helpers |
| `app/retail_hardware.py` | Retail scanner and payment-bridge boundaries |
| `app/register_peripherals.py` | Register printer, receipt, and cash-drawer peripheral operations |
| `app/register_hardware_diagnostics.py` | Unified register hardware readiness/diagnostic composition |
| `app/presence.py` | Terminal identity/presence and heartbeat support |
| `app/mobile_api.py` | Mobile API and Hub-served mobile interface integration |
| `app/remote_sqlite.py` | Built-in Hub remote SQLite transport |
| `app/sensor_telemetry.py` | Aquarium sensor telemetry integration |

Device checks must respect the safety boundary: background status refreshes are read-only; physical actions require explicit operator intent and appropriate authorization. Do not log credentials, payment-card data, pairing secrets, or other protected data.

### Reliability, maintenance, and version support

| Module | Responsibility |
| --- | --- |
| `app/backups.py` | Backup operations |
| `app/recovery.py` | Recovery and restore support |
| `app/versioning.py` | Application version/build metadata |

Database, backup, restore, and upgrade changes should be reviewed together. A successful schema migration is not enough unless backup compatibility and recovery behavior are also considered.

## 4. Client and device projects

### Android: `mobile_android/`

- `BUILD_ANDROID_WINDOWS.bat` and `build_android.ps1` provide Windows-oriented build entry points.
- `DPN_Aqua_Labs_Mobile/` is the Gradle project and contains the wrapper, build configuration, Android manifest, Java activities, and Android resources.
- Java source currently includes `MainActivity.java` and `ScannerActivity.java` under the `com.dpntechnology.aqualabsmobile` package.
- Android network security and application resources live under `app/src/main/res/`.

Keep Android-specific lifecycle, permissions, network-security, scanner, and WebView/native behavior in the Android project. Changes to Hub API contracts must also update the shared API documentation and mobile regression tests.

### Mobile Web/PWA: `mobile_web/`

- `index.html`: application document/shell.
- `app.js`: client-side mobile behavior.
- `app.css`: mobile presentation.
- `manifest.webmanifest`: install metadata.
- `service-worker.js`: caching and offline/service-worker behavior.
- `icons/`: PWA icons.

The PWA is distinct from the native Android source tree. Test changes in a browser and through the Hub-serving path, not only by static inspection.

### Self-hosted web store: `website/`

- `app.py`: FastAPI application, routes, and server-side website behavior.
- `configure_website.py`, `install_website.bat`, `start_website.bat`: website setup and launch helpers.
- `requirements.txt`: website-specific Python dependencies.
- `templates/`: Jinja templates for storefront pages, cart, checkout, orders, and admin pages.
- `static/`: website CSS, JavaScript, logo, and static assets.

Website orders and checkout have documented API and fulfillment boundaries in `docs/api/WEBSITE_ORDERS.md`. Preserve authentication, authorization, retry/idempotency, and payment-verification rules when changing website behavior.

### Aquarium controller firmware: `controller_firmware/DPN_AquaNode_ESP32/`

- `platformio.ini`: PlatformIO project configuration.
- `src/main.cpp`: firmware entry point.
- `include/`: firmware headers.
- `mosquitto/`: broker-side configuration/support files.
- Project README and hardware/protocol/MQTT setup guides describe firmware build and device integration.

Firmware and supervisory POS behavior are separate safety layers. Aquarium life-support devices must retain appropriate independent physical safeguards; do not make desktop/mobile software the only protection against unsafe heater, pump, dosing, or water-level conditions.

## 5. Tests, QA, and engineering tools

### Core automated suite: `tests/`

The current suite is organized by domain and platform, including:

- Startup, authentication, and core application behavior.
- Backup and recovery.
- Retail, register checkout, cash integrity, and transaction safety.
- Mobile checkout, Android project integrity, and PWA project checks.
- Website fulfillment, orders, health/security, and JavaScript behavior.

Use `python tools/run_tests.py` as documented in `docs/DEVELOPMENT.md`. Add a focused regression test in the owning test area whenever a defect is fixed.

### Version-specific QA: root `QA_*.py`

The root QA scripts capture checks from specific historical releases and regressions. They may overlap in purpose, but they are not interchangeable with the current core test suite. Do not mass-delete, rename, or fold them into a new runner without first:
1. Determining which release or failure they protect.
2. Checking CI and release-process references.
3. Identifying unique assertions not covered elsewhere.
4. Migrating useful coverage and proving parity.
5. Updating documentation and links.

### Developer and CI tooling: `tools/` and `.github/`

- `tools/run_tests.py`: core suite runner.
- `tools/integration_test.py`: integration validation helper.
- `tools/code_audit.py`: source/code audit helper.
- `tools/dpn_security_gate.py`: DPN security gate helper.
- `tools/check_documentation_links.py`: documentation-link validation.
- `tools/capture_ui_evidence.py`: UI evidence capture.
- `tools/build_stream.py`: build-stream helper.
- `.github/workflows/`: CI, Android build, cross-platform validation, CodeQL/security, runtime assurance, supply-chain, release, repository health, and UI-evidence workflows.

Preserve existing required CI, security, and recovery gates. A local green test run does not replace the workflow checks required by the repository.

## 6. Documentation map: `docs/`

| Path | Purpose |
| --- | --- |
| `docs/README.md` | Documentation landing page and index |
| `docs/PROJECT_STRUCTURE.md` | This repository/file ownership and navigation map |
| `docs/ARCHITECTURE.md` | System architecture and major runtime boundaries |
| `docs/DEVELOPMENT.md` | Local setup, test commands, build commands, and safe workflow |
| `docs/TESTING.md` | Testing strategy and validation guidance |
| `docs/SECURITY.md` | Security controls and protected-data guidance |
| `docs/RECOVERY.md` | Backup, restore, and recovery procedures |
| `docs/FIRST_RUN.md`, `docs/COMMISSIONING.md` | Initial setup and operational commissioning |
| `docs/HARDWARE_ARCHITECTURE.md` | Hardware and aquarium integration architecture |
| `docs/REGISTER_HARDWARE_DIAGNOSTICS_V1.md` | Register diagnostics scope, behavior, safety, and validation contract |
| `docs/EMPLOYEE_PERMISSIONS.md` | Employee/role permissions reference |
| `docs/REPOSITORY_SCORECARD.md`, `docs/DPN_REPOSITORY_STANDARD.md` | Repository quality and DPN engineering standards |
| `docs/api/` | API contracts and integration behavior |
| `docs/decisions/` | Architecture decision records (ADRs) |
| `docs/reports/` | Dated audits and engineering reports |

Root-level release notes, setup guides, support/security policies, and feature-specific historical documents remain at the root for compatibility and discoverability. When relocating a document, update inbound links and preserve release/history context.

## 7. Code organization standards for future work

1. **Find the existing owner first.** Search for the current implementation, callers, tests, and UI integration before creating a new service, helper, configuration format, or parallel subsystem.
2. **Keep UI and business rules distinct.** UI code should collect intent and display results; authoritative transaction, permission, validation, persistence, and retry behavior belongs behind existing service/API boundaries.
3. **Respect established platform boundaries.** Android, PWA, website, firmware, desktop UI, and shared backend code have different runtimes and must not be mixed merely to reduce file count.
4. **Use stable names.** Prefer names describing domain responsibility rather than release number, personal initials, temporary fix, or implementation history. Preserve established public/imported names until call sites are migrated.
5. **Avoid oversized modules.** Split code only when a cohesive responsibility and stable interface are clear; avoid creating excessive one-function files or generic utility dumping grounds.
6. **Avoid duplicate sources of truth.** Reuse database models, permission checks, status contracts, hardware adapters, API schemas, and shared constants where appropriate.
7. **Treat compatibility as intentional until proven otherwise.** Remove old code only after reference analysis, regression coverage, migration notes, and a reversible rollout/rollback plan.
8. **Keep side effects explicit.** Database writes, network calls, payment operations, prints, drawer pulses, firmware actions, and other physical operations must not be hidden in rendering or read-only status paths.
9. **Add tests at the right boundary.** Unit-test pure/business logic; mock physical devices and external services; add integration tests for API/database behavior; reserve physical validation for documented manual procedures.
10. **Document operational implications.** Changes to setup, configuration, permissions, data schemas, APIs, hardware, recovery, or release processes require same-PR documentation updates.

## 8. Documentation and maintenance rules

Update this map in the same pull request whenever a change:
- Adds, removes, renames, or moves a top-level directory or a significant application module.
- Changes the primary startup path or ownership of an important subsystem.
- Adds a new client, service, API surface, firmware project, test runner, or build/release tool.
- Consolidates or removes a legacy/compatibility layer.

For routine changes to an existing module, update the relevant module documentation, API contract, architecture guide, or test guide rather than expanding this map with every function.

Before merging a documentation-only change, run the documentation link checker when available and verify all newly added relative links against the branch.

---

**DPN Technology**  
*We Develop what doesn't exist. We Pioneer what comes next. We Navigate the future.*
