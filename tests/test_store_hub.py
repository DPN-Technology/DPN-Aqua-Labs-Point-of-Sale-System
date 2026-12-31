import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.remote_sqlite import _HubState


class StoreHubPresenceTests(unittest.TestCase):
    def test_heartbeat_preserves_hub_owned_terminal_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "store.db"
            hub = _HubState(str(db), "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")

            conn = sqlite3.connect(str(db), timeout=10)
            conn.execute("CREATE TABLE store_nodes (id INTEGER PRIMARY KEY, node_id TEXT UNIQUE, node_name TEXT, node_role TEXT, computer_name TEXT, app_version TEXT, last_user TEXT, state TEXT, locked INTEGER, locked_by TEXT, signed_in_since_epoch REAL, disabled INTEGER, latency_ms REAL, sort_order INTEGER, location TEXT, department TEXT, asset_tag TEXT, station TEXT, assigned_to TEXT, notes TEXT, last_seen TEXT, active INTEGER, ip_address TEXT, locked_since_epoch REAL, retired INTEGER, retired_at TEXT, retired_by TEXT)")
            conn.execute("INSERT INTO store_nodes (node_id,node_name,node_role,location,department,asset_tag,station,assigned_to,notes,sort_order) VALUES ('QA-1','Managed Register','Register','Front','Retail','Asset-1','Station-1','Manager','Keep this note',20)")
            conn.commit()
            conn.close()

            hub.persist_terminal({
                "node_id": "QA-1",
                "node_name": "Heartbeat Name",
                "node_role": "Register",
                "computer_name": "QA-PC",
                "app_version": "1.0",
                "last_user": "Cashier",
                "state": "SIGNED IN",
                "locked": False,
                "locked_by": "",
                "signed_in_since_epoch": 123.0,
                "disabled": False,
                "latency_ms": 12.5,
                "active": True,
                "ip_address": "192.168.1.10",
            })

            conn = sqlite3.connect(str(db), timeout=10)
            row = conn.execute("SELECT node_name,location,department,asset_tag,station,assigned_to,notes,computer_name,last_user,state,active FROM store_nodes WHERE node_id='QA-1'").fetchone()
            conn.close()
            self.assertEqual(row[0], "Managed Register")
            self.assertEqual(row[1:7], ("Front", "Retail", "Asset-1", "Station-1", "Manager", "Keep this note"))
            self.assertEqual(row[7], "QA-PC")
            self.assertEqual(row[8], "Cashier")
            self.assertEqual(row[9], "SIGNED IN")
            self.assertEqual(row[10], 1)


if __name__ == "__main__":
    unittest.main()
