# DPN Aqua Labs Register & Loyalty — v2.17.0

## Starting a sale
A new sale always begins as **Walk-In Customer**. Scan items normally. Only use **SEARCH CUSTOMER** if the shopper wants their saved account, loyalty points, store credit, tax exemption or other customer benefits attached to this transaction.

## Attaching a customer
1. Select **SEARCH CUSTOMER**.
2. Search by name, phone number or email.
3. Select the correct result.
4. Choose **ATTACH SELECTED CUSTOMER**.

Choosing **USE WALK-IN** or **WALK-IN** detaches the customer without deleting the cart.

## Loyalty redemption
After a customer is attached, **Redeem Points** shows the available balance, reward value and program limits. Applied points reduce the transaction total as a loyalty reward. Points earned on the final qualifying transaction are added only after checkout succeeds.

## Transaction reset rules
- Completed sale -> next sale is Walk-In.
- Clear sale -> Walk-In.
- Hold sale -> the held transaction retains its customer, while the new transaction resets to Walk-In.
- Recall sale -> restores that held transaction's customer, or Walk-In if none was attached.

## Loyalty audit
Open **Loyalty -> Loyalty Activity** to review earn, redemption, return reversal, exchange earn and manager adjustment entries. Search by customer, type, sale/return or reference.

## Returns
v2.17 stores the exact points earned on each new sale. A return reverses only points attributable to the returned value. Redeemed points are restored proportionally on returns; cumulative ledger targets prevent repeated partial returns from restoring the same points twice.

## Mobile
DPN Aqua Labs Mobile 1.2.0 uses the same Store Hub quote and loyalty engine as Windows. It must be paired to a v2.17.0 Store Hub for the new loyalty workflow.
