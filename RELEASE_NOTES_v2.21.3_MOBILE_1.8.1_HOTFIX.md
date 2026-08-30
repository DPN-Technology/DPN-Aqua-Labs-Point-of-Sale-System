# DPN Aqua Labs POS v2.21.3 — Mobile 1.8.1 Hotfix

- Fixed false Mobile Scanner OFFLINE / CONNECTION LOST status by using a 90-second mobile presence grace window and an independent Hub health probe before the app marks itself offline.
- Android WebView no longer replaces a successfully loaded mobile app with the connection-error page after a transient request failure.
- Employee sign-out now routes immediately to the sign-in screen and clears all authenticated navigation, content, menus, scanner/action overlays, cart state, and session state before completing server-side logout.
- Inventory product cards are now single-column on phone widths, with responsive search/scanner controls, stock metrics, filters, prices, locations, and actions that cannot overflow the viewport.
- Mobile cache advanced to v182 and Android version advanced to 1.8.1 (10801).
