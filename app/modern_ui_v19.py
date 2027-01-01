"""DPN Aqua Labs v1.9 advanced retail operations UI.

This overlay keeps the v1.8 aquarium backend and adds workflow depth expected
from a modern specialty-retail POS: customer 360, loyalty/store credit,
special orders and deposits, supplier management, staff time clock, end-of-day
closeout, richer inventory intelligence, and a more actionable dashboard.
"""
import logging
from datetime import datetime, timedelta, date
import sys, secrets
from PySide6.QtWidgets import (

    QWidget,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QLineEdit,
    QComboBox,QDoubleSpinBox,QSpinBox,QCheckBox,QDialog,QFormLayout,QMessageBox,
    QInputDialog,QSplitter,QTabWidget,
    QTextEdit,QDateEdit,QDialogButtonBox
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QShortcut, QKeySequence
from .db import *
from .modern_ui import _btn,_selected_id,_money,_set_item,_dialog_shell,_action_row
from .retail import retail_settings, calculate_sale_totals, points_earned, tier_for_points

_LOG = logging.getLogger(__name__)

V19_STYLE=r'''
QFrame#registerBar { background:#0A0A10; border:1px solid #2A2338; border-radius:14px; }
QFrame#accountCard { background:#11101A; border:1px solid #34284A; border-radius:14px; }
QFrame#attention { background:#17120A; border:1px solid #4A3615; border-radius:14px; }
QPushButton#tile { min-height:58px; text-align:left; padding:10px 13px; font-size:13px; font-weight:750; }
QPushButton#payment { min-height:62px; font-size:15px; font-weight:900; }
QPushButton#paymentPrimary { min-height:62px; font-size:15px; font-weight:900; background:#8B5CF6; border:none; }
QLabel#heroMetric { font-size:32px; font-weight:900; color:#F5F3FF; }
QLabel#tinyBadge { background:#251B3C; border:1px solid #4C3674; border-radius:10px; padding:3px 8px; font-weight:800; color:#DDD6FE; }
QLabel#goodBadge { background:#10291C; border:1px solid #1F5A39; border-radius:10px; padding:3px 8px; font-weight:800; color:#86EFAC; }
QLabel#warnBadge { background:#2B210B; border:1px solid #5A4315; border-radius:10px; padding:3px 8px; font-weight:800; color:#FCD34D; }
'''

def _ensure_account(s,cid):
    if not cid:return None
    a=s.query(CustomerAccount).filter_by(customer_id=cid).first()
    if not a:
        a=CustomerAccount(customer_id=cid);s.add(a);s.flush()
    return a

def dashboard(self):
    w,l=self.page_shell('Retail Command Center','Live sales, staff, inventory, customer and aquarium operations in one decision workspace')
    hero=QFrame();hero.setObjectName('registerBar');hl=QHBoxLayout(hero);hl.setContentsMargins(20,16,20,16)
    left=QVBoxLayout();ey=QLabel('DPN AQUA LABS • STORE OPERATIONS');ey.setObjectName('eyebrow');left.addWidget(ey);self.v19_business_state=QLabel('STORE READY');self.v19_business_state.setStyleSheet('font-size:25px;font-weight:900');left.addWidget(self.v19_business_state);sub=QLabel('Open the register, fulfill customer orders, receive stock, or respond to life-support alerts.');sub.setObjectName('subtitle');left.addWidget(sub);hl.addLayout(left,1)
    hl.addWidget(_btn('New Sale',lambda:self.go('POS'),'primary'));hl.addWidget(_btn('Special Order',lambda:self.go('Orders')));hl.addWidget(_btn('Receive Stock',lambda:self.go('Purchasing')));l.addWidget(hero)
    cards=QHBoxLayout();
    a,self.m1=self.stat_card("Today's Revenue",'$0.00','Completed sales',True);cards.addWidget(a)
    b,self.v19_avg_ticket=self.stat_card('Avg Ticket','$0.00','Today');cards.addWidget(b)
    c,self.m3=self.stat_card('Low Stock','0','Need attention');cards.addWidget(c)
    d,self.v19_open_orders=self.stat_card('Open Orders','0','Special orders');cards.addWidget(d)
    e,self.m4=self.stat_card('Open Alerts','0','Aquarium + facility');cards.addWidget(e);l.addLayout(cards)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    leftf,leftv=self.panel('Front Counter Queue','Recent transactions and customer commitments');self.recent_sales=self.modern_table(['Sale / Order','Time','Customer','Status','Total']);leftv.addWidget(self.recent_sales);split.addWidget(leftf)
    rightf,rightv=self.panel('Action Center','Operational items that should be handled next');self.v19_tasks=self.modern_table(['Priority','Area','Task','Status']);rightv.addWidget(self.v19_tasks);split.addWidget(rightf);split.setSizes([720,620]);l.addWidget(split,1)
    fac,fl=self.panel('Aquarium Facility','Life-support health stays visible from retail operations.');row=QHBoxLayout();self.health=QLabel('FACILITY STATUS: CHECKING');self.health.setObjectName('statusWarn');row.addWidget(self.health);row.addStretch();row.addWidget(_btn('Tank Control',lambda:self.go('Tank Control')));row.addWidget(_btn('Emergency Center',lambda:self.go('Emergency Center')));fl.addLayout(row);self.tanks_grid=self.modern_table(['Tank','Location','Temp','pH','Salinity','Water','Status']);fl.addWidget(self.tanks_grid);l.addWidget(fac);return w

def pos(self):
    w,l=self.page_shell('POS Register','Fast barcode checkout with customer accounts, loyalty, held sales and guided payment')
    rb=QFrame();rb.setObjectName('registerBar');r=QHBoxLayout(rb);r.setContentsMargins(14,10,14,10);self.v19_drawer_badge=QLabel('DRAWER: CHECKING');self.v19_drawer_badge.setObjectName('warnBadge');r.addWidget(self.v19_drawer_badge);op=QLabel(f'Operator: {self.e.name}');op.setObjectName('tinyBadge');r.addWidget(op);self.held_badge=QLabel('0 held');self.held_badge.setObjectName('tinyBadge');r.addWidget(self.held_badge);r.addStretch();r.addWidget(_btn('Recall',self.recall_sale));r.addWidget(_btn('Hold',self.hold_sale));r.addWidget(_btn('Clear',self.clear_sale,'danger'));l.addWidget(rb)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    catalog,cl=self.panel('Product Catalog','Scan a barcode, enter SKU, or search by product name. Double-click to add.');searchrow=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Scan barcode / SKU or search products…');self.search.returnPressed.connect(self.smart_add_cart);searchrow.addWidget(self.search,1);self.pos_category=QComboBox();self.pos_category.addItem('All Categories');self.pos_category.currentTextChanged.connect(self.filter_pos_products);searchrow.addWidget(self.pos_category);self.pos_stock=QComboBox();self.pos_stock.addItems(['All Inventory','In Stock','Low Stock']);self.pos_stock.currentTextChanged.connect(self.filter_pos_products);searchrow.addWidget(self.pos_stock);cl.addLayout(searchrow)
    quick=QHBoxLayout();quick.addWidget(_btn('Add Selected',self.pos_add_selected_v18,'primary'));quick.addWidget(_btn('Inventory',lambda:self.go('Inventory')));quick.addStretch();cl.addLayout(quick)
    self.pos_products=self.modern_table(['SKU','Product','Category','Price','Stock']);self.pos_products.doubleClicked.connect(self.pos_add_selected_v18);cl.addWidget(self.pos_products,1);split.addWidget(catalog)
    sale,sl=self.panel('Current Sale','Build the basket, attach a customer, then choose payment.');custbox=QFrame();custbox.setObjectName('accountCard');cv=QVBoxLayout(custbox);crow=QHBoxLayout();self.customer=QComboBox();self.customer.currentIndexChanged.connect(self.update_customer_account_card);crow.addWidget(self.customer,1);crow.addWidget(_btn('+ Customer',self.add_customer));cv.addLayout(crow);self.v19_customer_summary=QLabel('Walk-in customer • no loyalty account');self.v19_customer_summary.setWordWrap(True);self.v19_customer_summary.setObjectName('subtitle');cv.addWidget(self.v19_customer_summary);sl.addWidget(custbox)
    self.pc=self.modern_table(['Item','Qty','Price','Line Total']);self.pc.setMinimumHeight(250);sl.addWidget(self.pc,1);qty=QHBoxLayout();qty.addWidget(_btn('− Qty',lambda:self.change_cart_qty(-1)));qty.addWidget(_btn('+ Qty',lambda:self.change_cart_qty(1)));qty.addWidget(_btn('Remove',self.remove_cart_item,'danger'));qty.addStretch();sl.addLayout(qty)
    opts=QHBoxLayout();opts.addWidget(QLabel('Sale discount'));self.disc=QDoubleSpinBox();self.disc.setRange(0,100);self.disc.setSuffix('%');self.disc.valueChanged.connect(self.render_v19);opts.addWidget(self.disc);opts.addStretch();sl.addLayout(opts)
    totals=QGridLayout();totals.addWidget(QLabel('Subtotal'),0,0);self.pos_sub=QLabel('$0.00');totals.addWidget(self.pos_sub,0,1,Qt.AlignRight);totals.addWidget(QLabel('Discount'),1,0);self.pos_discount=QLabel('$0.00');totals.addWidget(self.pos_discount,1,1,Qt.AlignRight);totals.addWidget(QLabel('Tax'),2,0);self.pos_tax=QLabel('$0.00');totals.addWidget(self.pos_tax,2,1,Qt.AlignRight);totals.addWidget(QLabel('TOTAL'),3,0);self.total=QLabel('$0.00');self.total.setObjectName('bigTotal');totals.addWidget(self.total,3,1,Qt.AlignRight);self.cart_count=QLabel('0 items');self.cart_count.setObjectName('subtitle');totals.addWidget(self.cart_count,4,1,Qt.AlignRight);sl.addLayout(totals)
    pays=QGridLayout();cash=_btn('Cash',lambda:self.checkout_v19('Cash'),'paymentPrimary');card=_btn('Card',lambda:self.checkout_v19('Card'),'payment');credit=_btn('Store Credit',lambda:self.checkout_v19('Store Credit'),'payment');other=_btn('Other',lambda:self.checkout_v19(None),'payment');pays.addWidget(cash,0,0);pays.addWidget(card,0,1);pays.addWidget(credit,1,0);pays.addWidget(other,1,1);sl.addLayout(pays);split.addWidget(sale);split.setSizes([760,600]);l.addWidget(split,1);return w

def inventory_page(self):
    w,l=self.page_shell('Inventory Control','Catalog, stock movement, replenishment and product-level profitability',[( '+ Add Product',self.add_product,'primary')])
    cards=QHBoxLayout();a,self.inv_skus=self.stat_card('Active SKUs','0','Catalog items',True);cards.addWidget(a);b,self.inv_units=self.stat_card('Units On Hand','0','All products');cards.addWidget(b);c,self.inv_retail=self.stat_card('Retail Value','$0.00','On-hand retail');cards.addWidget(c);d,self.inv_low=self.stat_card('Low / Out','0','Needs action');cards.addWidget(d);l.addLayout(cards)
    tabs=QTabWidget();catalog=QWidget();vl=QVBoxLayout(catalog);row=QHBoxLayout();self.inv_search=QLineEdit();self.inv_search.setPlaceholderText('Search SKU, barcode, product, brand or category…');self.inv_search.textChanged.connect(self.refresh_v19);row.addWidget(self.inv_search,1);self.inv_cat=QComboBox();self.inv_cat.addItem('All Categories');self.inv_cat.currentTextChanged.connect(self.refresh_v19);row.addWidget(self.inv_cat);row.addWidget(_btn('Edit',self.edit_product));row.addWidget(_btn('Adjust Stock',self.adjust_stock,'primary'));vl.addLayout(row);self.inv=self.modern_table(['SKU','Barcode','Product','Category','Cost','Price','Margin','Qty','Reorder','Status']);self.inv.doubleClicked.connect(self.edit_product);vl.addWidget(self.inv);tabs.addTab(catalog,'Catalog')
    mov=QWidget();mv=QVBoxLayout(mov);bar=QHBoxLayout();bar.addWidget(QLabel('Recent stock movement'));bar.addStretch();bar.addWidget(_btn('Refresh',self.refresh_v19));mv.addLayout(bar);self.v19_stock_history=self.modern_table(['Time','SKU','Product','Change','Reason','Employee','Notes']);mv.addWidget(self.v19_stock_history);tabs.addTab(mov,'Stock Ledger')
    count=QWidget();ct=QVBoxLayout(count);info=QLabel('Cycle Count workspace highlights items where physical counts should be verified. Use Adjust Stock after counting to post an audited correction.');info.setWordWrap(True);info.setObjectName('subtitle');ct.addWidget(info);self.v19_cycle=self.modern_table(['SKU','Product','System Qty','Reorder','Priority']);ct.addWidget(self.v19_cycle);tabs.addTab(count,'Cycle Count');l.addWidget(tabs,1);return w

def customers_page(self):
    w,l=self.page_shell('Customer 360','Profiles, purchase history, loyalty points, store credit and service notes',[( '+ New Customer',self.add_customer,'primary')])
    split=QSplitter(Qt.Horizontal);left,lv=self.panel('Customer Directory','Search and select a customer to view the complete relationship.');self.ct_search=QLineEdit();self.ct_search.setPlaceholderText('Search customer, phone or email…');self.ct_search.textChanged.connect(self.refresh_v19);lv.addWidget(self.ct_search);self.ct=self.modern_table(['ID','Customer','Phone','Email','Tier']);self.ct.itemSelectionChanged.connect(self.load_customer_360);lv.addWidget(self.ct,1);actions=QHBoxLayout();actions.addWidget(_btn('Edit',self.edit_customer));actions.addWidget(_btn('Purchase History',self.customer_history));lv.addLayout(actions);split.addWidget(left)
    right,rv=self.panel('Customer Account','Purchasing behavior, loyalty and financial account values.');self.v19_customer_name=QLabel('Select a customer');self.v19_customer_name.setStyleSheet('font-size:22px;font-weight:900');rv.addWidget(self.v19_customer_name);self.v19_customer_contact=QLabel('');self.v19_customer_contact.setObjectName('subtitle');rv.addWidget(self.v19_customer_contact);cards=QHBoxLayout();a,self.v19_cust_spend=self.stat_card('Lifetime Spend','$0.00','Completed sales',True);cards.addWidget(a);b,self.v19_cust_visits=self.stat_card('Visits','0','Transactions');cards.addWidget(b);c,self.v19_cust_points=self.stat_card('Points','0','Loyalty');cards.addWidget(c);d,self.v19_cust_credit=self.stat_card('Store Credit','$0.00','Available');cards.addWidget(d);rv.addLayout(cards);bar=QHBoxLayout();bar.addWidget(_btn('Edit Loyalty / Credit',self.edit_customer_value,'primary'));bar.addStretch();rv.addLayout(bar);self.v19_customer_sales=self.modern_table(['Sale','Date','Total','Payment','Status']);rv.addWidget(self.v19_customer_sales,1);split.addWidget(right);split.setSizes([520,820]);l.addWidget(split,1);return w

def orders_page(self):
    w,l=self.page_shell('Orders & Deposits','Track special requests, customer deposits, fulfillment and pickup',[( '+ New Order',self.new_special_order,'primary')]);cards=QHBoxLayout();a,self.v19_order_open=self.stat_card('Open','0','Awaiting fulfillment',True);cards.addWidget(a);b,self.v19_order_ready=self.stat_card('Ready','0','Ready for pickup');cards.addWidget(b);c,self.v19_order_deposits=self.stat_card('Deposits','$0.00','Collected on open orders');cards.addWidget(c);l.addLayout(cards);row=QHBoxLayout();self.v19_order_search=QLineEdit();self.v19_order_search.setPlaceholderText('Search order, customer or status…');self.v19_order_search.textChanged.connect(self.refresh_v19);row.addWidget(self.v19_order_search,1);row.addWidget(_btn('View / Edit',self.edit_special_order));row.addWidget(_btn('Mark Ready',lambda:self.set_order_status('READY')));row.addWidget(_btn('Complete',lambda:self.set_order_status('COMPLETED'),'primary'));row.addWidget(_btn('Cancel',lambda:self.set_order_status('CANCELLED'),'danger'));l.addLayout(row);f,v=self.panel('Special Order Queue','Use deposits for items that are not sold directly from on-hand inventory.');self.v19_orders=self.modern_table(['Order','Created','Customer','Status','Deposit','Total','Balance','Due']);self.v19_orders.doubleClicked.connect(self.edit_special_order);v.addWidget(self.v19_orders);l.addWidget(f,1);return w

def loyalty_page(self):
    w,l=self.page_shell('Loyalty & Store Credit','Manage customer value, shared loyalty rules, store credit and gift-card balances');cards=QHBoxLayout();a,self.v19_loyalty_members=self.stat_card('Members','0','Customer accounts',True);cards.addWidget(a);b,self.v19_loyalty_points=self.stat_card('Points Outstanding','0','Across members');cards.addWidget(b);c,self.v19_credit_outstanding=self.stat_card('Store Credit','$0.00','Customer liability');cards.addWidget(c);d,self.v19_gift_balance=self.stat_card('Gift Card Balance','$0.00','Active cards');cards.addWidget(d);l.addLayout(cards);tabs=QTabWidget();members=QWidget();mv=QVBoxLayout(members);mb=QHBoxLayout();mb.addWidget(_btn('Edit Selected Member',self.edit_customer_value,'primary'));mb.addWidget(_btn('Program Settings',self.edit_loyalty_program));mb.addStretch();mv.addLayout(mb);self.v19_loyalty_table=self.modern_table(['Customer','Tier','Points','Store Credit','Lifetime Spend']);self.v19_loyalty_table.doubleClicked.connect(lambda *_:self.edit_customer_value());mv.addWidget(self.v19_loyalty_table);tabs.addTab(members,'Members');gift=QWidget();gv=QVBoxLayout(gift);gb=QHBoxLayout();gb.addWidget(_btn('Issue Gift Card',self.issue_gift_card,'primary'));gb.addWidget(_btn('Adjust Balance',self.adjust_gift_card));gb.addStretch();gv.addLayout(gb);self.v19_gift_cards=self.modern_table(['Code','Balance','Status','Created']);gv.addWidget(self.v19_gift_cards);tabs.addTab(gift,'Gift Cards');l.addWidget(tabs,1);return w

def suppliers_page(self):
    w,l=self.page_shell('Supplier Directory','Vendor contacts, account references and purchasing relationships',[( '+ Supplier',self.add_supplier,'primary')]);row=QHBoxLayout();self.v19_supplier_search=QLineEdit();self.v19_supplier_search.setPlaceholderText('Search supplier, account, email…');self.v19_supplier_search.textChanged.connect(self.refresh_v19);row.addWidget(self.v19_supplier_search,1);row.addWidget(_btn('Edit',self.edit_supplier));l.addLayout(row);f,v=self.panel('Suppliers','Keep vendor information available to purchasing and receiving staff.');self.v19_suppliers=self.modern_table(['ID','Supplier','Phone','Email','Account','Status','Notes']);self.v19_suppliers.doubleClicked.connect(self.edit_supplier);v.addWidget(self.v19_suppliers);l.addWidget(f,1);return w

def time_clock_page(self):
    w,l=self.page_shell('Employee Time Clock','Clock employees in/out and review current shift attendance');hero=QFrame();hero.setObjectName('accountCard');h=QHBoxLayout(hero);self.v19_clock_status=QLabel('Checking your shift…');self.v19_clock_status.setStyleSheet('font-size:20px;font-weight:900');h.addWidget(self.v19_clock_status,1);h.addWidget(_btn('Clock In',self.clock_in,'primary'));h.addWidget(_btn('Clock Out',self.clock_out));l.addWidget(hero);cards=QHBoxLayout();a,self.v19_clocked_in=self.stat_card('Clocked In','0','Employees currently working',True);cards.addWidget(a);b,self.v19_today_hours=self.stat_card('Your Hours','0.0','Today');cards.addWidget(b);l.addLayout(cards);f,v=self.panel('Recent Time Entries','Managers and administrators can review the shift history here.');self.v19_time_entries=self.modern_table(['Employee','Clock In','Clock Out','Hours','Status']);v.addWidget(self.v19_time_entries);l.addWidget(f,1);return w

def end_of_day_page(self):
    w,l=self.page_shell('End of Day Closeout','Reconcile revenue and cash, then lock a daily operational snapshot');warn=QFrame();warn.setObjectName('attention');wv=QVBoxLayout(warn);t=QLabel('MANAGER CLOSEOUT');t.setStyleSheet('font-size:17px;font-weight:900;color:#FCD34D');wv.addWidget(t);d=QLabel('Verify all register drawers are closed before posting end-of-day. The closeout creates an auditable snapshot; it does not delete or modify sales.');d.setWordWrap(True);d.setObjectName('subtitle');wv.addWidget(d);l.addWidget(warn);cards=QHBoxLayout();a,self.v19_eod_sales=self.stat_card("Today's Sales",'$0.00','Completed revenue',True);cards.addWidget(a);b,self.v19_eod_refunds=self.stat_card('Refunds','$0.00','Today');cards.addWidget(b);c,self.v19_eod_cash=self.stat_card('Cash Sales','$0.00','Today');cards.addWidget(c);d,self.v19_eod_card=self.stat_card('Card Sales','$0.00','Today');cards.addWidget(d);l.addLayout(cards);form=QFrame();form.setObjectName('card');fv=QFormLayout(form);self.v19_counted_cash=QDoubleSpinBox();self.v19_counted_cash.setRange(0,9999999);self.v19_counted_cash.setPrefix('$');self.v19_eod_notes=QTextEdit();self.v19_eod_notes.setMaximumHeight(90);fv.addRow('Counted Cash',self.v19_counted_cash);fv.addRow('Closeout Notes',self.v19_eod_notes);post=_btn('Post End-of-Day Closeout',self.post_eod,'primary');fv.addRow('',post);l.addWidget(form);f,v=self.panel('Closeout History','Daily snapshots provide an audit trail for reconciliation and management review.');self.v19_eod_history=self.modern_table(['Date','Closed','Gross Sales','Refunds','Cash','Card','Counted','Variance','Manager']);v.addWidget(self.v19_eod_history);l.addWidget(f,1);return w

def reports_page(self):
    w,l=self.page_shell('Reports & Analytics','Executive retail intelligence for sales, customers, inventory and staff');controls=QFrame();controls.setObjectName('registerBar');cr=QHBoxLayout(controls);cr.addWidget(QLabel('Period'));self.report_period=QComboBox();self.report_period.addItems(['Today','Last 7 Days','Last 30 Days','All Time']);self.report_period.currentTextChanged.connect(self.refresh_v19);cr.addWidget(self.report_period);cr.addStretch();cr.addWidget(_btn('Export CSV',self.export_report_csv));cr.addWidget(_btn('Export PDF',self.export_report_pdf,'primary'));l.addWidget(controls);cards=QHBoxLayout();a,self.rep_sales=self.stat_card('Revenue','$0.00','Selected period',True);cards.addWidget(a);b,self.rep_tx=self.stat_card('Transactions','0','Completed');cards.addWidget(b);c,self.rep_avg=self.stat_card('Avg Ticket','$0.00','Completed sales');cards.addWidget(c);d,self.v19_report_margin=self.stat_card('Est. Gross Profit','$0.00','Revenue less item cost');cards.addWidget(d);e,self.rep_inv=self.stat_card('Inventory Retail','$0.00','Current value');cards.addWidget(e);l.addLayout(cards);tabs=QTabWidget();sales=QWidget();sv=QVBoxLayout(sales);self.payment_mix=self.modern_table(['Payment','Transactions','Revenue']);sv.addWidget(self.payment_mix);tabs.addTab(sales,'Payment Mix');prod=QWidget();pv=QVBoxLayout(prod);self.top_products=self.modern_table(['Product','Units','Revenue']);pv.addWidget(self.top_products);tabs.addTab(prod,'Top Products');cust=QWidget();cv=QVBoxLayout(cust);self.v19_top_customers=self.modern_table(['Customer','Transactions','Spend']);cv.addWidget(self.v19_top_customers);tabs.addTab(cust,'Customers');staff=QWidget();stv=QVBoxLayout(staff);self.v19_staff_sales=self.modern_table(['Employee','Transactions','Revenue']);stv.addWidget(self.v19_staff_sales);tabs.addTab(staff,'Staff');l.addWidget(tabs,1);self.report=QLabel();self.report.setObjectName('subtitle');l.addWidget(self.report);return w

def employees_page(self):
    w=self._v18_page('Employees')
    # The v1.8 page is already solid; v1.9 adds a fast jump to the time clock.
    try:
        lay=w.layout();bar=QHBoxLayout();bar.addStretch();bar.addWidget(_btn('Open Time Clock',lambda:self.go('Time Clock')));lay.insertLayout(2,bar)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return w

def page(self,n):
    modern={'Dashboard':dashboard,'POS':pos,'Inventory':inventory_page,'Customers':customers_page,'Orders':orders_page,'Loyalty':loyalty_page,'Suppliers':suppliers_page,'Time Clock':time_clock_page,'End of Day':end_of_day_page,'Reports':reports_page,'Employees':employees_page}
    if n in modern:return modern[n](self)
    return self._v18_page(n)

def global_search_action(self):
    q=self.global_search.text().strip() if hasattr(self,'global_search') else ''
    if not q:return
    with Session() as s:
        p=s.query(Product).filter((Product.sku.ilike(f'%{q}%'))|(Product.barcode.ilike(f'%{q}%'))|(Product.name.ilike(f'%{q}%'))).first()
        if p:
            self.go('POS');self.search.setText(q);self.filter_pos_products();self.search.setFocus();return
        c=s.query(Customer).filter((Customer.name.ilike(f'%{q}%'))|(Customer.phone.ilike(f'%{q}%'))|(Customer.email.ilike(f'%{q}%'))).first()
        if c:
            self.go('Customers');self.ct_search.setText(q);return
        try:sid=int(q.replace('#','').strip());sale=s.get(Sale,sid)
        except: sale=None
        if sale:
            self.go('Returns');self.return_search.setText(str(sale.id));return
    QMessageBox.information(self,'Global Search',f'No product, customer or sale matched “{q}”.')

def update_customer_account_card(self,*_):
    if not hasattr(self,'customer'):return
    cid=self.customer.currentData()
    with Session() as s:
        c=s.get(Customer,cid) if cid else None
        if not c:self.v19_customer_summary.setText('Walk-in customer • no loyalty account');return
        a=_ensure_account(s,cid);s.commit();self.v19_customer_summary.setText(f'{a.tier} • {a.loyalty_points:,} points • {_money(a.store_credit)} store credit')

def render_v19(self):
    self.render_v18();self.update_customer_account_card()

def checkout_v19(self,method):
    """Compatibility checkout used only when later register layers are absent."""
    if not self.cart:QMessageBox.information(self,'Checkout','Add at least one item first.');return
    cid=self.customer.currentData() if hasattr(self,'customer') else None
    with Session() as s:
        settings=retail_settings(s);account=_ensure_account(s,cid) if cid else None;totals=calculate_sale_totals(self.cart,self.disc.value(),settings,bool(account.tax_exempt) if account else False);earned=points_earned(totals.total,settings) if cid else 0
    sub,discount,tax,total=totals.subtotal,totals.discount,totals.tax,totals.total
    if method is None:
        method,ok=QInputDialog.getItem(self,'Payment','Payment method:',['Check','Gift Card','Other'],0,False)
        if not ok:return
    if method=='Card':
        QMessageBox.warning(self,'Card Reader','Card payments require the current hardware-aware Register layer.');return
    tendered=total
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
        d,outer,form=_dialog_shell(self,'Cash Payment',460);due=QLabel(_money(total));due.setObjectName('bigTotal');cash=QDoubleSpinBox();cash.setRange(0,999999);cash.setDecimals(2);cash.setPrefix('$');cash.setValue(total);change=QLabel('$0.00');form.addRow('Amount Due',due);form.addRow('Cash Tendered',cash);form.addRow('Change Due',change);quick=QHBoxLayout()
        for val in [20,40,50,100]:quick.addWidget(_btn(f'${val}',lambda checked=False,v=val:cash.setValue(v)))
        outer.addLayout(quick);cash.valueChanged.connect(lambda v:change.setText(_money(max(0,v-total))));outer.addLayout(_action_row(_btn('Complete Cash Sale',d.accept,'primary')))
        if d.exec()!=QDialog.Accepted:return
        tendered=cash.value()
        if tendered+1e-6<total:QMessageBox.warning(self,'Payment','Tendered cash is less than the amount due.');return
    else:
        if QMessageBox.question(self,'Confirm Payment',f'Record {_money(total)} as paid by {method}?')!=QMessageBox.Yes:return
    with Session() as s:
        for pid,item in self.cart.items():
            p=s.get(Product,pid)
            if not p or p.quantity<item['qty']:QMessageBox.critical(self,'Checkout',f'Inventory changed for {item["p"].name}. Refresh and try again.');return
        sale=Sale(employee_id=self.e.id,customer_id=cid,subtotal=sub,discount=discount,tax=tax,total=total,tendered=tendered,change_due=max(0,tendered-total),payment_method=method,status='COMPLETED');s.add(sale);s.flush()
        for pid,item in self.cart.items():
            p=s.get(Product,pid);p.quantity-=item['qty'];s.add(SaleItem(sale_id=sale.id,product_id=pid,quantity=item['qty'],unit_price=p.price,discount=discount*(p.price*item['qty']/sub) if sub else 0))
        if cid:
            a=_ensure_account(s,cid)
            if method=='Store Credit':a.store_credit=max(0,a.store_credit-total)
            settings=retail_settings(s);a.loyalty_points+=earned;a.tier=tier_for_points(a.loyalty_points,settings)
        if method=='Gift Card':
            g=s.query(GiftCard).filter_by(code=code.strip(),active=True).first();g.balance=max(0,g.balance-total);g.active=g.balance>0
        s.add(Audit(employee_id=self.e.id,action='SALE',details=f'Sale #{sale.id} {_money(total)} via {method}'));s.commit()
    self.make_receipt(sale);change=max(0,tendered-total);self.cart.clear();self.disc.setValue(0);self.render_v19();self.refresh_v19();QMessageBox.information(self,'Sale Complete',f'Sale #{sale.id} completed.\nTotal: {_money(total)}'+(f'\nChange: {_money(change)}' if method=='Cash' else '')+(f'\nLoyalty earned: {earned} points' if earned else ''))

def load_customer_360(self):
    if not hasattr(self,'ct'):return
    cid=_selected_id(self.ct,0)
    if cid is None:return
    with Session() as s:
        c=s.get(Customer,cid);a=_ensure_account(s,cid);sales=s.query(Sale).filter_by(customer_id=cid).order_by(Sale.created_at.desc()).all();s.commit()
        self.v19_customer_name.setText(c.name);self.v19_customer_contact.setText(' • '.join(x for x in [c.phone,c.email] if x) or 'No contact information');completed=[x for x in sales if x.status=='COMPLETED'];self.v19_cust_spend.setText(_money(sum(x.total for x in completed)));self.v19_cust_visits.setText(str(len(completed)));self.v19_cust_points.setText(f'{a.loyalty_points:,}');self.v19_cust_credit.setText(_money(a.store_credit));self.v19_customer_sales.setRowCount(len(sales[:100]))
        for r,x in enumerate(sales[:100]):
            for col,val in enumerate([f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),_money(x.total),x.payment_method,x.status]):_set_item(self.v19_customer_sales,r,col,val,x.id if col==0 else None)

