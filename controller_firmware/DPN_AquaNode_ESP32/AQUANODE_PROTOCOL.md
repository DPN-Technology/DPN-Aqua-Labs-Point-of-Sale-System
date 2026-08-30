# DPN AquaNode Telemetry Protocol v1

## Topics

- Telemetry: `dpn/aqualabs/tanks/<tank-slug>/telemetry`
- Controller status / LWT: `dpn/aqualabs/controllers/<controller-id>/status`
- Commands: `dpn/aqualabs/controllers/<controller-id>/command`

DPN Aqua Labs v2.12.0 subscribes to the tank telemetry wildcard and controller-status wildcard automatically when the configured MQTT broker is reachable.

## Telemetry packet

```json
{
  "schema": "dpn.aquanode.telemetry.v1",
  "controller_id": "AQUANODE-TANK-001",
  "controller_name": "AquaNode Tank 001",
  "tank": "Tank 1",
  "firmware_version": "1.0.0",
  "sequence": 42,
  "uptime_s": 3600,
  "ip_address": "192.168.1.42",
  "mac_address": "AA:BB:CC:DD:EE:FF",
  "rssi_dbm": -58,
  "temperature": 78.4,
  "ph": 8.12,
  "water_level": 96.5,
  "leak_detected": false,
  "orp_mv": 345,
  "ec_us_cm": 53000,
  "tds_ppm": 26500,
  "salinity_psu": 35.0,
  "salinity": 1.025,
  "dissolved_oxygen_mg_l": 7.8,
  "dissolved_oxygen_percent": 102.1,
  "flow_rate_gph": 620.0,
  "flow_total_gallons": 18452.3,
  "sensor_health": {
    "temperature": "GOOD",
    "ph": "GOOD",
    "water_level": "GOOD",
    "orp_mv": "GOOD",
    "ec_us_cm": "GOOD",
    "dissolved_oxygen_mg_l": "GOOD",
    "flow_rate_gph": "GOOD"
  },
  "sensor_faults": [],
  "capabilities": ["temperature", "ph", "water_level", "leak_detected", "orp_mv", "ec_us_cm", "tds_ppm", "dissolved_oxygen_mg_l", "flow_rate_gph"]
}
```

Aqua Labs stores each valid measurement independently. It does not manufacture values for missing sensors.

## Commands

Basic commands:

```json
{"command":"sample_now"}
{"command":"reboot"}
{"command":"clear_local_alarm"}
```

Calibration command format:

```json
{"command":"calibrate","sensor":"ph","action":"mid","reference":7.000}
{"command":"calibrate","sensor":"ph","action":"low","reference":4.000}
{"command":"calibrate","sensor":"ph","action":"high","reference":10.000}
{"command":"calibrate","sensor":"orp","action":"point","reference":225}
{"command":"calibrate","sensor":"ec","action":"dry"}
{"command":"calibrate","sensor":"ec","action":"high","reference":12880}
{"command":"calibrate","sensor":"do","action":"air"}
{"command":"calibrate","sensor":"do","action":"zero"}
```

Use the calibration procedure and reference solutions specified by the installed probe/interface manufacturer. Do not calibrate from guessed values.
