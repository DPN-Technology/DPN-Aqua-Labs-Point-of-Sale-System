# DPN Aqua Labs Point of Sale System Architecture

## Purpose

DPN Aqua Labs Point of Sale System is the retail operations platform for DPN Aqua Labs. It combines register workflows, inventory, purchasing, cash management, store operations, maintenance, reporting, terminal/network visibility, and connected mobile workflows.

## High-level architecture

```mermaid
flowchart LR
  CASHIER[Cashier / Store User] --> POS[Desktop POS Interface]
  MANAGER[Manager / Administrator] --> POS
  MOBILE[Android / Mobile Client] --> HUB[POS Hub / API]
  POS --> HUB
  HUB --> AUTH[Users / Roles / Permissions]
  HUB --> SALES[Sales + Register]
  HUB --> INV[Inventory + Purchasing]
  HUB --> CASH[Cash / Drawer / Safe]
  HUB --> OPS[Store Ops / Time / EOD]
  HUB --> MAINT[Maintenance / Aquarium Tasks]
  HUB --> REPORTS[Reports / PDF Exports]
  HUB --> TERM[Terminal / Network Status]
  SALES --> DB[(Store Data)]
  INV --> DB
  CASH --> DB
  OPS --> DB
  MAINT --> DB
```

## Logical layers

### Register interface
Checkout must remain fast and resilient. Barcode-scanner and future card-reader integration should be isolated behind well-defined input/payment interfaces.

### Hub/API layer
Desktop and mobile clients should share authoritative business rules through the hub/API so inventory, cash, maintenance, and reporting behavior remains consistent across devices.

### Inventory and purchasing
Inventory changes should be traceable to sales, receiving, adjustments, transfers, or authorized corrections. Purchasing should preserve supplier and receiving history.

### Cash management
Drawer open/close, safe cash, adds/removes, counts, variances, and end-of-day procedures should be explicit transactions with actor, terminal, timestamp, amount, and reason.

### Maintenance and aquarium workflows
Tank-related recurring work orders should be generated from configured assets and remain traceable through completion/history.

### Mobile client
The mobile application should use the same server-side permission model as desktop clients and should not directly manipulate authoritative store data without API validation.

## Security boundaries

- Payment credentials and secrets must not be stored in source control.
- Sensitive customer, employee, sales, and financial data must remain outside Git.
- Server-side authorization is required for inventory adjustments, cash actions, administrative settings, and reporting.
- Mobile/API sessions should be authenticated and scoped to required permissions.

## Reliability principles

- Cash and inventory transactions should be atomic where possible.
- Button actions must return explicit success/failure state rather than silently failing.
- Terminal identity should be stable and not leapfrog between devices.
- End-of-day should be reproducible from authoritative transactions.
- Mobile adjustments should synchronize safely and prevent duplicate submissions.
- Recurring maintenance tasks should be deterministic when tanks/assets are added or removed.

## Architecture change checklist

Before merging structural changes, verify register behavior, inventory integrity, cash reconciliation, mobile/API compatibility, terminal identity, report correctness, permissions, migration/recovery, regression tests, and documentation.
