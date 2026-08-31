# Security Policy

## Supported Versions

DPN Technology actively supports the current release line on the `main` branch. Older release notes and compatibility code may remain in the repository for migration and regression purposes, but security fixes should be applied to the current supported build first.

## Reporting a Security Issue

Do **not** place passwords, API keys, payment data, customer data, employee data, MQTT credentials, database contents, exploit details, or other sensitive information in a normal GitHub issue.

Use GitHub private vulnerability reporting if it is enabled for this repository, or report the issue through an established private DPN Technology security/administrative channel.

Include:
- Affected version
- Affected component
- Reproduction steps
- Security impact
- Whether live credentials/data may have been exposed
- Suggested mitigation, if known

## Sensitive Data Rules

Never commit:
- `.env` files
- Live store databases
- Customer or employee exports
- Payment credentials
- MQTT usernames/passwords
- API tokens
- Private keys/certificates
- Backup archives containing production data
- Device/controller secrets

Use example/template configuration files with non-production values.

## Aquarium Safety

Software monitoring and automation is supervisory. Life-support equipment such as heaters, chillers, return pumps, ATO systems, dosing systems, and lighting controllers should keep independent physical safety limits and fail-safe behavior.

## Dependency and Patch Handling

Security-related dependency updates should be reviewed promptly and tested through the repository CI/regression suite before production deployment.
