# Cash Transaction Guards

**Date:** 2026-12-30  
**Status:** Implemented for the updated paths; broader concurrency validation remains open.

## Context

Safe Cash balances and drawer expectations are derived from ledger rows. Concurrent terminals could read the same available amount and both commit withdrawals or drops. Separate terminals could also open two drawers for the same terminal identity, deposit the same drop twice, or overwrite a deposited drop with a stale void.

## Decision

Use additive database guard tables for Safe Cash and per-terminal drawer opening. Updated operations acquire a guard with a database write before checking the relevant balance or open-drawer state. Operations involving both Safe Cash and a drawer acquire the Safe Cash guard first, then the open-drawer row. Deposit and void transitions use conditional updates within their existing transactions. Guard rows contain no monetary balance and do not replace the ledger as the source of truth.

The alternative of an in-process lock would not coordinate separate terminals. Replacing the ledger with a new balance table would require a riskier data migration and ongoing synchronization. Adding unique constraints directly to historical business tables could fail on existing installations containing duplicates.

## Consequences and compatibility

- Normal database initialization creates `safe_cash_guard` and `cash_terminal_guards` without rewriting historical ledger or drawer rows. Back up the store and validate the upgrade for the target installation.
- Updated Safe Cash adjustments, transfers, counts, and voids share the guard. Updated drawer drops, safe transfers, and desktop/mobile drawer-close paths lock the open drawer before calculating its balance. Updated desktop and mobile drawer-open paths use the terminal guard.
- Older clients and other paths that do not acquire these guards can bypass them. Deploy compatible updates to all terminals and do not treat this decision as proof that all business operations are serialized with end-of-day posting.
- Invalid or non-finite historical Safe Cash or deposit amounts cause affected operations to stop; they are not automatically repaired or deleted. Escalate after securing a verified backup.
- Isolated tests cover SQLite, concurrent loopback Store Hub requests, rollback, and representative existing schemas. PostgreSQL concurrency, real hardware, and production migrations remain unverified.