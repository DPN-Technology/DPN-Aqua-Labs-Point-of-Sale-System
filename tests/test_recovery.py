import sqlite3
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.backups import create_backup
from app.recovery import restore_backup, verify_sqlite


class TestRecovery(unittest.TestCase):
    def _make_db(self, path, marker):
        con = sqlite3.connect(path)
        try:
            con.execute("CREATE TABLE assurance (marker TEXT NOT NULL)")
            con.execute("INSERT INTO assurance(marker) VALUES (?)", (marker,))
            con.commit()
        finally:
            con.close()

    def _marker(self, path):
        con = sqlite3.connect(path)
        try:
            return con.execute("SELECT marker FROM assurance").fetchone()[0]
        finally:
            con.close()

    def test_verified_backup_restores_database_atomically(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.db"
            live = root / "live.db"
            backup = root / "backup.enc"
            key = Fernet.generate_key()
            self._make_db(source, "good")
            self._make_db(live, "old")
            create_backup(source, backup, key)

            safety = restore_backup(backup, key, live)
            self.assertTrue(verify_sqlite(live))
            self.assertEqual(self._marker(live), "good")
            self.assertIsNotNone(safety)
            self.assertEqual(self._marker(safety), "old")

    def test_wrong_key_does_not_modify_live_database(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.db"
            live = root / "live.db"
            backup = root / "backup.enc"
            key = Fernet.generate_key()
            self._make_db(source, "good")
            self._make_db(live, "keep")
            create_backup(source, backup, key)
            before = live.read_bytes()

            with self.assertRaises(InvalidToken):
                restore_backup(backup, Fernet.generate_key(), live)
            self.assertEqual(live.read_bytes(), before)
            self.assertEqual(self._marker(live), "keep")

    def test_archive_path_traversal_and_extra_members_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            live = root / "live.db"
            self._make_db(live, "keep")
            key = Fernet.generate_key()
            raw = BytesIO()
            with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("../escape.db", b"bad")
                zf.writestr("dpn_aqua_labs.db", live.read_bytes())
            backup = root / "malicious.enc"
            backup.write_bytes(Fernet(key).encrypt(raw.getvalue()))
            before = live.read_bytes()

            with self.assertRaises(ValueError):
                restore_backup(backup, key, live, root / "stage")
            self.assertEqual(live.read_bytes(), before)
            self.assertFalse((root / "escape.db").exists())

    def test_corrupt_candidate_is_rejected_without_live_replacement(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            live = root / "live.db"
            self._make_db(live, "keep")
            key = Fernet.generate_key()
            raw = BytesIO()
            with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("dpn_aqua_labs.db", b"not-sqlite")
            backup = root / "corrupt.enc"
            backup.write_bytes(Fernet(key).encrypt(raw.getvalue()))
            before = live.read_bytes()

            with self.assertRaises(ValueError):
                restore_backup(backup, key, live)
            self.assertEqual(live.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
