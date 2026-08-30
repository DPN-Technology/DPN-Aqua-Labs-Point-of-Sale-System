# DPN Aqua Labs v2.15.0 — Advanced Register Checkout & Cash Control

## Register customer workflow
- Every new transaction begins as **Walk-In Customer**.
- The customer selector is searchable by name, phone or email.
- Typing a partial query does not silently retain the previous customer; loyalty/store-credit context attaches only after an actual customer result is selected.
- Completing or clearing a sale resets the next transaction to Walk-In.

## Cash safe drops
- Added immutable `cash_safe_drops` records with drawer, employee, amount, bag/envelope ID, reason, witness, notes and void history.
- Safe drops reduce expected physical drawer cash while leaving sales/revenue unchanged.
- Drawer close now reconciles `opening + net cash - cash refunds - posted safe drops`.
- Safe-drop totals are included in End-of-Day readiness, drawer snapshots, linked EOD details, Store Operations reports and PDFs.
- Configurable maximum drawer-cash threshold and minimum drawer float display a **SAFE DROP DUE** warning on the register.

## Receipt printer and cash drawer
- Added Windows receipt-printer selection and automatic receipt printing.
- Added DPN-branded thermal receipt rendering/PDF archive with the DPN Aqua Labs logo, customer, cashier, items, totals, payment, tender/change and loyalty information.
- Added receipt reprint from the register.
- Added cash-drawer kick via a receipt printer's ESC/POS drawer port, including configurable drawer pin/pulse and a test action.
- The drawer kick runs immediately after a cash transaction is committed; hardware errors warn the cashier without losing the completed transaction.

## Customer-facing display
- Added a resizable/full-screen second-monitor customer display.
- Mirrors customer/walk-in status, cart lines, subtotal, discount, tax and total in real time.
- Shows payment-complete/change-due messaging before returning to the idle screen.
- Display monitor and idle message are configurable from Retail Hardware Settings.

## Release safeguards
- Added `QA_V2150.py` and included it in `build_windows.bat` before packaging.
- Windows installer/version metadata updated to v2.15.0.
