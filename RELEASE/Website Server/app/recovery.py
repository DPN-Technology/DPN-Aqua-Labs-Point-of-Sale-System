from pathlib import Path
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime

try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    Fernet = None
    _FERNET_IMPORT_ERROR = exc
else:
    _FERNET_IMPORT_ERROR = None

_BACKUP_MEMBER = "dpn_aqua_labs.db"


def verify_sqlite(path):
    """Return True only for a readable SQLite database passing integrity_check."""
    path = Path(path)
    try:
        con = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
        try:
            row = con.execute("PRAGMA integrity_check").fetchone()
            return bool(row and str(row[0]).lower() == "ok")
        finally:
            con.close()
    except (sqlite3.DatabaseError, sqlite3.OperationalError, OSError):
        return False


def _extract_verified_candidate(raw_archive, staging_dir):
    archive = staging_dir / "backup.zip"
    archive.write_bytes(raw_archive)
    candidate = staging_dir / _BACKUP_MEMBER
    with zipfile.ZipFile(archive) as zf:
        infos = zf.infolist()
        if len(infos) != 1 or infos[0].filename != _BACKUP_MEMBER or infos[0].is_dir():
            raise ValueError("Backup archive contains unexpected files or paths")
        # The controlled backup format permits only one root-level database file.
        if Path(infos[0].filename).name != infos[0].filename:
            raise ValueError("Backup archive contains an unsafe database path")
        with zf.open(infos[0], "r") as src, candidate.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    if not verify_sqlite(candidate):
        raise ValueError("Backup failed SQLite integrity verification")
    return candidate


def _atomic_replace_verified(candidate, live_db):
    live_db.parent.mkdir(parents=True, exist_ok=True)
    tmp = live_db.with_name(f".{live_db.name}.{os.getpid()}.restore.tmp")
    try:
        shutil.copy2(candidate, tmp)
        if not verify_sqlite(tmp):
            raise ValueError("Staged restored database failed SQLite integrity verification")
        # Windows requires a writable descriptor for fsync; opening r+b preserves
        # the staged bytes while allowing a portable durability flush before replace.
        with tmp.open("r+b") as fh:
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, live_db)
    finally:
        tmp.unlink(missing_ok=True)


def restore_backup(backup_path, key, live_db, staging_dir=None):
    """Decrypt, validate, and atomically restore an Aqua Labs SQLite backup."""
    backup_path = Path(backup_path)
    live_db = Path(live_db)
    if Fernet is None:
        raise RuntimeError("Encrypted restore requires the cryptography package.") from _FERNET_IMPORT_ERROR

    owned_stage = staging_dir is None
    if owned_stage:
        staging_dir = Path(tempfile.mkdtemp(prefix="dpn_restore_"))
    staging_dir = Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    try:
        raw = Fernet(key).decrypt(backup_path.read_bytes())
        candidate = _extract_verified_candidate(raw, staging_dir)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safety = live_db.with_suffix(f".pre_restore_{stamp}.db")
        if live_db.exists():
            shutil.copy2(live_db, safety)
        else:
            safety = None

        try:
            _atomic_replace_verified(candidate, live_db)
            if not verify_sqlite(live_db):
                raise ValueError("Restored live database failed post-replacement verification")
        except Exception:
            if safety and safety.exists():
                _atomic_replace_verified(safety, live_db)
            raise
        return safety
    finally:
        if owned_stage:
            shutil.rmtree(staging_dir, ignore_errors=True)


def recovery_drill(live_db):
    return verify_sqlite(live_db)
