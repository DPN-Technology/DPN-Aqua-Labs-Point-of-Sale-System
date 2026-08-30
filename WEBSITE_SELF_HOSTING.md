# DPN Aqua Labs v2.9 Self-Hosted Website

The `Website Server` component is designed to run on hardware you control. The recommended layout is one always-on Store Hub running PostgreSQL, DPN Aqua Labs POS terminals on the private store LAN, and the website server running either on the Store Hub or another trusted server. The website talks directly to the same PostgreSQL source of truth; public visitors never receive database credentials.

## Easiest setup on the Store Hub

1. Build/install DPN Aqua Labs v2.9 and make sure **System Setup → Store Database Doctor** reports a healthy connection.
2. Open the release folder and go to `Website Server\website`.
3. Run `install_website.bat`.
4. The setup detects the POS Store Network settings and encrypted database credential when run under the same Windows account. Choose to reuse them.
5. Choose a website admin password and HTTP port (default `8088`).
6. Run `start_website.bat`.
7. On another LAN computer, browse to `http://<website-server-ip>:8088`.
8. Web administration is at `/admin`.

## Running on separate hardware

Copy the entire `Website Server` folder to the server. Run `website\install_website.bat`, then enter the Store Hub LAN IP, PostgreSQL port, database name, application database user and password. The website server must be able to reach PostgreSQL over the trusted store LAN/VPN.

## Internet publishing

Do **not** expose PostgreSQL port 5432 to the Internet. Only expose the website through HTTPS. Put IIS, Nginx, Caddy, HAProxy or another reverse proxy in front of the website service and proxy HTTPS traffic to `127.0.0.1:8088` (or the port you choose). Set `DPN_COOKIE_HTTPS=1` in `website\.env` after HTTPS is configured.

## POS integration

- Product quantities and prices are read live from the POS database.
- Product images come from the POS `ProductAsset` records.
- Website checkout creates a `WebsiteOrder` and reserves stock transactionally.
- The POS receives orders in **Store Ops → Online Orders**.
- Marking an order **Ready** updates the website order status.
- **Complete / Paid** creates a normal POS `Sale`, so the transaction appears in POS sales reporting.
- **Cancel & Restore Stock** returns reserved quantities to inventory.
- Website admin inventory edits increment StoreRevision so POS terminals refresh from the central database.

## Payment note

v2.9 intentionally does not pretend to process credit cards. The built-in checkout creates/reserves an order for pickup or later payment. A real payment processor can be integrated later using its official server-side SDK/webhooks without exposing card data to DPN Aqua Labs itself.
