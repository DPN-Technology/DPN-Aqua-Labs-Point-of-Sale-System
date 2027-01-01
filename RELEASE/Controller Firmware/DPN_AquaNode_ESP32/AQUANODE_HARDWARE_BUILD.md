# DPN AquaNode Tank Monitor — Reference Hardware Build

## Purpose

One AquaNode is intended to supervise one aquarium/tank and publish real measurements to DPN Aqua Labs. It is a monitoring controller, not the sole safety controller for heaters, pumps, dosing equipment, or other life-support equipment. Independent physical safeguards should remain in place.

## Reference controller

- ESP32-WROOM-32 / ESP32 DevKit V1
- 5 V regulated low-voltage power supply sized for the controller and sensor interfaces
- IP-rated enclosure, fused low-voltage input, terminal blocks, strain relief/cable glands
- Optional local LED/buzzer or dry-contact alarm driven through a transistor/interface rather than directly powering a high-current device from a GPIO

## Recommended measurement interfaces

| Measurement | Reference interface | ESP32 interface | Notes |
|---|---|---|---|
| Temperature | Waterproof DS18B20 | OneWire GPIO 4 | Add a 4.7 kΩ pull-up from data to 3.3 V. |
| pH | Atlas EZO-pH on electrically isolated carrier | I²C 0x63 | 1/2/3 point calibration; temperature compensation supported. |
| ORP | Atlas EZO-ORP on electrically isolated carrier | I²C 0x62 | Single-point calibration. |
| EC / TDS / salinity / SG | Atlas EZO-EC on electrically isolated carrier | I²C 0x64 | One interface can supply EC, TDS, salinity and specific gravity. |
| Dissolved oxygen | Atlas EZO-DO on electrically isolated carrier | I²C 0x61 | Supports temperature/salinity/pressure compensation. |
| Water level | 0–3.3 V conditioned level/pressure sensor, or isolated 4–20 mA receiver converted to a 0–3.3 V ADC signal | ADC GPIO 34 | Never apply more than the allowed ESP32 ADC voltage. Calibrate actual EMPTY/FULL ADC values. |
| Leak | Dry contact, leak rope relay, or open-collector leak module | GPIO 26 INPUT_PULLUP | Reference firmware treats contact-to-ground as LEAK. Use isolation for long/noisy runs. |
| Flow | Hall/turbine flow sensor with 3.3 V-safe open-collector pulse output | GPIO 27 interrupt | Level-shift 5 V outputs. Calibrate pulses per US gallon against a measured volume. |

## Chemistry probe isolation

pH, ORP, conductivity and dissolved-oxygen probes are high-impedance/electrochemical instruments. When several probes, pumps and grounded equipment share the same water, ground loops and electrical noise can corrupt measurements. Use electrically isolated carrier/interface boards for the chemistry channels and follow the probe manufacturer wiring instructions. Do not connect BNC shields/probe grounds to random chassis or pump grounds.

## Reference pin map

| ESP32 pin | Function |
|---|---|
| GPIO 21 | I²C SDA — shared isolated EZO bus |
| GPIO 22 | I²C SCL — shared isolated EZO bus |
| GPIO 4 | DS18B20 OneWire temperature |
| GPIO 34 | Conditioned analog water level input |
| GPIO 27 | Flow pulse input |
| GPIO 26 | Leak dry-contact input |
| GPIO 25 | Local alarm control output |
| 3.3 V / 5 V / GND | Per-interface power as specified by the interface board |

## Suggested enclosure layout

Keep the ESP32/network side physically separated from probe connectors and any higher-voltage wiring. Put BNC connectors and chemistry carrier boards on one side, digital/low-voltage terminal blocks on another, and keep pump/AC wiring outside the AquaNode enclosure. Use labeled detachable terminals for level, leak and flow sensors.

## Calibration before deployment

1. Configure the controller ID and exact DPN Aqua Labs tank name in `include/dpn_config.h`.
2. Calibrate the DS18B20 against a trusted thermometer if required by your accuracy target.
3. Calibrate pH using the proper 1/2/3 point procedure and fresh reference solutions.
4. Calibrate ORP using the specified reference solution.
5. Calibrate EC using the probe/interface procedure appropriate to its K value and expected range.
6. Calibrate dissolved oxygen using the interface/probe procedure; configure temperature and salinity compensation.
7. Record the real empty/full raw ADC values for the water-level sensor.
8. Measure a known volume through the flow sensor and calculate real pulses per gallon.
9. Wet-test the leak sensor and verify a critical alert reaches DPN Aqua Labs.
10. Disconnect one probe at a time and verify the UI reports a sensor fault instead of a fabricated value.

## Network architecture

AquaNode -> secured Wi-Fi/LAN -> MQTT broker -> DPN Aqua Labs Store Hub / desktop application -> tank telemetry database -> thresholds / alerts / history.

For production, use MQTT authentication. If the broker crosses an untrusted network, use TLS and a broker CA certificate. Do not expose an unauthenticated MQTT listener directly to the public Internet.

## Interface references

- Atlas Scientific EZO pH: https://atlas-scientific.com/embedded-solutions/ezo-ph-circuit/
- Atlas Scientific EZO ORP: https://atlas-scientific.com/embedded-solutions/ezo-orp-circuit/
- Atlas Scientific EZO EC: https://atlas-scientific.com/embedded-solutions/ezo-conductivity-circuit/
- Atlas Scientific EZO Dissolved Oxygen: https://atlas-scientific.com/embedded-solutions/ezo-dissolved-oxygen-circuit/
- Espressif Arduino ESP32 support: https://github.com/espressif/arduino-esp32
