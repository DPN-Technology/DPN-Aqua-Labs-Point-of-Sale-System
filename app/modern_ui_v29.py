"""DPN Aqua Labs omnichannel retail and Store Database Doctor layer.

Provides Store Hub diagnostics/repair and the POS workspace for self-hosted web
orders. The website and POS use the same configured Store Hub data engine; legacy
PostgreSQL diagnostics are retained only for older deployments.
"""
from __future__ import annotations
import logging
import os, socket, subprocess, sys, secrets
from datetime import datetime
from functools import wraps
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from sqlalchemy import func
from .db import *
from .config import load as load_config, save as save_config
from .secrets import load_database_secret, save_database_secret, load_hub_admin_secret
from .modern_ui import _set_item
from .modern_ui_v24 import _has_manager_access
from .modern_ui_v25 import _open_cash_session_for_terminal, _standalone_card_payment
from .modern_ui_v28 import _find_pg_bin
from .retail import EXTERNAL_PAYMENT_LABELS
from .retail_hardware import PaymentResult


_LOG = logging.getLogger(__name__)
V29_STYLE=r'''
QFrame#v29Doctor{background:#0B1520;border:1px solid #31556D;border-radius:16px}
QFrame#v29Web{background:#140F20;border:1px solid #5B3A8D;border-radius:16px}
QLabel#v29Big{font-size:20px;font-weight:950;color:#F5F3FF}
QLabel#v29Good{font-size:13px;font-weight:900;color:#86EFAC}
QLabel#v29Bad{font-size:13px;font-weight:900;color:#FCA5A5}
'''

def _version():
    try:return (Path(__file__).resolve().parents[1]/'VERSION').read_text().strip()
    except:return '2.9.6'

def _ensure_navigation_permissions():
    try:
        from . import modern_ui_v21 as v21
        if not any(key=='Online Orders' for _,items in v21.NAV_GROUPS for _,_,key in items):
            for i,(group,items) in enumerate(v21.NAV_GROUPS):
                if group=='STORE OPS': items.insert(0,('◉','Online Orders','Online Orders'));break
        v21.PAGE_SUB['Online Orders']='Website orders, pickup fulfillment and omnichannel sales'
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    try:
        from . import modern_ui_v22 as v22
        v22.PAGE_PERMISSION['Online Orders']='online_orders'
        if 'online_orders' not in v22.ALL_PERMISSIONS:v22.ALL_PERMISSIONS.append('online_orders')
        group=v22.PERMISSION_CATALOG.get('Retail & Customers',[])
        if not any(p=='online_orders' for p,_ in group):group.append(('online_orders','Website / online order fulfillment'))
        for role in ['Admin','Owner / Executive','General Manager','Store Manager','Operations Manager','Sales Lead','Cashier','Customer Service','Manager']:
            v22.DEFAULTS.setdefault(role,set()).add('online_orders')
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

_ensure_navigation_permissions()

def _selected_order_id(self):
    t=getattr(self,'v29_orders',None)
    if not t:return None
    row=t.currentRow()
    if row<0:return None
    item=t.item(row,0)
    try:return int(item.data(Qt.UserRole) or str(item.text()).replace('#',''))
    except:return None

def online_orders_v29(self):
    w,l=self.page_shell('Online Orders','Website orders, reservations, pickup workflow and omnichannel sales')
    row=QHBoxLayout()
    cards=[]
    for title in ['New Orders','Ready for Pickup','Pending Payment','Today Online Sales']:
        f=QFrame();f.setObjectName('metricCard');v=QVBoxLayout(f);a=QLabel(title.upper());a.setObjectName('eyebrow');v.addWidget(a);b=QLabel('0');b.setObjectName('metricPurple');v.addWidget(b);row.addWidget(f);cards.append(b)
    self.v29_new,self.v29_ready,self.v29_pending,self.v29_sales=cards;l.addLayout(row)
    bar=QHBoxLayout();self.v29_order_search=QLineEdit();self.v29_order_search.setPlaceholderText('Search order #, customer, email or phone…');self.v29_order_search.textChanged.connect(lambda *_:refresh_online_orders_v29(self));bar.addWidget(self.v29_order_search,1)
    self.v29_order_status=QComboBox();self.v29_order_status.addItems(['All Statuses','NEW','READY','COMPLETED','CANCELLED']);self.v29_order_status.currentTextChanged.connect(lambda *_:refresh_online_orders_v29(self));bar.addWidget(self.v29_order_status)
    r=QPushButton('Refresh');r.clicked.connect(lambda:refresh_online_orders_v29(self));bar.addWidget(r);l.addLayout(bar)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    left=QFrame();left.setObjectName('panel');lv=QVBoxLayout(left);self.v29_orders=self.modern_table(['Order','Time','Customer','Status','Payment','Method','Total']);self.v29_orders.itemSelectionChanged.connect(lambda:show_online_order_v29(self));lv.addWidget(self.v29_orders);split.addWidget(left)
    right=QFrame();right.setObjectName('panel');rv=QVBoxLayout(right);t=QLabel('ORDER DETAILS');t.setObjectName('eyebrow');rv.addWidget(t);self.v29_order_detail=QLabel('Select an online order to view customer, items and fulfillment details.');self.v29_order_detail.setWordWrap(True);self.v29_order_detail.setTextInteractionFlags(Qt.TextSelectableByMouse);rv.addWidget(self.v29_order_detail)
    self.v29_order_items=self.modern_table(['Item','SKU','Qty','Unit','Line Total']);rv.addWidget(self.v29_order_items,1)
    actions=QHBoxLayout();ready=QPushButton('Mark Ready');ready.setObjectName('success');ready.clicked.connect(lambda:set_online_order_status_v29(self,'READY'));actions.addWidget(ready);complete=QPushButton('Complete / Paid');complete.setObjectName('primary');complete.clicked.connect(lambda:complete_online_order_v29(self));actions.addWidget(complete);cancel=QPushButton('Cancel & Restore Stock');cancel.setObjectName('danger');cancel.clicked.connect(lambda:cancel_online_order_v29(self));actions.addWidget(cancel);rv.addLayout(actions)
    if _has_manager_access(self):
        reference=QPushButton('Record External Payment Reference');reference.setToolTip('Reconcile a previously completed order after verifying its external payment.');reference.clicked.connect(lambda:record_online_payment_reference_v29(self));rv.addWidget(reference)
    split.addWidget(right);split.setSizes([760,520]);l.addWidget(split,1);refresh_online_orders_v29(self);return w

