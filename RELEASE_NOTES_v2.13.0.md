# DPN Aqua Labs v2.13.0 — Supply Chain & Inventory Operations

v2.13.0 turns Suppliers, Purchasing, Inventory and Live Stock into one connected retail operations workflow. Existing store data is preserved through additive schema upgrades.

## Supplier Command Center
- Advanced vendor profiles: supplier code, category, primary contact, address, account number, payment terms, lead time, minimum order, free-freight threshold, rating and preferred status.
- Active/preferred supplier KPIs, open PO value and 90-day received spend.
- Supplier product catalog linking DPN SKU ↔ vendor SKU with supplier cost, case pack, minimum quantity, lead-time override and preferred-source flag.
- Purchase-history view tied directly to supplier records.

## Purchasing Command Center
- Demand-aware reorder planner using on-hand, reservations, open PO quantities, 30-day sales velocity, supplier lead time, safety stock and target/max stock.
- Smart PO generation grouped by preferred supplier.
- Manual draft PO creation and editable line items.
- PO lifecycle: DRAFT → PENDING APPROVAL → APPROVED → ORDERED → PARTIAL → RECEIVED, plus CANCELLED.
- Manager-level approval controls.
- Expected dates, vendor references, freight, tax, discounts and PO notes.
- Partial receiving with packing-slip/receipt references.
- Good quantities increase stock; damaged quantities are recorded separately.
- Backorders remain open automatically until all ordered units are accounted for.
- Immutable receiving history with employee, quantity, damage and received-value detail.

## Inventory Command Center
- Real-time On Hand, Reserved, Available and On Order quantities.
- Inventory cost valuation and low/out-of-stock risk KPIs.
- Preferred supplier, vendor SKU, stock location/bin, safety stock and max/target stock.
- Average cost and last cost support.
- Demand-aware replenishment tab shared with Purchasing.
- Stock ledger with calculated balance-after values.
- Cycle-count workflow with expected quantity, counted quantity, variance, reason and audit history.
- Manual stock adjustments use the currently selected v2.13 inventory record instead of the retired legacy table.

## Live Stock Command Center
- Supplier/source and vendor-reference tracking.
- Intake date and days-in-care visibility.
- Quarantine start/end dates and release-state queue.
- Health status and explicit health-check history.
- Acclimation state, size, sex, quantity, tank/location, unit cost and retail margin.
- Active-care, quarantine/health and disposition-history tabs.
- Sold/deceased records retain disposition reason and source history.

## Compatibility
- Keeps the v2.12.0 DPN AquaNode telemetry/controller platform.
- Keeps v2.11.6 terminal deletion/purge and Store Hub protections.
- Keeps v2.11.1 advanced End of Day, reporting and recurring maintenance workflows.
- Database changes are additive; existing products, suppliers, POs and livestock are upgraded in place.

## QA
- 17 core unit tests pass.
- Production integration test passes.
- Static code audit passes.
- Startup/UI callback regression passes.
- Store Hub/terminal regressions through v2.11.6 pass.
- AquaNode v2.12.0 regression passes.
- New v2.13.0 supply-chain regression validates supplier metadata, preferred-source mapping, partial receiving/backorders, damaged receipts, cycle counts and livestock quarantine/health metadata.
