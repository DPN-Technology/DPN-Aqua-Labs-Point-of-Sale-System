"""DPN Aqua Labs v2.5 — advanced register, workforce and store operations layer.

Adds cash tender reconciliation with per-sale +/- variance, advanced reporting,
a richer register command surface, break-aware workforce time tracking, and
stronger end-of-day/store close controls. All database additions are additive.
"""
from __future__ import annotations
import logging
from datetime import datetime, date, timedelta
import csv, sys, uuid
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from .db import *
from .ui_safety import scroll_layout_above_footer
from .modern_ui import _money, _set_item, _fit_dialog_to_screen, _dialog_shell
from .modern_ui_v19 import _ensure_account
from .modern_ui_v24 import _button, _has_manager_access
from .retail import retail_settings, calculate_sale_totals, points_earned, tier_for_points, normalize_redemption
from .retail_hardware import PaymentError, PaymentResult, payment_mode, payment_status, scanner_status, process_bridge_payment
from .returns_cash_office import _lock_cash_terminal, _lock_open_cash_session
from .secrets import load_payment_secret
from .config import save as save_config


_LOG = logging.getLogger(__name__)
V25_STYLE = r'''
QFrame#v25RegisterIntel{background:#0B1118;border:1px solid #26364A;border-radius:14px}
QFrame#v25CashPositive{background:#0A1A12;border:1px solid #25633E;border-radius:12px}
QFrame#v25CashNegative{background:#200D12;border:1px solid #74303B;border-radius:12px}
QFrame#v25Neutral{background:#11131A;border:1px solid #303542;border-radius:12px}
QLabel#v25Money{font-size:24px;font-weight:950}
QLabel#v25Positive{font-size:21px;font-weight:950;color:#86EFAC}
QLabel#v25Negative{font-size:21px;font-weight:950;color:#FCA5A5}
QLabel#v25NeutralText{font-size:21px;font-weight:950;color:#EDE9FE}
QLabel#v25Timer{font-size:32px;font-weight:950;color:#E9D5FF}
QProgressBar{background:#0E1016;border:1px solid #303542;border-radius:7px;text-align:center;min-height:18px}
QProgressBar::chunk{background:#8B5CF6;border-radius:6px}
'''


def _signed_money(value: float) -> str:
    v=float(value or 0)
    return f"+${abs(v):,.2f}" if v>0 else (f"-${abs(v):,.2f}" if v<0 else "$0.00")


def _set_signed_label(label, value):
    v=float(value or 0)
    label.setText(_signed_money(v))
    label.setObjectName("v25Positive" if v>0 else ("v25Negative" if v<0 else "v25NeutralText"))
    label.style().unpolish(label);label.style().polish(label)


def _period_start(text):
    now=datetime.now()
    if text=="Today":return datetime.combine(date.today(),datetime.min.time())
    if text=="Last 7 Days":return now-timedelta(days=7)
    if text=="Last 30 Days":return now-timedelta(days=30)
    if text=="This Month":return datetime(now.year,now.month,1)
    return datetime(2000,1,1)


def _shift_hours(entry, now=None):
    now=now or datetime.now(); end=entry.clock_out or now
    return max(0,(end-entry.clock_in).total_seconds()/3600)


def _break_hours(s, entry_id, now=None):
    now=now or datetime.now(); total=0.0
    for b in s.query(BreakEntry).filter_by(time_entry_id=entry_id).all():
        total += max(0,((b.ended_at or now)-b.started_at).total_seconds()/3600)
    return total


# ---------------- REGISTER / CASH TENDER CONTROL ----------------
def pos_v25(self):
    # Keep the production barcode-first register, then add cash/session intelligence.
    w=self._v25_old_page("POS")
    lay=w.layout()
    intel=QFrame();intel.setObjectName("v25RegisterIntel");h=QHBoxLayout(intel);h.setContentsMargins(13,10,13,10)
    for title,attr,sub in [
        ("Drawer","v25_pos_drawer","Session status"),
        ("Expected Cash","v25_pos_expected","Opening + net cash"),
        ("Tender Over / Short","v25_pos_tender_variance","Current drawer session"),
        ("Last Cash Variance","v25_pos_last_variance","Most recent cash sale")]:
        box=QFrame();box.setObjectName("v25Neutral");bv=QVBoxLayout(box);t=QLabel(title.upper());t.setObjectName("eyebrow");bv.addWidget(t);v=QLabel("—" if title=="Drawer" else "$0.00");v.setObjectName("v25NeutralText");setattr(self,attr,v);bv.addWidget(v);s=QLabel(sub);s.setObjectName("subtitle");bv.addWidget(s);h.addWidget(box,1)
    actions=QVBoxLayout();actions.addWidget(_button("Open / Review Drawer",lambda:self.go("Cash Drawer"),"v24Primary"));actions.addWidget(_button("Cash Reconciliation",lambda:self.go("Reports")));h.addLayout(actions)
    # Insert after register toolbar/header if possible.
    try:lay.insertWidget(2,intel)
    except Exception:lay.insertWidget(1,intel)
    return w



def _current_node_id(self):
    try:return str(self.config.get("network",{}).get("node_id","") or "")
    except Exception:return ""

def _open_cash_session_for_terminal(s,self):
    """Resolve the drawer that belongs to this terminal, including legacy sessions.

    Older Aqua Labs builds could create an OPEN CashSession without a
    CashSessionTerminal link.  Do not make Close Drawer appear dead after an
    upgrade: prefer the exact node link, then adopt an unlinked drawer opened
    by the signed-in employee when it is unambiguous.
    """
    node_id=_current_node_id(self)
    if DATABASE_MODE=="network" and node_id:
        exact=(s.query(CashSession).join(CashSessionTerminal,CashSessionTerminal.cash_session_id==CashSession.id)
               .filter(CashSession.status=="OPEN",CashSessionTerminal.node_id==node_id).order_by(CashSession.id.desc()).first())
        if exact:return exact
        linked_ids={x.cash_session_id for x in s.query(CashSessionTerminal).all()}
        eid=getattr(getattr(self,"e",None),"id",None)
        legacy=(s.query(CashSession).filter(CashSession.status=="OPEN",CashSession.employee_id==eid)
                .order_by(CashSession.id.desc()).all()) if eid else []
        legacy=[x for x in legacy if x.id not in linked_ids]
        if len(legacy)==1:
            cs=legacy[0]
            s.add(CashSessionTerminal(cash_session_id=cs.id,node_id=node_id,node_name=self.config.get('network',{}).get('node_name','POS Terminal')))
            s.flush()
            return cs
        return None
    return s.query(CashSession).filter_by(status="OPEN").order_by(CashSession.id.desc()).first()

def _lock_product(s,pid):
    q=s.query(Product).filter(Product.id==pid)
    if DATABASE_MODE=="network":q=q.with_for_update()
    return q.first()

class _PaymentBridgeWorker(QThread):
    finished_result=Signal(object,object)
    def __init__(self,amount,request_id,config,token,parent=None):
        super().__init__(parent);self.amount=amount;self.request_id=request_id;self.config=config;self.token=token
    def run(self):
        try:self.finished_result.emit(process_bridge_payment(self.amount,self.request_id,self.config,self.token),None)
        except Exception as ex:self.finished_result.emit(None,ex)


def _run_bridge_payment(self,total,request_id):
    token=str(load_payment_secret().get('api_token') or '')
    d=QDialog(self);d.setWindowTitle('Card Terminal');d.setModal(True);d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,480,360);v=QVBoxLayout(d);title=QLabel('WAITING FOR CARD TERMINAL');title.setObjectName('v24Big');v.addWidget(title);amount=QLabel(_money(total));amount.setObjectName('v25Money');v.addWidget(amount);msg=QLabel('Follow the prompts on the connected card reader. DPN Aqua Labs sends only the amount and transaction reference—never card numbers or track data.');msg.setWordWrap(True);msg.setObjectName('subtitle');v.addWidget(msg);status=QLabel('Contacting payment bridge…');status.setObjectName('v23Badge');v.addWidget(status)
    state={'result':None,'error':None}
    worker=_PaymentBridgeWorker(total,request_id,self.config,token,d)
    def done(result,error):
        state['result']=result;state['error']=error;d.accept()
    worker.finished_result.connect(done);worker.start();d.exec();worker.wait()
    if state['error']:raise PaymentError(str(state['error']))
    return state['result']


