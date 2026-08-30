"""DPN Aqua Labs v2.4 — advanced operations, administration and usability layer.

This overlay focuses on workflow correctness and day-to-day usability. It fixes
inventory selection/editing, adds safe delete/archive flows, modernizes timeclock,
devices, automation, notifications, maintenance, history, administration and end-of-day.
"""
from __future__ import annotations
import logging
from datetime import datetime, date, timedelta
import sys
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QDateTime
from .db import *
from .modern_ui import _money, _set_item, _dialog_shell


_LOG = logging.getLogger(__name__)
V24_STYLE = r'''
/* v2.4 operations workspace */
QFrame#v24Command{background:#0B0E14;border:1px solid #2B3140;border-radius:14px}
QFrame#v24Hero{background:#11111A;border:1px solid #403153;border-radius:17px}
QFrame#v24Danger{background:#1C0E12;border:1px solid #5A232C;border-radius:13px}
QFrame#v24Success{background:#0B1812;border:1px solid #28513C;border-radius:13px}
QLabel#v24Big{font-size:28px;font-weight:950;color:#F5F0FF}
QLabel#v24State{font-size:12px;font-weight:900;padding:5px 9px;border-radius:10px;background:#201831;color:#DDCAFF}
QPushButton#v24Primary{background:#8B5CF6;color:#FFF;border:0;border-radius:10px;min-height:38px;font-weight:900;padding:0 16px}
QPushButton#v24DangerButton{background:#38151C;color:#FFB4BC;border:1px solid #702A36;border-radius:10px;min-height:38px;font-weight:850;padding:0 14px}
QPushButton#v24SuccessButton{background:#123022;color:#A7F3C3;border:1px solid #285A3F;border-radius:10px;min-height:38px;font-weight:850;padding:0 14px}
QToolButton#v24Tool{min-width:38px;min-height:36px;background:#11141C;border:1px solid #303543;border-radius:9px}
QLineEdit#v24Search{min-height:40px;border-radius:10px;font-size:13px;padding-left:12px}
QComboBox#v24Filter{min-height:40px;border-radius:10px}
QTableWidget#v24Table{background:#090B10;border:1px solid #292E3A;border-radius:12px;selection-background-color:#33204F}
QTabBar::tab{min-height:37px;padding:0 16px}
'''

ADMIN_ROLES={"Admin","Administrator","Owner","Owner / Executive","General Manager","Store Manager","Operations Manager","Manager"}
MANAGER_ROLES=ADMIN_ROLES|{"Inventory Manager","Aquatics Manager","Sales Lead","Auditor"}


def _button(text, slot, kind=""):
    b=QPushButton(text)
    if kind: b.setObjectName(kind)
    b.clicked.connect(slot)
    return b


def _id_from_table(table, col=0):
    """Robust row id extraction that works regardless of which cell was clicked."""
    if table is None:return None
    rows=table.selectionModel().selectedRows() if table.selectionModel() else []
    r=rows[0].row() if rows else table.currentRow()
    if r is None or r<0:return None
    # Search the whole row for user data, then fallback to column text.
    for c in range(table.columnCount()):
        it=table.item(r,c)
        if it and it.data(Qt.UserRole) is not None:
            try:return int(it.data(Qt.UserRole))
            except:return it.data(Qt.UserRole)
    it=table.item(r,col)
    if not it:return None
    txt=it.text().replace("#","").strip()
    try:return int(txt)
    except:return None


def _confirm(parent,title,text, destructive=False):
    box=QMessageBox(parent);box.setWindowTitle(title);box.setText(text);box.setIcon(QMessageBox.Warning if destructive else QMessageBox.Question)
    box.setStandardButtons(QMessageBox.Yes|QMessageBox.No);box.setDefaultButton(QMessageBox.No)
    return box.exec()==QMessageBox.Yes


def _has_manager_access(self):return getattr(self.e,"role","") in MANAGER_ROLES

def _has_admin_access(self):return getattr(self.e,"role","") in ADMIN_ROLES

# ---------- INVENTORY / PRODUCT SYSTEM ----------
def v24_selected_product_id(self):
    pid=_id_from_table(getattr(self,"it",None))
    if pid:return pid
    # Last-resort lookup by selected SKU so a visible selected product is always editable.
    t=getattr(self,"it",None)
    if t and t.currentRow()>=0 and t.item(t.currentRow(),0):
        sku=t.item(t.currentRow(),0).text().strip()
        with Session() as s:
            p=s.query(Product).filter_by(sku=sku).first()
            return p.id if p else None
    return None


def v24_edit_product(self,*_):
    pid=v24_selected_product_id(self)
    if not pid:
        QMessageBox.information(self,"Inventory","Select a product row first. You can click anywhere on the row, then choose Edit Product.")
        return
    # v2.3 editor supports rich product metadata and images.
    return self.v24_old_edit_product(pid)


def v24_archive_product(self):
    pid=v24_selected_product_id(self)
    if not pid:QMessageBox.information(self,"Inventory","Select a product first.");return
    with Session() as s:
        p=s.get(Product,pid); prof=s.query(ProductProfile).filter_by(product_id=pid).first()
        if not p:return
        if not prof:prof=ProductProfile(product_id=pid);s.add(prof)
        new_state=not bool(prof.active);prof.active=new_state
        s.add(Audit(employee_id=self.e.id,action="PRODUCT_STATUS",details=f"Product #{pid} active={new_state}"));s.commit()
    self.refresh()


def v24_delete_product(self):
    pid=v24_selected_product_id(self)
    if not pid:QMessageBox.information(self,"Inventory","Select a product first.");return
    with Session() as s:
        p=s.get(Product,pid)
        if not p:return
        history=s.query(SaleItem).filter_by(product_id=pid).count()
        held=s.query(HeldSaleItem).filter_by(product_id=pid).count()
        po=s.query(PurchaseItem).filter_by(product_id=pid).count()
        if history or held or po:
            QMessageBox.warning(self,"Delete Product",f"{p.name} has transaction or purchasing history and cannot be hard-deleted without damaging records. Use Archive instead.")
            return
        name=p.name
    if not _confirm(self,"Delete Product",f"Permanently delete {name}? This cannot be undone.",True):return
    with Session() as s:
        s.query(ProductProfile).filter_by(product_id=pid).delete();s.query(ProductMeta).filter_by(product_id=pid).delete();s.query(StockAdjustment).filter_by(product_id=pid).delete();p=s.get(Product,pid);s.delete(p);s.add(Audit(employee_id=self.e.id,action="PRODUCT_DELETE",details=f"Deleted product #{pid} {name}"));s.commit()
    self.refresh()


def inventory_v24(self):
    w,l=self.page_shell("Product & Inventory Command Center","Visual merchandising, stock control, pricing, replenishment and full product lifecycle management",[("＋ New Product",self.add_product,"primary")])
    cards=QHBoxLayout();
    for title,attr,sub in [("Active SKUs","inv_skus","Sellable catalog"),("Units On Hand","inv_units","Across catalog"),("Retail Value","inv_retail","Current stock value"),("Low / Out","inv_low","Needs replenishment")]:
        f,v=self.stat_card(title,"0",sub,title=="Active SKUs");setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards)
    cmd=QFrame();cmd.setObjectName("v24Command");h=QHBoxLayout(cmd);self.inv_search=QLineEdit();self.inv_search.setObjectName("v24Search");self.inv_search.setPlaceholderText("Search name, SKU, barcode, brand, tag, location or department…");self.inv_search.setClearButtonEnabled(True);self.inv_search.textChanged.connect(self.refresh);h.addWidget(self.inv_search,1);self.inv_stock_filter=QComboBox();self.inv_stock_filter.setObjectName("v24Filter");self.inv_stock_filter.addItems(["All Stock","Low / Out","In Stock"]);self.inv_stock_filter.currentTextChanged.connect(self.refresh);h.addWidget(self.inv_stock_filter);h.addWidget(_button("Edit Product",self.v24_edit_product,"v24Primary"));h.addWidget(_button("Adjust Stock",self.adjust_stock));h.addWidget(_button("Archive / Restore",self.v24_archive_product));h.addWidget(_button("Delete",self.v24_delete_product,"v24DangerButton"));l.addWidget(cmd)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    left=QFrame();left.setObjectName("v23Inspector");lv=QVBoxLayout(left);self.it=self.modern_table(["SKU","Product","Brand","Department","Category","Location","On Hand","Target","Reorder","Cost","Price","Margin","Status"]);self.it.setObjectName("v24Table");self.it.itemSelectionChanged.connect(self.v23_inventory_detail);self.it.itemDoubleClicked.connect(lambda *_:self.v24_edit_product());lv.addWidget(self.it);split.addWidget(left)
    right=QFrame();right.setObjectName("v23Inspector");rv=QVBoxLayout(right);self.v23_inv_image=QLabel("NO PRODUCT IMAGE");self.v23_inv_image.setObjectName("v23Image");self.v23_inv_image.setAlignment(Qt.AlignCenter);self.v23_inv_image.setFixedHeight(240);rv.addWidget(self.v23_inv_image);self.v23_inv_title=QLabel("Select a product");self.v23_inv_title.setObjectName("v23Title");self.v23_inv_title.setWordWrap(True);rv.addWidget(self.v23_inv_title);self.v23_inv_meta=QLabel("Click a row to inspect inventory details.");self.v23_inv_meta.setObjectName("subtitle");self.v23_inv_meta.setWordWrap(True);rv.addWidget(self.v23_inv_meta);self.v23_inv_desc=QLabel("");self.v23_inv_desc.setObjectName("subtitle");self.v23_inv_desc.setWordWrap(True);rv.addWidget(self.v23_inv_desc);rv.addStretch();rv.addWidget(_button("Edit Full Product Profile",self.v24_edit_product,"v24Primary"));rv.addWidget(_button("Adjust Inventory",self.adjust_stock));split.addWidget(right);split.setSizes([1080,370]);l.addWidget(split,1)
    return w

