# DPN Aqua Labs Commissioning

## 1. Verify the release before connecting store hardware

Run the production-safe regression suite. Tests use isolated/in-memory data and do not inject telemetry or alerts into the configured Store Hub.

```text
python tools/integration_test.py
python tools/run_tests.py
```

## 2. Create the first owner account

A clean installation has no default employee credentials. On first launch, create the Owner / Executive account and choose a private PIN.

## 3. Configure the Store Hub

Create or pair to the built-in Store Hub, confirm Terminal Command Center heartbeat/status, and verify every workstation has a unique terminal name/type.

## 4. Configure real aquarium telemetry

Add actual tanks, devices, thresholds, and MQTT gateway information. DPN Aqua Labs does not fabricate tank readings. A reading is stored only when the required telemetry fields are present and numeric.

## 5. Configure Register hardware

Use a USB/Bluetooth keyboard-wedge barcode scanner or configure the payment mode under Register → Hardware Setup. See `REGISTER_HARDWARE.md` in the project root.

## 6. Validate operating controls

Before going live, verify employee permissions, tax/loyalty settings, inventory counts, cash-drawer opening/closing, terminal lock/manager override, backups/recovery, and notification destinations.
