import sqlite3
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from cryptography.fernet import Fernet

from app.backups import create_backup


class TestEncryptedBackup(unittest.TestCase):
    def _make_db(self, path, marker="phase3-marker"):
        con = sqlite3.connect(path)
        try:
            con.execute("CREATE TABLE assurance (id INTEGER PRIMARY KEY, marker TEXT NOT NULL)")
            con.execute("INSERT INTO assurance(marker) VALUES (?)", (marker,))
            con.commit()
        finally:
            con.close()

    def test_backup_is_encrypted_and_contains_valid_sqlite_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = root / "store.db"
            self._make_db(db)
            key = Fernet.generate_key()
            out = root / "store.backup"

            create_backup(db, out, key)
            encrypted = out.read_bytes()
            self.assertNotIn(b"phase3-marker", encrypted)
            self.assertNotIn(b"SQLite format 3", encrypted)

            raw = Fernet(key).decrypt(encrypted)
            with zipfile.ZipFile(BytesIO(raw)) as zf:
                self.assertEqual(zf.namelist(), ["dpn_aqua_labs.db"])
                restored = root / "snapshot.db"
                restored.write_bytes(zf.read("dpn_aqua_labs.db"))

            con = sqlite3.connect(restored)
            try:
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(con.execute("SELECT marker FROM assurance").fetchone()[0], "phase3-marker")
            finally:
                con.close()

    def test_corrupt_source_is_not_backed_up(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = root / "corrupt.db"
            db.write_bytes(b"not-a-sqlite-database")
            out = root / "bad.backup"
            with self.assertRaises((sqlite3.DatabaseError, sqlite3.OperationalError, ValueError)):
                create_backup(db, out, Fernet.generate_key())
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
