"""DPN Aqua Labs v2.17.1 — register/loyalty integrity audit.

Makes Walk-In a real default state, replaces the legacy customer drop-down with
explicit search/attach controls, adds auditable loyalty redemption, and exposes
loyalty activity in the management UI.
"""
from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import *

from .db import *
from .modern_ui import _money, _set_item, _fit_dialog_to_screen, _dialog_shell
from .modern_ui_v19 import _ensure_account
from .modern_ui_v24 import _button
from .retail import calculate_sale_totals, normalize_redemption, redemption_value, retail_settings
from .register_customer_state import normalize_customer_id, walk_in_database_id

_LOG=logging.getLogger(__name__)


def _system_walk_in_id():
    try:return walk_in_database_id()
    except Exception:return None


def _normalize_customer_id(cid):
    try:return normalize_customer_id(cid)
    except Exception:return None


def _combo_index_for_data(combo, wanted):
    """Qt's findData(None) is not reliable across QVariant/PySide versions."""
    for i in range(combo.count()):
        try:
            if combo.itemData(i)==wanted:return i
        except Exception:
            pass
    return -1


def _current_customer_id(self):
    # v2.17.1: transaction state is authoritative. The hidden legacy combo is
    # only a compatibility mirror for older checkout/receipt layers.
    if getattr(self,'_v2170_customer_state_initialized',False):
        return _normalize_customer_id(getattr(self,'_v2170_customer_id',None))
    cid=None
    try:cid=self.customer.currentData() if hasattr(self,'customer') else None
    except Exception as exc:_LOG.debug('Unable to read compatibility customer combo',exc_info=exc)
    cid=_normalize_customer_id(cid)
    self._v2170_customer_id=cid;self._v2170_customer_state_initialized=True
    return cid


def _mirror_hidden_customer(self,cid):
    if not hasattr(self,'customer'):return
    combo=self.customer;cid=_normalize_customer_id(cid)
    # Always keep a real None sentinel at index 0. Never use the seeded DB
    # Walk-In row as a transaction customer.
    combo.blockSignals(True)
    try:
        sentinel=_combo_index_for_data(combo,None)
        if sentinel<0:
            combo.insertItem(0,'Walk-In Customer',None);sentinel=0
        elif sentinel!=0:
            text=combo.itemText(sentinel);combo.removeItem(sentinel);combo.insertItem(0,text or 'Walk-In Customer',None);sentinel=0
        wid=_system_walk_in_id()
        if wid:
            for i in range(combo.count()-1,-1,-1):
                if combo.itemData(i)==wid:combo.removeItem(i)
        if cid is not None:
            idx=_combo_index_for_data(combo,cid)
            if idx<0:
                with Session() as s:c=s.get(Customer,cid)
                if c and c.name!='Walk-In Customer':combo.addItem(c.name,c.id);idx=_combo_index_for_data(combo,cid)
            combo.setCurrentIndex(idx if idx>=0 else 0)
        else:
            combo.setCurrentIndex(0)
        if combo.isEditable():combo.setEditText(combo.currentText() or 'Walk-In Customer')
    finally:
        combo.blockSignals(False)


def _set_hidden_customer(self,cid):
    cid=_normalize_customer_id(cid)
    self._v2170_customer_id=cid;self._v2170_customer_state_initialized=True
    _mirror_hidden_customer(self,cid)
    try:self.update_customer_account_card()
    except Exception as exc:_LOG.debug('Customer summary refresh failed',exc_info=exc)


def load_pos_customers_v2171(self):
    """Compatibility loader that can never auto-select a real customer."""
    if not hasattr(self,'customer'):return
    cid=_current_customer_id(self);combo=self.customer
    combo.blockSignals(True)
    try:
        combo.clear();combo.addItem('Walk-In Customer',None)
        with Session() as s:
            for c in s.query(Customer).order_by(Customer.name).all():
                if c.name!='Walk-In Customer':combo.addItem(c.name,c.id)
    finally:
        combo.blockSignals(False)
    _mirror_hidden_customer(self,cid)


