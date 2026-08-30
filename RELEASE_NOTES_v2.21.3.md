# DPN Aqua Labs POS v2.21.3

Android Mobile advances to v1.8.0 with centralized management and smoother device operations.

## Mobile administration
- Terminal Command Center mobile terminals now support authoritative force sign-out instead of Windows-only queued commands.
- Mobile lock/unlock can immediately invalidate the employee session and display a management message.
- Managers can disable/enable employee sign-in without destroying the paired device credential.
- Pairing can be explicitly revoked when a phone/tablet should no longer access the Store Hub.
- A fleet-wide **Sign Out All Mobile** action revokes all current Android/PWA employee sessions.
- Remote app reload and remote cache refresh commands are delivered through the mobile heartbeat channel.
- Mobile policy is persisted in the Store Hub database so controls survive process/device restarts.

## Mobile UX and reliability
- A forced session revocation returns the employee cleanly to sign-in rather than leaving a broken page behind.
- Revoked pairing returns the app to the pairing screen with a clear management message.
- The Device page now shows centrally managed state, employee/session context, app version, and quick recovery controls.
- Native Android bridge reports battery percentage to the Hub and supports app reload/cache refresh.
- Mobile asset cache advanced to v180; Android app version is 1.8.0 (versionCode 10800).

## Security
- Employee mobile sessions carry creation timestamps and are checked against each device's persistent force-logout generation.
- Locked or login-disabled devices cannot create employee sessions.
- Existing role/permission enforcement remains authoritative for every mobile API request.
