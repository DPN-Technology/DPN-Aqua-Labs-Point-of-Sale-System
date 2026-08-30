from __future__ import annotations
import sys
from pathlib import Path

BUILTIN_VERSION = "2.21.7"

def app_version() -> str:
    candidates=[]
    if getattr(sys,"frozen",False):
        candidates += [Path(sys.executable).resolve().parent/"VERSION"]
    candidates += [Path(__file__).resolve().parents[1]/"VERSION", Path.cwd()/"VERSION"]
    for candidate in candidates:
        try:
            value=candidate.read_text(encoding="utf-8").strip()
            if value:return value
        except (OSError, UnicodeError):
            continue
    return BUILTIN_VERSION

def window_title(employee_name: str = "") -> str:
    base=f"DPN Aqua Labs v{app_version()}"
    return f"{base} — {employee_name}" if employee_name else base
