# DPN Aqua Labs v2.11.6 — Visible Advanced Terminal Administration

## Root-cause fix
The legacy v2.7 overlay created and cached the Store Network QWidget directly during `Main.build()`. Later versions changed `Main.page()` to return Terminal Command Center, but navigation uses the already-cached `self.pages['Store Network']`; therefore v2.11.4 backend/admin code could exist without ever appearing on screen.

v2.11.6 fixes the construction path itself and also performs a final post-startup cached-page repair. The visible Store Network page is now the advanced Terminal Command Center.

## Visible terminal administration
- Edit Selected button and double-click-to-edit
- Permanent terminal name/type/location
- Department, asset tag, station/lane, assigned-to and management notes
- Display ordering
- Enable/disable, remote lock, force sign-out and restart
- Safe Retire / Remove lifecycle
- Show Retired, Restore Retired and protected Permanent Purge
- Search and status filters
- Diagnostics, version/latency state, admin history and remote command audit
