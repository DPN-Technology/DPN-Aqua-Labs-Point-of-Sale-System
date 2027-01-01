"""DPN Aqua Labs v2.16 — Returns/Exchanges/Livestock Guarantees + Cash Office.

This overlay is intentionally last. It replaces the legacy full-refund page and
turns Cash Drawer into a dual-safe cash office while preserving v2.15 register
hardware/customer-display behavior.
"""
from __future__ import annotations

import logging
from datetime import datetime, date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import *
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .db import *
from .modern_ui import _money, _set_item, _dialog_shell, _fit_dialog_to_screen
from .ui_safety import scroll_layout_above_footer
from .modern_ui_v24 import _button, _has_manager_access
from .modern_ui_v25 import _open_cash_session_for_terminal, _signed_money
from .register_peripherals import kick_cash_drawer, print_receipt_html
from .retail import canonical_tender
from .returns_cash_office import (
    _lock_open_cash_session, deposit_custody_balance, drawer_metrics, post_deposit_drop,
    post_safe_cash_adjustment, prepare_bank_deposit, process_exchange,
    process_livestock_guarantee, process_return, record_safe_cash_count,
    return_drawer_to_safe, returnable_lines, safe_cash_balance,
    transfer_safe_to_drawer, void_deposit_drop, void_safe_cash_transaction,
)

_LOG=logging.getLogger(__name__)


def _selected_id(table, col=0):
    if table is None:return None
    r=table.currentRow()
    if r<0:return None
    it=table.item(r,col)
    if not it:return None
    v=it.data(Qt.UserRole)
    if v is not None:
        try:return int(v)
        except Exception:return v
    try:return int(str(it.text()).lstrip('#'))
    except Exception:return None


def _manager_threshold(self):
    cfg=self.config.setdefault('returns',{})
    return float(cfg.get('manager_approval_threshold') or 100.0)


def _cash_manager_access(self):
    """Resolve cash-office management authority across legacy and custom roles.

    Real deployments often use executive titles (CEO/COO/CFO/etc.) rather than
    the retail preset role names.  Those accounts must not lose Cash Office
    authority merely because an older overlay only knew ``Store Manager``.
    """
    if _has_manager_access(self):
        return True
    role=str(getattr(getattr(self,'e',None),'role','') or '').strip()
    role_key=' '.join(role.lower().replace('/',' ').replace('-',' ').split())
    executive_tokens={
        'ceo','coo','cfo','cto','cio','cso','csoo','cmo','cdo','clo',
        'chief executive officer','chief operations officer','chief operating officer',
        'chief financial officer','chief technology officer','chief information officer',
        'chief security officer','chief server operations officer','chief marketing officer',
        'chief design officer','chief legal officer','owner','executive','administrator','admin',
        'general manager','store manager','operations manager','manager'
    }
    if role_key in executive_tokens or role_key.startswith('chief '):
        return True
    try:
        from .modern_ui_v22 import effective_permissions
        perms=set(effective_permissions(role))
        # A custom role with Cash plus any management/audit authority is a cash manager.
        return 'cash' in perms and bool(perms & {'endofday','reports','users','permissions','audit','settings'})
    except Exception as exc:
        _LOG.warning('Could not resolve Cash Office manager permissions', exc_info=exc)
        return False


def _refresh_cash_office_safely(self):
    """Refresh the application without making a committed cash action look failed."""
    try:
        self.refresh()
        return
    except Exception as exc:
        _LOG.exception('Application refresh failed after Cash Office transaction')
    # Fallback refresh only the critical Cash Office totals.  A failure in an
    # unrelated page must never hide the fact that a money transaction committed.
    try:
        with Session() as s:
            safe=safe_cash_balance(s); custody=deposit_custody_balance(s)
            cs=_open_cash_session_for_terminal(s,self); dm=drawer_metrics(s,cs) if cs else None
        if hasattr(self,'v2160_safe_balance'): self.v2160_safe_balance.setText(_money(safe))
        if hasattr(self,'v2160_deposit_custody'): self.v2160_deposit_custody.setText(_money(custody))
        if hasattr(self,'v2160_drawer_expected'): self.v2160_drawer_expected.setText(_money(dm['expected'] if dm else 0))
    except Exception as exc:
        _LOG.exception('Cash Office fallback refresh failed')


def _selected_open_drawer_for_close(self, s):
    """Resolve the intended open drawer even after terminal/node identity changes.

    A reinstall or Store Hub re-pair can change node_id while an existing OPEN
    drawer remains linked to the previous node.  Closing must still be possible.
    """
    cs=_open_cash_session_for_terminal(s,self)
    if cs:
        return cs
    eid=getattr(getattr(self,'e',None),'id',None)
    # First recover an OPEN drawer owned by the signed-in operator regardless of
    # whether it is still linked to an obsolete terminal identity.
    mine=(s.query(CashSession).filter(CashSession.status=='OPEN',CashSession.employee_id==eid)
          .order_by(CashSession.id.desc()).all()) if eid else []
    if len(mine)==1:
        return mine[0]
    table=getattr(self,'v2160_drawer_sessions',None)
    sid=_selected_id(table) if table is not None else None
    if sid:
        selected=s.get(CashSession,int(sid))
        if selected and selected.status=='OPEN' and (selected.employee_id==eid or _cash_manager_access(self)):
            return selected
    opens=s.query(CashSession).filter_by(status='OPEN').order_by(CashSession.id.desc()).all()
    # If there is only one open drawer in the store there is no ambiguity.
    if len(opens)==1:
        return opens[0]
    # Managers can close another terminal's selected drawer when several are open.
    if _cash_manager_access(self) and sid:
        selected=s.get(CashSession,int(sid))
        if selected and selected.status=='OPEN':
            return selected
    return None


def _refund_methods(original=''):
    vals=['Original Tender','Cash','Card','Store Credit','Gift Card']
    if original and original not in vals:vals.append(original)
    return vals


def _open_drawer_id(self):
    with Session() as s:
        cs=_open_cash_session_for_terminal(s,self)
        return cs.id if cs else None


def _sale_label(sale, customer):
    who=customer.name if customer else 'Walk-In Customer'
    return f"Sale #{sale.id} • {sale.created_at:%Y-%m-%d %H:%M} • {who} • {_money(sale.total)}"


def returns_page_v2160(self):
    w,l=self.page_shell('Returns, Exchanges & Guarantees','Partial item returns, exchanges, refund tender control, inventory disposition and livestock guarantee claims')
    cards=QHBoxLayout()
    for title,attr,sub in [
        ('Refunded Today','v2160_ret_today','Return credits today'),
        ('Exchanges','v2160_exchange_today','Today'),
        ('Guarantee Claims','v2160_claim_today','Today'),
        ('Manager Threshold','v2160_return_threshold','Approval control'),
    ]:
        f,v=self.stat_card(title,'$0.00' if title in {'Refunded Today','Manager Threshold'} else '0',sub,title=='Refunded Today');setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards)
    bar=QFrame();bar.setObjectName('command');bh=QHBoxLayout(bar);self.v2160_return_search=QLineEdit();self.v2160_return_search.setPlaceholderText('Search sale #, customer, payment, operator or return state…');self.v2160_return_search.textChanged.connect(self.refresh);bh.addWidget(self.v2160_return_search,1)
    for text,slot,obj in [('View Sale',self.v2160_view_sale,'secondary'),('Return Selected Items',self.v2160_return_items,'primary'),('Exchange Selected Items',self.v2160_exchange_items,'primary'),('Livestock Guarantee',self.v2160_livestock_claim,'secondary')]:
        b=QPushButton(text);b.setObjectName(obj);b.clicked.connect(slot);bh.addWidget(b)
    l.addWidget(bar)
    tabs=QTabWidget();
    sale_tab=QWidget();sv=QVBoxLayout(sale_tab);self.v2160_sales=self.modern_table(['Sale','Date','Customer','Total','Payment','Return State','Operator']);self.v2160_sales.doubleClicked.connect(lambda *_:self.v2160_view_sale());sv.addWidget(self.v2160_sales);tabs.addTab(sale_tab,'Original Sales')
    hist=QWidget();hv=QVBoxLayout(hist);self.v2160_returns=self.modern_table(['Return','Date','Sale','Type','Amount','Refund / Settlement','Reason','Employee','Exchange Sale']);hv.addWidget(self.v2160_returns);tabs.addTab(hist,'Return / Exchange History')
    claims=QWidget();cv=QVBoxLayout(claims);self.v2160_claims=self.modern_table(['Claim','Date','Sale','Livestock','Customer','Amount','Resolution','Reason','Employee']);cv.addWidget(self.v2160_claims);tabs.addTab(claims,'Livestock Guarantees')
    l.addWidget(tabs,1)
    info=QLabel('Returned inventory must be dispositioned as RESTOCK, DAMAGED, QUARANTINE, VENDOR RETURN or DISPOSAL. Card and online refunds require an external processor refund reference; Aqua Labs never stores raw card data.');info.setWordWrap(True);info.setObjectName('subtitle');l.addWidget(info)
    return w


