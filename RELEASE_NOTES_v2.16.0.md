# DPN Aqua Labs v2.16.0 Release Notes

## Returns / Refunds
- Dedicated Returns, Exchanges & Guarantees command center.
- Receipt/sale lookup with partial-item return quantities.
- Duplicate/over-return prevention based on remaining returnable quantity.
- Per-line disposition: Restock, Damaged, Quarantine, Vendor Return, or Disposal.
- Refund methods: Original Tender, Cash, Card, Store Credit, and Gift Card.
- Cash refunds create explicit negative drawer movements.
- Card refunds require an external processor/refund reference; Aqua Labs never stores raw card data.
- Loyalty is adjusted for returned value.
- Branded DPN return receipts and permanent audit/history.

## Exchanges
- Exchange workflow creates the return and replacement sale as linked records.
- Supports even exchanges, customer-paid difference, and refund-due difference.
- Cash differences affect the selected drawer once.
- Card differences use approved external processor references.
- Inventory is restored/removed according to the actual return/replacement lines.

## Livestock Guarantees
- Dedicated guarantee claims with original sale and optional livestock record.
- Records resolution, amount, reason, employee/manager, water temperature, pH, ammonia, nitrite, nitrate, salinity, evidence-file path, and notes.
- Supports Cash, Card, Store Credit, and Gift Card resolutions through the same controlled refund ledger.

## Cash Office / Safe Cash
- **Deposit Drops** are now explicitly bank-deposit money: Drawer -> Deposit Custody -> Bank Deposit.
- **Safe Cash** is a separate operating change fund: Safe Cash -> Drawer Loan and Drawer -> Safe Cash Return.
- Deposit custody never becomes Safe Cash automatically.
- Safe Cash has its own ledger, balance, counts, variances, adjustments, witnesses, references, void history, and audit trail.
- Drawer expected cash includes Safe Cash loans/returns and cash refunds exactly once.
- Bank deposits group posted Deposit Drops and remove them from pending deposit custody without changing drawer accounting.
- Register warns when a drawer is below minimum float and suggests the Safe Cash amount required to replenish it.

## End of Day / Reports
- EOD snapshot now stores Safe Cash expected, counted and variance plus pending deposit custody.
- Drawer snapshots store Deposit Drops, Safe Cash loans/returns, drawer movements, and cash refunds.
- Cash Office ledger is available in Reports.
- PDFs separate Deposit Drop reconciliation from the Operating Safe Cash ledger.

## Regression Protection
- New `QA_V2160.py` validates partial returns, exchange differences, livestock guarantees, deposit custody, Safe Cash transfers/counts, bank deposits, cash refund drawer movements, and EOD reconciliation.
- Windows build runs v2.16 QA before producing a distributable release.
