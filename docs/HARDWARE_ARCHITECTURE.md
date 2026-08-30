# DPN Aqua Labs Hardware Architecture

## Recommended production topology

Sensors / controllers -> local MQTT broker -> DPN Gateway -> SQLite/PostgreSQL -> desktop dashboard.

### Suggested device classes
- Temperature probe
- pH probe
- Salinity/conductivity probe
- ORP probe
- Water-level/float sensor
- Leak sensor
- Flow meter
- Heater relay/controller
- Chiller relay/controller
- Return pump controller
- ATO controller
- Dosing pump controller
- Lighting controller

## MQTT topic convention

`dpn/tanks/<tank-name>/telemetry`
`dpn/tanks/<tank-name>/heater`
`dpn/tanks/<tank-name>/pump`
`dpn/tanks/<tank-name>/ato`

Telemetry JSON:
`{"tank":"REEF-01","temperature":78.1,"ph":8.12,"salinity":1.025,"water_level":96,"flow":8.4,"orp":355}`

## Safety

DPN software is supervisory. Heaters, pumps, ATO, and other life-support equipment should have independent physical safety limits and fail-safe controllers. Network loss must not create a dangerous state.