def _sync_customer_panel(self):
    cid=_current_customer_id(self)
    if not hasattr(self,'v2170_customer_name'):return
    if not cid:
        self._v2170_redeem_points=0
        self.v2170_customer_name.setText('WALK-IN CUSTOMER')
        self.v2170_customer_detail.setText('No customer account attached • no loyalty earning or redemption')
        self.v2170_customer_badge.setText('WALK-IN')
        self.v2170_redeem_btn.setEnabled(False)
        if hasattr(self,'v2170_reward_label'):self.v2170_reward_label.setText('No loyalty reward applied')
        return
    with Session() as s:
        c=s.get(Customer,cid);a=_ensure_account(s,cid);settings=retail_settings(s);s.commit()
    if not c:
        _set_hidden_customer(self,None);return _sync_customer_panel(self)
    self.v2170_customer_name.setText(c.name.upper())
    contact=' • '.join(x for x in [c.phone,c.email] if x) or 'No phone/email on file'
    value=redemption_value(int(a.loyalty_points or 0),settings)
    self.v2170_customer_detail.setText(f'{contact}\n{a.tier} • {int(a.loyalty_points or 0):,} points • up to {_money(value)} point value • {_money(a.store_credit)} store credit')
    self.v2170_customer_badge.setText(a.tier.upper())
    self.v2170_redeem_btn.setEnabled(bool(getattr(settings,'loyalty_enabled',True) and getattr(settings,'redemption_enabled',True) and int(a.loyalty_points or 0)>=int(getattr(settings,'minimum_redemption_points',100) or 0)))


def v2170_walk_in(self):
    self._v2170_redeem_points=0;_set_hidden_customer(self,None);_sync_customer_panel(self)
    try:self.render_v19()
    except Exception as exc:_LOG.debug('Walk-In render refresh failed',exc_info=exc)


def _customer_rows(query=''):
    q=(query or '').strip().lower()
    if not q:return []
    with Session() as s:
        customers=s.query(Customer).order_by(Customer.name).all();accounts={a.customer_id:a for a in s.query(CustomerAccount).all()}
    out=[]
    for c in customers:
        if c.name=='Walk-In Customer':continue
        if q and q not in f'{c.name} {c.phone} {c.email}'.lower():continue
        a=accounts.get(c.id);out.append((c,a))
    return out


def v2170_search_customer(self):
    d=QDialog(self);d.setWindowTitle('Search Customer for This Transaction');d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,820,590);root=QVBoxLayout(d)
    hero=QLabel('WALK-IN remains selected until you choose a customer below. Search by name, phone number, or email.');hero.setWordWrap(True);hero.setObjectName('subtitle');root.addWidget(hero)
    q=QLineEdit();q.setPlaceholderText('Start typing customer name, phone, or email…');q.setClearButtonEnabled(True);root.addWidget(q)
    table=self.modern_table(['Customer','Phone','Email','Tier','Points','Store Credit']);table.setSelectionBehavior(QAbstractItemView.SelectRows);table.setSelectionMode(QAbstractItemView.SingleSelection);root.addWidget(table,1)
    state={'id':None}
    def fill(*_):
        rows=_customer_rows(q.text());table.setRowCount(len(rows))
        for r,(c,a) in enumerate(rows):
            vals=[c.name,c.phone,c.email,a.tier if a else 'Member',f'{int(a.loyalty_points if a else 0):,}',_money(a.store_credit if a else 0)]
            for col,val in enumerate(vals):_set_item(table,r,col,val,c.id if col==0 else None)
    def choose():
        r=table.currentRow()
        if r<0:return
        item=table.item(r,0);state['id']=item.data(Qt.UserRole) if item else None
        if state['id']:d.accept()
    q.textChanged.connect(fill);table.doubleClicked.connect(lambda *_:choose());fill();q.setFocus()
    def keep_walk_in():
        self.v2170_walk_in();d.reject()
    buttons=QHBoxLayout();buttons.addWidget(_button('+ New Customer',lambda:(d.reject(),self.add_customer())));buttons.addStretch();buttons.addWidget(_button('USE WALK-IN',keep_walk_in));buttons.addWidget(_button('ATTACH SELECTED CUSTOMER',choose,'v24Primary'));root.addLayout(buttons)
    if d.exec()!=QDialog.Accepted or not state['id']:_sync_customer_panel(self);return
    self._v2170_redeem_points=0;_set_hidden_customer(self,int(state['id']));_sync_customer_panel(self);self.render_v19()


