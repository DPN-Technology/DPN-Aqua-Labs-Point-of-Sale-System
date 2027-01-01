# Register and Overview Redesign - v2.30

## Architecture

`app/modern_ui_v30.py` is the authoritative Register and Overview presentation overlay. It is applied after the established v2.17 customer, loyalty, checkout, and retail overlays in `app/main.py`.

The v2.30 implementation preserves the existing transaction handlers, database models, refresh chain, payment boundaries, and held-sale behavior. It does not create a second cart or accounting implementation.

## Register

The Register uses a compact cashier header, fixed search and filter controls, an independently scrollable product table, a transaction cart with quantity controls, a fixed transaction summary, and existing payment actions.

The cart and checkout controls use the existing `cart`, `render_v19`, `checkout_v19`, customer, loyalty, and inventory functions. The v2.17 customer/loyalty upgrade is reapplied at the v2.30 POS boundary.

The responsive HBox layout keeps the catalog and sale workspace inside the usable page width. The POS remains bounded at 1024x768 and tablet-sized viewports.

## Overview

The Overview uses live `Sale`, `Product`, `Customer`, and `Alert` records. Its primary values are:

- Today's completed-sale revenue.
- Average completed-sale ticket.
- Completed transaction count.
- Retail units on hand.
- Products at or below reorder point.
- Unacknowledged alert count.

Recent transactions and inventory/aquarium task rows contain working navigation to Inventory or Tank Control. The dashboard refresh action updates the existing live database values and timestamp.

## Compatibility

The v2.30 page builder retains legacy `v19_avg_ticket`, `v19_open_orders`, `v19_customer_summary`, and refresh fields that older overlays read. Missing compatibility widgets no longer allow an early refresh to raise an `AttributeError`.

## Validation

Run `python tools/ui_redesign_smoke.py` with `QT_QPA_PLATFORM=offscreen` and an isolated `LOCALAPPDATA`. The runner validates 1920x1080, 1600x900, 1440x900, 1366x768, 1280x720, 1024x768, 768x1024, 2560x1440, and 3840x2160.

Screenshots are written outside the repository to a temporary directory. Offscreen geometry validation does not replace physical-device, printer, drawer, card-terminal, or Windows visual certification.
