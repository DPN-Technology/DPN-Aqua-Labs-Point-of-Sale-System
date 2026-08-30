# DPN Aqua Labs v2.11.1

Publisher: DPN Technology

This stabilization release links End of Day and Reports around one verified closeout record and hardens Live Store Network presence.

Highlights:
- Hard-gated End of Day with drawer, cash-sale, time-clock, break and card-settlement requirements.
- Immutable per-drawer snapshots on every posted business-day close.
- Automatic final EOD PDF generation and report-state tracking.
- Reports includes Drawer Reconciliation and End of Day Integrity views.
- Full Operations PDF and individual final EOD PDF export.
- Self-healing terminal presence service and local-terminal fallback.
- Serialized heartbeat persistence to eliminate duplicate terminal-identity races.
- Stable terminal row ordering independent of heartbeat timing.

## Windows builder reliability hotfix
- `build_windows.bat` now runs inside a protected `CMD /K` host so a double-clicked build console cannot silently disappear when a build step fails.
- Added `tools/build_stream.py` to stream venv, pip, regression, PyInstaller, runtime smoke-test and Inno Setup output to both the screen and `BUILD_LOGS\last_build.log`.
- Preserves the previous build transcript as `BUILD_LOGS\previous_build.log`.
- Failure handling prints the last 80 build-log lines automatically before returning control to the protected console.
- pip/bootstrap dependency installation now uses retry/timeout protection and prefers binary wheels for the Windows release environment.
