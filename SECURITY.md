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

### Narrowly scoped Pillow advisory exception — CVE-2026-137940

- **Affected dependency:** Pillow 13.0.0, installed transitively by the PDF/reporting dependency stack.
- **Advisory status at review (December 30, 2026):** The PyPI/GitHub advisory lists versions through 13.0.0 as affected and does not list a patched PyPI release.
- **Vulnerable operation:** The issue is in Pillow's `ImageMath` integer divide/modulo handling for signed 32-bit `INT32_MIN` values with a divisor of `-1`. It requires an application to invoke those ImageMath operations on a suitable mode-`I` image.
- **Application reachability review:** The application repository has no Pillow imports and no `ImageMath` invocation. Pillow is present as a transitive package for ReportLab functionality; the POS application does not use the affected ImageMath API.
- **Control:** The dependency audit exception is limited to this single CVE ID. All other dependency findings remain blocking. Do not feed untrusted images into Pillow ImageMath division/modulo operations.
- **Re-evaluation:** Remove the exception and upgrade Pillow as soon as an upstream PyPI release fixes this issue. Re-run the dependency audit and regression suite before release.

This is a temporary, documented risk acceptance for an upstream-unfixed, currently unreachable code path. It is not a blanket exception for Pillow or for future vulnerability findings.