def refresh_online_orders_v29(self):
    if not hasattr(self,'v29_orders'):return
    q=(self.v29_order_search.text().strip().lower() if hasattr(self,'v29_order_search') else '')
    sf=(self.v29_order_status.currentText() if hasattr(self,'v29_order_status') else 'All Statuses')
    with Session() as s:
        rows=s.query(WebsiteOrder).order_by(WebsiteOrder.id.desc()).limit(1000).all()
        today=datetime.now().date()
        all_rows=rows[:]
        if sf!='All Statuses':rows=[x for x in rows if x.status==sf]
        if q:rows=[x for x in rows if q in (x.order_number or '').lower() or q in (x.customer_name or '').lower() or q in (x.email or '').lower() or q in (x.phone or '').lower()]
        self.v29_new.setText(str(sum(x.status=='NEW' for x in all_rows)));self.v29_ready.setText(str(sum(x.status=='READY' for x in all_rows)));self.v29_pending.setText(str(sum(x.payment_status!='PAID' and x.status not in {'CANCELLED'} for x in all_rows)));self.v29_sales.setText(f"${sum((x.total or 0) for x in all_rows if x.status=='COMPLETED' and x.created_at.date()==today):,.2f}")
        self.v29_orders.setRowCount(len(rows))
        for r,x in enumerate(rows):
            vals=[x.order_number,x.created_at.strftime('%Y-%m-%d %H:%M'),x.customer_name,x.status,x.payment_status,x.fulfillment_method,f'${x.total:,.2f}']
            for c,val in enumerate(vals):_set_item(self.v29_orders,r,c,val,x.id)
            if x.status=='NEW':self.v29_orders.item(r,3).setForeground(QColor('#FDE68A'))
            elif x.status=='READY':self.v29_orders.item(r,3).setForeground(QColor('#86EFAC'))
            elif x.status=='CANCELLED':self.v29_orders.item(r,3).setForeground(QColor('#FCA5A5'))

def show_online_order_v29(self):
    oid=_selected_order_id(self)
    if not oid:return
    with Session() as s:
        o=s.get(WebsiteOrder,oid);items=s.query(WebsiteOrderItem).filter_by(order_id=oid).all()
        if not o:return
        self.v29_order_detail.setText(f"{o.order_number}  •  {o.status}\n{o.customer_name}\n{o.email}  •  {o.phone}\n{o.address1} {o.city}, {o.state} {o.postal_code}\n\nSubtotal ${o.subtotal:,.2f}   Tax ${o.tax:,.2f}   TOTAL ${o.total:,.2f}\nPayment: {o.payment_status}   Fulfillment: {o.fulfillment_method}\n\n{o.notes or 'No customer notes.'}")
        self.v29_order_items.setRowCount(len(items))
        for r,x in enumerate(items):
            for c,val in enumerate([x.product_name,x.sku,x.quantity,f'${x.unit_price:,.2f}',f'${x.line_total:,.2f}']):_set_item(self.v29_order_items,r,c,val,x.id)

def _transition_online_order(session, order_id, status, payment_status=None):
    values={WebsiteOrder.status:status,WebsiteOrder.updated_at:datetime.now()}
    if payment_status is not None:values[WebsiteOrder.payment_status]=payment_status
    return session.query(WebsiteOrder).filter(WebsiteOrder.id==order_id,WebsiteOrder.status.notin_(['COMPLETED','CANCELLED'])).update(values,synchronize_session=False)==1

def _online_order_action(action):
    @wraps(action)
    def wrapped(self,*args,**kwargs):
        try:return action(self,*args,**kwargs)
        except Exception as exc:
            _LOG.error('Online order action %s failed (%s)',action.__name__,type(exc).__name__)
            QMessageBox.critical(self,'Online Orders','The order result could not be confirmed. Refresh and verify its status before retrying.')
    return wrapped

