<!-- DPN-REPO-HERO:START -->
<p align="center">
  <img src=".github/readme-hero.svg" alt="DPN Aqua Labs" width="100%">
</p>

<p align="center">
  <img alt="DPN Technology" src="https://img.shields.io/badge/DPN-Technology-111111?style=flat-square&logo=github">
  <img alt="Development" src="https://img.shields.io/badge/Development-Active-9B5CFF?style=flat-square">
  <img alt="Organization" src="https://img.shields.io/badge/Organization-DPN--Technology-9B5CFF?style=flat-square">
</p>

<!-- DPN-REPO-HERO:END -->

<!-- DPN-LIVE-STATUS:START -->
<p align="center">
  <img alt="Latest release" src="https://img.shields.io/github/v/release/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System?display_name=tag&sort=semver&style=flat-square&label=release">
  <img alt="Last commit" src="https://img.shields.io/github/last-commit/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System?style=flat-square&label=last%20commit">
  <img alt="Open issues" src="https://img.shields.io/github/issues/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System?style=flat-square">
  <img alt="Repository size" src="https://img.shields.io/github/repo-size/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System?style=flat-square">
</p>
<!-- DPN-LIVE-STATUS:END -->

<!-- DPN-REPO-SHOWCASE:START -->
<p align="center"><img src=".github/repo-showcase.svg" alt="DPN Aqua Labs capabilities" width="100%"></p>

<p align="center">
  <a href="https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases"><strong>Releases</strong></a>
  &nbsp;•&nbsp;
  <a href="https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/issues"><strong>Issues</strong></a>
  &nbsp;•&nbsp;
  <a href="https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/pulls"><strong>Pull Requests</strong></a>
</p>
<!-- DPN-REPO-SHOWCASE:END -->

<!-- DPN-REPO-DETAILS:START -->

## Product Architecture

```mermaid
flowchart LR
  A[Windows POS] --> B[Retail Operations Core]
  M[Android / Mobile] --> B
  W[Self-hosted Web Store] --> B
  B --> D[(Store Data)]
  B --> H[Store Hub / Terminals]
  B --> Q[MQTT / ESP32 Aquarium Control]
```

## Feature Matrix

| Area | What this repository covers |
| --- | --- |
| **Retail** | Register, customers, loyalty, returns, cash-office workflows |
| **Aquarium** | Tanks, livestock, telemetry, maintenance and thresholds |
| **Operations** | Purchasing, suppliers, workforce, reporting and store network |
| **Mobile / Hardware** | Android operations, Store Hub, MQTT and ESP32 |

## Visual Evidence

<table>
<tr>
<td align="center"><img src="https://raw.githubusercontent.com/DPN-Technology/DPN-Website/main/assets/projects/aqua-mobile.webp" alt="Mobile operations" width="100%"><br><sub>Mobile operations</sub></td>
<td align="center"><img src="assets/dpn_aqua_labs_logo.png" alt="Product identity" width="100%"><br><sub>Product identity</sub></td>
</tr>
</table>

> Visuals above are repository-native assets or verified project captures already committed within the DPN organization. No synthetic runtime screenshot is presented as a real capture.

## Install & Run

| | |
| --- | --- |
| **Primary target** | Windows |
| **Fast path** | Run `build_windows.bat` or follow `BUILD_WINDOWS_README.txt`. |
| **Setup reference** | [Open setup documentation](BUILD_WINDOWS_README.txt) |

## Security, Architecture & Release

| Resource | Purpose |
| --- | --- |
| [Security policy](SECURITY.md) | Vulnerability reporting, protected-data guidance and security expectations |
| [Architecture](docs/ARCHITECTURE.md) | System boundaries, major components and engineering model |
| [Release process](RELEASE_PROCESS.md) | How versioned releases are prepared and validated |
| [GitHub Releases](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases) | Published versions and downloadable release artifacts |

> **Repository presentation rule:** status, release and security claims in this README should stay tied to repository evidence. Visual polish must not imply a capability is production-ready when the underlying project documentation says otherwise.

