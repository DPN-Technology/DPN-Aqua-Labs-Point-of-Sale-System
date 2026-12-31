"""Authoritative end-of-day readiness and closeout calculations.

v2.11.1 centralizes the rules used by the End of Day UI, close-posting workflow
and PDF/reporting layers.  A business day cannot be posted while a hard blocker
exists (open/unreconciled drawer, open shift/break, or unsettled card payment).
Operational exceptions that do not invalidate tender reconciliation are exposed
as management warnings and captured in the immutable closeout snapshot.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, func, or_

from .db import (
    Alert, BreakEntry, CashSession, CashSessionTerminal, CashTenderAudit, CashSafeDrop,
    EndOfDay, MaintenanceWorkOrder, PaymentRecord, Return, Sale, SafeCashCount, SafeCashTransaction, Session, StoreRevision,
    SpecialOrder, TimeClockRequest, TimeEntry,
)
from .returns_cash_office import drawer_metrics as cash_office_drawer_metrics, safe_cash_balance, deposit_custody_balance
from .retail import CASH_TENDER_LABELS, EXTERNAL_PAYMENT_LABELS

OPEN_WORK_ORDERS = {"OPEN", "ASSIGNED", "IN PROGRESS", "OVERDUE"}


def day_bounds(business_date: date | str):
    if isinstance(business_date, str):
        business_date = date.fromisoformat(business_date)
    start = datetime.combine(business_date, time.min)
    return start, start + timedelta(days=1)


def _row(key: str, label: str, passed: bool, count: int, detail: str, severity: str = "BLOCKER"):
    return {
        "key": key,
        "label": label,
        "passed": bool(passed),
        "count": int(count or 0),
        "detail": str(detail or ""),
        "severity": severity,
    }


def build_readiness(business_date: date | str) -> dict:
    start, end = day_bounds(business_date)
    business_date_str = start.date().isoformat()
    with Session() as s:
        existing = s.query(EndOfDay).filter_by(business_date=business_date_str).first()
        revision_row = s.query(StoreRevision).filter_by(id=1).first()
        store_revision = int(revision_row.revision or 0) if revision_row else 0

        # Any drawer that crossed into the business day is part of the close.
        drawers = s.query(CashSession).filter(
            CashSession.opened_at < end,
            or_(CashSession.closed_at >= start, CashSession.status == "OPEN", and_(CashSession.status == "CLOSED",CashSession.closed_at.is_(None))),
        ).order_by(CashSession.opened_at, CashSession.id).all()
        drawer_ids = [x.id for x in drawers]
        terminal_links = {
            x.cash_session_id: x for x in (
                s.query(CashSessionTerminal).filter(CashSessionTerminal.cash_session_id.in_(drawer_ids)).all()
                if drawer_ids else []
            )
        }
        audits = (
            s.query(CashTenderAudit).filter(CashTenderAudit.cash_session_id.in_(drawer_ids)).all()
            if drawer_ids else []
        )
        tender_by_drawer = defaultdict(float)
        for audit in audits:
            tender_by_drawer[audit.cash_session_id] += float(audit.variance or 0)
        drawer_metric_map = {d.id: cash_office_drawer_metrics(s, d) for d in drawers}

        # Every completed cash sale must be traceable to one of the drawer
        # sessions participating in this business-day close. This prevents a
        # store close from succeeding when cash was accepted outside a drawer
        # or when a legacy/failed checkout skipped CashTenderAudit creation.
        cash_sales = s.query(Sale).filter(
            Sale.created_at >= start, Sale.created_at < end,
            Sale.status == "COMPLETED", func.upper(func.trim(Sale.payment_method)).in_(CASH_TENDER_LABELS),
        ).all()
        cash_sale_ids = [x.id for x in cash_sales]
        cash_audits = (
            s.query(CashTenderAudit).filter(CashTenderAudit.sale_id.in_(cash_sale_ids)).all()
            if cash_sale_ids else []
        )
        cash_audit_by_sale = {x.sale_id: x for x in cash_audits}
        drawer_id_set = set(drawer_ids)
        unassigned_cash_sales = []
        for sale in cash_sales:
            audit = cash_audit_by_sale.get(sale.id)
            if not audit or audit.cash_session_id not in drawer_id_set:
                unassigned_cash_sales.append(sale)

        open_drawers = [x for x in drawers if str(x.status or "").upper() == "OPEN"]
        unreconciled = [
            x for x in drawers
            if str(x.status or "").upper() == "CLOSED"
            and (x.closing is None or x.expected is None or x.variance is None or x.closed_at is None)
        ]

        open_entries = s.query(TimeEntry).filter(TimeEntry.status == "OPEN").all()
        open_breaks = s.query(BreakEntry).filter(BreakEntry.ended_at.is_(None)).all()
        pending_time = s.query(TimeClockRequest).filter(TimeClockRequest.status == "PENDING").all()

        card_sales = s.query(Sale).filter(
            Sale.created_at >= start, Sale.created_at < end,
            Sale.status == "COMPLETED", func.upper(func.trim(Sale.payment_method)).in_(EXTERNAL_PAYMENT_LABELS),
        ).all()
        card_ids = [x.id for x in card_sales]
        payment_by_sale = {
            x.sale_id: x for x in (
                s.query(PaymentRecord).filter(PaymentRecord.sale_id.in_(card_ids)).all()
                if card_ids else []
            )
        }
        unsettled_cards = []
        for sale in card_sales:
            rec = payment_by_sale.get(sale.id)
            if not rec or str(rec.status or "").upper() != "APPROVED" or not str(rec.external_id or "").strip():
                unsettled_cards.append(sale)

        open_orders = s.query(SpecialOrder).filter(SpecialOrder.status.notin_(["COMPLETED", "CANCELLED"])).count()
        critical_alerts = s.query(Alert).filter_by(severity="CRITICAL", acknowledged=False).count()
        overdue_maintenance = s.query(MaintenanceWorkOrder).filter(
            MaintenanceWorkOrder.status.in_(list(OPEN_WORK_ORDERS)),
            MaintenanceWorkOrder.due_at < datetime.now(),
        ).count()

        safe_expected = safe_cash_balance(s)
        latest_safe_count = s.query(SafeCashCount).filter_by(business_date=business_date_str).order_by(SafeCashCount.id.desc()).first()
        safe_initialized = s.query(SafeCashTransaction.id).first() is not None
        safe_count_stale = bool(latest_safe_count and (
            abs(float(latest_safe_count.expected or 0)-safe_expected)>=0.005 or
            s.query(SafeCashTransaction.id).filter(or_(SafeCashTransaction.created_at>latest_safe_count.created_at,SafeCashTransaction.voided_at>latest_safe_count.created_at)).first() is not None
        ))
        safe_count_ready = (latest_safe_count is not None and not safe_count_stale) or (latest_safe_count is None and not safe_initialized and abs(safe_expected)<0.005)
        safe_counted = float(latest_safe_count.counted if latest_safe_count else safe_expected)
        safe_variance = float(latest_safe_count.variance if latest_safe_count else 0)
        deposit_custody = deposit_custody_balance(s)

        checks = [
            _row("already_closed", "Business day has not already been posted", existing is None, 1 if existing else 0,
                 f"Closeout #{existing.id} already exists." if existing else "No prior closeout for this date."),
            _row("drawers_closed", "Every cash drawer is closed", not open_drawers, len(open_drawers),
                 "Open drawers: " + ", ".join(f"#{x.id}" for x in open_drawers) if open_drawers else "All drawer sessions are closed."),
            _row("drawers_reconciled", "Every closed drawer is reconciled", not unreconciled, len(unreconciled),
                 "Missing counted/expected close values: " + ", ".join(f"#{x.id}" for x in unreconciled) if unreconciled else "Every closed drawer has expected, counted and variance values."),
            _row("cash_sales_assigned", "Every cash sale belongs to a reconciled drawer", not unassigned_cash_sales, len(unassigned_cash_sales),
                 "Cash sales without a valid drawer audit: " + ", ".join(f"#{x.id}" for x in unassigned_cash_sales) if unassigned_cash_sales else "Every cash sale is assigned to a drawer included in this close."),
            _row("employees_clocked_out", "All employee shifts are closed", not open_entries, len(open_entries),
                 f"{len(open_entries)} employee shift(s) remain open." if open_entries else "No employee is still clocked in."),
            _row("breaks_ended", "All breaks are ended", not open_breaks, len(open_breaks),
                 f"{len(open_breaks)} break(s) remain open." if open_breaks else "No active breaks remain."),
            _row("card_settled", "Every card sale has an approved processor reference; online payments are also verified", not unsettled_cards, len(unsettled_cards),
                  "Unsettled external payments: " + ", ".join(f"#{x.id}" for x in unsettled_cards) if unsettled_cards else "All card and online payments have approval/reference records."),
            _row("time_requests", "Pending time-clock corrections reviewed", not pending_time, len(pending_time),
                 f"{len(pending_time)} punch correction request(s) remain pending." if pending_time else "No pending punch corrections.", "WARNING"),
            _row("critical_alerts", "Critical aquarium/store alerts reviewed", critical_alerts == 0, critical_alerts,
                 f"{critical_alerts} unacknowledged critical alert(s)." if critical_alerts else "No unacknowledged critical alerts.", "WARNING"),
            _row("maintenance", "Overdue maintenance reviewed", overdue_maintenance == 0, overdue_maintenance,
                 f"{overdue_maintenance} overdue maintenance work order(s)." if overdue_maintenance else "No overdue maintenance work orders.", "WARNING"),
            _row("orders", "Open orders/deposits reviewed", open_orders == 0, open_orders,
                 f"{open_orders} open order/deposit record(s)." if open_orders else "No open special orders/deposits.", "WARNING"),
              _row("safe_cash_count", "Operating Safe Cash counted for close", safe_count_ready,
                  0 if safe_count_ready else 1,
                  ("Safe Cash changed after the latest count; count it again before closing." if safe_count_stale else f"Safe Cash counted ${safe_counted:,.2f}; expected ${safe_expected:,.2f}; variance ${safe_variance:+,.2f}." if latest_safe_count else
                  ("Safe Cash fund is not initialized." if not safe_initialized and abs(safe_expected)<0.005 else f"Safe Cash expected balance is ${safe_expected:,.2f}; perform a Safe Cash count before closing."))),
            _row("deposit_custody", "Pending deposit custody reviewed", deposit_custody < 0.005,
                 1 if deposit_custody >= 0.005 else 0,
                 f"${deposit_custody:,.2f} remains in deposit custody awaiting bank deposit." if deposit_custody >= 0.005 else "No pending deposit drops remain in custody.", "WARNING"),
        ]

        drawer_rows = []
        for d in drawers:
            link = terminal_links.get(d.id)
            drawer_rows.append({
                "cash_session_id": d.id,
                "node_id": str(getattr(link, "node_id", "") or ""),
                "node_name": str(getattr(link, "node_name", "") or "") or "Unassigned / Legacy Drawer",
                "employee_id": d.employee_id,
                "opened_at": d.opened_at,
                "closed_at": d.closed_at,
                "opening": float(d.opening or 0),
                "expected": float(d.expected or 0),
                "counted": float(d.closing or 0),
                "variance": float(d.variance or 0),
                "tender_variance": float(tender_by_drawer.get(d.id, 0)),
                "safe_drop_total": float(drawer_metric_map.get(d.id, {}).get("drop_total", 0)),
                "drawer_movement_total": float(drawer_metric_map.get(d.id, {}).get("movement_total", 0)),
                "safe_cash_loan_total": float(drawer_metric_map.get(d.id, {}).get("safe_cash_loan_total", 0)),
                "safe_cash_return_total": float(drawer_metric_map.get(d.id, {}).get("safe_cash_return_total", 0)),
                "cash_refund_total": float(drawer_metric_map.get(d.id, {}).get("cash_refund_total", 0) + drawer_metric_map.get(d.id, {}).get("legacy_cash_refunds", 0)),
                "status": str(d.status or ""),
                "reconciled": bool(str(d.status or "").upper() == "CLOSED" and d.closed_at is not None and d.closing is not None and d.expected is not None and d.variance is not None),
            })

    blockers = [x for x in checks if x["severity"] == "BLOCKER" and not x["passed"]]
    warnings = [x for x in checks if x["severity"] == "WARNING" and not x["passed"]]
    return {
        "business_date": business_date_str,
        "store_revision": store_revision,
        "start": start,
        "end": end,
        "checks": checks,
        "blockers": blockers,
        "warnings": warnings,
        "can_close": not blockers,
        "drawers": drawer_rows,
        "closed_drawer_count": sum(1 for x in drawer_rows if str(x["status"]).upper() == "CLOSED"),
        "reconciled_drawer_count": sum(1 for x in drawer_rows if x["reconciled"]),
        "expected_cash": sum(x["expected"] for x in drawer_rows if x["reconciled"]),
        "counted_cash": sum(x["counted"] for x in drawer_rows if x["reconciled"]),
        "drawer_variance": sum(x["variance"] for x in drawer_rows if x["reconciled"]),
        "tender_variance": sum(x["tender_variance"] for x in drawer_rows),
        "safe_drop_total": sum(x["safe_drop_total"] for x in drawer_rows),
        "safe_cash_expected": safe_expected,
        "safe_cash_counted": safe_counted,
        "safe_cash_variance": safe_variance,
        "safe_cash_count_id": latest_safe_count.id if latest_safe_count else None,
        "deposit_custody_total": deposit_custody,
        "pending_time_requests": len(pending_time),
        "unsettled_card_payments": len(unsettled_cards),
        "unassigned_cash_sales": len(unassigned_cash_sales),
        "open_breaks": len(open_breaks),
        "open_orders": int(open_orders),
        "critical_alerts": int(critical_alerts),
        "overdue_maintenance": int(overdue_maintenance),
        "open_shifts": len(open_entries),
    }


def readiness_json(readiness: dict) -> str:
    """Serialize the immutable non-datetime readiness snapshot for an EOD row."""
    payload = {
        "business_date": readiness.get("business_date"),
        "store_revision": readiness.get("store_revision", 0),
        "checks": readiness.get("checks") or [],
        "blocker_count": len(readiness.get("blockers") or []),
        "warning_count": len(readiness.get("warnings") or []),
        "expected_cash": readiness.get("expected_cash", 0),
        "counted_cash": readiness.get("counted_cash", 0),
        "drawer_variance": readiness.get("drawer_variance", 0),
        "tender_variance": readiness.get("tender_variance", 0),
        "safe_drop_total": readiness.get("safe_drop_total", 0),
        "safe_cash_expected": readiness.get("safe_cash_expected", 0),
        "safe_cash_counted": readiness.get("safe_cash_counted", 0),
        "safe_cash_variance": readiness.get("safe_cash_variance", 0),
        "deposit_custody_total": readiness.get("deposit_custody_total", 0),
    }
    return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
