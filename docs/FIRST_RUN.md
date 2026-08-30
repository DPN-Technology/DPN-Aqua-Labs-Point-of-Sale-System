# First Run

On first launch DPN Aqua Labs opens a setup wizard.

Configure:
- Facility name
- MQTT broker host and port
- MQTT TLS
- MQTT credentials

The configuration is stored in the user's application configuration directory rather than in the project database.

After setup, use **System Setup** to change the gateway configuration.

For production, use a secrets manager or Windows-protected credential store rather than distributing MQTT passwords in source code or installer media.