# ---------- CUSTOMERS ----------
def v24_delete_customer(self):
    cid=self.v23_selected_customer_id() if hasattr(self,"v23_selected_customer_id") else None
    if not cid:QMessageBox.information(self,"Customers","Select a customer first.");return
    with Session() as s:
        c=s.get(Customer,cid)
        if not c:return
        if c.name=="Walk-In Customer":QMessageBox.warning(self,"Customers","The system Walk-In Customer cannot be deleted.");return
        name=c.name
    if not _confirm(self,"Delete Customer",f"Permanently remove {name}'s customer profile and personal data? Historical sales will be retained but detached from the customer.",True):return
    with Session() as s:
        # Retain accounting history while removing personally identifying CRM data.
        s.query(Sale).filter_by(customer_id=cid).update({Sale.customer_id:None},synchronize_session=False)
        s.query(SpecialOrder).filter_by(customer_id=cid).update({SpecialOrder.customer_id:None},synchronize_session=False)
        s.query(HeldSale).filter_by(customer_id=cid).update({HeldSale.customer_id:None},synchronize_session=False)
        s.query(CustomerInteraction).filter_by(customer_id=cid).delete();s.query(CustomerAquarium).filter_by(customer_id=cid).delete();s.query(CustomerProfile).filter_by(customer_id=cid).delete();s.query(CustomerAccount).filter_by(customer_id=cid).delete();c=s.get(Customer,cid);s.delete(c);s.add(Audit(employee_id=self.e.id,action="CUSTOMER_DELETE",details=f"Deleted customer #{cid} profile: {name}"));s.commit()
    self.refresh()


def customers_v24(self):
    w=self.v24_old_customers()
    try:
        # Add a privacy/delete control to the customer hero without rebuilding proven CRM UI.
        hero=self.v23_cust_name.parentWidget()
        lay=hero.layout() if hero else None
        if lay:lay.addWidget(_button("Delete Customer",self.v24_delete_customer,"v24DangerButton"))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return w

# ---------- TIME CLOCK ----------
def time_clock_v24(self):
    w,l=self.page_shell("Workforce Time Center","Fast clock-in/out, live staffing, shift review and manager time-entry corrections")
    hero=QFrame();hero.setObjectName("v24Hero");h=QHBoxLayout(hero);copy=QVBoxLayout();self.v24_clock_status=QLabel("Checking shift status…");self.v24_clock_status.setObjectName("v24Big");self.v19_clock_status=self.v24_clock_status;copy.addWidget(self.v24_clock_status);self.v24_clock_detail=QLabel("Your current shift and today's hours will appear here.");self.v24_clock_detail.setObjectName("subtitle");copy.addWidget(self.v24_clock_detail);h.addLayout(copy,1);h.addWidget(_button("Clock In",self.clock_in,"v24SuccessButton"));h.addWidget(_button("Clock Out",self.clock_out,"v24DangerButton"));l.addWidget(hero)
    cards=QHBoxLayout();a,self.v19_clocked_in=self.stat_card("Clocked In","0","Working now",True);cards.addWidget(a);b,self.v19_today_hours=self.stat_card("Your Hours","0.0","Today");cards.addWidget(b);c,self.v24_week_hours=self.stat_card("Your Week","0.0","Last 7 days");cards.addWidget(c);d,self.v24_open_shifts=self.stat_card("Open Shifts","0","Need clock-out review");cards.addWidget(d);l.addLayout(cards)
    bar=QFrame();bar.setObjectName("v24Command");bh=QHBoxLayout(bar);self.v24_time_search=QLineEdit();self.v24_time_search.setObjectName("v24Search");self.v24_time_search.setPlaceholderText("Search employee or status…");self.v24_time_search.textChanged.connect(self.refresh);bh.addWidget(self.v24_time_search,1);self.v24_time_filter=QComboBox();self.v24_time_filter.addItems(["All Entries","Open Shifts","Closed Shifts","Today","Last 7 Days"]);self.v24_time_filter.currentTextChanged.connect(self.refresh);bh.addWidget(self.v24_time_filter);bh.addWidget(_button("Add Entry",self.v24_add_time_entry));bh.addWidget(_button("Edit",self.v24_edit_time_entry));bh.addWidget(_button("Delete",self.v24_delete_time_entry,"v24DangerButton"));l.addWidget(bar)
    f,v=self.panel("Time Entries","Managers can correct missed punches; every correction is written to the audit log.");self.v19_time_entries=self.modern_table(["ID","Employee","Clock In","Clock Out","Hours","Status","Notes"]);self.v19_time_entries.setObjectName("v24Table");self.v19_time_entries.itemDoubleClicked.connect(lambda *_:self.v24_edit_time_entry());v.addWidget(self.v19_time_entries);l.addWidget(f,1);return w


def v24_add_time_entry(self):
    if not _has_manager_access(self):QMessageBox.warning(self,"Time Clock","Manager access required.");return
    d,outer,f=_dialog_shell(self,"Add Time Entry",600);emp=QComboBox();
    with Session() as s:
        for e in s.query(Employee).filter_by(active=True).order_by(Employee.name):emp.addItem(e.name,e.id)
    cin=QDateTimeEdit(QDateTime.currentDateTime());cin.setCalendarPopup(True);cout=QDateTimeEdit(QDateTime.currentDateTime());cout.setCalendarPopup(True);closed=QCheckBox("Entry is closed / clocked out");notes=QTextEdit();notes.setMaximumHeight(90)
    for lab,x in [("Employee",emp),("Clock in",cin),("Clock out",cout),("",closed),("Manager note",notes)]:f.addRow(lab,x)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        x=TimeEntry(employee_id=emp.currentData(),clock_in=cin.dateTime().toPython(),clock_out=cout.dateTime().toPython() if closed.isChecked() else None,status="CLOSED" if closed.isChecked() else "OPEN",notes=notes.toPlainText().strip());s.add(x);s.add(Audit(employee_id=self.e.id,action="TIME_ENTRY_CREATE",details=f"Manual time entry for employee #{emp.currentData()}"));s.commit()
    self.refresh()


def v24_edit_time_entry(self):
    if not _has_manager_access(self):QMessageBox.warning(self,"Time Clock","Manager access required.");return
    tid=_id_from_table(getattr(self,"v19_time_entries",None));
    if not tid:QMessageBox.information(self,"Time Clock","Select a time entry first.");return
    with Session() as s:x=s.get(TimeEntry,tid)
    if not x:return
    d,outer,f=_dialog_shell(self,f"Edit Time Entry #{tid}",600);cin=QDateTimeEdit(QDateTime(x.clock_in));cin.setCalendarPopup(True);cout=QDateTimeEdit(QDateTime(x.clock_out or datetime.now()));cout.setCalendarPopup(True);closed=QCheckBox("Closed / clocked out");closed.setChecked(x.status=="CLOSED");notes=QTextEdit(x.notes or "");notes.setMaximumHeight(100)
    for lab,z in [("Clock in",cin),("Clock out",cout),("",closed),("Correction note",notes)]:f.addRow(lab,z)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        x=s.get(TimeEntry,tid);x.clock_in=cin.dateTime().toPython();x.clock_out=cout.dateTime().toPython() if closed.isChecked() else None;x.status="CLOSED" if closed.isChecked() else "OPEN";x.notes=notes.toPlainText().strip();s.add(Audit(employee_id=self.e.id,action="TIME_ENTRY_EDIT",details=f"Edited time entry #{tid}"));s.commit()
    self.refresh()


