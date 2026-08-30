"""v2.11.3 regression: hard-gated EOD, linked PDFs and self-healing live terminals."""
from __future__ import annotations

import os
import tempfile
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
assert (ROOT / "VERSION").read_text(encoding="utf-8").strip().startswith(("2.11.","2.12.","2.13.","2.14.","2.15.","2.16.","2.17.","2.18.","2.19.","2.20.","2.21."))

# Static release/UI contract.
eod_src = (ROOT / "app" / "end_of_day.py").read_text(encoding="utf-8")
ui = (ROOT / "app" / "modern_ui_v2110.py").read_text(encoding="utf-8")
term = (ROOT / "app" / "modern_ui_v2108.py").read_text(encoding="utf-8")
presence_src = (ROOT / "app" / "presence.py").read_text(encoding="utf-8")
pdf_src = (ROOT / "app" / "pdf_reports.py").read_text(encoding="utf-8")
build = (ROOT / "build_windows.bat").read_text(encoding="utf-8")
installer = (ROOT / "installer" / "DPN_Aqua_Labs.iss").read_text(encoding="utf-8")
version_info = (ROOT / "installer" / "windows_version_info.txt").read_text(encoding="utf-8")

for token in [
    "Every cash drawer is closed", "Every closed drawer is reconciled",
    "Every cash sale belongs to a reconciled drawer",
    "All employee shifts are closed", "All breaks are ended",
    "Every card sale has an approved processor reference",
]:
    assert token in eod_src, token
for token in [
    "POST END OF DAY + GENERATE FINAL PDF", "Drawer Reconciliation",
    "End of Day Integrity", "Export Selected EOD PDF",
]:
    assert token in ui, token
for token in ["local_terminal_snapshot", "wake_terminal_presence", "set_presence_user"]:
    assert token in (term + presence_src), token
assert "last_seen.desc()" in term  # fallback may read newest first
assert "_v2108_terminal_order" in term  # UI row positions remain stable after first assignment
assert "EndOfDayDrawerSnapshot" in pdf_src
assert 'CompanyName\', \'DPN Technology\'' in version_info
assert '#define MyAppPublisher "DPN Technology"' in installer
assert "QA_V2111.py" in build
assert "DPNAL" in build

