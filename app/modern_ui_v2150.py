"""DPN Aqua Labs v2.15.0 — register customer, cash control and peripherals.

Adds search-first customer attachment with Walk-In reset, deposit drops linked to
drawer/EOD accounting, receipt-printer/cash-drawer hardware integration and a
second-monitor customer display.
"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, date
from pathlib import Path

from PySide6.QtCore import Qt, QStringListModel
from PySide6.QtWidgets import *
from PySide6.QtGui import QPixmap
from reportlab.lib.utils import ImageReader
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .db import *
from .config import save as save_config
from .modern_ui import _money, _set_item, _fit_dialog_to_screen, _dialog_shell
from .modern_ui_v19 import _ensure_account
from .modern_ui_v24 import _button, _has_manager_access
from .modern_ui_v25 import _open_cash_session_for_terminal, _signed_money
from .retail import retail_settings
from .returns_cash_office import void_deposit_drop
from .register_hardware_diagnostics import hardware_diagnostics, normalized_scanner_test
from .register_peripherals import (
    available_printers, drawer_hardware_status, ensure_customer_display,
    kick_cash_drawer, print_receipt_html, receipt_hardware_status, receipt_html,
)

_LOG = logging.getLogger(__name__)


def _active_drops(s, cash_session_id):
    return s.query(CashSafeDrop).filter_by(cash_session_id=cash_session_id, status="POSTED").all()


def _drawer_metrics(s, self, cs):
    # v2.16 central cash-office ledger: includes deposit drops, Safe Cash
    # drawer loans/returns and explicit cash-refund movements exactly once.
    from .returns_cash_office import drawer_metrics
    m=drawer_metrics(s,cs)
    # Compatibility names consumed by the v2.15 widgets.
    m["cash_refunds"]=float(m.get("cash_refund_total",0))+float(m.get("legacy_cash_refunds",0))
    return m


def _setup_customer_search(self):
    if not hasattr(self,"customer") or not isinstance(self.customer,QComboBox): return
    if getattr(self,'_v2170_pos_upgraded',False):
        # v2.17+ owns customer selection; this legacy completer must not mutate it.
        self.customer.setEditable(False);return
    combo=self.customer; combo.setEditable(True); combo.setInsertPolicy(QComboBox.NoInsert); combo.setMinimumWidth(310)
    line=combo.lineEdit(); line.setPlaceholderText("Walk-In Customer — search name, phone, or email…")
    with Session() as s:
        rows=s.query(Customer).order_by(Customer.name).all()
        labels=[]; mapping={}
        for c in rows:
            if c.name=="Walk-In Customer": continue
            extra=" • ".join(x for x in [c.phone,c.email] if x)
            label=f"{c.name} — {extra}" if extra else c.name
            labels.append(label); mapping[label]=c.id
    model=QStringListModel(labels,combo); comp=QCompleter(model,combo); comp.setCaseSensitivity(Qt.CaseInsensitive); comp.setFilterMode(Qt.MatchContains); comp.setCompletionMode(QCompleter.PopupCompletion); combo.setCompleter(comp)
    self._v2150_customer_completion_map=mapping
    try: comp.activated.disconnect()
    except Exception as exc: _LOG.debug("Customer completer had no prior connection to disconnect", exc_info=exc)
    def choose(text):
        cid=mapping.get(str(text)); idx=combo.findData(cid)
        if idx>=0: combo.setCurrentIndex(idx)
    comp.activated[str].connect(choose)
    if not getattr(combo,"_v2150_edit_connected",False):
        def edited(text):
            # Typing starts a new lookup. Until an actual suggestion is chosen,
            # the sale remains Walk-In instead of silently retaining a prior customer.
            combo.blockSignals(True); combo.setCurrentIndex(-1); combo.setEditText(text); combo.blockSignals(False)
            try:self.update_customer_account_card()
            except Exception as exc:_LOG.debug("Customer account card refresh skipped while typing",exc_info=exc)
        line.textEdited.connect(edited); combo._v2150_edit_connected=True
    if combo.currentIndex()<0 and not line.text().strip(): combo.setCurrentIndex(0)


def _reset_walk_in(self):
    if hasattr(self,'v2170_walk_in') and getattr(self,'_v2170_pos_upgraded',False):
        self.v2170_walk_in();return
    if hasattr(self,"customer"):
        idx=next((i for i in range(self.customer.count()) if self.customer.itemData(i) is None),-1)
        if idx<0:self.customer.insertItem(0,'Walk-In Customer',None);idx=0
        self.customer.setCurrentIndex(idx)
        if self.customer.isEditable(): self.customer.setEditText('Walk-In Customer')
    try:self.update_customer_account_card()
    except Exception as exc:_LOG.debug("Walk-In customer account reset refresh failed",exc_info=exc)


def _pos_upgrade(self,w):
    _setup_customer_search(self)
    lay=w.layout()
    per=QFrame();per.setObjectName("v2109Hardware");h=QHBoxLayout(per);h.setContentsMargins(12,8,12,8)
    self.v2150_receipt_status=QLabel("RECEIPT • CHECKING");h.addWidget(self.v2150_receipt_status)
    self.v2150_drawer_hw_status=QLabel("CASH DRAWER • CHECKING");h.addWidget(self.v2150_drawer_hw_status)
    self.v2150_display_status=QLabel("CUSTOMER DISPLAY • CHECKING");h.addWidget(self.v2150_display_status);h.addStretch()
    b=QPushButton("DEPOSIT DROP");b.setObjectName("v23Primary");b.clicked.connect(self.v2150_safe_drop);h.addWidget(b)
    r=QPushButton("Reprint Last Receipt");r.clicked.connect(self.v2150_reprint_last_receipt);h.addWidget(r)
    try: lay.insertWidget(3,per)
    except Exception: lay.insertWidget(1,per)
    ensure_customer_display(self)
    return w


def _cash_page_upgrade(self,w):
    lay=w.layout(); cmd=QFrame();cmd.setObjectName("v24Command");h=QHBoxLayout(cmd)
    self.v2150_safe_drop_live=QLabel("DEPOSIT DROPS: $0.00");self.v2150_safe_drop_live.setObjectName("v23Badge");h.addWidget(self.v2150_safe_drop_live)
    self.v2150_drawer_cash_live=QLabel("PHYSICAL IN DRAWER: $0.00");self.v2150_drawer_cash_live.setObjectName("v23Badge");h.addWidget(self.v2150_drawer_cash_live);h.addStretch()
    h.addWidget(_button("Deposit Drop",self.v2150_safe_drop,"v24Primary"));h.addWidget(_button("Void Selected Drop",self.v2150_void_safe_drop,"v24DangerButton"));lay.insertWidget(1,cmd)
    tabs=w.findChild(QTabWidget)
    if tabs:
        tab=QWidget();v=QVBoxLayout(tab);self.v2150_safe_drops=self.modern_table(["ID","Time","Employee","Amount","Bag / Envelope","Reason","Witness","Status","Notes"]);v.addWidget(self.v2150_safe_drops);tabs.addTab(tab,"Deposit Drops")
    return w


def _reports_upgrade(self,w):
    tabs=w.findChild(QTabWidget)
    if tabs:
        tab=QWidget();v=QVBoxLayout(tab);self.v2150_report_safe_drops=self.modern_table(["Drop","Date","Drawer","Terminal","Employee","Amount","Bag","Reason","Status"]);v.addWidget(self.v2150_report_safe_drops);tabs.addTab(tab,"Deposit Drops")
    return w


def _eod_upgrade(self,w):
    tabs=w.findChild(QTabWidget)
    if tabs:
        tab=QWidget();v=QVBoxLayout(tab);self.v2150_eod_safe_drop_summary=QLabel("Deposit drops today: $0.00");self.v2150_eod_safe_drop_summary.setObjectName("subtitle");v.addWidget(self.v2150_eod_safe_drop_summary);self.v2150_eod_safe_drops=self.modern_table(["Time","Drawer","Terminal","Employee","Amount","Bag","Reason","Status"]);v.addWidget(self.v2150_eod_safe_drops);tabs.addTab(tab,"Deposit Drops")
    return w


def page_v2150(self,n):
    w=self._v2150_old_page(n)
    if n=="POS": return _pos_upgrade(self,w)
    if n=="Cash Drawer": return _cash_page_upgrade(self,w)
    if n=="Reports": return _reports_upgrade(self,w)
    if n=="End of Day": return _eod_upgrade(self,w)
    return w


def v2150_safe_drop(self):
    with Session() as s:
        cs=_open_cash_session_for_terminal(s,self)
        if not cs: QMessageBox.warning(self,"Deposit Drop","Open a cash drawer before posting a safe drop."); return
        m=_drawer_metrics(s,self,cs); expected=m["expected"]
    mgmt=self.config.setdefault("retail_hardware",{}).setdefault("cash_management",{})
    minimum=float(mgmt.get("minimum_float") or 100); threshold=float(mgmt.get("safe_drop_threshold") or 500)
    available=max(0,expected-minimum)
    if available<=0.009:
        QMessageBox.information(self,"Deposit Drop",f"Current expected drawer cash is {_money(expected)}. The configured minimum float is {_money(minimum)}, so no safe drop is available.");return
    suggested=min(available,max(0,expected-threshold)) or available
    d,v,f=_dialog_shell(self,"Post Cash Safe Drop",620)
    intro=QLabel(f"Drawer #{cs.id} currently expects {_money(expected)} physical cash. A safe drop removes cash from the drawer but DOES NOT reduce sales revenue. Minimum drawer float: {_money(minimum)}.");intro.setWordWrap(True);intro.setObjectName("subtitle");f.addRow(intro)
    amount=QDoubleSpinBox();amount.setDecimals(2);amount.setRange(.01,max(.01,available));amount.setPrefix("$");amount.setValue(round(suggested,2));bag=QLineEdit();bag.setPlaceholderText("Safe bag / envelope ID (recommended)");reason=QComboBox();reason.setEditable(True);reason.addItems(["Excess drawer cash","Scheduled safe drop","Shift cash reduction","Manager-directed drop","Other"]);witness=QLineEdit();witness.setPlaceholderText("Optional witness / manager");notes=QTextEdit();notes.setMinimumHeight(100)
    for label,widget in [("Amount",amount),("Bag / Envelope",bag),("Reason",reason),("Witness",witness),("Notes",notes)]:f.addRow(label,widget)
    bb=QDialogButtonBox(QDialogButtonBox.Cancel);bb.rejected.connect(d.reject);post=_button("POST SAFE DROP",d.accept,"v24Primary");bb.addButton(post,QDialogButtonBox.AcceptRole);v.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        cs=_open_cash_session_for_terminal(s,self)
        if not cs: QMessageBox.critical(self,"Deposit Drop","The drawer closed before the safe drop could be posted.");return
        m=_drawer_metrics(s,self,cs); max_allowed=max(0,m["expected"]-minimum);val=float(amount.value())
        if val>max_allowed+0.001: QMessageBox.critical(self,"Deposit Drop",f"The drawer changed while this window was open. Maximum safe drop is now {_money(max_allowed)}.");return
        drop=CashSafeDrop(cash_session_id=cs.id,employee_id=self.e.id,amount=val,bag_id=bag.text().strip(),reason=reason.currentText().strip() or "Excess drawer cash",witness=witness.text().strip(),notes=notes.toPlainText().strip(),status="POSTED");s.add(drop);s.flush();s.add(Audit(employee_id=self.e.id,action="CASH_SAFE_DROP",details=f"Safe drop #{drop.id} drawer #{cs.id} amount {_money(val)} bag {drop.bag_id or 'not provided'}"));s.commit();did=drop.id
    QMessageBox.information(self,"Safe Drop Posted",f"Safe drop #{did} posted for {_money(amount.value())}.\n\nThis cash is now excluded from expected physical drawer cash and remains included in End-of-Day safe-drop reconciliation.");self.refresh()


def v2150_void_safe_drop(self):
    if not _has_manager_access(self): QMessageBox.warning(self,"Deposit Drop","Sales Lead or higher is required to void a safe drop.");return
    table=getattr(self,"v2150_safe_drops",None);r=table.currentRow() if table else -1
    if r<0: QMessageBox.information(self,"Deposit Drop","Select a safe-drop record first.");return
    did=table.item(r,0).data(Qt.UserRole) if table.item(r,0) else None
    if not did:
        try: did=int(str(table.item(r,0).text()).lstrip('#'))
        except Exception:return
    reason,ok=QInputDialog.getText(self,"Void Safe Drop","Reason for voiding this safe drop:")
    if not ok or not reason.strip():return
    try:void_deposit_drop(self.e.id,int(did),reason,audit_action='CASH_SAFE_DROP_VOID')
    except ValueError as ex:QMessageBox.warning(self,"Deposit Drop",str(ex));return
    except Exception as ex:
        _LOG.error('Deposit drop void failed (%s)',type(ex).__name__);QMessageBox.critical(self,"Deposit Drop","The void result could not be confirmed. Refresh and verify the drop before retrying.");return
    self.refresh()


def close_cash_v2150(self):
    with Session() as s:
        cs=_open_cash_session_for_terminal(s,self)
        if not cs: QMessageBox.information(self,"Cash Drawer","No open cash drawer session.");return
        m=_drawer_metrics(s,self,cs); csid=cs.id
    expected=m["expected"];tender_variance=m["tender_variance"];drop_total=m["drop_total"]
    d,v,f=_dialog_shell(self,"Close & Reconcile Cash Drawer",620);hero=QLabel(f"Expected physical cash: {_money(expected)}");hero.setObjectName("v24Big");f.addRow(hero);summary=QLabel(f"Opening: {_money(cs.opening)}  •  Net cash retained: {_money(m['net_cash'])}  •  Cash refunds: {_money(m['cash_refunds'])}\nDeposit drops removed: {_money(drop_total)}  •  Tender variance: {_signed_money(tender_variance)}");summary.setWordWrap(True);summary.setObjectName("subtitle");f.addRow(summary);actual=QDoubleSpinBox();actual.setRange(0,9999999);actual.setDecimals(2);actual.setPrefix('$');actual.setValue(max(0,expected));variance=QLabel('$0.00');f.addRow("Counted physical cash",actual);f.addRow("Drawer over / short",variance)
    def showvar(x):variance.setText(_signed_money(x-expected))
    actual.valueChanged.connect(showvar);showvar(actual.value());bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        cs=s.get(CashSession,csid);current=_drawer_metrics(s,self,cs)
        if abs(current["expected"]-expected)>.009: QMessageBox.critical(self,"Drawer Reconciliation","Drawer activity changed while the close window was open. Reopen Close & Reconcile and recount using the updated expected cash.");return
        cs.expected=expected;cs.closing=actual.value();cs.variance=cs.closing-cs.expected;cs.status='CLOSED';cs.closed_at=datetime.now();s.add(Audit(employee_id=self.e.id,action='CASH_DRAWER_CLOSE',details=f'Drawer #{cs.id} expected {_money(expected)} counted {_money(cs.closing)} deposit drops {_money(drop_total)} variance {_signed_money(cs.variance)} tender variance {_signed_money(tender_variance)}'));s.commit();final_var=cs.variance
    QMessageBox.information(self,"Drawer Reconciled",f"Expected: {_money(expected)}\nDeposit drops: {_money(drop_total)}\nCounted: {_money(actual.value())}\nDrawer over / short: {_signed_money(final_var)}\nTransaction tender variance: {_signed_money(tender_variance)}");self.refresh()


def edit_retail_hardware_settings_v2150(self):
    if not _has_manager_access(self): QMessageBox.warning(self,'Register Hardware','Sales Lead or higher is required to change register hardware settings.');return
    hw=self.config.setdefault('retail_hardware',{});scanner=hw.setdefault('scanner',{});payment=hw.setdefault('payment',{});receipt=hw.setdefault('receipt',{});drawer=hw.setdefault('cash_drawer',{});display=hw.setdefault('customer_display',{});cashmgmt=hw.setdefault('cash_management',{})
    d=QDialog(self);d.setWindowTitle('Register Hardware, Drawer, Receipt & Customer Display');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,780,720);root=QVBoxLayout(d);tabs=QTabWidget();root.addWidget(tabs,1)
    def _scroll_tab(widget):
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.NoFrame);area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);area.setWidget(widget);return area
    basic=QWidget();f=QFormLayout(basic);scan=QComboBox();scan.addItem('USB / Bluetooth Keyboard-Wedge','keyboard_wedge');scan.setCurrentIndex(max(0,scan.findData(str(scanner.get('mode') or 'keyboard_wedge'))));mode=QComboBox();mode.addItem('Disabled — no card sales','disabled');mode.addItem('Standalone External Card Terminal','standalone');mode.addItem('Integrated Payment Bridge API','bridge');mode.setCurrentIndex(max(0,mode.findData(str(payment.get('mode') or 'disabled'))));terminal=QLineEdit(str(payment.get('terminal_name') or ''));url=QLineEdit(str(payment.get('bridge_url') or 'http://127.0.0.1:47830/payment'));timeout=QSpinBox();timeout.setRange(3,120);timeout.setValue(int(payment.get('timeout_seconds') or 30));token=QLineEdit();token.setEchoMode(QLineEdit.Password);token.setPlaceholderText('Leave blank to keep current protected token')
    for label,w in [('Barcode scanner',scan),('Card payment mode',mode),('Terminal name',terminal),('Payment bridge URL',url),('Bridge timeout',timeout),('Bridge API token',token)]:f.addRow(label,w)
    tabs.addTab(_scroll_tab(basic),'Scanner & Card')
    printers=available_printers();pr=QWidget();pf=QFormLayout(pr);pcombo=QComboBox();pcombo.setEditable(True);pcombo.addItems(printers);pcombo.setCurrentText(str(receipt.get('printer_name') or ''));autoprint=QCheckBox('Automatically print a receipt after every completed sale');autoprint.setChecked(bool(receipt.get('auto_print',False)));copies=QSpinBox();copies.setRange(1,3);copies.setValue(int(receipt.get('copies') or 1));pf.addRow('Windows receipt printer',pcombo);pf.addRow('',autoprint);pf.addRow('Receipt copies',copies);tabs.addTab(_scroll_tab(pr),'Receipt Printer')
    dr=QWidget();df=QFormLayout(dr);dmode=QComboBox();dmode.addItem('Manual / disabled','disabled');dmode.addItem('Open through receipt printer drawer port','printer_escpos');dmode.setCurrentIndex(max(0,dmode.findData(str(drawer.get('mode') or 'disabled'))));dprinter=QComboBox();dprinter.setEditable(True);dprinter.addItems(printers);dprinter.setCurrentText(str(drawer.get('printer_name') or receipt.get('printer_name') or ''));auto=QCheckBox('Automatically kick drawer after a completed CASH sale');auto.setChecked(bool(drawer.get('auto_open_on_cash',True)));pin=QComboBox();pin.addItem('Drawer Pin 2 / m=0',0);pin.addItem('Drawer Pin 5 / m=1',1);pin.setCurrentIndex(max(0,pin.findData(int(drawer.get('kick_pin') or 0))));threshold=QDoubleSpinBox();threshold.setRange(0,100000);threshold.setPrefix('$');threshold.setValue(float(cashmgmt.get('safe_drop_threshold') or 500));minimum=QDoubleSpinBox();minimum.setRange(0,100000);minimum.setPrefix('$');minimum.setValue(float(cashmgmt.get('minimum_float') or 100))
    for label,w in [('Cash drawer mode',dmode),('Drawer/receipt printer',dprinter),('',auto),('Kick pulse',pin),('Deposit-drop warning threshold',threshold),('Minimum drawer float',minimum)]:df.addRow(label,w)
    test=QPushButton('TEST CASH DRAWER');df.addRow('',test);test.clicked.connect(lambda: QMessageBox.information(d,'Cash Drawer Test',kick_cash_drawer({'retail_hardware':{'cash_drawer':{'mode':dmode.currentData(),'printer_name':dprinter.currentText().strip(),'auto_open_on_cash':True,'kick_pin':pin.currentData()},'receipt':{'printer_name':pcombo.currentText().strip()}}})[1]));tabs.addTab(_scroll_tab(dr),'Cash Drawer & Deposit Drops')
    disp=QWidget();sf=QFormLayout(disp);enable=QCheckBox('Enable customer-facing second screen');enable.setChecked(bool(display.get('enabled',False)));screen=QComboBox();screens=QApplication.instance().screens() if QApplication.instance() else []
    for i,scr in enumerate(screens):screen.addItem(f'{i}: {scr.name()} — {scr.size().width()}x{scr.size().height()}',i)
    idx=screen.findData(int(display.get('screen_index') or 1));screen.setCurrentIndex(idx if idx>=0 else (1 if screen.count()>1 else 0));idle=QLineEdit(str(display.get('idle_message') or 'Welcome to DPN Aqua Labs'));sf.addRow('',enable);sf.addRow('Customer display monitor',screen);sf.addRow('Idle message',idle);tabs.addTab(_scroll_tab(disp),'Customer Display')
    note=QLabel('Receipt printing uses the selected Windows printer driver. Cash drawers connected to a compatible receipt printer use the standard ESC/POS drawer-kick pulse. If your printer/drawer requires a vendor-specific command, leave automatic drawer opening disabled until that command is configured.');note.setWordWrap(True);note.setObjectName('subtitle');root.addWidget(note)
    diagnostics=QPushButton('HARDWARE DIAGNOSTICS');diagnostics.clicked.connect(lambda: open_hardware_diagnostics_v2150(self));root.addWidget(diagnostics)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);root.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    scanner['mode']=scan.currentData();scanner['auto_focus']=True;payment['mode']=mode.currentData();payment['terminal_name']=terminal.text().strip();payment['bridge_url']=url.text().strip();payment['timeout_seconds']=timeout.value();payment.setdefault('currency','USD');
    if token.text().strip():payment['api_token']=token.text().strip()
    receipt['printer_name']=pcombo.currentText().strip();receipt['auto_print']=autoprint.isChecked();receipt['copies']=copies.value();receipt['paper_width_mm']=80
    drawer['mode']=dmode.currentData();drawer['printer_name']=dprinter.currentText().strip();drawer['auto_open_on_cash']=auto.isChecked();drawer['kick_pin']=int(pin.currentData() or 0);drawer.setdefault('pulse_on_ms',100);drawer.setdefault('pulse_off_ms',250)
    cashmgmt['safe_drop_threshold']=threshold.value();cashmgmt['minimum_float']=minimum.value();display['enabled']=enable.isChecked();display['screen_index']=int(screen.currentData() or 0);display['idle_message']=idle.text().strip()
    save_config(self.config);ensure_customer_display(self);self.refresh();QMessageBox.information(self,'Register Hardware','Register hardware, cash-management, receipt and customer-display settings saved.')


def open_hardware_diagnostics_v2150(self):
    if not _has_manager_access(self):
        QMessageBox.warning(self,'Hardware Diagnostics','Sales Lead or higher is required to view register hardware diagnostics.');return
    d=QDialog(self);d.setWindowTitle('Register Hardware Diagnostics');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,900,620)
    root=QVBoxLayout(d)
    title=QLabel('REGISTER HARDWARE DIAGNOSTICS');title.setObjectName('eyebrow');root.addWidget(title)
    overall=QLabel('Checking local workstation hardware');overall.setObjectName('v24Big');root.addWidget(overall)
    table=QTableWidget(0,4);table.setHorizontalHeaderLabels(['Device','Status','Evidence','Next Action']);table.horizontalHeader().setStretchLastSection(True);table.setEditTriggers(QTableWidget.NoEditTriggers);table.setSelectionBehavior(QTableWidget.SelectRows);root.addWidget(table,1)

    def refresh(*_):
        report=hardware_diagnostics(self.config, available_printers())
        overall.setText(report['overall_summary']);table.setRowCount(len(report['devices']))
        for row,item in enumerate(report['devices']):
            values=[item['device'].replace('_',' ').title(),item['status'],f"{item['summary']} — {item['detail']}",item['next_action']]
            for col,value in enumerate(values):
                table.setItem(row,col,QTableWidgetItem(str(value)))

    scan_row=QHBoxLayout();scan_label=QLabel('Scanner test');scan_input=QLineEdit();scan_input.setPlaceholderText('Scan or type a known barcode');scan_result=QLabel('No scan tested');scan_input.returnPressed.connect(lambda: scan_result.setText('Normalized: '+normalized_scanner_test(scan_input.text())))
    scan_row.addWidget(scan_label);scan_row.addWidget(scan_input,1);scan_row.addWidget(scan_result,1);root.addLayout(scan_row)

    actions=QHBoxLayout();refresh_button=QPushButton('REFRESH READ-ONLY');refresh_button.clicked.connect(refresh);actions.addWidget(refresh_button)
    test_print=QPushButton('TEST PRINT');test_print.clicked.connect(lambda: test_receipt_print(d));actions.addWidget(test_print)
    test_drawer=QPushButton('TEST CASH DRAWER');test_drawer.clicked.connect(lambda: test_cash_drawer(d));actions.addWidget(test_drawer);actions.addStretch();root.addLayout(actions)

    def test_receipt_print(parent):
        if QMessageBox.question(parent,'Test Receipt','Send a test page to the configured Windows receipt printer?')!=QMessageBox.Yes:return
        ok,message=print_receipt_html(self.config,'<html><body><h2>DPN Aqua Labs Hardware Test</h2><p>Receipt printer test only. No sale was created.</p></body></html>')
        QMessageBox.information(parent,'Test Print',message)

    def test_cash_drawer(parent):
        if QMessageBox.question(parent,'Test Cash Drawer','Send a physical ESC/POS pulse to the configured cash drawer printer?')!=QMessageBox.Yes:return
        ok,message=kick_cash_drawer(self.config)
        QMessageBox.information(parent,'Cash Drawer Test',message)

    close=QPushButton('CLOSE');close.clicked.connect(d.accept);root.addWidget(close)
    refresh();d.exec()


def _receipt_data(sale_id):
    with Session() as s:
        sale=s.get(Sale,sale_id)
        if not sale:return None
        emp=s.get(Employee,sale.employee_id) if sale.employee_id else None;cust=s.get(Customer,sale.customer_id) if sale.customer_id else None;items=[]
        for it in s.query(SaleItem).filter_by(sale_id=sale.id).all():
            p=s.get(Product,it.product_id);items.append({'name':p.name if p else f'Product #{it.product_id}','quantity':it.quantity,'unit_price':it.unit_price,'line_total':it.unit_price*it.quantity})
        loyalty=''
        if cust:
            acct=s.query(CustomerAccount).filter_by(customer_id=cust.id).first()
            if acct:
                earned=int(getattr(sale,'loyalty_points_earned',0) or 0);redeemed=int(getattr(sale,'loyalty_points_redeemed',0) or 0)
                loyalty=f'Loyalty: earned {earned:,} • redeemed {redeemed:,} • balance {int(acct.loyalty_points or 0):,} • Tier: {acct.tier}'
        return sale,(emp.name if emp else 'System'),(cust.name if cust else 'Walk-In Customer'),items,loyalty


def _generate_receipt_pdf(self,sale_id):
    data=_receipt_data(sale_id)
    if not data:return None,None
    sale,employee,customer,items,loyalty=data
    width=float(self.config.get('retail_hardware',{}).get('receipt',{}).get('paper_width_mm') or 80)*mm;height=max(150*mm,(82+len(items)*8)*mm)
    folder=APP_DATA/'receipts';folder.mkdir(parents=True,exist_ok=True);out=folder/f'DPN_Aqua_Labs_Receipt_{sale.id:06d}.pdf';c=canvas.Canvas(str(out),pagesize=(width,height));y=height-8*mm
    logo=Path(__file__).resolve().parents[1]/'assets'/'dpn_aqua_labs_logo.png'
    if logo.exists():
        try:c.drawImage(ImageReader(str(logo)),width/2-20*mm,y-18*mm,width=40*mm,height=16*mm,preserveAspectRatio=True,mask='auto');y-=20*mm
        except Exception as exc:_LOG.warning('Receipt PDF logo render failed',exc_info=exc)
    c.setFont('Helvetica-Bold',12);c.drawCentredString(width/2,y,str(self.config.get('facility_name') or 'DPN Aqua Labs'));y-=6*mm;c.setFont('Helvetica',7.5);c.drawString(5*mm,y,f'Receipt #{sale.id}  {sale.created_at:%Y-%m-%d %H:%M}');y-=4*mm;c.drawString(5*mm,y,f'Cashier: {employee}');y-=4*mm;c.drawString(5*mm,y,f'Customer: {customer}');y-=5*mm;c.line(5*mm,y,width-5*mm,y);y-=5*mm
    for x in items:
        c.drawString(5*mm,y,f"{x['quantity']} x {x['name'][:34]}");c.drawRightString(width-5*mm,y,f"${x['line_total']:,.2f}");y-=5*mm
    c.line(5*mm,y,width-5*mm,y);y-=5*mm
    loyalty_discount=float(getattr(sale,'loyalty_discount',0) or 0);sale_discount=max(0.0,float(sale.discount or 0)-loyalty_discount)
    for label,val in [('Subtotal',sale.subtotal),('Sale Discount',-sale_discount),('Loyalty Reward',-loyalty_discount),('Tax',sale.tax)]:
        if abs(float(val or 0))<0.005 and label in {'Sale Discount','Loyalty Reward'}:continue
        c.drawString(5*mm,y,label);c.drawRightString(width-5*mm,y,f'${val:,.2f}');y-=4.5*mm
    c.setFont('Helvetica-Bold',11);c.drawString(5*mm,y,'TOTAL');c.drawRightString(width-5*mm,y,f'${sale.total:,.2f}');y-=6*mm;c.setFont('Helvetica',7.5);c.drawString(5*mm,y,f'Payment: {sale.payment_method}');y-=4*mm
    if sale.payment_method=='Cash':c.drawString(5*mm,y,f'Tendered: ${sale.tendered:,.2f}  Change: ${sale.change_due:,.2f}');y-=4*mm
    if loyalty:c.drawString(5*mm,y,loyalty[:70]);y-=5*mm
    c.drawCentredString(width/2,y,'Thank you for shopping DPN Aqua Labs');c.save();return out,data


def make_receipt_v2150(self,sale):
    out,data=_generate_receipt_pdf(self,sale.id);self._v2150_last_receipt=str(out) if out else ''
    if data:
        sale,employee,customer,items,loyalty=data;html_text=receipt_html(sale,employee,customer,items,loyalty,self.config);cfg=self.config.get('retail_hardware',{}).get('receipt',{});copies=max(1,int(cfg.get('copies') or 1))
        if bool(cfg.get('auto_print',False)):
            failures=[]
            for _ in range(copies):
                ok,msg=print_receipt_html(self.config,html_text)
                if not ok:failures.append(msg)
            if failures:QMessageBox.warning(self,'Receipt Printer','The sale was completed, but the receipt printer reported an error:\n\n'+failures[-1]+f'\n\nA PDF receipt was saved to:\n{out}')
    return out


def v2150_reprint_last_receipt(self):
    with Session() as s:sale=s.query(Sale).filter_by(status='COMPLETED').order_by(Sale.id.desc()).first()
    if not sale:QMessageBox.information(self,'Receipt','No completed sale is available to reprint.');return
    out,data=_generate_receipt_pdf(self,sale.id)
    if not data:return
    sale,employee,customer,items,loyalty=data;ok,msg=print_receipt_html({**self.config,'retail_hardware':{**self.config.get('retail_hardware',{}),'receipt':{**self.config.get('retail_hardware',{}).get('receipt',{}),'auto_print':True}}},receipt_html(sale,employee,customer,items,loyalty,self.config))
    if ok:QMessageBox.information(self,'Receipt',f'Receipt #{sale.id} sent to the printer.\nPDF: {out}')
    else:QMessageBox.warning(self,'Receipt',f'Could not print receipt #{sale.id}:\n{msg}\n\nPDF: {out}')


def checkout_v2150(self,method):
    with Session() as s:before=s.query(Sale.id).order_by(Sale.id.desc()).first();before_id=before[0] if before else 0
    self._v2150_old_checkout(method)
    with Session() as s:after=s.query(Sale).filter(Sale.id>before_id,Sale.employee_id==self.e.id).order_by(Sale.id.desc()).first()
    if not after or after.id<=before_id:return
    # A completed transaction starts the next sale as Walk-In by design.
    display=ensure_customer_display(self)
    if display:display.sale_complete(float(after.total or 0),float(after.change_due or 0) if after.payment_method=='Cash' else 0)
    _reset_walk_in(self)


def render_v2150(self,*args,**kwargs):
    result=self._v2150_old_render(*args,**kwargs)
    try:
        win=ensure_customer_display(self)
        if win:
            cid=self.customer.currentData() if hasattr(self,'customer') else None
            customer=self.customer.currentText() if cid else 'Walk-In Customer';loyalty=self.v19_customer_summary.text() if hasattr(self,'v19_customer_summary') and cid else 'Walk-In transaction'
            with Session() as s:
                settings=retail_settings(s);acct=s.query(CustomerAccount).filter_by(customer_id=cid).first() if cid else None
                from .retail import calculate_sale_totals
                totals=calculate_sale_totals(self.cart,self.disc.value() if hasattr(self,'disc') else 0,settings,bool(acct.tax_exempt) if acct else False)
            win.update_sale(self.cart,totals.subtotal,totals.discount,totals.tax,totals.total,customer,loyalty)
    except Exception as exc:_LOG.debug('Customer display refresh failed',exc_info=exc)
    return result


def refresh_v2150(self,*args,**kwargs):
    result=self._v2150_old_refresh(*args,**kwargs)
    try:_setup_customer_search(self)
    except Exception as exc:_LOG.debug('Customer search refresh failed',exc_info=exc)
    try:
        rs,rok=receipt_hardware_status(self.config);ds,dok=drawer_hardware_status(self.config);cfg=self.config.get('retail_hardware',{}).get('customer_display',{});display_text='CUSTOMER DISPLAY • ON' if cfg.get('enabled') else 'CUSTOMER DISPLAY • OFF'
        if hasattr(self,'v2150_receipt_status'):self.v2150_receipt_status.setText(rs)
        if hasattr(self,'v2150_drawer_hw_status'):self.v2150_drawer_hw_status.setText(ds)
        if hasattr(self,'v2150_display_status'):self.v2150_display_status.setText(display_text)
        ensure_customer_display(self)
    except Exception as exc:_LOG.debug('Peripheral status refresh failed',exc_info=exc)
    try:
        with Session() as s:
            cs=_open_cash_session_for_terminal(s,self)
            if cs:
                m=_drawer_metrics(s,self,cs);threshold=float(self.config.get('retail_hardware',{}).get('cash_management',{}).get('safe_drop_threshold') or 500)
                if hasattr(self,'v2150_safe_drop_live'):self.v2150_safe_drop_live.setText(f"DEPOSIT DROPS: {_money(m['drop_total'])}")
                if hasattr(self,'v2150_drawer_cash_live'):self.v2150_drawer_cash_live.setText(f"PHYSICAL IN DRAWER: {_money(m['expected'])}"+('  •  SAFE DROP DUE' if threshold and m['expected']>threshold else ''))
                if hasattr(self,'v25_pos_expected'):self.v25_pos_expected.setText(_money(m['expected']))
                if hasattr(self,'cash_expected'):self.cash_expected.setText(_money(m['expected']))
                if hasattr(self,'v25_pos_drawer'):
                    self.v25_pos_drawer.setText('DRAWER OPEN • SAFE DROP DUE' if threshold and m['expected'] > threshold else 'DRAWER OPEN')
            else:
                if hasattr(self,'v2150_drawer_cash_live'):self.v2150_drawer_cash_live.setText('PHYSICAL IN DRAWER: $0.00')
                if hasattr(self,'v2150_safe_drop_live'):self.v2150_safe_drop_live.setText('DEPOSIT DROPS: $0.00')
                if hasattr(self,'cash_expected'):self.cash_expected.setText('$0.00')
                if hasattr(self,'v25_pos_drawer'):self.v25_pos_drawer.setText('DRAWER CLOSED')
            if hasattr(self,'v2150_safe_drops'):
                rows=s.query(CashSafeDrop).order_by(CashSafeDrop.id.desc()).limit(500).all();emps={e.id:e for e in s.query(Employee).all()};self.v2150_safe_drops.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M:%S'),emps.get(x.employee_id).name if emps.get(x.employee_id) else 'System',_money(x.amount),x.bag_id,x.reason,x.witness,x.status,x.notes if x.status=='POSTED' else f'VOID: {x.void_reason}']
                    for c,val in enumerate(vals):_set_item(self.v2150_safe_drops,r,c,val,x.id if c==0 else None)
            if hasattr(self,'v2150_report_safe_drops'):
                rows=s.query(CashSafeDrop).order_by(CashSafeDrop.id.desc()).limit(1000).all();links={x.cash_session_id:x for x in s.query(CashSessionTerminal).all()};emps={e.id:e for e in s.query(Employee).all()};self.v2150_report_safe_drops.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    link=links.get(x.cash_session_id);vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),f'#{x.cash_session_id}',getattr(link,'node_name','') or 'Legacy / Local',emps.get(x.employee_id).name if emps.get(x.employee_id) else 'System',_money(x.amount),x.bag_id,x.reason,x.status]
                    for c,val in enumerate(vals):_set_item(self.v2150_report_safe_drops,r,c,val,x.id if c==0 else None)
            if hasattr(self,'v2150_eod_safe_drops'):
                start=datetime.combine(date.today(),datetime.min.time());rows=s.query(CashSafeDrop).filter(CashSafeDrop.created_at>=start).order_by(CashSafeDrop.created_at.desc()).all();links={x.cash_session_id:x for x in s.query(CashSessionTerminal).all()};emps={e.id:e for e in s.query(Employee).all()};posted=sum(x.amount for x in rows if x.status=='POSTED');self.v2150_eod_safe_drop_summary.setText(f'Deposit drops today: {_money(posted)} • These funds remain part of cash accountability but are no longer expected inside closed register drawers.');self.v2150_eod_safe_drops.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    link=links.get(x.cash_session_id);vals=[x.created_at.strftime('%H:%M:%S'),f'#{x.cash_session_id}',getattr(link,'node_name','') or 'Legacy / Local',emps.get(x.employee_id).name if emps.get(x.employee_id) else 'System',_money(x.amount),x.bag_id,x.reason,x.status]
                    for c,val in enumerate(vals):_set_item(self.v2150_eod_safe_drops,r,c,val,x.id if c==0 else None)
                try:self.v2110_eod_status.setText(self.v2110_eod_status.text()+f' | Deposit drops: {_money(posted)}')
                except Exception as exc:_LOG.debug('EOD safe-drop status label refresh skipped',exc_info=exc)
    except Exception as exc:_LOG.exception('v2.15 cash/safe-drop refresh failed')
    try:self.render_v2150()
    except Exception as exc:_LOG.debug('Post-refresh customer-display render skipped',exc_info=exc)
    return result


def clear_sale_v2150(self,*args,**kwargs):
    result=self._v2150_old_clear_sale(*args,**kwargs);_reset_walk_in(self);return result


def apply_modern_ui_v2150(Main):
    Main._v2150_old_page=Main.page;Main._v2150_old_refresh=Main.refresh;Main._v2150_old_checkout=Main.checkout_v19;Main._v2150_old_render=Main.render_v19;Main._v2150_old_clear_sale=Main.clear_sale
    Main.page=page_v2150;Main.refresh=refresh_v2150;Main.checkout_v19=checkout_v2150;Main.render_v19=render_v2150;Main.clear_sale=clear_sale_v2150
    Main.close_cash=close_cash_v2150;Main.edit_retail_hardware_settings=edit_retail_hardware_settings_v2150;Main.open_hardware_diagnostics=open_hardware_diagnostics_v2150;Main.make_receipt=make_receipt_v2150
    Main.v2150_safe_drop=v2150_safe_drop;Main.v2150_void_safe_drop=v2150_void_safe_drop;Main.v2150_reprint_last_receipt=v2150_reprint_last_receipt
