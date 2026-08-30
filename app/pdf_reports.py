"""Branded PDF exports for DPN Aqua Labs / DPN Technology.

Only operational data already stored in the application is rendered. The module
never fabricates demo values and never modifies the database while exporting.
"""
from __future__ import annotations

from collections import defaultdict
import json
from datetime import datetime, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether,
)

from .db import (
    BankDeposit, BreakEntry, CashDrawerMovement, CashSession, CashSessionTerminal, CashTenderAudit, CashSafeDrop, Employee, EndOfDay, EndOfDayDetail, EndOfDayDrawerSnapshot,
    MaintenanceWorkOrder, PaymentRecord, Product, Return, SafeCashCount, SafeCashTransaction, Sale, SaleItem, Session, TimeEntry,
)

PUBLISHER = "DPN Technology"
PURPLE = colors.HexColor("#7C3AED")
PURPLE_DARK = colors.HexColor("#4C1D95")
INK = colors.HexColor("#111118")
MUTED = colors.HexColor("#666675")
LIGHT = colors.HexColor("#F5F3FF")
BORDER = colors.HexColor("#D8D4E5")
RED = colors.HexColor("#B91C1C")
GREEN = colors.HexColor("#166534")


def _money(value) -> str:
    return f"${float(value or 0):,.2f}"




