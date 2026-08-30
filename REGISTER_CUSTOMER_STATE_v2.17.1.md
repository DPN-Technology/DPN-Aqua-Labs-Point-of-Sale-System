# DPN Aqua Labs v2.17.1 — Register Customer State

## Walk-In is now a real transaction state

A new sale always starts with `customer_id=None`. That state means **WALK-IN CUSTOMER** and remains authoritative until the cashier explicitly searches for and attaches a customer.

The historical `Walk-In Customer` row in the customer table remains only for backward database compatibility. It is never attached to a sale, never earns loyalty, and never becomes the customer merely because a combo box refreshes.

## Why the previous build could jump customers

Older POS layers retain a hidden `QComboBox` for compatibility. A refresh could clear and repopulate that combo. If there was no true `None` sentinel at that exact moment, Qt selected row zero, which was a real customer. Later checkout layers still read the compatibility combo and therefore saw that unintended customer.

v2.17.1 makes `_v2170_customer_id` the authoritative state and treats the combo as a mirror only. The mirror always has an explicit Walk-In sentinel at row zero, strips the seeded Walk-In database row, and is restored from authoritative state after every legacy refresh.

## State transitions

- New Register page → Walk-In
- Press WALK-IN → Walk-In
- Cancel customer search → unchanged; Walk-In stays Walk-In
- Explicitly ATTACH SELECTED CUSTOMER → chosen customer
- Clear Sale → Walk-In
- Complete Sale → Walk-In
- Hold Sale → next transaction Walk-In; held record keeps its original customer
- Recall held Walk-In sale → Walk-In
- Recall held customer sale → that stored customer
- Customer deleted/invalid → falls back to Walk-In
- Store/customer refresh → transaction state does not change

## Loyalty safety

Walk-In never creates a loyalty account and cannot earn/redeem points. Loyalty management pages no longer fall back to whatever customer happens to be attached in the POS when no member row is selected.

## Android Mobile 1.2.1

A new employee login clears stale mobile cart customer and point-redemption state. A mobile transaction therefore starts Walk-In until customer search/attach is used.
