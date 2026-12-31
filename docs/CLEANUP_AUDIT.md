# Cleanup Audit

**Branch:** `feature/register-hardware-diagnostics-v1`
**Status:** Complete for this PR; no production module or historical document was removed without evidence of replacement and active-reference absence.

## Audit method

Items are kept unless they are confirmed unused and safe to remove. The audit checks imports, entry points, packaging references, tests, workflows, compatibility requirements, and documentation links.

## Retained compatibility layers

- `app/modern_ui_v*.py` remains layered by `app/main.py` and the compatibility overlays. Versioned names do not prove a module is obsolete; each module must be mapped through imports and runtime overrides before deletion.
- Root `QA_*.py` scripts remain because they preserve release/version-specific assertions and are not all covered by `tools/run_tests.py`.
- Release notes, historical setup guides, and versioned feature documents remain as historical evidence even when a future release supersedes their instructions.
- `app/retail_hardware.py`, `app/register_peripherals.py`, and `app/register_hardware_diagnostics.py` remain separate: payment/scanner boundaries, physical peripheral operations, and read-only diagnostics have distinct responsibilities.

## Generated and temporary artifacts

- Android `app/build/`, `.gradle/`, and Gradle caches are generated and ignored.
- Python `__pycache__/`, virtual environments, build output, and temporary test databases are ignored or created outside source control.
- APK output is not committed to source; produce artifacts through the Android workflow or local Gradle build.

## No safe deletion performed yet

No production module or historical document has been removed solely by filename or age. Cleanup is limited to untracked/generated artifacts and verified duplicate implementation risk.

## Cleanup conclusion

- No active `modern_ui_v*` overlay was removed. Their runtime order and compatibility behavior require a separate, evidence-backed overlay consolidation.
- No active QA script was removed. Historical scripts retain release-specific assertions not represented by the core suite.
- No release note or historical setup document was moved or deleted.
- Android build products, Python caches, virtual environments, and temporary test databases remain excluded from source control.
- Obsolete scripts or dependencies require a separate package/import reference audit before removal.
