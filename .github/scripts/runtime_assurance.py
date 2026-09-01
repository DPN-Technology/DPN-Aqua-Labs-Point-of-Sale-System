from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _subprocess_probe(repo: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    code = (
        "from app.db import init_db, Session, Customer; "
        "init_db(); "
        "s=Session(); "
        "assert s.query(Customer).filter_by(name='Phase 3 Recovery Marker').count()==1; "
        "s.close(); "
        "print('Aqua runtime probe OK')"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=repo,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=45,
        check=False,
    )


def _integrity(path: Path) -> str:
    con = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
    try:
        return str(con.execute("PRAGMA integrity_check").fetchone()[0])
    finally:
        con.close()


def main() -> int:
    repo = Path.cwd().resolve()
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))

    with tempfile.TemporaryDirectory(prefix="dpn-aqua-phase3-") as td:
        localappdata = Path(td) / "localappdata"
        localappdata.mkdir(parents=True)
        env = os.environ.copy()
        env.update(
            {
                "LOCALAPPDATA": str(localappdata),
                "DPN_FORCE_LOCAL_DATABASE": "1",
                "QT_QPA_PLATFORM": "offscreen",
                "DPN_WEB_ADMIN_PASSWORD": "Phase3!" + secrets.token_urlsafe(24),
            }
        )
        os.environ.update({k: env[k] for k in ("LOCALAPPDATA", "DPN_FORCE_LOCAL_DATABASE", "QT_QPA_PLATFORM", "DPN_WEB_ADMIN_PASSWORD")})

        from app.backups import create_backup
        from app.recovery import restore_backup, verify_sqlite
        from app.db import Customer, DB, Session, engine, init_db
        from sqlalchemy.orm import close_all_sessions

        db_path = Path(DB)
        _assert(str(db_path).startswith(str(localappdata)), "Aqua runtime escaped isolated LOCALAPPDATA")

        init_db()
        with Session() as session:
            session.add(Customer(name="Phase 3 Recovery Marker", phone="", email="", notes="runtime-recovery-assurance"))
            session.commit()

        _assert(db_path.exists(), "Aqua local database was not created")
        _assert(_integrity(db_path).lower() == "ok", "Fresh Aqua database failed SQLite integrity check")

        key = Fernet.generate_key()
        wrong_key = Fernet.generate_key()
        backup = Path(td) / "aqua-recovery.backup"
        create_backup(db_path, backup, key)
        encrypted = backup.read_bytes()
        _assert(b"SQLite format 3" not in encrypted, "Encrypted Aqua backup exposes SQLite header")
        _assert(b"Phase 3 Recovery Marker" not in encrypted, "Encrypted Aqua backup exposes business data")

        close_all_sessions()
        engine.dispose()
        valid_sha = _sha256(db_path)

        restart = _subprocess_probe(repo, env)
        _assert(restart.returncode == 0, f"Aqua same-state restart failed:\n{restart.stdout}")
        _assert(_sha256(db_path) == valid_sha, "Read-only restart unexpectedly changed Aqua database")

        corrupt = b"phase3-corrupt-aqua-db-" + secrets.token_bytes(96)
        db_path.write_bytes(corrupt)
        corrupt_sha = _sha256(db_path)
        failed = _subprocess_probe(repo, env)
        _assert(failed.returncode != 0, "Aqua incorrectly initialized over a corrupt local database")
        _assert(_sha256(db_path) == corrupt_sha, "Failed Aqua startup modified/replaced corrupt database state")

        try:
            restore_backup(backup, wrong_key, db_path)
        except InvalidToken:
            pass
        else:
            raise AssertionError("Aqua restore accepted an incorrect backup encryption key")
        _assert(_sha256(db_path) == corrupt_sha, "Wrong-key restore modified live Aqua database")

        safety = restore_backup(backup, key, db_path)
        _assert(safety is not None and safety.exists(), "Aqua restore did not preserve pre-restore state")
        _assert(safety.read_bytes() == corrupt, "Aqua pre-restore safety copy does not preserve corrupt state")
        _assert(verify_sqlite(db_path), "Restored Aqua database failed integrity verification")
        _assert(_integrity(db_path).lower() == "ok", "Restored Aqua database failed direct SQLite integrity check")

        recovered = _subprocess_probe(repo, env)
        _assert(recovered.returncode == 0, f"Aqua recovered-state restart failed:\n{recovered.stdout}")

        con = sqlite3.connect(db_path)
        try:
            marker = con.execute("SELECT COUNT(*) FROM customers WHERE name=?", ("Phase 3 Recovery Marker",)).fetchone()[0]
        finally:
            con.close()
        _assert(marker == 1, "Aqua recovery lost durable POS marker state")

        print("DPN Aqua Labs Phase 3 runtime and recovery assurance passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