def _unpaid_break_hours(breaks, stop: datetime) -> float:
    """Return only unpaid/meal break time. Paid Break/Training/Meeting stay paid."""
    paid={"PAID BREAK","TRAINING","MEETING"}
    total=0.0
    for b in breaks:
        if str(getattr(b,"break_type","") or "").strip().upper() in paid:
            continue
        total += max(0.0, ((getattr(b,"ended_at",None) or stop)-b.started_at).total_seconds()/3600.0)
    return total


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="DPNTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=PURPLE_DARK, spaceAfter=4))
    styles.add(ParagraphStyle(name="DPNSub", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=12, textColor=MUTED, spaceAfter=10))
    styles.add(ParagraphStyle(name="DPNH2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=PURPLE_DARK, spaceBefore=10, spaceAfter=6))
    styles.add(ParagraphStyle(name="DPNBody", parent=styles["BodyText"], fontName="Helvetica", fontSize=9, leading=12, textColor=INK))
    styles.add(ParagraphStyle(name="DPNRight", parent=styles["BodyText"], fontName="Helvetica", fontSize=8, leading=10, alignment=TA_RIGHT, textColor=INK))
    return styles


def _doc(path, title, landscape_mode=False):
    pagesize = landscape(letter) if landscape_mode else letter
    return SimpleDocTemplate(
        str(path), pagesize=pagesize,
        rightMargin=0.45*inch, leftMargin=0.45*inch,
        topMargin=0.55*inch, bottomMargin=0.55*inch,
        title=title, author=PUBLISHER, creator=PUBLISHER, subject="DPN Aqua Labs operational report",
    )


def _header(title, subtitle, styles):
    return [
        Paragraph("DPN AQUA LABS", styles["DPNTitle"]),
        Paragraph(f"{title}<br/><font size='8'>Published by {PUBLISHER} | {subtitle}</font>", styles["DPNSub"]),
    ]


def _table(rows, widths=None, header=True, font_size=7.5):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    style = [
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), font_size),
        ("LEADING", (0,0), (-1,-1), font_size+2),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("GRID", (0,0), (-1,-1), 0.35, BORDER),
        ("ROWBACKGROUNDS", (0,1 if header else 0), (-1,-1), [colors.white, LIGHT]),
        ("LEFTPADDING", (0,0), (-1,-1), 5),
        ("RIGHTPADDING", (0,0), (-1,-1), 5),
        ("TOPPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]
    if header:
        style += [
            ("BACKGROUND", (0,0), (-1,0), PURPLE_DARK),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ]
    t.setStyle(TableStyle(style))
    return t


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setAuthor(PUBLISHER); canvas.setCreator(PUBLISHER); canvas.setTitle(doc.title or "DPN Aqua Labs Report")
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 0.3*inch, f"{PUBLISHER} - DPN Aqua Labs")
    canvas.drawRightString(doc.pagesize[0]-doc.rightMargin, 0.3*inch, f"Page {doc.page}")
    canvas.restoreState()


def export_store_operations_pdf(path, start: datetime, end: datetime, period_label: str, generated_by: str = "") -> str:
    """Export an executive Store Operations PDF for the selected reporting period."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles(); story = _header("STORE OPERATIONS REPORT", f"{period_label} | Generated {datetime.now():%Y-%m-%d %H:%M} | {generated_by or 'System'}", styles)
    with Session() as s:
        sales = s.query(Sale).filter(Sale.created_at >= start, Sale.created_at < end, Sale.status == "COMPLETED").all()
        returns = s.query(Return).filter(Return.created_at >= start, Return.created_at < end).all()
        sale_ids = [x.id for x in sales]
        items = s.query(SaleItem).filter(SaleItem.sale_id.in_(sale_ids)).all() if sale_ids else []
        products = {p.id:p for p in s.query(Product).all()}
        employees = {e.id:e for e in s.query(Employee).all()}
        cash_audits = s.query(CashTenderAudit).filter(CashTenderAudit.created_at >= start, CashTenderAudit.created_at < end).all()
        safe_drops = s.query(CashSafeDrop).filter(CashSafeDrop.created_at >= start, CashSafeDrop.created_at < end).order_by(CashSafeDrop.created_at).all()
        safe_cash_tx = s.query(SafeCashTransaction).filter(SafeCashTransaction.created_at >= start, SafeCashTransaction.created_at < end).order_by(SafeCashTransaction.created_at).all()
        safe_counts = s.query(SafeCashCount).filter(SafeCashCount.created_at >= start, SafeCashCount.created_at < end).order_by(SafeCashCount.created_at).all()
        bank_deposits = s.query(BankDeposit).filter(BankDeposit.created_at >= start, BankDeposit.created_at < end).order_by(BankDeposit.created_at).all()
        drawers = s.query(CashSession).filter(CashSession.opened_at >= start, CashSession.opened_at < end).all()
        drawer_ids=[x.id for x in drawers]
        drawer_links={x.cash_session_id:x for x in (s.query(CashSessionTerminal).filter(CashSessionTerminal.cash_session_id.in_(drawer_ids)).all() if drawer_ids else [])}
        drawer_tender=defaultdict(float)
        for x in cash_audits:
            if x.cash_session_id: drawer_tender[x.cash_session_id]+=float(x.variance or 0)
        time_entries = s.query(TimeEntry).filter(TimeEntry.clock_in >= start, TimeEntry.clock_in < end).all()
        work_orders = s.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.created_at < end).all()
        closeouts=s.query(EndOfDay).filter(EndOfDay.closed_at>=start,EndOfDay.closed_at<end).order_by(EndOfDay.closed_at).all()
        close_details={x.end_of_day_id:x for x in (s.query(EndOfDayDetail).filter(EndOfDayDetail.end_of_day_id.in_([c.id for c in closeouts])).all() if closeouts else [])}

        gross = sum(x.total for x in sales); refunds = sum(x.amount for x in returns)
        subtotal = sum(x.subtotal for x in sales); discounts = sum(x.discount for x in sales); tax = sum(x.tax for x in sales)
        units = sum(x.quantity for x in items)
        cost = sum((products.get(i.product_id).cost if products.get(i.product_id) else 0) * i.quantity for i in items)
        profit = subtotal - discounts - cost
        tender_var = sum(x.variance for x in cash_audits)
        drawer_var = sum((x.variance or 0) for x in drawers if x.status == "CLOSED")
        safe_drop_total = sum(float(x.amount or 0) for x in safe_drops if x.status != "VOID")
        safe_cash_change = sum(float(x.amount or 0) for x in safe_cash_tx if x.status == "POSTED")
        safe_cash_latest = safe_counts[-1] if safe_counts else None
        bank_deposit_total = sum(float(x.amount or 0) for x in bank_deposits if x.status == "DEPOSITED")
        completed_wo = sum(1 for w in work_orders if w.status == "COMPLETED" and w.completed_at and start <= w.completed_at < end)
        open_wo = sum(1 for w in work_orders if w.status in {"OPEN","ASSIGNED","IN PROGRESS","OVERDUE"})

        story += [Paragraph("Executive Summary", styles["DPNH2"])]
        summary = [
            ["Completed Sales", "Refunds", "Net Revenue", "Transactions", "Units", "Est. Gross Profit"],
            [_money(gross), _money(refunds), _money(gross-refunds), str(len(sales)), str(units), _money(profit)],
            ["Subtotal", "Discounts", "Tax Collected", "Tender +/-", "Drawer +/-", "Maintenance"],
            [_money(subtotal), _money(discounts), _money(tax), _money(tender_var), _money(drawer_var), f"{completed_wo} completed / {open_wo} open"],
            ["Deposit Drops", "Safe Cash Net Change", "Safe Cash Counted", "Safe Cash +/-", "Bank Deposits", ""],
            [_money(safe_drop_total), _money(safe_cash_change), _money(safe_cash_latest.counted if safe_cash_latest else 0), _money(safe_cash_latest.variance if safe_cash_latest else 0), _money(bank_deposit_total), ""],
        ]
        story += [_table(summary, header=False, font_size=8.5), Spacer(1, 8)]

        payment = defaultdict(lambda:[0,0.0])
        for x in sales:
            payment[str(x.payment_method or "Unknown")][0] += 1; payment[str(x.payment_method or "Unknown")][1] += x.total
        story += [Paragraph("Payment Mix", styles["DPNH2"]), _table([["Payment Method","Transactions","Revenue","Share"]] + [[k,v[0],_money(v[1]),f"{(v[1]/gross*100 if gross else 0):.1f}%"] for k,v in sorted(payment.items())], [2.0*inch,1.0*inch,1.2*inch,0.8*inch])]

        drawer_rows=[["Drawer","Terminal","Opened","Closed","Expected","Counted","Drawer +/-","Tender +/-","Status"]]
        for x in drawers:
            link=drawer_links.get(x.id)
            drawer_rows.append([f"#{x.id}",getattr(link,"node_name","") or "Legacy/Unassigned",x.opened_at.strftime("%Y-%m-%d %H:%M"),x.closed_at.strftime("%Y-%m-%d %H:%M") if x.closed_at else "OPEN",_money(x.expected or 0),_money(x.closing or 0),_money(x.variance or 0),_money(drawer_tender.get(x.id,0)),x.status])
        story += [Paragraph("Drawer Reconciliation",styles["DPNH2"]),_table(drawer_rows,[0.45*inch,1.15*inch,1.0*inch,1.0*inch,0.8*inch,0.8*inch,0.8*inch,0.8*inch,0.75*inch],font_size=6.6)]


        if safe_drops:
            drop_rows=[["Drop","Time","Drawer","Employee","Amount","Bag","Reason","Status"]]
            for x in safe_drops:
                emp=employees.get(x.employee_id) if x.employee_id else None
                drop_rows.append([f"#{x.id}",x.created_at.strftime("%Y-%m-%d %H:%M"),f"#{x.cash_session_id}",emp.name if emp else "System",_money(x.amount),x.bag_id or "-",x.reason,x.status])
            story += [Paragraph("Deposit Drop Custody",styles["DPNH2"]),_table(drop_rows,[0.45*inch,1.0*inch,0.55*inch,1.1*inch,0.8*inch,0.8*inch,1.55*inch,0.65*inch],font_size=6.3)]
        if safe_cash_tx:
            data=[["Tx","Time","Type","Amount","Drawer","Employee","Reference","Status"]]
            for x in safe_cash_tx:
                emp=employees.get(x.employee_id) if x.employee_id else None
                data.append([f"#{x.id}",x.created_at.strftime("%Y-%m-%d %H:%M"),x.transaction_type,_money(x.amount),f"#{x.cash_session_id}" if x.cash_session_id else "-",emp.name if emp else "System",x.reference,x.status])
            story += [Paragraph("Operating Safe Cash Ledger",styles["DPNH2"]),_table(data,[0.45*inch,1.0*inch,1.0*inch,0.75*inch,0.55*inch,1.0*inch,1.3*inch,0.65*inch],font_size=6.2)]

        eod_rows=[["EOD","Business Date","Manager","Drawers","Tender +/-","Drawer +/-","Warnings","Report State"]]
        for x in closeouts:
            d=close_details.get(x.id);mgr=employees.get(x.employee_id);eod_rows.append([f"#{x.id}",x.business_date,mgr.name if mgr else "System",f"{getattr(d,'reconciled_drawer_count',0)}/{getattr(d,'closed_drawer_count',0)}" if d else "Legacy",_money(getattr(d,'tender_variance',0)),_money(getattr(d,'drawer_variance',x.variance)),str(getattr(d,'warning_count',0)),getattr(d,'status','LEGACY') if d else "LEGACY"])
        story += [Paragraph("End of Day Integrity",styles["DPNH2"]),_table(eod_rows,[0.45*inch,0.85*inch,1.25*inch,0.65*inch,0.85*inch,0.85*inch,0.6*inch,1.55*inch],font_size=6.6)]

        product_stats = defaultdict(lambda:[0,0.0,0.0])
        for i in items:
            p=products.get(i.product_id); name=p.name if p else f"Product #{i.product_id}"; rec=product_stats[name]
            rec[0]+=i.quantity; rec[1]+=i.unit_price*i.quantity; rec[2]+=(p.cost if p else 0)*i.quantity
        top = sorted(product_stats.items(), key=lambda kv:kv[1][1], reverse=True)[:30]
        if top:
            story += [KeepTogether([Paragraph("Top Products", styles["DPNH2"]), _table([["Product","Units","Revenue","Est. Cost","Est. Gross Profit"]] + [[n,v[0],_money(v[1]),_money(v[2]),_money(v[1]-v[2])] for n,v in top], [2.7*inch,0.55*inch,0.9*inch,0.9*inch,1.1*inch])])]
        else:
            story += [KeepTogether([Paragraph("Top Products", styles["DPNH2"]), Paragraph("No item-level product activity was recorded in this reporting period.", styles["DPNBody"])])]

        staff_sales = defaultdict(lambda:[0,0.0])
        for sale in sales:
            staff_sales[sale.employee_id][0]+=1; staff_sales[sale.employee_id][1]+=sale.total
        story += [Paragraph("Team Sales Performance", styles["DPNH2"]), _table([["Employee","Role","Transactions","Revenue"]] + [[employees.get(eid).name if employees.get(eid) else "System", employees.get(eid).role if employees.get(eid) else "-", rec[0], _money(rec[1])] for eid,rec in sorted(staff_sales.items(), key=lambda kv:kv[1][1], reverse=True)], [2.2*inch,1.4*inch,0.9*inch,1.2*inch])]

        time_by_emp = defaultdict(lambda:[0.0,0.0])
        for te in time_entries:
            stop = te.clock_out or min(end, datetime.now()); gross_h=max(0,(stop-te.clock_in).total_seconds()/3600)
            breaks=s.query(BreakEntry).filter_by(time_entry_id=te.id).all(); break_h=_unpaid_break_hours(breaks,stop)
            time_by_emp[te.employee_id][0]+=gross_h; time_by_emp[te.employee_id][1]+=break_h
        if time_by_emp:
            workforce_table = _table([["Employee","Gross Hours","Unpaid Break","Net Hours"]] + [[employees.get(eid).name if employees.get(eid) else f"Employee #{eid}",f"{v[0]:.2f}",f"{v[1]:.2f}",f"{max(0,v[0]-v[1]):.2f}"] for eid,v in sorted(time_by_emp.items(), key=lambda kv:kv[1][0], reverse=True)], [2.4*inch,1.0*inch,1.0*inch,1.0*inch])
            story += [KeepTogether([Paragraph("Workforce Hours", styles["DPNH2"]), workforce_table])]

    doc = _doc(path, "DPN Aqua Labs Store Operations Report", landscape_mode=True)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return str(path)


def export_end_of_day_pdf(path, closeout_id: int) -> str:
    """Export the immutable final closeout report for one posted business day."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); styles=_styles()
    with Session() as s:
        eod=s.get(EndOfDay,int(closeout_id))
        if not eod: raise ValueError("End-of-day closeout not found")
        detail=s.query(EndOfDayDetail).filter_by(end_of_day_id=eod.id).first()
        emp=s.get(Employee,eod.employee_id) if eod.employee_id else None
        start=datetime.fromisoformat(eod.business_date); end=start+timedelta(days=1)
        sales=s.query(Sale).filter(Sale.created_at>=start,Sale.created_at<end,Sale.status=="COMPLETED").order_by(Sale.created_at).all()
        sale_ids=[x.id for x in sales]
        payments={x.sale_id:x for x in (s.query(PaymentRecord).filter(PaymentRecord.sale_id.in_(sale_ids)).all() if sale_ids else [])}
        drawer_rows=s.query(EndOfDayDrawerSnapshot).filter_by(end_of_day_id=eod.id).order_by(EndOfDayDrawerSnapshot.cash_session_id).all()
        session_ids=[x.cash_session_id for x in drawer_rows]
        safe_drops=s.query(CashSafeDrop).filter(CashSafeDrop.cash_session_id.in_(session_ids)).order_by(CashSafeDrop.created_at).all() if session_ids else []
        employees={e.id:e for e in s.query(Employee).all()}
        report_state=getattr(detail,"status","") if detail else "LEGACY CLOSEOUT"
        story=_header("FINAL END OF DAY CLOSEOUT", f"Business date {eod.business_date} | Closed {eod.closed_at:%Y-%m-%d %H:%M} | Manager: {emp.name if emp else 'System'} | {report_state}",styles)
        metrics=[
            ["Gross Sales","Refunds","Cash","Card","Expected Cash","Counted Cash","Drawer +/-"],
            [_money(eod.gross_sales),_money(eod.refunds),_money(eod.cash_sales),_money(eod.card_sales),_money(eod.expected_cash),_money(eod.counted_cash),_money(eod.variance)],
        ]
        story += [Paragraph("Closeout Summary",styles["DPNH2"]),_table(metrics,header=False,font_size=8)]
        if detail:
            rows=[
                ["Transactions","Units Sold","Subtotal","Discounts","Tax","Est. Gross Profit","Tender +/-"],
                [detail.transaction_count,detail.units_sold,_money(detail.subtotal),_money(detail.discounts),_money(detail.tax_collected),_money(detail.gross_profit_estimate),_money(detail.tender_variance)],
                ["Deposit Drops","Safe Cash Expected","Safe Cash Counted","Safe Cash +/-","Deposit Custody","",""],
                [_money(getattr(detail,"safe_drop_total",0)),_money(getattr(detail,"safe_cash_expected",0)),_money(getattr(detail,"safe_cash_counted",0)),_money(getattr(detail,"safe_cash_variance",0)),_money(getattr(detail,"deposit_custody_total",0)),"",""],
                ["Drawers Closed","Drawers Reconciled","Warnings","Open Orders","Open Work Orders","Critical Alerts","Clocked In"],
                [detail.closed_drawer_count,detail.reconciled_drawer_count,detail.warning_count,detail.open_orders,detail.open_work_orders,detail.critical_alerts,detail.clocked_in_employees],
            ]
            story += [Spacer(1,8),_table(rows,header=False,font_size=7.5)]

            try: readiness=json.loads(detail.readiness_json or "{}")
            except Exception: readiness={}
            checks=readiness.get("checks") or []
            if checks:
                data=[["Requirement","Type","Result","Count","Detail"]]
                for x in checks:
                    result="PASS" if x.get("passed") else ("BLOCKED" if x.get("severity")=="BLOCKER" else "WARNING")
                    data.append([x.get("label",""),x.get("severity",""),result,x.get("count",0),x.get("detail","")])
                story += [Paragraph("Close Readiness Snapshot",styles["DPNH2"]),_table(data,[2.2*inch,0.7*inch,0.65*inch,0.45*inch,3.6*inch],font_size=6.5)]

        if drawer_rows:
            data=[["Drawer","Terminal","Employee","Opened","Closed","Opening","Expected","Counted","Drawer +/-","Tender +/-"]]
            for x in drawer_rows:
                owner=employees.get(x.employee_id)
                data.append([f"#{x.cash_session_id}",x.node_name or x.node_id or "Unassigned",owner.name if owner else "System",x.opened_at.strftime("%Y-%m-%d %H:%M"),x.closed_at.strftime("%Y-%m-%d %H:%M") if x.closed_at else "-",_money(x.opening),_money(x.expected),_money(x.counted),_money(x.variance),_money(x.tender_variance)])
            story += [Paragraph("Immutable Drawer Reconciliation",styles["DPNH2"]),_table(data,[0.45*inch,1.2*inch,1.1*inch,0.95*inch,0.95*inch,0.7*inch,0.7*inch,0.7*inch,0.7*inch,0.7*inch],font_size=6.1)]


        if safe_drops:
            data=[["Drop","Time","Drawer","Employee","Amount","Bag","Reason","Status"]]
            for x in safe_drops:
                owner=employees.get(x.employee_id) if x.employee_id else None
                data.append([f"#{x.id}",x.created_at.strftime("%H:%M:%S"),f"#{x.cash_session_id}",owner.name if owner else "System",_money(x.amount),x.bag_id or "-",x.reason,x.status])
            story += [Paragraph("Deposit Drop Reconciliation",styles["DPNH2"]),_table(data,[0.45*inch,0.7*inch,0.55*inch,1.0*inch,0.75*inch,0.8*inch,1.55*inch,0.65*inch],font_size=6.2)]

        card_sales=[x for x in sales if str(x.payment_method or "").lower()=="card"]
        if card_sales:
            data=[["Sale","Time","Amount","Provider","Status","External Transaction","Auth Code"]]
            for x in card_sales:
                rec=payments.get(x.id)
                data.append([f"#{x.id}",x.created_at.strftime("%H:%M:%S"),_money(x.total),rec.provider if rec else "MISSING",rec.status if rec else "MISSING",rec.external_id if rec else "-",rec.auth_code if rec else "-"])
            story += [KeepTogether([Paragraph("Card Settlement / Authorization References",styles["DPNH2"]),_table(data,[0.55*inch,0.7*inch,0.7*inch,1.25*inch,0.8*inch,2.0*inch,0.9*inch],font_size=6.4)])]

        if eod.notes:
            story += [Paragraph("Manager Notes",styles["DPNH2"]),Paragraph(str(eod.notes).replace("\n","<br/>"),styles["DPNBody"])]
        story += [Paragraph("Transaction Detail",styles["DPNH2"]),_table([["Sale","Time","Payment","Subtotal","Discount","Tax","Total"]]+[[f"#{x.id}",x.created_at.strftime("%H:%M:%S"),x.payment_method,_money(x.subtotal),_money(x.discount),_money(x.tax),_money(x.total)] for x in sales], [0.55*inch,0.7*inch,0.9*inch,0.85*inch,0.75*inch,0.7*inch,0.85*inch],font_size=7)]
    doc=_doc(path,"DPN Aqua Labs Final End of Day Closeout",landscape_mode=True)
    doc.build(story,onFirstPage=_footer,onLaterPages=_footer); return str(path)

def export_maintenance_pdf(path, start: datetime | None = None, end: datetime | None = None, status: str = "All", tank_name: str = "All", generated_by: str = "") -> str:
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); styles=_styles(); now=datetime.now()
    start=start or datetime(2000,1,1); end=end or (now+timedelta(days=3650))
    with Session() as s:
        q=s.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.created_at < end)
        rows=q.order_by(MaintenanceWorkOrder.due_at.desc()).all()
        if status and status!="All": rows=[x for x in rows if x.status==status]
        if tank_name and tank_name!="All": rows=[x for x in rows if (x.tank_name or x.asset_name)==tank_name]
        rows=[x for x in rows if (x.completed_at or x.due_at or x.created_at)>=start]
        employees={e.id:e for e in s.query(Employee).all()}
    completed=sum(1 for x in rows if x.status=="COMPLETED"); overdue=sum(1 for x in rows if x.status in {"OPEN","ASSIGNED","IN PROGRESS"} and x.due_at<now); open_count=sum(1 for x in rows if x.status in {"OPEN","ASSIGNED","IN PROGRESS","OVERDUE"})
    story=_header("MAINTENANCE WORK ORDER HISTORY",f"Generated {now:%Y-%m-%d %H:%M} | {generated_by or 'System'}",styles)
    story += [Paragraph("Summary",styles["DPNH2"]),_table([["Records","Completed","Open","Currently Overdue"],[len(rows),completed,open_count,overdue]],header=False,font_size=9)]
    data=[["WO","Asset/Tank","Task","Frequency","Priority","Due","Status","Assigned","Completed","Completed By"]]
    for x in rows:
        ass=employees.get(x.assigned_employee_id); done=employees.get(x.completed_by_id)
        data.append([f"#{x.id}",x.tank_name or x.asset_name or "Store",x.title,x.frequency,x.priority,x.due_at.strftime("%Y-%m-%d %H:%M") if x.due_at else "-",x.status,ass.name if ass else "-",x.completed_at.strftime("%Y-%m-%d %H:%M") if x.completed_at else "-",done.name if done else "-"])
    story += [Paragraph("Work Orders",styles["DPNH2"]),_table(data,[0.45*inch,1.05*inch,2.0*inch,0.65*inch,0.55*inch,0.9*inch,1.1*inch,1.0*inch,1.0*inch,1.0*inch],font_size=6.4)]
    # Completion notes on a separate readable section.
    details=[]
    for x in rows:
        text=(x.completion_notes or x.notes or "").strip()
        if text:
            details.append(KeepTogether([Paragraph(f"WO #{x.id} - {x.title}",styles["DPNH2"]),Paragraph(text.replace("\n","<br/>"),styles["DPNBody"])]))
    if details: story += [PageBreak(),Paragraph("Service Notes",styles["DPNH2"])] + details
    doc=_doc(path,"DPN Aqua Labs Maintenance Work Order History",landscape_mode=True)
    doc.build(story,onFirstPage=_footer,onLaterPages=_footer); return str(path)