def v2160_view_sale(self):
    sid=_selected_id(getattr(self,'v2160_sales',None))
    if not sid:QMessageBox.information(self,'Returns','Select an original sale first.');return
    with Session() as s:
        sale=s.get(Sale,sid);cust=s.get(Customer,sale.customer_id) if sale and sale.customer_id else None;emp=s.get(Employee,sale.employee_id) if sale and sale.employee_id else None;items=s.query(SaleItem).filter_by(sale_id=sid).all();products={p.id:p for p in s.query(Product).filter(Product.id.in_([x.product_id for x in items])).all()} if items else {};remaining={x['sale_item_id']:x for x in returnable_lines(s,sid)}
        rets=s.query(Return).filter_by(sale_id=sid,status='COMPLETED').order_by(Return.id).all()
    if not sale:return
    d=QDialog(self);d.setWindowTitle(f'Sale #{sid} — Return Eligibility');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,760,620);v=QVBoxLayout(d);hero=QLabel(_sale_label(sale,cust));hero.setObjectName('v24Big');hero.setWordWrap(True);v.addWidget(hero);sub=QLabel(f"Payment: {sale.payment_method} • Operator: {emp.name if emp else 'System'} • Return state: {getattr(sale,'return_status','NONE') or 'NONE'}");sub.setObjectName('subtitle');v.addWidget(sub)
    t=self.modern_table(['Product','Sold','Returnable','Unit Price','Approx Refund / Unit']);t.setRowCount(len(items))
    for r,x in enumerate(items):
        p=products.get(x.product_id);rem=remaining.get(x.id);vals=[p.name if p else f'Product #{x.product_id}',x.quantity,rem['remaining_qty'] if rem else 0,_money(x.unit_price),_money(rem['unit_refund'] if rem else 0)]
        for c,z in enumerate(vals):_set_item(t,r,c,z)
    v.addWidget(t,1)
    if rets:
        rr=QLabel('Return history: '+ ' • '.join(f"{x.return_number or '#'+str(x.id)} {_money(x.amount)} {x.return_type}" for x in rets));rr.setWordWrap(True);rr.setObjectName('subtitle');v.addWidget(rr)
    bb=QDialogButtonBox(QDialogButtonBox.Close);bb.rejected.connect(d.reject);bb.accepted.connect(d.accept);v.addWidget(bb);d.exec()


def _return_selection_dialog(self,sid,title,exchange=False):
    with Session() as s:
        sale=s.get(Sale,sid);lines=returnable_lines(s,sid);cust=s.get(Customer,sale.customer_id) if sale and sale.customer_id else None
    if not sale or not lines:QMessageBox.information(self,'Returns','This sale has no remaining returnable item quantities.');return None
    d=QDialog(self);d.setWindowTitle(title);d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,900,720);root=QVBoxLayout(d);hero=QLabel(_sale_label(sale,cust));hero.setObjectName('v24Big');hero.setWordWrap(True);root.addWidget(hero)
    table=self.modern_table(['Product','Sold','Returnable','Refund / Unit','Return Qty','Disposition']);table.setRowCount(len(lines));widgets=[]
    for r,line in enumerate(lines):
        p=line['product'];vals=[p.name if p else f"Product #{line['product_id']}",line['sold_qty'],line['remaining_qty'],_money(line['unit_refund'])]
        for c,z in enumerate(vals):_set_item(table,r,c,z,line['sale_item_id'] if c==0 else None)
        qty=QSpinBox();qty.setRange(0,line['remaining_qty']);disp=QComboBox();disp.addItems(['RESTOCK','DAMAGED','QUARANTINE','VENDOR RETURN','DISPOSAL']);table.setCellWidget(r,4,qty);table.setCellWidget(r,5,disp);widgets.append((line,qty,disp))
    root.addWidget(table,1)
    reason=QComboBox();reason.setEditable(True);reason.addItems(['Customer changed mind','Defective','Wrong item','Damaged','Pricing error','Warranty / guarantee','Other']);notes=QTextEdit();notes.setMaximumHeight(80)
    form=QFormLayout();form.addRow('Reason',reason);form.addRow('Notes',notes)
    method=None;ext=None;gift=None
    if not exchange:
        method=QComboBox();method.addItems(_refund_methods(sale.payment_method));ext=QLineEdit();ext.setPlaceholderText('Required for card or online refund — external refund/reference ID');gift=QLineEdit();gift.setPlaceholderText('Optional existing gift-card code; blank creates a new return card');form.addRow('Refund method',method);form.addRow('External refund reference',ext);form.addRow('Gift-card code',gift)
    root.addLayout(form)
    threshold=_manager_threshold(self);note=QLabel(f'Manager approval threshold: {_money(threshold)}. Current user: {self.e.name} ({self.e.role}).');note.setObjectName('subtitle');root.addWidget(note)
    buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);root.addWidget(buttons)
    scroll_layout_above_footer(root, buttons, horizontal=True)
    if d.exec()!=QDialog.Accepted:return None
    sels=[];estimated=0.0
    for line,qty,disp in widgets:
        if qty.value()>0:
            sels.append({'sale_item_id':line['sale_item_id'],'quantity':qty.value(),'disposition':disp.currentText(),'reason':reason.currentText().strip()});estimated+=line['unit_refund']*qty.value()
    if not sels:QMessageBox.warning(self,'Returns','Select at least one return quantity.');return None
    if estimated>threshold+0.001 and not _cash_manager_access(self):QMessageBox.critical(self,'Manager Approval Required',f'This return is approximately {_money(estimated)} and exceeds the {_money(threshold)} approval threshold. A Sales Lead or higher must process it.');return None
    return {'sale':sale,'selections':sels,'estimated':estimated,'reason':reason.currentText().strip(),'notes':notes.toPlainText().strip(),'method':method.currentText() if method else None,'external_ref':ext.text().strip() if ext else '','gift_card_code':gift.text().strip() if gift else ''}


