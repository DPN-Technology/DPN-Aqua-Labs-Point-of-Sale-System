# DPN Aqua Labs — Microcontroller Tank Monitoring Setup

## System created in v2.12.0

The reference controller is **DPN AquaNode**, an ESP32-based tank telemetry controller that publishes measurements into the DPN Aqua Labs application.

### Supported live measurements

- Temperature
- pH
- Water level
- Leak detection
- ORP
- EC / conductivity
- TDS
- Salinity / specific gravity
- Dissolved oxygen (mg/L and saturation %)
- Flow rate and accumulated flow
- Controller firmware, uptime, IP/MAC, Wi-Fi RSSI and sensor-health/fault state

## Deployment sequence

1. Build one AquaNode per tank (or per monitored water system).
2. Add the matching tank in DPN Aqua Labs before commissioning the controller.
3. Install/configure an MQTT broker on the Store Hub or another trusted always-on machine.
4. In DPN Aqua Labs -> System Setup, enter the MQTT broker settings.
5. Open `controller_firmware/DPN_AquaNode_ESP32/include/dpn_config.h` and set the Wi-Fi/MQTT values, unique Controller ID and exact tank name.
6. Wire and calibrate the sensors using `AQUANODE_HARDWARE_BUILD.md`.
7. Build/flash the ESP32 with `BUILD_FIRMWARE_WINDOWS.bat`.
8. Open **Tank Control**. v2.12.0 should auto-connect to MQTT and show the AquaNode once its first valid packet arrives.
9. Open **Device Provisioning** to view controller identity/firmware/network status and send sample/calibration/service commands.
10. Configure warning and critical limits under **Thresholds**.
11. Wet-test the leak detector and validate alert handling before relying on the installation.

## Important behavior

Aqua Labs does not insert simulated sensor values. Each metric is stored independently. If a DO probe fails while temperature and pH are still healthy, the healthy measurements continue to be recorded and the DO channel reports a fault.

The desktop application is supervisory monitoring. Heater, pump, dosing and other life-support protection should retain independent physical controls/interlocks.
