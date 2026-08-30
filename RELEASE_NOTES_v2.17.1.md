# DPN Aqua Labs v2.17.1 — Full Register State & Regression Audit

## Fixed

- Fixed Register switching from Walk-In back to the first/another real customer during refresh.
- Replaced combo-box selection as the transaction customer source of truth with explicit authoritative customer state.
- Added a guaranteed `None` Walk-In sentinel to every compatibility customer-list reload.
- Prevented the seeded `Walk-In Customer` database record from becoming a real sale/loyalty customer.
- Re-applies authoritative customer state before legacy render, checkout and held-sale code executes.
- Re-applies customer state after every legacy/global refresh.
- Disabled the retired v2.15 customer completer after the v2.17 customer panel owns selection.
- Prevented loyalty/credit management from silently falling back to the POS customer outside the POS page.
- Mobile 1.2.1 clears stale customer and redeemed-points state on employee login.
- Updated stale v2.11.4/v2.11.5 QA version/routing assertions so the historical regression suite continues testing current releases.

## Validation

- 17 core unit tests PASS.
- Production-safe integration test PASS.
- Code audit PASS.
- Startup/UI callback audit PASS (718 methods, no unresolved UI callbacks).
- Full historical QA chain through v2.17.1 PASS.
- New `QA_V2171.py` validates canonical Walk-In semantics, compatibility refresh protections and mobile-session reset behavior.
