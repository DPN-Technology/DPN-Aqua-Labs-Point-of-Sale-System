"""DPN Aqua Labs v2.11.1 - enterprise Store Ops, maintenance and aquarium admin.

This final UI layer replaces the older time-clock/EOD/report/maintenance pages
with production workflows while preserving the stable POS, Store Hub and remote
terminal command infrastructure underneath.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from sqlalchemy import text
from PySide6.QtCore import Qt, QDate, QDateTime, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDateTimeEdit, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QSplitter,
    QTabWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from .config import load as load_config
from .db import (
    Alert, Audit, BreakEntry, CashSession, CashSessionTerminal, CashTenderAudit, Device, Employee,
    EmployeeShift, EndOfDay, EndOfDayPostClaim, EndOfDayDetail, EndOfDayDrawerSnapshot, Livestock, MaintenanceSchedule, StoreRevision,
    MaintenanceWorkOrder, Product, Reading, Return, Sale, SaleItem, Session, DATABASE_MODE,
    SpecialOrder, Tank, Threshold, TimeClockRequest, TimeEntry,
)
from .modern_ui import _dialog_shell
from .maintenance_scheduler import reconcile_maintenance, retire_tank_maintenance
from .end_of_day import build_readiness, readiness_json
from .retail import canonical_tender
from .pdf_reports import (
    export_end_of_day_pdf, export_maintenance_pdf, export_store_operations_pdf,
    export_time_clock_pdf,
)

_LOG=logging.getLogger(__name__)
MANAGEMENT_ROLES={"Sales Lead","Inventory Manager","Aquatics Manager","Operations Manager","Store Manager","General Manager","Owner","Owner / Executive","Manager","Admin","Administrator"}
AQUARIUM_EDIT_ROLES=MANAGEMENT_ROLES|{"Aquarium Technician","Aquarium Systems Technician"}
OPEN_WO={"OPEN","ASSIGNED","IN PROGRESS","OVERDUE"}


def _manager(self): return str(getattr(getattr(self,"e",None),"role","")) in MANAGEMENT_ROLES
def _aquarium_editor(self): return str(getattr(getattr(self,"e",None),"role","")) in AQUARIUM_EDIT_ROLES
def _money(x): return f"${float(x or 0):,.2f}"
def _signed(x): return f"{float(x or 0):+,.2f}"
def _node_id():
    try:return str(load_config().get("network",{}).get("node_id") or "")
    except Exception:return ""

def _set(table,row,col,value,ident=None,color=None):
    item=table.item(row,col) or QTableWidgetItem();item.setText(str(value));item.setFlags(item.flags() & ~Qt.ItemIsEditable)
    if ident is not None and col==0:item.setData(Qt.UserRole,ident)
    if color:item.setForeground(QColor(color))
    if table.item(row,col) is None:table.setItem(row,col,item)
    return item

def _selected_id(table):
    if table is None:return None
    r=table.currentRow()
    if r<0:return None
    it=table.item(r,0)
    if not it:return None
    try:return int(it.data(Qt.UserRole) or it.text().lstrip("#"))
    except Exception:return None

def _hours_and_breaks(session, entry, now=None):
    now=now or datetime.now(); stop=entry.clock_out or now; gross=max(0,(stop-entry.clock_in).total_seconds()/3600)
    paid=unpaid=0.0
    for b in session.query(BreakEntry).filter_by(time_entry_id=entry.id).all():
        bend=b.ended_at or stop; hrs=max(0,(bend-b.started_at).total_seconds()/3600)
        if str(b.break_type or "").lower().startswith("paid") or "training" in str(b.break_type or "").lower() or "meeting" in str(b.break_type or "").lower():paid+=hrs
        else:unpaid+=hrs
    return gross,paid,unpaid,max(0,gross-unpaid)

# ---------------- TIME CLOCK ----------------
def time_clock_v2110(self):
    w,l=self.page_shell("Workforce Time & Attendance","Employee self-service clocking, paid/unpaid breaks, schedules, punch-correction requests and manager approvals")
    hero=QFrame();hero.setObjectName("card");h=QHBoxLayout(hero);left=QVBoxLayout();self.v2110_clock_state=QLabel("CHECKING SHIFT");self.v2110_clock_state.setStyleSheet("font-size:24px;font-weight:950");left.addWidget(self.v2110_clock_state);self.v2110_clock_elapsed=QLabel("00:00:00");self.v2110_clock_elapsed.setStyleSheet("font-size:30px;font-weight:900;color:#C4B5FD");left.addWidget(self.v2110_clock_elapsed);self.v2110_clock_detail=QLabel("Your active shift and break state will appear here.");self.v2110_clock_detail.setObjectName("subtitle");left.addWidget(self.v2110_clock_detail);h.addLayout(left,1)
    buttons=QGridLayout();
    for text,slot,r,c,obj in [
        ("Clock In",self.v2110_clock_in,0,0,"primary"),("Clock Out",self.v2110_clock_out,0,1,"danger"),
        ("Paid Break",lambda:self.v2110_start_break("Paid Break"),1,0,"secondary"),("Meal Break",lambda:self.v2110_start_break("Meal"),1,1,"secondary"),
        ("Training",lambda:self.v2110_start_break("Training"),2,0,"secondary"),("Meeting",lambda:self.v2110_start_break("Meeting"),2,1,"secondary"),
        ("End Break",self.v2110_end_break,3,0,"secondary"),("Add Shift Note",self.v2110_shift_note,3,1,"secondary"),
        ("Request Punch Fix",self.v2110_request_correction,4,0,"secondary"),
    ]:
        b=QPushButton(text);b.setObjectName(obj);b.clicked.connect(slot);buttons.addWidget(b,r,c)
    h.addLayout(buttons);l.addWidget(hero)
    cards=QHBoxLayout();
    for title,attr,sub in [("Today","v2110_today_hours","Net paid hours"),("7 Day","v2110_week_hours","Net hours"),("Overtime","v2110_ot_hours","Above 40 hours"),("Working Now","v2110_working","Team"),("On Break","v2110_breaking","Team")]:
        f,v=self.stat_card(title,"0",sub,title=="Today");setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget();
    my=QWidget();mv=QVBoxLayout(my);self.v2110_my_entries=self.modern_table(["ID","Clock In","Clock Out","Gross","Paid Break","Unpaid/Meal","Net","Status","Notes"]);mv.addWidget(self.v2110_my_entries);tabs.addTab(my,"My Time")
    sh=QWidget();sv=QVBoxLayout(sh);self.v2110_my_schedule=self.modern_table(["ID","Start","End","Role / Assignment","Location","Status","Notes"]);sv.addWidget(self.v2110_my_schedule);tabs.addTab(sh,"My Schedule")
    rq=QWidget();rv=QVBoxLayout(rq);self.v2110_my_requests=self.modern_table(["ID","Created","Type","Requested In","Requested Out","Status","Manager Notes"]);rv.addWidget(self.v2110_my_requests);tabs.addTab(rq,"My Requests")
    if _manager(self):
        team=QWidget();tv=QVBoxLayout(team);bar=QHBoxLayout();
        for text,slot in [("Add Time Entry",self.v24_add_time_entry),("Edit Time Entry",self.v24_edit_time_entry),("Add Scheduled Shift",self.v2110_add_shift),("Cancel Scheduled Shift",self.v2110_cancel_shift),("Export Time PDF",self.v2110_export_time_pdf)]:b=QPushButton(text);b.clicked.connect(slot);bar.addWidget(b)
        bar.addStretch();tv.addLayout(bar);self.v19_time_entries=self.modern_table(["ID","Employee","Clock In","Clock Out","Gross","Paid","Unpaid","Net","Status","Source / Notes"]);tv.addWidget(self.v19_time_entries);tabs.addTab(team,"Manager Time Review")
        corr=QWidget();cv=QVBoxLayout(corr);cb=QHBoxLayout();a=QPushButton("Approve Selected");a.setObjectName("primary");a.clicked.connect(lambda:self.v2110_resolve_correction(True));cb.addWidget(a);d=QPushButton("Deny Selected");d.clicked.connect(lambda:self.v2110_resolve_correction(False));cb.addWidget(d);cb.addStretch();cv.addLayout(cb);self.v2110_requests=self.modern_table(["ID","Employee","Created","Entry","Requested In","Requested Out","Reason","Status"]);cv.addWidget(self.v2110_requests);tabs.addTab(corr,"Punch Requests")
        sched=QWidget();qv=QVBoxLayout(sched);self.v2110_team_schedule=self.modern_table(["ID","Employee","Start","End","Assignment","Location","Status","Notes"]);qv.addWidget(self.v2110_team_schedule);tabs.addTab(sched,"Team Schedule")
    l.addWidget(tabs,1)
    self.v2110_clock_ui_timer=QTimer(self);self.v2110_clock_ui_timer.timeout.connect(lambda:self.v2110_refresh_time_clock(light=True) if getattr(self,"current_page","")=="Time Clock" else None);self.v2110_clock_ui_timer.start(1000)
    return w

def v2110_clock_in(self):
    with Session() as s:
        if s.query(TimeEntry).filter_by(employee_id=self.e.id,status="OPEN").first():QMessageBox.information(self,"Time Clock","You are already clocked in.");return
        s.add(TimeEntry(employee_id=self.e.id,clock_in=datetime.now(),status="OPEN",clock_in_node_id=_node_id(),source="EMPLOYEE"));s.add(Audit(employee_id=self.e.id,action="CLOCK_IN",details=f"Clocked in at terminal {_node_id() or 'unknown'}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_clock_out(self):
    with Session() as s:
        x=s.query(TimeEntry).filter_by(employee_id=self.e.id,status="OPEN").order_by(TimeEntry.id.desc()).first()
        if not x:QMessageBox.information(self,"Time Clock","You are not currently clocked in.");return
        now=datetime.now();active=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).all()
        if active and QMessageBox.question(self,"Clock Out","An active break is open. End it and clock out now?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        for b in active:b.ended_at=now
        x.clock_out=now;x.clock_out_node_id=_node_id();x.status="CLOSED";s.add(Audit(employee_id=self.e.id,action="CLOCK_OUT",details=f"Clocked out at terminal {_node_id() or 'unknown'}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_start_break(self,kind):
    with Session() as s:
        te=s.query(TimeEntry).filter_by(employee_id=self.e.id,status="OPEN").order_by(TimeEntry.id.desc()).first()
        if not te:QMessageBox.warning(self,"Break","Clock in before starting a break.");return
        if s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).first():QMessageBox.information(self,"Break","You already have an active break.");return
        s.add(BreakEntry(time_entry_id=te.id,employee_id=self.e.id,break_type=str(kind),started_at=datetime.now()));s.add(Audit(employee_id=self.e.id,action="BREAK_START",details=str(kind)));s.commit()
    self.v2110_refresh_time_clock()

def v2110_end_break(self):
    with Session() as s:
        b=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).order_by(BreakEntry.id.desc()).first()
        if not b:QMessageBox.information(self,"Break","You do not have an active break.");return
        b.ended_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="BREAK_END",details=f"{b.break_type} #{b.id}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_shift_note(self):
    note,ok=__import__('PySide6.QtWidgets',fromlist=['QInputDialog']).QInputDialog.getMultiLineText(self,"Shift Note","Add a note to your open time entry:")
    if not ok or not note.strip():return
    with Session() as s:
        te=s.query(TimeEntry).filter_by(employee_id=self.e.id,status="OPEN").order_by(TimeEntry.id.desc()).first()
        if not te:QMessageBox.information(self,"Shift Note","Clock in before adding a shift note.");return
        te.notes=((te.notes or "")+f"\n{datetime.now():%H:%M} {note.strip()}").strip();s.add(Audit(employee_id=self.e.id,action="SHIFT_NOTE",details=note.strip()));s.commit()
    self.v2110_refresh_time_clock()

def v2110_request_correction(self):
    with Session() as s:entries=s.query(TimeEntry).filter_by(employee_id=self.e.id).order_by(TimeEntry.clock_in.desc()).limit(30).all()
    if not entries:QMessageBox.information(self,"Punch Correction","No time entries are available yet.");return
    d,outer,f=_dialog_shell(self,"Request Punch Correction",620);sel=QComboBox();
    for x in entries:
        out=x.clock_out.strftime("%H:%M") if x.clock_out else "OPEN"
        sel.addItem(f"#{x.id} - {x.clock_in:%Y-%m-%d %H:%M} to {out}",x.id)
    cin=QDateTimeEdit(QDateTime(entries[0].clock_in));cin.setCalendarPopup(True);cout=QDateTimeEdit(QDateTime(entries[0].clock_out or entries[0].clock_in));cout.setCalendarPopup(True);reason=QTextEdit();reason.setMaximumHeight(100)
    def load_entry():
        x=next((z for z in entries if z.id==sel.currentData()),entries[0]);cin.setDateTime(QDateTime(x.clock_in));cout.setDateTime(QDateTime(x.clock_out or x.clock_in))
    sel.currentIndexChanged.connect(load_entry);f.addRow("Time Entry",sel);f.addRow("Requested Clock In",cin);f.addRow("Requested Clock Out",cout);f.addRow("Reason",reason);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);outer.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    if not reason.toPlainText().strip():QMessageBox.warning(self,"Punch Correction","A reason is required.");return
    with Session() as s:s.add(TimeClockRequest(employee_id=self.e.id,time_entry_id=sel.currentData(),requested_clock_in=cin.dateTime().toPython(),requested_clock_out=cout.dateTime().toPython(),reason=reason.toPlainText().strip(),status="PENDING"));s.add(Audit(employee_id=self.e.id,action="PUNCH_CORRECTION_REQUEST",details=f"Requested correction for entry #{sel.currentData()}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_resolve_correction(self,approved):
    if not _manager(self):return
    rid=_selected_id(getattr(self,"v2110_requests",None))
    if not rid:QMessageBox.information(self,"Punch Requests","Select a request first.");return
    notes,ok=__import__('PySide6.QtWidgets',fromlist=['QInputDialog']).QInputDialog.getMultiLineText(self,"Resolve Punch Request","Manager notes:")
    if not ok:return
    with Session() as s:
        req=s.get(TimeClockRequest,rid)
        if not req or req.status!="PENDING":QMessageBox.warning(self,"Punch Requests","That request is no longer pending.");return
        if approved:
            te=s.get(TimeEntry,req.time_entry_id) if req.time_entry_id else None
            if not te:te=TimeEntry(employee_id=req.employee_id,source="MANAGER_CORRECTION");s.add(te)
            te.clock_in=req.requested_clock_in or te.clock_in;te.clock_out=req.requested_clock_out;te.status="CLOSED" if te.clock_out else "OPEN";te.source="MANAGER_CORRECTION";te.notes=((te.notes or "")+f"\nApproved punch correction request #{rid}: {notes}").strip()
        req.status="APPROVED" if approved else "DENIED";req.manager_id=self.e.id;req.manager_notes=notes;req.resolved_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="PUNCH_CORRECTION_APPROVE" if approved else "PUNCH_CORRECTION_DENY",details=f"Request #{rid}: {notes}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_add_shift(self):
    if not _manager(self):return
    d,outer,f=_dialog_shell(self,"Add Scheduled Shift",620);emp=QComboBox();
    with Session() as s:
        for e in s.query(Employee).filter_by(active=True).order_by(Employee.name):emp.addItem(e.name,e.id)
    start=QDateTimeEdit(QDateTime.currentDateTime());start.setCalendarPopup(True);end=QDateTimeEdit(QDateTime.currentDateTime().addSecs(8*3600));end.setCalendarPopup(True);role=QLineEdit();loc=QLineEdit("Store");notes=QTextEdit();notes.setMaximumHeight(80)
    for lab,w in [("Employee",emp),("Start",start),("End",end),("Assignment",role),("Location",loc),("Notes",notes)]:f.addRow(lab,w)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);outer.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    if end.dateTime()<=start.dateTime():QMessageBox.warning(self,"Schedule","Shift end must be after start.");return
    with Session() as s:s.add(EmployeeShift(employee_id=emp.currentData(),starts_at=start.dateTime().toPython(),ends_at=end.dateTime().toPython(),role_label=role.text().strip(),location=loc.text().strip(),notes=notes.toPlainText().strip(),created_by_id=self.e.id));s.add(Audit(employee_id=self.e.id,action="SHIFT_SCHEDULE_CREATE",details=f"Scheduled employee #{emp.currentData()} {start.dateTime().toPython()}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_cancel_shift(self):
    if not _manager(self):return
    sid=_selected_id(getattr(self,"v2110_team_schedule",None))
    if not sid:QMessageBox.information(self,"Schedule","Select a scheduled shift first.");return
    with Session() as s:
        sh=s.get(EmployeeShift,sid)
        if sh:sh.status="CANCELLED";s.add(Audit(employee_id=self.e.id,action="SHIFT_SCHEDULE_CANCEL",details=f"Cancelled shift #{sid}"));s.commit()
    self.v2110_refresh_time_clock()

def v2110_export_time_pdf(self):
    if not _manager(self):QMessageBox.warning(self,"Time Report","Manager access required.");return
    path,_=QFileDialog.getSaveFileName(self,"Export Time Clock PDF",f"DPN_Aqua_Labs_Time_{date.today():%Y%m%d}.pdf","PDF (*.pdf)")
    if not path:return
    start=datetime.combine(date.today()-timedelta(days=13),datetime.min.time());end=datetime.combine(date.today()+timedelta(days=1),datetime.min.time())
    export_time_clock_pdf(path,start,end,self.e.name);QMessageBox.information(self,"Time Report",f"PDF exported:\n{path}")

def v2110_refresh_time_clock(self,light=False):
    if not hasattr(self,"v2110_clock_state"):return
    now=datetime.now();today0=datetime.combine(date.today(),datetime.min.time());week0=today0-timedelta(days=6)
    with Session() as s:
        my_open=s.query(TimeEntry).filter_by(employee_id=self.e.id,status="OPEN").order_by(TimeEntry.id.desc()).first();active_break=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).order_by(BreakEntry.id.desc()).first();my=s.query(TimeEntry).filter(TimeEntry.employee_id==self.e.id,TimeEntry.clock_in>=week0).order_by(TimeEntry.clock_in.desc()).all();working=s.query(TimeEntry).filter_by(status="OPEN").count();breaking=s.query(BreakEntry).filter_by(ended_at=None).count()
        today_hours=week_hours=0.0
        for te in my:
            net=_hours_and_breaks(s,te,now)[3];week_hours+=net
            if te.clock_in>=today0:today_hours+=net
        self.v2110_today_hours.setText(f"{today_hours:.2f}");self.v2110_week_hours.setText(f"{week_hours:.2f}");self.v2110_ot_hours.setText(f"{max(0,week_hours-40):.2f}");self.v2110_working.setText(str(working));self.v2110_breaking.setText(str(breaking))
        if my_open:
            elapsed=now-my_open.clock_in;secs=max(0,int(elapsed.total_seconds()));self.v2110_clock_elapsed.setText(f"{secs//3600:02d}:{secs%3600//60:02d}:{secs%60:02d}");self.v2110_clock_state.setText("ON BREAK" if active_break else "CLOCKED IN");self.v2110_clock_detail.setText(f"Shift started {my_open.clock_in:%Y-%m-%d %H:%M}"+(f" | {active_break.break_type} since {active_break.started_at:%H:%M}" if active_break else ""))
        else:self.v2110_clock_elapsed.setText("00:00:00");self.v2110_clock_state.setText("NOT CLOCKED IN");self.v2110_clock_detail.setText("Ready to clock in.")
        if light:return
        recent=s.query(TimeEntry).filter_by(employee_id=self.e.id).order_by(TimeEntry.clock_in.desc()).limit(100).all();self.v2110_my_entries.setRowCount(len(recent))
        for r,te in enumerate(recent):
            gross,paid,unpaid,net=_hours_and_breaks(s,te,now);vals=[f"#{te.id}",te.clock_in.strftime("%Y-%m-%d %H:%M"),te.clock_out.strftime("%Y-%m-%d %H:%M") if te.clock_out else "OPEN",f"{gross:.2f}",f"{paid:.2f}",f"{unpaid:.2f}",f"{net:.2f}",te.status,te.notes or ""]
            for c,v in enumerate(vals):_set(self.v2110_my_entries,r,c,v,te.id)
        shifts=s.query(EmployeeShift).filter(EmployeeShift.employee_id==self.e.id,EmployeeShift.ends_at>=today0-timedelta(days=1)).order_by(EmployeeShift.starts_at).limit(100).all();self.v2110_my_schedule.setRowCount(len(shifts))
        for r,x in enumerate(shifts):
            for c,v in enumerate([f"#{x.id}",x.starts_at.strftime("%Y-%m-%d %H:%M"),x.ends_at.strftime("%Y-%m-%d %H:%M"),x.role_label or "-",x.location,x.status,x.notes]):_set(self.v2110_my_schedule,r,c,v,x.id)
        reqs=s.query(TimeClockRequest).filter_by(employee_id=self.e.id).order_by(TimeClockRequest.created_at.desc()).limit(100).all();self.v2110_my_requests.setRowCount(len(reqs))
        for r,x in enumerate(reqs):
            for c,v in enumerate([f"#{x.id}",x.created_at.strftime("%Y-%m-%d %H:%M"),x.request_type,x.requested_clock_in.strftime("%Y-%m-%d %H:%M") if x.requested_clock_in else "-",x.requested_clock_out.strftime("%Y-%m-%d %H:%M") if x.requested_clock_out else "-",x.status,x.manager_notes]):_set(self.v2110_my_requests,r,c,v,x.id)
        if _manager(self) and hasattr(self,"v19_time_entries"):
            entries=s.query(TimeEntry).order_by(TimeEntry.clock_in.desc()).limit(300).all();emps={e.id:e for e in s.query(Employee).all()};self.v19_time_entries.setRowCount(len(entries))
            for r,te in enumerate(entries):
                gross,paid,unpaid,net=_hours_and_breaks(s,te,now);e=emps.get(te.employee_id);vals=[f"#{te.id}",e.name if e else te.employee_id,te.clock_in.strftime("%Y-%m-%d %H:%M"),te.clock_out.strftime("%Y-%m-%d %H:%M") if te.clock_out else "OPEN",f"{gross:.2f}",f"{paid:.2f}",f"{unpaid:.2f}",f"{net:.2f}",te.status,f"{te.source} | {te.notes or ''}"]
                for c,v in enumerate(vals):_set(self.v19_time_entries,r,c,v,te.id)
            pending=s.query(TimeClockRequest).order_by(TimeClockRequest.created_at.desc()).limit(200).all();self.v2110_requests.setRowCount(len(pending))
            for r,x in enumerate(pending):
                e=emps.get(x.employee_id);vals=[f"#{x.id}",e.name if e else x.employee_id,x.created_at.strftime("%Y-%m-%d %H:%M"),f"#{x.time_entry_id}" if x.time_entry_id else "NEW",x.requested_clock_in.strftime("%Y-%m-%d %H:%M") if x.requested_clock_in else "-",x.requested_clock_out.strftime("%Y-%m-%d %H:%M") if x.requested_clock_out else "-",x.reason,x.status]
                for c,v in enumerate(vals):_set(self.v2110_requests,r,c,v,x.id)
            allsh=s.query(EmployeeShift).filter(EmployeeShift.ends_at>=today0-timedelta(days=30)).order_by(EmployeeShift.starts_at.desc()).limit(300).all();self.v2110_team_schedule.setRowCount(len(allsh))
            for r,x in enumerate(allsh):
                e=emps.get(x.employee_id);vals=[f"#{x.id}",e.name if e else x.employee_id,x.starts_at.strftime("%Y-%m-%d %H:%M"),x.ends_at.strftime("%Y-%m-%d %H:%M"),x.role_label or "-",x.location,x.status,x.notes]
                for c,v in enumerate(vals):_set(self.v2110_team_schedule,r,c,v,x.id)

# ---------------- END OF DAY / REPORTS ----------------
def _day_metrics(session,start,end):
    sales=session.query(Sale).filter(Sale.created_at>=start,Sale.created_at<end,Sale.status=="COMPLETED").all();rets=session.query(Return).filter(Return.created_at>=start,Return.created_at<end).all();ids=[x.id for x in sales];items=session.query(SaleItem).filter(SaleItem.sale_id.in_(ids)).all() if ids else [];products={p.id:p for p in session.query(Product).all()};aud=session.query(CashTenderAudit).filter(CashTenderAudit.created_at>=start,CashTenderAudit.created_at<end).all();draw=session.query(CashSession).filter(CashSession.closed_at>=start,CashSession.closed_at<end,CashSession.status=="CLOSED").all()
    gross=sum(x.total for x in sales);refunds=sum(x.amount for x in rets);subtotal=sum(x.subtotal for x in sales);discounts=sum(x.discount for x in sales);tax=sum(x.tax for x in sales);cost=sum((products.get(i.product_id).cost if products.get(i.product_id) else 0)*i.quantity for i in items);methods=defaultdict(float)
    for x in sales:methods[canonical_tender(x.payment_method) or "Unknown"]+=x.total
    return {"sales":sales,"returns":rets,"items":items,"gross":gross,"refunds":refunds,"subtotal":subtotal,"discounts":discounts,"tax":tax,"cost":cost,"profit":subtotal-discounts-cost,"units":sum(i.quantity for i in items),"methods":methods,"tender_var":sum(a.variance for a in aud),"drawer_var":sum(x.variance or 0 for x in draw),"audits":aud}

def end_of_day_v2110(self):
    w,l=self.page_shell("End of Day Control Center","A hard-gated store close: every drawer reconciled, every shift/break closed, card approvals verified, exceptions acknowledged, and the final PDF report generated from the same closeout")
    hero=QFrame();hero.setObjectName("card");hv=QHBoxLayout(hero);left=QVBoxLayout();ey=QLabel("BUSINESS DAY CLOSE CONTROL");ey.setObjectName("eyebrow");left.addWidget(ey);self.v2110_eod_gate=QLabel("RUNNING READINESS CHECK");self.v2110_eod_gate.setStyleSheet("font-size:25px;font-weight:950");left.addWidget(self.v2110_eod_gate);self.v2110_eod_status=QLabel("Checking drawers, employees, card settlements and operational exceptions...");self.v2110_eod_status.setObjectName("subtitle");self.v2110_eod_status.setWordWrap(True);left.addWidget(self.v2110_eod_status);hv.addLayout(left,1);refresh=QPushButton("Refresh Readiness");refresh.clicked.connect(self.v2110_refresh_eod);hv.addWidget(refresh);l.addWidget(hero)
    cards=QHBoxLayout()
    for title,attr,sub in [("Revenue","v2110_eod_revenue","Completed sales"),("Refunds","v2110_eod_refunds","Returns"),("Tax","v2110_eod_tax","Collected"),("Transactions","v2110_eod_tx","Completed"),("Gross Profit","v2110_eod_profit","Estimated"),("Tender +/-","v2110_eod_tender","Cash handling"),("Drawer +/-","v2110_eod_drawer","All reconciled drawers")]:
        f,v=self.stat_card(title,"0" if title=="Transactions" else "$0.00",sub,title=="Revenue");setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget()
    ready=QWidget();rv=QVBoxLayout(ready);self.v2110_eod_checks_table=self.modern_table(["Requirement","Type","Status","Count","Details"]);self.v2110_eod_checks_table.setSortingEnabled(False);rv.addWidget(self.v2110_eod_checks_table)
    self.v2110_eod_warning_ack=QCheckBox("I reviewed every remaining WARNING and accept it as an end-of-day management exception")
    self.v2110_eod_warning_ack.setEnabled(False);rv.addWidget(self.v2110_eod_warning_ack)
    form=QFormLayout();self.v2110_eod_expected=QLabel("$0.00");self.v2110_eod_counted_label=QLabel("$0.00");self.v2110_eod_variance=QLabel("$0.00");self.v2110_eod_notes=QTextEdit();self.v2110_eod_notes.setMaximumHeight(90);self.v2110_eod_notes.setPlaceholderText("Manager close notes, exception explanations, deposit/settlement notes...");form.addRow("Reconciled Expected Cash",self.v2110_eod_expected);form.addRow("Reconciled Counted Cash",self.v2110_eod_counted_label);form.addRow("Drawer Over / Short",self.v2110_eod_variance);form.addRow("Management Notes",self.v2110_eod_notes);rv.addLayout(form)
    self.v2110_eod_post_btn=QPushButton("POST END OF DAY + GENERATE FINAL PDF");self.v2110_eod_post_btn.setObjectName("primary");self.v2110_eod_post_btn.clicked.connect(self.v2110_post_eod);rv.addWidget(self.v2110_eod_post_btn);tabs.addTab(ready,"Close Readiness")
    drawers=QWidget();dv=QVBoxLayout(drawers);self.v2110_eod_drawers=self.modern_table(["Drawer","Terminal","Opened","Closed","Opening","Expected","Counted","Drawer +/-","Tender +/-","Status"]);self.v2110_eod_drawers.setSortingEnabled(False);dv.addWidget(self.v2110_eod_drawers);tabs.addTab(drawers,"Drawer Reconciliation")
    hist=QWidget();hv2=QVBoxLayout(hist);bar=QHBoxLayout();exp=QPushButton("Export Selected Final PDF");exp.clicked.connect(self.v2110_export_eod_pdf);bar.addWidget(exp);bar.addStretch();hv2.addLayout(bar);self.v2110_eod_history=self.modern_table(["ID","Date","Closed","Revenue","Refunds","Cash","Card","Tax","Profit","Drawers","Tender +/-","Drawer +/-","Report","Manager"]);hv2.addWidget(self.v2110_eod_history);tabs.addTab(hist,"Permanent Closeout History")
    l.addWidget(tabs,1);return w


def v2110_update_eod_variance(self):
    try:
        expected=float(getattr(self,"_v2110_expected_cash",0) or 0);counted=float(getattr(self,"_v2110_counted_cash",0) or 0);var=counted-expected
        self.v2110_eod_variance.setText(f"${var:+,.2f}");self.v2110_eod_variance.setStyleSheet("font-weight:900;color:"+("#86EFAC" if abs(var)<0.005 else "#FCA5A5"))
    except Exception as ex:_LOG.debug("End-of-day variance refresh skipped",exc_info=ex)


def _default_eod_report_path(business_date, eod_id):
    from .db import APP_DATA
    folder=APP_DATA/"reports"/"end_of_day";folder.mkdir(parents=True,exist_ok=True)
    return folder/f"DPN_Aqua_Labs_EOD_{business_date}_Closeout_{eod_id}.pdf"

def _guard_eod_post(action):
    @wraps(action)
    def wrapped(self,*args,**kwargs):
        try:return action(self,*args,**kwargs)
        except Exception as exc:
            _LOG.error('End-of-day posting failed (%s)',type(exc).__name__)
            QMessageBox.critical(self,'End of Day','The closeout result could not be confirmed. Refresh and verify its status before retrying.')
    return wrapped

@_guard_eod_post
def v2110_post_eod(self):
    if not _manager(self):QMessageBox.warning(self,"End of Day","Sales Lead or higher is required to close the business day.");return
    today=date.today();readiness=build_readiness(today);self._v2110_readiness=readiness
    if readiness["blockers"]:
        detail="\n".join(f"- {x['label']}: {x['detail']}" for x in readiness["blockers"])
        QMessageBox.critical(self,"END OF DAY BLOCKED","The business day CANNOT be closed until every hard blocker is corrected.\n\n"+detail);self.v2110_refresh_eod();return
    if readiness["warnings"] and not self.v2110_eod_warning_ack.isChecked():
        QMessageBox.warning(self,"Management Review Required","Hard close requirements pass, but operational warnings remain. Review the WARNING rows and check the management acknowledgement before posting.");return
    start,end=readiness["start"],readiness["end"]
    with Session() as s:
        # Recheck inside the posting path so a drawer/shift cannot reopen between refresh and POST.
        revision_query=s.query(StoreRevision).filter_by(id=1)
        revision_row=revision_query.with_for_update().first() if DATABASE_MODE=='network' else revision_query.first()
        current=build_readiness(today)
        if revision_row and int(revision_row.revision or 0)!=int(readiness.get("store_revision",0)):
            QMessageBox.critical(self,"END OF DAY BLOCKED","Store data changed after the readiness check. Refresh and verify the closeout before posting.");return
        if int(current.get("store_revision",0))!=int(readiness.get("store_revision",0)):
            QMessageBox.critical(self,"END OF DAY BLOCKED","Store data changed while posting was prepared. Refresh and verify the closeout before posting.");return
        if current["blockers"]:
            QMessageBox.critical(self,"END OF DAY BLOCKED","Store readiness changed while posting. Refresh the page and resolve the new blocker(s).");return
        claimed=s.execute(text('INSERT INTO end_of_day_post_claims (business_date) VALUES (:business_date) ON CONFLICT (business_date) DO NOTHING'),{'business_date':today.isoformat()}).rowcount
        if claimed!=1:QMessageBox.warning(self,"End of Day","A closeout is already posted or being posted for this date. Refresh and verify before retrying.");return
        m=_day_metrics(s,start,end);cash=m["methods"].get("Cash",0.0);counted=float(current["counted_cash"]);expected=float(current["expected_cash"])
        eod=EndOfDay(business_date=today.isoformat(),employee_id=self.e.id,gross_sales=m["gross"],refunds=m["refunds"],cash_sales=cash,card_sales=m["methods"].get("Card",0),expected_cash=expected,counted_cash=counted,variance=counted-expected,notes=self.v2110_eod_notes.toPlainText().strip());s.add(eod);s.flush()
        claim=s.get(EndOfDayPostClaim,today.isoformat())
        if not claim:raise RuntimeError('End-of-day claim unavailable')
        claim.end_of_day_id=eod.id
        detail=EndOfDayDetail(end_of_day_id=eod.id,transaction_count=len(m["sales"]),units_sold=m["units"],subtotal=m["subtotal"],discounts=m["discounts"],tax_collected=m["tax"],gross_profit_estimate=m["profit"],check_sales=m["methods"].get("Check",0),store_credit_sales=m["methods"].get("Store Credit",0),gift_card_sales=m["methods"].get("Gift Card",0),safe_drop_total=current.get("safe_drop_total",0),safe_cash_expected=current.get("safe_cash_expected",0),safe_cash_counted=current.get("safe_cash_counted",0),safe_cash_variance=current.get("safe_cash_variance",0),deposit_custody_total=current.get("deposit_custody_total",0),tender_variance=current["tender_variance"],drawer_variance=current["drawer_variance"],open_orders=current["open_orders"],open_work_orders=s.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.status.in_(list(OPEN_WO))).count(),critical_alerts=current["critical_alerts"],clocked_in_employees=current["open_shifts"],report_notes=self.v2110_eod_notes.toPlainText().strip(),status="CLOSED - REPORT PENDING",readiness_json=readiness_json(current),hard_blocker_count=len(current["blockers"]),warning_count=len(current["warnings"]),closed_drawer_count=current["closed_drawer_count"],reconciled_drawer_count=current["reconciled_drawer_count"],pending_time_requests=current["pending_time_requests"],unsettled_card_payments=current["unsettled_card_payments"],open_breaks=current["open_breaks"]);s.add(detail)
        for d in current["drawers"]:
            s.add(EndOfDayDrawerSnapshot(end_of_day_id=eod.id,cash_session_id=d["cash_session_id"],node_id=d["node_id"],node_name=d["node_name"],employee_id=d["employee_id"],opened_at=d["opened_at"],closed_at=d["closed_at"],opening=d["opening"],expected=d["expected"],counted=d["counted"],variance=d["variance"],tender_variance=d["tender_variance"],safe_drop_total=d.get("safe_drop_total",0),drawer_movement_total=d.get("drawer_movement_total",0),safe_cash_loan_total=d.get("safe_cash_loan_total",0),safe_cash_return_total=d.get("safe_cash_return_total",0),cash_refund_total=d.get("cash_refund_total",0)))
        s.add(Audit(employee_id=self.e.id,action="END_OF_DAY_POST",details=f"{today} revenue {_money(m['gross'])}; drawers {current['reconciled_drawer_count']}; deposit drops {_money(current.get('safe_drop_total',0))}; safe cash {_money(current.get('safe_cash_expected',0))}; deposit custody {_money(current.get('deposit_custody_total',0))}; tender {_signed(current['tender_variance'])}; drawer {_signed(current['drawer_variance'])}; warnings {len(current['warnings'])}"));s.commit();eid=eod.id
    report_path=_default_eod_report_path(today.isoformat(),eid);report_error=""
    try:
        export_end_of_day_pdf(report_path,eid)
        with Session() as s:
            d=s.query(EndOfDayDetail).filter_by(end_of_day_id=eid).first();d.report_path=str(report_path);d.report_generated_at=datetime.now();d.status="CLOSED - REPORT GENERATED";s.add(Audit(employee_id=self.e.id,action="END_OF_DAY_REPORT_GENERATED",details=str(report_path)));s.commit()
    except Exception as ex:
        report_error=str(ex);_LOG.exception("Final end-of-day PDF generation failed")
        with Session() as s:
            d=s.query(EndOfDayDetail).filter_by(end_of_day_id=eid).first();d.status="CLOSED - REPORT ERROR";s.add(Audit(employee_id=self.e.id,action="END_OF_DAY_REPORT_ERROR",details=report_error));s.commit()
    self.v2110_eod_notes.clear();self.v2110_eod_warning_ack.setChecked(False);self.refresh()
    if report_error:QMessageBox.critical(self,"End of Day Posted - Report Error",f"The business day was posted, but the final PDF could not be generated. Use Export Selected Final PDF to retry.\n\n{report_error}")
    else:QMessageBox.information(self,"END OF DAY COMPLETE",f"Business day closed and final report generated.\n\nRevenue: {_money(m['gross'])}\nRefunds: {_money(m['refunds'])}\nTax: {_money(m['tax'])}\nDrawers reconciled: {current['reconciled_drawer_count']}\nDrawer variance: ${current['drawer_variance']:+,.2f}\n\nReport:\n{report_path}")


def v2110_export_eod_pdf(self):
    eid=_selected_id(getattr(self,"v2110_eod_history",None))
    if not eid:QMessageBox.information(self,"End of Day PDF","Select a closeout first.");return
    with Session() as s:eod=s.get(EndOfDay,eid)
    default=f"DPN_Aqua_Labs_EOD_{eod.business_date if eod else eid}.pdf"
    path,_=QFileDialog.getSaveFileName(self,"Export Final End of Day PDF",default,"PDF (*.pdf)")
    if not path:return
    try:
        export_end_of_day_pdf(path,eid)
        with Session() as s:
            d=s.query(EndOfDayDetail).filter_by(end_of_day_id=eid).first()
            if d:d.report_path=str(path);d.report_generated_at=datetime.now();d.status="CLOSED - REPORT GENERATED";s.add(Audit(employee_id=self.e.id,action="END_OF_DAY_REPORT_EXPORT",details=f"Closeout #{eid}: {path}"));s.commit()
        QMessageBox.information(self,"End of Day PDF",f"Exported:\n{path}");self.v2110_refresh_eod()
    except Exception as ex:QMessageBox.critical(self,"End of Day PDF",str(ex))


def v2110_refresh_eod(self):
    if not hasattr(self,"v2110_eod_revenue"):return
    today=date.today();readiness=build_readiness(today);self._v2110_readiness=readiness;start,end=readiness["start"],readiness["end"]
    with Session() as s:
        m=_day_metrics(s,start,end);self._v2110_expected_cash=float(readiness["expected_cash"]);self._v2110_counted_cash=float(readiness["counted_cash"])
        self.v2110_eod_revenue.setText(_money(m["gross"]));self.v2110_eod_refunds.setText(_money(m["refunds"]));self.v2110_eod_tax.setText(_money(m["tax"]));self.v2110_eod_tx.setText(str(len(m["sales"])));self.v2110_eod_profit.setText(_money(m["profit"]));self.v2110_eod_tender.setText(f"${readiness['tender_variance']:+,.2f}");self.v2110_eod_drawer.setText(f"${readiness['drawer_variance']:+,.2f}");self.v2110_eod_expected.setText(_money(readiness["expected_cash"]));self.v2110_eod_counted_label.setText(_money(readiness["counted_cash"]));self.v2110_update_eod_variance()
        checks=readiness["checks"];self.v2110_eod_checks_table.setRowCount(len(checks))
        for r,x in enumerate(checks):
            status="PASS" if x["passed"] else ("BLOCKED" if x["severity"]=="BLOCKER" else "WARNING");color="#86EFAC" if x["passed"] else ("#FCA5A5" if x["severity"]=="BLOCKER" else "#FBBF24");vals=[x["label"],x["severity"],status,x["count"],x["detail"]]
            for c,v in enumerate(vals):_set(self.v2110_eod_checks_table,r,c,v,None,color if c==2 else None)
        self.v2110_eod_warning_ack.setEnabled(bool(readiness["warnings"]))
        if not readiness["warnings"]:self.v2110_eod_warning_ack.setChecked(True)
        self.v2110_eod_post_btn.setEnabled(bool(_manager(self) and readiness["can_close"]))
        if readiness["blockers"]:
            self.v2110_eod_gate.setText(f"BLOCKED - {len(readiness['blockers'])} HARD REQUIREMENT(S)");self.v2110_eod_gate.setStyleSheet("font-size:25px;font-weight:950;color:#FCA5A5")
        elif readiness["warnings"]:
            self.v2110_eod_gate.setText(f"READY WITH {len(readiness['warnings'])} MANAGEMENT WARNING(S)");self.v2110_eod_gate.setStyleSheet("font-size:25px;font-weight:950;color:#FBBF24")
        else:
            self.v2110_eod_gate.setText("READY TO CLOSE");self.v2110_eod_gate.setStyleSheet("font-size:25px;font-weight:950;color:#86EFAC")
        self.v2110_eod_status.setText(f"Drawers: {readiness['reconciled_drawer_count']}/{len(readiness['drawers'])} reconciled | Unassigned cash sales: {readiness['unassigned_cash_sales']} | Open shifts: {readiness['open_shifts']} | Open breaks: {readiness['open_breaks']} | Unsettled card payments: {readiness['unsettled_card_payments']} | Pending punch requests: {readiness['pending_time_requests']}")
        self.v2110_eod_drawers.setRowCount(len(readiness["drawers"]))
        for r,d in enumerate(readiness["drawers"]):
            vals=[f"#{d['cash_session_id']}",d["node_name"],d["opened_at"].strftime("%Y-%m-%d %H:%M"),d["closed_at"].strftime("%Y-%m-%d %H:%M") if d["closed_at"] else "OPEN",_money(d["opening"]),_money(d["expected"]),_money(d["counted"]),f"${d['variance']:+,.2f}",f"${d['tender_variance']:+,.2f}","RECONCILED" if d["reconciled"] else d["status"]]
            for c,v in enumerate(vals):_set(self.v2110_eod_drawers,r,c,v,d["cash_session_id"] if c==0 else None,"#86EFAC" if c==9 and d["reconciled"] else ("#FCA5A5" if c==9 else None))
        hist=s.query(EndOfDay).order_by(EndOfDay.closed_at.desc()).limit(365).all();emps={e.id:e for e in s.query(Employee).all()};details={d.end_of_day_id:d for d in s.query(EndOfDayDetail).filter(EndOfDayDetail.end_of_day_id.in_([x.id for x in hist])).all()} if hist else {};self.v2110_eod_history.setRowCount(len(hist))
        for r,x in enumerate(hist):
            d=details.get(x.id);report=(d.status if d and d.status else ("REPORT GENERATED" if d and d.report_path else "LEGACY"));vals=[f"#{x.id}",x.business_date,x.closed_at.strftime("%Y-%m-%d %H:%M"),_money(x.gross_sales),_money(x.refunds),_money(x.cash_sales),_money(x.card_sales),_money(d.tax_collected if d else 0),_money(d.gross_profit_estimate if d else 0),f"{(d.reconciled_drawer_count if d else 0)}/{(d.closed_drawer_count if d else 0)}",f"${(d.tender_variance if d else 0):+,.2f}",f"${(d.drawer_variance if d else x.variance):+,.2f}",report,emps.get(x.employee_id).name if emps.get(x.employee_id) else "System"]
            for c,v in enumerate(vals):_set(self.v2110_eod_history,r,c,v,x.id if c==0 else None,"#86EFAC" if c==12 and "GENERATED" in report else ("#FCA5A5" if c==12 and "ERROR" in report else None))

def _preset_dates(label):
    today=date.today()
    if label=="Today":a=b=today
    elif label=="Yesterday":a=b=today-timedelta(days=1)
    elif label=="Last 7 Days":a=today-timedelta(days=6);b=today
    elif label=="Last 30 Days":a=today-timedelta(days=29);b=today
    elif label=="This Month":a=today.replace(day=1);b=today
    elif label=="Last Month":first=today.replace(day=1);b=first-timedelta(days=1);a=b.replace(day=1)
    else:a=today-timedelta(days=6);b=today
    return a,b

def reports_v2110(self):
    w,l=self.page_shell("Reports & Analytics","One reporting center for sales, tenders, drawers, workforce, maintenance and finalized End of Day records - all exportable as DPN Technology PDFs")
    bar=QFrame();bar.setObjectName("card");bh=QHBoxLayout(bar);bh.addWidget(QLabel("Period"));self.v2110_report_period=QComboBox();self.v2110_report_period.addItems(["Today","Yesterday","Last 7 Days","Last 30 Days","This Month","Last Month","Custom"]);bh.addWidget(self.v2110_report_period);self.v2110_report_start=QDateEdit(QDate.currentDate().addDays(-6));self.v2110_report_start.setCalendarPopup(True);self.v2110_report_end=QDateEdit(QDate.currentDate());self.v2110_report_end.setCalendarPopup(True);bh.addWidget(self.v2110_report_start);bh.addWidget(QLabel("through"));bh.addWidget(self.v2110_report_end);apply=QPushButton("Refresh Report");apply.clicked.connect(self.v2110_refresh_reports);bh.addWidget(apply);pdf=QPushButton("Export Full Operations PDF");pdf.setObjectName("primary");pdf.clicked.connect(self.v2110_export_store_pdf);bh.addWidget(pdf);eodpdf=QPushButton("Export Selected EOD PDF");eodpdf.clicked.connect(self.v2110_report_export_selected_eod);bh.addWidget(eodpdf);l.addWidget(bar);self.v2110_report_period.currentTextChanged.connect(self.v2110_report_preset)
    cards=QHBoxLayout();
    for title,attr in [("Revenue","v2110_rep_revenue"),("Net Revenue","v2110_rep_net"),("Gross Profit","v2110_rep_profit"),("Tax","v2110_rep_tax"),("Transactions","v2110_rep_tx"),("Units Sold","v2110_rep_units"),("Refunds","v2110_rep_refunds")]:f,v=self.stat_card(title,"0" if title in {"Transactions","Units Sold"} else "$0.00","Selected period",title=="Revenue");setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards);tabs=QTabWidget();
    specs=[
        ("Payment Mix","v2110_rep_payment",["Payment","Transactions","Revenue","Share"]),
        ("Drawer Reconciliation","v2111_rep_drawers",["Drawer","Terminal","Opened","Closed","Expected","Counted","Drawer +/-","Tender +/-"]),
        ("Top Products","v2110_rep_products",["Product","Units","Revenue","Est. Cost","Est. Gross Profit"]),
        ("Employee Sales","v2110_rep_staff",["Employee","Role","Transactions","Revenue"]),
        ("Workforce","v2110_rep_workforce",["Employee","Net Hours","Open Shift"]),
        ("Maintenance","v2110_rep_maintenance",["Status","Count"]),
        ("End of Day Integrity","v2110_rep_closeouts",["ID","Date","Revenue","Tax","Profit","Drawers","Tender +/-","Drawer +/-","Warnings","Report","Manager"]),
    ]
    for title,attr,headers in specs:
        tab=QWidget();vv=QVBoxLayout(tab);table=self.modern_table(headers);setattr(self,attr,table);vv.addWidget(table);tabs.addTab(tab,title)
    l.addWidget(tabs,1);QTimer.singleShot(0,self.v2110_report_preset);return w

def v2110_report_export_selected_eod(self):
    eid=_selected_id(getattr(self,"v2110_rep_closeouts",None))
    if not eid:QMessageBox.information(self,"Reports","Select an End of Day closeout first.");return
    with Session() as s:eod=s.get(EndOfDay,eid)
    path,_=QFileDialog.getSaveFileName(self,"Export Final End of Day PDF",f"DPN_Aqua_Labs_EOD_{eod.business_date if eod else eid}.pdf","PDF (*.pdf)")
    if path:export_end_of_day_pdf(path,eid);QMessageBox.information(self,"Reports",f"End of Day PDF exported:\n{path}")

def v2110_report_preset(self):
    label=self.v2110_report_period.currentText();custom=label=="Custom";self.v2110_report_start.setEnabled(custom);self.v2110_report_end.setEnabled(custom)
    if not custom:
        a,b=_preset_dates(label);self.v2110_report_start.setDate(QDate(a.year,a.month,a.day));self.v2110_report_end.setDate(QDate(b.year,b.month,b.day))
    self.v2110_refresh_reports()

def _report_range(self):
    a=self.v2110_report_start.date().toPython();b=self.v2110_report_end.date().toPython();
    if b<a:a,b=b,a
    return datetime.combine(a,datetime.min.time()),datetime.combine(b+timedelta(days=1),datetime.min.time())

def v2110_export_store_pdf(self):
    start,end=_report_range(self);path,_=QFileDialog.getSaveFileName(self,"Export Store Operations PDF",f"DPN_Aqua_Labs_Report_{start:%Y%m%d}_{(end-timedelta(days=1)):%Y%m%d}.pdf","PDF (*.pdf)")
    if not path:return
    export_store_operations_pdf(path,start,end,self.v2110_report_period.currentText(),self.e.name);QMessageBox.information(self,"Report Export",f"PDF exported:\n{path}")

def v2110_refresh_reports(self):
    if not hasattr(self,"v2110_rep_revenue"):return
    start,end=_report_range(self)
    with Session() as s:
        m=_day_metrics(s,start,end);self.v2110_rep_revenue.setText(_money(m["gross"]));self.v2110_rep_net.setText(_money(m["gross"]-m["refunds"]));self.v2110_rep_profit.setText(_money(m["profit"]));self.v2110_rep_tax.setText(_money(m["tax"]));self.v2110_rep_tx.setText(str(len(m["sales"])));self.v2110_rep_units.setText(str(m["units"]));self.v2110_rep_refunds.setText(_money(m["refunds"]));gross=m["gross"]
        payment=defaultdict(lambda:[0,0.0])
        for x in m["sales"]:payment[x.payment_method][0]+=1;payment[x.payment_method][1]+=x.total
        self.v2110_rep_payment.setRowCount(len(payment))
        for r,(k,v) in enumerate(sorted(payment.items())):
            for c,z in enumerate([k,v[0],_money(v[1]),f"{v[1]/gross*100:.1f}%" if gross else "0.0%"]):_set(self.v2110_rep_payment,r,c,z)
        drawers=s.query(CashSession).filter(CashSession.opened_at>=start,CashSession.opened_at<end).order_by(CashSession.opened_at.desc(),CashSession.id.desc()).all();drawer_ids=[x.id for x in drawers];links={x.cash_session_id:x for x in (s.query(CashSessionTerminal).filter(CashSessionTerminal.cash_session_id.in_(drawer_ids)).all() if drawer_ids else [])};aud_by=defaultdict(float)
        if drawer_ids:
            for a in s.query(CashTenderAudit).filter(CashTenderAudit.cash_session_id.in_(drawer_ids)).all():aud_by[a.cash_session_id]+=float(a.variance or 0)
        self.v2111_rep_drawers.setRowCount(len(drawers))
        for r,x in enumerate(drawers):
            link=links.get(x.id);vals=[f"#{x.id}",getattr(link,"node_name","") or "Unassigned / Legacy",x.opened_at.strftime("%Y-%m-%d %H:%M"),x.closed_at.strftime("%Y-%m-%d %H:%M") if x.closed_at else "OPEN",_money(x.expected or 0),_money(x.closing or 0),f"${float(x.variance or 0):+,.2f}",f"${aud_by.get(x.id,0):+,.2f}"]
            for c,z in enumerate(vals):_set(self.v2111_rep_drawers,r,c,z,x.id if c==0 else None,"#FCA5A5" if c==3 and not x.closed_at else None)
        products={p.id:p for p in s.query(Product).all()};stats=defaultdict(lambda:[0,0.0,0.0])
        for i in m["items"]:p=products.get(i.product_id);name=p.name if p else f"Product #{i.product_id}";stats[name][0]+=i.quantity;stats[name][1]+=i.unit_price*i.quantity;stats[name][2]+=(p.cost if p else 0)*i.quantity
        top=sorted(stats.items(),key=lambda kv:kv[1][1],reverse=True)[:100];self.v2110_rep_products.setRowCount(len(top))
        for r,(n,v) in enumerate(top):
            for c,z in enumerate([n,v[0],_money(v[1]),_money(v[2]),_money(v[1]-v[2])]):_set(self.v2110_rep_products,r,c,z)
        emps={e.id:e for e in s.query(Employee).all()};staff=defaultdict(lambda:[0,0.0])
        for x in m["sales"]:staff[x.employee_id][0]+=1;staff[x.employee_id][1]+=x.total
        vals=sorted(staff.items(),key=lambda kv:kv[1][1],reverse=True);self.v2110_rep_staff.setRowCount(len(vals))
        for r,(eid,v) in enumerate(vals):e=emps.get(eid);[_set(self.v2110_rep_staff,r,c,z) for c,z in enumerate([e.name if e else "System",e.role if e else "-",v[0],_money(v[1])])]
        entries=s.query(TimeEntry).filter(TimeEntry.clock_in>=start,TimeEntry.clock_in<end).all();wh=defaultdict(float);open_e=set()
        for te in entries:wh[te.employee_id]+=_hours_and_breaks(s,te,min(end,datetime.now()))[3];open_e.add(te.employee_id) if te.status=="OPEN" else None
        self.v2110_rep_workforce.setRowCount(len(wh))
        for r,(eid,h) in enumerate(sorted(wh.items(),key=lambda kv:kv[1],reverse=True)):e=emps.get(eid);[_set(self.v2110_rep_workforce,r,c,z) for c,z in enumerate([e.name if e else eid,f"{h:.2f}","YES" if eid in open_e else "NO"])]
        wo=s.query(MaintenanceWorkOrder).all();counts=defaultdict(int)
        for x in wo:counts[x.status]+=1
        self.v2110_rep_maintenance.setRowCount(len(counts))
        for r,(k,v) in enumerate(sorted(counts.items())):_set(self.v2110_rep_maintenance,r,0,k);_set(self.v2110_rep_maintenance,r,1,v)
        closes=s.query(EndOfDay).filter(EndOfDay.closed_at>=start,EndOfDay.closed_at<end).order_by(EndOfDay.closed_at.desc()).all();details={d.end_of_day_id:d for d in s.query(EndOfDayDetail).filter(EndOfDayDetail.end_of_day_id.in_([x.id for x in closes])).all()} if closes else {};self.v2110_rep_closeouts.setRowCount(len(closes))
        for r,x in enumerate(closes):
            d=details.get(x.id);e=emps.get(x.employee_id);drawers_text=f"{d.reconciled_drawer_count}/{d.closed_drawer_count}" if d else "LEGACY";report=(d.status if d and d.status else ("GENERATED" if d and d.report_path else "LEGACY"));vals=[f"#{x.id}",x.business_date,_money(x.gross_sales),_money(d.tax_collected if d else 0),_money(d.gross_profit_estimate if d else 0),drawers_text,f"${(d.tender_variance if d else 0):+,.2f}",f"${(d.drawer_variance if d else x.variance):+,.2f}",str(d.warning_count if d else 0),report,e.name if e else "System"]
            for c,z in enumerate(vals):_set(self.v2110_rep_closeouts,r,c,z,x.id if c==0 else None,"#86EFAC" if c==9 and "GENERATED" in report else ("#FCA5A5" if c==9 and "ERROR" in report else None))

# ---------------- MAINTENANCE ----------------
def maintenance_v2110(self):
    try:reconcile_maintenance(horizon_hours=0)
    except Exception as ex:_LOG.warning("Maintenance reconcile on page open failed: %s",ex)
    w,l=self.page_shell("Maintenance Work Order Center","Automatic tank schedules, recurring daily/weekly/monthly work orders, assignment, completion history and PDF service records")
    cards=QHBoxLayout();
    for title,attr,sub in [("Open","v2110_mt_open","Current work"),("Overdue","v2110_mt_overdue","Needs action"),("Due Today","v2110_mt_today","Scheduled"),("Completed 30d","v2110_mt_complete","History"),("Recurring","v2110_mt_sched","Enabled schedules")]:f,v=self.stat_card(title,"0",sub,title=="Open");setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards);bar=QHBoxLayout();
    for text,slot,obj in [("New One-Time Work Order",self.v2110_new_work_order,"primary"),("Assign",self.v2110_assign_work_order,"secondary"),("Start",self.v2110_start_work_order,"secondary"),("Complete",self.v2110_complete_work_order,"primary"),("Reopen",self.v2110_reopen_work_order,"secondary"),("Generate Recurring Now",self.v2110_generate_maintenance,"secondary"),("Export History PDF",self.v2110_export_maintenance_pdf,"secondary")]:b=QPushButton(text);b.setObjectName(obj);b.clicked.connect(slot);bar.addWidget(b)
    bar.addStretch();l.addLayout(bar);tabs=QTabWidget();
    active=QWidget();av=QVBoxLayout(active);self.v2110_work_orders=self.modern_table(["ID","Tank / Asset","Task","Frequency","Priority","Due","Assigned","Status","Created"]);av.addWidget(self.v2110_work_orders);tabs.addTab(active,"Active Work Orders")
    sched=QWidget();sv=QVBoxLayout(sched);sb=QHBoxLayout();
    for text,slot in [("Add Recurring Schedule",self.v2110_add_schedule),("Edit Selected Schedule",self.v2110_edit_schedule),("Enable / Disable",self.v2110_toggle_schedule)]:b=QPushButton(text);b.clicked.connect(slot);sb.addWidget(b)
    sb.addStretch();sv.addLayout(sb);self.v2110_schedules=self.modern_table(["ID","Tank","Task","Frequency","Interval","Next Due","Priority","Enabled"]);sv.addWidget(self.v2110_schedules);tabs.addTab(sched,"Recurring Schedules")
    hist=QWidget();hv=QVBoxLayout(hist);self.v2110_work_history=self.modern_table(["ID","Tank / Asset","Task","Due","Status","Completed","Completed By","Completion Notes"]);hv.addWidget(self.v2110_work_history);tabs.addTab(hist,"Permanent History");l.addWidget(tabs,1);return w

def _schedule_dialog(self,obj=None):
    d,outer,f=_dialog_shell(self,"Edit Recurring Maintenance" if obj else "New Recurring Maintenance",650);tank=QComboBox();tank.addItem("Store-wide / Unassigned",None)
    with Session() as s:
        for t in s.query(Tank).filter(Tank.active==True).order_by(Tank.name):tank.addItem(t.name,t.id)
    title=QLineEdit(obj.title if obj else "");freq=QComboBox();freq.addItems(["DAILY","WEEKLY","MONTHLY"]);freq.setCurrentText(obj.frequency if obj else "WEEKLY");interval=QSpinBox();interval.setRange(1,52);interval.setValue(obj.interval_count if obj else 1);due=QDateTimeEdit(QDateTime(obj.next_due_at if obj else datetime.now()));due.setCalendarPopup(True);priority=QComboBox();priority.addItems(["LOW","NORMAL","HIGH","CRITICAL"]);priority.setCurrentText(obj.priority if obj else "NORMAL");procedure=QTextEdit(obj.procedure if obj else "");procedure.setMaximumHeight(150)
    if obj and obj.tank_id is not None:
        i=tank.findData(obj.tank_id);tank.setCurrentIndex(i if i>=0 else 0)
    for lab,w in [("Tank / Asset",tank),("Task",title),("Frequency",freq),("Every",interval),("Next Due",due),("Priority",priority),("Procedure",procedure)]:f.addRow(lab,w)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,tank,title,freq,interval,due,priority,procedure

def v2110_add_schedule(self):
    if not _manager(self) and not _aquarium_editor(self):QMessageBox.warning(self,"Maintenance","Authorized maintenance staff required.");return
    d,t,n,fr,it,due,pr,proc=_schedule_dialog(self)
    if d.exec()!=QDialog.Accepted or not n.text().strip():return
    with Session() as s:s.add(MaintenanceSchedule(tank_id=t.currentData(),title=n.text().strip(),frequency=fr.currentText(),interval_count=it.value(),next_due_at=due.dateTime().toPython(),priority=pr.currentText(),procedure=proc.toPlainText().strip(),enabled=True,auto_key=""));s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_SCHEDULE_CREATE",details=n.text().strip()));s.commit()
    self.v2110_generate_maintenance(quiet=True);self.refresh()

def v2110_edit_schedule(self):
    sid=_selected_id(getattr(self,"v2110_schedules",None));
    if not sid:return
    with Session() as s:obj=s.get(MaintenanceSchedule,sid)
    if not obj:return
    d,t,n,fr,it,due,pr,proc=_schedule_dialog(self,obj)
    if d.exec()!=QDialog.Accepted or not n.text().strip():return
    with Session() as s:x=s.get(MaintenanceSchedule,sid);x.tank_id=t.currentData();x.title=n.text().strip();x.frequency=fr.currentText();x.interval_count=it.value();x.next_due_at=due.dateTime().toPython();x.priority=pr.currentText();x.procedure=proc.toPlainText().strip();x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_SCHEDULE_EDIT",details=f"Schedule #{sid}"));s.commit()
    self.refresh()

def v2110_toggle_schedule(self):
    sid=_selected_id(getattr(self,"v2110_schedules",None));
    if not sid:return
    with Session() as s:x=s.get(MaintenanceSchedule,sid);x.enabled=not x.enabled;x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_SCHEDULE_TOGGLE",details=f"Schedule #{sid} enabled={x.enabled}"));s.commit()
    self.refresh()

def v2110_new_work_order(self):
    d,outer,f=_dialog_shell(self,"New Maintenance Work Order",650);tank=QComboBox();tank.addItem("Store-wide / Unassigned",None)
    with Session() as s:
        for t in s.query(Tank).filter(Tank.active==True).order_by(Tank.name):tank.addItem(t.name,t.id)
    title=QLineEdit();due=QDateTimeEdit(QDateTime.currentDateTime());due.setCalendarPopup(True);priority=QComboBox();priority.addItems(["LOW","NORMAL","HIGH","CRITICAL"]);ass=QComboBox();ass.addItem("Unassigned",None)
    with Session() as s:
        for e in s.query(Employee).filter_by(active=True).order_by(Employee.name):ass.addItem(e.name,e.id)
    proc=QTextEdit();proc.setMaximumHeight(120);notes=QTextEdit();notes.setMaximumHeight(80)
    for lab,w in [("Tank / Asset",tank),("Task",title),("Due",due),("Priority",priority),("Assign To",ass),("Procedure",proc),("Notes",notes)]:f.addRow(lab,w)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    if d.exec()!=QDialog.Accepted or not title.text().strip():return
    with Session() as s:
        t=s.get(Tank,tank.currentData()) if tank.currentData() else None;key=f"MANUAL:{datetime.now():%Y%m%d%H%M%S%f}";s.add(MaintenanceWorkOrder(tank_id=t.id if t else None,tank_name=t.name if t else "",asset_name=t.name if t else "Store",title=title.text().strip(),frequency="ONE-TIME",priority=priority.currentText(),due_at=due.dateTime().toPython(),status="ASSIGNED" if ass.currentData() else "OPEN",assigned_employee_id=ass.currentData(),procedure=proc.toPlainText().strip(),notes=notes.toPlainText().strip(),generated_automatically=False,occurrence_key=key));s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_WORK_ORDER_CREATE",details=title.text().strip()));s.commit()
    self.refresh()

def v2110_assign_work_order(self):
    wid=_selected_id(getattr(self,"v2110_work_orders",None));
    if not wid:return
    d,outer,f=_dialog_shell(self,"Assign Work Order",560);emp=QComboBox();emp.addItem("Unassigned",None)
    with Session() as s:
        for e in s.query(Employee).filter_by(active=True).order_by(Employee.name):emp.addItem(e.name,e.id)
    f.addRow("Employee",emp);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);outer.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(MaintenanceWorkOrder,wid);x.assigned_employee_id=emp.currentData();x.status="ASSIGNED" if emp.currentData() else "OPEN";x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_ASSIGN",details=f"WO #{wid} employee={emp.currentData()}"));s.commit()
    self.refresh()

def v2110_start_work_order(self):
    wid=_selected_id(getattr(self,"v2110_work_orders",None));
    if not wid:return
    with Session() as s:x=s.get(MaintenanceWorkOrder,wid);x.status="IN PROGRESS";x.assigned_employee_id=x.assigned_employee_id or self.e.id;x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_START",details=f"WO #{wid}"));s.commit()
    self.refresh()

def v2110_complete_work_order(self):
    wid=_selected_id(getattr(self,"v2110_work_orders",None));
    if not wid:return
    note,ok=__import__('PySide6.QtWidgets',fromlist=['QInputDialog']).QInputDialog.getMultiLineText(self,"Complete Work Order","Completion notes / work performed:")
    if not ok:return
    with Session() as s:x=s.get(MaintenanceWorkOrder,wid);x.status="COMPLETED";x.completed_by_id=self.e.id;x.completed_at=datetime.now();x.completion_notes=note.strip();x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_COMPLETE",details=f"WO #{wid}: {note.strip()}"));s.commit()
    self.refresh()

def v2110_reopen_work_order(self):
    wid=_selected_id(getattr(self,"v2110_work_orders",None) or getattr(self,"v2110_work_history",None));
    if not wid:return
    with Session() as s:x=s.get(MaintenanceWorkOrder,wid);x.status="OPEN";x.completed_at=None;x.completed_by_id=None;x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_REOPEN",details=f"WO #{wid}"));s.commit()
    self.refresh()

def v2110_generate_maintenance(self,quiet=False):
    try:r=reconcile_maintenance(horizon_hours=0);self.refresh();
    except Exception as ex:QMessageBox.critical(self,"Maintenance Scheduler",str(ex));return
    if not quiet:QMessageBox.information(self,"Maintenance Scheduler",f"Recurring schedules reconciled.\nNew schedules: {r.get('created_schedules',0)}\nNew work orders: {r.get('generated_work_orders',0)}")

def v2110_export_maintenance_pdf(self):
    path,_=QFileDialog.getSaveFileName(self,"Export Maintenance History PDF",f"DPN_Aqua_Labs_Maintenance_{date.today():%Y%m%d}.pdf","PDF (*.pdf)")
    if path:export_maintenance_pdf(path,generated_by=self.e.name);QMessageBox.information(self,"Maintenance Export",f"PDF exported:\n{path}")

def v2110_refresh_maintenance(self):
    if not hasattr(self,"v2110_work_orders"):return
    try:reconcile_maintenance(horizon_hours=0)
    except Exception as ex:_LOG.debug("Maintenance reconcile refresh failed",exc_info=ex)
    now=datetime.now();today_end=datetime.combine(date.today()+timedelta(days=1),datetime.min.time())
    with Session() as s:
        active=s.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.status.in_(list(OPEN_WO))).order_by(MaintenanceWorkOrder.due_at,MaintenanceWorkOrder.id).all();hist=s.query(MaintenanceWorkOrder).order_by(MaintenanceWorkOrder.created_at.desc()).limit(2000).all();sched=s.query(MaintenanceSchedule).order_by(MaintenanceSchedule.tank_id,MaintenanceSchedule.title).all();emps={e.id:e for e in s.query(Employee).all()};tanks={t.id:t for t in s.query(Tank).all()}
        self.v2110_mt_open.setText(str(len(active)));self.v2110_mt_overdue.setText(str(sum(x.due_at<now for x in active)));self.v2110_mt_today.setText(str(sum(now.date()<=x.due_at.date()<today_end.date() for x in active)));self.v2110_mt_complete.setText(str(sum(x.status=="COMPLETED" and x.completed_at and x.completed_at>=now-timedelta(days=30) for x in hist)));self.v2110_mt_sched.setText(str(sum(x.enabled for x in sched)))
        self.v2110_work_orders.setRowCount(len(active))
        for r,x in enumerate(active):ass=emps.get(x.assigned_employee_id);state="OVERDUE" if x.due_at<now and x.status in OPEN_WO else x.status;vals=[f"#{x.id}",x.tank_name or x.asset_name or "Store",x.title,x.frequency,x.priority,x.due_at.strftime("%Y-%m-%d %H:%M"),ass.name if ass else "Unassigned",state,x.created_at.strftime("%Y-%m-%d %H:%M")];[_set(self.v2110_work_orders,r,c,z,x.id,"#FCA5A5" if c==7 and state=="OVERDUE" else None) for c,z in enumerate(vals)]
        self.v2110_schedules.setRowCount(len(sched))
        for r,x in enumerate(sched):t=tanks.get(x.tank_id);vals=[f"#{x.id}",t.name if t else "Store / retired",x.title,x.frequency,x.interval_count,x.next_due_at.strftime("%Y-%m-%d %H:%M") if x.next_due_at else "-",x.priority,"YES" if x.enabled else "NO"];[_set(self.v2110_schedules,r,c,z,x.id) for c,z in enumerate(vals)]
        self.v2110_work_history.setRowCount(len(hist))
        for r,x in enumerate(hist):done=emps.get(x.completed_by_id);vals=[f"#{x.id}",x.tank_name or x.asset_name or "Store",x.title,x.due_at.strftime("%Y-%m-%d %H:%M"),x.status,x.completed_at.strftime("%Y-%m-%d %H:%M") if x.completed_at else "-",done.name if done else "-",x.completion_notes or x.notes or ""];[_set(self.v2110_work_history,r,c,z,x.id) for c,z in enumerate(vals)]

# ---------------- AQUARIUM EDITING ----------------
def tanks_v2110(self):
    w,l=self.page_shell("Aquarium Fleet Administration","Create, edit and retire tanks; correct logged readings with audit history; recurring maintenance follows tank lifecycle automatically")
    bar=QHBoxLayout();
    for text,slot,obj in [("Add Tank",self.v2110_add_tank,"primary"),("Edit Tank",self.v2110_edit_tank,"secondary"),("Retire Tank",self.v2110_retire_tank,"danger"),("Add Manual Reading",self.v2110_add_reading,"secondary"),("Edit Latest Reading",self.v2110_edit_latest_reading,"secondary")]:b=QPushButton(text);b.setObjectName(obj);b.clicked.connect(slot);b.setEnabled(_aquarium_editor(self));bar.addWidget(b)
    bar.addStretch();l.addLayout(bar);self.v2110_tanks=self.modern_table(["ID","Tank","Type","Gallons","Location","Status","Temp","pH","Salinity","Level","Last Reading"]);self.v2110_tanks.itemDoubleClicked.connect(lambda *_:self.v2110_edit_tank());l.addWidget(self.v2110_tanks,1);return w

def _tank_dialog(self,tank=None):
    d,outer,f=_dialog_shell(self,"Edit Tank" if tank else "Add Tank",620);name=QLineEdit(tank.name if tank else "");typ=QComboBox();typ.addItems(["Display","Sales","Quarantine","Hospital","Coral","Propagation","Freshwater","Saltwater","Reef","Holding","Other"]);typ.setCurrentText(tank.tank_type if tank else "Display");gal=QDoubleSpinBox();gal.setRange(0,100000);gal.setValue(tank.capacity_gallons if tank else 0);loc=QLineEdit(tank.location if tank else "");dims=QLineEdit(tank.dimensions if tank else "");lighting=QLineEdit(tank.lighting if tank else "");filtration=QLineEdit(tank.filtration if tank else "");status=QComboBox();status.addItems(["NORMAL","WARNING","CRITICAL","MAINTENANCE","OFFLINE","RETIRED"]);status.setCurrentText(tank.status if tank else "NORMAL");notes=QTextEdit(tank.notes if tank else "");notes.setMaximumHeight(100)
    for lab,w in [("Tank Name",name),("Tank Type",typ),("Capacity (gallons)",gal),("Location",loc),("Dimensions",dims),("Lighting",lighting),("Filtration",filtration),("Status",status),("Notes",notes)]:f.addRow(lab,w)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,name,typ,gal,loc,dims,lighting,filtration,status,notes

def v2110_add_tank(self):
    if not _aquarium_editor(self):return
    d,n,t,g,l,di,li,fi,st,no=_tank_dialog(self)
    if d.exec()!=QDialog.Accepted or not n.text().strip():return
    try:
        with Session() as s:s.add(Tank(name=n.text().strip(),tank_type=t.currentText(),capacity_gallons=g.value(),location=l.text().strip(),dimensions=di.text().strip(),lighting=li.text().strip(),filtration=fi.text().strip(),status=st.currentText(),notes=no.toPlainText().strip(),active=True));s.flush();s.add(Audit(employee_id=self.e.id,action="TANK_CREATE",details=n.text().strip()));reconcile_maintenance(s,horizon_hours=0);s.commit()
    except Exception as ex:QMessageBox.critical(self,"Add Tank",str(ex));return
    self.refresh()

def v2110_edit_tank(self):
    tid=_selected_id(getattr(self,"v2110_tanks",None));
    if not tid:return
    with Session() as s:tank=s.get(Tank,tid)
    if not tank:return
    d,n,t,g,l,di,li,fi,st,no=_tank_dialog(self,tank)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(Tank,tid);x.name=n.text().strip();x.tank_type=t.currentText();x.capacity_gallons=g.value();x.location=l.text().strip();x.dimensions=di.text().strip();x.lighting=li.text().strip();x.filtration=fi.text().strip();x.status=st.currentText();x.notes=no.toPlainText().strip();x.active=st.currentText()!="RETIRED";s.add(Audit(employee_id=self.e.id,action="TANK_EDIT",details=f"Tank #{tid} {x.name}"));s.commit()
    self.refresh()

def v2110_retire_tank(self):
    tid=_selected_id(getattr(self,"v2110_tanks",None));
    if not tid:return
    with Session() as s:t=s.get(Tank,tid);name=t.name if t else str(tid)
    if QMessageBox.question(self,"Retire Tank",f"Retire {name}?\n\nRecurring schedules will be disabled and unfinished tank work orders cancelled. Completed maintenance and reading history will be preserved.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    with Session() as s:t=s.get(Tank,tid);retire_tank_maintenance(s,t,self.e.id);t.active=False;t.status="RETIRED";s.query(Device).filter_by(tank_id=tid).update({Device.tank_id:None},synchronize_session=False);s.add(Audit(employee_id=self.e.id,action="TANK_RETIRED",details=f"Tank #{tid} {name}"));s.commit()
    self.refresh()

def _reading_dialog(self,tank,reading=None):
    d,outer,f=_dialog_shell(self,"Correct Reading" if reading else "Add Manual Reading",560);temp=QDoubleSpinBox();temp.setRange(-50,200);temp.setDecimals(2);ph=QDoubleSpinBox();ph.setRange(0,14);ph.setDecimals(3);sal=QDoubleSpinBox();sal.setRange(0,2);sal.setDecimals(4);level=QDoubleSpinBox();level.setRange(0,200);level.setDecimals(2);notes=QTextEdit(reading.notes if reading else "");notes.setMaximumHeight(100)
    if reading:temp.setValue(reading.temperature);ph.setValue(reading.ph);sal.setValue(reading.salinity);level.setValue(reading.water_level)
    for lab,w in [("Tank",QLabel(tank.name)),("Temperature",temp),("pH",ph),("Salinity",sal),("Water Level",level),("Correction / Manual Note",notes)]:f.addRow(lab,w)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,temp,ph,sal,level,notes

def v2110_add_reading(self):
    tid=_selected_id(getattr(self,"v2110_tanks",None));
    if not tid:return
    with Session() as s:t=s.get(Tank,tid)
    d,a,b,c,e,n=_reading_dialog(self,t)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:s.add(Reading(tank_id=tid,temperature=a.value(),ph=b.value(),salinity=c.value(),water_level=e.value(),source="MANUAL",notes=n.toPlainText().strip(),corrected_by_id=self.e.id,updated_at=datetime.now()));s.add(Audit(employee_id=self.e.id,action="TANK_READING_MANUAL",details=f"Manual reading for tank #{tid}: {n.toPlainText().strip()}"));s.commit()
    self.refresh()

def v2110_edit_latest_reading(self):
    tid=_selected_id(getattr(self,"v2110_tanks",None));
    if not tid:return
    with Session() as s:t=s.get(Tank,tid);r=s.query(Reading).filter_by(tank_id=tid).order_by(Reading.created_at.desc()).first()
    if not r:QMessageBox.information(self,"Reading","No reading exists for this tank.");return
    d,a,b,c,e,n=_reading_dialog(self,t,r)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(Reading,r.id);before=f"T={x.temperature},pH={x.ph},S={x.salinity},L={x.water_level}";x.temperature=a.value();x.ph=b.value();x.salinity=c.value();x.water_level=e.value();x.source="CORRECTED";x.notes=n.toPlainText().strip();x.corrected_by_id=self.e.id;x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="TANK_READING_CORRECT",details=f"Reading #{x.id} {before} -> T={x.temperature},pH={x.ph},S={x.salinity},L={x.water_level}; {x.notes}"));s.commit()
    self.refresh()

def thresholds_v2110(self):
    w,l=self.page_shell("Tank Threshold Administration","Add, edit or remove warning and critical operating limits for every monitored tank")
    bar=QHBoxLayout();
    for text,slot in [("Add Threshold",self.v2110_add_threshold),("Edit Selected",self.v2110_edit_threshold),("Delete Selected",self.v2110_delete_threshold)]:b=QPushButton(text);b.clicked.connect(slot);b.setEnabled(_aquarium_editor(self));bar.addWidget(b)
    bar.addStretch();l.addLayout(bar);self.v2110_thresholds=self.modern_table(["ID","Tank","Metric","Warn Low","Warn High","Critical Low","Critical High","Enabled"]);l.addWidget(self.v2110_thresholds,1);return w

def _threshold_dialog(self,x=None):
    d,outer,f=_dialog_shell(self,"Edit Threshold" if x else "Add Threshold",600);tank=QComboBox();
    with Session() as s:
        for t in s.query(Tank).filter(Tank.active==True).order_by(Tank.name):tank.addItem(t.name,t.id)
    metric=QComboBox();metric.setEditable(True);metric.addItems(["temperature","ph","salinity","salinity_psu","water_level","flow_rate_gph","orp_mv","ec_us_cm","tds_ppm","dissolved_oxygen_mg_l","dissolved_oxygen_percent","leak_detected"]);enabled=QCheckBox();enabled.setChecked(x.enabled if x else True);vals=[]
    if x:tank.setCurrentIndex(max(0,tank.findData(x.tank_id)));metric.setCurrentText(x.metric)
    f.addRow("Tank",tank);f.addRow("Metric",metric)
    for lab,val in [("Warn Low",x.low_warning if x else None),("Warn High",x.high_warning if x else None),("Critical Low",x.low_critical if x else None),("Critical High",x.high_critical if x else None)]:z=QDoubleSpinBox();z.setRange(-10000,10000);z.setDecimals(4);z.setValue(val or 0);vals.append(z);f.addRow(lab,z)
    f.addRow("Enabled",enabled);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,tank,metric,vals,enabled

def v2110_add_threshold(self):
    d,t,m,v,en=_threshold_dialog(self)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:s.add(Threshold(tank_id=t.currentData(),metric=m.currentText().strip(),low_warning=v[0].value(),high_warning=v[1].value(),low_critical=v[2].value(),high_critical=v[3].value(),enabled=en.isChecked()));s.add(Audit(employee_id=self.e.id,action="THRESHOLD_CREATE",details=m.currentText()));s.commit()
    self.refresh()

def v2110_edit_threshold(self):
    tid=_selected_id(getattr(self,"v2110_thresholds",None));
    if not tid:return
    with Session() as s:x=s.get(Threshold,tid)
    d,t,m,v,en=_threshold_dialog(self,x)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(Threshold,tid);x.tank_id=t.currentData();x.metric=m.currentText().strip();x.low_warning=v[0].value();x.high_warning=v[1].value();x.low_critical=v[2].value();x.high_critical=v[3].value();x.enabled=en.isChecked();s.add(Audit(employee_id=self.e.id,action="THRESHOLD_EDIT",details=f"Threshold #{tid}"));s.commit()
    self.refresh()

def v2110_delete_threshold(self):
    tid=_selected_id(getattr(self,"v2110_thresholds",None));
    if not tid:return
    if QMessageBox.question(self,"Delete Threshold",f"Delete threshold #{tid}?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    with Session() as s:x=s.get(Threshold,tid);s.delete(x);s.add(Audit(employee_id=self.e.id,action="THRESHOLD_DELETE",details=f"Threshold #{tid}"));s.commit()
    self.refresh()

def alerts_v2110(self):
    w,l=self.page_shell("Aquarium Alert Administration","Review, edit, acknowledge or remove operational alerts with full audit logging")
    bar=QHBoxLayout();
    for text,slot in [("Edit Alert",self.v2110_edit_alert),("Acknowledge",self.v2110_ack_alert),("Delete Alert",self.v2110_delete_alert)]:b=QPushButton(text);b.clicked.connect(slot);b.setEnabled(_aquarium_editor(self));bar.addWidget(b)
    bar.addStretch();l.addLayout(bar);self.v2110_alerts=self.modern_table(["ID","Severity","Tank","Message","Created","Acknowledged"]);l.addWidget(self.v2110_alerts,1);return w

def v2110_edit_alert(self):
    aid=_selected_id(getattr(self,"v2110_alerts",None));
    if not aid:return
    with Session() as s:a=s.get(Alert,aid)
    d,outer,f=_dialog_shell(self,"Edit Alert",600);sev=QComboBox();sev.addItems(["INFO","WARNING","CRITICAL"]);sev.setCurrentText(a.severity);msg=QTextEdit(a.message);msg.setMaximumHeight(120);ack=QCheckBox();ack.setChecked(a.acknowledged);f.addRow("Severity",sev);f.addRow("Message",msg);f.addRow("Acknowledged",ack);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);outer.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:a=s.get(Alert,aid);a.severity=sev.currentText();a.message=msg.toPlainText().strip();a.acknowledged=ack.isChecked();s.add(Audit(employee_id=self.e.id,action="ALERT_EDIT",details=f"Alert #{aid}"));s.commit()
    self.refresh()

def v2110_ack_alert(self):
    aid=_selected_id(getattr(self,"v2110_alerts",None));
    if aid:
        with Session() as s:a=s.get(Alert,aid);a.acknowledged=True;s.add(Audit(employee_id=self.e.id,action="ALERT_ACK",details=f"Alert #{aid}"));s.commit()
        self.refresh()

def v2110_delete_alert(self):
    aid=_selected_id(getattr(self,"v2110_alerts",None));
    if not aid:return
    if QMessageBox.question(self,"Delete Alert",f"Delete alert #{aid}? The deletion remains in the audit log.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    with Session() as s:a=s.get(Alert,aid);s.delete(a);s.add(Audit(employee_id=self.e.id,action="ALERT_DELETE",details=f"Deleted alert #{aid}"));s.commit()
    self.refresh()

def v2110_refresh_aquarium(self):
    with Session() as s:
        if hasattr(self,"v2110_tanks"):
            tanks=s.query(Tank).filter(Tank.active==True).order_by(Tank.name).all();self.v2110_tanks.setRowCount(len(tanks))
            for r,t in enumerate(tanks):rd=s.query(Reading).filter_by(tank_id=t.id).order_by(Reading.created_at.desc()).first();vals=[f"#{t.id}",t.name,t.tank_type,f"{t.capacity_gallons:g}",t.location,t.status,rd.temperature if rd else "-",rd.ph if rd else "-",rd.salinity if rd else "-",rd.water_level if rd else "-",rd.created_at.strftime("%Y-%m-%d %H:%M") if rd else "-"];[_set(self.v2110_tanks,r,c,z,t.id) for c,z in enumerate(vals)]
        if hasattr(self,"v2110_thresholds"):
            rows=s.query(Threshold).order_by(Threshold.tank_id,Threshold.metric).all();tanks={t.id:t for t in s.query(Tank).all()};self.v2110_thresholds.setRowCount(len(rows))
            for r,x in enumerate(rows):vals=[f"#{x.id}",tanks.get(x.tank_id).name if tanks.get(x.tank_id) else "Retired / missing",x.metric,x.low_warning,x.high_warning,x.low_critical,x.high_critical,"YES" if x.enabled else "NO"];[_set(self.v2110_thresholds,r,c,z,x.id) for c,z in enumerate(vals)]
        if hasattr(self,"v2110_alerts"):
            rows=s.query(Alert).order_by(Alert.created_at.desc()).limit(1000).all();tanks={t.id:t for t in s.query(Tank).all()};self.v2110_alerts.setRowCount(len(rows))
            for r,x in enumerate(rows):vals=[f"#{x.id}",x.severity,tanks.get(x.tank_id).name if tanks.get(x.tank_id) else "Facility",x.message,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),"YES" if x.acknowledged else "NO"];[_set(self.v2110_alerts,r,c,z,x.id,"#FCA5A5" if c==1 and x.severity=="CRITICAL" else None) for c,z in enumerate(vals)]

# ---------------- PAGE / REFRESH OVERLAY ----------------
def page_v2110(self,name):
    mapping={"Time Clock":time_clock_v2110,"End of Day":end_of_day_v2110,"Reports":reports_v2110,"Maintenance":maintenance_v2110,"Tanks":tanks_v2110,"Thresholds":thresholds_v2110,"Alerts":alerts_v2110}
    if name in mapping:return mapping[name](self)
    return self._v2110_old_page(name)

def refresh_v2110(self,*a,**kw):
    result=self._v2110_old_refresh(*a,**kw);page=getattr(self,"current_page","")
    try:
        if page=="Time Clock":self.v2110_refresh_time_clock()
        elif page=="End of Day":self.v2110_refresh_eod()
        elif page=="Reports":self.v2110_refresh_reports()
        elif page=="Maintenance":self.v2110_refresh_maintenance()
        elif page in {"Tanks","Thresholds","Alerts"}:self.v2110_refresh_aquarium()
    except Exception as ex:_LOG.warning("v2.11.1 page refresh failed for %s: %s",page,ex)
    return result

def apply_modern_ui_v2110(Main):
    Main._v2110_old_page=Main.page;Main.page=page_v2110;Main._v2110_old_refresh=Main.refresh;Main.refresh=refresh_v2110
    for name,obj in list(globals().items()):
        if name.startswith("v2110_") and callable(obj):setattr(Main,name,obj)
    # Replace core employee clock methods so every path records terminal identity.
    Main.clock_in=v2110_clock_in;Main.clock_out=v2110_clock_out