def _return_receipt(self,return_id):
    try:
        with Session() as s:
            ret=s.get(Return,return_id);sale=s.get(Sale,ret.sale_id) if ret else None;cust=s.get(Customer,ret.customer_id) if ret and ret.customer_id else None;emp=s.get(Employee,ret.employee_id) if ret and ret.employee_id else None;rows=s.query(ReturnItem).filter_by(return_id=return_id).all() if ret else [];products={p.id:p for p in s.query(Product).filter(Product.id.in_([x.product_id for x in rows])).all()} if rows else {}
        if not ret:return None
        folder=APP_DATA/'receipts'/'returns';folder.mkdir(parents=True,exist_ok=True);path=folder/f"{ret.return_number or 'RETURN-'+str(ret.id)}.pdf";width=80*mm;height=max(130,75+len(rows)*7)*mm;c=canvas.Canvas(str(path),pagesize=(width,height));y=height-8*mm;logo=Path(__file__).resolve().parent.parent/'assets'/'dpn_aqua_labs_logo.png'
        if logo.exists():
            try:c.drawImage(ImageReader(str(logo)),width/2-11*mm,y-18*mm,width=22*mm,height=18*mm,preserveAspectRatio=True,mask='auto');y-=21*mm
            except Exception as exc:_LOG.debug('Return receipt logo skipped',exc_info=exc)
        c.setFont('Helvetica-Bold',11);c.drawCentredString(width/2,y,'DPN Aqua Labs');y-=5*mm;c.setFont('Helvetica-Bold',9);c.drawCentredString(width/2,y,ret.return_type.replace('_',' '));y-=6*mm;c.setFont('Helvetica',7.5);c.drawString(5*mm,y,f"{ret.return_number or '#'+str(ret.id)}  {ret.created_at:%Y-%m-%d %H:%M}");y-=4*mm;c.drawString(5*mm,y,f"Original Sale #{ret.sale_id}  Customer: {(cust.name if cust else 'Walk-In')[:28]}");y-=4*mm;c.drawString(5*mm,y,f"Employee: {(emp.name if emp else 'System')[:30]}");y-=5*mm;c.line(5*mm,y,width-5*mm,y);y-=5*mm
        for x in rows:
            p=products.get(x.product_id);c.drawString(5*mm,y,f"{x.quantity} x {(p.name if p else 'Product')[:30]} [{x.disposition}]");c.drawRightString(width-5*mm,y,_money(x.refund_amount));y-=5*mm
        c.line(5*mm,y,width-5*mm,y);y-=5*mm;c.setFont('Helvetica-Bold',10);c.drawString(5*mm,y,'RETURN CREDIT');c.drawRightString(width-5*mm,y,_money(ret.amount));y-=5*mm;c.setFont('Helvetica',7.5);c.drawString(5*mm,y,f"Settlement: {ret.refund_method}");y-=4*mm;c.drawString(5*mm,y,f"Reason: {ret.reason[:55]}");y-=6*mm;c.drawCentredString(width/2,y,'Retain this receipt for your records');c.save()
        cfg=self.config.get('retail_hardware',{}).get('receipt',{})
        if cfg.get('auto_print'):
            lines=''.join(f"<tr><td>{x.quantity} x {(products.get(x.product_id).name if products.get(x.product_id) else 'Product')}</td><td style='text-align:right'>{_money(x.refund_amount)}</td></tr>" for x in rows)
            html=f"<html><body><div style='font-family:Arial;width:280px'><h2 style='text-align:center'>DPN Aqua Labs</h2><h3>{ret.return_type.replace('_',' ')}</h3><p>{ret.return_number}<br>Original Sale #{ret.sale_id}<br>Customer: {cust.name if cust else 'Walk-In'}</p><table style='width:100%'>{lines}</table><hr><h3>Credit: {_money(ret.amount)}</h3><p>Settlement: {ret.refund_method}<br>{ret.reason}</p></div></body></html>"
            print_receipt_html(self.config,html)
        return path
    except Exception as exc:_LOG.exception('Return receipt generation failed');return None


def v2160_return_items(self):
    sid=_selected_id(getattr(self,'v2160_sales',None))
    if not sid:QMessageBox.information(self,'Returns','Select an original sale first.');return
    data=_return_selection_dialog(self,sid,'Return Selected Items')
    if not data:return
    csid=_open_drawer_id(self) if data['method'] in {'Cash','Original Tender'} else None
    if data['method']=='Original Tender' and canonical_tender(data['sale'].payment_method)!='Cash':csid=None
    try:
        rid=process_return(sid,data['selections'],self.e.id,data['method'],data['reason'],cash_session_id=csid,manager_id=self.e.id if _cash_manager_access(self) else None,notes=data['notes'],external_ref=data['external_ref'],gift_card_code=data['gift_card_code'])
    except Exception as ex:QMessageBox.critical(self,'Return Failed',str(ex));return
    with Session() as s:ret=s.get(Return,rid);method=ret.refund_method if ret else data['method']
    effective_method=canonical_tender(data['sale'].payment_method) if method=='Original Tender' else canonical_tender(method)
    if effective_method=='Cash':
        try:kick_cash_drawer(self.config)
        except Exception as exc:_LOG.exception('Drawer open after cash refund failed')
    path=_return_receipt(self,rid);self.refresh();QMessageBox.information(self,'Return Complete',f"Return #{rid} completed for approximately {_money(data['estimated'])}.\n\nReceipt: {path or 'not generated'}")


def v2160_exchange_items(self):
    sid=_selected_id(getattr(self,'v2160_sales',None))
    if not sid:QMessageBox.information(self,'Exchange','Select an original sale first.');return
    data=_return_selection_dialog(self,sid,'Exchange — Select Returned Items',exchange=True)
    if not data:return
    with Session() as s:products=s.query(Product).filter(Product.active==True,Product.quantity>0).order_by(Product.name).all()
    if not products:QMessageBox.warning(self,'Exchange','No replacement products are available in stock.');return
    d=QDialog(self);d.setWindowTitle('Exchange — Replacement Items & Settlement');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,800,650);root=QVBoxLayout(d);credit=QLabel(f"Estimated return credit: {_money(data['estimated'])}");credit.setObjectName('v24Big');root.addWidget(credit);bar=QHBoxLayout();combo=QComboBox();combo.setEditable(True)
    for p in products:combo.addItem(f"{p.name} • {p.sku} • {_money(p.price)} • {p.quantity} on hand",p.id)
    qty=QSpinBox();qty.setRange(1,999);add=QPushButton('Add Replacement');bar.addWidget(combo,1);bar.addWidget(qty);bar.addWidget(add);root.addLayout(bar);tbl=self.modern_table(['Product','Qty','Unit Price','Line']);root.addWidget(tbl,1);repls={}
    def redraw():
        tbl.setRowCount(len(repls))
        for r,(pid,row) in enumerate(repls.items()):
            for c,z in enumerate([row['name'],row['quantity'],_money(row['price']),_money(row['price']*row['quantity'])]):_set_item(tbl,r,c,z,pid if c==0 else None)
    def addrow():
        pid=combo.currentData();p=next((x for x in products if x.id==pid),None)
        if not p:return
        q=min(qty.value(),int(p.quantity or 0));repls[pid]={'product_id':pid,'quantity':q,'name':p.name,'price':float(p.price or 0)};redraw()
    add.clicked.connect(addrow);rem=QPushButton('Remove Selected Replacement');rem.clicked.connect(lambda: (repls.pop(_selected_id(tbl),None),redraw()) if _selected_id(tbl) else None);root.addWidget(rem)
    form=QFormLayout();method=QComboBox();method.addItems(['Cash','Card','Store Credit','Gift Card','Check','Other','None']);ext=QLineEdit();ext.setPlaceholderText('External card reference when Card is used');gift=QLineEdit();gift.setPlaceholderText('Gift-card code for refund difference');notes=QTextEdit();notes.setMaximumHeight(80);form.addRow('Difference settlement',method);form.addRow('External card reference',ext);form.addRow('Gift-card code',gift);form.addRow('Exchange notes',notes);root.addLayout(form);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);root.addWidget(bb)
    scroll_layout_above_footer(root, bb, horizontal=True)
    if d.exec()!=QDialog.Accepted:return
    if not repls:QMessageBox.warning(self,'Exchange','Add at least one replacement item.');return
    csid=_open_drawer_id(self) if method.currentText()=='Cash' else None
    try:rid,new_sid,diff=process_exchange(sid,data['selections'],list(repls.values()),self.e.id,method.currentText(),data['reason'],cash_session_id=csid,manager_id=self.e.id if _cash_manager_access(self) else None,external_ref=ext.text().strip(),gift_card_code=gift.text().strip(),notes=notes.toPlainText().strip())
    except Exception as ex:QMessageBox.critical(self,'Exchange Failed',str(ex));return
    if method.currentText()=='Cash' and abs(diff)>0.009:
        try:kick_cash_drawer(self.config)
        except Exception as exc:_LOG.exception('Drawer open after exchange cash settlement failed')
    _return_receipt(self,rid)
    try:
        with Session() as s:ns=s.get(Sale,new_sid)
        if ns:self.make_receipt(ns)
    except Exception as exc:_LOG.debug('Exchange replacement receipt failed',exc_info=exc)
    self.refresh();QMessageBox.information(self,'Exchange Complete',f"Exchange completed.\nReturn #{rid}\nReplacement Sale #{new_sid}\nDifference: {_signed_money(diff)}")