with tempfile.TemporaryDirectory(prefix="dpn_v2111_qa_") as td:
    os.environ["LOCALAPPDATA"] = td
    os.environ["DPN_FORCE_LOCAL_DATABASE"] = "1"

    from sqlalchemy.orm import close_all_sessions
    from app.db import (
        DB, Session, engine, init_db, Employee, Sale, PaymentRecord,
        CashSession, CashSessionTerminal, CashTenderAudit, TimeEntry,
        EndOfDay, EndOfDayDetail, EndOfDayDrawerSnapshot, StoreNode,
    )
    from app.end_of_day import build_readiness, readiness_json
    from app.pdf_reports import export_end_of_day_pdf, export_store_operations_pdf
    from app.presence import start_terminal_presence, local_terminal_snapshot
    from app.remote_sqlite import StoreHubServer, generate_key, send_terminal_heartbeat, get_terminal_presence

    try:
        init_db()
        now = datetime.now().replace(microsecond=0)
        business_day = date.today()

        with Session() as s:
            manager = Employee(username="qa_owner", name="QA Owner", role="Owner / Executive", active=True)
            s.add(manager); s.flush(); manager_id = manager.id
            drawer = CashSession(employee_id=manager_id, opening=100.0, status="OPEN", opened_at=now - timedelta(hours=3))
            s.add(drawer); s.flush(); drawer_id = drawer.id
            s.add(CashSessionTerminal(cash_session_id=drawer_id, node_id="QA-REG-1", node_name="Front Register"))
            s.commit()

        r = build_readiness(business_day)
        assert any(x["key"] == "drawers_closed" for x in r["blockers"])

        # Close and reconcile the drawer. The new cash-sale gate still blocks a
        # cash transaction until it is explicitly assigned to this drawer.
        with Session() as s:
            drawer = s.get(CashSession, drawer_id)
            drawer.expected = 120.0; drawer.closing = 120.0; drawer.variance = 0.0
            drawer.status = "CLOSED"; drawer.closed_at = now
            cash_sale = Sale(employee_id=manager_id, subtotal=20, discount=0, tax=0,
                             total=20, tendered=20, change_due=0,
                             payment_method="Cash", status="COMPLETED", created_at=now - timedelta(minutes=40))
            s.add(cash_sale); s.commit(); cash_sale_id = cash_sale.id
        r = build_readiness(business_day)
        assert any(x["key"] == "cash_sales_assigned" for x in r["blockers"])

        with Session() as s:
            s.add(CashTenderAudit(sale_id=cash_sale_id, cash_session_id=drawer_id,
                                  employee_id=manager_id, amount_due=20, tendered=20,
                                  expected_change=0, actual_change=0, net_cash=20, variance=0,
                                  created_at=now - timedelta(minutes=40)))
            # Open shift is another hard blocker.
            te = TimeEntry(employee_id=manager_id, clock_in=now - timedelta(hours=3), status="OPEN")
            s.add(te); s.commit(); te_id = te.id
        r = build_readiness(business_day)
        assert any(x["key"] == "employees_clocked_out" for x in r["blockers"])

        with Session() as s:
            te = s.get(TimeEntry, te_id); te.clock_out = now; te.status = "CLOSED"
            card_sale = Sale(employee_id=manager_id, subtotal=40, discount=0, tax=2.4,
                             total=42.4, tendered=42.4, change_due=0,
                             payment_method="Card", status="COMPLETED", created_at=now - timedelta(minutes=20))
            s.add(card_sale); s.commit(); card_sale_id = card_sale.id
        r = build_readiness(business_day)
        assert any(x["key"] == "card_settled" for x in r["blockers"])

        with Session() as s:
            s.add(PaymentRecord(sale_id=card_sale_id, provider="QA Bridge", status="APPROVED",
                                amount=42.4, external_id="TX-QA-0001", auth_code="AUTH1"))
            s.commit()
        ready = build_readiness(business_day)
        assert ready["can_close"] is True, ready["blockers"]
        assert ready["reconciled_drawer_count"] == 1
        assert ready["counted_cash"] == 120.0
        assert ready["unassigned_cash_sales"] == 0
        assert ready["unsettled_card_payments"] == 0

        # Create the immutable closeout snapshot exactly as the UI posting path
        # does, then verify both linked reports are real PDFs.
        with Session() as s:
            eod = EndOfDay(business_date=business_day.isoformat(), employee_id=manager_id,
                           gross_sales=62.4, refunds=0, cash_sales=20, card_sales=42.4,
                           expected_cash=120, counted_cash=120, variance=0,
                           notes="QA final close", closed_at=now)
            s.add(eod); s.flush(); eod_id = eod.id
            s.add(EndOfDayDetail(end_of_day_id=eod_id, transaction_count=2, units_sold=2,
                                 subtotal=60, discounts=0, tax_collected=2.4,
                                 gross_profit_estimate=20, tender_variance=0, drawer_variance=0,
                                 open_orders=0, open_work_orders=0, critical_alerts=0,
                                 clocked_in_employees=0, status="CLOSED - REPORT GENERATED",
                                 readiness_json=readiness_json(ready), hard_blocker_count=0,
                                 warning_count=len(ready["warnings"]), closed_drawer_count=1,
                                 reconciled_drawer_count=1, pending_time_requests=0,
                                 unsettled_card_payments=0, open_breaks=0))
            d = ready["drawers"][0]
            s.add(EndOfDayDrawerSnapshot(end_of_day_id=eod_id, cash_session_id=d["cash_session_id"],
                                         node_id=d["node_id"], node_name=d["node_name"],
                                         employee_id=d["employee_id"], opened_at=d["opened_at"],
                                         closed_at=d["closed_at"], opening=d["opening"],
                                         expected=d["expected"], counted=d["counted"],
                                         variance=d["variance"], tender_variance=d["tender_variance"]))
            s.commit()

        eod_pdf = Path(td) / "eod_closeout.pdf"
        ops_pdf = Path(td) / "operations.pdf"
        export_end_of_day_pdf(eod_pdf, eod_id)
        start = datetime.combine(business_day, datetime.min.time())
        export_store_operations_pdf(ops_pdf, start, start + timedelta(days=1), "QA Business Day", "QA Owner")
        for p in (eod_pdf, ops_pdf):
            b = p.read_bytes(); assert b.startswith(b"%PDF") and len(b) > 1800, (p, len(b))

        # Presence now starts and persists a local terminal even in a standalone
        # configuration, so the Command Center cannot be completely blank.
        svc = start_terminal_presence("QA Owner")
        svc._write(True)
        snap = local_terminal_snapshot()
        assert snap.get("node_id") and snap.get("last_user") == "QA Owner"
        with Session() as s:
            node = s.query(StoreNode).filter_by(node_id=snap["node_id"]).first()
            assert node is not None and node.last_user == "QA Owner" and node.active is True
        svc.stop(mark_offline=False)

        # Hub registry still shows multiple terminals and keeps deterministic
        # registry ordering independent of which heartbeat arrived last.
        key = generate_key(); server = StoreHubServer(("127.0.0.1", 0), DB, key)
        port = int(server.server_address[1])
        th = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True); th.start()
        try:
            for nid, name, role, user in [
                ("QA-HUB", "Main Store Hub", "Store Hub", "QA Owner"),
                ("QA-REG-2", "Register 2", "Register", "Cashier"),
            ]:
                send_terminal_heartbeat("127.0.0.1", port, key, {
                    "node_id": nid, "node_name": name, "node_role": role,
                    "computer_name": nid + "-PC", "app_version": "2.11.3",
                    "last_user": user, "state": "ACTIVE", "active": True,
                })
            rows1 = get_terminal_presence("127.0.0.1", port, key)["terminals"]
            ids1 = [x["node_id"] for x in rows1]
            assert {"QA-HUB", "QA-REG-2"}.issubset(set(ids1))
            send_terminal_heartbeat("127.0.0.1", port, key, {
                "node_id": "QA-HUB", "node_name": "Main Store Hub", "node_role": "Store Hub",
                "computer_name": "QA-HUB-PC", "app_version": "2.11.3",
                "last_user": "QA Owner", "state": "ACTIVE", "active": True,
            })
            ids2 = [x["node_id"] for x in get_terminal_presence("127.0.0.1", port, key)["terminals"]]
            assert ids2 == ids1
        finally:
            server.shutdown(); server.server_close(); th.join(timeout=2)

    finally:
        close_all_sessions(); engine.dispose(close=True)

print("PASS: v2.11.3 hard-gated End of Day, linked PDF reporting, cash/card/drawer integrity, and self-healing live terminal presence.")
