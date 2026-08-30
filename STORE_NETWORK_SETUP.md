# DPN Aqua Labs v2.10.8 — Store Network

## Architecture

The recommended deployment is one **built-in DPN Store Hub** plus one or more paired workstations.

- Hub database: local SQLite on the Hub PC.
- Client database access: encrypted DPN Store Hub RPC on TCP `47822`.
- Pairing/discovery: temporary encrypted LAN workflow.
- Terminal presence: application-level heartbeat independent of employee login.
- Terminal administration: one authoritative **Terminal Command Center**.
- PostgreSQL: optional legacy/advanced mode only.

## Terminal presence

Each running workstation publishes a heartbeat containing its unique terminal ID, display name/type, computer name, app version, signed-in employee, lock state, disabled state, and latency. The Hub timestamps the heartbeat itself.

The Terminal Command Center keeps rows stable by terminal identity. Heartbeat timing only changes the terminal's status cells; it never changes row order.

## Terminal identity

Sales Lead or higher can select a terminal and edit:

- Terminal Name
- Terminal Type

Supported types include Register, Store Hub, Manager Station, Inventory Station, Aquatics Station, and Office Workstation.

Identity updates are queued through the encrypted Hub command broker and persist in the target workstation's configuration.

## Live synchronization

Business data uses the central Store Hub database. Store revision polling refreshes business data when committed store data changes. Presence heartbeats do not bump the store revision, preventing presence traffic from causing whole-application refresh storms.

## Failure behavior

If a client loses the Hub, the POS should report the connection problem and reconnect when the Hub returns. Do not operate the same store against an unrelated local database during a Hub outage, because that would split the source of truth.
