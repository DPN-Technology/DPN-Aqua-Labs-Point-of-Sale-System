# Website Orders API

## Create an order

`POST /api/orders` creates a pending website order and reserves the requested product quantities. This public guest endpoint does not process a card payment. The website and Store Hub must use the intended shared store database.

Example request:

```http
POST /api/orders
Content-Type: application/json
Idempotency-Key: 8d11cde9-9c2a-4e51-9dea-9f7da8d9f9b4

{"items":[{"product_id":1,"quantity":2}],"customer":{"name":"Example Customer","email":"customer@example.invalid"},"fulfillment":"STORE_PICKUP"}
```

`items` must not be empty. Quantities must be positive whole numbers; omitted quantities default to one. The customer needs a name and either an email address or phone number. Supported fulfillment values are `STORE_PICKUP` and `SHIPPING`; the chosen method must be enabled in website settings. Optional customer address fields and order `notes` are stored with the order.

A successful response contains `ok`, `order_number`, `total`, `status`, and a relative `redirect` to the order page. The order starts with payment status `PENDING`. Product prices, availability, and tax are checked on the server. An inactive shared product or inactive website profile cannot be ordered.

The endpoint returns `400` for invalid quantities, fulfillment, or idempotency keys; `404` for a missing product; and `409` for unavailable stock, disabled ordering or fulfillment, or an idempotency key reused with different request data. This list is not an exhaustive input-validation contract.

## Retrying safely

The optional `Idempotency-Key` header accepts a UUID. Generate a new key for each independent order, and reuse it with the **same request body** when retrying an uncertain result. The server stores the key, a request fingerprint, and the resulting order reference in the same transaction as the order and stock reservation. A matching retry returns that order; reuse with different JSON data returns `409`. A failed transaction rolls back its claim. A `503` indicating an unavailable order outcome requires checking with the store before another order is attempted.

The bundled browser checkout retains a pending key in per-tab session storage until success. After a connection failure, retry with unchanged details or contact the store. A changed retry after an already-created order is rejected. Closing the tab can discard the pending key; verify the order with the store before starting again. Separate tabs and clients that omit the optional header are not deduplicated against one another.

The `website_order_submissions` table is additive and is created by the application's normal metadata initialization. Existing orders are not rewritten. Keep submission records with the corresponding orders; removing them removes their retry protection. Back up the store before deployment and validate upgrades for the installation's database backend. SQLite and a sequential local Store Hub transport were exercised; PostgreSQL and multi-Hub concurrency remain unverified.

## Fulfillment in the POS

The Online Orders desktop workspace can mark an order ready, complete it as a POS sale, or cancel it and restore reserved stock. Finalization is conditional on the order not already being completed or cancelled. Cash pickup requires an open drawer and records tender, change, and variance. Card pickup and website/online payment require an already-approved external reference; no card transaction is initiated by this workflow. Other payments require operator confirmation. If the result cannot be confirmed, refresh and verify the order and any payment before retrying or charging again.

For a previously completed card or online order without a payment record, an authorized manager may select **Record External Payment Reference** after independently verifying approval. This creates an audited record and does not process a payment. Existing payment records, including declined records, are not overwritten; escalate those cases for investigation. Historical cash pickup sales without drawer audits require separate investigation rather than automatic reassignment. These controls do not provide idempotency for payment-provider operations.