# DPN Aqua Labs v2.16.0 — Returns & Cash Office Operating Guide

## The three cash locations

### Drawer Cash
Physical cash assigned to a specific open register drawer. Sales, cash refunds, Safe Cash loans/returns, and Deposit Drops all affect the amount that should physically be counted at drawer close.

### Deposit Custody
Use **DEPOSIT DROP** when a drawer has excess cash that is being secured for bank deposit. The money leaves the drawer and remains accountable in Deposit Custody until a Bank Deposit is prepared. It is not operating change and cannot be loaned to another drawer.

### Operating Safe Cash
Use Safe Cash for the store's change fund. **Safe Cash -> Drawer** is a balanced transfer: Safe Cash decreases and the drawer expectation increases by the same amount. **Drawer -> Safe Cash** does the reverse. These movements never alter revenue.

## Recommended daily flow
1. Count/open the operating Safe Cash fund.
2. Open each register with its assigned opening cash.
3. If a drawer drops below its configured minimum float, use **Safe Cash -> Drawer**. The application suggests the amount required to restore the float.
4. If a drawer exceeds the configured cash threshold, use **DEPOSIT DROP**.
5. Deposit Drops remain in Deposit Custody until **Prepare Bank Deposit** is completed.
6. Return excess operating change to Safe Cash as needed.
7. Count/reconcile every drawer.
8. Count Safe Cash.
9. Review Deposit Custody / Bank Deposits and complete End of Day.

## Returns
Open **Returns** and search the original sale. Select only the items/quantities being returned. Choose a disposition for every line. Aqua Labs refuses quantities already returned.

Cash refunds require an open drawer and reduce that drawer's expected physical cash. Card refunds are processed on the approved external processor and its reference is recorded in Aqua Labs. Store Credit requires a customer account. Gift Card refunds credit an existing or newly issued gift card.

## Exchanges
Select the original sale and returned item(s), then select replacement merchandise. Aqua Labs calculates return credit, replacement total, and the difference. Only the difference is collected/refunded. The exchange keeps a linked return and replacement-sale audit trail.

## Livestock Guarantees
Use **Livestock Guarantee** for guarantee claims rather than a generic product return. Record the original sale, claim value, optional livestock record, water-test evidence, resolution, notes, and manager approval where required.

## Corrections
Do not delete cash-office history. Use the provided Void actions with a reason. Voiding maintains the original entry and its audit history while reversing its active accounting effect.
