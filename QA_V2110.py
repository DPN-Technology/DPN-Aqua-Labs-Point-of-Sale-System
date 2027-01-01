"""v2.11.3 regression checks: durable live terminals, Store Ops, recurring maintenance, PDFs and publisher metadata."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
assert (ROOT / "VERSION").read_text(encoding="utf-8").strip().startswith(("2.11.","2.12.","2.13.","2.14.","2.15.","2.16.","2.17.","2.18.","2.19.","2.20.","2.21."))

# Static integration/metadata checks.
main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
overlay = (ROOT / "app" / "modern_ui_v2110.py").read_text(encoding="utf-8")
remote = (ROOT / "app" / "remote_sqlite.py").read_text(encoding="utf-8")
launcher = (ROOT / "launcher.py").read_text(encoding="utf-8")
installer = (ROOT / "installer" / "DPN_Aqua_Labs.iss").read_text(encoding="utf-8")
build = (ROOT / "build_windows.bat").read_text(encoding="utf-8")
version_info = (ROOT / "installer" / "windows_version_info.txt").read_text(encoding="utf-8")

for token in [
    "apply_modern_ui_v2110(Main)", "Workforce Time & Attendance", "End of Day Control Center",
    "Reports & Analytics", "Maintenance Work Order Center", "Aquarium Fleet Administration",
    "Export Maintenance History PDF", "Request Punch Fix", "Paid Break", "Meal Break",
]:
    assert token in (main + overlay), token
for token in ["persist_terminal", "durable_presence", "update_terminal_registry", "sort_order"]:
    assert token in remote, token
assert "start_maintenance_scheduler" in launcher
assert '#define MyAppPublisher "DPN Technology"' in installer
assert "VersionInfoCompany=DPN Technology" in installer
assert "CompanyName', 'DPN Technology'" in version_info
assert (
    '--version-file "%CD%\\installer\\windows_version_info.txt"' in build
    or '--version-file "%PYINSTALLER_SPEC%"' in build
), "Windows PyInstaller version metadata is missing"
assert "QA_V2110.py" in build

# Use an isolated application data directory so this test can never touch a real store database.
with tempfile.TemporaryDirectory(prefix="dpn_v2110_qa_") as td:
    os.environ["LOCALAPPDATA"] = td
    os.environ["DPN_FORCE_LOCAL_DATABASE"] = "1"

    from app.db import (
        DB, Session, engine, Tank, MaintenanceSchedule, MaintenanceWorkOrder, init_db,
    )
    from sqlalchemy.orm import close_all_sessions
    from app.maintenance_scheduler import reconcile_maintenance, retire_tank_maintenance, DEFAULT_TANK_MAINTENANCE
    from app.pdf_reports import export_maintenance_pdf
    from app.remote_sqlite import (
        StoreHubServer, generate_key, send_terminal_heartbeat,
        get_terminal_presence, update_terminal_registry,
    )

    try:
        init_db()

        # New tank -> exact recurring schedule template set + immediate work orders.
        with Session() as s:
            tank = Tank(name="QA Reef", tank_type="Reef", capacity_gallons=120, location="QA Bay", active=True)
            s.add(tank); s.commit(); tank_id = tank.id
        result = reconcile_maintenance(now=datetime(2026, 8, 28, 8, 30), horizon_hours=0)
        with Session() as s:
            schedules = s.query(MaintenanceSchedule).filter_by(tank_id=tank_id).all()
            work = s.query(MaintenanceWorkOrder).filter_by(tank_id=tank_id).all()
            assert len(schedules) == len(DEFAULT_TANK_MAINTENANCE) == 11
            assert len(work) == 11
            assert result["generated_work_orders"] == 11
            # Preserve one completed record while retirement cancels unfinished active work.
            work[0].status = "COMPLETED"; work[0].completed_at = datetime(2026, 8, 28, 9, 0)
            tank = s.get(Tank, tank_id)
            retire_tank_maintenance(s, tank)
            tank.active = False; tank.status = "RETIRED"
            s.commit()
        with Session() as s:
            history = s.query(MaintenanceWorkOrder).all()
            assert len(history) == 11
            assert any(x.status == "COMPLETED" for x in history)
            assert all(x.status == "COMPLETED" or x.status == "CANCELLED - TANK REMOVED" for x in history)
            assert all(not x.enabled for x in s.query(MaintenanceSchedule).all())
            assert all(x.tank_id is None for x in history)

        # PDF export is real ReportLab output and remains read-only to operational data.
        pdf_path = Path(td) / "maintenance_history.pdf"
        export_maintenance_pdf(pdf_path, generated_by="QA Manager")
        pdf_bytes = pdf_path.read_bytes()
        assert pdf_bytes.startswith(b"%PDF") and len(pdf_bytes) > 1500

        # Durable encrypted terminal registry: heartbeat -> Hub restart -> still visible.
        key = generate_key()
        server = StoreHubServer(("127.0.0.1", 0), DB, key)
        port = int(server.server_address[1])
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            for nid, name, comp, user in [
                ("QA-HUB", "Main Store Hub", "QA-HUB-PC", "Owner"),
                ("QA-REG-2", "Register 2", "QA-REGISTER-PC", "Cashier"),
            ]:
                send_terminal_heartbeat("127.0.0.1", port, key, {
                    "node_id": nid, "node_name": name,
                    "node_role": "Store Hub" if nid == "QA-HUB" else "Register",
                    "computer_name": comp, "app_version": "2.11.3", "last_user": user,
                    "state": "ACTIVE", "active": True,
                })
            rows = get_terminal_presence("127.0.0.1", port, key)["terminals"]
            assert {x["node_id"] for x in rows} >= {"QA-HUB", "QA-REG-2"}
            assert next(x for x in rows if x["node_id"] == "QA-REG-2")["last_user"] == "Cashier"
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)

        # A completely new Hub process/state reads the durable registry from SQLite.
        server2 = StoreHubServer(("127.0.0.1", 0), DB, key)
        port2 = int(server2.server_address[1])
        thread2 = threading.Thread(target=server2.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread2.start()
        try:
            rows = get_terminal_presence("127.0.0.1", port2, key)["terminals"]
            assert {x["node_id"] for x in rows} >= {"QA-HUB", "QA-REG-2"}
            before = [x["node_id"] for x in rows]
            # Hub-owned edits must survive a later heartbeat containing the workstation's old identity.
            result = update_terminal_registry("127.0.0.1", port2, key, "QA-REG-2", {
                "node_name": "Front Register", "node_role": "Register", "location": "Front Counter",
                "notes": "Primary checkout lane", "sort_order": 30,
            })
            assert result.get("updated") is True
            send_terminal_heartbeat("127.0.0.1", port2, key, {
                "node_id": "QA-REG-2", "node_name": "OLD CLIENT NAME", "node_role": "Register",
                "computer_name": "QA-REGISTER-PC", "app_version": "2.11.3", "last_user": "Sales Lead",
                "state": "ACTIVE", "active": True,
            })
            rows2 = get_terminal_presence("127.0.0.1", port2, key)["terminals"]
            reg = next(x for x in rows2 if x["node_id"] == "QA-REG-2")
            assert reg["node_name"] == "Front Register"
            assert reg["location"] == "Front Counter"
            assert reg["notes"] == "Primary checkout lane"
            assert reg["last_user"] == "Sales Lead"
            # Persistent sort_order/name drives ordering; heartbeat timing never does.
            after = [x["node_id"] for x in rows2]
            send_terminal_heartbeat("127.0.0.1", port2, key, {
                "node_id": "QA-HUB", "node_name": "Main Store Hub", "node_role": "Store Hub",
                "computer_name": "QA-HUB-PC", "app_version": "2.11.3", "last_user": "Owner",
                "state": "ACTIVE", "active": True,
            })
            rows3 = get_terminal_presence("127.0.0.1", port2, key)["terminals"]
            assert [x["node_id"] for x in rows3] == after
        finally:
            server2.shutdown(); server2.server_close(); thread2.join(timeout=2)

    finally:
        # Windows cannot remove SQLite files while SQLAlchemy retains pooled handles.
        # Always release ORM/engine state even when a QA assertion itself fails.
        close_all_sessions()
        engine.dispose(close=True)
        import gc, time
        gc.collect()
        time.sleep(0.05)


print("PASS: v2.11.3 durable live terminals, stable terminal editing, recurring tank maintenance/history, PDF exports, advanced Store Ops, DPN Technology publisher metadata and Windows-safe QA database cleanup.")