VALUE_MANAGER_ROLES={"Sales Lead","Inventory Manager","Aquatics Manager","Operations Manager","Store Manager","General Manager","Owner","Owner / Executive","Manager","Admin","Administrator"}


def _can_manage_customer_value(self):
    return str(getattr(self.e,"role","") or "") in VALUE_MANAGER_ROLES


def _selected_customer_for_value(self):
    # Prefer the Customer 360 selection when that modern page is active.
    if getattr(self,"current_page","")=="Customers" and hasattr(self,"v23_selected_customer_id"):
        try:
            cid=self.v23_selected_customer_id()
            if cid is not None:return cid
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    if hasattr(self,"ct"):
        cid=_selected_id(self.ct,0)
        if cid is not None:return cid
    if hasattr(self,"v19_loyalty_table"):
        cid=_selected_id(self.v19_loyalty_table,0)
        if cid is not None:return cid
    if getattr(self,'current_page','')=='POS':
        if getattr(self,'_v2170_customer_state_initialized',False):
            return getattr(self,'_v2170_customer_id',None)
        if hasattr(self,'customer'):return self.customer.currentData()
    return None


def edit_customer_value(self):
    if not _can_manage_customer_value(self):
        QMessageBox.warning(self,"Customer Value","Sales Lead or higher is required to edit loyalty or credit balances.");return
    cid=_selected_customer_for_value(self)
    if not cid:QMessageBox.information(self,"Customer Value","Select a customer first.");return
    with Session() as s:
        c=s.get(Customer,cid);a=_ensure_account(s,cid);prof=s.query(CustomerProfile).filter_by(customer_id=cid).first()
        if not prof:prof=CustomerProfile(customer_id=cid);s.add(prof);s.flush()
        settings=retail_settings(s);s.commit()
    if not c:return
    d,outer,f=_dialog_shell(self,f"Loyalty & Credit — {c.name}",520)
    points=QSpinBox();points.setRange(0,100000000);points.setValue(int(a.loyalty_points or 0));credit=QDoubleSpinBox();credit.setRange(0,99999999);credit.setDecimals(2);credit.setPrefix('$');credit.setValue(float(a.store_credit or 0));tier=QComboBox();tier.addItems(['Auto','Member','Silver','Gold','Platinum']);tier.setCurrentText(a.tier if a.tier in ['Member','Silver','Gold','Platinum'] else 'Auto');tax_exempt=QCheckBox('Customer is tax exempt');tax_exempt.setChecked(bool(a.tax_exempt));limit=QDoubleSpinBox();limit.setRange(0,99999999);limit.setDecimals(2);limit.setPrefix('$');limit.setValue(float(getattr(prof,'credit_limit',0) or 0))
    f.addRow('Loyalty Points',points);f.addRow('Loyalty Tier',tier);f.addRow('Store Credit Balance',credit);f.addRow('Customer Credit Limit',limit);f.addRow('',tax_exempt)
    note=QLabel('Financial value changes are audit logged. Store credit is a customer balance; credit limit is account metadata and does not create an untracked charge sale.');note.setWordWrap(True);note.setObjectName('subtitle');f.addRow(note)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        a=_ensure_account(s,cid);prof=s.query(CustomerProfile).filter_by(customer_id=cid).first() or CustomerProfile(customer_id=cid);s.add(prof);settings=retail_settings(s)
        old=(a.loyalty_points,a.tier,a.store_credit,a.tax_exempt,float(getattr(prof,'credit_limit',0) or 0));old_points=int(a.loyalty_points or 0);a.loyalty_points=points.value();a.store_credit=credit.value();a.tax_exempt=tax_exempt.isChecked();a.tier=tier_for_points(a.loyalty_points,settings) if tier.currentText()=='Auto' else tier.currentText();prof.credit_limit=limit.value();prof.updated_at=datetime.now();new=(a.loyalty_points,a.tier,a.store_credit,a.tax_exempt,prof.credit_limit);delta=int(a.loyalty_points or 0)-old_points
        if delta:s.add(LoyaltyTransaction(customer_id=cid,employee_id=self.e.id,transaction_type='MANUAL_ADJUST',points_change=delta,balance_after=int(a.loyalty_points or 0),reference='Customer value editor',notes='Manager loyalty balance adjustment'))
        s.add(Audit(employee_id=self.e.id,action='CUSTOMER_VALUE_EDIT',details=f'Customer #{cid} loyalty/credit {old} -> {new}'));s.commit()
    self.refresh();
    try:self.load_customer_360()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def edit_loyalty_program(self):
    if not _can_manage_customer_value(self):QMessageBox.warning(self,"Loyalty Settings","Sales Lead or higher is required.");return
    with Session() as s:settings=retail_settings(s);s.commit()
    d,outer,f=_dialog_shell(self,'Retail & Loyalty Program Settings',620)
    enabled=QCheckBox('Enable loyalty earning');enabled.setChecked(bool(settings.loyalty_enabled))
    rate=QDoubleSpinBox();rate.setRange(0,1000);rate.setDecimals(2);rate.setValue(float(settings.points_per_dollar or 0))
    redeem=QCheckBox('Allow customers to redeem points at checkout');redeem.setChecked(bool(getattr(settings,'redemption_enabled',True)))
    ppd=QSpinBox();ppd.setRange(1,100000);ppd.setValue(int(getattr(settings,'redemption_points_per_dollar',100) or 100));ppd.setSuffix(' pts = $1')
    minpts=QSpinBox();minpts.setRange(0,100000000);minpts.setValue(int(getattr(settings,'minimum_redemption_points',100) or 0));minpts.setSuffix(' pts')
    maxpct=QDoubleSpinBox();maxpct.setRange(0,100);maxpct.setDecimals(1);maxpct.setSuffix('%');maxpct.setValue(float(getattr(settings,'max_redemption_percent',100) or 0))
    silver=QSpinBox();silver.setRange(0,100000000);silver.setValue(settings.silver_points);gold=QSpinBox();gold.setRange(0,100000000);gold.setValue(settings.gold_points);plat=QSpinBox();plat.setRange(0,100000000);plat.setValue(settings.platinum_points);tax=QDoubleSpinBox();tax.setRange(0,100);tax.setDecimals(4);tax.setSuffix('%');tax.setValue(float(settings.tax_rate or 0)*100)
    f.addRow('',enabled);f.addRow('Points earned per $1',rate);f.addRow('',redeem);f.addRow('Redemption value',ppd);f.addRow('Minimum redemption',minpts);f.addRow('Max sale covered by points',maxpct);f.addRow('Silver at',silver);f.addRow('Gold at',gold);f.addRow('Platinum at',plat);f.addRow('Store Sales Tax',tax)
    note=QLabel('Default redemption is 100 points = $1.00. Redemption is recorded as a sale discount and every earn/redeem/return/manual point change is written to the loyalty ledger.');note.setWordWrap(True);note.setObjectName('subtitle');f.addRow(note)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    if d.exec()!=QDialog.Accepted:return
    if not (silver.value()<=gold.value()<=plat.value()):QMessageBox.warning(self,'Loyalty Settings','Tier thresholds must increase from Silver to Gold to Platinum.');return
    with Session() as s:
        row=retail_settings(s);old=(row.tax_rate,row.loyalty_enabled,row.points_per_dollar,row.silver_points,row.gold_points,row.platinum_points,getattr(row,'redemption_enabled',True),getattr(row,'redemption_points_per_dollar',100),getattr(row,'minimum_redemption_points',100),getattr(row,'max_redemption_percent',100))
        row.tax_rate=tax.value()/100;row.loyalty_enabled=enabled.isChecked();row.points_per_dollar=rate.value();row.redemption_enabled=redeem.isChecked();row.redemption_points_per_dollar=ppd.value();row.minimum_redemption_points=minpts.value();row.max_redemption_percent=maxpct.value();row.silver_points=silver.value();row.gold_points=gold.value();row.platinum_points=plat.value();row.updated_at=datetime.now();new=(row.tax_rate,row.loyalty_enabled,row.points_per_dollar,row.silver_points,row.gold_points,row.platinum_points,row.redemption_enabled,row.redemption_points_per_dollar,row.minimum_redemption_points,row.max_redemption_percent);s.add(Audit(employee_id=self.e.id,action='RETAIL_SETTINGS_EDIT',details=f'Retail/loyalty settings {old} -> {new}'));s.commit()
    self.refresh();QMessageBox.information(self,'Loyalty Settings','Shared retail and loyalty earning/redemption settings saved for all registers and mobile devices.')