def _standalone_card_payment(self,total,request_id):
    payment=self.config.get('retail_hardware',{}).get('payment',{});name=str(payment.get('terminal_name') or 'External Card Terminal')
    d,outer,f=_dialog_shell(self,'Standalone Card Terminal',560);due=QLabel(_money(total));due.setObjectName('v25Money');ref=QLineEdit();ref.setPlaceholderText('Required terminal transaction/reference ID');auth=QLineEdit();auth.setPlaceholderText('Optional authorization code');note=QLabel(f'Process {_money(total)} on {name}, then enter the approval/reference from that physical terminal. The POS will not mark the sale paid without a reference.');note.setWordWrap(True);note.setObjectName('subtitle');f.addRow('Amount Due',due);f.addRow('Terminal Reference',ref);f.addRow('Authorization Code',auth);f.addRow(note);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.button(QDialogButtonBox.Save).setText('Record Approved Payment');bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);outer.addWidget(bb)
    while d.exec()==QDialog.Accepted:
        if ref.text().strip():return PaymentResult(True,name,ref.text().strip(),auth.text().strip(),'Approved on standalone external terminal')
        QMessageBox.warning(d,'Card Payment','Enter the transaction/reference ID shown by the card terminal.')
    return None


def edit_retail_hardware_settings(self):
    if not _has_manager_access(self):QMessageBox.warning(self,'Register Hardware','Sales Lead or higher is required to change register hardware settings.');return
    hw=self.config.setdefault('retail_hardware',{});scanner=hw.setdefault('scanner',{});payment=hw.setdefault('payment',{})
    d,v,f=_dialog_shell(self,'Register Hardware & Payment Integration',680)
    intro=QLabel('Configure this workstation only. USB/Bluetooth barcode scanners work in keyboard-wedge mode. Integrated card readers connect through a vendor/local bridge so DPN Aqua Labs never handles raw card data.');intro.setWordWrap(True);intro.setObjectName('subtitle');f.addRow(intro)
    scan=QComboBox();scan.addItem('USB / Bluetooth Keyboard-Wedge','keyboard_wedge');idx=scan.findData(str(scanner.get('mode') or 'keyboard_wedge'));scan.setCurrentIndex(max(0,idx));mode=QComboBox();mode.addItem('Disabled — no card sales','disabled');mode.addItem('Standalone External Card Terminal','standalone');mode.addItem('Integrated Payment Bridge API','bridge');idx=mode.findData(str(payment.get('mode') or 'disabled'));mode.setCurrentIndex(max(0,idx));terminal=QLineEdit(str(payment.get('terminal_name') or ''));terminal.setPlaceholderText('Front Counter Reader');url=QLineEdit(str(payment.get('bridge_url') or 'http://127.0.0.1:47830/payment'));timeout=QSpinBox();timeout.setRange(3,120);timeout.setValue(int(payment.get('timeout_seconds') or 30));token=QLineEdit();token.setEchoMode(QLineEdit.Password);token.setPlaceholderText('Leave blank to keep current protected token');f.addRow('Barcode Scanner',scan);f.addRow('Card Payment Mode',mode);f.addRow('Terminal Name',terminal);f.addRow('Bridge URL',url);f.addRow('Bridge Timeout',timeout);f.addRow('Bridge API Token',token)
    security=QLabel('Security: the bridge receives amount, currency, terminal name and a transaction reference only. PAN, CVV, magnetic-stripe and EMV data must remain inside the certified reader/provider environment.');security.setWordWrap(True);security.setObjectName('subtitle');f.addRow(security)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    scanner['mode']=scan.currentData();scanner['auto_focus']=True;payment['mode']=mode.currentData();payment['terminal_name']=terminal.text().strip();payment['bridge_url']=url.text().strip();payment['timeout_seconds']=timeout.value();payment.setdefault('currency','USD')
    if token.text().strip():payment['api_token']=token.text().strip()
    save_config(self.config);self.config=self.config
    try:
        st,ok=scanner_status(self.config);self.v2109_scanner_status.setText(st);self.v2109_scanner_status.setObjectName('v23Good' if ok else 'v23Warn');pt,pok=payment_status(self.config);self.v2109_payment_status.setText(pt);self.v2109_payment_status.setObjectName('v23Good' if pok else 'v23Warn')
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    QMessageBox.information(self,'Register Hardware','Hardware settings saved for this terminal.')


