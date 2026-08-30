# DPN Aqua Labs Mobile 1.6.0 — Android Scanner / Mobile Terminal

Mobile 1.6.0 pairs with DPN Aqua Labs Store Hub v2.21.0 on the private store LAN, default TCP 47823.

## Upgrade order
1. Update/rebuild DPN Aqua Labs Store Hub to v2.21.0.
2. Build `DPN_Aqua_Labs_Mobile_v1.6.0.apk` with `mobile_android\BUILD_ANDROID_WINDOWS.bat`.
3. Install/update the APK, fully close the old app once, reopen, and reconnect to the Hub if needed.

## Logo / launcher behavior
The app reuses the existing DPN Aqua Labs logo. Android now uses a proper adaptive icon (`@mipmap/ic_launcher`) over the DPN dark background, plus a round adaptive icon and a separate monochrome notification icon. This avoids the white legacy-icon container seen on modern launchers.

## Connection
Enter the Store Hub PC LAN IP, for example `192.168.1.20` or `http://192.168.1.20:47823`. The app normalizes it to the `/mobile/` endpoint. Do not use localhost/127.0.0.1 from the phone.

## Mobile 1.6.0 interaction upgrades
- Scroll-safe action sheets with fixed action footer and Android safe-area support.
- Guarded submit buttons to prevent accidental double posting.
- 12-second Store Hub request timeout with clear offline feedback.
- No remaining JavaScript `prompt()`/`confirm()` checkout/operations chains.
- Responsive PO receiving, returns/exchanges, livestock guarantees, approvals, cash drawer, Safe Cash and bank-deposit forms.
- App/background timers and WebView timers pause while Android is not active.
- Exact inventory quantity zero and physical count zero remain supported.
