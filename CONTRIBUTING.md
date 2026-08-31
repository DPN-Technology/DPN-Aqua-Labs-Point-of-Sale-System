# Contributing to DPN Aqua Labs

DPN Aqua Labs is a private DPN Technology project. Changes should preserve existing retail, aquarium, cash-office, mobile, network, and hardware behavior unless the change intentionally replaces it.

## Preferred Workflow

1. Create a branch from `main`.
2. Make a focused change.
3. Add or update regression coverage.
4. Run the automated test suite.
5. Update version/release documentation when behavior changes.
6. Open a pull request and complete the PR checklist.
7. Merge only after required CI checks pass.

## Local Validation

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Run the core test suite:

```bash
python tools/run_tests.py
```

For desktop UI work, also run the release-specific QA scripts relevant to the affected subsystem.

## High-Risk Areas

Extra review is required for:
- Authentication and permissions
- Cash Office / drawers / End of Day
- Payments and refunds
- Customer/employee data
- Database migration/recovery
- MQTT/controller commands
- Mobile API compatibility
- Network/store-hub behavior
- Secrets/configuration
- Installer/update behavior

## Version Discipline

When shipping a release, keep the application version, installer metadata, Android version, README badges, changelog, and release notes consistent.

## Security

Follow `SECURITY.md`. Never commit production credentials, private data, database copies, or hardware secrets.