def export_time_clock_pdf(path, start: datetime, end: datetime, generated_by: str = "") -> str:
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);styles=_styles()
    with Session() as s:
        entries=s.query(TimeEntry).filter(TimeEntry.clock_in>=start,TimeEntry.clock_in<end).order_by(TimeEntry.clock_in).all(); employees={e.id:e for e in s.query(Employee).all()}
        rows=[["Employee","Clock In","Clock Out","Gross","Break","Net","Status","Source"]]
        totals=defaultdict(float)
        for te in entries:
            stop=te.clock_out or min(end,datetime.now()); gross=max(0,(stop-te.clock_in).total_seconds()/3600); breaks=s.query(BreakEntry).filter_by(time_entry_id=te.id).all(); br=_unpaid_break_hours(breaks,stop); net=max(0,gross-br); totals[te.employee_id]+=net; emp=employees.get(te.employee_id)
            rows.append([emp.name if emp else f"Employee #{te.employee_id}",te.clock_in.strftime("%Y-%m-%d %H:%M"),te.clock_out.strftime("%Y-%m-%d %H:%M") if te.clock_out else "OPEN",f"{gross:.2f}",f"{br:.2f}",f"{net:.2f}",te.status,te.source or "-"])
    story=_header("TIME CLOCK REPORT",f"{start:%Y-%m-%d} through {(end-timedelta(seconds=1)):%Y-%m-%d} | {generated_by or 'System'}",styles)
    story += [Paragraph("Employee Totals",styles["DPNH2"]),_table([["Employee","Net Hours"]]+[[employees.get(eid).name if employees.get(eid) else str(eid),f"{hrs:.2f}"] for eid,hrs in sorted(totals.items(),key=lambda kv:kv[1],reverse=True)],[3.0*inch,1.0*inch]),Paragraph("Time Entries",styles["DPNH2"]),_table(rows,[1.5*inch,1.15*inch,1.15*inch,0.55*inch,0.55*inch,0.55*inch,0.65*inch,0.7*inch],font_size=6.8)]
    doc=_doc(path,"DPN Aqua Labs Time Clock Report",landscape_mode=True);doc.build(story,onFirstPage=_footer,onLaterPages=_footer);return str(path)