def v24_delete_time_entry(self):
    if not _has_admin_access(self):QMessageBox.warning(self,"Time Clock","Administrative access required to delete time entries.");return
    tid=_id_from_table(getattr(self,"v19_time_entries",None));
    if not tid:QMessageBox.information(self,"Time Clock","Select a time entry first.");return
    if not _confirm(self,"Delete Time Entry",f"Delete time entry #{tid}? The deletion itself will remain in the audit log.",True):return
    with Session() as s:x=s.get(TimeEntry,tid);s.delete(x);s.add(Audit(employee_id=self.e.id,action="TIME_ENTRY_DELETE",details=f"Deleted time entry #{tid}"));s.commit()
    self.refresh()

# ---------- DEVICES ----------
def devices_v24(self):
    w,l=self.page_shell("Device & Gateway Operations","Add, edit, remove and supervise aquarium sensors, controllers, pumps, gateways and life-support devices",[("＋ Add Device",self.v24_add_device,"primary")])
    cards=QHBoxLayout();a,self.v24_dev_total=self.stat_card("Devices","0","Registered",True);cards.addWidget(a);b,self.v24_dev_online=self.stat_card("Online","0","Reporting now");cards.addWidget(b);c,self.v24_dev_offline=self.stat_card("Offline","0","Needs review");cards.addWidget(c);d,self.v24_dev_disabled=self.stat_card("Disabled","0","Excluded");cards.addWidget(d);l.addLayout(cards)
    bar=QFrame();bar.setObjectName("v24Command");h=QHBoxLayout(bar);self.v24_device_search=QLineEdit();self.v24_device_search.setObjectName("v24Search");self.v24_device_search.setPlaceholderText("Search device, type, tank or MQTT topic…");self.v24_device_search.textChanged.connect(self.refresh);h.addWidget(self.v24_device_search,1);self.v24_device_filter=QComboBox();self.v24_device_filter.addItems(["All Devices","Online","Offline","Enabled","Disabled"]);self.v24_device_filter.currentTextChanged.connect(self.refresh);h.addWidget(self.v24_device_filter);h.addWidget(_button("Edit",self.v24_edit_device,"v24Primary"));h.addWidget(_button("Enable / Disable",self.v24_toggle_device));h.addWidget(_button("Delete",self.v24_delete_device,"v24DangerButton"));l.addWidget(bar)
    f,v=self.panel("Device Registry","Double-click any device to edit its identity, tank assignment, topic and enabled state.");self.dv=self.modern_table(["ID","Device","Type","Tank","MQTT Topic","Enabled","Online","Last Seen"]);self.dv.setObjectName("v24Table");self.dv.itemDoubleClicked.connect(lambda *_:self.v24_edit_device());v.addWidget(self.dv);l.addWidget(f,1);return w


def _device_dialog(self,device=None):
    d,outer,f=_dialog_shell(self,"Edit Device" if device else "Add Device",600);name=QLineEdit(device.name if device else "");typ=QComboBox();typ.addItems(["DPN AquaNode Controller","MQTT Gateway","Temperature Sensor","pH Sensor","ORP Sensor","EC/TDS Sensor","Dissolved Oxygen Sensor","Salinity Sensor","Water Level Sensor","Flow Sensor","Leak Sensor","Heater","Chiller","Return Pump","ATO","Doser","Light Controller","Power Monitor","Other"]);typ.setCurrentText(device.device_type if device else "MQTT Gateway");tank=QComboBox();tank.addItem("Unassigned",None)
    with Session() as s:
        for t in s.query(Tank).order_by(Tank.name):tank.addItem(t.name,t.id)
    if device:
        i=tank.findData(device.tank_id);tank.setCurrentIndex(i if i>=0 else 0)
    topic=QLineEdit(device.topic if device else "dpn/aqua/device/");enabled=QCheckBox("Device enabled");enabled.setChecked(device.enabled if device else True)
    for lab,x in [("Device name",name),("Device type",typ),("Tank / system",tank),("MQTT topic",topic),("",enabled)]:f.addRow(lab,x)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,name,typ,tank,topic,enabled


def v24_add_device(self):
    d,name,typ,tank,topic,en=_device_dialog(self)
    if d.exec()!=QDialog.Accepted:return
    if not name.text().strip() or not topic.text().strip():QMessageBox.warning(self,"Devices","Name and MQTT topic are required.");return
    try:
        with Session() as s:s.add(Device(name=name.text().strip(),device_type=typ.currentText(),tank_id=tank.currentData(),topic=topic.text().strip(),enabled=en.isChecked(),online=False));s.add(Audit(employee_id=self.e.id,action="DEVICE_CREATE",details=name.text().strip()));s.commit()
    except Exception as ex:QMessageBox.critical(self,"Devices",str(ex));return
    self.refresh()


def v24_edit_device(self):
    did=_id_from_table(getattr(self,"dv",None));
    if not did:QMessageBox.information(self,"Devices","Select a device first.");return
    with Session() as s:x=s.get(Device,did)
    if not x:return
    d,name,typ,tank,topic,en=_device_dialog(self,x)
    if d.exec()!=QDialog.Accepted:return
    try:
        with Session() as s:x=s.get(Device,did);x.name=name.text().strip();x.device_type=typ.currentText();x.tank_id=tank.currentData();x.topic=topic.text().strip();x.enabled=en.isChecked();s.add(Audit(employee_id=self.e.id,action="DEVICE_EDIT",details=f"Device #{did}"));s.commit()
    except Exception as ex:QMessageBox.critical(self,"Devices",str(ex));return
    self.refresh()


def v24_toggle_device(self):
    did=_id_from_table(getattr(self,"dv",None));
    if not did:return
    with Session() as s:x=s.get(Device,did);x.enabled=not x.enabled;s.add(Audit(employee_id=self.e.id,action="DEVICE_STATUS",details=f"Device #{did} enabled={x.enabled}"));s.commit()
    self.refresh()


def v24_delete_device(self):
    did=_id_from_table(getattr(self,"dv",None));
    if not did:QMessageBox.information(self,"Devices","Select a device first.");return
    with Session() as s:x=s.get(Device,did);name=x.name if x else f"#{did}"
    if not _confirm(self,"Delete Device",f"Delete {name} and its credentials, queued commands and maintenance tasks?",True):return
    with Session() as s:
        s.query(DeviceCredential).filter_by(device_id=did).delete();s.query(EquipmentCommand).filter_by(device_id=did).delete();s.query(Maintenance).filter_by(device_id=did).delete();x=s.get(Device,did);s.delete(x);s.add(Audit(employee_id=self.e.id,action="DEVICE_DELETE",details=f"Deleted device #{did} {name}"));s.commit()
    self.refresh()

# ---------- AUTOMATION ----------
AUTOMATION_TEMPLATES=[
("Critical high temperature","temperature > critical_high","alert:CRITICAL; heater:OFF; chiller:ON"),
("Critical low temperature","temperature < critical_low","alert:CRITICAL; heater:ON; chiller:OFF"),
("Low water level protection","water_level < critical_low","alert:CRITICAL; return_pump:OFF; ato:ON"),
("High water level","water_level > critical_high","alert:WARNING; ato:OFF"),
("pH out of range","ph < low_warning OR ph > high_warning","alert:WARNING"),
("Salinity deviation","salinity < low_warning OR salinity > high_warning","alert:WARNING"),
("Gateway offline","device.online == false for 120s","alert:CRITICAL; notify:all"),
("Leak detected","leak == true","alert:CRITICAL; return_pump:OFF; ato:OFF; notify:all"),
("Maintenance reminder","maintenance.due <= 3 days","alert:INFO; notify:maintenance"),
]

def automation_v24(self):
    w,l=self.page_shell("Automation Studio","Build, test and manage supervisory aquarium rules with reusable safety templates",[("＋ New Rule",self.v24_add_rule,"primary")])
    bar=QFrame();bar.setObjectName("v24Command");h=QHBoxLayout(bar);self.v24_auto_search=QLineEdit();self.v24_auto_search.setObjectName("v24Search");self.v24_auto_search.setPlaceholderText("Search rules, conditions or actions…");self.v24_auto_search.textChanged.connect(self.refresh);h.addWidget(self.v24_auto_search,1);self.v24_template=QComboBox();self.v24_template.addItem("Rule Templates…",None)
    for x in AUTOMATION_TEMPLATES:self.v24_template.addItem(x[0],x)
    h.addWidget(self.v24_template);h.addWidget(_button("Create From Template",self.v24_rule_from_template));h.addWidget(_button("Edit",self.v24_edit_rule));h.addWidget(_button("Duplicate",self.v24_duplicate_rule));h.addWidget(_button("Enable / Disable",self.v24_toggle_rule));h.addWidget(_button("Delete",self.v24_delete_rule,"v24DangerButton"));l.addWidget(bar)
    f,v=self.panel("Automation Rules","Rules are supervisory logic. Independent physical safety interlocks should remain authoritative.");self.ar=self.modern_table(["ID","Rule","Tank","Condition","Action","Enabled"]);self.ar.setObjectName("v24Table");self.ar.itemDoubleClicked.connect(lambda *_:self.v24_edit_rule());v.addWidget(self.ar);l.addWidget(f,1);return w


