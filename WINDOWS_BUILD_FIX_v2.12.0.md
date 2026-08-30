# DPN Aqua Labs v2.12.0 - Windows Build QA SQLite Handle Fix

This package corrects a Windows-only release QA cleanup failure in `QA_V2120.py`.

## Symptom

The Windows build could reach the v2.12.0 AquaNode regression test, pass the functional assertions, and then fail while Python attempted to remove its temporary test database with:

`PermissionError: [WinError 32] ... dpn_aqua_labs.db`

## Root cause

SQLAlchemy's SQLite engine pool could retain an open file handle until interpreter shutdown. Windows does not allow `TemporaryDirectory` to unlink a SQLite database while that handle remains open.

## Fix

`QA_V2120.py` now always executes Windows-safe database cleanup in a `finally` block:

- `close_all_sessions()`
- `engine.dispose(close=True)`
- garbage collection
- a short handle-release delay before temporary-directory cleanup

This matches the proven cleanup strategy already used by the v2.11.x Windows QA scripts.

No AquaNode functionality, store data, terminal configuration, or production database behavior was removed or reset by this fix.
