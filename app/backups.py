from pathlib import Path
import os
import sqlite3
import tempfile
import zipfile

try:
    from cryptography.fernet import Fernet
except ImportError as exc:  # required production dependency
    Fernet = None
    _FERNET_IMPORT_ERROR = exc
else:
    _FERNET_IMPORT_ERROR = None


def _verify_sqlite(path):
    """Require a readable SQLite database whose full integrity check passes."""
    con = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    try:
        row = con.execute("PRAGMA integrity_check").fetchone()
        if not row or str(row[0]).lower() != "ok":
            raise ValueError("SQLite backup snapshot failed integrity verification")
    finally:
        con.close()


def _snapshot_sqlite(source, target):
    """Create a transactionally consistent online SQLite snapshot."""
    source = Path(source)
    target = Path(target)
    if not source.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {source}")
    src = sqlite3.connect(f"file:{source.resolve()}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    _verify_sqlite(target)


def _durable_write(path, payload):
    """Write bytes and flush them durably while the writable handle is open."""
    path = Path(path)
    with path.open("wb") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())


def create_backup(db_path, destination, key):
    """Create an encrypted, integrity-verified SQLite backup.

    The live database is copied through SQLite's online backup API instead of a
    filesystem copy so a POS write occurring during backup cannot produce a
    torn or internally inconsistent snapshot. The encrypted artifact is written
    atomically and plaintext staging files are always removed.
    """
    if Fernet is None:
        raise RuntimeError("Encrypted backups require the cryptography package.") from _FERNET_IMPORT_ERROR

    db_path = Path(db_path)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="dpn_aqua_backup_", dir=destination.parent) as td:
        stage = Path(td)
        snapshot = stage / "dpn_aqua_labs.db"
        archive = stage / "backup.zip"
        encrypted_tmp = stage / "backup.enc"

        _snapshot_sqlite(db_path, snapshot)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, arcname="dpn_aqua_labs.db")

        encrypted_payload = Fernet(key).encrypt(archive.read_bytes())
        _durable_write(encrypted_tmp, encrypted_payload)

        final_tmp = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
        try:
            _durable_write(final_tmp, encrypted_tmp.read_bytes())
            os.replace(final_tmp, destination)
        finally:
            final_tmp.unlink(missing_ok=True)

    return destination