@_online_order_action
def record_online_payment_reference_v29(self):
    if not _has_manager_access(self):QMessageBox.warning(self,'Online Orders','Sales Lead or higher is required to record a payment reference.');return
    oid=_selected_order_id(self)
    if not oid:QMessageBox.information(self,'Online Orders','Select an online order first.');return
    with Session() as s:
        order=s.get(WebsiteOrder,oid)
        sale=s.get(Sale,order.sale_id) if order and order.sale_id else None
        if not order or order.status!='COMPLETED' or not sale or sale.status!='COMPLETED' or str(sale.payment_method or '').strip().upper() not in EXTERNAL_PAYMENT_LABELS:
            QMessageBox.warning(self,'Online Orders','Select a completed card or online order with a recorded sale.');return
        if s.query(PaymentRecord).filter_by(sale_id=sale.id).first():QMessageBox.warning(self,'Online Orders','A payment record already exists and cannot be overwritten here.');return
    reference,ok=QInputDialog.getText(self,'External Payment Reference','Reference for the already approved external payment (do not enter card data):')
    if not ok:return
    reference=reference.strip()
    if not reference or len(reference)>160:QMessageBox.warning(self,'Online Orders','Enter an external payment reference of up to 160 characters.');return
    if QMessageBox.question(self,'Confirm External Payment','Have you verified that this payment was approved externally? This action does not process a payment.')!=QMessageBox.Yes:return
    with Session() as s:
        order=s.get(WebsiteOrder,oid)
        sale=s.get(Sale,order.sale_id) if order and order.sale_id else None
        if not order or order.status!='COMPLETED' or not sale or sale.status!='COMPLETED' or str(sale.payment_method or '').strip().upper() not in EXTERNAL_PAYMENT_LABELS:raise RuntimeError('Order changed')
        if s.query(PaymentRecord).filter_by(sale_id=sale.id).first():QMessageBox.warning(self,'Online Orders','A payment record already exists and cannot be overwritten here.');return
        s.add(PaymentRecord(sale_id=sale.id,provider='External payment',status='APPROVED',amount=sale.total,request_id='WEB-RECON-'+secrets.token_hex(8).upper(),external_id=reference,message='Externally verified by manager'))
        s.add(Audit(employee_id=self.e.id,action='WEBSITE_PAYMENT_REFERENCE_RECORDED',details=f'External payment reference recorded for sale #{sale.id}'))
        s.commit()
    refresh_online_orders_v29(self);show_online_order_v29(self);QMessageBox.information(self,'Online Orders','The externally verified payment reference was recorded.')

@_online_order_action
def set_online_order_status_v29(self,status):
    oid=_selected_order_id(self)
    if not oid:QMessageBox.information(self,'Online Orders','Select an online order first.');return
    with Session() as s:
        o=s.get(WebsiteOrder,oid)
        if not o:return
        if o.status in {'COMPLETED','CANCELLED'}:QMessageBox.warning(self,'Online Orders','Completed or cancelled orders cannot be moved back into fulfillment.');return
        if not _transition_online_order(s,oid,status):QMessageBox.warning(self,'Online Orders','This order has already been completed or cancelled. Refresh and try again.');return
        s.add(Audit(employee_id=self.e.id,action='WEBSITE_ORDER_STATUS',details=f'{o.order_number} → {status}'));s.commit()
    refresh_online_orders_v29(self);show_online_order_v29(self)

