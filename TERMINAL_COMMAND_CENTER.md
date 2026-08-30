# DPN Aqua Labs v2.11.1 - Terminal Command Center

Open **Administration -> Terminal Command Center**.

## Live status

Every running DPN Aqua Labs workstation publishes application-level presence independently of employee login. The screen shows terminal name/type, computer, Hub-observed IP, signed-in user, state, connectivity, version health, latency and Last Seen.

The current workstation is also supplied as a local fallback. If an older installation missed startup heartbeat initialization, opening Terminal Command Center re-starts/wakes the service and reasserts the signed-in user so the table cannot remain completely blank while the application itself is running.

## Stable rows - no leap-frogging

Terminal positions are assigned from the durable terminal identity/Hub registry, not heartbeat age. Heartbeats only update the cells in the existing row. A later heartbeat from another register cannot move that register above or below another row.

## Edit terminal settings

Select a terminal. Sales Lead or higher can change:

- Terminal Name
- Terminal Type
- Physical Location
- Management Notes

The Hub owns these fields so a workstation heartbeat cannot overwrite a manager's edits. The editor also protects in-progress typing from the live refresh timer.

## Remote controls

Sales Lead or higher can remotely Lock Terminal, Force Sign Out, Restart App, Disable/Enable Terminal, run Diagnostics and Forget an offline terminal record.

## Local lock

Use **Lock Terminal** or `Ctrl+L`. The signed-in employee can unlock with their PIN. Sales Lead or higher can use Manager Override with their own username and PIN. Locking does not sign out the employee and does not stop the terminal heartbeat.
