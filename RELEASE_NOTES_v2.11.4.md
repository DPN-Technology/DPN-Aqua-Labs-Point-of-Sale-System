# DPN Aqua Labs v2.11.4 — Advanced Terminal Administration

## Terminal Command Center
- Full Hub-owned terminal editor: name, type, location, department, asset tag, station/lane, assignment, display order, and management notes.
- Live fleet search across terminal identity, asset metadata, computer, IP, user and status.
- Status filters for online, offline, signed-in, locked, disabled, version mismatch and retired terminals.
- Stable live rows remain authoritative and continue to update without leap-frogging.

## Safe terminal lifecycle
- **Retire / Remove** replaces fragile direct deletion as the normal removal action.
- Retired records are hidden from the active fleet by default but preserve identity and audit history.
- Hub heartbeat enforcement keeps retired terminals retired and instructs a reconnecting workstation to disable itself instead of silently reappearing.
- **Show Retired** exposes retired terminals for review.
- **Restore Retired** returns a device to the active fleet.
- **Permanent Purge** is a separate destructive operation and is allowed only for a retired, offline terminal after typed confirmation.
- The active Store Hub cannot be retired while it is online.

## Audit and diagnostics
- Selected-terminal administration history shows persisted edits, lifecycle changes and remote command activity.
- Diagnostics now include location, department, asset tag, station/lane, assignment and lifecycle state.

## Compatibility
- Existing store databases receive additive terminal-management columns automatically. No existing sales, employee, aquarium, maintenance or EOD data is removed.
