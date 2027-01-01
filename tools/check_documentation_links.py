"""Validate relative Markdown links in repository documentation."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
SKIPPED_DIRECTORIES = {".git", ".venv", "node_modules", "build", "dist", "RELEASE"}


def markdown_files() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("*.md")
        if not any(part in SKIPPED_DIRECTORIES for part in path.parts)
    )


def target_path(source: Path, raw_target: str) -> Path | None:
    target = raw_target.strip()
    if not target or target.startswith(("http://", "https://", "mailto:", "tel:")):
        return None
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    target = target.split("#", 1)[0].split("?", 1)[0]
    if not target:
        return None
    target = unquote(target)
    if re.match(r"^[A-Za-z]:[\\/]", target):
        return Path(target)
    return (source.parent / target).resolve()


def main() -> int:
    failures: list[str] = []
    for source in markdown_files():
        text = source.read_text(encoding="utf-8", errors="replace")
        for match in LINK.findall(text):
            target = target_path(source, match)
            if target is not None and not target.exists():
                failures.append(f"{source.relative_to(ROOT)} -> {match}")
    if failures:
        print("Broken relative Markdown links:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print(f"Documentation links OK ({len(markdown_files())} Markdown files checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