def _rule_dialog(self,x=None,preset=None):
    d,outer,f=_dialog_shell(self,"Edit Automation Rule" if x else "New Automation Rule",700);name=QLineEdit(x.name if x else (preset[0] if preset else ""));tank=QComboBox();tank.addItem("All / Facility",None)
    with Session() as s:
        for t in s.query(Tank).order_by(Tank.name):tank.addItem(t.name,t.id)
    if x:
        i=tank.findData(x.tank_id);tank.setCurrentIndex(i if i>=0 else 0)
    cond=QTextEdit(x.condition if x else (preset[1] if preset else ""));cond.setMaximumHeight(110);act=QTextEdit(x.action if x else (preset[2] if preset else ""));act.setMaximumHeight(110);en=QCheckBox("Rule enabled");en.setChecked(x.enabled if x else True)
    for lab,z in [("Rule name",name),("Tank scope",tank),("Condition",cond),("Action pipeline",act),("",en)]:f.addRow(lab,z)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,name,tank,cond,act,en


def v24_add_rule(self,preset=None):
    d,n,t,c,a,e=_rule_dialog(self,preset=preset)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:s.add(AutomationRule(name=n.text().strip(),tank_id=t.currentData(),condition=c.toPlainText().strip(),action=a.toPlainText().strip(),enabled=e.isChecked()));s.add(Audit(employee_id=self.e.id,action="AUTOMATION_CREATE",details=n.text().strip()));s.commit()
    self.refresh()

def v24_rule_from_template(self):
    p=self.v24_template.currentData() if hasattr(self,"v24_template") else None
    if p:self.v24_add_rule(p)

def v24_edit_rule(self):
    rid=_id_from_table(getattr(self,"ar",None));
    if not rid:QMessageBox.information(self,"Automation","Select a rule first.");return
    with Session() as s:x=s.get(AutomationRule,rid)
    d,n,t,c,a,e=_rule_dialog(self,x)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(AutomationRule,rid);x.name=n.text().strip();x.tank_id=t.currentData();x.condition=c.toPlainText().strip();x.action=a.toPlainText().strip();x.enabled=e.isChecked();s.add(Audit(employee_id=self.e.id,action="AUTOMATION_EDIT",details=f"Rule #{rid}"));s.commit()
    self.refresh()

def v24_duplicate_rule(self):
    rid=_id_from_table(getattr(self,"ar",None));
    if not rid:return
    with Session() as s:x=s.get(AutomationRule,rid);s.add(AutomationRule(name=x.name+" (Copy)",tank_id=x.tank_id,condition=x.condition,action=x.action,enabled=False));s.add(Audit(employee_id=self.e.id,action="AUTOMATION_DUPLICATE",details=f"Rule #{rid}"));s.commit()
    self.refresh()

def v24_toggle_rule(self):
    rid=_id_from_table(getattr(self,"ar",None));
    if not rid:return
    with Session() as s:x=s.get(AutomationRule,rid);x.enabled=not x.enabled;s.add(Audit(employee_id=self.e.id,action="AUTOMATION_STATUS",details=f"Rule #{rid} enabled={x.enabled}"));s.commit()
    self.refresh()

def v24_delete_rule(self):
    rid=_id_from_table(getattr(self,"ar",None));
    if not rid:return
    if not _confirm(self,"Delete Automation Rule",f"Delete automation rule #{rid}?",True):return
    with Session() as s:x=s.get(AutomationRule,rid);s.delete(x);s.add(Audit(employee_id=self.e.id,action="AUTOMATION_DELETE",details=f"Deleted rule #{rid}"));s.commit()
    self.refresh()

# ---------- ALERTS + DESTINATIONS ----------
def notifications_v24(self):
    w,l=self.page_shell("Alert Routing & Escalation","Manage every destination used for aquarium, store and system alerts",[("＋ Add Destination",self.v24_add_endpoint,"primary")])
    cards=QHBoxLayout();a,self.v24_nt_total=self.stat_card("Destinations","0","Configured",True);cards.addWidget(a);b,self.v24_nt_enabled=self.stat_card("Enabled","0","Active routes");cards.addWidget(b);c,self.v24_nt_disabled=self.stat_card("Disabled","0","Paused routes");cards.addWidget(c);l.addLayout(cards)
    bar=QFrame();bar.setObjectName("v24Command");h=QHBoxLayout(bar);self.v24_nt_search=QLineEdit();self.v24_nt_search.setObjectName("v24Search");self.v24_nt_search.setPlaceholderText("Search destination name, type or address…");self.v24_nt_search.textChanged.connect(self.refresh);h.addWidget(self.v24_nt_search,1);h.addWidget(_button("Edit",self.v24_edit_endpoint));h.addWidget(_button("Enable / Disable",self.v24_toggle_endpoint));h.addWidget(_button("Test",self.v24_test_endpoint));h.addWidget(_button("Delete",self.v24_delete_endpoint,"v24DangerButton"));l.addWidget(bar)
    f,v=self.panel("Delivery Destinations","Supports local logs, email, SMS gateways, Discord/Slack/Teams webhooks, generic webhooks, push, PagerDuty-style endpoints and custom HTTP routes.");self.nt=self.modern_table(["ID","Name","Type","Destination","Enabled","State"]);self.nt.setObjectName("v24Table");self.nt.itemDoubleClicked.connect(lambda *_:self.v24_edit_endpoint());v.addWidget(self.nt);l.addWidget(f,1);return w

ENDPOINT_TYPES=["LOCAL","EMAIL","SMS","DISCORD_WEBHOOK","SLACK_WEBHOOK","TEAMS_WEBHOOK","WEBHOOK","PUSH","PAGERDUTY","HTTP_API","SYSLOG"]
def _endpoint_dialog(self,x=None):
    d,outer,f=_dialog_shell(self,"Edit Alert Destination" if x else "Add Alert Destination",620);n=QLineEdit(x.name if x else "");typ=QComboBox();typ.addItems(ENDPOINT_TYPES);typ.setCurrentText(x.endpoint_type if x else "EMAIL");dest=QLineEdit(x.destination if x else "");en=QCheckBox("Destination enabled");en.setChecked(x.enabled if x else True);f.addRow("Name",n);f.addRow("Destination type",typ);f.addRow("Address / URL / route",dest);f.addRow("",en);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);outer.addWidget(bb);return d,n,typ,dest,en

def v24_add_endpoint(self):
    d,n,t,x,e=_endpoint_dialog(self)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:s.add(NotificationEndpoint(name=n.text().strip(),endpoint_type=t.currentText(),destination=x.text().strip(),enabled=e.isChecked()));s.add(Audit(employee_id=self.e.id,action="ALERT_DESTINATION_CREATE",details=n.text().strip()));s.commit()
    self.refresh()

def v24_edit_endpoint(self):
    nid=_id_from_table(getattr(self,"nt",None));
    if not nid:QMessageBox.information(self,"Alert Routing","Select a destination first.");return
    with Session() as s:x=s.get(NotificationEndpoint,nid)
    d,n,t,z,e=_endpoint_dialog(self,x)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(NotificationEndpoint,nid);x.name=n.text().strip();x.endpoint_type=t.currentText();x.destination=z.text().strip();x.enabled=e.isChecked();s.add(Audit(employee_id=self.e.id,action="ALERT_DESTINATION_EDIT",details=f"Endpoint #{nid}"));s.commit()
    self.refresh()

def v24_toggle_endpoint(self):
    nid=_id_from_table(getattr(self,"nt",None));
    if not nid:return
    with Session() as s:x=s.get(NotificationEndpoint,nid);x.enabled=not x.enabled;s.add(Audit(employee_id=self.e.id,action="ALERT_DESTINATION_STATUS",details=f"Endpoint #{nid} enabled={x.enabled}"));s.commit()
    self.refresh()