def checkout_v25(self, method):
    if not self.cart:
        QMessageBox.information(self,"Checkout","Add at least one item first.");return

    cid=self.customer.currentData() if hasattr(self,'customer') else None
    requested_redeem=int(getattr(self,"_v2170_redeem_points",0) or 0) if cid else 0
    with Session() as s:
        settings=retail_settings(s)
        account=_ensure_account(s,cid) if cid else None
        tax_exempt=bool(account.tax_exempt) if account else False
        raw_subtotal=sum(float(item["p"].price or 0)*int(item["qty"]) for item in self.cart.values())
        pct=max(0.0,min(100.0,float(self.disc.value() or 0)))
        eligible=max(0.0,raw_subtotal*(1.0-pct/100.0))
        redeemed_points,loyalty_discount=normalize_redemption(requested_redeem,int(account.loyalty_points or 0) if account else 0,eligible,settings)
        totals=calculate_sale_totals(self.cart,self.disc.value(),settings,tax_exempt,loyalty_discount)
        earned_points=points_earned(totals.total,settings) if cid else 0
    sub,discount,tax,total=totals.subtotal,totals.discount,totals.tax,totals.total

    if method is None:
        method,ok=QInputDialog.getItem(self,'Payment','Payment method:',['Check','Gift Card','Other'],0,False)
        if not ok:return

    # Validate stock before asking a customer to pay. The final write transaction
    # locks/checks stock again to protect against another register changing it.
    with Session() as s:
        for pid,item in self.cart.items():
            p=s.get(Product,pid)
            if not p or p.quantity<item['qty']:
                QMessageBox.critical(self,'Checkout',f'Inventory changed for {item["p"].name}. Refresh and try again.');return

    tendered=total;actual_change=0.0;expected_change=0.0;cash_note="";card_result=None;payment_request_id=""
    if method=='Store Credit':
        if not cid:QMessageBox.warning(self,'Store Credit','Select a customer first.');return
        with Session() as s:a=_ensure_account(s,cid);bal=a.store_credit;s.commit()
        if bal+1e-6<total:QMessageBox.warning(self,'Store Credit',f'Available credit is {_money(bal)}, less than the sale total.');return
        if QMessageBox.question(self,'Store Credit',f'Apply {_money(total)} from customer store credit?')!=QMessageBox.Yes:return
    elif method=='Gift Card':
        code,ok=QInputDialog.getText(self,'Gift Card','Gift card code:')
        if not ok:return
        with Session() as s:g=s.query(GiftCard).filter_by(code=code.strip(),active=True).first()
        if not g or g.balance+1e-6<total:QMessageBox.warning(self,'Gift Card','Card not found, inactive, or has insufficient balance.');return
    elif method=='Cash':
        with Session() as s:open_drawer=_open_cash_session_for_terminal(s,self)
        if not open_drawer:
            if QMessageBox.question(self,"Cash Drawer","No cash drawer is currently open. The sale can be tracked, but it cannot be reconciled to a drawer session. Continue?")!=QMessageBox.Yes:return
        d=QDialog(self);d.setWindowTitle("Cash Tender Control");d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,580,560);outer=QVBoxLayout(d)
        hero=QFrame();hero.setObjectName("v24Hero");hv=QVBoxLayout(hero);ey=QLabel("CASH PAYMENT");ey.setObjectName("eyebrow");hv.addWidget(ey);due=QLabel(_money(total));due.setObjectName("v24Big");hv.addWidget(due);desc=QLabel("Record what the customer handed you and what was actually returned as change. Any difference is tracked as a positive/negative tender variance.");desc.setWordWrap(True);desc.setObjectName("subtitle");hv.addWidget(desc);outer.addWidget(hero)
        form=QFormLayout();cash=QDoubleSpinBox();cash.setRange(0,999999);cash.setDecimals(2);cash.setPrefix('$');cash.setValue(total);expected=QLabel('$0.00');actual=QDoubleSpinBox();actual.setRange(0,999999);actual.setDecimals(2);actual.setPrefix('$');actual.setValue(0);net=QLabel(_money(total));variance=QLabel('$0.00');variance.setObjectName("v25NeutralText");note=QLineEdit();note.setPlaceholderText("Optional note for unusual cash handling")
        form.addRow("Amount due",QLabel(_money(total)));form.addRow("Cash tendered",cash);form.addRow("Expected change",expected);form.addRow("Actual change given",actual);form.addRow("Net cash retained",net);form.addRow("Tender over / short",variance);form.addRow("Cashier note",note);outer.addLayout(form)
        sync={'auto':True}
        def recalc(source=None):
            exp=max(0,cash.value()-total);expected.setText(_money(exp))
            if source=='cash' and sync['auto']:
                actual.blockSignals(True);actual.setValue(exp);actual.blockSignals(False)
            netv=cash.value()-actual.value();var=netv-total;net.setText(_money(netv));_set_signed_label(variance,var)
        def actual_changed(*_):sync['auto']=False;recalc()
        cash.valueChanged.connect(lambda *_:recalc('cash'));actual.valueChanged.connect(actual_changed);recalc('cash')
        quick=QHBoxLayout();quick.addWidget(_button("Exact",lambda:cash.setValue(total)))
        for val in [20,50,100]:quick.addWidget(_button(f'${val}',lambda checked=False,v=val:cash.setValue(max(total,v))))
        outer.addLayout(quick)
        bb=QDialogButtonBox(QDialogButtonBox.Cancel);bb.rejected.connect(d.reject);complete=_button("Complete Cash Sale",d.accept,"v24Primary");bb.addButton(complete,QDialogButtonBox.AcceptRole);outer.addWidget(bb)
        if d.exec()!=QDialog.Accepted:return
        tendered=cash.value();expected_change=max(0,tendered-total);actual_change=actual.value();cash_note=note.text().strip()
        if tendered+1e-6<total:QMessageBox.warning(self,'Payment','Tendered cash is less than the amount due.');return
        variance_value=tendered-actual_change-total
        if abs(variance_value)>=5 and not _has_manager_access(self):
            QMessageBox.critical(self,"Cash Variance",f"This transaction has a {_signed_money(variance_value)} cash variance. Manager access is required for a variance of $5.00 or more.");return
        if abs(variance_value)>=0.01:
            kind="POSITIVE / OVER" if variance_value>0 else "NEGATIVE / SHORT"
            if QMessageBox.question(self,"Confirm Cash Variance",f"This cash transaction will post as {kind}: {_signed_money(variance_value)}.\n\nExpected change: {_money(expected_change)}\nActual change: {_money(actual_change)}\n\nContinue and record this variance?")!=QMessageBox.Yes:return
    elif method=='Card':
        mode=payment_mode(self.config)
        if mode=='disabled':
            QMessageBox.warning(self,'Card Reader','Card payments are disabled on this register. Open Register Hardware Setup and configure a standalone terminal or integrated payment bridge.');return
        payment_request_id=f"DPN-{uuid.uuid4().hex[:16].upper()}"
        try:
            if mode=='standalone':card_result=_standalone_card_payment(self,total,payment_request_id)
            elif mode=='bridge':card_result=_run_bridge_payment(self,total,payment_request_id)
            else:raise PaymentError(f'Unsupported card payment mode: {mode}')
        except PaymentError as ex:
            QMessageBox.critical(self,'Card Payment',str(ex));return
        if not card_result:return
        if not card_result.approved:
            QMessageBox.warning(self,'Card Declined',card_result.message or 'The card terminal declined the payment.');return
    else:
        if QMessageBox.question(self,'Confirm Payment',f'Record {_money(total)} as paid by {method}?')!=QMessageBox.Yes:return

    try:
        with Session() as s:
            products={}
            for pid,item in sorted(self.cart.items()):
                p=_lock_product(s,pid)
                if not p or p.quantity<item['qty']:
                    raise RuntimeError(f'Inventory changed for {item["p"].name}.')
                reserved=s.query(Product).filter(Product.id==pid,Product.quantity>=item['qty']).update({Product.quantity:Product.quantity-item['qty']},synchronize_session=False)
                if reserved!=1:raise RuntimeError(f'Inventory changed for {item["p"].name}.')
                products[pid]=p
            change_for_sale=actual_change if method=='Cash' else max(0,tendered-total)
            sale=Sale(employee_id=self.e.id,customer_id=cid,subtotal=sub,discount=discount,tax=tax,total=total,tendered=tendered,change_due=change_for_sale,payment_method=method,status='COMPLETED',loyalty_points_earned=earned_points,loyalty_points_redeemed=redeemed_points,loyalty_discount=loyalty_discount);s.add(sale);s.flush()
            for pid,item in self.cart.items():
                p=products[pid];s.add(SaleItem(sale_id=sale.id,product_id=pid,quantity=item['qty'],unit_price=p.price,discount=discount*(p.price*item['qty']/sub) if sub else 0))
            if cid:
                a=_ensure_account(s,cid)
                if DATABASE_MODE=='network':a=s.query(CustomerAccount).filter_by(id=a.id).with_for_update().first()
                settings=retail_settings(s)
                # Revalidate loyalty inside the same write transaction so another
                # register cannot spend the same points between quote and payment.
                valid_points,valid_value=normalize_redemption(redeemed_points,int(a.loyalty_points or 0),max(0.0,sub-(discount-loyalty_discount)),settings)
                if valid_points!=redeemed_points or abs(valid_value-loyalty_discount)>0.011:
                    raise RuntimeError('Customer loyalty balance changed before checkout. Reopen the loyalty reward and try again.')
                if method=='Store Credit':a.store_credit=max(0,a.store_credit-total)
                if redeemed_points:
                    a.loyalty_points=max(0,int(a.loyalty_points or 0)-redeemed_points)
                    s.add(LoyaltyTransaction(customer_id=cid,employee_id=self.e.id,sale_id=sale.id,transaction_type='REDEEM',points_change=-redeemed_points,balance_after=a.loyalty_points,dollar_value=loyalty_discount,reference=f'Sale #{sale.id}',notes='Register loyalty redemption'))
                if earned_points:
                    a.loyalty_points=int(a.loyalty_points or 0)+earned_points
                    s.add(LoyaltyTransaction(customer_id=cid,employee_id=self.e.id,sale_id=sale.id,transaction_type='EARN',points_change=earned_points,balance_after=a.loyalty_points,dollar_value=0,reference=f'Sale #{sale.id}',notes='Points earned on completed sale'))
                a.tier=tier_for_points(a.loyalty_points,settings)
            if method=='Gift Card':
                gq=s.query(GiftCard).filter_by(code=code.strip(),active=True);g=gq.with_for_update().first() if DATABASE_MODE=='network' else gq.first();g.balance=max(0,g.balance-total);g.active=g.balance>0
            variance_value=0.0
            if method=='Cash':
                cs=_open_cash_session_for_terminal(s,self)
                if cs:
                    cs=_lock_open_cash_session(s,cs.id)
                variance_value=tendered-actual_change-total
                s.add(CashTenderAudit(sale_id=sale.id,cash_session_id=cs.id if cs else None,employee_id=self.e.id,amount_due=total,tendered=tendered,expected_change=expected_change,actual_change=actual_change,net_cash=tendered-actual_change,variance=variance_value,note=cash_note))
                s.add(Audit(employee_id=self.e.id,action='CASH_TENDER',details=f'Sale #{sale.id} tender {_money(tendered)} change {_money(actual_change)} variance {_signed_money(variance_value)}'))
            if method=='Card' and card_result:
                s.add(PaymentRecord(sale_id=sale.id,provider=card_result.provider,status='APPROVED',amount=total,request_id=payment_request_id,external_id=card_result.external_id,auth_code=card_result.auth_code,message=card_result.message))
                s.add(Audit(employee_id=self.e.id,action='CARD_PAYMENT',details=f'Sale #{sale.id} approved via {card_result.provider}; reference {card_result.external_id or payment_request_id}'))
            s.add(Audit(employee_id=self.e.id,action='SALE',details=f'Sale #{sale.id} {_money(total)} via {method}'));s.commit()
    except Exception as ex:
        if method=='Card' and card_result and card_result.approved:
            ref=card_result.external_id or payment_request_id
            QMessageBox.critical(self,'Sale Recording Error',f'The card terminal reported APPROVED, but DPN Aqua Labs could not finish recording the sale.\n\nPayment reference: {ref}\n\nDo NOT charge the customer again until this payment is verified.\n\nDatabase error: {ex}')
        else:QMessageBox.critical(self,'Checkout',str(ex))
        return

    if method=='Cash':
        try:
            from .register_peripherals import kick_cash_drawer
            ok,msg=kick_cash_drawer(self.config)
            if not ok:QMessageBox.warning(self,'Cash Drawer',f'Sale #{sale.id} was completed, but the cash drawer did not open automatically.\n\n{msg}\n\nOpen the drawer manually and check Register Hardware settings.')
        except Exception as exc:_LOG.exception('Cash drawer auto-open failed after completed cash sale')
    try:self.make_receipt(sale)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    self.cart.clear();self.disc.setValue(0);self.render_v19();self.refresh()
    msg=f'Sale #{sale.id} completed.\nTotal: {_money(total)}'
    if method=='Cash':msg+=f'\nTendered: {_money(tendered)}\nExpected change: {_money(expected_change)}\nActual change: {_money(actual_change)}\nCash variance: {_signed_money(variance_value)}'
    if method=='Card' and card_result:msg+=f'\nCard reference: {card_result.external_id or payment_request_id}'
    if cid and redeemed_points:msg+=f'\nLoyalty redeemed: {redeemed_points} points ({_money(loyalty_discount)})'
    if cid and earned_points:msg+=f'\nLoyalty earned: {earned_points} points'
    if hasattr(self,'_v2170_redeem_points'):self._v2170_redeem_points=0
    QMessageBox.information(self,'Sale Complete',msg)
    if hasattr(self,'search'):
        self.search.clear()
        self.search.setFocus()

