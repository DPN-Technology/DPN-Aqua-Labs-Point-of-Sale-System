# Mobile Checkout API

## Complete a sale

`POST /api/v1/register/checkout` is served by the Store Hub mobile API. It requires a paired device bearer token, an employee session in `X-Employee-Session`, and the `pos` permission. The Hub calculates totals and writes the sale, inventory changes, and applicable cash or loyalty records in its store database.

The mobile interface sends `items` containing product IDs and positive whole-number quantities, `payment_method`, and optional customer and loyalty fields. Cash checkout requires an open drawer for the mobile terminal and a sufficient `tendered` amount. External card checkout requires the approved processor or terminal reference in `external_id`; the mobile API does not process the card or accept raw card data.

Opening a mobile drawer requires a valid terminal identity. Updated clients serialize open requests for the same terminal; separate terminals may have separate drawers. Drawer opening, counted cash, cash tender, and discounts reject non-finite values, and opening or counted cash cannot be negative. The additive `cash_terminal_guards` table is initialized with the database; existing drawer records are preserved.

On success the response includes `ok`, `sale_id`, subtotal, discount, tax, total, change, and loyalty totals. Validation failures are reported as client errors. An unexpected server failure returns a generic error; the sale's outcome may be unknown and must be verified before taking payment again.

## Retrying safely

The optional `idempotency_key` request field accepts a UUID. Generate one key for each independent sale and reuse it with the same request body when retrying an uncertain result. The Hub records the key, request fingerprint, terminal identity, employee identity, sale ID, and original response in the same transaction as the sale. Matching retries by the same device and employee return the original result. Reusing the key with a different payload, device, or employee is rejected. A failed transaction rolls back its claim.

The bundled mobile web interface retains a pending key in per-tab session storage until the Hub confirms success. It displays a persistent warning after an uncertain checkout. Before retrying or taking payment again, verify the sale in POS history and, where applicable, verify the external terminal or payment-provider record. Escalate unresolved discrepancies to a manager. If checkout is reopened with an unresolved key, the interface requires the employee to acknowledge that verification and explains that acknowledgment clears the old cart; the application does not independently verify the payment. If the tab or app session is lost, the cart and pending key may not be recoverable; verify the original sale before starting another transaction.

The quote response advertises `checkout_idempotency: true` when the Hub supports this contract. The updated mobile interface will not open a new checkout against a Hub that does not advertise support; update the Hub before using the updated client.

Separate tabs, separate keys, and older clients that omit the optional key are not deduplicated against each other. This mechanism does not initiate, reverse, or reconcile payment-provider transactions. Do not remove submission records while their sales may need retry protection.

The additive `mobile_checkout_submissions` table is created during normal database initialization. Existing sales are not rewritten. Back up the store before deployment and validate upgrades for the installation's database backend. Tests cover SQLite, authenticated loopback HTTP, and sequential loopback Store Hub transport; PostgreSQL and concurrent multi-Hub behavior remain unverified.