# DPN Aqua Labs v2.11.2 — Live Store Network Hard Fix

This release replaces the prior heartbeat-only terminal recovery with a layered, durable registration model designed for upgraded Windows installations.

## Live Store Network

- The built-in Store Hub server now owns and refreshes its own terminal identity even when no employee GUI session is signed in.
- The Hub is inserted into the same durable `store_nodes` registry used by managed terminals.
- `list_presence` refreshes Hub liveness before returning the registry, so the Hub cannot disappear merely because the GUI heartbeat starts late.
- Workstations synchronously publish presence at application startup and again immediately after employee sign-in.
- While Terminal Command Center is open, the local workstation periodically forces a registration publish in addition to the normal background heartbeat.
- Successful Hub registry reads are cached locally as operational presence metadata. A temporary Hub read failure now leaves known remote terminals visible as OFFLINE instead of clearing the table.
- The running local workstation has a direct recovery renderer. Even if the Hub request, ORM registry query, and normal refresh path fail together, the Live Store Network table still shows the local terminal.
- Terminal identity on an upgraded embedded Hub is normalized to `Store Hub` automatically.
- Presence failures are logged instead of being silently swallowed.

## Data integrity

No synthetic remote terminals are created. Cached remote rows represent terminals previously returned by the authenticated Store Hub, and stale records become OFFLINE based on their real last-seen timestamps.
