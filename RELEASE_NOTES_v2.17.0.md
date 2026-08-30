# DPN Aqua Labs v2.17.0 — Register & Loyalty Integrity Audit

v2.17.0 is a full register/customer/loyalty integrity pass across Windows and DPN Aqua Labs Mobile 1.2.0.

## Register customer workflow
- Every fresh transaction begins as **Walk-In Customer**.
- The legacy editable customer combo is hidden from the cashier.
- **SEARCH CUSTOMER** opens an explicit name/phone/email result list; a customer is not attached until **ATTACH SELECTED CUSTOMER** is chosen.
- **WALK-IN** explicitly detaches the customer while keeping the cart.
- Complete Sale, Clear Sale and Hold Sale reset the next transaction to Walk-In.
- Recall Held Sale restores that held sale's customer, or Walk-In when no customer was attached.

## Loyalty
- Cashiers can redeem customer points during checkout.
- Program settings now include earn rate, redemption enablement, points-per-dollar redemption value, minimum redemption and maximum percent of eligible merchandise.
- Redemption and earning are committed in the same database transaction as the sale.
- Every EARN, REDEEM, RETURN_REVERSAL, exchange earn and manager adjustment is stored in the Loyalty Activity ledger.
- Returns reverse points actually earned by the original sale instead of recalculating from current rules.
- Points redeemed on a returned purchase are restored proportionally; full returns restore the full redeemed balance and partial returns cannot double-restore points.
- Receipts separate sale discounts from loyalty rewards and show points earned/redeemed/ending balance.

## Mobile 1.2.0
- Customer lookup shows tier, points, reward value and store credit.
- Walk-In remains the default until a customer is explicitly attached.
- Mobile can redeem points.
- Mobile obtains an authoritative Store Hub quote before tendering.
- Mobile tax calculations now honor each product's taxable flag and customer tax-exempt status.
- Mobile checkout awards/redeems loyalty in the same ledger as Windows.
- Cash tender prompt uses the final quoted total including tax and rewards.

## QA
`QA_V2170.py` verifies Walk-In-first wiring, redemption, earning, mixed taxable/non-taxable quote parity, mobile checkout, exact sale loyalty fields, receipt loyalty disclosure and return reversal.
