"""Stream a Windows build subprocess to both the console and a durable log.

This helper exists because a double-clicked batch build should never fail with
all useful child-process output lost.  It deliberately has no project imports.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def _display(args: list[str]) -> str:
    return subprocess.list2cmdline(args) if os.name == "nt" else " ".join(repr(x) for x in args)


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--log", required=True)
    ns, rest = parser.parse_known_args()
    if rest and rest[0] == "--":
        rest = rest[1:]
    if not rest:
        print("BUILD LOGGER ERROR: no command was supplied.", file=sys.stderr)
        return 9009

    log_path = Path(ns.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    header = f"\n[{stamp}] RUN: {_display(rest)}\n"
    print(header.rstrip(), flush=True)
    with log_path.open("a", encoding="utf-8", errors="replace") as log:
        log.write(header)
        log.flush()
        try:
            proc = subprocess.Popen(
                rest,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            code = proc.wait()
        except KeyboardInterrupt:
            try:
                proc.terminate()  # type: ignore[name-defined]
            except Exception:
                pass
            code = 130
            msg = "\nBUILD STEP INTERRUPTED BY USER.\n"
            print(msg, end="", flush=True)
            log.write(msg)
        except Exception as exc:
            code = 9009
            msg = f"\nBUILD LOGGER COULD NOT START COMMAND: {exc!r}\n"
            print(msg, end="", flush=True)
            log.write(msg)
        footer = f"[{datetime.now().isoformat(timespec='seconds')}] EXIT CODE: {code}\n"
        print(footer.rstrip(), flush=True)
        log.write(footer)
        log.flush()
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
