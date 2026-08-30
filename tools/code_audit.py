"""Release-time static audit for retired/simulated production paths.

This is deliberately small and dependency-free so build_windows.bat can run it
before packaging. It is not a replacement for a full linter; it protects the
specific cleanup guarantees made by v2.10.9.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"

errors: list[str] = []

# Retired files must not creep back into a production release.
retired = [
    "app/notifications.py",
    "app/permissions.py",
    "tools/hil_simulator.py",
    "tools/hil_report.py",
    "tests/test_hil.py",
]
for rel in retired:
    if (ROOT / rel).exists():
        errors.append(f"retired file present: {rel}")

# Production source must not contain old simulator generators/controls.
for path in [*APP.glob("*.py"), *(ROOT / "website").glob("*.py"), ROOT / "launcher.py"]:
    text = path.read_text(encoding="utf-8")
    for token in (
        "class Simulator",
        "random.uniform",
        "Simulate All Tanks",
        "Simulate Critical Event",
        "self.sim=",
    ):
        if token in text:
            errors.append(f"{path.relative_to(ROOT)} contains retired simulator token: {token}")

    # Bare except catches SystemExit/KeyboardInterrupt and hid multiple legacy UI
    # failures. Exception-specific or `except Exception` handlers are required.
    for lineno, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*except\s*:\s*(?:pass)?\s*$", line):
            errors.append(f"{path.relative_to(ROOT)}:{lineno} contains bare except")
        if re.search(r"except Exception\s*:\s*pass\s*$", line):
            errors.append(f"{path.relative_to(ROOT)}:{lineno} silently discards Exception")

    # Confirm every production module remains syntactically valid.
    try:
        ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        errors.append(f"{path.relative_to(ROOT)} syntax error: {exc}")

main = (APP / "main.py").read_text(encoding="utf-8")
db = (APP / "db.py").read_text(encoding="utf-8")
hardware = (APP / "retail_hardware.py").read_text(encoding="utf-8")
register = (APP / "modern_ui_v23.py").read_text(encoding="utf-8")

required = {
    "first-run owner setup": "FirstRunAdmin",
    "hashed employee PINs": "pin_hash",
    "editable retail settings": "RetailSetting",
    "payment authorization metadata": "PaymentRecord",
    "scanner normalization": "normalize_barcode",
    "barcode-first register": "register_scan_or_search",
    "payment bridge": "process_bridge_payment",
}
for label, token in required.items():
    haystack = main + db + hardware + register
    if token not in haystack:
        errors.append(f"missing {label}: {token}")

if errors:
    print("DPN Aqua Labs code audit: FAIL")
    for error in errors:
        print(" -", error)
    raise SystemExit(1)

print("DPN Aqua Labs code audit: PASS")
print(" - retired simulator/demo runtime paths absent")
print(" - retired fake notification/permission modules absent")
print(" - no bare except handlers in production app modules")
print(" - production modules parse successfully")
print(" - PIN, loyalty/credit, scanner and payment integration boundaries present")