@_online_order_action
def complete_online_order_v29(self):
    oid=_selected_order_id(self)
    if not oid:QMessageBox.information(self,'Online Orders','Select an online order first.');return
    methods=['Website / Online','Card at Pickup','Cash at Pickup','Other']
    method,ok=QInputDialog.getItem(self,'Complete Online Order','Payment method:',methods,0,False)
    if not ok:return
    if method=='Other' and QMessageBox.question(self,'Confirm Payment','Have you independently verified payment? This action does not process a payment.',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    payment=None;request_id='';drawer_id=None;tendered=0.0;actual_change=0.0;expected_change=0.0;due=None
    if method in {'Cash at Pickup','Card at Pickup','Website / Online'}:
        with Session() as s:
            preview=s.get(WebsiteOrder,oid)
            if not preview:return
            if preview.status in {'COMPLETED','CANCELLED'}:QMessageBox.warning(self,'Online Orders','This order has already been completed or cancelled.');return
            due=float(preview.total or 0)
            if method=='Cash at Pickup':
                drawer=_open_cash_session_for_terminal(s,self)
                if not drawer:QMessageBox.warning(self,'Online Orders','Open this terminal\'s cash drawer before recording a cash pickup.');return
                drawer_id=drawer.id
        if method=='Card at Pickup':
            request_id='WEB-'+secrets.token_hex(8).upper()
            payment=_standalone_card_payment(self,due,request_id)
            if not payment:return
            if not payment.approved or not str(payment.external_id or '').strip():QMessageBox.warning(self,'Online Orders','An approved terminal reference is required.');return
        elif method=='Website / Online':
            reference,ok=QInputDialog.getText(self,'External Online Payment','Reference for the already approved external payment (do not enter card data):')
            if not ok:return
            reference=reference.strip()
            if not reference:QMessageBox.warning(self,'Online Orders','An approved external payment reference is required.');return
            request_id='WEB-'+secrets.token_hex(8).upper()
            payment=PaymentResult(True,'External online payment',reference,'','Approved externally and confirmed by operator')
        else:
            tendered,ok=QInputDialog.getDouble(self,'Cash Pickup','Cash tendered:',due,0,1000000000,2)
            if not ok:return
            if tendered+0.001<due:QMessageBox.warning(self,'Online Orders','Cash tendered is less than the amount due.');return
            expected_change=max(0,tendered-due)
            actual_change,ok=QInputDialog.getDouble(self,'Cash Pickup','Actual change given:',expected_change,0,1000000000,2)
            if not ok:return
            if actual_change>tendered:QMessageBox.warning(self,'Online Orders','Actual change cannot exceed cash tendered.');return
            variance=tendered-actual_change-due
            if abs(variance)>=5 and not _has_manager_access(self):QMessageBox.warning(self,'Online Orders','Manager access is required for a cash variance of $5.00 or more.');return
            if abs(variance)>=0.01 and QMessageBox.question(self,'Confirm Cash Variance',f'This cash pickup will record a variance of ${variance:+,.2f}. Continue?')!=QMessageBox.Yes:return
    try:
        with Session() as s:
            o=s.get(WebsiteOrder,oid)
            if not o:return
            if o.status in {'COMPLETED','CANCELLED'}:
                if payment or drawer_id:raise RuntimeError('Order is no longer available')
                QMessageBox.warning(self,'Online Orders','This order has already been completed or cancelled.');return
            if due is not None and abs(float(o.total or 0)-due)>0.001:raise RuntimeError('Order total changed')
            if not _transition_online_order(s,oid,'COMPLETED','PAID'):
                if payment or drawer_id:raise RuntimeError('Order is no longer available')
                QMessageBox.warning(self,'Online Orders','This order has already been completed or cancelled. Refresh and try again.');return
            if drawer_id:
                current=_open_cash_session_for_terminal(s,self)
                if not current or current.id!=drawer_id:raise RuntimeError('Cash drawer changed')
                locked=s.query(CashSession).filter(CashSession.id==drawer_id,CashSession.status=='OPEN').update({CashSession.status:CashSession.status},synchronize_session=False)
                if locked!=1:raise RuntimeError('Cash drawer closed')
            items=s.query(WebsiteOrderItem).filter_by(order_id=o.id).all()
            sale=Sale(employee_id=self.e.id,customer_id=o.customer_id,subtotal=o.subtotal,discount=0,tax=o.tax,total=o.total,tendered=tendered if drawer_id else o.total,change_due=actual_change if drawer_id else 0,payment_method=method,status='COMPLETED',created_at=datetime.now());s.add(sale);s.flush()
            for i in items:s.add(SaleItem(sale_id=sale.id,product_id=i.product_id,quantity=i.quantity,unit_price=i.unit_price,discount=0))
            if drawer_id:s.add(CashTenderAudit(sale_id=sale.id,cash_session_id=drawer_id,employee_id=self.e.id,amount_due=o.total,tendered=tendered,expected_change=expected_change,actual_change=actual_change,net_cash=tendered-actual_change,variance=tendered-actual_change-o.total,note='Online order pickup'))
            if payment:s.add(PaymentRecord(sale_id=sale.id,provider=payment.provider,status='APPROVED',amount=o.total,request_id=request_id,external_id=payment.external_id,auth_code=payment.auth_code,message=payment.message))
            o.sale_id=sale.id;s.add(Audit(employee_id=self.e.id,action='WEBSITE_ORDER_COMPLETED',details=f'{o.order_number} → Sale #{sale.id} • {method} • ${o.total:.2f}'));s.commit()
    except Exception:
        if payment:
            _LOG.error('Approved online pickup could not be recorded')
            QMessageBox.critical(self,'Sale Recording Error',f'The external payment was reported APPROVED, but the order result could not be confirmed.\n\nPayment reference: {payment.external_id}\n\nDo NOT charge the customer again until the payment and order are verified.');return
        if drawer_id:
            _LOG.error('Cash pickup could not be recorded')
            QMessageBox.critical(self,'Sale Recording Error','The cash pickup result could not be confirmed. Verify the order and drawer before collecting payment again.');return
        raise
    refresh_online_orders_v29(self);self.refresh();QMessageBox.information(self,'Online Orders','Order completed and posted to POS sales reporting.')

@_online_order_action
def cancel_online_order_v29(self):
    oid=_selected_order_id(self)
    if not oid:QMessageBox.information(self,'Online Orders','Select an online order first.');return
    if QMessageBox.question(self,'Cancel Online Order','Cancel this order and return its reserved quantities to inventory?',QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes:return
    with Session() as s:
        o=s.get(WebsiteOrder,oid)
        if not o:return
        if o.status=='COMPLETED':QMessageBox.warning(self,'Online Orders','Completed orders must be handled through the normal returns/refunds workflow.');return
        if o.status=='CANCELLED':return
        if not _transition_online_order(s,oid,'CANCELLED','VOID'):QMessageBox.warning(self,'Online Orders','This order has already been completed or cancelled. Refresh and try again.');return
        items=s.query(WebsiteOrderItem).filter_by(order_id=o.id).all()
        for i in items:
            restored=s.query(Product).filter(Product.id==i.product_id).update({Product.quantity:func.coalesce(Product.quantity,0)+(i.quantity or 0)},synchronize_session=False)
            if restored!=1:raise RuntimeError('Reserved product is unavailable')
        s.add(Audit(employee_id=self.e.id,action='WEBSITE_ORDER_CANCELLED',details=f'{o.order_number} • stock restored'));s.commit()
    refresh_online_orders_v29(self);self.refresh()

def _postgres_services():
    """Return discovered PostgreSQL Windows services with name/state/path."""
    if os.name!='nt':return []
    rows=[]
    ps="$x=Get-CimInstance Win32_Service -ErrorAction SilentlyContinue | Where-Object {$_.Name -like 'postgresql*' -or $_.DisplayName -like '*PostgreSQL*'} | Sort-Object Name -Descending; foreach($s in $x){$s.Name+'|'+$s.State+'|'+$s.PathName}"
    try:
        r=subprocess.run(['powershell.exe','-NoProfile','-Command',ps],capture_output=True,text=True,timeout=10)
        for line in (r.stdout or '').splitlines():
            parts=line.strip().split('|',2)
            if parts and parts[0]:rows.append({'name':parts[0],'state':parts[1] if len(parts)>1 else '','path':parts[2] if len(parts)>2 else ''})
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    if not rows:
        try:
            r=subprocess.run(['powershell.exe','-NoProfile','-Command',"Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object {$_.Name+'|'+$_.Status}"],capture_output=True,text=True,timeout=8)
            for line in (r.stdout or '').splitlines():
                parts=line.strip().split('|',1)
                if parts and parts[0]:rows.append({'name':parts[0],'state':parts[1] if len(parts)>1 else '','path':''})
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return rows

def _probe(host,port,timeout=0.7):
    try:
        with socket.create_connection((host,int(port)),timeout=timeout):return True,''
    except Exception as ex:return False,str(ex)

def _data_dir_from_service_path(path_text):
    if not path_text:return ''
    import re
    m=re.search(r'(?:^|\s)-D\s+"([^"]+)"',path_text,re.I) or re.search(r"(?:^|\s)-D\s+'([^']+)'",path_text,re.I) or re.search(r'(?:^|\s)-D\s+([^\s]+)',path_text,re.I)
    return m.group(1).strip() if m else ''

def _port_from_conf(data_dir):
    try:
        conf=Path(data_dir)/'postgresql.conf'
        if not conf.exists():return None
        import re
        txt=conf.read_text(encoding='utf-8',errors='ignore')
        vals=re.findall(r'(?m)^\s*port\s*=\s*(\d+)\s*(?:#.*)?$',txt)
        return int(vals[-1]) if vals else None
    except Exception:return None

def _local_pg_detection(configured_port=5432):
    """Discover local PostgreSQL without assuming version, service name or port."""
    services=_postgres_services();pgbin=_find_pg_bin();ports=[]
    def add(p):
        try:p=int(p)
        except:return
        if 1<=p<=65535 and p not in ports:ports.append(p)
    add(configured_port)
    for svc in services:
        add(_port_from_conf(_data_dir_from_service_path(svc.get('path',''))))
    for root in [Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'PostgreSQL',Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'PostgreSQL']:
        if root.exists():
            for conf in root.glob('*/data/postgresql.conf'):add(_port_from_conf(conf.parent))
    for p in range(5432,5441):add(p)
    open_port=None;why=''
    for p in ports:
        ok,msg=_probe('127.0.0.1',p)
        if ok:open_port=p;break
        why=msg
    running=next((x for x in services if str(x.get('state','')).lower()=='running'),services[0] if services else None)
    return {'services':services,'service':running or {},'pgbin':pgbin,'ports':ports,'open_port':open_port,'last_error':why}

def database_diagnostics_v29(self):
    cfg=load_config();n=cfg.get('network',{});sec=load_database_secret()
    if n.get('mode') in {'embedded_hub','embedded_client'}:
        from .remote_sqlite import test_connection
        host='127.0.0.1' if n.get('mode')=='embedded_hub' else str(n.get('host') or '')
        port=int(n.get('port') or 47822);key=sec.get('password','')
        try:test_connection(host,port,key,timeout=2);state='ONLINE';detail='Encrypted database RPC verified.'
        except Exception as ex:state='OFFLINE';detail=str(ex)
        lines=[f'DPN Aqua Labs {_version()} Store Database Diagnostics',f'Engine: Built-in DPN Store Hub',f'Mode: {n.get("mode")}',f'Hub endpoint: {host}:{port}',f'Secure pairing key stored: {"YES" if key else "NO"}',f'Node role: {n.get("node_role")}',f'Status: {state}',detail,'PostgreSQL: NOT REQUIRED']
        text='\n'.join(lines)
        if hasattr(self,'v29_db_diag'):self.v29_db_diag.setPlainText(text)
        return text
    det=_local_pg_detection(n.get('port',5432));service=det.get('service') or {};hosts=[]
    hubish=bool(cfg.get('hub',{}).get('is_hub') or n.get('node_role')=='Store Hub')
    if hubish:hosts+=['127.0.0.1','localhost']
    hosts+=[str(n.get('host') or '127.0.0.1')]
    seen=[];lines=[f'DPN Aqua Labs {_version()} Store Database Diagnostics',f'Mode: {n.get("mode")}',f'Configured host: {n.get("host")}:{n.get("port")}',f'Database: {n.get("database")}  User: {n.get("username")}',f'Password stored: {"YES" if sec.get("password") else "NO"}',f'Hub flag: {bool(cfg.get("hub",{}).get("is_hub"))}',f'Node role: {n.get("node_role")}',f'PostgreSQL service: {service.get("name") or "not detected"} {service.get("state","")}',f'PostgreSQL tools: {det.get("pgbin") or "not detected"}',f'Auto-detected local port: {det.get("open_port") or "none"}']
    for h in hosts:
        if h in seen:continue
        seen.append(h);ok,why=_probe(h,n.get('port',5432));lines.append(f'TCP {h}:{n.get("port",5432)}: {"OPEN" if ok else "CLOSED"} {why}')
    if det.get('open_port') and int(det['open_port'])!=int(n.get('port') or 5432):lines.append(f'NOTE: PostgreSQL is answering locally on port {det["open_port"]}, not configured port {n.get("port")}. Auto Repair can correct this.')
    if det.get('services') and not det.get('open_port'):lines.append('NOTE: PostgreSQL is installed but no local listener was reachable. The service may be stopped or its configuration needs repair.')
    text='\n'.join(lines)
    if hasattr(self,'v29_db_diag'):self.v29_db_diag.setPlainText(text)
    return text

def _run_elevated_ps(script):
    cmd=f"$p=Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-Command','{script.replace(chr(39), chr(39)+chr(39))}');exit $p.ExitCode"
    return subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-Command',cmd],capture_output=True,text=True,timeout=120).returncode

def _launch_hub_repair_wizard(self,reason):
    msg=(reason+'\n\nDPN Aqua Labs can run the built-in Store Hub setup/repair wizard now. It does not install PostgreSQL. It keeps the database local to this Hub PC, configures the encrypted Store Hub service, verifies localhost connectivity, and then enables pairing for other store computers.\n\nOpen the Store Hub wizard now?')
    if QMessageBox.question(self,'Store Database Doctor',msg,QMessageBox.Yes|QMessageBox.No)==QMessageBox.Yes:
        try:self.v28_create_hub()
        except Exception as ex:QMessageBox.critical(self,'Store Database Doctor',f'Could not open Store Hub setup.\n\n{ex}')

def auto_repair_database_v29(self):
    cfg=load_config();n=cfg.setdefault('network',{});hub=cfg.setdefault('hub',{})
    if n.get('mode') in {'embedded_hub','embedded_client'}:
        from .remote_sqlite import test_connection
        sec=load_database_secret();key=sec.get('password','');host='127.0.0.1' if n.get('mode')=='embedded_hub' else str(n.get('host') or '');port=int(n.get('port') or 47822)
        if not key:
            QMessageBox.warning(self,'Store Database Doctor','The built-in Store Hub pairing key is missing. Re-run Create DPN Store Hub on the Hub, or pair this workstation again.');return
        if n.get('mode')=='embedded_hub':
            try:
                test_connection(host,port,key,timeout=1)
            except Exception:
                try:
                    args=[sys.executable,'--hub-server'] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve().parents[1]/'launcher.py'),'--hub-server']
                    flags=(getattr(subprocess,'DETACHED_PROCESS',0)|getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)) if os.name=='nt' else 0
                    subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags);time.sleep(1)
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        try:
            test_connection(host,port,key,timeout=3);database_diagnostics_v29(self);QMessageBox.information(self,'Store Database Doctor',f'Built-in DPN Store Hub verified successfully at {host}:{port}.\n\nNo PostgreSQL installation is required.');return
        except Exception as ex:
            database_diagnostics_v29(self)
            if n.get('mode')=='embedded_hub':QMessageBox.warning(self,'Store Database Doctor',f'The built-in Store Hub is configured but not reachable.\n\n{ex}\n\nCheck Windows Firewall for TCP {port}, then restart DPN Aqua Labs.')
            else:QMessageBox.warning(self,'Store Database Doctor',f'This paired workstation cannot reach the Store Hub at {host}:{port}.\n\n{ex}\n\nConfirm the Hub PC is powered on and on the same store network, or pair this workstation again.')
            return
    configured_port=int(n.get('port') or 5432);det=_local_pg_detection(configured_port);service=det.get('service') or {};is_hub=bool(hub.get('is_hub') or n.get('node_role')=='Store Hub')
    if not is_hub:
        if det.get('services') or det.get('pgbin') or det.get('open_port'):
            detail=[]
            if service.get('name'):detail.append(f"Service: {service.get('name')} ({service.get('state')})")
            if det.get('open_port'):detail.append(f"Local PostgreSQL port: {det.get('open_port')}")
            if det.get('pgbin'):detail.append(f"Tools: {det.get('pgbin')}")
            q='A local PostgreSQL installation was detected on this computer, but DPN Aqua Labs is not marked as the Store Hub.\n\n'+'\n'.join(detail)+'\n\nTreat this computer as the Store Hub and repair the DPN database connection?'
            if QMessageBox.question(self,'Store Database Doctor',q,QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes:return
            is_hub=True;hub['is_hub']=True;n['node_role']='Store Hub'
        else:
            _launch_hub_repair_wizard(self,'This computer is not yet configured as the built-in DPN Store Hub.');return
    if not service.get('name'):
        _launch_hub_repair_wizard(self,'This legacy PostgreSQL Hub configuration can be replaced by the built-in DPN Store Hub.');return
    if str(service.get('state','')).lower()!='running':
        if QMessageBox.question(self,'Start PostgreSQL',f'{service.get("name")} is {service.get("state") or "stopped"}. Start it now with Administrator approval?',QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes:return
        try:
            rc=_run_elevated_ps(f"Start-Service -Name '{service.get('name')}'; Start-Sleep -Seconds 3")
            if rc!=0:raise RuntimeError(f'Windows returned exit code {rc}')
        except Exception as ex:QMessageBox.critical(self,'Store Database Doctor',f'Could not start PostgreSQL.\n\n{ex}');return
        det=_local_pg_detection(configured_port);service=det.get('service') or service
    port=int(det.get('open_port') or configured_port)
    ok,why=_probe('127.0.0.1',port)
    if not ok:
        _launch_hub_repair_wizard(self,f'PostgreSQL is installed, but no local listener could be reached. Last connection error: {why}');return
    app_user=str(n.get('username') or 'dpn_aqua');db=str(n.get('database') or 'dpn_aqua_labs');secret=load_database_secret();app_pw=secret.get('password') or secrets.token_urlsafe(36)
    try:
        from .modern_ui_v26 import _remote_url
        from sqlalchemy import create_engine,text
        eng=create_engine(_remote_url('127.0.0.1',port,db,app_user,app_pw,n.get('sslmode','prefer')),future=True,connect_args={'connect_timeout':4})
        with eng.connect() as c:c.execute(text('SELECT 1'))
        eng.dispose();connected=True
    except Exception:connected=False
    if not connected:
        admin=load_hub_admin_secret();admin_pw=admin.get('password','');pgbin=det.get('pgbin') or _find_pg_bin();psql=str(Path(pgbin)/'psql.exe') if pgbin else ''
        if not admin_pw or not Path(psql).exists():
            _launch_hub_repair_wizard(self,'PostgreSQL is reachable, but the saved DPN database login cannot authenticate and the Hub administrator credential is not available.');return
        env=os.environ.copy();env['PGPASSWORD']=admin_pw
        esc_user=app_user.replace('"','');esc_db=db.replace('"','');esc_pw=app_pw.replace("'","''")
        sql=f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{esc_user}') THEN CREATE ROLE \"{esc_user}\" LOGIN PASSWORD '{esc_pw}'; ELSE ALTER ROLE \"{esc_user}\" WITH LOGIN PASSWORD '{esc_pw}'; END IF; END $$;"
        r=subprocess.run([psql,'-h','127.0.0.1','-p',str(port),'-U','postgres','-d','postgres','-v','ON_ERROR_STOP=1','-c',sql],env=env,capture_output=True,text=True,timeout=30)
        if r.returncode!=0:
            QMessageBox.critical(self,'Store Database Doctor','PostgreSQL answered, but the saved Hub administrator credential could not repair the DPN application login.\n\n'+(r.stderr or r.stdout)[-1200:]);return
        r=subprocess.run([psql,'-h','127.0.0.1','-p',str(port),'-U','postgres','-d','postgres','-tAc',f"SELECT 1 FROM pg_database WHERE datname='{esc_db}'"],env=env,capture_output=True,text=True,timeout=20)
        if (r.stdout or '').strip()!='1':
            createdb=str(Path(pgbin)/'createdb.exe');r2=subprocess.run([createdb,'-h','127.0.0.1','-p',str(port),'-U','postgres','-O',app_user,db],env=env,capture_output=True,text=True,timeout=30)
            if r2.returncode!=0:QMessageBox.critical(self,'Store Database Doctor','Could not recreate the Store database.\n\n'+(r2.stderr or r2.stdout)[-1200:]);return
        subprocess.run([psql,'-h','127.0.0.1','-p',str(port),'-U','postgres','-d',db,'-c',f'GRANT ALL ON SCHEMA public TO "{esc_user}";'],env=env,capture_output=True,text=True,timeout=20)
        try:
            from .modern_ui_v26 import _remote_url
            from sqlalchemy import create_engine,text
            eng=create_engine(_remote_url('127.0.0.1',port,db,app_user,app_pw,n.get('sslmode','prefer')),future=True,connect_args={'connect_timeout':4})
            with eng.connect() as c:c.execute(text('SELECT 1'))
            eng.dispose();connected=True
        except Exception as ex:
            QMessageBox.critical(self,'Store Database Doctor',f'The database account repair completed, but the DPN application still cannot authenticate.\n\n{ex}');return
    n.update({'mode':'network','host':'127.0.0.1','port':port,'database':db,'username':app_user,'node_role':'Store Hub'});hub['is_hub']=True
    if service.get('name'):hub['postgres_service']=service.get('name')
    if det.get('pgbin'):hub['postgres_bin']=det.get('pgbin')
    save_database_secret(app_user,app_pw);save_config(cfg);self.config=cfg
    if hasattr(self,'v26_host'):self.v26_host.setText('127.0.0.1')
    if hasattr(self,'v26_port'):self.v26_port.setValue(port)
    if hasattr(self,'v26_db_password'):self.v26_db_password.setText(app_pw)
    try:
        from .modern_ui_v26 import _remote_url
        from sqlalchemy import create_engine,text
        eng=create_engine(_remote_url('127.0.0.1',port,db,app_user,app_pw,n.get('sslmode','prefer')),future=True,connect_args={'connect_timeout':4})
        with eng.connect() as c:c.execute(text('SELECT 1'))
        eng.dispose();ok=True
    except Exception:ok=False
    database_diagnostics_v29(self)
    if ok:QMessageBox.information(self,'Store Database Doctor',f'Store Hub database connection repaired and verified.\n\nLocal database: 127.0.0.1:{port}\nDatabase: {db}\nUser: {app_user}\n\nRestart DPN Aqua Labs so every page rebuilds its database connection using the repaired settings.')
    else:QMessageBox.warning(self,'Store Database Doctor','Repair steps completed, but the final direct verification failed. Run Diagnostics for the exact service/port state, or run Create DPN Store Hub to rebuild the local Store Hub configuration.')

def system_setup_v29(self):
    w=self._v29_old_page('System Setup');layout=w.layout()
    doctor=QFrame();doctor.setObjectName('v29Doctor');dv=QVBoxLayout(doctor);top=QHBoxLayout();copy=QVBoxLayout();e=QLabel('STORE DATABASE DOCTOR');e.setObjectName('eyebrow');copy.addWidget(e);t=QLabel('Automatic connection diagnosis and Store Hub repair');t.setObjectName('v29Big');copy.addWidget(t);d=QLabel('Checks the built-in encrypted Store Hub first, with PostgreSQL diagnostics available only for advanced deployments. Built-in mode requires no database download or external server installation.');d.setObjectName('subtitle');d.setWordWrap(True);copy.addWidget(d);top.addLayout(copy,1);repair=QPushButton('Auto Detect & Repair');repair.setObjectName('primary');repair.clicked.connect(lambda:auto_repair_database_v29(self));top.addWidget(repair);diag=QPushButton('Run Diagnostics');diag.clicked.connect(lambda:database_diagnostics_v29(self));top.addWidget(diag);dv.addLayout(top);self.v29_db_diag=QPlainTextEdit();self.v29_db_diag.setReadOnly(True);self.v29_db_diag.setMaximumHeight(150);dv.addWidget(self.v29_db_diag);database_diagnostics_v29(self);layout.insertWidget(1,doctor)
    # v2.9.7: surface pairing where administrators actually look for network settings.
    pair=QFrame();pair.setObjectName('v29Doctor');pv=QHBoxLayout(pair);pv.setContentsMargins(18,16,18,16)
    pc=QVBoxLayout();ey=QLabel('STORE HUB & PAIRING CENTER');ey.setObjectName('eyebrow');pc.addWidget(ey)
    pt=QLabel('Connect another DPN Aqua Labs computer without a database password');pt.setObjectName('v29Big');pc.addWidget(pt)
    pd=QLabel('On the Hub PC click Open Pairing. A temporary 6-digit code appears here. Windows workstations use Find My Store; DPN Aqua Labs Mobile uses the same code after connecting to this Hub on mobile port 47823. Windows pairing transfers the encrypted database key automatically; Android receives a separate revocable mobile-device token.');pd.setObjectName('subtitle');pd.setWordWrap(True);pc.addWidget(pd);pv.addLayout(pc,1)
    statusbox=QVBoxLayout();self.v297_pair_code=QLabel('------');self.v297_pair_code.setObjectName('v27Code');self.v297_pair_code.setAlignment(Qt.AlignCenter);statusbox.addWidget(self.v297_pair_code)
    self.v297_pair_state=QLabel('PAIRING CLOSED');self.v297_pair_state.setAlignment(Qt.AlignCenter);self.v297_pair_state.setStyleSheet('font-weight:900;color:#FBBF24');statusbox.addWidget(self.v297_pair_state);pv.addLayout(statusbox)
    controls=QVBoxLayout();op=QPushButton('Open Pairing for 10 Minutes');op.setObjectName('primary');op.clicked.connect(lambda:self.v27_enable_pairing());controls.addWidget(op)
    find=QPushButton('Find My Store / Pair This PC');find.clicked.connect(lambda:self.go('Store Network'));controls.addWidget(find);pv.addLayout(controls);layout.insertWidget(2,pair)

    web=QFrame();web.setObjectName('v29Web');wv=QHBoxLayout(web);cc=QVBoxLayout();a=QLabel('SELF-HOSTED WEB STORE');a.setObjectName('eyebrow');cc.addWidget(a);b=QLabel('POS + Website share one inventory and customer/order database');b.setObjectName('v29Big');cc.addWidget(b);z=QLabel('Run the included Website Server on your own hardware. Online orders appear in Online Orders, reserved stock updates every register, and completed web orders post into POS sales reporting.');z.setObjectName('subtitle');z.setWordWrap(True);cc.addWidget(z);wv.addLayout(cc,1);openb=QPushButton('Website Setup Guide');openb.clicked.connect(lambda:QMessageBox.information(self,'Website Server','See WEBSITE_SELF_HOSTING.md and the website folder included with the v2.9 package.\n\nRecommended deployment: run the website server on the Store Hub or another always-on PC, and place a reverse proxy such as IIS/Nginx/Caddy in front of it for HTTPS.'));wv.addWidget(openb);layout.insertWidget(3,web);return w

def page_v29(self,n):
    if n=='Online Orders':return online_orders_v29(self)
    if n=='System Setup':return system_setup_v29(self)
    return self._v29_old_page(n)

def refresh_v29(self):
    self._v29_old_refresh()
    if hasattr(self,'v29_orders'):
        try:refresh_online_orders_v29(self)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

def apply_modern_ui_v29(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V29_STYLE not in mod.STYLE:mod.STYLE+=V29_STYLE
    Main._v29_old_page=Main.page;Main._v29_old_refresh=Main.refresh
    old_build=Main.build
    def build(self,*a,**kw):
        old_build(self,*a,**kw)
        if 'Online Orders' not in getattr(self,'pages',{}):
            self.add('Online Orders',self.page('Online Orders'))
        # v2.22 role enforcement ran before this page was added; apply it to the
        # already-created Online Orders nav button as well.
        try:
            from .modern_ui_v22 import can_access
            b=getattr(self,'nav_buttons',{}).get('Online Orders')
            if b:
                ok=can_access(self,'Online Orders');b.setEnabled(ok);b.setVisible(ok)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    Main.build=build
    Main.page=page_v29;Main.refresh=refresh_v29
    Main.v29_auto_repair_database=auto_repair_database_v29;Main.v29_database_diagnostics=database_diagnostics_v29
    Main.v29_refresh_online_orders=refresh_online_orders_v29
