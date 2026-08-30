# DPN Aqua Labs v2.14.0 — Mobile Operations Platform

- Added Store Hub Mobile API on TCP 47823.
- Added Android/PWA device pairing using the existing temporary 6-digit Store Mesh pairing window.
- Added durable mobile device credentials and Store Network registration as `Mobile Scanner` terminals.
- Added employee mobile login with the existing hashed PIN system and Role Permission Matrix enforcement.
- Added mobile dashboard, native/hardware scanner workflows, inventory lookup/adjust/count, PO receiving, livestock, AquaNode tanks, maintenance, customers, suppliers, purchasing/reorder planning and mobile register workflows.
- Added mobile cash-drawer assignment and reconciliation so cash mobile sales remain compatible with End of Day hard gates.
- External card checkout stores only processor/reference metadata; raw card data never enters Aqua Labs.
- Added Android Studio/Gradle project and Windows APK builder.
- Added Store Hub local-subnet firewall rule for TCP 47823 on newly created Hubs.
- Added v2.14 mobile API regression QA.