def v2160_livestock_claim(self):
    sid=_selected_id(getattr(self,'v2160_sales',None)) or 0
    d,root,form=_dialog_shell(self,'Livestock Guarantee Claim',680);info=QLabel('Document the original sale, livestock identity, water-test evidence and resolution. This creates a permanent guarantee claim and refund/credit record.');info.setWordWrap(True);info.setObjectName('subtitle');root.insertWidget(1,info);saleid=QSpinBox();saleid.setRange(1,999999999);saleid.setValue(int(sid or 1));live=QComboBox();live.addItem('Not linked to a livestock registry record',None)
    with Session() as s:
        for x in s.query(Livestock).order_by(Livestock.id.desc()).limit(1000).all():live.addItem(f"{x.tag} • {x.name} • {x.species}",x.id)
    amount=QDoubleSpinBox();amount.setRange(.01,999999);amount.setDecimals(2);amount.setPrefix('$');method=QComboBox();method.addItems(['Original Tender','Cash','Card','Store Credit','Gift Card']);reason=QTextEdit();reason.setMaximumHeight(80);reason.setPlaceholderText('Describe the livestock loss/claim and policy reason');temp=QDoubleSpinBox();temp.setRange(0,120);temp.setDecimals(2);ph=QDoubleSpinBox();ph.setRange(0,14);ph.setDecimals(2);amm=QDoubleSpinBox();amm.setRange(0,100);amm.setDecimals(3);nitrite=QDoubleSpinBox();nitrite.setRange(0,100);nitrite.setDecimals(3);nitrate=QDoubleSpinBox();nitrate.setRange(0,500);nitrate.setDecimals(2);sal=QDoubleSpinBox();sal.setRange(0,60);sal.setDecimals(3);ext=QLineEdit();gift=QLineEdit();evidence=QLineEdit();browse=QPushButton('Browse Evidence');erow=QWidget();eh=QHBoxLayout(erow);eh.setContentsMargins(0,0,0,0);eh.addWidget(evidence,1);eh.addWidget(browse);browse.clicked.connect(lambda: evidence.setText(QFileDialog.getOpenFileName(d,'Select Claim Evidence','','Images / Documents (*.png *.jpg *.jpeg *.pdf);;All Files (*)')[0]));notes=QTextEdit();notes.setMaximumHeight(80)
    for label,w in [('Original Sale #',saleid),('Livestock / lot',live),('Claim amount',amount),('Resolution / refund method',method),('Reason',reason),('Customer water temperature °F',temp),('Customer pH',ph),('Ammonia ppm',amm),('Nitrite ppm',nitrite),('Nitrate ppm',nitrate),('Salinity',sal),('External card reference',ext),('Gift-card code',gift),('Evidence / photo',erow),('Internal notes',notes)]:form.addRow(label,w)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);root.addWidget(bb)
    def sale_changed(v):
        with Session() as s:x=s.get(Sale,v)
        if x:amount.setMaximum(max(.01,float(x.total or 0)));amount.setValue(min(amount.maximum(),float(x.total or 0)))
    saleid.valueChanged.connect(sale_changed);sale_changed(saleid.value())
    if d.exec()!=QDialog.Accepted:return
    if amount.value()>_manager_threshold(self)+.001 and not _cash_manager_access(self):QMessageBox.critical(self,'Manager Approval Required','This livestock guarantee exceeds the configured manager approval threshold.');return
    csid=_open_drawer_id(self) if method.currentText() in {'Cash','Original Tender'} else None
    try:cid=process_livestock_guarantee(saleid.value(),self.e.id,amount.value(),method.currentText(),reason.toPlainText().strip(),cash_session_id=csid,livestock_id=live.currentData(),manager_id=self.e.id if _cash_manager_access(self) else None,water={'temp':temp.value(),'ph':ph.value(),'ammonia':amm.value(),'nitrite':nitrite.value(),'nitrate':nitrate.value(),'salinity':sal.value()},evidence_path=evidence.text(),notes=notes.toPlainText(),external_ref=ext.text(),gift_card_code=gift.text())
    except Exception as ex:QMessageBox.critical(self,'Guarantee Claim Failed',str(ex));return
    if method.currentText()=='Cash':
        try:kick_cash_drawer(self.config)
        except Exception as exc:_LOG.exception('Drawer open after livestock cash claim failed')
    self.refresh();QMessageBox.information(self,'Livestock Guarantee',f'Guarantee claim #{cid} recorded.')


def cash_office_page_v2160(self):
    w,l=self.page_shell('Cash Office — Drawers, Deposit Drops & Safe Cash','Separate register cash, deposit custody and operating change funds with auditable transfers and reconciliation')
    cards=QHBoxLayout()
    for title,attr,sub in [('Drawer Expected','v2160_drawer_expected','Current terminal'),('Safe Cash','v2160_safe_balance','Operating change fund'),('Deposit Custody','v2160_deposit_custody','Drops awaiting bank'),('Last Safe Count +/-','v2160_safe_variance','Reconciliation')]:
        f,v=self.stat_card(title,'$0.00',sub,title=='Drawer Expected');setattr(self,attr,v);cards.addWidget(f)
    l.addLayout(cards)
    bar=QFrame();bar.setObjectName('command');bh=QHBoxLayout(bar)
    actions=[('Open Drawer',self.open_cash,'primary'),('Close & Reconcile',self.close_cash,'secondary'),('DEPOSIT DROP',self.v2160_deposit_drop,'primary'),('Safe Cash → Drawer',self.v2160_safe_to_drawer,'secondary'),('Drawer → Safe Cash',self.v2160_drawer_to_safe,'secondary'),('Count Safe Cash',self.v2160_count_safe_cash,'secondary'),('Register Hardware',self.edit_retail_hardware_settings,'secondary')]
    for text,slot,obj in actions:b=QPushButton(text);b.setObjectName(obj);b.clicked.connect(slot);bh.addWidget(b)
    l.addWidget(bar)
    admin=QFrame();admin.setObjectName('command');ah=QHBoxLayout(admin);ah.addWidget(QLabel('MANAGER CASH OFFICE'))
    for text,slot in [('Add Safe Cash',self.v2160_add_safe_cash),('Remove Safe Cash',self.v2160_remove_safe_cash),('Void Safe Cash Tx',self.v2160_void_safe_cash),('Void Deposit Drop',self.v2160_void_deposit_drop),('Prepare Bank Deposit',self.v2160_prepare_bank_deposit)]:
        b=QPushButton(text);b.clicked.connect(slot);ah.addWidget(b)
    ah.addStretch();l.addWidget(admin)
    tabs=QTabWidget();
    t=QWidget();v=QVBoxLayout(t);self.v2160_drawer_sessions=self.modern_table(['Session','Terminal','Opened','Closed','Opening','Expected','Counted','Drawer +/-','Status']);v.addWidget(self.v2160_drawer_sessions);tabs.addTab(t,'Drawer Sessions')
    t=QWidget();v=QVBoxLayout(t);self.v2160_drops=self.modern_table(['Drop','Time','Drawer','Employee','Amount','Bag','Reason','Status','Bank Deposit']);self.v2160_drops.setSelectionBehavior(QAbstractItemView.SelectRows);self.v2160_drops.setSelectionMode(QAbstractItemView.ExtendedSelection);v.addWidget(self.v2160_drops);tabs.addTab(t,'Deposit Drops')
    t=QWidget();v=QVBoxLayout(t);self.v2160_safe_ledger=self.modern_table(['Tx','Time','Type','Amount','Drawer','Employee','Reference','Witness','Status','Notes']);v.addWidget(self.v2160_safe_ledger);tabs.addTab(t,'Safe Cash Ledger')
    t=QWidget();v=QVBoxLayout(t);self.v2160_drawer_moves=self.modern_table(['Move','Time','Drawer','Type','Amount','Employee','Reference','Reason','Status']);v.addWidget(self.v2160_drawer_moves);tabs.addTab(t,'Drawer Cash Movements')
    t=QWidget();v=QVBoxLayout(t);self.v2160_deposits=self.modern_table(['Deposit','Time','Amount','Bag','Bank Reference','Status','Employee']);v.addWidget(self.v2160_deposits);tabs.addTab(t,'Bank Deposits')
    t=QWidget();v=QVBoxLayout(t);self.v2160_safe_counts=self.modern_table(['Count','Business Date','Time','Expected','Counted','Variance','Employee','Notes']);v.addWidget(self.v2160_safe_counts);tabs.addTab(t,'Safe Cash Counts')
    l.addWidget(tabs,1)
    return w


