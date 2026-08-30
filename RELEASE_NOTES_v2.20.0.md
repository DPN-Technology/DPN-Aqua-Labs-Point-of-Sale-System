# DPN Aqua Labs v2.20.0 — Responsive Desktop Forms + Mobile Inventory/Workflow Audit

## Desktop POS / Operations
- Rebuilt the common modern dialog shell with a screen-aware, resizable `QScrollArea` body and fixed action footer.
- Purchasing → Add/Edit Supplier is now scrollable and Save/Cancel remain reachable at Windows 125–200% display scaling.
- Extended the same pattern through Supplier Catalog, Inventory Profile, Cycle Counts, Product/Customer editors, Customer Aquariums and interactions, Team Member editor, tank/maintenance/threshold forms, AquaNode provisioning/calibration, alert destinations, Safe Drops, drawer close, PO-line editors and legacy register/hardware forms.
- Hardware tabs remain independently scrollable.
- Dialog sizing now respects very small available desktop work areas instead of forcing a minimum larger than the screen.

## DPN Aqua Labs Mobile 1.5.0
- Inventory Adjustment is now an action sheet with two explicit modes: **Set On-Hand To** and **Adjust By (+/−)**.
- Exact quantity `0` is valid and is preserved all the way through the Store Hub API.
- Cycle Count accepts a physical count of zero.
- Receiving validates whole/non-negative quantities and prevents entering more than the PO remaining quantity.
- Livestock intake, livestock health, new customer, Deposit Drop, Safe Cash → Drawer, Drawer → Safe Cash and Safe Cash Count use responsive action sheets instead of chained browser prompts.
- Optional livestock-guarantee water-test values preserve a legitimate numeric zero instead of silently converting it to blank/null.
- Exchange quantities no longer turn an entered zero into quantity 1.
- Inventory, customer and livestock search fields are debounced for smoother operation.
- Heartbeat/notification polling is paused while the app is backgrounded and restarted safely without duplicate timers.

## QA
- Added `QA_V2200.py` to the Windows build chain.
- Regression covers exact set-to-zero inventory, zero cycle count, stock ledger change, mobile/API versioning and responsive desktop/mobile UI wiring.
