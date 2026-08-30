# DPN Aqua Labs Mobile Command Center — v2.20.0 / Mobile 1.5.0

DPN Aqua Labs Mobile 1.5.0 keeps the role-based v2.19 command center and adds a hardened mobile inventory workflow plus responsive interaction improvements.

## Inventory actions
- **Set On-Hand To** writes an exact physical quantity. `0` is valid and means zero units on hand.
- **Adjust By (+/-)** posts a relative movement.
- **Cycle Count** records expected, counted and variance history and can count to zero.
- Adjustment reason and notes are retained in the stock ledger / audit trail.
- The Store Hub validates whole-number quantities and prevents negative on-hand inventory.

## Mobile action sheets
Inventory adjustment and cycle count now use DPN-styled scrollable action sheets rather than chained browser prompts. Save/Cancel remain reachable above Android safe areas on smaller phones.

## Role command center
Role-based Home, manager approval inbox, Store Hub notifications, scanning, Register, Cash Office, returns, purchasing, livestock, AquaNode and work-order modules remain integrated with the Store Hub permission model.

## Required versions
Update the Store Hub to **DPN Aqua Labs v2.20.0** before installing **Mobile 1.5.0**.