def v2170_redeem_points(self):
    cid=_current_customer_id(self)
    if not cid:QMessageBox.information(self,'Loyalty','Search and attach a customer before redeeming points.');return
    if not self.cart:QMessageBox.information(self,'Loyalty','Add an item to the sale before applying a loyalty reward.');return
    with Session() as s:
        a=_ensure_account(s,cid);settings=retail_settings(s);available=int(a.loyalty_points or 0);s.commit()
    if not bool(getattr(settings,'loyalty_enabled',True)) or not bool(getattr(settings,'redemption_enabled',True)):
        QMessageBox.information(self,'Loyalty','Loyalty redemption is disabled in Program Settings.');return
    raw=sum(float(x['p'].price or 0)*int(x['qty']) for x in self.cart.values());pct=max(0.0,min(100.0,float(self.disc.value() if hasattr(self,'disc') else 0)));eligible=max(0.0,raw*(1-pct/100))
    max_points,max_value=normalize_redemption(available,available,eligible,settings);minimum=int(getattr(settings,'minimum_redemption_points',100) or 0)
    if max_points<minimum or max_value<=0:
        QMessageBox.information(self,'Loyalty',f'This customer has {available:,} points, but no reward is currently available for this sale.');return
    d,outer,f=_dialog_shell(self,'Redeem Loyalty Points',540)
    balance=QLabel(f'{available:,} points');value=QLabel(_money(redemption_value(available,settings)));pts=QSpinBox();pts.setRange(minimum,max_points);pts.setSingleStep(max(1,min(100,minimum or 1)));current=int(getattr(self,'_v2170_redeem_points',0) or 0);pts.setValue(current if minimum<=current<=max_points else max_points);disc=QLabel();remaining=QLabel()
    def recalc(v):
        used,val=normalize_redemption(v,available,eligible,settings);disc.setText(_money(val));remaining.setText(f'{available-used:,} points')
    pts.valueChanged.connect(recalc);recalc(pts.value())
    f.addRow('Available balance',balance);f.addRow('Maximum point value',value);f.addRow('Points to redeem',pts);f.addRow('Discount this sale',disc);f.addRow('Points after redemption',remaining)
    note=QLabel(f'Program rule: {int(getattr(settings,"redemption_points_per_dollar",100) or 100):,} points = $1.00 • minimum {minimum:,} points • maximum {float(getattr(settings,"max_redemption_percent",100) or 0):g}% of eligible merchandise.');note.setWordWrap(True);note.setObjectName('subtitle');f.addRow(note)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.button(QDialogButtonBox.Save).setText('Apply Reward');bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    if d.exec()!=QDialog.Accepted:return
    used,val=normalize_redemption(pts.value(),available,eligible,settings);self._v2170_redeem_points=used
    if hasattr(self,'v2170_reward_label'):self.v2170_reward_label.setText(f'LOYALTY REWARD: -{_money(val)} • {used:,} points')
    self.render_v19()


def v2170_clear_reward(self):
    self._v2170_redeem_points=0
    if hasattr(self,'v2170_reward_label'):self.v2170_reward_label.setText('No loyalty reward applied')
    self.render_v19()


