from pathlib import Path
import shutil
import zipfile

try:
    from cryptography.fernet import Fernet
except ImportError as exc:  # required production dependency
    Fernet = None
    _FERNET_IMPORT_ERROR = exc
else:
    _FERNET_IMPORT_ERROR = None


def create_backup(db_path, destination, key):
    """Create an encrypted SQLite backup. Never falls back to plaintext."""
    if Fernet is None:
        raise RuntimeError("Encrypted backups require the cryptography package.") from _FERNET_IMPORT_ERROR
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(".tmp.db")
    archive = destination.with_suffix(".zip")
    try:
        shutil.copy2(db_path, tmp)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp, arcname="dpn_aqua_labs.db")
        destination.write_bytes(Fernet(key).encrypt(archive.read_bytes()))
    finally:
        tmp.unlink(missing_ok=True)
        archive.unlink(missing_ok=True)
    return destination
