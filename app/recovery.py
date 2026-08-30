from pathlib import Path
import shutil, zipfile, tempfile, sqlite3
from datetime import datetime
try:
    from cryptography.fernet import Fernet
except ImportError as exc:
    Fernet = None
    _FERNET_IMPORT_ERROR = exc
else:
    _FERNET_IMPORT_ERROR = None

def verify_sqlite(path):
    con=sqlite3.connect(path)
    try:
        row=con.execute("PRAGMA integrity_check").fetchone()
        return bool(row and row[0]=="ok")
    finally: con.close()

def restore_backup(backup_path, key, live_db, staging_dir=None):
    backup_path=Path(backup_path);live_db=Path(live_db)
    if staging_dir is None: staging_dir=Path(tempfile.mkdtemp(prefix="dpn_restore_"))
    staging_dir=Path(staging_dir);staging_dir.mkdir(parents=True,exist_ok=True)
    if Fernet is None:
        raise RuntimeError("Encrypted restore requires the cryptography package.") from _FERNET_IMPORT_ERROR
    raw=Fernet(key).decrypt(backup_path.read_bytes())
    archive=staging_dir/"backup.zip";archive.write_bytes(raw)
    with zipfile.ZipFile(archive) as z:
        z.extractall(staging_dir/"db")
    candidate=staging_dir/"db"/"dpn_aqua_labs.db"
    if not candidate.exists() or not verify_sqlite(candidate):
        raise ValueError("Backup failed SQLite integrity verification")
    safety=live_db.with_suffix(f".pre_restore_{datetime.now():%Y%m%d_%H%M%S}.db")
    if live_db.exists(): shutil.copy2(live_db,safety)
    shutil.copy2(candidate,live_db)
    return safety

def recovery_drill(live_db):
    return verify_sqlite(live_db)
