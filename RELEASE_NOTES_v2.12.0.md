# DPN Aqua Labs v2.12.0 — DPN AquaNode Tank Sensor Controller Platform

## Controller platform

- Added reference ESP32 firmware under `controller_firmware/DPN_AquaNode_ESP32`.
- Monitors temperature, pH, water level, leak, ORP, EC/conductivity, TDS, salinity/specific gravity, dissolved oxygen, and flow.
- Publishes authenticated MQTT telemetry using the DPN AquaNode v1 JSON schema.
- Publishes retained controller online/offline status and accepts controller commands.
- Supports pH/ORP/EC/DO I2C chemistry interfaces, DS18B20 temperature, analog level, dry-contact leak and pulse flow.
- Includes calibration command support and a local alarm output.
- Includes PlatformIO build configuration and a Windows build/flash helper that stays open on failure.

## DPN Aqua Labs application integration

- Tank Control is now the `DPN AquaNode Tank Sensor Command Center`.
- MQTT sensor network automatically subscribes to `dpn/aqualabs/tanks/+/telemetry` and controller status topics.
- AquaNode controllers auto-register from valid real telemetry for an existing active tank.
- Added durable per-metric `SensorMeasurement` history so one failed probe does not block healthy sensor values.
- Extended aggregate tank readings with ORP, EC, TDS, dissolved oxygen, flow, leak, salinity PSU, controller identity and health metadata.
- Added controller firmware/IP/MAC/RSSI/voltage/capabilities/health fields to the device registry.
- Added manual AquaNode provisioning.
- Added threshold metrics for ORP, EC, TDS, DO, flow and leak.
- Sensor faults and leak detection feed the existing tank alert/status system without simulated fallback data.

## Hardware package

See:
- `controller_firmware/DPN_AquaNode_ESP32/AQUANODE_HARDWARE_BUILD.md`
- `controller_firmware/DPN_AquaNode_ESP32/AQUANODE_PROTOCOL.md`
- `controller_firmware/DPN_AquaNode_ESP32/include/dpn_config.example.h`

The desktop application remains supervisory. Independent physical heater/pump/dosing safeguards are still required.
