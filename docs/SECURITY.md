# DPN Aqua Labs Security

## Employee PINs

v2.10.9 stores new and changed employee PINs as salted **PBKDF2-HMAC-SHA256** hashes. The historical `employees.pin` column remains only for database compatibility; a successful login using an old plaintext PIN upgrades that employee to the hash and clears the legacy plaintext value.

Use unique employee identities and do not share PINs. Sales Lead+ override actions and PIN resets are audit logged.

## Protected workstation secrets

Windows builds use Windows DPAPI (`CryptProtectData`) for sensitive local configuration such as MQTT credentials, Store Hub pairing/database secrets, and payment-bridge API tokens. Ordinary JSON configuration contains only non-secret configuration/markers.

## Payment data boundary

DPN Aqua Labs must not receive or store PAN/card number, CVV, magnetic-stripe track data, PIN-block data, or EMV payloads. Integrated card readers sit behind the selected provider/vendor bridge and the POS exchanges transaction metadata only. Network payment bridges require HTTPS; localhost may use HTTP for a local provider service.

Provider PCI scope, reader certification, key injection, refunds/voids and device-management requirements remain the responsibility of the chosen payment provider/integration.

## Operational security

- Use TLS for networked MQTT.
- Use unique credentials per gateway/device.
- Restrict broker ACLs so telemetry publishers cannot issue equipment commands.
- Keep command topics separate from telemetry topics.
- Do not expose the MQTT broker or Store Hub directly to the public internet.
- Keep payment/POS credentials separate from aquarium-device credentials.
- Back up business data, but do not copy DPAPI-encrypted credential blobs between Windows user accounts.
- Database backups fail closed if encryption support is unavailable; v2.10.9 never intentionally writes an unencrypted fallback backup.

## Life-support safety

Credential protection and application alarms do not replace physical safety interlocks. Critical aquarium equipment needs independent fail-safes and manufacturer-rated controls.