def _upgrade_pos(self,w):
    if getattr(self,'_v2170_pos_upgraded',False):return w
    self._v2170_pos_upgraded=True;self._v2170_redeem_points=0;self._v2170_customer_id=None;self._v2170_customer_state_initialized=True
    if hasattr(self,'customer'):
        combo=self.customer;parent=combo.parentWidget();combo.setVisible(False)
        if hasattr(self,'v19_customer_summary'):self.v19_customer_summary.setVisible(False)
        # Hide the old +Customer button in the legacy selector row; the new panel owns it.
        for b in parent.findChildren(QPushButton) if parent else []:
            if b.text().strip() in {'+ Customer','＋ Customer'}:b.setVisible(False)
        panel=QFrame();panel.setObjectName('accountCard');pv=QVBoxLayout(panel);top=QHBoxLayout();self.v2170_customer_badge=QLabel('WALK-IN');self.v2170_customer_badge.setObjectName('v23Badge');top.addWidget(self.v2170_customer_badge);copy=QVBoxLayout();self.v2170_customer_name=QLabel('WALK-IN CUSTOMER');self.v2170_customer_name.setStyleSheet('font-size:18px;font-weight:900');copy.addWidget(self.v2170_customer_name);self.v2170_customer_detail=QLabel('No customer account attached • no loyalty earning or redemption');self.v2170_customer_detail.setWordWrap(True);self.v2170_customer_detail.setObjectName('subtitle');copy.addWidget(self.v2170_customer_detail);top.addLayout(copy,1);pv.addLayout(top)
        actions=QHBoxLayout();actions.addWidget(_button('SEARCH CUSTOMER',self.v2170_search_customer,'v24Primary'));actions.addWidget(_button('+ New Customer',self.add_customer));actions.addWidget(_button('WALK-IN',self.v2170_walk_in));self.v2170_redeem_btn=_button('Redeem Points',self.v2170_redeem_points);actions.addWidget(self.v2170_redeem_btn);actions.addWidget(_button('Clear Reward',self.v2170_clear_reward));pv.addLayout(actions);self.v2170_reward_label=QLabel('No loyalty reward applied');self.v2170_reward_label.setObjectName('subtitle');pv.addWidget(self.v2170_reward_label)
        if parent and parent.layout():parent.layout().insertWidget(0,panel)
    # The first register transaction is always Walk-In, regardless of the legacy combo's prior/default index.
    _set_hidden_customer(self,None);_sync_customer_panel(self);return w


def _upgrade_loyalty(self,w):
    if getattr(self,'_v2170_loyalty_upgraded',False):return w
    self._v2170_loyalty_upgraded=True;tabs=w.findChild(QTabWidget)
    if tabs:
        tab=QWidget();v=QVBoxLayout(tab);info=QLabel('Every earn, redemption, return reversal, exchange earn and manager adjustment is recorded here.');info.setWordWrap(True);info.setObjectName('subtitle');v.addWidget(info);self.v2170_loyalty_search=QLineEdit();self.v2170_loyalty_search.setPlaceholderText('Filter customer, type, sale/return or reference…');self.v2170_loyalty_search.setClearButtonEnabled(True);self.v2170_loyalty_search.textChanged.connect(lambda *_:self.refresh());v.addWidget(self.v2170_loyalty_search);self.v2170_loyalty_ledger=self.modern_table(['Time','Customer','Type','Points +/-','Balance','Dollar Value','Sale','Return','Employee','Reference']);v.addWidget(self.v2170_loyalty_ledger);tabs.addTab(tab,'Loyalty Activity')
    return w


def page_v2170(self,n):
    w=self._v2170_old_page(n)
    if n=='POS':return _upgrade_pos(self,w)
    if n=='Loyalty':return _upgrade_loyalty(self,w)
    return w


