from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SENSITIVE = re.compile(
    r"(^|/)\.env$|(^|/)(vault|master)[^/]*\.key$|(^|/)FIRST_RUN_LOGIN\.txt$|"
    r"(^|/)data/.*\.(sqlite|sqlite3|db|enc)$|(^|/)backups/",
    re.IGNORECASE,
)


def git_tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return [line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip()]


def reject_sensitive_tracked_state() -> None:
    offenders = [path for path in git_tracked_files() if SENSITIVE.search(path)]
    if offenders:
        print("Sensitive/runtime files must not be tracked:", file=sys.stderr)
        for path in offenders:
            print(path, file=sys.stderr)
        raise SystemExit(1)


def smoke_website() -> None:
    import uvicorn
    from website.app import app

    assert app.title == "DPN Aqua Labs Web Store"
    assert any(getattr(route, "path", None) == "/health" for route in app.routes)
    print("FastAPI/Uvicorn website stack OK", uvicorn.__version__)


def smoke_pdf() -> None:
    from reportlab.pdfgen import canvas

    output = Path(os.environ.get("RUNNER_TEMP", ROOT)) / "dpn-aqua-reportlab-smoke.pdf"
    c = canvas.Canvas(str(output))
    c.drawString(72, 720, "DPN Aqua Labs Phase 4 CI")
    c.save()
    assert output.exists() and output.stat().st_size > 100
    print("ReportLab PDF generation OK", output)


def main() -> None:
    reject_sensitive_tracked_state()
    smoke_website()
    smoke_pdf()
    print("Aqua Labs portable Phase 4 guard passed")


if __name__ == "__main__":
    main()
