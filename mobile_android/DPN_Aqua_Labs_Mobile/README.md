# DPN Aqua Labs Mobile Android v1.8.3

Native Android shell for the Store Hub-hosted DPN Aqua Labs Mobile application.

- Native camera barcode/QR scanner using ZXing core.
- Hardware scanner / keyboard-wedge input also works in the mobile UI.
- The app never opens the Aqua Labs SQLite database. All data goes through the Store Hub Mobile API on TCP 47823.
- First launch: tap HUB and enter the Store Hub LAN IP (for example `192.168.1.10`).
- On the Windows Hub, open **Store Network -> Open Pairing for 10 Minutes**. Enter the same 6-digit code on Android.

Run `BUILD_ANDROID_WINDOWS.bat` from the parent `mobile_android` folder to create an installable debug-signed APK.


Mobile v1.1 adds Returns, Exchanges, Livestock Guarantees, Deposit Drops, Safe Cash, Bank Deposits, Safe Cash counts, and v2.16-aware drawer reconciliation.