def close_cash_v25(self):
    with Session() as s:
        cs=_open_cash_session_for_terminal(s,self)
        if not cs:QMessageBox.information(self,"Cash Drawer","No open cash drawer session.");return
        audits=s.query(CashTenderAudit).filter(CashTenderAudit.cash_session_id==cs.id).all()
        cash_sales=s.query(Sale).filter(Sale.payment_method=='Cash',Sale.status=='COMPLETED',Sale.created_at>=cs.opened_at).all()
        audited_ids={a.sale_id for a in audits};fallback=0 if DATABASE_MODE=='network' else sum(x.total for x in cash_sales if x.id not in audited_ids)
        net_cash=sum(a.net_cash for a in audits)+fallback
        cash_refunds=0.0
        for ret in s.query(Return).filter(Return.created_at>=cs.opened_at).all():
            sale=s.get(Sale,ret.sale_id)
            if sale and sale.payment_method=='Cash':cash_refunds+=ret.amount
        expected=cs.opening+net_cash-cash_refunds
        tender_variance=sum(a.variance for a in audits)
    d=QDialog(self);d.setWindowTitle("Close & Reconcile Cash Drawer");d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,540,470);v=QVBoxLayout(d);hero=QLabel(f"Expected physical cash: {_money(expected)}");hero.setObjectName("v24Big");v.addWidget(hero);summary=QLabel(f"Opening: {_money(cs.opening)}  •  Net cash retained: {_money(net_cash)}  •  Cash refunds: {_money(cash_refunds)}\nTransaction tender variance: {_signed_money(tender_variance)}");summary.setWordWrap(True);summary.setObjectName("subtitle");v.addWidget(summary);f=QFormLayout();actual=QDoubleSpinBox();actual.setRange(0,9999999);actual.setDecimals(2);actual.setPrefix('$');actual.setValue(expected);variance=QLabel('$0.00');f.addRow("Counted physical cash",actual);f.addRow("Drawer over / short",variance);v.addLayout(f);actual.valueChanged.connect(lambda x:_set_signed_label(variance,x-expected));_set_signed_label(variance,0);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        cs=_lock_open_cash_session(s,cs.id)
        cs.expected=expected;cs.closing=actual.value();cs.variance=cs.closing-cs.expected;cs.status='CLOSED';cs.closed_at=datetime.now();s.add(Audit(employee_id=self.e.id,action='CASH_DRAWER_CLOSE',details=f'Drawer #{cs.id} expected {_money(expected)} counted {_money(cs.closing)} variance {_signed_money(cs.variance)} tender variance {_signed_money(tender_variance)}'));s.commit();final_var=cs.variance
    QMessageBox.information(self,"Drawer Reconciled",f"Expected: {_money(expected)}\nCounted: {_money(actual.value())}\nDrawer over / short: {_signed_money(final_var)}\nTransaction tender variance: {_signed_money(tender_variance)}");self.refresh()


# ---------------- WORKFORCE TIME CENTER ----------------
def time_clock_v25(self):
    w,l=self.page_shell("Workforce Command Center","Clocking, breaks, weekly hours, overtime visibility, team coverage and auditable manager corrections")
    hero=QFrame();hero.setObjectName("v24Hero");h=QHBoxLayout(hero);copy=QVBoxLayout();self.v24_clock_status=QLabel("Checking shift…");self.v24_clock_status.setObjectName("v24Big");self.v19_clock_status=self.v24_clock_status;copy.addWidget(self.v24_clock_status);self.v25_shift_timer=QLabel("00:00:00");self.v25_shift_timer.setObjectName("v25Timer");copy.addWidget(self.v25_shift_timer);self.v24_clock_detail=QLabel("Shift and break status");self.v24_clock_detail.setObjectName("subtitle");copy.addWidget(self.v24_clock_detail);h.addLayout(copy,1);acts=QGridLayout();acts.addWidget(_button("Clock In",self.clock_in,"v24SuccessButton"),0,0);acts.addWidget(_button("Clock Out",self.clock_out,"v24DangerButton"),0,1);acts.addWidget(_button("Start Break",self.v25_start_break),1,0);acts.addWidget(_button("End Break",self.v25_end_break),1,1);h.addLayout(acts);l.addWidget(hero)
    cards=QHBoxLayout();
    for title,attr,sub in [("Working Now","v19_clocked_in","Team members"),("Your Net Hours","v19_today_hours","Today less breaks"),("Week Hours","v24_week_hours","Last 7 days"),("Overtime","v25_overtime","Above 40 hours"),("Open Breaks","v25_open_breaks","Currently on break")]:
        f,v=self.stat_card(title,"0",sub,title=="Working Now");setattr(self,attr,v);cards.addWidget(f)
    self.v24_open_shifts=QLabel("0") # compatibility for older refresh chain
    l.addLayout(cards)
    bar=QFrame();bar.setObjectName("v24Command");bh=QHBoxLayout(bar);self.v24_time_search=QLineEdit();self.v24_time_search.setObjectName("v24Search");self.v24_time_search.setPlaceholderText("Search employee, status or notes…");self.v24_time_search.textChanged.connect(self.refresh);bh.addWidget(self.v24_time_search,1);self.v24_time_filter=QComboBox();self.v24_time_filter.addItems(["All Entries","Open Shifts","Closed Shifts","Today","Last 7 Days"]);self.v24_time_filter.currentTextChanged.connect(self.refresh);bh.addWidget(self.v24_time_filter);bh.addWidget(_button("Add Entry",self.v24_add_time_entry));bh.addWidget(_button("Edit",self.v24_edit_time_entry));bh.addWidget(_button("Delete",self.v24_delete_time_entry,"v24DangerButton"));l.addWidget(bar)
    tabs=QTabWidget();
    t1=QWidget();v1=QVBoxLayout(t1);self.v19_time_entries=self.modern_table(["ID","Employee","Clock In","Clock Out","Gross Hrs","Break Hrs","Net Hrs","Status","Notes"]);self.v19_time_entries.setObjectName("v24Table");self.v19_time_entries.itemDoubleClicked.connect(lambda *_:self.v24_edit_time_entry());v1.addWidget(self.v19_time_entries);tabs.addTab(t1,"Time Entries")
    t2=QWidget();v2=QVBoxLayout(t2);self.v25_breaks=self.modern_table(["ID","Employee","Type","Started","Ended","Minutes","Status","Notes"]);v2.addWidget(self.v25_breaks);tabs.addTab(t2,"Breaks")
    t3=QWidget();v3=QVBoxLayout(t3);self.v25_team_hours=self.modern_table(["Employee","Role","Today","7 Day","Regular","Overtime","Status"]);v3.addWidget(self.v25_team_hours);tabs.addTab(t3,"Team Hours")
    l.addWidget(tabs,1);return w


def v25_start_break(self):
    with Session() as s:
        te=s.query(TimeEntry).filter_by(employee_id=self.e.id,status='OPEN').order_by(TimeEntry.id.desc()).first()
        if not te:QMessageBox.warning(self,"Break","Clock in before starting a break.");return
        openb=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).first()
        if openb:QMessageBox.information(self,"Break","You already have an active break.");return
    typ,ok=QInputDialog.getItem(self,"Start Break","Break type:",["Paid Break","Meal","Training / Meeting","Other"],0,False)
    if not ok:return
    with Session() as s:
        te=s.query(TimeEntry).filter_by(employee_id=self.e.id,status='OPEN').order_by(TimeEntry.id.desc()).first();s.add(BreakEntry(time_entry_id=te.id,employee_id=self.e.id,break_type=typ,started_at=datetime.now()));s.add(Audit(employee_id=self.e.id,action='BREAK_START',details=typ));s.commit()
    self.refresh()


