# Register Hardware Diagnostics & Readiness — v1

**Status:** Implemented for desktop v1; Android and physical-device validation remain separate
**Target:** DPN Aqua Labs POS desktop application  
**Parent roadmap item:** Deepen register hardware integrations

## Why this work

DPN Aqua Labs already has separate support for keyboard-wedge barcode scanners, Windows receipt printers, ESC/POS cash-drawer pulses, and an integrated payment-bridge boundary. Their current readiness information is spread across hardware helper functions and configuration checks.

This work gives managers and support staff one consistent place to understand what is configured, what the workstation can currently see, and what needs attention before a register shift.

## V1 outcome

Deliver a unified, manager-facing **Hardware Diagnostics** view for the current register. It should show clear status, the evidence behind that status, and a practical next step for each configured device class:

- Barcode scanner
- Receipt printer
- Cash drawer
- Card/payment terminal

The screen is a local workstation diagnostic. It must not imply that a remote payment terminal is reachable merely because a name or bridge URL is configured.

## Existing implementation to reuse

- `app/retail_hardware.py`: scanner and payment configuration/status helpers, plus the payment bridge boundary.
- `app/register_peripherals.py`: installed-printer enumeration, receipt-printer status, cash-drawer status, receipt output, and explicit ESC/POS drawer pulse.
- Existing role/permission checks in the POS UI for manager-only configuration and actions.

Do not create a second hardware configuration format or duplicate existing payment/peripheral logic. Extend the existing boundaries.

## Proposed status contract

Each device result should expose a stable, UI-safe structure:

| Field | Meaning |
| --- | --- |
| `device` | Stable device category identifier |
| `status` | A documented state such as READY, MANUAL, NOT_CONFIGURED, NOT_FOUND, DEGRADED, or NOT_TESTED |
| `summary` | Short operator-facing explanation |
| `detail` | Non-sensitive diagnostic detail |
| `checked_at` | Local diagnostic timestamp |
| `next_action` | Clear operator action, where applicable |

The overall register summary should distinguish required failures from optional hardware that is intentionally not configured. A register using PDF receipts or a manual cash drawer must not be marked unhealthy solely because optional automation is disabled.

### Device-specific behavior

**Barcode scanner**
- Treat keyboard-wedge mode as configured/available, not as proof that a physical scanner is connected.
- Provide a dedicated scan-test field so an operator can scan a known test barcode and see the normalized value.
- Preserve leading zeroes and meaningful internal characters.

**Receipt printer**
- Compare the configured printer with the operating system's enumerated printer list.
- Distinguish PDF-only/manual receipt operation from an enabled printer that cannot be found.
- Never print automatically during a refresh or background diagnostic.

**Cash drawer**
- Distinguish manual operation, a configured ESC/POS printer path, missing printer, and unsupported mode.
- Never pulse the drawer during a refresh, application startup, or automated test.
- A physical drawer test must be an explicit operator action with a clear confirmation.

**Payment terminal**
- Distinguish disabled, standalone, and configured bridge modes.
- Do not label a configured bridge as connected unless a documented, non-payment health check actually proves reachability.
- Do not send a test authorization, sale, refund, or other financial transaction from diagnostics.

## Safety and privacy boundaries

- No card PAN, CVV, track data, EMV payload, or other cardholder data may enter DPN Aqua Labs diagnostics, logs, tests, or persisted state.
- Never display or return payment API tokens, Hub keys, passwords, pairing codes, or other secrets.
- Read-only status refresh is the default behavior.
- Printing a test page or pulsing a cash drawer must be explicit, separately confirmed actions; neither is part of the automatic health check.
- A hardware diagnostic failure must not retroactively invalidate or alter a completed sale.
- Do not add presence heartbeats, diagnostic refreshes, or hardware checks to business revision counters.
- No device-discovery scan may probe arbitrary network hosts. Only configured endpoints and local operating-system device enumeration are in scope.

## Implementation plan

- [x] Add a focused hardware-diagnostics service that composes the existing helper functions and returns the status contract above.
- [x] Keep the service testable with injected/mocked printer and platform information; unit tests must not require physical hardware.
- [x] Add the Hardware Diagnostics view to the existing manager-facing retail/system administration area.
- [x] Add a scan-test interaction that does not create a sale or alter inventory.
- [x] Add safe, explicit test-print and drawer-test actions with role checks and confirmation; do not invoke them during status refresh.
- [x] Add tests for default/manual configurations, missing configured printers, unsupported drawer modes, bridge configuration versus proven reachability, and sensitive-data redaction.
- [x] Document the status meanings and Windows workstation validation steps.

## Acceptance criteria

- [x] One view reports scanner, receipt printer, cash drawer, and payment-terminal status for the current workstation.
- [x] Status labels accurately distinguish configured, available, unavailable, intentionally manual, and untested states.
- [x] Refresh is read-only and does not print, pulse a drawer, contact a payment authorization endpoint, or mutate sales/inventory.
- [x] Optional hardware being disabled does not falsely mark a normal register unhealthy.
- [x] No credentials or payment-card data appear in UI diagnostics, output payloads, or test logs.
- [x] Unit tests run without connected printers, scanners, drawers, or payment hardware.
- [x] Existing checkout, cash-office, receipt, drawer, and payment workflows remain unchanged outside the explicitly invoked diagnostic actions.
- [ ] CI, security, and recovery gates remain enabled and pass; rerun after these local changes.

## Out of scope for v1

- Vendor-specific payment terminal SDKs or processor integrations.
- Card authorization, settlement, refunds, or reconciliation.
- Automatic device firmware updates.
- Remote arbitrary command execution or network-wide port scanning.
- New database tables or migrations unless an implementation need is demonstrated and separately reviewed.

## Manual validation target

Validate on a Windows workstation with:
1. No external devices configured (PDF receipts and manual drawer).
2. A configured USB/Windows receipt printer.
3. A configured ESC/POS cash drawer using a compatible printer.
4. A keyboard-wedge scanner.
5. A disabled or unavailable payment bridge.

For any physical test action, use a non-production test environment and an operator who can verify the connected device safely.
