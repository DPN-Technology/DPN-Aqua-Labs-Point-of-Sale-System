# MQTT Broker Setup for DPN AquaNode (Windows)

DPN AquaNode uses MQTT because it is lightweight, reliable for embedded telemetry, and already supported by DPN Aqua Labs.

## Recommended layout

Run the MQTT broker on the always-on Store Hub or another trusted LAN server. Give the desktop/Hub application one broker account and AquaNode controllers a restricted controller account.

## Mosquitto configuration

The `mosquitto` folder contains example broker and ACL files. Adapt the paths for your installation.

1. Install Eclipse Mosquitto for Windows from the official project.
2. Create a data/config folder such as `C:\ProgramData\DPN-Aqua-Labs\mosquitto`.
3. Copy `mosquitto.conf.example` and `acl.example` there and rename/edit them.
4. Create broker accounts with `mosquitto_passwd`; do not place plaintext passwords in the ACL.
5. Allow TCP 1883 only on the trusted LAN if using non-TLS MQTT. Prefer 8883/TLS when traffic crosses an untrusted network.
6. Configure the same broker host/port/username/password in DPN Aqua Labs -> System Setup.
7. Put the AquaNode broker settings in `include/dpn_config.h` before flashing.

## Topic permissions

AquaNode controller account:
- WRITE `dpn/aqualabs/tanks/+/telemetry`
- WRITE `dpn/aqualabs/controllers/+/status`
- READ `dpn/aqualabs/controllers/+/command`

DPN Aqua Labs Hub account:
- READ tank telemetry and controller status
- WRITE controller commands

Do not expose an anonymous MQTT broker to the public Internet.
