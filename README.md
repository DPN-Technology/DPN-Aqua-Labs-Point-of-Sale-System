# DPN Aqua Labs v2.21.4

Current audited release: Windows POS v2.21.4 + DPN Aqua Labs Mobile v1.8.3 with Cash Office control fixes, terminal-aware drawer reconciliation, centralized dynamic version reporting, normalized management roles, and mobile compatibility hardening.

## Release highlights
- Existing DPN Aqua Labs artwork is packaged as an Android adaptive launcher icon with a dark background and a dedicated monochrome notification icon. No new logo artwork is generated.
- Shared Qt screen-safety helpers keep long forms scrollable and Save/Cancel controls reachable on small/scaled Windows displays.
- Supplier, purchasing, livestock, setup/login, terminal/security, history and modern retail forms inherit the responsive dialog framework.
- Mobile 1.8.3 replaces remaining browser prompt chains with responsive action sheets for receiving, checkout, returns, exchanges, guarantees, approvals, drawer operations, Safe Cash and bank deposits.
- Mobile requests time out cleanly instead of hanging indefinitely; background WebView/timers pause with Android lifecycle.
- Inventory exact-zero and zero-valued physical/chemistry inputs remain valid.
- Historical regression coverage is retained; old overlay modules needed for upgrade/QA compatibility remain non-runtime rather than being deleted unsafely.

Build Windows with `build_windows.bat`. Build Android with `mobile_android\BUILD_ANDROID_WINDOWS.bat`. Update the Store Hub before installing Mobile 1.8.3.
