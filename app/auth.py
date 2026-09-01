"""Employee PIN hashing and legacy migration helpers.

PINs are low-entropy secrets, so they must never be treated like ordinary text
fields. New/changed PINs are stored as salted PBKDF2-HMAC-SHA256 hashes. The
legacy ``employees.pin`` column remains only for schema compatibility while old
installations migrate; successful legacy sign-in upgrades the account.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

SCHEME = "pbkdf2_sha256"
ITERATIONS = 240_000
SALT_BYTES = 16
DIGEST_BYTES = hashlib.sha256().digest_size


def validate_pin(pin: str, minimum: int = 4, maximum: int = 20) -> bool:
    value = str(pin or "")
    return value.isdigit() and minimum <= len(value) <= maximum


def hash_pin(pin: str) -> str:
    pin = str(pin or "")
    if not validate_pin(pin):
        raise ValueError("PIN must contain 4 to 20 digits.")
    salt = os.urandom(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, ITERATIONS)
    return "$".join([
        SCHEME,
        str(ITERATIONS),
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    ])


def verify_hash(encoded: str, pin: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = str(encoded or "").split("$", 3)
        if scheme != SCHEME:
            return False
        rounds = int(iterations)
        if rounds < 100_000 or rounds > 2_000_000:
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_b64.encode("ascii"))
        if len(salt) != SALT_BYTES or len(expected) != DIGEST_BYTES:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", str(pin or "").encode("utf-8"), salt, rounds)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def verify_employee_pin(employee, pin: str) -> bool:
    encoded = str(getattr(employee, "pin_hash", "") or "")
    if encoded:
        return verify_hash(encoded, pin)
    # Backward compatibility only. Compare without timing-sensitive == and
    # migrate the account after a successful legacy authentication.
    legacy = str(getattr(employee, "pin", "") or "")
    return bool(legacy) and hmac.compare_digest(legacy.encode("utf-8"), str(pin or "").encode("utf-8"))


def employee_uses_legacy_pin(employee) -> bool:
    return not bool(str(getattr(employee, "pin_hash", "") or "")) and bool(str(getattr(employee, "pin", "") or ""))


def set_employee_pin(employee, pin: str) -> None:
    employee.pin_hash = hash_pin(pin)
    # Keep the legacy column for backward-compatible schema reads, but never
    # leave the secret itself there after v2.10.9 writes the account.
    employee.pin = ""