def v2160_deposit_drop(self):
    csid=_open_drawer_id(self)
    if not csid:QMessageBox.warning(self,'Deposit Drop','Open a cash drawer first.');return
    with Session() as s:cs=s.get(CashSession,csid);m=drawer_metrics(s,cs)
    cashmgmt=self.config.get('retail_hardware',{}).get('cash_management',{});minimum=float(cashmgmt.get('minimum_float') or 100);threshold=float(cashmgmt.get('safe_drop_threshold') or 500);available=max(0,m['expected']-minimum);suggested=max(0,m['expected']-threshold)
    if available<=.009:QMessageBox.information(self,'Deposit Drop',f"Drawer expected cash is {_money(m['expected'])}; minimum float is {_money(minimum)}. There is no deposit-drop capacity.");return
    d=QDialog(self);d.setWindowTitle('Deposit Drop — Drawer to Deposit Custody');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,580,500);v=QVBoxLayout(d);lab=QLabel(f"Expected drawer cash: {_money(m['expected'])}\nMinimum drawer float: {_money(minimum)}\n\nDeposit Drops are BANK-DEPOSIT money. They do not become Safe Cash and cannot be used to refill another register.");lab.setWordWrap(True);lab.setObjectName('subtitle');v.addWidget(lab);f=QFormLayout();amt=QDoubleSpinBox();amt.setRange(.01,available);amt.setDecimals(2);amt.setPrefix('$');amt.setValue(round(suggested if suggested>.01 else available,2));bag=QLineEdit();bag.setPlaceholderText('Deposit bag / envelope ID');reason=QComboBox();reason.setEditable(True);reason.addItems(['Excess drawer cash','Scheduled deposit drop','End-of-shift deposit drop','Manager-directed deposit drop']);witness=QLineEdit();notes=QTextEdit();notes.setMaximumHeight(80)
    for label,wid in [('Amount',amt),('Deposit bag / envelope',bag),('Reason',reason),('Witness / manager',witness),('Notes',notes)]:f.addRow(label,wid)
    v.addLayout(f);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    scroll_layout_above_footer(v, bb)
    if d.exec()!=QDialog.Accepted:return
    try:did=post_deposit_drop(self.e.id,csid,amt.value(),bag.text(),reason.currentText(),witness.text(),notes.toPlainText())
    except Exception as ex:QMessageBox.critical(self,'Deposit Drop Failed',str(ex));return
    self.refresh();QMessageBox.information(self,'Deposit Drop Posted',f'Deposit drop #{did} posted for {_money(amt.value())}. It is now in Deposit Custody awaiting bank deposit.')


def _cash_transfer_dialog(self,title,description,max_amount=None,default_amount=0):
    d=QDialog(self);d.setWindowTitle(title);d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,560,430);v=QVBoxLayout(d);lab=QLabel(description);lab.setWordWrap(True);lab.setObjectName('subtitle');v.addWidget(lab);f=QFormLayout();amt=QDoubleSpinBox();amt.setRange(.01,max_amount if max_amount is not None else 999999);amt.setDecimals(2);amt.setPrefix('$');amt.setValue(min(float(max_amount or 999999),max(.01,float(default_amount or 0.01))));ref=QLineEdit();ref.setPlaceholderText('Change order / bag / manager reference');witness=QLineEdit();notes=QTextEdit();notes.setMaximumHeight(80)
    for a,b in [('Amount',amt),('Reference',ref),('Witness / manager',witness),('Notes',notes)]:f.addRow(a,b)
    v.addLayout(f);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    scroll_layout_above_footer(v, bb)
    if d.exec()!=QDialog.Accepted:return None
    return amt.value(),ref.text(),witness.text(),notes.toPlainText()


def v2160_safe_to_drawer(self):
    if not _cash_manager_access(self):QMessageBox.warning(self,'Safe Cash','Sales Lead or higher is required to issue drawer change from Safe Cash.');return
    csid=_open_drawer_id(self)
    if not csid:QMessageBox.warning(self,'Safe Cash','Open a drawer first.');return
    with Session() as s:
        bal=safe_cash_balance(s);cs=s.get(CashSession,csid);expected=drawer_metrics(s,cs)['expected'] if cs else 0
    if bal<=.009:QMessageBox.information(self,'Safe Cash','Safe Cash has no available operating funds. Add a bank change order / initial fund first.');return
    minimum=float(self.config.get('retail_hardware',{}).get('cash_management',{}).get('minimum_float') or 100)
    suggested=min(bal,max(0.0,minimum-expected))
    x=_cash_transfer_dialog(self,'Safe Cash → Drawer',f"Available Safe Cash: {_money(bal)}\nDrawer expected cash: {_money(expected)}\nConfigured minimum drawer float: {_money(minimum)}\nSuggested change-fund loan: {_money(suggested)}\n\nThis is an operating change-fund loan. It increases the selected drawer's expected physical cash and decreases Safe Cash by the same amount. It is NOT a sale and NOT a deposit drop.",bal,suggested if suggested>.009 else min(bal,minimum))
    if not x:return
    try:tid=transfer_safe_to_drawer(self.e.id,csid,*x)
    except Exception as ex:QMessageBox.critical(self,'Safe Cash Transfer Failed',str(ex));return
    try:kick_cash_drawer(self.config)
    except Exception as exc:_LOG.debug('Drawer kick after safe cash loan failed',exc_info=exc)
    _refresh_cash_office_safely(self);QMessageBox.information(self,'Safe Cash',f'Safe Cash drawer loan #{tid} posted.')


def v2160_drawer_to_safe(self):
    if not _cash_manager_access(self):QMessageBox.warning(self,'Safe Cash','Sales Lead or higher is required to return drawer change to Safe Cash.');return
    csid=_open_drawer_id(self)
    if not csid:QMessageBox.warning(self,'Safe Cash','Open a drawer first.');return
    with Session() as s:cs=s.get(CashSession,csid);mx=drawer_metrics(s,cs)['expected']
    x=_cash_transfer_dialog(self,'Drawer → Safe Cash',f"Drawer expected cash: {_money(mx)}\n\nThis removes operating change from the drawer and returns it to Safe Cash. It does not create a bank deposit and does not change sales.",max(0.01,mx))
    if not x:return
    try:tid=return_drawer_to_safe(self.e.id,csid,*x)
    except Exception as ex:QMessageBox.critical(self,'Safe Cash Return Failed',str(ex));return
    try:kick_cash_drawer(self.config)
    except Exception as exc:_LOG.debug('Drawer kick after safe cash return failed',exc_info=exc)
    _refresh_cash_office_safely(self);QMessageBox.information(self,'Safe Cash',f'Drawer-to-Safe-Cash transaction #{tid} posted.')


