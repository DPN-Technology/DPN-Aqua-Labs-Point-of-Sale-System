# DPN Aqua Labs v2.21.0 / Mobile 1.6.0

## A-to-Z audit
- Repackaged the existing DPN Aqua Labs logo as Android adaptive/round launcher icons on a dark background; added a proper monochrome notification icon. No new image artwork was generated.
- Added/refined shared `app/ui_safety.py` for screen-aware resizable dialogs, scrollable form bodies, wrapped rows and fixed footer actions.
- Hardened startup/login, Supplier/Purchasing, Live Stock, terminal/security and legacy detail dialogs against clipping on scaled/small displays.
- Removed duplicate legacy top-clock timer after the v2.1 shell initializes and retained active-page refresh coalescing.
- Replaced remaining Mobile browser prompt workflows with responsive sheets.
- Added API timeouts, submit locking, Android lifecycle pause/resume/destroy handling, and WebView overscroll cleanup.
- Preserved exact-zero inventory and chemistry/count inputs; corrected cash tender default parsing so an explicit zero cannot silently become the amount due.
- Updated mobile cache namespace/assets to 1.6.0 and Android package metadata to versionCode 10600.
- Retained historical compatibility overlays needed by regressions/upgrades but kept obsolete layers out of the runtime application order.