<!-- DPN-REPO-DETAILS:END -->

<!-- DPN-ECOSYSTEM:START -->

## DPN Ecosystem

**Category:** Retail & Store Operations

[**DPN Workforce Time Management System**](https://github.com/DPN-Technology/DPN-Workforce-Time-Management-System) · [**DPN Human Resources Software**](https://github.com/DPN-Technology/DPN-Human-Resources-Software) · [**DPN Service Desk**](https://github.com/DPN-Technology/DPN-Service-Desk)

<details>
<summary><strong>Explore the broader DPN Technology platform</strong></summary>

| Control & Infrastructure | Business Operations | Development & AI | Simulation & Interactive |
| --- | --- | --- | --- |
| [DPN Operational Control](https://github.com/DPN-Technology/DPN-Operational-Control) | [DPN One](https://github.com/DPN-Technology/DPN-One) | [DPN AI](https://github.com/DPN-Technology/DPN-AI) | [DPN War Simulator](https://github.com/DPN-Technology/DPN-War-Simulator) |
| [DPN Executive Control System](https://github.com/DPN-Technology/DPN-Executive-Control-System) | [DPN Human Resources](https://github.com/DPN-Technology/DPN-Human-Resources-Software) | [Death the Developer](https://github.com/DPN-Technology/DPN-Death-the-Developer) | [Tool & Die Simulator](https://github.com/DPN-Technology/DPN-Tool-Die-Simulator) |
| [DPN WatchTower](https://github.com/DPN-Technology/DPN-Watch-Tower) | [DPN Workforce](https://github.com/DPN-Technology/DPN-Workforce-Time-Management-System) | [DPN Website](https://github.com/DPN-Technology/DPN-Website) | [MemeSpace](https://github.com/DPN-Technology/MemeSpace) |
| [DPN Network Mapper](https://github.com/DPN-Technology/DPN-Network-Mapper) | [DPN Service Desk](https://github.com/DPN-Technology/DPN-Service-Desk) | [DPN FiveM Resources](https://github.com/DPN-Technology/DPN-QB-FiveM-Scripts) | [DPN Aqua Labs](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System) |

</details>

<!-- DPN-ECOSYSTEM:END -->

<p align="center"><img src="assets/dpn_aqua_labs_logo.png" alt="DPN Aqua Labs Point of Sale System" width="220"></p>
<h1 align="center">DPN Aqua Labs Point of Sale System</h1>

<p align="center"><strong>Developed by DPN Technology</strong></p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/Version-v2.21.7-7c3aed?style=for-the-badge">
  <img alt="Status" src="https://img.shields.io/badge/Status-Active%20Development-16a34a?style=for-the-badge">
  <img alt="Repository" src="https://img.shields.io/badge/Repository-Private-111827?style=for-the-badge">
  <img alt="Publisher" src="https://img.shields.io/badge/Publisher-DPN%20Technology-6d28d9?style=for-the-badge">
    <a href="https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/actions/workflows/ci.yml"><img alt="CI Passing" src="https://img.shields.io/badge/CI-PASSING-16a34a?style=for-the-badge"></a>
  <a href="https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases/tag/v2.21.7"><img alt="Latest Release v2.21.7" src="https://img.shields.io/badge/Latest%20Release-v2.21.7-2563eb?style=for-the-badge"></a>
</p>

> **Release:** v2.21.7 Desktop · v1.8.3 Mobile  
> **Technology:** Python · PySide6 · Android · MQTT · ESP32

> **DPN Release Gate:** 🟡 **REVIEW / CHECKS IN PROGRESS**  
> Release policy: a published release is created only after the repository's required quality gates are green. If no published/latest release exists at that point, the release gate creates the first stable release.

### DPN Quality Control

| Gate | State | Purpose |
| --- | --- | --- |
| Build / CI | 🟡 CHECKING | Automated build and regression validation |
| Security | 🟡 CHECKING | Security baseline and security-gate validation |
| Runtime Assurance | 🟡 CHECKING | Runtime and operational verification |
| Supply Chain | 🟡 CHECKING | Dependency and artifact integrity checks |
| Documentation | 🟢 PRESENT | Core setup, security, recovery, testing and architecture documentation |
| Release | 🟢 v2.21.7 | Published stable release currently available |

> **Green means release-ready.** A yellow or failed gate blocks a new stable release. This keeps the README status tied to the repository's actual verification state rather than a manually claimed status.


### Quick navigation
[Overview](#overview) · [Capabilities](#major-capabilities) · [Architecture](#system-architecture) · [Quality Control](#dpn-quality-control) · [Installation](#installation--startup) · [Security](#security) · [Roadmap](ROADMAP.md) · [Release](#download-current-release) · [Documentation](#documentation)

## Download Current Release

The current verified release is **v2.21.7**.

| Release Resource | Link |
| --- | --- |
| GitHub Release | [DPN Aqua Labs POS v2.21.7](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases/tag/v2.21.7) |
| Source archive | [`DPN-Aqua-Labs-POS-v2.21.7-source.zip`](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases/download/v2.21.7/DPN-Aqua-Labs-POS-v2.21.7-source.zip) |
| SHA-256 checksums | [`SHA256SUMS.txt`](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases/download/v2.21.7/SHA256SUMS.txt) |
| Release manifest | [`RELEASE_MANIFEST.txt`](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/releases/download/v2.21.7/RELEASE_MANIFEST.txt) |
| Stable release branch | [`release/v2.21.7`](https://github.com/DPN-Technology/DPN-Aqua-Labs-Point-of-Sale-System/tree/release/v2.21.7) |

> Release artifacts are generated from the verified release commit by the repository's controlled GitHub Actions release pipeline.

## Overview
DPN Aqua Labs is an integrated retail, aquarium-operations, workforce, hardware, mobile, and store-management platform built for an aquarium and aquatic retail business. It combines a Windows point-of-sale application with cash-office controls, inventory and purchasing, livestock workflows, aquarium telemetry and maintenance automation, employee operations, networked terminals, Android mobile access, a self-hosted web store, and ESP32/MQTT aquarium controller support.

The goal is not just to process sales. The system is designed to operate the store as a connected environment where registers, cash drawers, inventory, staff, tanks, maintenance work orders, mobile devices, sensors, and management reporting share a common operational picture.

## Platform Overview

| Component | Purpose |
| --- | --- |
| Windows POS | Primary register, management, cash-office, inventory, aquarium, reporting, and administration application |
| Android Mobile | Mobile command center for inventory, receiving, checkout support, returns, approvals, drawer operations, safe cash, deposits, and store connectivity |
| Mobile Web/PWA | Browser-accessible mobile interface and service-worker assets |
| Store Hub / Network | Shared store connectivity and terminal-aware operations |
| Self-hosted Website | Product catalog, cart, checkout, orders, inventory administration, and store settings |
| AquaNode / ESP32 | Aquarium telemetry and controller firmware using MQTT |
| QA / Regression Suite | Version-by-version automated checks for desktop, mobile, networking, cash-office, and UI regressions |

## Major Capabilities

### Retail POS & Register Operations
- Modern Windows register interface
- Cash and card transaction workflows
- Returns, exchanges, guarantees, and refund handling
- Customer state and customer selection
- Loyalty and customer-account workflows
- Barcode-scanner and register-peripheral integration foundations
- Terminal-aware cash drawer tracking
- Hardware abstractions for retail peripherals
- Receipt and transaction history support

### Cash Office & Drawer Reconciliation
- Open/close drawer workflows
- Add and remove safe cash
- Safe cash and bank-deposit operations
- Expected-versus-counted drawer reconciliation
- Tender variance tracking
- Immutable drawer reconciliation snapshots during End of Day
- Controls that prevent incomplete drawers from silently closing the business day

The v2.21.7 desktop hotfix specifically repairs the shared responsive-dialog path used by Cash Office dialogs such as **Add/Remove Safe Cash** and **Close & Reconcile**.

### End of Day Control Center
End of Day is implemented as a controlled close process rather than a simple daily summary.

A close can validate conditions such as:
- All drawers are closed and reconciled
- Completed cash sales belong to included drawers
- Employee time entries and breaks are closed
- Card transactions contain approved processor records
- The business date has not already been posted
- Remaining operational warnings are acknowledged by authorized management

Posting re-runs readiness checks, records the management audit event, captures immutable drawer data, and generates a final PDF closeout.

### Inventory, Purchasing & Supply Chain
- Product and inventory management
- Inventory adjustments, including exact-zero quantities
- Supplier management
- Purchasing and receiving
- Special-order workflows
- Supply-chain lifecycle tracking
- Inventory history and audit support
- Product performance reporting
- Mobile receiving and inventory tools

### Aquarium & Livestock Operations
DPN Aqua Labs includes store-specific aquarium operations instead of treating the business as a generic retail shop.

Supported concepts include:
- Tank records and aquarium management
- Livestock-oriented workflows
- Water chemistry and physical measurements
- Aquarium maintenance scheduling
- Automatically recurring work orders
- Tank-linked maintenance activity
- Sensor telemetry
- Equipment/controller status

### Aquarium Hardware & Telemetry
Recommended topology:

```text
Sensors / Controllers
        ↓
 Local MQTT Broker
        ↓
 DPN Gateway
        ↓
SQLite / PostgreSQL
        ↓
Desktop / Mobile Operations
```

Supported device classes include temperature, pH, salinity/conductivity, ORP, water level, leak detection, flow, heaters, chillers, return pumps, ATO, dosing pumps, and lighting controllers.

ESP32 AquaNode firmware, MQTT examples, broker configuration, and hardware documentation are included under `controller_firmware/`.

> **Safety:** DPN Aqua Labs software is supervisory. Life-support hardware such as heaters, pumps, dosing systems, and ATO equipment should retain independent physical safety limits and fail-safe controls.

### Maintenance Automation
- Recurring maintenance work orders
- Tank-linked maintenance schedules
- Daily/weekly/monthly maintenance concepts
- Maintenance history
- Maintenance reporting
- Automatic work-order population as aquarium assets are managed
- Overdue maintenance visibility during store close

### Workforce & Store Operations
- Employee clock in/out
- Paid and unpaid break tracking
- Shift notes
- Punch-correction requests
- Employee schedule visibility
- Manager time review
- Approval/denial of corrections
- Team scheduling
- Workforce-hour reporting
- PDF time-clock exports

### Reports & Analytics
Reporting includes:
- Revenue and refunds
- Tax
- Gross profit
- Payment mix
- Drawer reconciliation
- Tender variance
- Product performance
- Employee sales
- Workforce hours
- Maintenance activity
- End-of-Day history and integrity
- Final closeout PDF generation and re-export

### Store Network & Terminal Command Center
- Networked store-terminal concepts
- Live store status
- Terminal identification and status
- Store Hub connectivity
- Remote/mobile access to shared operations
- Presence and connectivity helpers
- Network database support

### Android Mobile Command Center
The Android application complements the Windows POS with mobile workflows including:
- Receiving
- Inventory review and adjustment
- Checkout support
- Returns and exchanges
- Guarantee workflows
- Management approvals
- Drawer operations
- Safe Cash
- Bank deposits
- Session and connectivity handling

Mobile 1.8.3 also includes timeout handling and Android lifecycle hardening so background WebView/timer activity does not continue indefinitely.

### Self-Hosted Store Website
The `website/` application includes:
- Storefront home page
- Shop/catalog
- Product detail
- Cart
- Checkout
- Order display
- Admin dashboard
- Inventory administration
- Order administration
- Website settings

## System Architecture

```mermaid
flowchart LR
  POS[Windows POS] --> HUB[Store Hub / Shared Operations]
  MOBILE[Android + Mobile Web] --> HUB
  WEB[Self-hosted Storefront] --> HUB
  HUB --> DATA[(Store Data)]
  AQUA[AquaNode ESP32 Controllers] --> MQTT[MQTT Broker]
  MQTT --> POS
  POS --> REPORTS[Reports / End of Day / PDF]
  POS --> MAINT[Maintenance + Aquarium Ops]
```

The diagram is a high-level map of the current repository architecture. Detailed implementation notes remain in the source and project documentation.

## Repository Architecture

Key areas of the repository:

```text
app/                    Windows POS and operational modules
mobile_android/         Native Android application
mobile_web/             Mobile web/PWA assets
website/                Self-hosted web store
controller_firmware/    ESP32 AquaNode firmware and MQTT configuration
network/                Store database/network assets
docs/                   Security, recovery, testing, hardware and first-run docs
tests/                  Core automated tests
QA_*.py                 Release-specific regression tests
tools/                  Code audit, integration test and build helpers
installer/              Windows installer configuration
assets/                 DPN Aqua Labs branding
```

The Windows application is Python/PySide6-based and includes separate modules for authentication, database access, backups, recovery, retail, hardware, mobile APIs, maintenance scheduling, sensor telemetry, supply chain, reporting, UI safety, and versioning.

## First Run

On first launch, configure:
- Facility name
- MQTT broker host and port
- MQTT TLS
- MQTT credentials

Operational configuration is stored in the user's application configuration location rather than embedded in source code.

## Installation & Startup

### Windows
```bat
build_windows.bat
```

See `BUILD_WINDOWS_README.txt` and `WINDOWS_BUILD_TROUBLESHOOTING.md` for packaging details.

### Android
```bat
mobile_android\BUILD_ANDROID_WINDOWS.bat
```

Update the Store Hub before deploying a mobile build that depends on newer API behavior.

## Testing & Quality Controls

This repository contains a large regression suite covering historical releases and problem areas such as:
- Startup
- Authentication
- Retail transactions
- Backup/recovery
- UI safety and scrollability
- Terminal command center
- Mobile layout
- Mobile session/connectivity
- Inventory exact-zero handling
- Cash Office
- Drawer reconciliation
- Live installation recovery

Run the release-appropriate QA scripts before distribution.

## Security

- Keep MQTT, database, payment, and integration credentials outside source control.
- Use protected credential storage or a secrets manager for production.
- Do not commit live store databases or customer/employee data.
- Restrict management and cash-office functions by employee permissions.
- Keep independent hardware safety controls for aquarium life-support systems.
- Back up operational databases before upgrades.

See `docs/SECURITY.md`, `docs/RECOVERY.md`, and `docs/COMMISSIONING.md`.

## Current Status

DPN Aqua Labs is an actively developed private DPN Technology platform. The repository contains the operational Windows POS, mobile application, web storefront, aquarium controller firmware, historical release notes, and regression coverage used to evolve the system while preserving existing store functionality.


## Project Status

| Item | Current State |
| --- | --- |
| Release | **v2.21.7 Desktop · v1.8.3 Mobile** |
| Development | **Active** |
| Repository visibility | **Private** |
| Publisher | **DPN Technology** |
| Primary stack | Python · PySide6 · Android · MQTT · ESP32 |
| Roadmap | [View ROADMAP.md](ROADMAP.md) |

## Documentation

- [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md) — repository layout, module ownership, and refactoring guidance.
- [`docs/FIRST_RUN.md`](docs/FIRST_RUN.md)
- [`docs/SECURITY.md`](docs/SECURITY.md)
- [`docs/RECOVERY.md`](docs/RECOVERY.md)
- [`docs/HARDWARE_ARCHITECTURE.md`](docs/HARDWARE_ARCHITECTURE.md)
- [`docs/TESTING.md`](docs/TESTING.md)
- [`RELEASE_NOTES_v2.21.7.md`](RELEASE_NOTES_v2.21.7.md)

## Development Standards

- Keep live credentials, keys, databases, backups, and private operational data out of Git.
- Update version metadata and documentation together.
- Add or update regression tests when fixing production defects.
- Preserve compatibility code until replacement behavior is verified.
- Document demo/reconstruction behavior separately from production/historical claims.

---

<p align="center"><strong>DPN Technology</strong><br>Developing connected systems, software, operations platforms, and simulation technology.</p>