def _v2160_safe_cash_adjustment(self, add: bool):
    if not _cash_manager_access(self):
        QMessageBox.warning(self,'Safe Cash','Manager-level Cash Office access is required to change the Safe Cash fund.')
        return
    with Session() as s: bal=safe_cash_balance(s)
    title='Add Safe Cash' if add else 'Remove Safe Cash'
    d=QDialog(self);d.setWindowTitle(title);d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,560,420)
    v=QVBoxLayout(d);lab=QLabel(f"Current Safe Cash balance: {_money(bal)}\n\n" + ('Record bank change orders, initial safe funding, or other audited money entering the operating safe.' if add else 'Record audited money leaving the operating safe. This cannot reduce Safe Cash below $0.00.'))
    lab.setWordWrap(True);lab.setObjectName('subtitle');v.addWidget(lab)
    f=QFormLayout();amt=QDoubleSpinBox();amt.setRange(.01,999999 if add else max(.01,bal));amt.setDecimals(2);amt.setPrefix('$');amt.setValue(min(100.0, max(.01, bal if not add else 100.0)))
    ref=QLineEdit();ref.setPlaceholderText('Required reference / source / destination');wit=QLineEdit();notes=QTextEdit();notes.setMaximumHeight(80)
    for a,b in [('Amount',amt),('Reference',ref),('Witness',wit),('Notes',notes)]:f.addRow(a,b)
    v.addLayout(f);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb);scroll_layout_above_footer(v,bb)
    if d.exec()!=QDialog.Accepted:return
    reference=ref.text().strip() or (f'Manual Safe Cash funding by {getattr(self.e,"name","operator")}' if add else f'Manual Safe Cash removal by {getattr(self.e,"name","operator")}')
    signed=amt.value() if add else -amt.value()
    try: tid=post_safe_cash_adjustment(self.e.id,signed,reference,notes.toPlainText(),wit.text())
    except Exception as ex:QMessageBox.critical(self,'Safe Cash Failed',str(ex));return
    _refresh_cash_office_safely(self)
    QMessageBox.information(self,'Safe Cash',f'{title} completed. Transaction #{tid} posted for {_money(amt.value())}.')


def v2160_add_safe_cash(self):
    return _v2160_safe_cash_adjustment(self,True)


def v2160_remove_safe_cash(self):
    return _v2160_safe_cash_adjustment(self,False)


def v2160_adjust_safe_cash(self):
    # Compatibility entry point for older shortcuts/plugins.
    box=QMessageBox(self);box.setWindowTitle('Safe Cash');box.setText('Choose the Safe Cash action to perform.');add=box.addButton('Add Safe Cash',QMessageBox.AcceptRole);remove=box.addButton('Remove Safe Cash',QMessageBox.DestructiveRole);box.addButton(QMessageBox.Cancel);box.exec()
    if box.clickedButton() is add:return v2160_add_safe_cash(self)
    if box.clickedButton() is remove:return v2160_remove_safe_cash(self)



def v2160_count_safe_cash(self):
    if not _cash_manager_access(self):QMessageBox.warning(self,'Safe Cash Count','Sales Lead or higher is required to reconcile Safe Cash.');return
    with Session() as s:expected=safe_cash_balance(s)
    d=QDialog(self);d.setWindowTitle('Count Operating Safe Cash');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,520,360);v=QVBoxLayout(d);hero=QLabel(f'Expected Safe Cash: {_money(expected)}');hero.setObjectName('v24Big');v.addWidget(hero);f=QFormLayout();count=QDoubleSpinBox();count.setRange(0,999999);count.setDecimals(2);count.setPrefix('$');count.setValue(expected);var=QLabel('$0.00');notes=QLineEdit();f.addRow('Counted Safe Cash',count);f.addRow('Variance',var);f.addRow('Count notes',notes);v.addLayout(f);count.valueChanged.connect(lambda x:var.setText(_signed_money(x-expected)));bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    scroll_layout_above_footer(v, bb)
    if d.exec()!=QDialog.Accepted:return
    try:cid=record_safe_cash_count(self.e.id,count.value(),notes.text())
    except Exception as ex:QMessageBox.critical(self,'Safe Cash Count Failed',str(ex));return
    _refresh_cash_office_safely(self);QMessageBox.information(self,'Safe Cash Count',f'Safe Cash count #{cid} recorded. Variance: {_signed_money(count.value()-expected)}')


def v2160_void_safe_cash(self):
    if not _cash_manager_access(self):QMessageBox.warning(self,'Safe Cash','Manager access required.');return
    tid=_selected_id(getattr(self,'v2160_safe_ledger',None))
    if not tid:QMessageBox.information(self,'Safe Cash','Select a Safe Cash ledger transaction first.');return
    reason,ok=QInputDialog.getText(self,'Void Safe Cash Transaction','Void reason:')
    if not ok or not reason.strip():return
    try:void_safe_cash_transaction(self.e.id,tid,reason)
    except Exception as ex:QMessageBox.critical(self,'Void Failed',str(ex));return
    self.refresh()


def v2160_void_deposit_drop(self):
    if not _cash_manager_access(self):QMessageBox.warning(self,'Deposit Drop','Manager access required.');return
    did=_selected_id(getattr(self,'v2160_drops',None))
    if not did:QMessageBox.information(self,'Deposit Drop','Select a deposit drop first.');return
    reason,ok=QInputDialog.getText(self,'Void Deposit Drop','Void reason:')
    if not ok or not reason.strip():return
    try:void_deposit_drop(self.e.id,did,reason)
    except ValueError as ex:QMessageBox.warning(self,'Deposit Drop',str(ex));return
    except Exception as ex:
        _LOG.error('Deposit drop void failed (%s)',type(ex).__name__);QMessageBox.critical(self,'Deposit Drop','The void result could not be confirmed. Refresh and verify the drop before retrying.');return
    self.refresh()


def v2160_prepare_bank_deposit(self):
    if not _cash_manager_access(self):QMessageBox.warning(self,'Bank Deposit','Sales Lead or higher is required.');return
    table=getattr(self,'v2160_drops',None);ids=[]
    if table:
        for idx in table.selectionModel().selectedRows():
            it=table.item(idx.row(),0);v=it.data(Qt.UserRole) if it else None
            if v:ids.append(int(v))
    with Session() as s:
        posted=[x.id for x in s.query(CashSafeDrop).filter_by(status='POSTED').all()]
    ids=[x for x in ids if x in posted]
    if not ids:
        if not posted:QMessageBox.information(self,'Bank Deposit','There are no pending deposit drops.');return
        if QMessageBox.question(self,'Prepare Bank Deposit',f'No specific rows selected. Deposit ALL {len(posted)} pending drop(s)?')!=QMessageBox.Yes:return
        ids=posted
    d=QDialog(self);d.setWindowTitle('Prepare / Record Bank Deposit');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,520,380);v=QVBoxLayout(d);lab=QLabel(f'{len(ids)} deposit drop(s) selected. Once posted, they leave Deposit Custody and are permanently linked to this bank-deposit record.');lab.setWordWrap(True);v.addWidget(lab);f=QFormLayout();bag=QLineEdit();ref=QLineEdit();notes=QTextEdit();notes.setMaximumHeight(80);f.addRow('Bank deposit bag',bag);f.addRow('Bank / deposit reference',ref);f.addRow('Notes',notes);v.addLayout(f);bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    scroll_layout_above_footer(v, bb)
    if d.exec()!=QDialog.Accepted:return
    try:dep=prepare_bank_deposit(self.e.id,ids,bag.text(),ref.text(),notes.toPlainText())
    except Exception as ex:QMessageBox.critical(self,'Bank Deposit Failed',str(ex));return
    self.refresh();QMessageBox.information(self,'Bank Deposit',f'Bank deposit #{dep} recorded.')