def issue_gift_card(self):
    d,outer,f=_dialog_shell(self,'Issue Gift Card',450);code=QLineEdit('DPN-'+secrets.token_hex(4).upper());bal=QDoubleSpinBox();bal.setRange(0,999999);bal.setPrefix('$');f.addRow('Card Code',code);f.addRow('Opening Balance',bal);outer.addLayout(_action_row(_btn('Issue Card',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted or bal.value()<=0:return
    try:
        with Session() as s:s.add(GiftCard(code=code.text().strip(),balance=bal.value(),active=True));s.add(Audit(employee_id=self.e.id,action='GIFT_CARD_ISSUE',details=f'{code.text().strip()} {_money(bal.value())}'));s.commit()
    except Exception as ex:QMessageBox.critical(self,'Gift Card',str(ex));return
    self.refresh_v19()

def adjust_gift_card(self):
    code=QInputDialog.getText(self,'Gift Card','Card code:')[0].strip()
    if not code:return
    with Session() as s:g=s.query(GiftCard).filter_by(code=code).first()
    if not g:QMessageBox.warning(self,'Gift Card','Card not found.');return
    amt,ok=QInputDialog.getDouble(self,'Gift Card',f'Current balance {_money(g.balance)}. Adjustment:',0,-999999,999999,2)
    if not ok:return
    with Session() as s:g=s.query(GiftCard).filter_by(code=code).first();g.balance=max(0,g.balance+amt);g.active=g.balance>0;s.add(Audit(employee_id=self.e.id,action='GIFT_CARD_ADJUST',details=f'{code} {amt:+.2f}'));s.commit()
    self.refresh_v19()

def new_special_order(self):
    d,outer,f=_dialog_shell(self,'New Special Order',520);cust=QComboBox();
    with Session() as s:
        for c in s.query(Customer).order_by(Customer.name).all():cust.addItem(c.name,c.id)
    desc=QLineEdit();qty=QSpinBox();qty.setRange(1,10000);price=QDoubleSpinBox();price.setRange(0,999999);price.setPrefix('$');deposit=QDoubleSpinBox();deposit.setRange(0,999999);deposit.setPrefix('$');due=QDateEdit();due.setCalendarPopup(True);due.setDate(QDate.currentDate().addDays(7));notes=QTextEdit();notes.setMaximumHeight(80)
    for label,x in [('Customer',cust),('Item / Request',desc),('Quantity',qty),('Unit Price',price),('Deposit',deposit),('Due Date',due),('Notes',notes)]:f.addRow(label,x)
    outer.addLayout(_action_row(_btn('Create Order',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted or not desc.text().strip():return
    total=qty.value()*price.value()
    if deposit.value()>total:QMessageBox.warning(self,'Special Order','Deposit cannot exceed order total.');return
    with Session() as s:o=SpecialOrder(customer_id=cust.currentData(),employee_id=self.e.id,status='OPEN',deposit=deposit.value(),total=total,notes=notes.toPlainText().strip(),due_at=datetime.combine(due.date().toPython(),datetime.min.time()));s.add(o);s.flush();s.add(SpecialOrderItem(order_id=o.id,description=desc.text().strip(),quantity=qty.value(),unit_price=price.value()));s.add(Audit(employee_id=self.e.id,action='SPECIAL_ORDER_CREATE',details=f'Order #{o.id} total {_money(total)} deposit {_money(deposit.value())}'));s.commit()
    self.refresh_v19()

def edit_special_order(self,*_):
    oid=_selected_id(self.v19_orders,0) if hasattr(self,'v19_orders') else None
    if oid is None:return
    with Session() as s:o=s.get(SpecialOrder,oid);items=s.query(SpecialOrderItem).filter_by(order_id=oid).all();c=s.get(Customer,o.customer_id) if o.customer_id else None
    detail='\n'.join(f'{i.quantity} × {i.description} @ {_money(i.unit_price)}' for i in items);due=o.due_at.strftime('%Y-%m-%d') if o.due_at else '—';QMessageBox.information(self,f'Order #{oid}',f'Customer: {c.name if c else "Walk-In"}\nStatus: {o.status}\nTotal: {_money(o.total)}\nDeposit: {_money(o.deposit)}\nBalance: {_money(max(0,o.total-o.deposit))}\nDue: {due}\n\n{detail}\n\nNotes: {o.notes or "—"}')

def set_order_status(self,status):
    oid=_selected_id(self.v19_orders,0) if hasattr(self,'v19_orders') else None
    if oid is None:QMessageBox.information(self,'Orders','Select an order first.');return
    with Session() as s:o=s.get(SpecialOrder,oid);o.status=status;s.add(Audit(employee_id=self.e.id,action='SPECIAL_ORDER_STATUS',details=f'Order #{oid} -> {status}'));s.commit()
    self.refresh_v19()

def add_supplier(self):
    d,outer,f=_dialog_shell(self,'Add Supplier',500);name=QLineEdit();phone=QLineEdit();email=QLineEdit();acct=QLineEdit();notes=QTextEdit();notes.setMaximumHeight(80)
    for label,x in [('Supplier Name',name),('Phone',phone),('Email',email),('Account #',acct),('Notes',notes)]:f.addRow(label,x)
    outer.addLayout(_action_row(_btn('Create Supplier',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted or not name.text().strip():return
    try:
        with Session() as s:s.add(Supplier(name=name.text().strip(),phone=phone.text().strip(),email=email.text().strip(),account_number=acct.text().strip(),notes=notes.toPlainText().strip(),active=True));s.add(Audit(employee_id=self.e.id,action='SUPPLIER_CREATE',details=name.text().strip()));s.commit()
    except Exception as ex:QMessageBox.critical(self,'Supplier',str(ex));return
    self.refresh_v19()

def edit_supplier(self,*_):
    sid=_selected_id(self.v19_suppliers,0) if hasattr(self,'v19_suppliers') else None
    if sid is None:return
    with Session() as s:x=s.get(Supplier,sid)
    d,outer,f=_dialog_shell(self,'Edit Supplier',500);name=QLineEdit(x.name);phone=QLineEdit(x.phone);email=QLineEdit(x.email);acct=QLineEdit(x.account_number);active=QCheckBox('Active');active.setChecked(x.active);notes=QTextEdit(x.notes);notes.setMaximumHeight(80)
    for label,z in [('Supplier Name',name),('Phone',phone),('Email',email),('Account #',acct),('',active),('Notes',notes)]:f.addRow(label,z)
    outer.addLayout(_action_row(_btn('Save Supplier',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:x=s.get(Supplier,sid);x.name=name.text().strip();x.phone=phone.text().strip();x.email=email.text().strip();x.account_number=acct.text().strip();x.active=active.isChecked();x.notes=notes.toPlainText().strip();s.add(Audit(employee_id=self.e.id,action='SUPPLIER_EDIT',details=f'Supplier #{sid}'));s.commit()
    self.refresh_v19()

def clock_in(self):
    with Session() as s:open_entry=s.query(TimeEntry).filter_by(employee_id=self.e.id,status='OPEN').first()
    if open_entry:QMessageBox.information(self,'Time Clock','You are already clocked in.');return
    with Session() as s:s.add(TimeEntry(employee_id=self.e.id,clock_in=datetime.now(),status='OPEN'));s.add(Audit(employee_id=self.e.id,action='CLOCK_IN',details='Employee clocked in'));s.commit()
    self.refresh_v19()

def clock_out(self):
    with Session() as s:x=s.query(TimeEntry).filter_by(employee_id=self.e.id,status='OPEN').order_by(TimeEntry.id.desc()).first()
    if not x:QMessageBox.information(self,'Time Clock','You are not currently clocked in.');return
    with Session() as s:x=s.query(TimeEntry).filter_by(employee_id=self.e.id,status='OPEN').order_by(TimeEntry.id.desc()).first();x.clock_out=datetime.now();x.status='CLOSED';s.add(Audit(employee_id=self.e.id,action='CLOCK_OUT',details='Employee clocked out'));s.commit()
    self.refresh_v19()

def post_eod(self):
    if self.e.role not in {'Admin','Manager'}:QMessageBox.warning(self,'End of Day','Manager or Admin access is required.');return
    today=date.today().isoformat()
    with Session() as s:
        if s.query(EndOfDay).filter_by(business_date=today).first():QMessageBox.warning(self,'End of Day','A closeout already exists for today.');return
        if s.query(CashSession).filter_by(status='OPEN').count():QMessageBox.warning(self,'End of Day','Close all open cash drawers before posting end-of-day.');return
        start=datetime.combine(date.today(),datetime.min.time());sales=s.query(Sale).filter(Sale.created_at>=start,Sale.status=='COMPLETED').all();returns=s.query(Return).filter(Return.created_at>=start).all();gross=sum(x.total for x in sales);refunds=sum(x.amount for x in returns);cash=sum(x.total for x in sales if x.payment_method=='Cash');card=sum(x.total for x in sales if x.payment_method=='Card');expected=cash-refunds;counted=self.v19_counted_cash.value();variance=counted-expected
        s.add(EndOfDay(business_date=today,employee_id=self.e.id,gross_sales=gross,refunds=refunds,cash_sales=cash,card_sales=card,expected_cash=expected,counted_cash=counted,variance=variance,notes=self.v19_eod_notes.toPlainText().strip()));s.add(Audit(employee_id=self.e.id,action='END_OF_DAY',details=f'{today} gross {_money(gross)} variance {_money(variance)}'));s.commit()
    QMessageBox.information(self,'End of Day',f'Closeout posted.\nCash variance: {_money(variance)}');self.v19_eod_notes.clear();self.refresh_v19()

def refresh_v19(self,*_):
    try:self._v18_refresh()
    except Exception as ex:print('v1.8 refresh warning:',ex)
    with Session() as s:
        products=s.query(Product).all();today_start=datetime.combine(date.today(),datetime.min.time());sales_today=s.query(Sale).filter(Sale.created_at>=today_start,Sale.status=='COMPLETED').all();gross=sum(x.total for x in sales_today)
        if hasattr(self,'v19_avg_ticket'):
            self.v19_avg_ticket.setText(_money(gross/len(sales_today) if sales_today else 0))
            if hasattr(self,'v19_open_orders'):
                open_orders=s.query(SpecialOrder).filter(SpecialOrder.status.in_(['OPEN','READY'])).count()
                self.v19_open_orders.setText(str(open_orders))
        if hasattr(self,'v19_business_state'):
            drawer=s.query(CashSession).filter_by(status='OPEN').first();alerts=s.query(Alert).filter_by(acknowledged=False).count();self.v19_business_state.setText(('REGISTER OPEN' if drawer else 'REGISTER CLOSED')+(' • ALERTS ACTIVE' if alerts else ' • SYSTEMS NOMINAL'))
        if hasattr(self,'v19_tasks'):
            tasks=[];low=[p for p in products if p.quantity<=p.reorder_point];
            if low:tasks.append(('HIGH','Inventory',f'{len(low)} product(s) at/below reorder','OPEN'))
            oo=s.query(SpecialOrder).filter_by(status='OPEN').count();ready=s.query(SpecialOrder).filter_by(status='READY').count();
            if oo:tasks.append(('MED','Orders',f'{oo} open special order(s)','OPEN'))
            if ready:tasks.append(('HIGH','Orders',f'{ready} order(s) ready for pickup','READY'))
            alerts=s.query(Alert).filter_by(acknowledged=False).count();
            if alerts:tasks.append(('CRITICAL','Aquarium',f'{alerts} unacknowledged alert(s)','OPEN'))
            self.v19_tasks.setRowCount(len(tasks));
            for rr,row in enumerate(tasks):
                for cc,val in enumerate(row):_set_item(self.v19_tasks,rr,cc,val)
        if hasattr(self,'recent_sales') and self.recent_sales.columnCount()==5:
            rows=[]
            for x in s.query(Sale).order_by(Sale.id.desc()).limit(8).all():
                c=s.get(Customer,x.customer_id) if x.customer_id else None;rows.append((f'Sale #{x.id}',x.created_at,c.name if c else 'Walk-In',x.status,x.total))
            for o in s.query(SpecialOrder).order_by(SpecialOrder.id.desc()).limit(5).all():
                c=s.get(Customer,o.customer_id) if o.customer_id else None;rows.append((f'Order #{o.id}',o.created_at,c.name if c else 'Walk-In',o.status,o.total))
            rows=sorted(rows,key=lambda z:z[1],reverse=True)[:12];self.recent_sales.setRowCount(len(rows))
            for rr,x in enumerate(rows):
                vals=[x[0],x[1].strftime('%m/%d %H:%M'),x[2],x[3],_money(x[4])]
                for cc,val in enumerate(vals):_set_item(self.recent_sales,rr,cc,val)
        if hasattr(self,'v19_drawer_badge'):
            drawer=s.query(CashSession).filter_by(status='OPEN').first();self.v19_drawer_badge.setText('DRAWER: OPEN' if drawer else 'DRAWER: CLOSED');self.v19_drawer_badge.setObjectName('goodBadge' if drawer else 'warnBadge');self.v19_drawer_badge.style().unpolish(self.v19_drawer_badge);self.v19_drawer_badge.style().polish(self.v19_drawer_badge)
        if hasattr(self,'customer'):
            cur=self.customer.currentData();self.customer.blockSignals(True);self.customer.clear();self.customer.addItem('Walk-In Customer',None)
            for c in s.query(Customer).order_by(Customer.name).all():
                if c.name!='Walk-In Customer':self.customer.addItem(c.name,c.id)
            idx=self.customer.findData(cur);self.customer.setCurrentIndex(idx if idx>=0 else 0);self.customer.blockSignals(False);self.update_customer_account_card()
        if hasattr(self,'v19_stock_history'):
            rows=s.query(StockAdjustment).order_by(StockAdjustment.id.desc()).limit(300).all();self.v19_stock_history.setRowCount(len(rows))
            for rr,x in enumerate(rows):
                p=s.get(Product,x.product_id);e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[x.created_at.strftime('%Y-%m-%d %H:%M'),p.sku if p else '—',p.name if p else f'Product #{x.product_id}',f'{x.change:+d}',x.reason,e.name if e else 'System',x.notes]
                for cc,val in enumerate(vals):_set_item(self.v19_stock_history,rr,cc,val)
        if hasattr(self,'v19_cycle'):
            rows=sorted(products,key=lambda p:(p.quantity>p.reorder_point,p.quantity));self.v19_cycle.setRowCount(len(rows))
            for rr,p in enumerate(rows):
                pri='CRITICAL' if p.quantity<=0 else ('HIGH' if p.quantity<=p.reorder_point else 'NORMAL');
                for cc,val in enumerate([p.sku,p.name,p.quantity,p.reorder_point,pri]):_set_item(self.v19_cycle,rr,cc,val,p.id if cc==0 else None)
        if hasattr(self,'ct') and self.ct.columnCount()==5:
            q=self.ct_search.text().strip().lower() if hasattr(self,'ct_search') else '';rows=s.query(Customer).order_by(Customer.name).all();rows=[c for c in rows if c.name!='Walk-In Customer' and (not q or q in f'{c.name} {c.phone} {c.email}'.lower())];self.ct.setRowCount(len(rows))
            for rr,c in enumerate(rows):
                a=_ensure_account(s,c.id);vals=[c.id,c.name,c.phone,c.email,a.tier]
                for cc,val in enumerate(vals):_set_item(self.ct,rr,cc,val,c.id if cc==0 else None)
            s.commit()
        if hasattr(self,'v19_orders'):
            rows=s.query(SpecialOrder).order_by(SpecialOrder.id.desc()).all();q=self.v19_order_search.text().strip().lower() if hasattr(self,'v19_order_search') else '';filtered=[]
            for o in rows:
                c=s.get(Customer,o.customer_id) if o.customer_id else None
                if not q or q in f'{o.id} {c.name if c else ""} {o.status}'.lower():filtered.append((o,c))
            self.v19_orders.setRowCount(len(filtered))
            for rr,(o,c) in enumerate(filtered):
                vals=[f'#{o.id}',o.created_at.strftime('%Y-%m-%d'),c.name if c else 'Walk-In',o.status,_money(o.deposit),_money(o.total),_money(max(0,o.total-o.deposit)),o.due_at.strftime('%Y-%m-%d') if o.due_at else '—']
                for cc,val in enumerate(vals):_set_item(self.v19_orders,rr,cc,val,o.id if cc==0 else None)
            if hasattr(self,'v19_order_open'):self.v19_order_open.setText(str(sum(o.status=='OPEN' for o in rows)));self.v19_order_ready.setText(str(sum(o.status=='READY' for o in rows)));self.v19_order_deposits.setText(_money(sum(o.deposit for o in rows if o.status in ['OPEN','READY'])))
        if hasattr(self,'v19_loyalty_table'):
            # Bulk-load customer names and completed sale totals. The old code
            # performed two extra queries per loyalty member, which was painful
            # over the encrypted Store Hub connection.
            accounts=s.query(CustomerAccount).all();self.v19_loyalty_table.setRowCount(len(accounts));totpts=0;totcredit=0
            customers={c.id:c for c in s.query(Customer).all()}
            spend_by_customer={}
            for sale in s.query(Sale).filter_by(status='COMPLETED').all():
                if sale.customer_id:spend_by_customer[sale.customer_id]=spend_by_customer.get(sale.customer_id,0.0)+(sale.total or 0.0)
            for rr,a in enumerate(accounts):
                c=customers.get(a.customer_id);spend=spend_by_customer.get(a.customer_id,0.0);totpts+=a.loyalty_points;totcredit+=a.store_credit
                for cc,val in enumerate([c.name if c else f'Customer #{a.customer_id}',a.tier,a.loyalty_points,_money(a.store_credit),_money(spend)]):_set_item(self.v19_loyalty_table,rr,cc,val,a.customer_id if cc==0 else None)
            cards=s.query(GiftCard).order_by(GiftCard.id.desc()).all();self.v19_gift_cards.setRowCount(len(cards));gbal=0
            for rr,g in enumerate(cards):
                if g.active:gbal+=g.balance
                for cc,val in enumerate([g.code,_money(g.balance),'ACTIVE' if g.active else 'INACTIVE',g.created_at.strftime('%Y-%m-%d')]):_set_item(self.v19_gift_cards,rr,cc,val)
            self.v19_loyalty_members.setText(str(len(accounts)));self.v19_loyalty_points.setText(f'{totpts:,}');self.v19_credit_outstanding.setText(_money(totcredit));self.v19_gift_balance.setText(_money(gbal))
        if hasattr(self,'v19_suppliers'):
            rows=s.query(Supplier).order_by(Supplier.name).all();q=self.v19_supplier_search.text().strip().lower() if hasattr(self,'v19_supplier_search') else '';rows=[x for x in rows if not q or q in f'{x.name} {x.phone} {x.email} {x.account_number}'.lower()];self.v19_suppliers.setRowCount(len(rows))
            for rr,x in enumerate(rows):
                for cc,val in enumerate([x.id,x.name,x.phone,x.email,x.account_number,'ACTIVE' if x.active else 'INACTIVE',x.notes]):_set_item(self.v19_suppliers,rr,cc,val,x.id if cc==0 else None)
        if hasattr(self,'v19_time_entries'):
            entries=s.query(TimeEntry).order_by(TimeEntry.id.desc()).limit(200).all();open_count=s.query(TimeEntry).filter_by(status='OPEN').count();mine=s.query(TimeEntry).filter(TimeEntry.employee_id==self.e.id,TimeEntry.clock_in>=today_start).all();hours=sum(((x.clock_out or datetime.now())-x.clock_in).total_seconds()/3600 for x in mine);open_me=next((x for x in mine if x.status=='OPEN'),None)
            if hasattr(self,'v19_clocked_in'):self.v19_clocked_in.setText(str(open_count))
            if hasattr(self,'v19_today_hours'):self.v19_today_hours.setText(f'{hours:.1f}')
            if hasattr(self,'v19_clock_status'):self.v19_clock_status.setText(f'CLOCKED IN • since {open_me.clock_in:%H:%M}' if open_me else 'NOT CLOCKED IN')
            # v2.4+ owns the seven-column table. Only the legacy five-column table is populated here.
            if self.v19_time_entries.columnCount()==5:
                self.v19_time_entries.setRowCount(len(entries))
                for rr,x in enumerate(entries):
                    e=s.get(Employee,x.employee_id);hrs=((x.clock_out or datetime.now())-x.clock_in).total_seconds()/3600;vals=[e.name if e else '—',x.clock_in.strftime('%Y-%m-%d %H:%M'),x.clock_out.strftime('%Y-%m-%d %H:%M') if x.clock_out else '—',f'{hrs:.2f}',x.status]
                    for cc,val in enumerate(vals):_set_item(self.v19_time_entries,rr,cc,val)
        if hasattr(self,'v19_eod_sales'):
            returns=s.query(Return).filter(Return.created_at>=today_start).all();refunds=sum(x.amount for x in returns);cash=sum(x.total for x in sales_today if x.payment_method=='Cash');card=sum(x.total for x in sales_today if x.payment_method=='Card');self.v19_eod_sales.setText(_money(gross));self.v19_eod_refunds.setText(_money(refunds));self.v19_eod_cash.setText(_money(cash));self.v19_eod_card.setText(_money(card));hist=s.query(EndOfDay).order_by(EndOfDay.id.desc()).limit(90).all();self.v19_eod_history.setRowCount(len(hist))
            for rr,x in enumerate(hist):
                e=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[x.business_date,x.closed_at.strftime('%Y-%m-%d %H:%M'),_money(x.gross_sales),_money(x.refunds),_money(x.cash_sales),_money(x.card_sales),_money(x.counted_cash),_money(x.variance),e.name if e else 'System']
                for cc,val in enumerate(vals):_set_item(self.v19_eod_history,rr,cc,val)
        if hasattr(self,'v19_report_margin') and hasattr(self,'report_period'):
            text=self.report_period.currentText();start={'Today':today_start,'Last 7 Days':datetime.now()-timedelta(days=7),'Last 30 Days':datetime.now()-timedelta(days=30),'All Time':datetime(2000,1,1)}[text];sales=s.query(Sale).filter(Sale.created_at>=start,Sale.status=='COMPLETED').all();cost=0
            for sale in sales:
                for it in s.query(SaleItem).filter_by(sale_id=sale.id).all():
                    p=s.get(Product,it.product_id);cost+=(p.cost if p else 0)*it.quantity
            revenue=sum(x.total for x in sales);self.v19_report_margin.setText(_money(revenue-cost));custstats={};staffstats={}
            for x in sales:
                c=s.get(Customer,x.customer_id) if x.customer_id else None;cn=c.name if c else 'Walk-In';custstats.setdefault(cn,[0,0]);custstats[cn][0]+=1;custstats[cn][1]+=x.total;e=s.get(Employee,x.employee_id) if x.employee_id else None;en=e.name if e else 'System';staffstats.setdefault(en,[0,0]);staffstats[en][0]+=1;staffstats[en][1]+=x.total
            top=sorted(custstats.items(),key=lambda kv:kv[1][1],reverse=True)[:50];self.v19_top_customers.setRowCount(len(top))
            for rr,(name,(cnt,spend)) in enumerate(top):
                for cc,val in enumerate([name,cnt,_money(spend)]):_set_item(self.v19_top_customers,rr,cc,val)
            top=sorted(staffstats.items(),key=lambda kv:kv[1][1],reverse=True);self.v19_staff_sales.setRowCount(len(top))
            for rr,(name,(cnt,spend)) in enumerate(top):
                for cc,val in enumerate([name,cnt,_money(spend)]):_set_item(self.v19_staff_sales,rr,cc,val)

def install_shortcuts(self):
    try:
        QShortcut(QKeySequence('Ctrl+K'),self,activated=lambda:self.global_search.setFocus())
        QShortcut(QKeySequence('F2'),self,activated=lambda:self.go('POS'))
        QShortcut(QKeySequence('F3'),self,activated=lambda:self.go('Customers'))
        QShortcut(QKeySequence('F4'),self,activated=lambda:self.go('Inventory'))
        QShortcut(QKeySequence('F8'),self,activated=lambda:self.go('Orders'))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

def apply_modern_ui_v19(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V19_STYLE not in mod.STYLE:mod.STYLE += V19_STYLE
    Main._v18_page=Main.page;Main._v18_refresh=Main.refresh
    old_init=Main.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw);install_shortcuts(self)
    Main.__init__=init
    Main.page=page;Main.dashboard=dashboard;Main.pos=pos;Main.refresh_v19=refresh_v19;Main.refresh=refresh_v19
    Main.render_v19=render_v19;Main.global_search_action=global_search_action;Main.update_customer_account_card=update_customer_account_card;Main.checkout_v19=checkout_v19
    Main.load_customer_360=load_customer_360;Main.edit_customer_value=edit_customer_value;Main.edit_loyalty_program=edit_loyalty_program;Main.issue_gift_card=issue_gift_card;Main.adjust_gift_card=adjust_gift_card
    Main.new_special_order=new_special_order;Main.edit_special_order=edit_special_order;Main.set_order_status=set_order_status;Main.add_supplier=add_supplier;Main.edit_supplier=edit_supplier
    Main.clock_in=clock_in;Main.clock_out=clock_out;Main.post_eod=post_eod