def v24_test_endpoint(self):
    nid=_id_from_table(getattr(self,"nt",None));
    if not nid:return
    with Session() as s:x=s.get(NotificationEndpoint,nid);desc=f"{x.endpoint_type}: {x.destination}" if x else "Unknown"
    QMessageBox.information(self,"Alert Route Test",f"A test event has been staged for:\n{desc}\n\nProvider-specific delivery must be configured for this destination type.")
    with Session() as s:s.add(Audit(employee_id=self.e.id,action="ALERT_DESTINATION_TEST",details=f"Endpoint #{nid}"));s.commit()

def v24_delete_endpoint(self):
    nid=_id_from_table(getattr(self,"nt",None));
    if not nid:return
    if not _confirm(self,"Delete Alert Destination",f"Delete alert destination #{nid}?",True):return
    with Session() as s:x=s.get(NotificationEndpoint,nid);s.delete(x);s.add(Audit(employee_id=self.e.id,action="ALERT_DESTINATION_DELETE",details=f"Endpoint #{nid}"));s.commit()
    self.refresh()


def v24_clear_alerts(self):
    with Session() as s:count=s.query(Alert).filter_by(acknowledged=False).count()
    if not count:QMessageBox.information(self,"Alerts","There are no active alerts to clear.");return
    if not _confirm(self,"Clear Active Alerts",f"Acknowledge and clear {count} active alert(s)? This keeps them in history."):return
    with Session() as s:s.query(Alert).filter_by(acknowledged=False).update({Alert.acknowledged:True},synchronize_session=False);s.add(Audit(employee_id=self.e.id,action="ALERTS_CLEAR",details=f"Cleared {count} active alerts"));s.commit()
    self.refresh()


def v24_delete_alert_history(self):
    if not _has_admin_access(self):QMessageBox.warning(self,"Alerts","Administrative access required.");return
    if not _confirm(self,"Delete Alert History","Permanently delete acknowledged alert history? Active alerts will remain.",True):return
    with Session() as s:n=s.query(Alert).filter_by(acknowledged=True).delete();s.add(Audit(employee_id=self.e.id,action="ALERT_HISTORY_DELETE",details=f"Deleted {n} acknowledged alerts"));s.commit()
    self.refresh()

# ---------- MAINTENANCE ----------
def maintenance_v24(self):
    w,l=self.page_shell("Maintenance Operations","Plan preventive maintenance, track overdue work, record completion and preserve service history",[("＋ New Work Order",self.v24_add_maintenance,"primary")])
    cards=QHBoxLayout();a,self.v24_mt_open=self.stat_card("Open","0","Scheduled work",True);cards.addWidget(a);b,self.v24_mt_overdue=self.stat_card("Overdue","0","Immediate attention");cards.addWidget(b);c,self.v24_mt_due=self.stat_card("Due Soon","0","Next 7 days");cards.addWidget(c);d,self.v24_mt_done=self.stat_card("Completed","0","Recorded tasks");cards.addWidget(d);l.addLayout(cards)
    bar=QFrame();bar.setObjectName("v24Command");h=QHBoxLayout(bar);self.v24_mt_search=QLineEdit();self.v24_mt_search.setObjectName("v24Search");self.v24_mt_search.setPlaceholderText("Search device, task, status or notes…");self.v24_mt_search.textChanged.connect(self.refresh);h.addWidget(self.v24_mt_search,1);self.v24_mt_filter=QComboBox();self.v24_mt_filter.addItems(["All Tasks","Open","Due Soon","Overdue","Completed"]);self.v24_mt_filter.currentTextChanged.connect(self.refresh);h.addWidget(self.v24_mt_filter);h.addWidget(_button("Edit",self.v24_edit_maintenance));h.addWidget(_button("Complete",self.v24_complete_maintenance,"v24SuccessButton"));h.addWidget(_button("Reopen",self.v24_reopen_maintenance));h.addWidget(_button("Delete",self.v24_delete_maintenance,"v24DangerButton"));l.addWidget(bar)
    f,v=self.panel("Maintenance Work Orders","Use notes for procedures, parts used, technician observations and follow-up requirements.");self.mt=self.modern_table(["ID","Device","Task","Due","Status","Notes"]);self.mt.setObjectName("v24Table");self.mt.itemDoubleClicked.connect(lambda *_:self.v24_edit_maintenance());v.addWidget(self.mt);l.addWidget(f,1);return w


def _maintenance_dialog(self,x=None):
    d,outer,f=_dialog_shell(self,"Edit Maintenance Work Order" if x else "New Maintenance Work Order",650);dev=QComboBox()
    with Session() as s:
        for z in s.query(Device).order_by(Device.name):dev.addItem(z.name,z.id)
    if x:
        i=dev.findData(x.device_id);dev.setCurrentIndex(i if i>=0 else 0)
    title=QLineEdit(x.title if x else "");due=QDateTimeEdit(QDateTime(x.due_at if x else datetime.now()+timedelta(days=30)));due.setCalendarPopup(True);status=QComboBox();status.addItems(["OPEN","IN PROGRESS","WAITING PARTS","COMPLETED","CANCELLED"]);status.setCurrentText(x.status if x else "OPEN");notes=QTextEdit(x.notes if x else "");notes.setMaximumHeight(150)
    for lab,z in [("Device",dev),("Task / work order",title),("Due",due),("Status",status),("Procedure / notes",notes)]:f.addRow(lab,z)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb);return d,dev,title,due,status,notes

def v24_add_maintenance(self):
    d,dev,t,due,st,n=_maintenance_dialog(self)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=Maintenance(device_id=dev.currentData(),title=t.text().strip(),due_at=due.dateTime().toPython(),status=st.currentText(),notes=n.toPlainText().strip());s.add(x);s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_CREATE",details=t.text().strip()));s.commit()
    self.refresh()

def v24_edit_maintenance(self):
    mid=_id_from_table(getattr(self,"mt",None));
    if not mid:QMessageBox.information(self,"Maintenance","Select a work order first.");return
    with Session() as s:x=s.get(Maintenance,mid)
    d,dev,t,due,st,n=_maintenance_dialog(self,x)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(Maintenance,mid);x.device_id=dev.currentData();x.title=t.text().strip();x.due_at=due.dateTime().toPython();x.status=st.currentText();x.notes=n.toPlainText().strip();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_EDIT",details=f"Work order #{mid}"));s.commit()
    self.refresh()

def v24_complete_maintenance(self):
    mid=_id_from_table(getattr(self,"mt",None));
    if not mid:return
    note,ok=QInputDialog.getMultiLineText(self,"Complete Maintenance","Completion / service notes:")
    if not ok:return
    with Session() as s:x=s.get(Maintenance,mid);x.status="COMPLETED";x.notes=((x.notes or "")+f"\nCompleted {datetime.now():%Y-%m-%d %H:%M} by {self.e.name}: {note}").strip();s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_COMPLETE",details=f"Work order #{mid}: {note}"));s.commit()
    self.refresh()

def v24_reopen_maintenance(self):
    mid=_id_from_table(getattr(self,"mt",None));
    if not mid:return
    with Session() as s:x=s.get(Maintenance,mid);x.status="OPEN";s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_REOPEN",details=f"Work order #{mid}"));s.commit()
    self.refresh()

def v24_delete_maintenance(self):
    mid=_id_from_table(getattr(self,"mt",None));
    if not mid:return
    if not _confirm(self,"Delete Maintenance Work Order",f"Delete work order #{mid}?",True):return
    with Session() as s:x=s.get(Maintenance,mid);s.delete(x);s.add(Audit(employee_id=self.e.id,action="MAINTENANCE_DELETE",details=f"Work order #{mid}"));s.commit()
    self.refresh()

# ---------- HISTORY ----------
def history_v24(self):
    w,l=self.page_shell("Operations History & Forensics","Unified timeline for telemetry, alerts, equipment commands, stock movement, maintenance and administrative activity")
    tabs=QTabWidget()
    tele=QWidget();tv=QVBoxLayout(tele);row=QHBoxLayout();self.hist_tank=QComboBox();self.hist_metric=QComboBox();self.hist_metric.addItems(["temperature","ph","salinity","water_level"]);row.addWidget(QLabel("Tank"));row.addWidget(self.hist_tank);row.addWidget(QLabel("Metric"));row.addWidget(self.hist_metric);row.addWidget(_button("Load Trend",self.load_graph,"v24Primary"));row.addStretch();tv.addLayout(row);self.chart=__import__("app.main",fromlist=["TelemetryChart"]).TelemetryChart();tv.addWidget(self.chart);self.hist_table=self.modern_table(["Time","Temperature","pH","Salinity","Water Level"]);tv.addWidget(self.hist_table);tabs.addTab(tele,"Telemetry")
    for title,attr,headers in [("Alerts","v24_hist_alerts",["ID","Time","Severity","Tank","Message","Acknowledged"]),("Equipment Commands","v24_hist_commands",["ID","Time","Device","Command","Result","Payload"]),("Stock Movement","v24_hist_stock",["ID","Time","Product","Change","Reason","Employee","Notes"]),("Maintenance","v24_hist_maintenance",["ID","Due","Device","Task","Status","Notes"]),("Audit Trail","v24_hist_audit",["ID","Time","Employee","Action","Details"])]:
        tab=QWidget();vv=QVBoxLayout(tab);t=self.modern_table(headers);t.setObjectName("v24Table");setattr(self,attr,t);vv.addWidget(t);tabs.addTab(tab,title)
    l.addWidget(tabs,1);return w