def close_cash_v2160(self):
    with Session() as s:
        cs=_selected_open_drawer_for_close(self,s)
        if not cs:QMessageBox.information(self,'Cash Drawer','No open drawer could be resolved. If another terminal opened the drawer, select its OPEN row in Drawer Sessions and choose Close & Reconcile again.');return
        m=drawer_metrics(s,cs);csid=cs.id;opening=float(cs.opening or 0)
    expected=m['expected'];d=QDialog(self);d.setWindowTitle('Close & Reconcile Cash Drawer');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,620,560);v=QVBoxLayout(d);hero=QLabel(f'Expected physical cash: {_money(expected)}');hero.setObjectName('v24Big');v.addWidget(hero);summary=QLabel(f"Opening: {_money(opening)}\nNet cash sales retained: {_money(m['net_cash'])}\nSafe Cash loans IN: {_money(m['safe_cash_loan_total'])}\nDrawer returns TO Safe Cash: {_money(m['safe_cash_return_total'])}\nCash refunds paid: {_money(m['cash_refund_total']+m['legacy_cash_refunds'])}\nDeposit drops removed: {_money(m['drop_total'])}\nOther drawer movements net: {_signed_money(m['movement_total']-m['safe_cash_loan_total']+m['safe_cash_return_total']+m['cash_refund_total'])}\nTender variance: {_signed_money(m['tender_variance'])}");summary.setWordWrap(True);summary.setObjectName('subtitle');v.addWidget(summary);f=QFormLayout();actual=QDoubleSpinBox();actual.setRange(0,9999999);actual.setDecimals(2);actual.setPrefix('$');actual.setValue(max(0,expected));var=QLabel('$0.00');f.addRow('Counted physical cash',actual);f.addRow('Drawer over / short',var);v.addLayout(f);actual.valueChanged.connect(lambda x:var.setText(_signed_money(x-expected)));bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);v.addWidget(bb)
    scroll_layout_above_footer(v, bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        try:cs=_lock_open_cash_session(s,csid)
        except ValueError:QMessageBox.critical(self,'Drawer Reconciliation','The drawer is no longer open. Refresh and verify its status before retrying.');return
        cur=drawer_metrics(s,cs)
        if abs(cur['expected']-expected)>.009:QMessageBox.critical(self,'Drawer Reconciliation','Drawer cash activity changed while this window was open. Reopen the close window and recount.');return
        cs.expected=expected;cs.closing=actual.value();cs.variance=cs.closing-cs.expected;cs.status='CLOSED';cs.closed_at=datetime.now();s.add(Audit(employee_id=self.e.id,action='CASH_DRAWER_CLOSE',details=f"Drawer #{cs.id} expected {_money(expected)} counted {_money(cs.closing)} deposit drops {_money(cur['drop_total'])} safe loans {_money(cur['safe_cash_loan_total'])} safe returns {_money(cur['safe_cash_return_total'])} cash refunds {_money(cur['cash_refund_total']+cur['legacy_cash_refunds'])} variance {_signed_money(cs.variance)}"));s.commit();variance=cs.variance
    _refresh_cash_office_safely(self);QMessageBox.information(self,'Drawer Reconciled',f'Expected: {_money(expected)}\nCounted: {_money(actual.value())}\nOver / short: {_signed_money(variance)}')


def _upgrade_eod_v2160(self,w):
    tabs=w.findChild(QTabWidget)
    if tabs and not hasattr(self,'v2160_eod_cashoffice'):
        tab=QWidget();v=QVBoxLayout(tab);self.v2160_eod_cash_summary=QLabel();self.v2160_eod_cash_summary.setObjectName('v24Big');self.v2160_eod_cash_summary.setWordWrap(True);v.addWidget(self.v2160_eod_cash_summary);self.v2160_eod_safe_counts=self.modern_table(['Safe Count','Date','Expected','Counted','Variance','Employee']);v.addWidget(self.v2160_eod_safe_counts);self.v2160_eod_cashoffice=tab;tabs.addTab(tab,'Cash Office')
    return w


def _upgrade_reports_v2160(self,w):
    tabs=w.findChild(QTabWidget)
    if tabs and not hasattr(self,'v2160_report_cashoffice'):
        tab=QWidget();v=QVBoxLayout(tab);self.v2160_report_cashoffice_table=self.modern_table(['Type','Date','Reference','Amount','Drawer','Employee','Status','Notes']);v.addWidget(self.v2160_report_cashoffice_table);self.v2160_report_cashoffice=tab;tabs.addTab(tab,'Cash Office Ledger')
    return w


def page_v2160(self,n):
    if n=='Returns':return returns_page_v2160(self)
    if n=='Cash Drawer':return cash_office_page_v2160(self)
    w=self._v2160_old_page(n)
    if n=='End of Day':return _upgrade_eod_v2160(self,w)
    if n=='Reports':return _upgrade_reports_v2160(self,w)
    return w


def refresh_v2160(self,*args,**kwargs):
    result=self._v2160_old_refresh(*args,**kwargs)
    try:
        with Session() as s:
            # Returns center
            if hasattr(self,'v2160_sales'):
                start=datetime.combine(date.today(),datetime.min.time());today_rets=s.query(Return).filter(Return.created_at>=start,Return.status=='COMPLETED').all();self.v2160_ret_today.setText(_money(sum(float(x.amount or 0) for x in today_rets)));self.v2160_exchange_today.setText(str(sum(1 for x in today_rets if x.return_type=='EXCHANGE')));self.v2160_claim_today.setText(str(s.query(LivestockGuaranteeClaim).filter(LivestockGuaranteeClaim.created_at>=start).count()));self.v2160_return_threshold.setText(_money(_manager_threshold(self)))
                q=self.v2160_return_search.text().strip().lower();sales=s.query(Sale).filter(Sale.status.in_(['COMPLETED','REFUNDED'])).order_by(Sale.id.desc()).limit(1000).all();customers={c.id:c for c in s.query(Customer).all()};emps={e.id:e for e in s.query(Employee).all()};show=[]
                for x in sales:
                    c=customers.get(x.customer_id);e=emps.get(x.employee_id);text=' '.join([str(x.id),c.name if c else 'Walk-In',x.payment_method,x.status,getattr(x,'return_status','NONE') or 'NONE',e.name if e else 'System']).lower()
                    if not q or q in text:show.append(x)
                self.v2160_sales.setRowCount(len(show))
                for r,x in enumerate(show):
                    c=customers.get(x.customer_id);e=emps.get(x.employee_id);vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),c.name if c else 'Walk-In Customer',_money(x.total),x.payment_method,getattr(x,'return_status','NONE') or 'NONE',e.name if e else 'System']
                    for cc,z in enumerate(vals):_set_item(self.v2160_sales,r,cc,z,x.id if cc==0 else None)
                rets=s.query(Return).order_by(Return.id.desc()).limit(1000).all();self.v2160_returns.setRowCount(len(rets))
                for r,x in enumerate(rets):
                    e=emps.get(x.employee_id);vals=[x.return_number or f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),f'#{x.sale_id}',x.return_type,_money(x.amount),x.refund_method,x.reason,e.name if e else 'System',f'#{x.exchange_sale_id}' if x.exchange_sale_id else '']
                    for cc,z in enumerate(vals):_set_item(self.v2160_returns,r,cc,z,x.id if cc==0 else None)
                claims=s.query(LivestockGuaranteeClaim).order_by(LivestockGuaranteeClaim.id.desc()).limit(1000).all();live={x.id:x for x in s.query(Livestock).all()};self.v2160_claims.setRowCount(len(claims))
                for r,x in enumerate(claims):
                    e=emps.get(x.employee_id);c=customers.get(x.customer_id);lv=live.get(x.livestock_id);vals=[x.claim_number,x.created_at.strftime('%Y-%m-%d %H:%M'),f'#{x.sale_id}',f'{lv.tag} {lv.name}' if lv else '-',c.name if c else 'Walk-In',_money(x.amount),x.resolution,x.reason,e.name if e else 'System']
                    for cc,z in enumerate(vals):_set_item(self.v2160_claims,r,cc,z,x.id if cc==0 else None)
            # Cash office
            safe=safe_cash_balance(s);custody=deposit_custody_balance(s);latest=s.query(SafeCashCount).order_by(SafeCashCount.id.desc()).first();cs=_open_cash_session_for_terminal(s,self);dm=drawer_metrics(s,cs) if cs else None
            if cs and dm:
                cashmgmt=self.config.get('retail_hardware',{}).get('cash_management',{});minimum=float(cashmgmt.get('minimum_float') or 100);threshold=float(cashmgmt.get('safe_drop_threshold') or 500)
                status='DRAWER OPEN'
                if threshold and dm['expected']>threshold:status='DRAWER OPEN • DEPOSIT DROP DUE'
                elif dm['expected']<minimum and safe>.009:status='DRAWER OPEN • SAFE CASH NEEDED'
                if hasattr(self,'v25_pos_drawer'):self.v25_pos_drawer.setText(status)
                if hasattr(self,'v2150_drawer_cash_live'):
                    suffix='  •  DEPOSIT DROP DUE' if threshold and dm['expected']>threshold else ('  •  SAFE CASH NEEDED' if dm['expected']<minimum and safe>.009 else '')
                    self.v2150_drawer_cash_live.setText(f"PHYSICAL IN DRAWER: {_money(dm['expected'])}"+suffix)
            if hasattr(self,'v2160_drawer_expected'):self.v2160_drawer_expected.setText(_money(dm['expected'] if dm else 0));self.v2160_safe_balance.setText(_money(safe));self.v2160_deposit_custody.setText(_money(custody));self.v2160_safe_variance.setText(_signed_money(latest.variance if latest else 0))
            if hasattr(self,'v2160_drawer_sessions'):
                rows=s.query(CashSession).order_by(CashSession.id.desc()).limit(500).all();links={x.cash_session_id:x for x in s.query(CashSessionTerminal).all()};self.v2160_drawer_sessions.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    link=links.get(x.id);m=drawer_metrics(s,x);vals=[f'#{x.id}',getattr(link,'node_name','') or 'Legacy / Local',x.opened_at.strftime('%Y-%m-%d %H:%M'),x.closed_at.strftime('%Y-%m-%d %H:%M') if x.closed_at else 'OPEN',_money(x.opening),_money(x.expected if x.expected is not None else m['expected']),_money(x.closing or 0),_signed_money(x.variance or 0),x.status]
                    for cc,z in enumerate(vals):_set_item(self.v2160_drawer_sessions,r,cc,z,x.id if cc==0 else None)
                drops=s.query(CashSafeDrop).order_by(CashSafeDrop.id.desc()).limit(1000).all();deps={x.id:x for x in s.query(BankDeposit).all()};self.v2160_drops.setRowCount(len(drops))
                for r,x in enumerate(drops):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;dep=deps.get(x.bank_deposit_id);vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),f'#{x.cash_session_id}',e.name if e else 'System',_money(x.amount),x.bag_id,x.reason,x.status,dep.deposit_number if dep else '']
                    for cc,z in enumerate(vals):_set_item(self.v2160_drops,r,cc,z,x.id if cc==0 else None)
                txs=s.query(SafeCashTransaction).order_by(SafeCashTransaction.id.desc()).limit(1000).all();self.v2160_safe_ledger.setRowCount(len(txs))
                for r,x in enumerate(txs):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),x.transaction_type,_signed_money(x.amount),f'#{x.cash_session_id}' if x.cash_session_id else '-',e.name if e else 'System',x.reference,x.witness,x.status,x.notes if x.status=='POSTED' else f'VOID: {x.void_reason}']
                    for cc,z in enumerate(vals):_set_item(self.v2160_safe_ledger,r,cc,z,x.id if cc==0 else None)
                moves=s.query(CashDrawerMovement).order_by(CashDrawerMovement.id.desc()).limit(1000).all();self.v2160_drawer_moves.setRowCount(len(moves))
                for r,x in enumerate(moves):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),f'#{x.cash_session_id}',x.movement_type,_signed_money(x.amount),e.name if e else 'System',f'{x.reference_type} #{x.reference_id}' if x.reference_id else x.reference_type,x.reason,x.status]
                    for cc,z in enumerate(vals):_set_item(self.v2160_drawer_moves,r,cc,z,x.id if cc==0 else None)
                deps=s.query(BankDeposit).order_by(BankDeposit.id.desc()).limit(500).all();self.v2160_deposits.setRowCount(len(deps))
                for r,x in enumerate(deps):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[x.deposit_number,x.created_at.strftime('%Y-%m-%d %H:%M'),_money(x.amount),x.bag_id,x.bank_reference,x.status,e.name if e else 'System']
                    for cc,z in enumerate(vals):_set_item(self.v2160_deposits,r,cc,z,x.id if cc==0 else None)
                counts=s.query(SafeCashCount).order_by(SafeCashCount.id.desc()).limit(500).all();self.v2160_safe_counts.setRowCount(len(counts))
                for r,x in enumerate(counts):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[f'#{x.id}',x.business_date,x.created_at.strftime('%Y-%m-%d %H:%M'),_money(x.expected),_money(x.counted),_signed_money(x.variance),e.name if e else 'System',x.notes]
                    for cc,z in enumerate(vals):_set_item(self.v2160_safe_counts,r,cc,z,x.id if cc==0 else None)
            if hasattr(self,'v2160_eod_cash_summary'):
                from .end_of_day import build_readiness
                rd=build_readiness(date.today());self.v2160_eod_cash_summary.setText(f"Operating Safe Cash: {_money(rd.get('safe_cash_expected',0))} • Counted: {_money(rd.get('safe_cash_counted',0))} • Variance: {_signed_money(rd.get('safe_cash_variance',0))} • Deposit Custody awaiting bank: {_money(rd.get('deposit_custody_total',0))} • Deposit drops from drawers: {_money(rd.get('safe_drop_total',0))}")
                counts=s.query(SafeCashCount).filter_by(business_date=date.today().isoformat()).order_by(SafeCashCount.id.desc()).all();self.v2160_eod_safe_counts.setRowCount(len(counts))
                for r,x in enumerate(counts):
                    e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[f'#{x.id}',x.business_date,_money(x.expected),_money(x.counted),_signed_money(x.variance),e.name if e else 'System']
                    for cc,z in enumerate(vals):_set_item(self.v2160_eod_safe_counts,r,cc,z,x.id if cc==0 else None)
            if hasattr(self,'v2160_report_cashoffice_table'):
                rows=[]
                for x in s.query(SafeCashTransaction).order_by(SafeCashTransaction.created_at.desc()).limit(500).all():rows.append(('SAFE CASH',x.created_at,f'#{x.id}',x.amount,x.cash_session_id,x.employee_id,x.status,x.notes or x.reference))
                for x in s.query(CashSafeDrop).order_by(CashSafeDrop.created_at.desc()).limit(500).all():rows.append(('DEPOSIT DROP',x.created_at,f'#{x.id}',-float(x.amount or 0),x.cash_session_id,x.employee_id,x.status,x.reason))
                for x in s.query(BankDeposit).order_by(BankDeposit.created_at.desc()).limit(500).all():rows.append(('BANK DEPOSIT',x.created_at,x.deposit_number,-float(x.amount or 0),None,x.employee_id,x.status,x.bank_reference))
                rows.sort(key=lambda x:x[1],reverse=True);rows=rows[:1000];self.v2160_report_cashoffice_table.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    e=s.get(Employee,x[5]) if x[5] else None;vals=[x[0],x[1].strftime('%Y-%m-%d %H:%M'),x[2],_signed_money(x[3]),f'#{x[4]}' if x[4] else '-',e.name if e else 'System',x[6],x[7]]
                    for cc,z in enumerate(vals):_set_item(self.v2160_report_cashoffice_table,r,cc,z)
    except Exception as exc:_LOG.exception('v2.16 refresh failed')
    return result


