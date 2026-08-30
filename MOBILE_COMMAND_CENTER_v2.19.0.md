# DPN Aqua Labs Mobile 1.4.0 — Role Command Center & Manager Approvals

## Role-based Home
The Home page is built from Store Hub permissions instead of a single generic dashboard.

- **Management**: sales today, transactions, average ticket, refunds, Safe Cash, Deposit Custody, employees clocked in and manager approvals.
- **Inventory**: low/out-of-stock, open POs, work orders, alerts and approval status.
- **Aquatics**: critical/open alerts, quarantine, treatment, work orders and overdue maintenance.
- **Cashier/Register**: drawer expected cash, own approvals, alerts and stock warnings.
- **Other staff**: alerts, work orders, approvals and clocked-in status.

Quick Actions are permission-aware and are returned by the Store Hub, so employees do not receive shortcuts for modules their role cannot use.

## Manager Approval Inbox
Sensitive mobile actions no longer require a cashier to hand the phone to a manager or share a manager PIN.

1. Employee attempts an operation requiring management authority.
2. Store Hub writes an immutable `approval_requests` record with employee, terminal, action type, amount, sanitized action details and a 30-minute expiration.
3. Manager receives the request in **More → Approvals** and can APPROVE or DENY with a note.
4. The original employee sees the decision in **My Approvals**.
5. An approved request exposes **CONTINUE APPROVED ACTION** on the same device.
6. Store Hub validates the employee, terminal action type and amount, then consumes the approval exactly once.

Approval requests currently cover the existing management-gated mobile workflows:
- return/refund above threshold
- exchange above threshold
- livestock guarantee above threshold
- Safe Cash → Drawer
- Drawer → Safe Cash
- Safe Cash adjustment
- Safe Cash count
- bank-deposit preparation

Legacy manager username/PIN approval remains supported only for older clients; Mobile 1.4.0 uses the approval inbox.

## Store Hub Live Notifications
The Store Hub exposes a private-LAN notification feed for:
- unacknowledged store/AquaNode alerts
- newly submitted manager approvals
- approved/denied requests for the requesting employee

The Android shell registers the **Aqua Labs Store Operations** Android notification channel. On Android 13+ it requests notification permission. The web/mobile client polls the private Store Hub and asks the native Android shell to post a system notification for new events.

This is a private Store Hub notification system, not a public cloud push service. Do not expose TCP 47823 directly to the Internet.

## Approval Security
- Device must still be paired and enabled in Terminal Command Center.
- Employee session must still be valid.
- Managers must have a recognized manager role.
- Approval is scoped to the requesting employee and action type.
- Amount must match the approved amount.
- Duplicate-pending detection also compares the sanitized action payload.
- Approval expires after 30 minutes.
- Approval becomes CONSUMED after one successful authorization attempt and cannot be reused.
- Manager PINs are not stored in approval records.
- Card numbers, CVV, track data and device/session secrets are excluded from approval details.
