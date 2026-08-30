# DPN Aqua Labs v2.11.6 — Terminal Cleanup Fix

## Terminal Command Center
- Added **DELETE OLD / STALE** for permanent cleanup of offline historical terminal and Hub identities without requiring a separate retire step.
- Only the workstation currently running DPN Aqua Labs / the Store Hub process actually serving the network is protected from deletion.
- Old Hub records are no longer protected merely because their type says `Store Hub`.
- Retiring a terminal automatically enables **Show Retired**, refreshes the table, and reselects the retired record so **Permanent Purge** is immediately available.
- Permanent deletion now removes the record from the authoritative Hub registry, local StoreNode fallback, and local terminal-presence cache, then verifies the Hub no longer returns the ID.
- Live terminals still cannot be permanently deleted while actively heartbeating, preventing immediate resurrection. Shut down or retire/disable a live workstation first.
- Added Hub-side protection against deleting the active Hub service identity.
