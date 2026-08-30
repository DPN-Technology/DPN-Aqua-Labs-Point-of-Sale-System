import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from cryptography.fernet import Fernet

from app.backups import create_backup


class TestEncryptedBackup(unittest.TestCase):
    def test_backup_is_encrypted_and_contains_database(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);db=root/"store.db";db.write_bytes(b"SQLite QA payload")
            key=Fernet.generate_key();out=root/"store.backup"
            create_backup(db,out,key)
            encrypted=out.read_bytes()
            self.assertNotIn(b"SQLite QA payload",encrypted)
            raw=Fernet(key).decrypt(encrypted)
            with zipfile.ZipFile(BytesIO(raw)) as zf:
                self.assertEqual(zf.read("dpn_aqua_labs.db"),b"SQLite QA payload")


if __name__ == "__main__":
    unittest.main()