def v25_end_break(self):
    with Session() as s:b=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).order_by(BreakEntry.id.desc()).first()
    if not b:QMessageBox.information(self,"Break","You do not have an active break.");return
    with Session() as s:b=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).order_by(BreakEntry.id.desc()).first();b.ended_at=datetime.now();s.add(Audit(employee_id=self.e.id,action='BREAK_END',details=f'{b.break_type} #{b.id}'));s.commit()
    self.refresh()


def clock_out_v25(self):
    with Session() as s:
        x=s.query(TimeEntry).filter_by(employee_id=self.e.id,status='OPEN').order_by(TimeEntry.id.desc()).first()
        if not x:QMessageBox.information(self,'Time Clock','You are not currently clocked in.');return
        active=s.query(BreakEntry).filter_by(employee_id=self.e.id,ended_at=None).all()
        if active:
            if QMessageBox.question(self,"Clock Out","You have an active break. End the break and clock out now?")!=QMessageBox.Yes:return
            for b in active:b.ended_at=datetime.now()
        x.clock_out=datetime.now();x.status='CLOSED';s.add(Audit(employee_id=self.e.id,action='CLOCK_OUT',details='Employee clocked out'));s.commit()
    self.refresh()




def cash_drawer_v25(self):
    w,l=self.page_shell("Cash Drawer & Register Control","Open/close register sessions, monitor expected cash, tender variance and historical over/short performance")
    hero=QFrame();hero.setObjectName("v24Hero");h=QHBoxLayout(hero);copy=QVBoxLayout();x=QLabel("REGISTER CASH CONTROL");x.setObjectName("eyebrow");copy.addWidget(x);self.v25_drawer_state=QLabel("Checking drawer…");self.v25_drawer_state.setObjectName("v24Big");copy.addWidget(self.v25_drawer_state);self.v25_drawer_detail=QLabel("No session loaded");self.v25_drawer_detail.setObjectName("subtitle");copy.addWidget(self.v25_drawer_detail);h.addLayout(copy,1);h.addWidget(_button("Open Drawer",self.open_cash,"v24SuccessButton"));h.addWidget(_button("Close & Reconcile",self.close_cash,"v24DangerButton"));l.addWidget(hero)
    cards=QHBoxLayout();
    for title,attr,sub in [("Opening Cash","cashbox_opening","Current session"),("Expected Physical","cash_expected","Opening + net cash - cash refunds"),("Tender +/-","v25_drawer_tender_var","Cash transaction variance"),("Last Drawer +/-","cash_variance","Most recent reconciliation")]:
        f,v=self.stat_card(title,"$0.00",sub,title=="Expected Physical");setattr(self,attr,v);cards.addWidget(f)
    self.cashbox=self.v25_drawer_state
    l.addLayout(cards)
    tabs=QTabWidget();a=QWidget();av=QVBoxLayout(a);self.v25_drawer_cash_tx=self.modern_table(["Sale","Time","Employee","Due","Tendered","Actual Change","Net Cash","+ / - Variance"]);av.addWidget(self.v25_drawer_cash_tx);tabs.addTab(a,"Current Session Cash")
    b=QWidget();bv=QVBoxLayout(b);self.v25_drawer_history=self.modern_table(["Drawer","Opened","Closed","Employee","Opening","Expected","Counted","+ / - Variance","Status"]);bv.addWidget(self.v25_drawer_history);tabs.addTab(b,"Drawer History");l.addWidget(tabs,1);return w


def open_cash_v25(self):
    with Session() as s:
        existing=_open_cash_session_for_terminal(s,self)
        if existing:
            QMessageBox.information(self,"Cash Drawer",f"This terminal already has drawer session #{existing.id} open. Close and reconcile it before opening another.");return
    amount,ok=QInputDialog.getDouble(self,"Open Cash Drawer","Opening cash amount:",100,0,999999,2)
    if not ok:return
    try:
        with Session() as s:
            node_id=_current_node_id(self)
            _lock_cash_terminal(s,node_id if DATABASE_MODE=='network' else '__local_desktop__')
            existing=_open_cash_session_for_terminal(s,self)
            if existing:QMessageBox.information(self,"Cash Drawer",f"This terminal already has drawer session #{existing.id} open. Close and reconcile it before opening another.");return
            cs=CashSession(employee_id=self.e.id,opening=amount);s.add(cs);s.flush()
            if DATABASE_MODE=='network':
                s.add(CashSessionTerminal(cash_session_id=cs.id,node_id=node_id,node_name=self.config.get('network',{}).get('node_name','POS Terminal')))
            s.add(Audit(employee_id=self.e.id,action='CASH_DRAWER_OPEN',details=f'Drawer #{cs.id} on {self.config.get("network",{}).get("node_name","local terminal")} opening {_money(amount)}'));s.commit()
    except ValueError as ex:QMessageBox.warning(self,'Cash Drawer',str(ex));return
    except Exception as ex:
        _LOG.error('Cash drawer open failed (%s)',type(ex).__name__);QMessageBox.critical(self,'Cash Drawer','The drawer result could not be confirmed. Refresh and verify its status before retrying.');return
    self.refresh()


# ---------------- REPORTS / STORE OPS ----------------
def reports_v25(self):
    w,l=self.page_shell("Store Intelligence & Reconciliation","Sales, tender control, cash gain/loss, profitability, team performance and closeout intelligence")
    controls=QFrame();controls.setObjectName("v24Command");cr=QHBoxLayout(controls);cr.addWidget(QLabel("Reporting period"));self.v25_report_period=QComboBox();self.v25_report_period.addItems(["Today","Last 7 Days","Last 30 Days","This Month","All Time"]);self.v25_report_period.currentTextChanged.connect(self.refresh);cr.addWidget(self.v25_report_period);cr.addStretch();cr.addWidget(_button("Export Cash CSV",self.v25_export_cash_csv));l.addWidget(controls)
    cards=QHBoxLayout();
    for title,attr,sub in [("Revenue","v25_rep_revenue","Completed sales"),("Gross Profit","v25_rep_profit","Revenue less product cost"),("Net Cash Retained","v25_rep_cash","Cash tender minus actual change"),("Tender Over / Short","v25_rep_tender_var","Positive = over • Negative = short"),("Drawer Over / Short","v25_rep_drawer_var","Closed drawer reconciliation"),("Refunds","v25_rep_refunds","All returns")]:
        f,v=self.stat_card(title,"$0.00",sub,title=="Revenue");setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget();
    for title,attr,headers in [
        ("Payment Mix","v25_payment_mix",["Payment","Transactions","Revenue","Share"]),
        ("Cash Transactions","v25_cash_tx",["Sale","Time","Employee","Due","Tendered","Expected Change","Actual Change","Net Cash","+ / - Variance","Drawer"]),
        ("Drawer Sessions","v25_drawers",["Drawer","Opened","Closed","Employee","Opening","Expected","Counted","+ / - Variance","Status"]),
        ("Daily Closeouts","v25_closeouts",["Date","Revenue","Refunds","Cash","Card","Expected","Counted","+ / - Variance","Manager"]),
        ("Top Products","v25_top_products",["Product","Units","Revenue","Est. Cost","Est. Gross Profit"]),
        ("Team Performance","v25_staff_sales",["Employee","Role","Transactions","Revenue","Cash Variance"]),
    ]:
        tab=QWidget();vv=QVBoxLayout(tab);t=self.modern_table(headers);setattr(self,attr,t);vv.addWidget(t);tabs.addTab(tab,title)
    l.addWidget(tabs,1)
    expl=QLabel("Cash variance logic: net cash retained = tendered cash − actual change given. Tender over/short = net cash retained − sale total. Positive values are cash over; negative values are cash short. Drawer over/short compares counted physical cash to expected physical cash at reconciliation.");expl.setObjectName("subtitle");expl.setWordWrap(True);l.addWidget(expl);return w


