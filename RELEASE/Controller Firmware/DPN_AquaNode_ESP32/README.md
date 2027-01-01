# DPN AquaNode ESP32 Firmware

This is the reference firmware for the DPN Aqua Labs v2.12.0 tank-monitor controller.

## What it monitors

- Temperature
- pH
- Water level
- Leak state
- ORP
- EC / conductivity
- TDS
- Salinity / specific gravity
- Dissolved oxygen (mg/L and saturation %)
- Flow rate and accumulated flow
- Controller Wi-Fi signal, firmware identity, uptime and per-sensor health

## Build

1. Install PlatformIO Core or PlatformIO for VS Code.
2. Edit `include/dpn_config.h`.
3. Set Wi-Fi, MQTT broker, Controller ID and exact tank name.
4. Calibrate water-level and flow constants for the installed sensors.
5. Run `BUILD_FIRMWARE_WINDOWS.bat` or `pio run`.
6. Flash with `pio run -t upload`.
7. Open serial monitor at 115200 baud for commissioning.

## DPN Aqua Labs

In DPN Aqua Labs, configure the same MQTT broker under System Setup. v2.12.0 automatically subscribes to `dpn/aqualabs/tanks/+/telemetry` and will auto-register an AquaNode when it receives a valid real telemetry packet for an existing active tank.

See `AQUANODE_HARDWARE_BUILD.md` and `AQUANODE_PROTOCOL.md` before wiring/calibration.
