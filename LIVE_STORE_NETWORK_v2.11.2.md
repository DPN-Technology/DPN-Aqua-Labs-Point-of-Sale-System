# Live Store Network — v2.11.2 Architecture

## Registration layers

1. **Hub service identity** — the built-in Store Hub publishes itself directly from the encrypted Hub service and refreshes its own liveness on registry reads.
2. **Application presence** — every GUI workstation publishes a signed-in/state heartbeat every few seconds.
3. **Synchronous transition publish** — startup, sign-in, and Terminal Command Center periodically force a publish so an upgraded installation cannot wait indefinitely for a failed background cycle.
4. **Durable StoreNode registry** — Hub heartbeats are written to the authoritative database for stable terminal history.
5. **Local presence cache** — last authenticated Hub results remain visible during transient connection failures and are marked OFFLINE from their original last-seen timestamps.
6. **Local recovery row** — the currently running workstation is rendered directly if the normal registry refresh encounters an unexpected exception.

## Expected result

On the Hub workstation, Live Store Network must show the Store Hub even before a user signs in. Paired terminals appear after their authenticated heartbeat reaches the Hub. Closing a remote workstation leaves its durable row visible and it transitions to OFFLINE rather than disappearing.
