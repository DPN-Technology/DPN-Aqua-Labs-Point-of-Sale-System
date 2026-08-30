# DPN Aqua Labs v2.11.1 - Live Store Network

Terminal presence uses a durable Store Hub registry plus application-level heartbeats.

- Every running workstation has a permanent terminal ID.
- The presence service starts independently of employee login and self-heals if Store Network was configured after startup.
- Opening Terminal Command Center reasserts the signed-in employee into the heartbeat and wakes the presence service.
- A local workstation is injected as a fallback so a running Terminal Command Center cannot render as a completely blank list.
- Every encrypted heartbeat updates the Hub-owned `StoreNode` registry.
- The registry survives Store Hub UI/service restarts.
- Live heartbeat fields update connectivity, state, signed-in user, lock status, version and latency.
- Heartbeat writes are serialized so competing GUI/background writes cannot race to create the same terminal record.
- Hub-owned name, terminal type, physical location, management notes and sort identity are not overwritten by client heartbeats.
- Terminal Command Center updates cells in place and keeps each terminal on a stable row; heartbeat timing never reorders rows.
- Terminal identity/location/notes are editable by Sales Lead+.
- Remote lock, sign-out, restart and enable/disable continue to use the encrypted Hub command broker.