def render_v2170(self,*args,**kwargs):
    _mirror_hidden_customer(self,_current_customer_id(self))
    result=self._v2170_old_render(*args,**kwargs)
    try:
        cid=_current_customer_id(self);requested=int(getattr(self,'_v2170_redeem_points',0) or 0) if cid else 0
        with Session() as s:
            settings=retail_settings(s);a=_ensure_account(s,cid) if cid else None;raw=sum(float(x['p'].price or 0)*int(x['qty']) for x in self.cart.values());pct=max(0.0,min(100.0,float(self.disc.value() if hasattr(self,'disc') else 0)));eligible=max(0.0,raw*(1-pct/100));used,val=normalize_redemption(requested,int(a.loyalty_points or 0) if a else 0,eligible,settings);totals=calculate_sale_totals(self.cart,pct,settings,bool(a.tax_exempt) if a else False,val);s.commit()
        if used!=requested:self._v2170_redeem_points=used
        if hasattr(self,'pos_sub'):self.pos_sub.setText(_money(totals.subtotal))
        if hasattr(self,'pos_discount'):self.pos_discount.setText(_money(totals.discount))
        if hasattr(self,'pos_tax'):self.pos_tax.setText(_money(totals.tax))
        if hasattr(self,'total'):self.total.setText(_money(totals.total))
        if hasattr(self,'v2170_reward_label'):
            self.v2170_reward_label.setText(f'LOYALTY REWARD: -{_money(val)} • {used:,} points' if used else 'No loyalty reward applied')
        _sync_customer_panel(self)
        # Correct the customer display after older render layers have run.
        try:
            from .register_peripherals import ensure_customer_display
            win=ensure_customer_display(self)
            if win:
                name=self.v2170_customer_name.text().title() if cid else 'Walk-In Customer';loy=self.v2170_customer_detail.text().replace('\n',' • ') if cid else 'Walk-In transaction'
                win.update_sale(self.cart,totals.subtotal,totals.discount,totals.tax,totals.total,name,loy)
        except Exception as exc:_LOG.debug('v2.17 customer display sync failed',exc_info=exc)
    except Exception as exc:_LOG.exception('v2.17 register total/loyalty render failed')
    return result


def refresh_v2170(self,*args,**kwargs):
    cid=_current_customer_id(self)
    result=self._v2170_old_refresh(*args,**kwargs)
    # Older refresh layers rebuild the hidden combo. Re-apply the authoritative
    # transaction state after every refresh so Walk-In cannot jump to customer 1.
    _set_hidden_customer(self,cid)
    try:_sync_customer_panel(self)
    except Exception as exc:_LOG.debug('v2.17 customer panel refresh failed',exc_info=exc)
    try:
        if hasattr(self,'v2170_loyalty_ledger'):
            with Session() as s:
                rows=s.query(LoyaltyTransaction).order_by(LoyaltyTransaction.id.desc()).limit(1500).all();customers={c.id:c for c in s.query(Customer).all()};emps={e.id:e for e in s.query(Employee).all()}
                q=(self.v2170_loyalty_search.text().strip().lower() if hasattr(self,'v2170_loyalty_search') else '')
                if q:
                    rows=[x for x in rows if q in ' '.join([customers.get(x.customer_id).name if customers.get(x.customer_id) else f'Customer #{x.customer_id}',x.transaction_type or '',x.reference or '',f'Sale #{x.sale_id}' if x.sale_id else '',f'Return #{x.return_id}' if x.return_id else '']).lower()]
                self.v2170_loyalty_ledger.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    vals=[x.created_at.strftime('%Y-%m-%d %H:%M:%S'),customers.get(x.customer_id).name if customers.get(x.customer_id) else f'Customer #{x.customer_id}',x.transaction_type,f'{int(x.points_change or 0):+d}',f'{int(x.balance_after or 0):,}',_money(x.dollar_value),f'#{x.sale_id}' if x.sale_id else '-',f'#{x.return_id}' if x.return_id else '-',emps.get(x.employee_id).name if x.employee_id and emps.get(x.employee_id) else 'System',x.reference]
                    for c,val in enumerate(vals):_set_item(self.v2170_loyalty_ledger,r,c,val,x.id if c==0 else None)
    except Exception as exc:_LOG.exception('v2.17 loyalty ledger refresh failed')
    return result


