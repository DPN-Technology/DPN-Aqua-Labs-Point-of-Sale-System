# DPN Aqua Labs Testing

Release builds run production-safe checks before PyInstaller packaging:

1. Isolated in-memory database/bootstrap integration test.
2. Unit tests for safety classification and retail rules.
3. Barcode normalization and payment-bridge security tests.
4. Startup/UI callback regression audit.
5. Store Hub encrypted RPC, pairing, persistent-connection, presence, terminal-command and lock/sign-out regression tests.
6. v2.10.9 source audit verifying runtime simulator/demo seeds remain removed.

The automated suite must not write synthetic telemetry, alerts, device commands, products, employees, or other test data into the configured Store Hub database.

Real card-reader certification/integration must also be tested with the selected provider's approved test environment and hardware. DPN Aqua Labs' generic payment bridge tests verify the local integration contract; they do not replace provider certification.
