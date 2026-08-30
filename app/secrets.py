"""Small OS-protected secret store used by DPN Aqua Labs.

Windows uses DPAPI so secrets are bound to the current Windows user profile.
Non-Windows development environments use base64 only as a compatibility
fallback; production deployments should use Windows/DPAPI or an OS key store.
"""
from __future__ import annotations

import base64
import json
import platform
from pathlib import Path

APP_DIR = Path.home() / ".dpn_aqua_labs"
MQTT_SECRET_FILE = APP_DIR / "mqtt.secret"
DATABASE_SECRET_FILE = APP_DIR / "database.secret"
HUB_ADMIN_SECRET_FILE = APP_DIR / "hub_admin.secret"
PAYMENT_SECRET_FILE = APP_DIR / "payment.secret"


def _dpapi_protect(raw: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt = ctypes.windll.crypt32.CryptProtectData
    kernel = ctypes.windll.kernel32
    inp = ctypes.create_string_buffer(raw)
    blob = BLOB(len(raw), ctypes.cast(inp, ctypes.POINTER(ctypes.c_byte)))
    out = BLOB()
    if not crypt(ctypes.byref(blob), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel.LocalFree(out.pbData)


def _dpapi_unprotect(raw: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt = ctypes.windll.crypt32.CryptUnprotectData
    kernel = ctypes.windll.kernel32
    inp = ctypes.create_string_buffer(raw)
    blob = BLOB(len(raw), ctypes.cast(inp, ctypes.POINTER(ctypes.c_byte)))
    out = BLOB()
    if not crypt(ctypes.byref(blob), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel.LocalFree(out.pbData)


def _save_secret(path: Path, payload: dict) -> Path:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if platform.system() == "Windows":
        path.write_bytes(_dpapi_protect(raw))
    else:
        path.write_text(base64.b64encode(raw).decode("ascii"), encoding="ascii")
    return path


def _load_secret(path: Path, default: dict) -> dict:
    if not path.exists():
        return dict(default)
    raw = path.read_bytes()
    if platform.system() == "Windows":
        raw = _dpapi_unprotect(raw)
    else:
        raw = base64.b64decode(raw)
    data = json.loads(raw.decode("utf-8"))
    return data if isinstance(data, dict) else dict(default)


def save_mqtt_secret(username: str, password: str):
    return _save_secret(MQTT_SECRET_FILE, {"username": username, "password": password})


def load_mqtt_secret():
    return _load_secret(MQTT_SECRET_FILE, {"username": "", "password": ""})


def save_database_secret(username: str, password: str):
    return _save_secret(DATABASE_SECRET_FILE, {"username": username, "password": password})


def load_database_secret():
    return _load_secret(DATABASE_SECRET_FILE, {"username": "", "password": ""})


def save_hub_admin_secret(username: str, password: str):
    """Store the local Store Hub administrator credential.

    This credential is never included in workstation pairing profiles.
    """
    return _save_secret(HUB_ADMIN_SECRET_FILE, {"username": username, "password": password})


def load_hub_admin_secret():
    return _load_secret(HUB_ADMIN_SECRET_FILE, {"username": "", "password": ""})


def save_payment_secret(api_token: str):
    """Store the local payment-bridge token without placing it in config.json."""
    return _save_secret(PAYMENT_SECRET_FILE, {"api_token": api_token})


def load_payment_secret():
    return _load_secret(PAYMENT_SECRET_FILE, {"api_token": ""})
