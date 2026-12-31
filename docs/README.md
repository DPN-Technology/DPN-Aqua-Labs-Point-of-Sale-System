# DPN Aqua Labs Point of Sale System Documentation

Use this index as the starting point for POS engineering, store operations, security, deployment, and release documentation.

## Core documentation

- [Project Showcase](../SHOWCASE.md) — concise product presentation and repository guide.
- [Project README](../README.md) — product overview, capabilities, installation, and current status.
- [Repository Structure & Code Ownership](PROJECT_STRUCTURE.md) — top-level layout, module ownership, platform boundaries, and safe refactoring guidance.
- [Architecture](ARCHITECTURE.md) — register, hub/API, inventory, cash, maintenance, mobile, and reliability architecture.
- [Development](DEVELOPMENT.md) — local setup, test commands, Android builds, and safe change process.
- [Testing Guide](TESTING_GUIDE.md) — core, Android, website, hardware, and environment validation procedures.
- [Project Status](PROJECT_STATUS.md) — current merge-candidate status and remaining environment-dependent checks.
- [Release Readiness](RELEASE_READINESS.md) — merge and release gate checklist.
- [Cleanup Audit](CLEANUP_AUDIT.md) — retained compatibility layers, generated artifacts, and safe-removal decisions.
- [Engineering audit progress](reports/ENGINEERING_AUDIT_2026-12-30.md) — verified findings, baseline results, and remaining work for the current development branch.
- [Final implementation report](reports/ENGINEERING_AUDIT_2026-12-31.md) — final merge-candidate implementation and environment verification report.
- [Website orders API](api/WEBSITE_ORDERS.md) — order creation, retry keys, and POS fulfillment boundaries.
- [Mobile checkout API](api/MOBILE_CHECKOUT.md) — authenticated sales, retry keys, and payment verification boundaries.
- [Cash transaction guards](decisions/2026-12-30-cash-transaction-guards.md) — concurrency decision, compatibility, and deployment limits.
- [Android Store Hub connectivity](decisions/2026-12-31-android-hub-connectivity.md) — LAN cleartext, WebView security, and device validation boundaries.
- [Security Policy](../SECURITY.md) — vulnerability reporting and protected-data guidance.
- [Contributing](../CONTRIBUTING.md) — development and review workflow.
- [Support](../SUPPORT.md) — support and issue-report expectations.
- [Roadmap](../ROADMAP.md) — planned product direction.
- [Release Notes](../RELEASE_NOTES.md) — current release-line priorities and highlights.
- [Release Process](../RELEASE_PROCESS.md) — controlled release procedure.
- [Change Log](../CHANGELOG.md) — historical changes.
- [Software Supply Chain](../SUPPLY_CHAIN.md) — SBOM/provenance and release-evidence controls.
- [DPN Software Portfolio](../PORTFOLIO.md) — relationship to the broader DPN Technology software ecosystem.

## Documentation standards

Changes affecting register transactions, inventory, purchasing, cash, terminals, mobile connectivity, maintenance automation, reporting, permissions, deployment, or release behavior should update documentation in the same pull request.
