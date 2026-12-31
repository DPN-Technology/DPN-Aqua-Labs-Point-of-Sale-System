# Android Store Hub Connectivity

**Date:** 2026-12-31  
**Status:** Implemented

## Context

The native Android client loads the Store Hub PWA in a WebView and connects to LAN workstations that may expose HTTP on TCP 47823. The application also opens the native camera for barcode and QR scanning.

## Decision

Keep Android LAN cleartext support explicitly documented in the Android network security configuration, while:

- setting the WebView mixed-content mode to never allow,
- disabling file and content access,
- disabling WebView remote debugging,
- disabling application backup,
- requiring camera permission before native scanning,
- using HTTPS where it is available for Store Hub deployments.

The Hub host remains user-configurable so each workstation can point at the intended Store Hub. The Android app does not maintain a second authoritative store database.

## Consequences

- A Store Hub on HTTP is supported for private-LAN deployments.
- The Android manifest does not enable cleartext globally; the network security configuration owns the LAN transport decision.
- HTTPS Hub deployments are preferred and should be used when certificates and LAN trust are available.
- WebView pages cannot freely mix HTTPS/HTTP content or access local file/content providers.
- Native camera and barcode scanning remain local UI boundaries; all business operations go through the authenticated Hub API.

## Validation

- Gradle 9.6.0 debug builds use Android SDK 36.
- Android source/resource tests verify wrapper, SDK-related manifest settings, permissions, backup policy, and WebView mixed-content restrictions.
- Physical device, camera, LAN reconnection, and emulator behavior still require manual validation.