def apply_modern_ui_v2160(Main):
    Main._v2160_old_page=Main.page;Main._v2160_old_refresh=Main.refresh
    Main.page=page_v2160;Main.refresh=refresh_v2160;Main.close_cash=close_cash_v2160
    # Existing POS SAFE DROP button resolves this class method at construction;
    # keep the old method name as a compatibility alias but change the semantics
    # and visible dialog to Deposit Drop.
    Main.v2150_safe_drop=v2160_deposit_drop
    Main.v2160_deposit_drop=v2160_deposit_drop;Main.v2160_safe_to_drawer=v2160_safe_to_drawer;Main.v2160_drawer_to_safe=v2160_drawer_to_safe;Main.v2160_add_safe_cash=v2160_add_safe_cash;Main.v2160_remove_safe_cash=v2160_remove_safe_cash;Main.v2160_adjust_safe_cash=v2160_adjust_safe_cash;Main.v2160_count_safe_cash=v2160_count_safe_cash;Main.v2160_void_safe_cash=v2160_void_safe_cash;Main.v2160_void_deposit_drop=v2160_void_deposit_drop;Main.v2160_prepare_bank_deposit=v2160_prepare_bank_deposit
    Main.v2160_view_sale=v2160_view_sale;Main.v2160_return_items=v2160_return_items;Main.v2160_exchange_items=v2160_exchange_items;Main.v2160_livestock_claim=v2160_livestock_claim
    # Legacy top-level refund entry points now route into the controlled partial-return workflow.
    Main.refund_v18=v2160_return_items;Main.refund=v2160_return_items
