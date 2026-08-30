# DPN Aqua Labs v2.11.1 - Recurring Aquarium Maintenance

Each active tank automatically receives an idempotent preventive-maintenance schedule. The Hub scheduler runs even when no POS user interface is open.

## Automatic schedules
Daily: livestock/tank health inspection, viewing-glass/algae cleaning, life-support verification.

Weekly: water-quality test/log, tank cleaning/siphoning, plumbing/pump inspection, water-change/husbandry service.

Monthly: filter media service, pump/intake/overflow deep clean, sensor calibration, lighting/life-support inspection.

## Lifecycle
- Adding a tank immediately creates its recurring schedules and current work orders.
- Recurring occurrences are protected by unique occurrence keys so duplicate Hub/scheduler passes do not create duplicate work.
- Retiring/removing a tank disables its schedules and cancels unfinished work as `CANCELLED - TANK REMOVED`.
- Completed and cancelled work orders are preserved as permanent service history.
- History is exportable as a DPN Technology-branded PDF.
