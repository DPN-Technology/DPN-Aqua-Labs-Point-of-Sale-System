"""v2.11.3 regression: Hub self-registration and durable client presence."""
from __future__ import annotations
import socket
import sqlite3
import tempfile
import time
from pathlib import Path

from app.remote_sqlite import generate_key, get_terminal_presence, send_terminal_heartbeat, start_server_thread

root = Path(__file__).resolve().parent
assert (root / "VERSION").read_text(encoding="utf-8").strip().startswith(("2.11.","2.12.","2.13.","2.14.","2.15.","2.16.","2.17.","2.18.","2.19.","2.20.","2.21."))

presence = (root / "app" / "presence.py").read_text(encoding="utf-8")
ui = (root / "app" / "modern_ui_v2108.py").read_text(encoding="utf-8")
hub = (root / "app" / "remote_sqlite.py").read_text(encoding="utf-8")
launcher = (root / "launcher.py").read_text(encoding="utf-8")
for marker in ["force_presence_now", "terminal_presence_cache.json", "cache_terminal_presence"]:
    assert marker in presence, marker
for marker in ["_render_local_terminal_recovery", "cached_terminal_presence", "_v2108_last_forced_presence"]:
    assert marker in ui, marker
for marker in ["refresh_hub_presence", "hub_identity=hub_identity"]:
    assert marker in hub, marker
for marker in ["hub_identity=_hub_identity(net)", "force_presence_now(q.emp.name)"]:
    assert marker in launcher, marker

with tempfile.TemporaryDirectory(prefix="dpn-v2112-") as td:
    db = Path(td) / "hub.db"
    con = sqlite3.connect(db)
    con.execute("""
        CREATE TABLE store_nodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            node_id VARCHAR(80) UNIQUE NOT NULL,
            node_name VARCHAR(160) DEFAULT '',
            node_role VARCHAR(80) DEFAULT '',
            computer_name VARCHAR(160) DEFAULT '',
            ip_address VARCHAR(80) DEFAULT '',
            location VARCHAR(160) DEFAULT '',
            notes TEXT DEFAULT '',
            app_version VARCHAR(30) DEFAULT '',
            last_user VARCHAR(160) DEFAULT '',
            state VARCHAR(40) DEFAULT 'SIGNED OUT',
            locked BOOLEAN DEFAULT 0,
            locked_by VARCHAR(160) DEFAULT '',
            locked_since_epoch FLOAT DEFAULT 0,
            signed_in_since_epoch FLOAT DEFAULT 0,
            disabled BOOLEAN DEFAULT 0,
            latency_ms FLOAT,
            sort_order INTEGER DEFAULT 0,
            last_seen DATETIME,
            active BOOLEAN DEFAULT 1
        )
    """)
    con.commit(); con.close()

    probe = socket.socket(); probe.bind(("127.0.0.1", 0)); port = probe.getsockname()[1]; probe.close()
    key = generate_key()
    hub_identity = {"node_id":"HUB-QA-001","node_name":"QA Store Hub","node_role":"Store Hub","computer_name":"QA-HUB"}
    thread = start_server_thread(db, key, "127.0.0.1", port, hub_identity=hub_identity)
    assert thread.is_alive()
    time.sleep(0.15)

    first = get_terminal_presence("127.0.0.1", port, key, timeout=2)
    first_ids = {x.get("node_id") for x in first.get("terminals", [])}
    assert "HUB-QA-001" in first_ids, first

    send_terminal_heartbeat("127.0.0.1", port, key, {
        "node_id":"TERM-QA-002", "node_name":"Front Register", "node_role":"Register",
        "computer_name":"QA-REG", "app_version":"2.11.3", "last_user":"QA Cashier",
        "state":"ACTIVE", "locked":False, "disabled":False, "active":True,
    }, timeout=2)
    second = get_terminal_presence("127.0.0.1", port, key, timeout=2)
    ids = {x.get("node_id") for x in second.get("terminals", [])}
    assert {"HUB-QA-001", "TERM-QA-002"}.issubset(ids), second

    con = sqlite3.connect(db)
    durable = {r[0] for r in con.execute("SELECT node_id FROM store_nodes").fetchall()}
    con.close()
    assert {"HUB-QA-001", "TERM-QA-002"}.issubset(durable), durable

print("PASS: v2.11.3 Hub self-registration, client heartbeat, durable registry, cache/recovery wiring.")
