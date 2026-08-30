# DPN Aqua Labs v2.18.0 — Mobile UI / Android Usability Audit

- Rebuilt DPN Aqua Labs Mobile as a black/purple responsive interface.
- DPN Aqua Labs logo added to login/pairing, app header, launcher icon, scanner, Hub setup and connection-error experience.
- Replaced the overfilled horizontal module rail with four primary destinations plus a More button.
- More opens a complete permission-aware module menu; every permitted section is reachable without horizontal scrolling.
- Added safe-area aware top/bottom spacing and substantially larger touch targets.
- Cards, row actions, toolbars, grids, tables and modal sheets now reflow on narrow phones and landscape screens.
- Full-screen sheets and dialogs scroll independently, preventing Save/Action controls from being pushed below the screen.
- Native Android Hub configuration moved out of an always-on-top overlay so it cannot cover app controls.
- Store Hub connection error screen now exposes Retry and Change Hub Connection.
- Scanner upgraded to DPN branding, purple frame, haptic feedback and flashlight toggle where hardware supports it.
- PWA/service-worker cache upgraded to v1.3.0 with immediate activation and network-first app-shell updates, preventing stale UI after upgrades.
- Android version: 1.3.0 (versionCode 10300).
