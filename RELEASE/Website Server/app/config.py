from __future__ import annotations
import logging

from pathlib import Path
import json
import os
import socket
import uuid
from datetime import datetime


_LOG = logging.getLogger(__name__)
CONFIG_PATH = Path.home() / ".dpn_aqua_labs" / "config.json"


def _default_node_name():
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "DPN-POS"


DEFAULT = {
    "facility_name": "DPN Aqua Labs",
    "mqtt": {
        "host": "127.0.0.1",
        "port": 1883,
        "tls": False,
        "username": "",
        "password": "",
    },
    "network": {
        "mode": "local",
        "host": "127.0.0.1",
        "port": 5432,
        "database": "dpn_aqua_labs",
        "username": "dpn_aqua",
        "password": "",
        "sslmode": "prefer",
        "sync_interval_ms": 2000,
        "node_id": "",
        "node_name": _default_node_name(),
        "node_role": "Register",
    },
    # Hardware settings are workstation-local. Loyalty/tax rules live in the
    # shared database so every register uses the same business rules.
    "retail_hardware": {
        "scanner": {
            "mode": "keyboard_wedge",
            "auto_focus": True,
        },
        "payment": {
            "mode": "disabled",  # disabled | standalone | bridge
            "bridge_url": "http://127.0.0.1:47830/payment",
            "timeout_seconds": 30,
            "terminal_name": "",
            "currency": "USD",
            "api_token": "",
        },
    },
    "setup_complete": False,
}


def _deep_merge(base, extra):
    out = {}
    for key, value in base.items():
        if isinstance(value, dict):
            incoming = extra.get(key, {}) if isinstance(extra.get(key, {}), dict) else {}
            out[key] = _deep_merge(value, incoming)
        else:
            out[key] = extra.get(key, value)
    for key, value in extra.items():
        if key not in out:
            out[key] = value
    return out


def load():
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        data = _deep_merge(DEFAULT, {})
    else:
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            data = _deep_merge(DEFAULT, raw if isinstance(raw, dict) else {})
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            # Keep the unreadable file for support/forensics rather than silently
            # destroying the only copy of the terminal configuration.
            try:
                corrupt = CONFIG_PATH.with_name(f"config.corrupt.{datetime.now():%Y%m%d_%H%M%S}.json")
                CONFIG_PATH.replace(corrupt)
            except OSError:
                pass
            data = _deep_merge(DEFAULT, {})

    net = data.setdefault("network", {})
    # Legacy PostgreSQL Hub mode uses loopback on the Hub itself. Paired clients
    # retain the LAN address distributed during pairing.
    if (
        data.get("hub", {}).get("is_hub") or net.get("node_role") == "Store Hub"
    ) and net.get("mode") == "network":
        net["host"] = "127.0.0.1"
        data.setdefault("hub", {})["is_hub"] = True

    if not net.get("node_id"):
        net["node_id"] = str(uuid.uuid4())
        try:
            CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return data


def save(data):
    """Persist configuration while moving credentials into the secret store."""
    from .secrets import save_database_secret, save_mqtt_secret, save_payment_secret

    mqtt = data.setdefault("mqtt", {})
    mqtt_password = str(mqtt.get("password") or "")
    if mqtt_password not in {"__DPAPI__", "__SECURE_STORE__"}:
        save_mqtt_secret(str(mqtt.get("username") or ""), mqtt_password)
    mqtt["password"] = "__DPAPI__" if os.name == "nt" else "__SECURE_STORE__"

    net = data.setdefault("network", {})
    net_password = str(net.get("password") or "")
    if net_password and net_password not in {"__DPAPI__", "__SECURE_STORE__"}:
        save_database_secret(str(net.get("username") or ""), net_password)
    if net.get("mode") == "network":
        net["password"] = "__DPAPI__" if os.name == "nt" else "__SECURE_STORE__"

    payment = data.setdefault("retail_hardware", {}).setdefault("payment", {})
    token = str(payment.get("api_token") or "")
    if token and token not in {"__DPAPI__", "__SECURE_STORE__"}:
        save_payment_secret(token)
    if token:
        payment["api_token"] = "__DPAPI__" if os.name == "nt" else "__SECURE_STORE__"

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