# ---------- END OF DAY ----------
def end_of_day_v24(self):
    w,l=self.page_shell("End-of-Day Operations","Guided financial close, register verification, variance review and immutable daily closeout history")
    hero=QFrame();hero.setObjectName("v24Hero");hv=QHBoxLayout(hero);copy=QVBoxLayout();x=QLabel("DAILY CLOSE CONTROL");x.setObjectName("eyebrow");copy.addWidget(x);self.v24_eod_state=QLabel("Review today's business before posting closeout");self.v24_eod_state.setObjectName("v24Big");copy.addWidget(self.v24_eod_state);sub=QLabel("Close open drawers, verify refunds and payment totals, count physical cash, then post the final daily snapshot.");sub.setObjectName("subtitle");sub.setWordWrap(True);copy.addWidget(sub);hv.addLayout(copy,1);l.addWidget(hero)
    cards=QHBoxLayout();a,self.v19_eod_sales=self.stat_card("Gross Sales","$0.00","Completed today",True);cards.addWidget(a);b,self.v19_eod_refunds=self.stat_card("Refunds","$0.00","Today");cards.addWidget(b);c,self.v19_eod_cash=self.stat_card("Cash Sales","$0.00","Today");cards.addWidget(c);d,self.v19_eod_card=self.stat_card("Card Sales","$0.00","Today");cards.addWidget(d);e,self.v24_eod_tx=self.stat_card("Transactions","0","Completed");cards.addWidget(e);l.addLayout(cards)
    split=QSplitter(Qt.Horizontal);left=QFrame();left.setObjectName("v23Inspector");lv=QVBoxLayout(left);tt=QLabel("Closeout Checklist");tt.setObjectName("section");lv.addWidget(tt);self.v24_eod_drawers=QCheckBox("All cash drawers are closed");self.v24_eod_refund_review=QCheckBox("Refunds / voids reviewed");self.v24_eod_orders=QCheckBox("Open orders / deposits reviewed");self.v24_eod_alerts=QCheckBox("Critical operational alerts reviewed");lv.addWidget(self.v24_eod_drawers);lv.addWidget(self.v24_eod_refund_review);lv.addWidget(self.v24_eod_orders);lv.addWidget(self.v24_eod_alerts);form=QFormLayout();self.v19_counted_cash=QDoubleSpinBox();self.v19_counted_cash.setRange(0,9999999);self.v19_counted_cash.setPrefix("$");self.v24_expected_cash=QLabel("$0.00");self.v24_variance=QLabel("$0.00");self.v19_counted_cash.valueChanged.connect(self.v24_update_variance);self.v19_eod_notes=QTextEdit();self.v19_eod_notes.setMaximumHeight(100);form.addRow("Expected cash",self.v24_expected_cash);form.addRow("Counted cash",self.v19_counted_cash);form.addRow("Live variance",self.v24_variance);form.addRow("Manager notes",self.v19_eod_notes);lv.addLayout(form);lv.addWidget(_button("Post Final Closeout",self.v24_post_eod,"v24Primary"));lv.addStretch();split.addWidget(left);right=QFrame();right.setObjectName("v23Inspector");rv=QVBoxLayout(right);t=QLabel("Closeout History");t.setObjectName("section");rv.addWidget(t);self.v19_eod_history=self.modern_table(["Date","Closed","Gross","Refunds","Cash","Card","Expected","Counted","Variance","Manager"]);rv.addWidget(self.v19_eod_history);split.addWidget(right);split.setSizes([430,950]);l.addWidget(split,1);return w


def v24_update_variance(self,*_):
    try:
        expected=float(self.v24_expected_cash.text().replace("$","").replace(",","") or 0);self.v24_variance.setText(_money(self.v19_counted_cash.value()-expected))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def v24_post_eod(self):
    if not _has_manager_access(self):QMessageBox.warning(self,"End of Day","Manager access required.");return
    checks=[self.v24_eod_drawers,self.v24_eod_refund_review,self.v24_eod_orders,self.v24_eod_alerts]
    if not all(x.isChecked() for x in checks):QMessageBox.warning(self,"End of Day","Complete every closeout checklist item before posting.");return
    return self.post_eod()

# ---------- ADMIN ----------
def audit_v24(self):
    w,l=self.page_shell("Audit & Security Activity","Searchable immutable operational trail covering sales, users, devices, inventory, alerts and administrative changes")
    bar=QFrame();bar.setObjectName("v24Command");h=QHBoxLayout(bar);self.v24_audit_search=QLineEdit();self.v24_audit_search.setObjectName("v24Search");self.v24_audit_search.setPlaceholderText("Search action, employee or details…");self.v24_audit_search.textChanged.connect(self.refresh);h.addWidget(self.v24_audit_search,1);self.v24_audit_filter=QComboBox();self.v24_audit_filter.addItems(["All Activity","Users","Inventory","Customers","Devices","Automation","Alerts","Maintenance","Time Clock","End of Day"]);self.v24_audit_filter.currentTextChanged.connect(self.refresh);h.addWidget(self.v24_audit_filter);h.addWidget(_button("Refresh",self.refresh));l.addWidget(bar);f,v=self.panel("Audit Trail","Newest events first. Destructive operations are recorded before/after data changes where practical.");self.audit=self.modern_table(["ID","Time","Employee","Action","Details"]);self.audit.setObjectName("v24Table");v.addWidget(self.audit);l.addWidget(f,1);return w


def v24_delete_employee(self):
    if not _has_admin_access(self):QMessageBox.warning(self,"Team Management","Administrative access required.");return
    eid=_id_from_table(getattr(self,"et",None));
    if not eid:QMessageBox.information(self,"Team Management","Select a team member first.");return
    if eid==self.e.id:QMessageBox.warning(self,"Team Management","You cannot delete your own signed-in account.");return
    with Session() as s:e=s.get(Employee,eid);name=e.name if e else str(eid);deps=s.query(Sale).filter_by(employee_id=eid).count()+s.query(Audit).filter_by(employee_id=eid).count()+s.query(TimeEntry).filter_by(employee_id=eid).count()
    if deps:QMessageBox.warning(self,"Delete Employee",f"{name} has historical business records. Disable the account instead so history remains attributable.");return
    if not _confirm(self,"Delete Employee",f"Permanently delete {name}'s user account?",True):return
    with Session() as s:e=s.get(Employee,eid);s.delete(e);s.add(Audit(employee_id=self.e.id,action="USER_DELETE",details=f"Deleted user #{eid} {name}"));s.commit()
    self.refresh()


def employees_v24(self):
    w=self.v24_old_employees()
    try:
        # Add destructive account lifecycle control to the command bar.
        bars=w.findChildren(QFrame,"command")
        if bars:bars[0].layout().addWidget(_button("Delete User",self.v24_delete_employee,"v24DangerButton"))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return w

