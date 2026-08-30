# DPN Aqua Labs v2.19.0 / Mobile 1.4.0

## Mobile Command Center
- Added role-specific Home dashboards for management, inventory, aquatics, cashier/register and general staff.
- Added Store Hub-authoritative KPIs for sales, transactions, average ticket, refunds, Safe Cash, Deposit Custody, low/out stock, open POs, alerts, quarantine/treatment, work orders, clocked-in staff and approvals.
- Quick Actions now come from the employee permission set.

## Manager Approval Inbox
- Added persistent `approval_requests` records.
- Added manager inbox and employee request-status views.
- Added Approve/Deny decisions with manager identity, timestamp and note.
- Added one-time approval consumption and 30-minute expiration.
- Added exact amount/action matching and sanitized-detail duplicate detection.
- Connected approvals to returns, exchanges, livestock guarantees, Safe Cash movements/counts and bank-deposit preparation.
- Mobile 1.4.0 no longer requires shared manager PIN entry for these flows.

## Android Notifications
- Added Store Hub alert/approval notification feed.
- Added Android notification channel and Android 13+ POST_NOTIFICATIONS permission.
- New AquaNode/store alerts and approval events can surface as native Android notifications while the app is connected to the Store Hub.

## Quality / Release Hardening
- Added `QA_V2190.py` with one-time approval lifecycle and role-dashboard checks.
- Added HTTP end-to-end validation of cashier request → manager approval → action completion → employee notification feed.
- Restored `QA_V2180.py` in the Windows release builder after the version bump so the v2.18 responsive-layout regression continues to run before v2.19 QA.
- Updated historical release-version allowlists for v2.19 without removing their functional checks.
