# DPN Aqua Labs Mobile 1.5.0 — Inventory & Workflow UI

## Inventory Adjustment
Open **Inventory**, scan/search an item, then select **ADJUST STOCK**.

Choose one mode:
- **Set On-Hand To** — sets the exact physical quantity. Entering `0` makes on-hand exactly zero.
- **Adjust By (+/−)** — adds or subtracts a quantity from the current stock.

Every actual change is written to the stock-adjustment ledger with employee, reason, notes and timestamp. Setting stock to the quantity it already has is a clean no-op and does not create a fake ledger movement.

## Cycle Count
**CYCLE COUNT** records system quantity, physical count, variance, reason and notes. A physical count of `0` is valid.

## Improved Mobile Sheets
Mobile 1.5 replaces several chained browser prompts with responsive, scrollable action sheets for inventory adjustment/counting, livestock intake/health, new customer creation, Deposit Drops and Safe Cash movement/counting.

## Performance
Search requests are debounced and background heartbeat/notification polling pauses while Android is hidden, reducing unnecessary Hub traffic and UI churn.