# ---------- REFRESH ----------
def refresh_v24(self,*args,**kwargs):
    # Preserve proven v2.3 refresh and then populate v2.4-only views with stable ids.
    self._v24_old_refresh(*args,**kwargs)
    try:
        with Session() as s:
            products=s.query(Product).all()
            if hasattr(self,"it") and self.it.columnCount()==13:
                q=self.inv_search.text().strip().lower() if hasattr(self,"inv_search") else "";sf=self.inv_stock_filter.currentText() if hasattr(self,"inv_stock_filter") else "All Stock";rows=[]
                for p in products:
                    pr=s.query(ProductProfile).filter_by(product_id=p.id).first();hay=f"{p.sku} {p.barcode} {p.name} {p.category} {getattr(pr,'brand','')} {getattr(pr,'department','')} {getattr(pr,'tags','')} {getattr(pr,'location','')}".lower()
                    if q and q not in hay:continue
                    if sf=="Low / Out" and p.quantity>p.reorder_point:continue
                    if sf=="In Stock" and p.quantity<=0:continue
                    rows.append((p,pr))
                self.it.setRowCount(len(rows))
                for r,(p,pr) in enumerate(rows):
                    margin=((p.price-p.cost)/p.price*100) if p.price else 0;status="OUT" if p.quantity<=0 else ("LOW" if p.quantity<=p.reorder_point else ("ARCHIVED" if pr and not pr.active else "OK"));vals=[p.sku,p.name,getattr(pr,"brand","") or "—",getattr(pr,"department","") or "—",p.category,getattr(pr,"location","") or "—",p.quantity,getattr(pr,"target_stock",0) or 0,p.reorder_point,_money(p.cost),_money(p.price),f"{margin:.1f}%",status]
                    for c,val in enumerate(vals):_set_item(self.it,r,c,val,p.id) # id on every cell fixes selection ambiguity
                if hasattr(self,"inv_skus"):self.inv_skus.setText(str(sum(not (pr and not pr.active) for _,pr in rows)));self.inv_units.setText(f"{sum(p.quantity for p in products):,}");self.inv_retail.setText(_money(sum(p.quantity*p.price for p in products)));self.inv_low.setText(str(sum(p.quantity<=p.reorder_point for p in products)))
            if hasattr(self,"v19_time_entries") and self.v19_time_entries.columnCount()==7:
                rows=s.query(TimeEntry).order_by(TimeEntry.clock_in.desc()).limit(500).all();q=self.v24_time_search.text().strip().lower() if hasattr(self,"v24_time_search") else "";flt=self.v24_time_filter.currentText() if hasattr(self,"v24_time_filter") else "All Entries";out=[];now=datetime.now();week=now-timedelta(days=7);today=datetime.combine(date.today(),datetime.min.time())
                for x in rows:
                    e=s.get(Employee,x.employee_id);hay=f"{e.name if e else ''} {x.status} {x.notes}".lower()
                    if q and q not in hay:continue
                    if flt=="Open Shifts" and x.status!="OPEN":continue
                    if flt=="Closed Shifts" and x.status!="CLOSED":continue
                    if flt=="Today" and x.clock_in<today:continue
                    if flt=="Last 7 Days" and x.clock_in<week:continue
                    out.append((x,e))
                self.v19_time_entries.setRowCount(len(out))
                for r,(x,e) in enumerate(out):
                    end=x.clock_out or now;hrs=max(0,(end-x.clock_in).total_seconds()/3600);vals=[x.id,e.name if e else f"Employee #{x.employee_id}",x.clock_in.strftime("%Y-%m-%d %H:%M"),x.clock_out.strftime("%Y-%m-%d %H:%M") if x.clock_out else "—",f"{hrs:.2f}",x.status,x.notes]
                    for c,val in enumerate(vals):_set_item(self.v19_time_entries,r,c,val,x.id)
                mine=s.query(TimeEntry).filter(TimeEntry.employee_id==self.e.id,TimeEntry.clock_in>=today).all();todayhrs=sum(((x.clock_out or now)-x.clock_in).total_seconds()/3600 for x in mine);wk=s.query(TimeEntry).filter(TimeEntry.employee_id==self.e.id,TimeEntry.clock_in>=week).all();weekhrs=sum(((x.clock_out or now)-x.clock_in).total_seconds()/3600 for x in wk);openmine=next((x for x in mine if x.status=="OPEN"),None);openall=s.query(TimeEntry).filter_by(status="OPEN").count();self.v19_clocked_in.setText(str(openall));self.v19_today_hours.setText(f"{todayhrs:.2f}");self.v24_week_hours.setText(f"{weekhrs:.2f}");self.v24_open_shifts.setText(str(openall));self.v24_clock_status.setText("CLOCKED IN" if openmine else "CLOCKED OUT");self.v24_clock_detail.setText((f"Shift started {openmine.clock_in:%I:%M %p}" if openmine else "Ready to start your next shift")+f"  •  Today {todayhrs:.2f} hrs")
            if hasattr(self,"dv") and self.dv.columnCount()==8:
                rows=s.query(Device).order_by(Device.name).all();q=self.v24_device_search.text().strip().lower() if hasattr(self,"v24_device_search") else "";flt=self.v24_device_filter.currentText() if hasattr(self,"v24_device_filter") else "All Devices";out=[]
                for x in rows:
                    tank=s.get(Tank,x.tank_id);hay=f"{x.name} {x.device_type} {tank.name if tank else ''} {x.topic}".lower()
                    if q and q not in hay:continue
                    if flt=="Online" and not x.online:continue
                    if flt=="Offline" and x.online:continue
                    if flt=="Enabled" and not x.enabled:continue
                    if flt=="Disabled" and x.enabled:continue
                    out.append((x,tank))
                self.dv.setRowCount(len(out))
                for r,(x,tank) in enumerate(out):
                    vals=[x.id,x.name,x.device_type,tank.name if tank else "Unassigned",x.topic,"YES" if x.enabled else "NO","ONLINE" if x.online else "OFFLINE",x.last_seen.strftime("%Y-%m-%d %H:%M:%S") if x.last_seen else "Never"]
                    for c,val in enumerate(vals):_set_item(self.dv,r,c,val,x.id)
                self.v24_dev_total.setText(str(len(rows)));self.v24_dev_online.setText(str(sum(x.online for x in rows)));self.v24_dev_offline.setText(str(sum(not x.online for x in rows)));self.v24_dev_disabled.setText(str(sum(not x.enabled for x in rows)))
            if hasattr(self,"ar") and self.ar.columnCount()==6:
                rows=s.query(AutomationRule).order_by(AutomationRule.name).all();q=self.v24_auto_search.text().strip().lower() if hasattr(self,"v24_auto_search") else "";rows=[x for x in rows if not q or q in f"{x.name} {x.condition} {x.action}".lower()];self.ar.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    tank=s.get(Tank,x.tank_id) if x.tank_id else None;vals=[x.id,x.name,tank.name if tank else "Facility / All",x.condition,x.action,"YES" if x.enabled else "NO"]
                    for c,val in enumerate(vals):_set_item(self.ar,r,c,val,x.id)
            if hasattr(self,"nt") and self.nt.columnCount()==6:
                rows=s.query(NotificationEndpoint).order_by(NotificationEndpoint.name).all();q=self.v24_nt_search.text().strip().lower() if hasattr(self,"v24_nt_search") else "";rows2=[x for x in rows if not q or q in f"{x.name} {x.endpoint_type} {x.destination}".lower()];self.nt.setRowCount(len(rows2))
                for r,x in enumerate(rows2):
                    vals=[x.id,x.name,x.endpoint_type,x.destination,"YES" if x.enabled else "NO","READY" if x.enabled else "DISABLED"]
                    for c,val in enumerate(vals):_set_item(self.nt,r,c,val,x.id)
                self.v24_nt_total.setText(str(len(rows)));self.v24_nt_enabled.setText(str(sum(x.enabled for x in rows)));self.v24_nt_disabled.setText(str(sum(not x.enabled for x in rows)))
            if hasattr(self,"mt") and self.mt.columnCount()==6:
                rows=s.query(Maintenance).order_by(Maintenance.due_at).all();q=self.v24_mt_search.text().strip().lower() if hasattr(self,"v24_mt_search") else "";flt=self.v24_mt_filter.currentText() if hasattr(self,"v24_mt_filter") else "All Tasks";now=datetime.now();soon=now+timedelta(days=7);out=[]
                for x in rows:
                    dev=s.get(Device,x.device_id);hay=f"{dev.name if dev else ''} {x.title} {x.status} {x.notes}".lower();over=x.status not in {"COMPLETED","CANCELLED"} and x.due_at<now;due=x.status not in {"COMPLETED","CANCELLED"} and now<=x.due_at<=soon
                    if q and q not in hay:continue
                    if flt=="Open" and x.status in {"COMPLETED","CANCELLED"}:continue
                    if flt=="Due Soon" and not due:continue
                    if flt=="Overdue" and not over:continue
                    if flt=="Completed" and x.status!="COMPLETED":continue
                    out.append((x,dev))
                self.mt.setRowCount(len(out))
                for r,(x,dev) in enumerate(out):
                    vals=[x.id,dev.name if dev else f"Missing device #{x.device_id}",x.title,x.due_at.strftime("%Y-%m-%d %H:%M"),x.status,x.notes]
                    for c,val in enumerate(vals):_set_item(self.mt,r,c,val,x.id)
                self.v24_mt_open.setText(str(sum(x.status not in {"COMPLETED","CANCELLED"} for x in rows)));self.v24_mt_overdue.setText(str(sum(x.status not in {"COMPLETED","CANCELLED"} and x.due_at<now for x in rows)));self.v24_mt_due.setText(str(sum(x.status not in {"COMPLETED","CANCELLED"} and now<=x.due_at<=soon for x in rows)));self.v24_mt_done.setText(str(sum(x.status=="COMPLETED" for x in rows)))
            if hasattr(self,"v24_hist_alerts"):
                al=s.query(Alert).order_by(Alert.created_at.desc()).limit(1000).all();self.v24_hist_alerts.setRowCount(len(al))
                for r,x in enumerate(al):
                    tank=s.get(Tank,x.tank_id) if x.tank_id else None
                    for c,val in enumerate([x.id,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),x.severity,tank.name if tank else "Facility",x.message,"YES" if x.acknowledged else "NO"]):_set_item(self.v24_hist_alerts,r,c,val,x.id)
                cmds=s.query(EquipmentCommand).order_by(EquipmentCommand.created_at.desc()).limit(1000).all();self.v24_hist_commands.setRowCount(len(cmds))
                for r,x in enumerate(cmds):
                    d=s.get(Device,x.device_id)
                    for c,val in enumerate([x.id,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),d.name if d else f"#{x.device_id}",x.command,x.result,x.payload]):_set_item(self.v24_hist_commands,r,c,val,x.id)
                st=s.query(StockAdjustment).order_by(StockAdjustment.created_at.desc()).limit(1000).all();self.v24_hist_stock.setRowCount(len(st))
                for r,x in enumerate(st):
                    p=s.get(Product,x.product_id);e=s.get(Employee,x.employee_id) if x.employee_id else None
                    for c,val in enumerate([x.id,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),p.name if p else f"#{x.product_id}",f"{x.change:+d}",x.reason,e.name if e else "System",x.notes]):_set_item(self.v24_hist_stock,r,c,val,x.id)
                mm=s.query(Maintenance).order_by(Maintenance.due_at.desc()).limit(1000).all();self.v24_hist_maintenance.setRowCount(len(mm))
                for r,x in enumerate(mm):
                    d=s.get(Device,x.device_id)
                    for c,val in enumerate([x.id,x.due_at.strftime("%Y-%m-%d %H:%M"),d.name if d else f"#{x.device_id}",x.title,x.status,x.notes]):_set_item(self.v24_hist_maintenance,r,c,val,x.id)
                aa=s.query(Audit).order_by(Audit.created_at.desc()).limit(1500).all();self.v24_hist_audit.setRowCount(len(aa))
                for r,x in enumerate(aa):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None
                    for c,val in enumerate([x.id,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),e.name if e else "System",x.action,x.details]):_set_item(self.v24_hist_audit,r,c,val,x.id)
            if hasattr(self,"v19_eod_history") and self.v19_eod_history.columnCount()==10:
                today0=datetime.combine(date.today(),datetime.min.time());sales=s.query(Sale).filter(Sale.created_at>=today0,Sale.status=="COMPLETED").all();rets=s.query(Return).filter(Return.created_at>=today0).all();gross=sum(x.total for x in sales);refunds=sum(x.amount for x in rets);cash=sum(x.total for x in sales if x.payment_method=="Cash");card=sum(x.total for x in sales if x.payment_method=="Card");expected=cash-refunds;self.v19_eod_sales.setText(_money(gross));self.v19_eod_refunds.setText(_money(refunds));self.v19_eod_cash.setText(_money(cash));self.v19_eod_card.setText(_money(card));self.v24_eod_tx.setText(str(len(sales)));self.v24_expected_cash.setText(_money(expected));self.v24_update_variance();self.v24_eod_drawers.setChecked(s.query(CashSession).filter_by(status="OPEN").count()==0)
                rows=s.query(EndOfDay).order_by(EndOfDay.closed_at.desc()).limit(365).all();self.v19_eod_history.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[x.business_date,x.closed_at.strftime("%Y-%m-%d %H:%M"),_money(x.gross_sales),_money(x.refunds),_money(x.cash_sales),_money(x.card_sales),_money(x.expected_cash),_money(x.counted_cash),_money(x.variance),e.name if e else "System"]
                    for c,val in enumerate(vals):_set_item(self.v19_eod_history,r,c,val,x.id)
            if hasattr(self,"audit") and self.audit.columnCount()==5:
                rows=s.query(Audit).order_by(Audit.created_at.desc()).limit(2000).all();q=self.v24_audit_search.text().strip().lower() if hasattr(self,"v24_audit_search") else "";flt=self.v24_audit_filter.currentText() if hasattr(self,"v24_audit_filter") else "All Activity";keys={"Users":["USER","PIN","PERMISSION"],"Inventory":["PRODUCT","STOCK","INVENTORY","PURCHASE"],"Customers":["CUSTOMER"],"Devices":["DEVICE","EQUIPMENT"],"Automation":["AUTOMATION"],"Alerts":["ALERT"],"Maintenance":["MAINTENANCE"],"Time Clock":["CLOCK","TIME_ENTRY"],"End of Day":["END_OF_DAY"]};out=[]
                for x in rows:
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;hay=f"{x.action} {x.details} {e.name if e else ''}".lower();
                    if q and q not in hay:continue
                    if flt!="All Activity" and not any(k in x.action.upper() for k in keys.get(flt,[])):continue
                    out.append((x,e))
                self.audit.setRowCount(len(out))
                for r,(x,e) in enumerate(out):
                    for c,val in enumerate([x.id,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),e.name if e else "System",x.action,x.details]):_set_item(self.audit,r,c,val,x.id)
    except Exception as ex:
        print("v2.4 refresh warning:",ex)


