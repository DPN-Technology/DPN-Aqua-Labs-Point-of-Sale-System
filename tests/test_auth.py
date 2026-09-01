import base64
import unittest
from types import SimpleNamespace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.auth import hash_pin, verify_hash, verify_employee_pin, employee_uses_legacy_pin, set_employee_pin, validate_pin


class TestEmployeePinSecurity(unittest.TestCase):
    def test_hash_round_trip(self):
        encoded=hash_pin("4826")
        self.assertTrue(encoded.startswith("pbkdf2_sha256$"))
        self.assertNotIn("4826",encoded)
        self.assertTrue(verify_hash(encoded,"4826"))
        self.assertFalse(verify_hash(encoded,"4827"))

    def test_malformed_hash_metadata_fails_closed(self):
        encoded=hash_pin("4826")
        scheme,rounds,salt,digest=encoded.split("$",3)
        short_salt=base64.urlsafe_b64encode(b"short").decode("ascii")
        short_digest=base64.urlsafe_b64encode(b"short").decode("ascii")
        self.assertFalse(verify_hash("$".join([scheme,rounds,short_salt,digest]),"4826"))
        self.assertFalse(verify_hash("$".join([scheme,rounds,salt,short_digest]),"4826"))
        self.assertFalse(verify_hash("$".join([scheme,"999999999",salt,digest]),"4826"))

    def test_legacy_verification_and_upgrade(self):
        emp=SimpleNamespace(pin="1234",pin_hash="")
        self.assertTrue(employee_uses_legacy_pin(emp))
        self.assertTrue(verify_employee_pin(emp,"1234"))
        set_employee_pin(emp,"1234")
        self.assertEqual(emp.pin,"")
        self.assertFalse(employee_uses_legacy_pin(emp))
        self.assertTrue(verify_employee_pin(emp,"1234"))

    def test_pin_policy(self):
        self.assertTrue(validate_pin("1234"))
        self.assertTrue(validate_pin("12345678901234567890"))
        self.assertFalse(validate_pin("123"))
        self.assertFalse(validate_pin("12A4"))


if __name__=="__main__":
    unittest.main()