def v25_export_cash_csv(self):
    path,_=QFileDialog.getSaveFileName(self,"Export Cash Reconciliation","DPN_Aqua_Labs_Cash_Reconciliation.csv","CSV (*.csv)")
    if not path:return
    start=_period_start(self.v25_report_period.currentText())
    with Session() as s:rows=s.query(CashTenderAudit).filter(CashTenderAudit.created_at>=start).order_by(CashTenderAudit.created_at).all()
    with open(path,"w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f);w.writerow(["Sale","Timestamp","Employee","Amount Due","Tendered","Expected Change","Actual Change","Net Cash","Variance","Classification","Note"])
        with Session() as s:
            for x in rows:
                e=s.get(Employee,x.employee_id) if x.employee_id else None;kind="OVER" if x.variance>0 else ("SHORT" if x.variance<0 else "BALANCED")
                w.writerow([x.sale_id,x.created_at.isoformat(sep=' ',timespec='seconds'),e.name if e else "System",f"{x.amount_due:.2f}",f"{x.tendered:.2f}",f"{x.expected_change:.2f}",f"{x.actual_change:.2f}",f"{x.net_cash:.2f}",f"{x.variance:+.2f}",kind,x.note])
    QMessageBox.information(self,"Export","Cash reconciliation CSV exported successfully.")


def end_of_day_v25(self):
    w,l=self.page_shell("Store Close Command","Guided end-of-day close with tender variance, drawer reconciliation, refunds, alerts and management sign-off")
    hero=QFrame();hero.setObjectName("v24Hero");hv=QHBoxLayout(hero);copy=QVBoxLayout();x=QLabel("END-OF-DAY CONTROL");x.setObjectName("eyebrow");copy.addWidget(x);self.v24_eod_state=QLabel("Review and reconcile the business day");self.v24_eod_state.setObjectName("v24Big");copy.addWidget(self.v24_eod_state);sub=QLabel("Tender over/short and drawer over/short are shown separately so cash-handling losses or gains are visible instead of being hidden inside sales totals.");sub.setWordWrap(True);sub.setObjectName("subtitle");copy.addWidget(sub);hv.addLayout(copy,1);l.addWidget(hero)
    cards=QHBoxLayout();
    for title,attr,sub in [("Gross Sales","v19_eod_sales","Completed"),("Refunds","v19_eod_refunds","Returns"),("Net Cash","v19_eod_cash","Cash retained"),("Card Sales","v19_eod_card","Card revenue"),("Tender +/-","v25_eod_tender_var","Transaction variance"),("Drawer +/-","v25_eod_drawer_var","Closed sessions today")]:
        f,v=self.stat_card(title,"$0.00",sub,title=="Gross Sales");setattr(self,attr,v);cards.addWidget(f)
    self.v24_eod_tx=QLabel("0")
    l.addLayout(cards)
    split=QSplitter(Qt.Horizontal);left=QFrame();left.setObjectName("v23Inspector");lv=QVBoxLayout(left);t=QLabel("Closeout Checklist");t.setObjectName("section");lv.addWidget(t);self.v24_eod_drawers=QCheckBox("All cash drawers are closed");self.v24_eod_refund_review=QCheckBox("Refunds / voids reviewed");self.v24_eod_orders=QCheckBox("Open orders / deposits reviewed");self.v24_eod_alerts=QCheckBox("Critical operational alerts reviewed");self.v25_eod_cash_review=QCheckBox("Cash tender and drawer variances reviewed");
    for c in [self.v24_eod_drawers,self.v24_eod_refund_review,self.v24_eod_orders,self.v24_eod_alerts,self.v25_eod_cash_review]:lv.addWidget(c)
    form=QFormLayout();self.v19_counted_cash=QDoubleSpinBox();self.v19_counted_cash.setRange(0,9999999);self.v19_counted_cash.setPrefix("$");self.v24_expected_cash=QLabel("$0.00");self.v24_variance=QLabel("$0.00");self.v19_counted_cash.valueChanged.connect(self.v24_update_variance);self.v19_eod_notes=QTextEdit();self.v19_eod_notes.setMaximumHeight(110);form.addRow("Expected net cash sales",self.v24_expected_cash);form.addRow("Counted / verified cash",self.v19_counted_cash);form.addRow("Closeout variance",self.v24_variance);form.addRow("Manager notes",self.v19_eod_notes);lv.addLayout(form);lv.addWidget(_button("Post Final Closeout",self.v25_post_eod,"v24Primary"));lv.addStretch();split.addWidget(left)
    right=QTabWidget();hist=QWidget();rv=QVBoxLayout(hist);self.v19_eod_history=self.modern_table(["Date","Closed","Gross","Refunds","Cash","Card","Expected","Counted","Variance","Manager"]);rv.addWidget(self.v19_eod_history);right.addTab(hist,"Closeout History");cash=QWidget();cv=QVBoxLayout(cash);self.v25_eod_cash_tx=self.modern_table(["Sale","Time","Employee","Due","Net Cash","Variance"]);cv.addWidget(self.v25_eod_cash_tx);right.addTab(cash,"Today's Cash Tenders");split.addWidget(right);split.setSizes([450,950]);l.addWidget(split,1);return w


def v25_post_eod(self):
    checks=[self.v24_eod_drawers,self.v24_eod_refund_review,self.v24_eod_orders,self.v24_eod_alerts,self.v25_eod_cash_review]
    if not _has_manager_access(self):QMessageBox.warning(self,"End of Day","Manager access required.");return
    if not all(x.isChecked() for x in checks):QMessageBox.warning(self,"End of Day","Complete every closeout checklist item before posting.");return
    today=date.today().isoformat();today0=datetime.combine(date.today(),datetime.min.time())
    with Session() as s:
        if s.query(EndOfDay).filter_by(business_date=today).first():QMessageBox.warning(self,"End of Day","A closeout already exists for today.");return
        if s.query(CashSession).filter_by(status='OPEN').count():QMessageBox.warning(self,"End of Day","Close and reconcile all cash drawers before posting end-of-day.");return
        sales=s.query(Sale).filter(Sale.created_at>=today0,Sale.status=='COMPLETED').all();returns=s.query(Return).filter(Return.created_at>=today0).all();aud=s.query(CashTenderAudit).filter(CashTenderAudit.created_at>=today0).all();audited={a.sale_id for a in aud}
        gross=sum(x.total for x in sales);refunds=sum(x.amount for x in returns);netcash=sum(a.net_cash for a in aud)+sum(x.total for x in sales if x.payment_method=='Cash' and x.id not in audited);cash_refunds=0.0
        for r in returns:
            sale=s.get(Sale,r.sale_id)
            if sale and sale.payment_method=='Cash':cash_refunds+=r.amount
        card=sum(x.total for x in sales if x.payment_method=='Card');expected=max(0,netcash-cash_refunds);counted=self.v19_counted_cash.value();variance=counted-expected;tender_var=sum(a.variance for a in aud);drawer_var=sum(x.variance or 0 for x in s.query(CashSession).filter(CashSession.closed_at>=today0,CashSession.status=='CLOSED').all())
        s.add(EndOfDay(business_date=today,employee_id=self.e.id,gross_sales=gross,refunds=refunds,cash_sales=netcash,card_sales=card,expected_cash=expected,counted_cash=counted,variance=variance,notes=(self.v19_eod_notes.toPlainText().strip()+f" | Tender variance {_signed_money(tender_var)} | Drawer variance {_signed_money(drawer_var)}").strip()))
        s.add(Audit(employee_id=self.e.id,action='END_OF_DAY',details=f'{today} gross {_money(gross)} tender variance {_signed_money(tender_var)} drawer variance {_signed_money(drawer_var)} closeout variance {_signed_money(variance)}'));s.commit()
    QMessageBox.information(self,"End of Day",f"Closeout posted.\nGross sales: {_money(gross)}\nTender over/short: {_signed_money(tender_var)}\nDrawer over/short: {_signed_money(drawer_var)}\nCloseout variance: {_signed_money(variance)}");self.v19_eod_notes.clear();self.refresh()


# ---------------- REFRESH ----------------
def refresh_v25(self,*args,**kwargs):
    self._v25_old_refresh(*args,**kwargs)
    try:
        now=datetime.now();today0=datetime.combine(date.today(),datetime.min.time())
        with Session() as s:
            # Register intelligence.
            if hasattr(self,"v25_pos_drawer"):
                cs=_open_cash_session_for_terminal(s,self)
                if cs:
                    audits=s.query(CashTenderAudit).filter_by(cash_session_id=cs.id).all();audited={a.sale_id for a in audits};fallback=sum(x.total for x in s.query(Sale).filter(Sale.payment_method=='Cash',Sale.status=='COMPLETED',Sale.created_at>=cs.opened_at).all() if x.id not in audited);net=sum(a.net_cash for a in audits)+fallback;expected=cs.opening+net;tv=sum(a.variance for a in audits);self.v25_pos_drawer.setText(f"OPEN #{cs.id}");self.v25_pos_expected.setText(_money(expected));_set_signed_label(self.v25_pos_tender_variance,tv)
                else:self.v25_pos_drawer.setText("CLOSED");self.v25_pos_expected.setText("$0.00");_set_signed_label(self.v25_pos_tender_variance,0)
                last=s.query(CashTenderAudit).order_by(CashTenderAudit.id.desc()).first();_set_signed_label(self.v25_pos_last_variance,last.variance if last else 0)
            # Workforce tables and status.
            if hasattr(self,"v25_breaks"):
                rows=s.query(TimeEntry).order_by(TimeEntry.clock_in.desc()).limit(750).all();q=self.v24_time_search.text().strip().lower() if hasattr(self,'v24_time_search') else '';flt=self.v24_time_filter.currentText() if hasattr(self,'v24_time_filter') else 'All Entries';week=now-timedelta(days=7);out=[]
                for x in rows:
                    e=s.get(Employee,x.employee_id);hay=f"{e.name if e else ''} {x.status} {x.notes}".lower()
                    if q and q not in hay:continue
                    if flt=='Open Shifts' and x.status!='OPEN':continue
                    if flt=='Closed Shifts' and x.status!='CLOSED':continue
                    if flt=='Today' and x.clock_in<today0:continue
                    if flt=='Last 7 Days' and x.clock_in<week:continue
                    out.append((x,e))
                self.v19_time_entries.setRowCount(len(out))
                for r,(x,e) in enumerate(out):
                    gross=_shift_hours(x,now);br=_break_hours(s,x.id,now);net=max(0,gross-br);vals=[x.id,e.name if e else f"Employee #{x.employee_id}",x.clock_in.strftime('%Y-%m-%d %H:%M'),x.clock_out.strftime('%Y-%m-%d %H:%M') if x.clock_out else '—',f'{gross:.2f}',f'{br:.2f}',f'{net:.2f}',x.status,x.notes]
                    for c,val in enumerate(vals):_set_item(self.v19_time_entries,r,c,val,x.id)
                brs=s.query(BreakEntry).order_by(BreakEntry.started_at.desc()).limit(750).all();self.v25_breaks.setRowCount(len(brs))
                for r,b in enumerate(brs):
                    e=s.get(Employee,b.employee_id);mins=max(0,((b.ended_at or now)-b.started_at).total_seconds()/60);vals=[b.id,e.name if e else f'#{b.employee_id}',b.break_type,b.started_at.strftime('%Y-%m-%d %H:%M'),b.ended_at.strftime('%Y-%m-%d %H:%M') if b.ended_at else '—',f'{mins:.0f}','OPEN' if not b.ended_at else 'CLOSED',b.notes]
                    for c,val in enumerate(vals):_set_item(self.v25_breaks,r,c,val,b.id)
                emps=s.query(Employee).filter_by(active=True).order_by(Employee.name).all();self.v25_team_hours.setRowCount(len(emps));mine_today=mine_week=0;openmine=None;active_break=None
                for r,e in enumerate(emps):
                    ets=s.query(TimeEntry).filter(TimeEntry.employee_id==e.id,TimeEntry.clock_in>=week).all();net7=sum(max(0,_shift_hours(x,now)-_break_hours(s,x.id,now)) for x in ets);today_entries=[x for x in ets if x.clock_in>=today0];netday=sum(max(0,_shift_hours(x,now)-_break_hours(s,x.id,now)) for x in today_entries);reg=min(net7,40);ot=max(0,net7-40);openx=next((x for x in ets if x.status=='OPEN'),None);status='WORKING' if openx else 'OFF';
                    if s.query(BreakEntry).filter_by(employee_id=e.id,ended_at=None).first():status='ON BREAK'
                    for c,val in enumerate([e.name,e.role,f'{netday:.2f}',f'{net7:.2f}',f'{reg:.2f}',f'{ot:.2f}',status]):_set_item(self.v25_team_hours,r,c,val,e.id)
                    if e.id==self.e.id:mine_today=netday;mine_week=net7;openmine=openx;active_break=s.query(BreakEntry).filter_by(employee_id=e.id,ended_at=None).first()
                working=s.query(TimeEntry).filter_by(status='OPEN').count();open_breaks=s.query(BreakEntry).filter_by(ended_at=None).count();self.v19_clocked_in.setText(str(working));self.v19_today_hours.setText(f'{mine_today:.2f}');self.v24_week_hours.setText(f'{mine_week:.2f}');self.v25_overtime.setText(f'{max(0,mine_week-40):.2f}');self.v25_open_breaks.setText(str(open_breaks));self.v24_clock_status.setText('ON BREAK' if active_break else ('CLOCKED IN' if openmine else 'CLOCKED OUT'))
                if openmine:
                    elapsed=now-openmine.clock_in;secs=max(0,int(elapsed.total_seconds()));self.v25_shift_timer.setText(f'{secs//3600:02d}:{(secs%3600)//60:02d}:{secs%60:02d}');self.v24_clock_detail.setText(f"Started {openmine.clock_in:%I:%M %p} • {'Break active: '+active_break.break_type if active_break else 'Working'}")
                else:self.v25_shift_timer.setText('00:00:00');self.v24_clock_detail.setText('Ready for your next shift')
            # Cash drawer workspace.
            if hasattr(self,"v25_drawer_state"):
                cs=_open_cash_session_for_terminal(s,self);last=s.query(CashSession).filter_by(status='CLOSED').order_by(CashSession.id.desc()).first()
                if cs:
                    audits=s.query(CashTenderAudit).filter_by(cash_session_id=cs.id).order_by(CashTenderAudit.created_at.desc()).all();audited={a.sale_id for a in audits};cashsales=s.query(Sale).filter(Sale.payment_method=='Cash',Sale.status=='COMPLETED',Sale.created_at>=cs.opened_at).all();fallback=sum(x.total for x in cashsales if x.id not in audited);net=sum(a.net_cash for a in audits)+fallback;cash_refunds=0.0
                    for ret in s.query(Return).filter(Return.created_at>=cs.opened_at).all():
                        sale=s.get(Sale,ret.sale_id)
                        if sale and sale.payment_method=='Cash':cash_refunds+=ret.amount
                    expected=cs.opening+net-cash_refunds;tvar=sum(a.variance for a in audits);self.v25_drawer_state.setText(f'DRAWER OPEN  #{cs.id}');self.v25_drawer_detail.setText(f'Opened {cs.opened_at:%b %d %I:%M %p} by '+((s.get(Employee,cs.employee_id).name) if s.get(Employee,cs.employee_id) else 'System'));self.cashbox_opening.setText(_money(cs.opening));self.cash_expected.setText(_money(expected));_set_signed_label(self.v25_drawer_tender_var,tvar)
                    self.v25_drawer_cash_tx.setRowCount(len(audits))
                    for r,a in enumerate(audits):
                        e=s.get(Employee,a.employee_id) if a.employee_id else None;vals=[f'#{a.sale_id}',a.created_at.strftime('%H:%M:%S'),e.name if e else 'System',_money(a.amount_due),_money(a.tendered),_money(a.actual_change),_money(a.net_cash),_signed_money(a.variance)]
                        for c,val in enumerate(vals):_set_item(self.v25_drawer_cash_tx,r,c,val,a.id)
                else:
                    self.v25_drawer_state.setText('DRAWER CLOSED');self.v25_drawer_detail.setText('Open a drawer to begin a reconciled cash session.');self.cashbox_opening.setText('$0.00');self.cash_expected.setText('$0.00');_set_signed_label(self.v25_drawer_tender_var,0);self.v25_drawer_cash_tx.setRowCount(0)
                _set_signed_label(self.cash_variance,(last.variance or 0) if last else 0);hist=s.query(CashSession).order_by(CashSession.id.desc()).limit(365).all();self.v25_drawer_history.setRowCount(len(hist))
                for r,x in enumerate(hist):
                    e=s.get(Employee,x.employee_id);vals=[f'#{x.id}',x.opened_at.strftime('%Y-%m-%d %H:%M'),x.closed_at.strftime('%Y-%m-%d %H:%M') if x.closed_at else '—',e.name if e else 'System',_money(x.opening),_money(x.expected or 0),_money(x.closing or 0),_signed_money(x.variance or 0),x.status]
                    for c,val in enumerate(vals):_set_item(self.v25_drawer_history,r,c,val,x.id)
            # Reporting period.
            if hasattr(self,'v25_report_period'):
                start=_period_start(self.v25_report_period.currentText());sales=s.query(Sale).filter(Sale.created_at>=start,Sale.status=='COMPLETED').all();returns=s.query(Return).filter(Return.created_at>=start).all();audits=s.query(CashTenderAudit).filter(CashTenderAudit.created_at>=start).all();drawers=s.query(CashSession).filter(CashSession.opened_at>=start).order_by(CashSession.id.desc()).all();gross=sum(x.total for x in sales);refunds=sum(x.amount for x in returns);audited_ids={a.sale_id for a in audits};netcash=sum(a.net_cash for a in audits)+sum(x.total for x in sales if x.payment_method=='Cash' and x.id not in audited_ids);tvar=sum(a.variance for a in audits);dvar=sum(x.variance or 0 for x in drawers if x.status=='CLOSED')
                cost=0
                for sale in sales:
                    for i in s.query(SaleItem).filter_by(sale_id=sale.id).all():
                        p=s.get(Product,i.product_id);cost+=(p.cost if p else i.unit_price)*i.quantity
                self.v25_rep_revenue.setText(_money(gross));self.v25_rep_profit.setText(_money(gross-cost));self.v25_rep_cash.setText(_money(netcash));_set_signed_label(self.v25_rep_tender_var,tvar);_set_signed_label(self.v25_rep_drawer_var,dvar);self.v25_rep_refunds.setText(_money(refunds))
                methods={}
                for x in sales:methods.setdefault(x.payment_method,[0,0]);methods[x.payment_method][0]+=1;methods[x.payment_method][1]+=x.total
                self.v25_payment_mix.setRowCount(len(methods))
                for r,(m,(cnt,rev)) in enumerate(sorted(methods.items())):
                    for c,val in enumerate([m,cnt,_money(rev),f'{rev/gross*100:.1f}%' if gross else '0.0%']):_set_item(self.v25_payment_mix,r,c,val)
                self.v25_cash_tx.setRowCount(len(audits))
                for r,a in enumerate(sorted(audits,key=lambda z:z.created_at,reverse=True)):
                    e=s.get(Employee,a.employee_id) if a.employee_id else None;vals=[f'#{a.sale_id}',a.created_at.strftime('%Y-%m-%d %H:%M:%S'),e.name if e else 'System',_money(a.amount_due),_money(a.tendered),_money(a.expected_change),_money(a.actual_change),_money(a.net_cash),_signed_money(a.variance),f'#{a.cash_session_id}' if a.cash_session_id else 'Unassigned']
                    for c,val in enumerate(vals):_set_item(self.v25_cash_tx,r,c,val,a.id)
                    if a.variance>0:
                        self.v25_cash_tx.item(r,8).setForeground(QColor('#86EFAC'))
                    elif a.variance<0:self.v25_cash_tx.item(r,8).setForeground(QColor('#FCA5A5'))
                self.v25_drawers.setRowCount(len(drawers))
                for r,x in enumerate(drawers):
                    e=s.get(Employee,x.employee_id);vals=[f'#{x.id}',x.opened_at.strftime('%Y-%m-%d %H:%M'),x.closed_at.strftime('%Y-%m-%d %H:%M') if x.closed_at else '—',e.name if e else 'System',_money(x.opening),_money(x.expected or 0),_money(x.closing or 0),_signed_money(x.variance or 0),x.status]
                    for c,val in enumerate(vals):_set_item(self.v25_drawers,r,c,val,x.id)
                closes=s.query(EndOfDay).filter(EndOfDay.closed_at>=start).order_by(EndOfDay.closed_at.desc()).all();self.v25_closeouts.setRowCount(len(closes))
                for r,x in enumerate(closes):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[x.business_date,_money(x.gross_sales),_money(x.refunds),_money(x.cash_sales),_money(x.card_sales),_money(x.expected_cash),_money(x.counted_cash),_signed_money(x.variance),e.name if e else 'System']
                    for c,val in enumerate(vals):_set_item(self.v25_closeouts,r,c,val,x.id)
                prod={}
                for sale in sales:
                    for i in s.query(SaleItem).filter_by(sale_id=sale.id).all():
                        p=s.get(Product,i.product_id);name=p.name if p else f'Product #{i.product_id}';rec=prod.setdefault(name,[0,0,0]);rec[0]+=i.quantity;rec[1]+=i.unit_price*i.quantity;rec[2]+=(p.cost if p else 0)*i.quantity
                tops=sorted(prod.items(),key=lambda kv:kv[1][1],reverse=True)[:100];self.v25_top_products.setRowCount(len(tops))
                for r,(name,(units,rev,cst)) in enumerate(tops):
                    for c,val in enumerate([name,units,_money(rev),_money(cst),_money(rev-cst)]):_set_item(self.v25_top_products,r,c,val)
                staff={}
                for sale in sales:
                    e=s.get(Employee,sale.employee_id) if sale.employee_id else None;key=e.id if e else 0;rec=staff.setdefault(key,[e,0,0,0]);rec[1]+=1;rec[2]+=sale.total
                for a in audits:
                    rec=staff.setdefault(a.employee_id or 0,[s.get(Employee,a.employee_id) if a.employee_id else None,0,0,0]);rec[3]+=a.variance
                vals=list(staff.values());self.v25_staff_sales.setRowCount(len(vals))
                for r,(e,cnt,rev,var) in enumerate(vals):
                    for c,val in enumerate([e.name if e else 'System',e.role if e else '—',cnt,_money(rev),_signed_money(var)]):_set_item(self.v25_staff_sales,r,c,val,e.id if e else 0)
            # EOD extended cash metrics.
            if hasattr(self,'v25_eod_tender_var'):
                sales=s.query(Sale).filter(Sale.created_at>=today0,Sale.status=='COMPLETED').all();rets=s.query(Return).filter(Return.created_at>=today0).all();aud=s.query(CashTenderAudit).filter(CashTenderAudit.created_at>=today0).all();closed=s.query(CashSession).filter(CashSession.closed_at>=today0,CashSession.status=='CLOSED').all();gross=sum(x.total for x in sales);refunds=sum(x.amount for x in rets);cashnet=sum(a.net_cash for a in aud);cash_fallback=sum(x.total for x in sales if x.payment_method=='Cash' and not any(a.sale_id==x.id for a in aud));cashnet+=cash_fallback;cash_refunds=0.0
                for rr in rets:
                    ss=s.get(Sale,rr.sale_id)
                    if ss and ss.payment_method=='Cash':cash_refunds+=rr.amount
                card=sum(x.total for x in sales if x.payment_method=='Card');self.v19_eod_sales.setText(_money(gross));self.v19_eod_refunds.setText(_money(refunds));self.v19_eod_cash.setText(_money(cashnet));self.v19_eod_card.setText(_money(card));_set_signed_label(self.v25_eod_tender_var,sum(a.variance for a in aud));_set_signed_label(self.v25_eod_drawer_var,sum(x.variance or 0 for x in closed));self.v24_expected_cash.setText(_money(max(0,cashnet-cash_refunds)));self.v24_update_variance();self.v24_eod_drawers.setChecked(s.query(CashSession).filter_by(status='OPEN').count()==0);self.v25_eod_cash_tx.setRowCount(len(aud))
                for r,a in enumerate(sorted(aud,key=lambda z:z.created_at,reverse=True)):
                    e=s.get(Employee,a.employee_id) if a.employee_id else None
                    for c,val in enumerate([f'#{a.sale_id}',a.created_at.strftime('%H:%M:%S'),e.name if e else 'System',_money(a.amount_due),_money(a.net_cash),_signed_money(a.variance)]):_set_item(self.v25_eod_cash_tx,r,c,val,a.id)
    except Exception as ex:print('v2.5 refresh warning:',ex)


def page_v25(self,n):
    mapping={"POS":pos_v25,"Cash Drawer":cash_drawer_v25,"Time Clock":time_clock_v25,"Reports":reports_v25,"End of Day":end_of_day_v25}
    if n in mapping:return mapping[n](self)
    return self._v25_old_page(n)


def apply_modern_ui_v25(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V25_STYLE not in mod.STYLE:mod.STYLE += V25_STYLE
    Main._v25_old_page=Main.page;Main._v25_old_refresh=Main.refresh
    Main.page=page_v25;Main.refresh=refresh_v25
    Main.checkout_v19=checkout_v25;Main.edit_retail_hardware_settings=edit_retail_hardware_settings;Main.open_cash=open_cash_v25;Main.close_cash=close_cash_v25;Main.clock_out=clock_out_v25
    Main.v25_start_break=v25_start_break;Main.v25_end_break=v25_end_break;Main.v25_export_cash_csv=v25_export_cash_csv;Main.v25_post_eod=v25_post_eod