def checkout_v2170(self,method):
    _mirror_hidden_customer(self,_current_customer_id(self))
    before=0
    with Session() as s:
        row=s.query(Sale.id).order_by(Sale.id.desc()).first();before=row[0] if row else 0
    result=self._v2170_old_checkout(method)
    with Session() as s:after=s.query(Sale.id).filter(Sale.id>before,Sale.employee_id==self.e.id).order_by(Sale.id.desc()).first()
    if after:
        self._v2170_redeem_points=0;_set_hidden_customer(self,None);_sync_customer_panel(self)
        try:self.render_v2170()
        except Exception as exc:_LOG.debug('Post-sale Walk-In reset render failed',exc_info=exc)
    return result


def clear_sale_v2170(self,*args,**kwargs):
    result=self._v2170_old_clear(*args,**kwargs);self._v2170_redeem_points=0;_set_hidden_customer(self,None);_sync_customer_panel(self);return result


def hold_sale_v2170(self,*args,**kwargs):
    _mirror_hidden_customer(self,_current_customer_id(self))
    had=bool(self.cart);result=self._v2170_old_hold(*args,**kwargs)
    if had and not self.cart:
        self._v2170_redeem_points=0;_set_hidden_customer(self,None);_sync_customer_panel(self);self.render_v2170()
    return result


def recall_sale_v2170(self):
    with Session() as s:holds=s.query(HeldSale).order_by(HeldSale.created_at.desc()).all()
    if not holds:QMessageBox.information(self,'Recall Sale','There are no held transactions.');return
    labels=[f"#{h.id} • {h.created_at:%m/%d %H:%M} • {h.note or 'No note'}" for h in holds];choice,ok=QInputDialog.getItem(self,'Recall Held Sale','Choose a transaction:',labels,0,False)
    if not ok:return
    hid=holds[labels.index(choice)].id
    with Session() as s:
        h=s.get(HeldSale,hid);items=s.query(HeldSaleItem).filter_by(held_sale_id=hid).all();self.cart={}
        for it in items:
            p=s.get(Product,it.product_id)
            if p:self.cart[p.id]={'p':p,'qty':min(it.quantity,p.quantity)}
        cust=h.customer_id;disc=h.discount_pct
        for it in items:s.delete(it)
        s.delete(h);s.add(Audit(employee_id=self.e.id,action='SALE_RECALL',details=f'Recalled transaction #{hid}'));s.commit()
    self._v2170_redeem_points=0;_set_hidden_customer(self,cust if cust else None);self.disc.setValue(disc);_sync_customer_panel(self);self.render_v2170();self.refresh()


def apply_modern_ui_v2170(Main):
    Main._v2170_old_page=Main.page;Main._v2170_old_refresh=Main.refresh;Main._v2170_old_render=Main.render_v19;Main._v2170_old_checkout=Main.checkout_v19;Main._v2170_old_clear=Main.clear_sale;Main._v2170_old_hold=Main.hold_sale;Main._v2170_old_load_pos_customers=Main.load_pos_customers
    Main.page=page_v2170;Main.refresh=refresh_v2170;Main.render_v19=render_v2170;Main.checkout_v19=checkout_v2170;Main.clear_sale=clear_sale_v2170;Main.hold_sale=hold_sale_v2170;Main.recall_sale=recall_sale_v2170;Main.load_pos_customers=load_pos_customers_v2171
    Main.v2170_walk_in=v2170_walk_in;Main.v2170_search_customer=v2170_search_customer;Main.v2170_redeem_points=v2170_redeem_points;Main.v2170_clear_reward=v2170_clear_reward
