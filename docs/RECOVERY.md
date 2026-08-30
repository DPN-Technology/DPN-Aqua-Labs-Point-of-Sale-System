# DPN Aqua Labs v1.2 Recovery

## Recovery sequence
1. Stop normal operations.
2. Verify the live SQLite database integrity.
3. Preserve the current database as a timestamped pre-restore copy.
4. Decrypt the backup with the recovery key.
5. Extract into staging.
6. Run SQLite integrity check.
7. Replace the live database only after verification.
8. Reopen the application and verify POS, inventory, tanks, alarms and audit data.

## Recovery drills
Run recovery drills on a copy/staging environment before relying on the procedure during a real outage.

The recovery key is required. Store it separately from the backup.
