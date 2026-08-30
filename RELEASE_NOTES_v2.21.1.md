# DPN Aqua Labs POS v2.21.1

Maintenance hardening release based on the v2.21.0 A-to-Z cleanup.

- Android launcher foreground no longer adds an artificial 18dp inset; the supplied DPN Aqua Labs artwork now fills the adaptive launcher foreground and the launcher mask supplies the final shape.
- Android mobile version advanced to 1.6.1 / versionCode 10601 and mobile web cache assets advanced to v161 so installed devices do not retain stale logo/UI resources.
- Revalidated exact mobile inventory setting, including setting on-hand quantity to zero without treating zero as a missing value.
- Revalidated scrollable supplier/livestock/forms, action-sheet scrolling, screen-aware dialogs, table scrolling and retained desktop/mobile runtime cleanup.
- Re-ran production code audit and automated regression suite after changes.
