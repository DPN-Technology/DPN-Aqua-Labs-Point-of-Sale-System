"""v2.17.1 regression: Walk-In-first customer lookup, safe drops, receipts, drawer kick and customer display."""
from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
assert (ROOT / "VERSION").read_text(encoding="utf-8").strip() in {"2.21.0","2.21.1","2.21.2","2.21.3","2.21.7"}
build = (ROOT / "build_windows.bat").read_text(encoding="utf-8")
ui = (ROOT / "app" / "modern_ui_v2150.py").read_text(encoding="utf-8")
peripherals = (ROOT / "app" / "register_peripherals.py").read_text(encoding="utf-8")
eod = (ROOT / "app" / "end_of_day.py").read_text(encoding="utf-8")
eod_ui = (ROOT / "app" / "modern_ui_v2110.py").read_text(encoding="utf-8")
pdf = (ROOT / "app" / "pdf_reports.py").read_text(encoding="utf-8")
dbtxt = (ROOT / "app" / "db.py").read_text(encoding="utf-8")
main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")

# Build/version wiring.
assert "QA_V2150.py" in build
assert "DPN_Aqua_Labs_Setup_v2.21.7.exe" in build
assert 'apply_modern_ui_v2150(Main)' in main
assert main.rfind('apply_modern_ui_v2150(Main)') > main.rfind('apply_modern_ui_v2130(Main)')

# Walk-In-first searchable customer attachment.
for marker in [
    "Walk-In Customer — search name, phone, or email", "QCompleter", "Qt.MatchContains",
    "_reset_walk_in", "combo.setCurrentIndex(-1)", "A completed transaction starts the next sale as Walk-In",
]:
    assert marker in ui, marker

# Safe-drop accounting + management controls.
for marker in [
    "CashSafeDrop", "DEPOSIT DROP", "SAFE DROP DUE", "minimum_float", "safe_drop_threshold",
    "drop_total", "drawer_metrics", "Void Selected Drop",
]:
    assert marker in ui, marker
assert "class CashSafeDrop" in dbtxt
assert "safe_drop_total" in dbtxt
assert "CashSafeDrop" in eod and '"safe_drop_total"' in eod
assert "safe_drop_total=current.get" in eod_ui
assert "safe_drop_total=d.get" in eod_ui
assert "Deposit Drop Custody" in pdf and "Deposit Drop Reconciliation" in pdf

# Receipt printer, logo and drawer kick.
for marker in [
    "winspool.drv", "ESC p", "kick_cash_drawer", "print_receipt_html", "dpn_aqua_labs_logo.png",
    "CustomerDisplayWindow", "QPrinterInfo", "sale_complete", "change_due",
]:
    assert marker in peripherals, marker
assert "Receipt Printer" in ui and "Cash Drawer & Deposit Drops" in ui and "Customer Display" in ui
assert "TEST CASH DRAWER" in ui and "Reprint Last Receipt" in ui

# Cash sale commits before a physical drawer kick; hardware failure cannot unwind the transaction.
v25 = (ROOT / "app" / "modern_ui_v25.py").read_text(encoding="utf-8")
commit_pos = v25.find("s.commit()", v25.find("def checkout_v25"))
kick_pos = v25.find("kick_cash_drawer", commit_pos)
assert commit_pos >= 0 and kick_pos > commit_pos

with tempfile.TemporaryDirectory(prefix="dpn-v2150-") as td:
    os.environ["LOCALAPPDATA"] = td
    os.environ["DPN_FORCE_LOCAL_DATABASE"] = "1"
    from sqlalchemy.orm import close_all_sessions
    from app.db import (
        init_db, Session, engine, Employee, Sale, CashSession, CashSessionTerminal,
        CashTenderAudit, CashSafeDrop,
    )
    from app.end_of_day import build_readiness, readiness_json

    try:
        init_db()
        now = datetime.now()
        with Session() as s:
            emp = Employee(username="qa2150", name="QA Register", role="Manager", active=True)
            s.add(emp); s.flush()
            # $100 opening + $200 cash sale - $150 safe drop = $150 expected in drawer.
            cs = CashSession(
                employee_id=emp.id, opening=100.0, closing=150.0, expected=150.0,
                variance=0.0, status="CLOSED", opened_at=now-timedelta(minutes=30), closed_at=now,
            )
            s.add(cs); s.flush()
            s.add(CashSessionTerminal(cash_session_id=cs.id, node_id="QA-REG-1", node_name="QA Register 1"))
            sale = Sale(
                employee_id=emp.id, customer_id=None, subtotal=200.0, discount=0.0, tax=0.0,
                total=200.0, tendered=200.0, change_due=0.0, payment_method="Cash",
                status="COMPLETED", created_at=now-timedelta(minutes=20),
            )
            s.add(sale); s.flush()
            s.add(CashTenderAudit(
                sale_id=sale.id, cash_session_id=cs.id, employee_id=emp.id,
                amount_due=200.0, tendered=200.0, expected_change=0.0, actual_change=0.0,
                net_cash=200.0, variance=0.0, created_at=now-timedelta(minutes=20),
            ))
            s.add(CashSafeDrop(
                cash_session_id=cs.id, employee_id=emp.id, amount=150.0, bag_id="QA-BAG-1",
                reason="Excess drawer cash", witness="QA Manager", status="POSTED",
                created_at=now-timedelta(minutes=10),
            ))
            # Voided drops are audit history only and must not reduce drawer cash.
            s.add(CashSafeDrop(
                cash_session_id=cs.id, employee_id=emp.id, amount=30.0, bag_id="QA-VOID",
                reason="Test", status="VOID", created_at=now-timedelta(minutes=5),
                voided_at=now-timedelta(minutes=4), voided_by_id=emp.id, void_reason="QA void",
            ))
            s.commit()

        ready = build_readiness(date.today())
        assert ready["can_close"], ready["blockers"]
        assert abs(ready["safe_drop_total"] - 150.0) < 0.001
        assert abs(ready["expected_cash"] - 150.0) < 0.001
        assert abs(ready["counted_cash"] - 150.0) < 0.001
        assert abs(ready["drawer_variance"]) < 0.001
        assert len(ready["drawers"]) == 1 and abs(ready["drawers"][0]["safe_drop_total"] - 150.0) < 0.001
        assert '"safe_drop_total":150.0' in readiness_json(ready)
        with Session() as s:
            # Safe drops must not alter recorded sales revenue.
            assert abs(sum(float(x.total or 0) for x in s.query(Sale).all()) - 200.0) < 0.001
            assert s.query(CashSafeDrop).count() == 2
    finally:
        close_all_sessions()
        engine.dispose(close=True)
        import gc, time
        gc.collect(); time.sleep(0.05)

print("PASS: v2.15 Walk-In customer search, safe-drop/EOD reconciliation, DPN receipts, cash-drawer kick and customer display wiring.")
