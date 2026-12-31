import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class FreshStartupTests(unittest.TestCase):
    def test_fresh_database_is_initialized_before_ui_overlays(self):
        script = """
import os
from unittest.mock import patch
from PySide6.QtWidgets import QDialog
import launcher

with patch.object(launcher, '_ensure_builtin_hub'), \\
     patch.object(launcher, '_ensure_mobile_api'), \\
     patch.object(launcher, '_normalize_hub_network_config'), \\
     patch.object(launcher, '_migrate_embedded_pairing_secret'), \\
     patch('app.maintenance_scheduler.start_maintenance_scheduler'), \\
     patch.object(QDialog, 'exec', return_value=QDialog.Rejected), \\
     patch('PySide6.QtWidgets.QMessageBox.critical'):
    assert launcher.main() == 0

from app.db import Employee, Product, RolePermission, Session
with Session() as session:
    assert session.query(RolePermission).count() > 0
    assert session.query(Employee).count() == 0
    if os.environ.get('DPN_TEST_EXISTING'):
        assert session.query(Product).filter_by(sku='EXISTING', quantity=7).count() == 1
        assert not session.query(RolePermission).filter_by(role='Admin', permission='pos').one().enabled
    else:
        assert session.query(Product).count() == 0
"""
        with tempfile.TemporaryDirectory() as temporary:
            env = {key: value for key, value in os.environ.items() if not key.startswith("DPN_")}
            env.update({
                "LOCALAPPDATA": temporary,
                "APPDATA": temporary,
                "USERPROFILE": temporary,
                "HOME": temporary,
                "DPN_FORCE_LOCAL_DATABASE": "1",
                "QT_QPA_PLATFORM": "offscreen",
                "PYTHONDONTWRITEBYTECODE": "1",
            })
            result = subprocess.run(
                [sys.executable, "-c", script], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=90,
            )
            log = Path(temporary) / "DPN Aqua Labs" / "startup.log"
            details = log.read_text(encoding="utf-8") if log.exists() else ""
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr + details)

            preserve = """
from app.db import Product, RolePermission, Session
with Session() as session:
    permission = session.query(RolePermission).filter_by(role='Admin', permission='pos').one()
    permission.enabled = False
    session.add(Product(sku='EXISTING', barcode='EXISTING', name='Existing product', category='Test', quantity=7))
    session.commit()
"""
            setup = subprocess.run(
                [sys.executable, "-c", preserve], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(setup.returncode, 0, setup.stdout + setup.stderr)
            env["DPN_TEST_EXISTING"] = "1"
            result = subprocess.run(
                [sys.executable, "-c", script], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=90,
            )
            details = log.read_text(encoding="utf-8") if log.exists() else ""
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr + details)


if __name__ == "__main__":
    unittest.main()