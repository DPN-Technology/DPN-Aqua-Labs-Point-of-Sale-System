# DPN Aqua Labs Point of Sale System Roadmap

This roadmap describes the current engineering direction. It is intentionally outcome-based and does not promise fixed delivery dates.

| Horizon | Direction |
| --- | --- |
| **Now** | Stabilize v2.21.x cash-office, drawer, responsive-dialog, connectivity, and mobile regression paths. |
| **Next** | Deepen register hardware integrations, mobile/Desktop feature parity, terminal observability, and automated store recovery. |
| **Later** | Expand aquarium automation, telemetry analytics, e-commerce synchronization, and multi-location operational support. |

## Engineering Priorities

- Preserve working behavior while modernizing architecture.
- Add regression coverage before removing compatibility code.
- Keep secrets, live operational data, generated databases, and private keys out of Git.
- Prefer recoverable, observable workflows over silent failure.
- Document production prerequisites separately from development/demo defaults.

## Release Discipline

Each significant release should update:
1. Version metadata.
2. Main README status/version badges.
3. Changelog/release notes.
4. Regression or smoke tests for the changed subsystem.
5. Security/deployment notes when operational behavior changes.