def page_v24(self,n):
    mapping={"Inventory":inventory_v24,"Customers":customers_v24,"Time Clock":time_clock_v24,"Devices":devices_v24,"Automation":automation_v24,"Notifications":notifications_v24,"Maintenance":maintenance_v24,"History":history_v24,"End of Day":end_of_day_v24,"Audit Log":audit_v24,"Employees":employees_v24}
    if n in mapping:return mapping[n](self)
    w=self._v24_old_page(n)
    # Fix Alerts page without discarding existing design: add reliable clear/history controls.
    if n=="Alerts":
        try:
            lay=w.layout();bar=QHBoxLayout();bar.addStretch();bar.addWidget(_button("Clear Active Alerts",self.v24_clear_alerts,"v24Primary"));bar.addWidget(_button("Delete Cleared History",self.v24_delete_alert_history,"v24DangerButton"));lay.insertLayout(2,bar)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return w


def apply_modern_ui_v24(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V24_STYLE not in mod.STYLE:mod.STYLE += V24_STYLE
    Main._v24_old_page=Main.page;Main._v24_old_refresh=Main.refresh;Main.v24_old_edit_product=Main.edit_product;Main.v24_old_customers=getattr(Main,"page",None);Main.v24_old_employees=None
    # Capture direct prior page builders where available.
    def old_customers(self):return self._v24_old_page("Customers")
    def old_employees(self):return self._v24_old_page("Employees")
    Main.v24_old_customers=old_customers;Main.v24_old_employees=old_employees
    Main.page=page_v24;Main.refresh=refresh_v24
    Main.v24_selected_product_id=v24_selected_product_id;Main.v24_edit_product=v24_edit_product;Main.v24_archive_product=v24_archive_product;Main.v24_delete_product=v24_delete_product
    Main.v24_delete_customer=v24_delete_customer
    Main.v24_add_time_entry=v24_add_time_entry;Main.v24_edit_time_entry=v24_edit_time_entry;Main.v24_delete_time_entry=v24_delete_time_entry
    Main.v24_add_device=v24_add_device;Main.v24_edit_device=v24_edit_device;Main.v24_toggle_device=v24_toggle_device;Main.v24_delete_device=v24_delete_device
    Main.v24_add_rule=v24_add_rule;Main.v24_rule_from_template=v24_rule_from_template;Main.v24_edit_rule=v24_edit_rule;Main.v24_duplicate_rule=v24_duplicate_rule;Main.v24_toggle_rule=v24_toggle_rule;Main.v24_delete_rule=v24_delete_rule
    Main.v24_add_endpoint=v24_add_endpoint;Main.v24_edit_endpoint=v24_edit_endpoint;Main.v24_toggle_endpoint=v24_toggle_endpoint;Main.v24_test_endpoint=v24_test_endpoint;Main.v24_delete_endpoint=v24_delete_endpoint;Main.v24_clear_alerts=v24_clear_alerts;Main.v24_delete_alert_history=v24_delete_alert_history
    Main.v24_add_maintenance=v24_add_maintenance;Main.v24_edit_maintenance=v24_edit_maintenance;Main.v24_complete_maintenance=v24_complete_maintenance;Main.v24_reopen_maintenance=v24_reopen_maintenance;Main.v24_delete_maintenance=v24_delete_maintenance
    Main.v24_update_variance=v24_update_variance;Main.v24_post_eod=v24_post_eod;Main.v24_delete_employee=v24_delete_employee
