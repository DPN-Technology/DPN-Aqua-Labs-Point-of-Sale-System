import unittest
from pathlib import Path

class TestReleaseArtifacts(unittest.TestCase):
    def test_required_modules(self):
        root=Path(__file__).resolve().parents[1]
        for name in ["app/main.py","app/db.py","app/hardware.py","app/recovery.py","app/backups.py","app/secrets.py"]:
            self.assertTrue((root/name).exists(), name)

    def test_security_docs(self):
        root=Path(__file__).resolve().parents[1]
        self.assertTrue((root/"docs/SECURITY.md").exists())
        self.assertTrue((root/"docs/RECOVERY.md").exists())

if __name__=="__main__": unittest.main()
