"""DPN Aqua Labs v1.8 modern retail workspace.

This layer intentionally keeps the proven v1.7 aquarium/control backend while
replacing the retail-facing workspaces with modern, task-oriented POS flows.
"""
from datetime import datetime, timedelta
import csv
import sys
from PySide6.QtWidgets import (
    QWidget,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QLineEdit,
    QComboBox,QDoubleSpinBox,QSpinBox,QCheckBox,QDialog,QFormLayout,QMessageBox,
    QInputDialog,QTableWidgetItem,QSplitter,QTabWidget,
    QFileDialog,QTextEdit,QScrollArea,QApplication,QSizePolicy
)
from PySide6.QtCore import Qt
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from .db import *
from .ui_safety import fit_dialog_to_screen as _fit_dialog_to_screen_shared, scrollable_form_dialog as _scrollable_form_dialog_shared
from .retail import retail_settings, calculate_sale_totals

PURPLE="#8B5CF6"; GREEN="#22C55E"; RED="#EF4444"; AMBER="#F59E0B"; MUTED="#A1A1AA"

EXTRA_STYLE=r'''
QFrame#hero { background:#111118; border:1px solid #2D2D38; border-radius:18px; }
QFrame#command { background:#0C0C12; border:1px solid #292934; border-radius:12px; }
QFrame#kpiGood { background:#0D1712; border:1px solid #1E4C31; border-radius:14px; }
QFrame#kpiWarn { background:#1A150A; border:1px solid #604516; border-radius:14px; }
QFrame#kpiBad { background:#1C0D10; border:1px solid #61202A; border-radius:14px; }
QPushButton#quick { text-align:left; min-height:48px; font-size:13px; padding:10px 14px; }
QPushButton#ghost { background:transparent; border:1px solid #2A2A34; }
QPushButton#pay { min-height:54px; font-size:15px; font-weight:800; }
QPushButton#pill { border-radius:16px; padding:6px 12px; min-height:18px; }
QLabel#bigTotal { font-size:38px; font-weight:900; color:#A78BFA; }
QLabel#statusGood { color:#86EFAC; background:#10291C; border:1px solid #1F5A39; border-radius:12px; padding:5px 10px; font-weight:800; }
QLabel#statusWarn { color:#FCD34D; background:#2B210B; border:1px solid #5A4315; border-radius:12px; padding:5px 10px; font-weight:800; }
QLabel#statusBad { color:#FCA5A5; background:#331317; border:1px solid #5C2028; border-radius:12px; padding:5px 10px; font-weight:800; }
QTableWidget#dense { border-radius:12px; }
QTableWidget#dense::item { padding:10px 8px; }
QTabBar::tab { min-width:110px; }
'''

def _btn(text, slot, kind=None):
    b=QPushButton(text)
    if kind:b.setObjectName(kind)
    b.clicked.connect(slot)
    return b

def _selected_id(table,col=0):
    r=table.currentRow() if table else -1
    if r<0:return None
    item=table.item(r,col)
    if not item:return None
    data=item.data(Qt.UserRole)
    if data is not None:return data
    txt=item.text().replace('#','').strip()
    try:return int(txt)
    except:return None

def _money(v): return f"${float(v or 0):,.2f}"

def _set_item(table,r,c,value,user_data=None):
    it=QTableWidgetItem(str(value))
    if user_data is not None:it.setData(Qt.UserRole,user_data)
    table.setItem(r,c,it)
    return it

def _fit_dialog_to_screen(d,parent=None,preferred_width=620,preferred_height=680):
    """Keep dialogs usable on scaled/small Windows displays."""
    return _fit_dialog_to_screen_shared(d,parent,preferred_width,preferred_height)

def _dialog_shell(parent,title,width=520):
    """Responsive modern form dialog with a scrollable body and fixed footer."""
    return _scrollable_form_dialog_shared(parent,title,max(width+60,560),680)


def _action_row(*widgets):
    row=QHBoxLayout();row.addStretch()
    for w in widgets:row.addWidget(w)
    return row

def dashboard(self):
    w,l=self.page_shell("Store Command Center","Operate the store from one screen — checkout, inventory, staff, purchasing and aquarium health")
    hero=QFrame();hero.setObjectName('hero');hl=QHBoxLayout(hero);hl.setContentsMargins(20,18,20,18)
    copy=QVBoxLayout();ey=QLabel("DPN AQUA LABS • LIVE STORE OPERATIONS");ey.setObjectName('eyebrow');copy.addWidget(ey);t=QLabel("Ready for business");t.setStyleSheet("font-size:24px;font-weight:900");copy.addWidget(t);s=QLabel("Use the quick actions to handle the most common front-counter and management tasks.");s.setObjectName('subtitle');copy.addWidget(s);hl.addLayout(copy,1)
    hl.addWidget(_btn("New Sale",lambda:self.go('POS'),'primary'));hl.addWidget(_btn("Add Product",self.add_product));hl.addWidget(_btn("Receive Stock",self.receive_stock_dialog));l.addWidget(hero)
    cards=QHBoxLayout();a,self.m1=self.stat_card("Today's Sales","$0.00","Completed revenue",True);cards.addWidget(a);b,self.m2=self.stat_card("Units On Hand","0","Sellable product units");cards.addWidget(b);c,self.m3=self.stat_card("Low Stock","0","Need replenishment");cards.addWidget(c);d,self.m4=self.stat_card("Open Alerts","0","Facility + aquarium");cards.addWidget(d);l.addLayout(cards)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    left,ll=self.panel("Recent Transactions","Double-click a sale from Returns to inspect or refund it.");self.recent_sales=self.modern_table(["Sale","Time","Payment","Total"]);ll.addWidget(self.recent_sales);split.addWidget(left)
    right,rl=self.panel("Inventory Attention","Products at or below their reorder point.");self.dashboard_attention=self.modern_table(["Item","Qty","Reorder"]);rl.addWidget(self.dashboard_attention);split.addWidget(right);split.setSizes([700,500]);l.addWidget(split,1)
    fac,fl=self.panel("Aquarium Facility","Retail operations and life-support monitoring stay visible without cluttering the register.");sr=QHBoxLayout();self.health=QLabel("FACILITY STATUS: CHECKING");self.health.setObjectName('statusWarn');sr.addWidget(self.health);sr.addStretch();sr.addWidget(_btn("Tank Control",lambda:self.go('Tank Control')));sr.addWidget(_btn("Emergency Center",lambda:self.go('Emergency Center')));fl.addLayout(sr);self.tanks_grid=self.modern_table(["Tank","State","Temp","pH","Salinity","Level","Flow","Last Update"]);fl.addWidget(self.tanks_grid);l.addWidget(fac)
    return w

def pos(self):
    w,l=self.page_shell("Point of Sale","Fast retail checkout with scan/search, customer lookup, cart controls, held sales and guided payment")
    ribbon=QFrame();ribbon.setObjectName('command');rr=QHBoxLayout(ribbon);rr.setContentsMargins(12,9,12,9);ready=QLabel("● REGISTER READY");ready.setStyleSheet(f"font-weight:900;color:{GREEN}");rr.addWidget(ready);rr.addWidget(QLabel(f"  Operator: {self.e.name}  •  {self.e.role}"));rr.addStretch();self.held_badge=QLabel("0 held");self.held_badge.setObjectName('statusWarn');rr.addWidget(self.held_badge);l.addWidget(ribbon)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    catalog,cl=self.panel("Find Products","Scan a barcode and press Enter, or search the product catalog. Double-click adds instantly.")
    scan=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText("Scan barcode / enter SKU / search product name…");self.search.setMinimumHeight(46);self.search.setClearButtonEnabled(True);self.search.returnPressed.connect(self.smart_add_cart);self.search.textChanged.connect(self.filter_pos_products);scan.addWidget(self.search,1);scan.addWidget(_btn("Add to Sale",self.smart_add_cart,'primary'));cl.addLayout(scan)
    filters=QHBoxLayout();self.pos_category=QComboBox();self.pos_category.addItem("All Categories");self.pos_category.currentTextChanged.connect(self.filter_pos_products);filters.addWidget(QLabel("Category"));filters.addWidget(self.pos_category);self.pos_stock=QComboBox();self.pos_stock.addItems(["In Stock","All Inventory","Low Stock"]);self.pos_stock.currentTextChanged.connect(self.filter_pos_products);filters.addWidget(QLabel("Availability"));filters.addWidget(self.pos_stock);filters.addStretch();cl.addLayout(filters)
    self.pos_products=self.modern_table(["SKU","Product","Category","Price","Stock"]);self.pos_products.setObjectName('dense');self.pos_products.doubleClicked.connect(self.pos_add_selected_v18);cl.addWidget(self.pos_products,1);split.addWidget(catalog)
    cart,rl=self.panel("Current Sale","Select an item to adjust quantity or remove it. Hold a sale without losing the cart.")
    top=QHBoxLayout();self.cart_count=QLabel("0 items");self.cart_count.setObjectName('subtitle');top.addWidget(self.cart_count);top.addStretch();top.addWidget(_btn("Hold",self.hold_sale));top.addWidget(_btn("Recall",self.recall_sale));top.addWidget(_btn("Clear",self.clear_sale,'ghost'));rl.addLayout(top)
    self.pc=self.modern_table(["Item","Qty","Unit","Line Total"]);self.pc.setObjectName('dense');rl.addWidget(self.pc,1)
    cart_actions=QHBoxLayout();cart_actions.addWidget(_btn("− Qty",lambda:self.change_cart_qty(-1)));cart_actions.addWidget(_btn("+ Qty",lambda:self.change_cart_qty(1)));cart_actions.addWidget(_btn("Remove",self.remove_cart_item,'danger'));cart_actions.addStretch();rl.addLayout(cart_actions)
    cust=QFrame();cust.setObjectName('soft');cv=QHBoxLayout(cust);cv.addWidget(QLabel("Customer"));self.customer=QComboBox();self.customer.setMinimumWidth(220);cv.addWidget(self.customer,1);cv.addWidget(_btn("+ New",self.add_customer));rl.addWidget(cust)
    opts=QHBoxLayout();opts.addWidget(QLabel("Sale Discount"));self.disc=QDoubleSpinBox();self.disc.setRange(0,100);self.disc.setSuffix("%");self.disc.setMaximumWidth(120);self.disc.valueChanged.connect(self.render_v18);opts.addWidget(self.disc);opts.addStretch();rl.addLayout(opts)
    sums=QFrame();sums.setObjectName('soft');sv=QGridLayout(sums);self.pos_sub=QLabel("$0.00");self.pos_discount=QLabel("$0.00");self.pos_tax=QLabel("$0.00");self.total=QLabel("$0.00");self.total.setObjectName('bigTotal');sv.addWidget(QLabel("Subtotal"),0,0);sv.addWidget(self.pos_sub,0,1,alignment=Qt.AlignRight);sv.addWidget(QLabel("Discount"),1,0);sv.addWidget(self.pos_discount,1,1,alignment=Qt.AlignRight);sv.addWidget(QLabel("Tax"),2,0);sv.addWidget(self.pos_tax,2,1,alignment=Qt.AlignRight);sv.addWidget(QLabel("TOTAL"),3,0);sv.addWidget(self.total,3,1,alignment=Qt.AlignRight);rl.addWidget(sums)
    payrow=QHBoxLayout();payrow.addWidget(_btn("CASH",lambda:self.checkout_v18('Cash'),'pay'),1);payrow.addWidget(_btn("CARD",lambda:self.checkout_v18('Card'),'pay'),1);payrow.addWidget(_btn("OTHER",lambda:self.checkout_v18(None),'pay'),1);rl.addLayout(payrow)
    split.addWidget(cart);split.setSizes([760,560]);l.addWidget(split,1);self.load_pos_products_v18();self.load_pos_customers();self.render_v18();return w

def inventory_page(self):
    w,l=self.page_shell("Inventory","Manage catalog, pricing, stock, reorder levels and inventory corrections")
    cards=QHBoxLayout();a,self.inv_skus=self.stat_card("Products","0","Active catalog",True);cards.addWidget(a);b,self.inv_units=self.stat_card("Units","0","Total on hand");cards.addWidget(b);c,self.inv_retail=self.stat_card("Retail Value","$0.00","On-hand retail");cards.addWidget(c);d,self.inv_low=self.stat_card("Low Stock","0","Needs attention");cards.addWidget(d);l.addLayout(cards)
    bar=QHBoxLayout();self.inv_search=QLineEdit();self.inv_search.setPlaceholderText("Search SKU, barcode, product or category…");self.inv_search.setClearButtonEnabled(True);self.inv_search.textChanged.connect(self.filter_inventory_v18);bar.addWidget(self.inv_search,1);self.inv_cat=QComboBox();self.inv_cat.addItem("All Categories");self.inv_cat.currentTextChanged.connect(self.filter_inventory_v18);bar.addWidget(self.inv_cat);bar.addWidget(_btn("Adjust Stock",self.adjust_stock));bar.addWidget(_btn("Edit",self.edit_product));bar.addWidget(_btn("+ Product",self.add_product_v18,'primary'));l.addLayout(bar)
    f,v=self.panel("Product Catalog","Margin, cost and reorder visibility are kept on the same screen so staff do not have to open every item.");self.inv=self.modern_table(["SKU","Barcode","Product","Category","Cost","Price","Margin","Qty","Reorder","Status"]);self.inv.setObjectName('dense');self.inv.doubleClicked.connect(self.edit_product);v.addWidget(self.inv);l.addWidget(f,1)
    return w

def customers_page(self):
    w,l=self.page_shell("Customers","Customer profiles with purchase history and service notes")
    bar=QHBoxLayout();self.ct_search=QLineEdit();self.ct_search.setPlaceholderText("Search name, phone or email…");self.ct_search.setClearButtonEnabled(True);self.ct_search.textChanged.connect(self.refresh);bar.addWidget(self.ct_search,1);bar.addWidget(_btn("Purchase History",self.customer_history));bar.addWidget(_btn("Edit",self.edit_customer));bar.addWidget(_btn("+ Customer",self.add_customer,'primary'));l.addLayout(bar)
    f,v=self.panel("Customer Directory","Use Walk-In Customer for anonymous transactions; create profiles for repeat customers and special orders.");self.ct=self.modern_table(["ID","Customer","Phone","Email","Notes"]);self.ct.setObjectName('dense');self.ct.doubleClicked.connect(self.edit_customer);v.addWidget(self.ct);l.addWidget(f,1);return w

def livestock_page(self):
    w,l=self.page_shell("Livestock","Track specimens through intake, quarantine, display, hold and sold status")
    cards=QHBoxLayout();a,self.live_count=self.stat_card("Tracked","0","All livestock",True);cards.addWidget(a);b,self.quar_count=self.stat_card("Quarantine","0","Currently isolated");cards.addWidget(b);c,self.live_value=self.stat_card("Retail Value","$0.00","Tracked retail value");cards.addWidget(c);l.addLayout(cards)
    row=QHBoxLayout();self.live_search=QLineEdit();self.live_search.setPlaceholderText("Search tag, common name, species, tank or status…");self.live_search.textChanged.connect(self.refresh);row.addWidget(self.live_search,1);row.addWidget(_btn("Change Status",self.change_livestock_status));row.addWidget(_btn("Edit",self.edit_livestock));row.addWidget(_btn("+ Livestock",self.add_livestock,'primary'));l.addLayout(row)
    f,v=self.panel("Livestock Registry","Keep quarantine and location changes visible to the whole store team.");self.lt=self.modern_table(["Tag","Name","Species","Cost","Price","Tank","Status"]);self.lt.setObjectName('dense');self.lt.doubleClicked.connect(self.edit_livestock);v.addWidget(self.lt);l.addWidget(f,1);return w

def purchasing_page(self):
    w,l=self.page_shell("Purchasing","Create replenishment orders and receive inventory into stock")
    cards=QHBoxLayout();a,self.po_low=self.stat_card("Low Stock","0","Products to review",True);cards.addWidget(a);b,self.po_cost=self.stat_card("Suggested Spend","$0.00","At current cost");cards.addWidget(b);c,self.po_open=self.stat_card("Open POs","0","Draft / ordered");cards.addWidget(c);l.addLayout(cards)
    tabs=QTabWidget();queue=QWidget();ql=QVBoxLayout(queue);qb=QHBoxLayout();qb.addStretch();qb.addWidget(_btn("Create Smart Reorder PO",self.create_po_v18,'primary'));ql.addLayout(qb);self.pt=self.modern_table(["SKU","Product","Qty","Reorder","Suggested"]);ql.addWidget(self.pt);tabs.addTab(queue,"Reorder Queue")
    orders=QWidget();ol=QVBoxLayout(orders);ob=QHBoxLayout();self.po_supplier_filter=QLineEdit();self.po_supplier_filter.setPlaceholderText("Filter purchase orders…");self.po_supplier_filter.textChanged.connect(self.refresh_v18);ob.addWidget(self.po_supplier_filter,1);ob.addWidget(_btn("Mark Ordered",lambda:self.set_po_status('ORDERED')));ob.addWidget(_btn("Receive PO",self.receive_po,'primary'));ob.addWidget(_btn("Cancel",lambda:self.set_po_status('CANCELLED'),'danger'));ol.addLayout(ob);self.po_table=self.modern_table(["PO","Created","Supplier","Status","Total","Items"]);ol.addWidget(self.po_table);tabs.addTab(orders,"Purchase Orders");l.addWidget(tabs,1);return w

def cash_page(self):
    w,l=self.page_shell("Cash Management","Open, monitor and reconcile register cash sessions")
    cards=QHBoxLayout();a,self.cashbox=self.stat_card("Drawer Status","CHECKING","Current register",True);cards.addWidget(a);b,self.cash_expected=self.stat_card("Expected Cash","$0.00","Opening + cash sales");cards.addWidget(b);c,self.cash_variance=self.stat_card("Last Variance","$0.00","Most recent close");cards.addWidget(c);l.addLayout(cards)
    f,v=self.panel("Register Session","A drawer should be opened at shift start and reconciled before the operator signs out.");bar=QHBoxLayout();bar.addWidget(_btn("Open Drawer",self.open_cash_v18,'primary'));bar.addWidget(_btn("Close & Reconcile",self.close_cash));bar.addStretch();v.addLayout(bar);self.cash_sessions=self.modern_table(["Session","Opened","Closed","Opening","Expected","Actual","Variance","Status"]);v.addWidget(self.cash_sessions);l.addWidget(f,1);return w

def returns_page(self):
    w,l=self.page_shell("Returns & Refunds","Locate a transaction, review its items and process a controlled refund")
    row=QHBoxLayout();self.return_search=QLineEdit();self.return_search.setPlaceholderText("Search sale number, payment or status…");self.return_search.textChanged.connect(self.refresh_v18);row.addWidget(self.return_search,1);row.addWidget(_btn("View Sale",self.view_sale));row.addWidget(_btn("Refund Selected",self.refund_v18,'danger'));l.addLayout(row)
    f,v=self.panel("Transactions","Refunds restore product quantities and create an audit record.");self.ret=self.modern_table(["Sale","Date","Customer","Total","Payment","Status","Operator"]);self.ret.doubleClicked.connect(self.view_sale);v.addWidget(self.ret);l.addWidget(f,1);return w

def employees_page(self):
    w,l=self.page_shell("Employees & Users","Control staff identities, roles, sign-in status and credentials")
    cards=QHBoxLayout();a,self.emp_active=self.stat_card("Active Users","0","Can sign in",True);cards.addWidget(a);b,self.emp_admin=self.stat_card("Administrators","0","Full access");cards.addWidget(b);c,self.emp_disabled=self.stat_card("Disabled","0","Blocked from sign-in");cards.addWidget(c);l.addLayout(cards)
    row=QHBoxLayout();self.employee_search=QLineEdit();self.employee_search.setPlaceholderText("Search name, username or role…");self.employee_search.textChanged.connect(self.refresh);row.addWidget(self.employee_search,1);row.addWidget(_btn("Edit",self.edit_employee));row.addWidget(_btn("Reset PIN",self.reset_employee_pin));row.addWidget(_btn("Enable / Disable",self.toggle_employee));row.addWidget(_btn("+ New User",self.add_employee,'primary'));l.addLayout(row)
    f,v=self.panel("User Directory","Keep shared accounts out of the store. Each employee should have their own PIN and assigned role.");self.et=self.modern_table(["ID","Username","Name","Role","Status","Access Scope"]);self.et.doubleClicked.connect(self.edit_employee);v.addWidget(self.et);l.addWidget(f,1);return w

def reports_page(self):
    w,l=self.page_shell("Reports & Analytics","Sales, inventory and transaction intelligence with export tools")
    controls=QFrame();controls.setObjectName('command');cr=QHBoxLayout(controls);cr.addWidget(QLabel("Period"));self.report_period=QComboBox();self.report_period.addItems(["Today","Last 7 Days","Last 30 Days","All Time"]);self.report_period.currentTextChanged.connect(self.refresh_v18);cr.addWidget(self.report_period);cr.addStretch();cr.addWidget(_btn("Export CSV",self.export_report_csv));cr.addWidget(_btn("Export PDF",self.export_report_pdf,'primary'));l.addWidget(controls)
    cards=QHBoxLayout();a,self.rep_sales=self.stat_card("Sales","$0.00","Selected period",True);cards.addWidget(a);b,self.rep_tx=self.stat_card("Transactions","0","Completed sales");cards.addWidget(b);c,self.rep_avg=self.stat_card("Avg Ticket","$0.00","Average completed sale");cards.addWidget(c);d,self.rep_inv=self.stat_card("Inventory Retail","$0.00","Current on-hand value");cards.addWidget(d);l.addLayout(cards)
    split=QSplitter(Qt.Horizontal);f,v=self.panel("Payment Mix","Revenue by payment method");self.payment_mix=self.modern_table(["Payment","Transactions","Revenue"]);v.addWidget(self.payment_mix);split.addWidget(f);g,gv=self.panel("Top Selling Products","Units sold in selected period");self.top_products=self.modern_table(["Product","Units","Revenue"]);gv.addWidget(self.top_products);split.addWidget(g);l.addWidget(split,1);self.report=QLabel();self.report.setObjectName('subtitle');l.addWidget(self.report);return w

def audit_page(self):
    w,l=self.page_shell("Audit Log","Searchable operational activity trail for sales, refunds, users, inventory and equipment")
    row=QHBoxLayout();self.audit_search=QLineEdit();self.audit_search.setPlaceholderText("Search action or detail…");self.audit_search.textChanged.connect(self.refresh_v18);row.addWidget(self.audit_search,1);self.audit_action=QComboBox();self.audit_action.addItems(["All Actions","SALE","REFUND","USER_EDIT","USER_STATUS","PIN_RESET","PERMISSIONS_UPDATE","STOCK_ADJUST","PO_RECEIVE"]);self.audit_action.currentTextChanged.connect(self.refresh_v18);row.addWidget(self.audit_action);l.addLayout(row)
    f,v=self.panel("Activity Trail","Newest activity appears first. Filters are local and do not alter the stored audit records.");self.audit=self.modern_table(["Date","Action","Details","Employee"]);v.addWidget(self.audit);l.addWidget(f,1);return w

def page(self,n):
    modern={"Dashboard":dashboard,"POS":pos,"Inventory":inventory_page,"Customers":customers_page,"Livestock":livestock_page,"Purchasing":purchasing_page,"Cash Drawer":cash_page,"Returns":returns_page,"Employees":employees_page,"Reports":reports_page,"Audit Log":audit_page}
    if n in modern:return modern[n](self)
    return self._v17_page(n)

def load_pos_products_v18(self):
    if not hasattr(self,'pos_products'):return
    with Session() as s: rows=s.query(Product).order_by(Product.name).all()
    self._pos_all_products=rows
    cats=sorted({p.category for p in rows if p.category})
    cur=self.pos_category.currentText() if hasattr(self,'pos_category') else 'All Categories'
    self.pos_category.blockSignals(True);self.pos_category.clear();self.pos_category.addItem('All Categories');self.pos_category.addItems(cats);self.pos_category.setCurrentText(cur if cur in ['All Categories']+cats else 'All Categories');self.pos_category.blockSignals(False)
    self.filter_pos_products()

def filter_pos_products(self,*_):
    if not hasattr(self,'pos_products'):return
    rows=getattr(self,'_pos_all_products',[]);q=self.search.text().strip().lower() if hasattr(self,'search') else '';cat=self.pos_category.currentText() if hasattr(self,'pos_category') else 'All Categories';stock=self.pos_stock.currentText() if hasattr(self,'pos_stock') else 'All Inventory'
    def ok(p):
        text=' '.join([(p.sku or ''),(p.barcode or ''),(p.name or ''),(p.category or '')]).lower()
        if q and q not in text:return False
        if cat!='All Categories' and p.category!=cat:return False
        if stock=='In Stock' and p.quantity<=0:return False
        if stock=='Low Stock' and p.quantity>p.reorder_point:return False
        return True
    rows=[p for p in rows if ok(p)];self.pos_products.setRowCount(len(rows))
    for r,p in enumerate(rows):
        _set_item(self.pos_products,r,0,p.sku,p.id);_set_item(self.pos_products,r,1,p.name,p.id);_set_item(self.pos_products,r,2,p.category);_set_item(self.pos_products,r,3,_money(p.price));_set_item(self.pos_products,r,4,p.quantity)

def pos_add_selected_v18(self,*_):
    pid=_selected_id(self.pos_products,0)
    if pid:self.add_product_to_cart(pid)

def smart_add_cart(self):
    q=self.search.text().strip()
    if not q:return
    with Session() as s:
        exact=s.query(Product).filter((Product.barcode==q)|(Product.sku==q)).first()
        if exact:pid=exact.id
        else:
            matches=s.query(Product).filter(Product.name.ilike(f"%{q}%")).all()
            if len(matches)==1:pid=matches[0].id
            else:
                self.filter_pos_products();return
    self.add_product_to_cart(pid);self.search.clear();self.search.setFocus()

def add_product_to_cart(self,pid):
    with Session() as s:p=s.get(Product,pid)
    if not p:return
    item=self.cart.get(pid,{"p":p,"qty":0});new_qty=item['qty']+1
    if new_qty>p.quantity:QMessageBox.warning(self,'POS','There is not enough inventory available for that quantity.');return
    item['qty']=new_qty;self.cart[pid]=item;self.render_v18()

def render_v18(self):
    if not hasattr(self,'pc'):return
    self.pc.setRowCount(len(self.cart));sub=0;count=0
    for r,(pid,item) in enumerate(self.cart.items()):
        p=item['p'];qty=item['qty'];line=p.price*qty;sub+=line;count+=qty
        _set_item(self.pc,r,0,p.name,pid);_set_item(self.pc,r,1,qty,pid);_set_item(self.pc,r,2,_money(p.price));_set_item(self.pc,r,3,_money(line))
    pct=self.disc.value() if hasattr(self,'disc') else 0
    cid=self.customer.currentData() if hasattr(self,'customer') else None
    with Session() as s:
        settings=retail_settings(s);account=s.query(CustomerAccount).filter_by(customer_id=cid).first() if cid else None;totals=calculate_sale_totals(self.cart,pct,settings,bool(account.tax_exempt) if account else False)
    self.pos_sub.setText(_money(totals.subtotal));self.pos_discount.setText('-'+_money(totals.discount));self.pos_tax.setText(_money(totals.tax));self.total.setText(_money(totals.total));self.cart_count.setText(f"{count} item{'s' if count!=1 else ''}")

def change_cart_qty(self,delta):
    pid=_selected_id(self.pc,0)
    if pid is None:return
    item=self.cart.get(pid)
    if not item:return
    new=max(0,item['qty']+delta)
    if new>item['p'].quantity:QMessageBox.warning(self,'POS','Insufficient inventory.');return
    if new==0:self.cart.pop(pid,None)
    else:item['qty']=new
    self.render_v18()

def remove_cart_item(self):
    pid=_selected_id(self.pc,0)
    if pid is not None:self.cart.pop(pid,None);self.render_v18()

def clear_sale(self):
    if self.cart and QMessageBox.question(self,'Clear Sale','Clear all items from the current sale?')!=QMessageBox.Yes:return
    self.cart.clear();self.disc.setValue(0);self.render_v18()

def hold_sale(self):
    if not self.cart:QMessageBox.information(self,'Hold Sale','The cart is empty.');return
    note,ok=QInputDialog.getText(self,'Hold Sale','Optional note / customer reference:')
    if not ok:return
    with Session() as s:
        h=HeldSale(employee_id=self.e.id,customer_id=self.customer.currentData(),discount_pct=self.disc.value(),note=note.strip());s.add(h);s.flush()
        for pid,item in self.cart.items():s.add(HeldSaleItem(held_sale_id=h.id,product_id=pid,quantity=item['qty']))
        s.add(Audit(employee_id=self.e.id,action='SALE_HOLD',details=f'Held transaction #{h.id}'));s.commit()
    self.cart.clear();self.disc.setValue(0);self.render_v18();self.refresh_v18();QMessageBox.information(self,'Sale Held',f'Transaction #{h.id} is saved and can be recalled later.')

def recall_sale(self):
    with Session() as s:holds=s.query(HeldSale).order_by(HeldSale.created_at.desc()).all()
    if not holds:QMessageBox.information(self,'Recall Sale','There are no held transactions.');return
    labels=[f"#{h.id} • {h.created_at:%m/%d %H:%M} • {h.note or 'No note'}" for h in holds];choice,ok=QInputDialog.getItem(self,'Recall Held Sale','Choose a transaction:',labels,0,False)
    if not ok:return
    hid=holds[labels.index(choice)].id
    with Session() as s:
        h=s.get(HeldSale,hid);items=s.query(HeldSaleItem).filter_by(held_sale_id=hid).all();self.cart={}
        for it in items:
            p=s.get(Product,it.product_id)
            if p:self.cart[p.id]={"p":p,"qty":min(it.quantity,p.quantity)}
        cust=h.customer_id;disc=h.discount_pct
        for it in items:s.delete(it)
        s.delete(h);s.add(Audit(employee_id=self.e.id,action='SALE_RECALL',details=f'Recalled transaction #{hid}'));s.commit()
    if cust:
        idx=self.customer.findData(cust)
        if idx>=0:self.customer.setCurrentIndex(idx)
    self.disc.setValue(disc);self.render_v18();self.refresh_v18()

def checkout_v18(self,method):
    if not self.cart:QMessageBox.information(self,'Checkout','Add at least one item first.');return
    cid=self.customer.currentData() if hasattr(self,'customer') else None
    with Session() as s:
        settings=retail_settings(s);account=s.query(CustomerAccount).filter_by(customer_id=cid).first() if cid else None;totals=calculate_sale_totals(self.cart,self.disc.value(),settings,bool(account.tax_exempt) if account else False)
    sub,discount,tax,total=totals.subtotal,totals.discount,totals.tax,totals.total
    if method is None:
        method,ok=QInputDialog.getItem(self,'Payment','Payment method:',['Check','Store Credit','Other'],0,False)
        if not ok:return
    tendered=total
    if method=='Cash':
        d,outer,form=_dialog_shell(self,'Cash Payment',440);due=QLabel(_money(total));due.setObjectName('bigTotal');cash=QDoubleSpinBox();cash.setRange(0,999999);cash.setDecimals(2);cash.setPrefix('$');cash.setValue(total);change=QLabel('$0.00');form.addRow('Amount Due',due);form.addRow('Cash Tendered',cash);form.addRow('Change Due',change);cash.valueChanged.connect(lambda v:change.setText(_money(max(0,v-total))));okb=_btn('Complete Cash Sale',d.accept,'primary');outer.addLayout(_action_row(okb))
        if d.exec()!=QDialog.Accepted:return
        tendered=cash.value()
        if tendered+1e-6<total:QMessageBox.warning(self,'Payment','Tendered cash is less than the amount due.');return
    else:
        if QMessageBox.question(self,'Confirm Payment',f'Charge {_money(total)} to {method}?')!=QMessageBox.Yes:return
    with Session() as s:
        # Re-check stock in the transaction to prevent overselling after a long-open cart.
        for pid,item in self.cart.items():
            p=s.get(Product,pid)
            if not p or p.quantity<item['qty']:QMessageBox.critical(self,'Checkout',f'Inventory changed for {item["p"].name}. Refresh the sale and try again.');return
        sale=Sale(employee_id=self.e.id,customer_id=self.customer.currentData(),subtotal=sub,discount=discount,tax=tax,total=total,tendered=tendered,change_due=max(0,tendered-total),payment_method=method,status='COMPLETED');s.add(sale);s.flush()
        for pid,item in self.cart.items():
            p=s.get(Product,pid);p.quantity-=item['qty'];s.add(SaleItem(sale_id=sale.id,product_id=pid,quantity=item['qty'],unit_price=p.price,discount=0))
        s.add(Audit(employee_id=self.e.id,action='SALE',details=f'Sale #{sale.id} {_money(total)} via {method}'));s.commit()
    self.make_receipt(sale);change=max(0,tendered-total);self.cart.clear();self.disc.setValue(0);self.render_v18();self.refresh();QMessageBox.information(self,'Sale Complete',f'Sale #{sale.id} completed.\nTotal: {_money(total)}'+(f'\nChange: {_money(change)}' if method=='Cash' else ''))

def add_product_v18(self):
    d,outer,f=_dialog_shell(self,'Add Product');sku=QLineEdit();barcode=QLineEdit();name=QLineEdit();cat=QComboBox();cat.setEditable(True);cost=QDoubleSpinBox();price=QDoubleSpinBox();qty=QSpinBox();reorder=QSpinBox();tax=QCheckBox('Taxable');tax.setChecked(True)
    with Session() as s:cat.addItems(sorted({p.category for p in s.query(Product).all() if p.category}))
    for x in [cost,price]:x.setRange(0,999999);x.setDecimals(2);x.setPrefix('$')
    for x in [qty,reorder]:x.setRange(0,1000000)
    for label,x in [('SKU',sku),('Barcode',barcode),('Product Name',name),('Category',cat),('Cost',cost),('Retail Price',price),('Opening Quantity',qty),('Reorder Point',reorder),('',tax)]:f.addRow(label,x)
    save=_btn('Create Product',d.accept,'primary');outer.addLayout(_action_row(save))
    if d.exec()!=QDialog.Accepted:return
    if not sku.text().strip() or not barcode.text().strip() or not name.text().strip():QMessageBox.warning(self,'Product','SKU, barcode and product name are required.');return
    try:
        with Session() as s:
            p=Product(sku=sku.text().strip(),barcode=barcode.text().strip(),name=name.text().strip(),category=cat.currentText().strip(),cost=cost.value(),price=price.value(),quantity=qty.value(),reorder_point=reorder.value(),taxable=tax.isChecked());s.add(p);s.flush();s.add(Audit(employee_id=self.e.id,action='PRODUCT_CREATE',details=f'Created {p.sku} {p.name}'));s.commit()
    except Exception as ex:QMessageBox.critical(self,'Product',f'Could not create product. SKU and barcode must be unique.\n\n{ex}');return
    self.refresh()

def edit_product(self,*_):
    pid=_selected_id(self.inv,0) if hasattr(self,'inv') else None
    if pid is None:QMessageBox.information(self,'Inventory','Select a product first.');return
    with Session() as s:p=s.get(Product,pid)
    if not p:return
    d,outer,f=_dialog_shell(self,'Edit Product');sku=QLineEdit(p.sku);barcode=QLineEdit(p.barcode);name=QLineEdit(p.name);cat=QLineEdit(p.category);cost=QDoubleSpinBox();price=QDoubleSpinBox();reorder=QSpinBox();tax=QCheckBox('Taxable');tax.setChecked(p.taxable);cost.setRange(0,999999);price.setRange(0,999999);cost.setValue(p.cost);price.setValue(p.price);reorder.setRange(0,1000000);reorder.setValue(p.reorder_point)
    for label,x in [('SKU',sku),('Barcode',barcode),('Product Name',name),('Category',cat),('Cost',cost),('Retail Price',price),('Reorder Point',reorder),('',tax)]:f.addRow(label,x)
    outer.addLayout(_action_row(_btn('Save Changes',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    try:
        with Session() as s:
            x=s.get(Product,pid);x.sku=sku.text().strip();x.barcode=barcode.text().strip();x.name=name.text().strip();x.category=cat.text().strip();x.cost=cost.value();x.price=price.value();x.reorder_point=reorder.value();x.taxable=tax.isChecked();s.add(Audit(employee_id=self.e.id,action='PRODUCT_EDIT',details=f'Updated product #{pid} {x.sku}'));s.commit()
    except Exception as ex:QMessageBox.critical(self,'Inventory',str(ex));return
    self.refresh()

def adjust_stock(self):
    pid=_selected_id(self.inv,0) if hasattr(self,'inv') else None
    if pid is None:QMessageBox.information(self,'Inventory','Select a product first.');return
    with Session() as s:p=s.get(Product,pid)
    d,outer,f=_dialog_shell(self,'Adjust Inventory',470);current=QLabel(f'{p.name} — current quantity: {p.quantity}');outer.insertWidget(1,current);change=QSpinBox();change.setRange(-100000,100000);reason=QComboBox();reason.addItems(['Receiving','Cycle Count Correction','Damage / Loss','Store Use','Manual Correction','Other']);notes=QLineEdit();f.addRow('Quantity Change',change);f.addRow('Reason',reason);f.addRow('Notes',notes);outer.addLayout(_action_row(_btn('Apply Adjustment',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted or change.value()==0:return
    if p.quantity+change.value()<0:QMessageBox.warning(self,'Inventory','This adjustment would make inventory negative.');return
    with Session() as s:
        x=s.get(Product,pid);x.quantity+=change.value();s.add(StockAdjustment(product_id=pid,employee_id=self.e.id,change=change.value(),reason=reason.currentText(),notes=notes.text().strip()));s.add(Audit(employee_id=self.e.id,action='STOCK_ADJUST',details=f'{x.sku}: {change.value():+d} ({reason.currentText()})'));s.commit()
    self.refresh()

def receive_stock_dialog(self):
    if not hasattr(self,'inv'):self.go('Inventory');return
    self.go('Inventory');QMessageBox.information(self,'Receive Stock','Select a product and use Adjust Stock → Receiving. For supplier purchase orders, use Purchasing → Receive PO.')

def filter_inventory_v18(self,*_): self.refresh_v18()

def edit_customer(self,*_):
    cid=_selected_id(self.ct,0) if hasattr(self,'ct') else None
    if cid is None:return
    with Session() as s:c=s.get(Customer,cid)
    d,outer,f=_dialog_shell(self,'Edit Customer');name=QLineEdit(c.name);phone=QLineEdit(c.phone);email=QLineEdit(c.email);notes=QTextEdit(c.notes);notes.setMaximumHeight(100);f.addRow('Name',name);f.addRow('Phone',phone);f.addRow('Email',email);f.addRow('Notes',notes);outer.addLayout(_action_row(_btn('Save Customer',d.accept,'primary')))
    if d.exec()==QDialog.Accepted:
        with Session() as s:x=s.get(Customer,cid);x.name=name.text().strip();x.phone=phone.text().strip();x.email=email.text().strip();x.notes=notes.toPlainText().strip();s.add(Audit(employee_id=self.e.id,action='CUSTOMER_EDIT',details=f'Updated customer #{cid}'));s.commit()
        self.refresh();self.load_pos_customers()

def customer_history(self):
    cid=_selected_id(self.ct,0) if hasattr(self,'ct') else None
    if cid is None:return
    with Session() as s:
        c=s.get(Customer,cid);sales=s.query(Sale).filter_by(customer_id=cid).order_by(Sale.created_at.desc()).all()
    d=QDialog(self);d.setWindowTitle(f'Purchase History — {c.name}');_fit_dialog_to_screen(d,self,700,450);v=QVBoxLayout(d);v.addWidget(QLabel(f'{c.name} • {len(sales)} transaction(s) • {_money(sum(x.total for x in sales))} lifetime sales'));t=self.modern_table(['Sale','Date','Total','Payment','Status']);t.setRowCount(len(sales));
    for r,x in enumerate(sales):
        for col,val in enumerate([f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),_money(x.total),x.payment_method,x.status]):_set_item(t,r,col,val)
    v.addWidget(t);v.addWidget(_btn('Close',d.accept));d.exec()

def add_livestock(self):
    _livestock_dialog(self,None)

def edit_livestock(self,*_):
    r=self.lt.currentRow() if hasattr(self,'lt') else -1
    if r<0:return
    tag=self.lt.item(r,0).text();
    with Session() as s:x=s.query(Livestock).filter_by(tag=tag).first();lid=x.id if x else None
    if lid:_livestock_dialog(self,lid)

def _livestock_dialog(self,lid):
    with Session() as s:x=s.get(Livestock,lid) if lid else None;tanks=[t.name for t in s.query(Tank).order_by(Tank.name).all()]
    d,outer,f=_dialog_shell(self,'Edit Livestock' if x else 'Add Livestock');tag=QLineEdit(x.tag if x else '');name=QLineEdit(x.name if x else '');species=QLineEdit(x.species if x else '');cost=QDoubleSpinBox();price=QDoubleSpinBox();cost.setRange(0,999999);price.setRange(0,999999);cost.setValue(x.cost if x else 0);price.setValue(x.price if x else 0);tank=QComboBox();tank.setEditable(True);tank.addItems(tanks);tank.setCurrentText(x.tank if x else (tanks[0] if tanks else ''));status=QComboBox();status.addItems(['Intake','Quarantine','Available','Display','Hold','Treatment','Sold','Deceased']);status.setCurrentText(x.status if x else 'Intake')
    for label,w in [('Tag / ID',tag),('Common Name',name),('Species',species),('Cost',cost),('Retail Price',price),('Tank / Location',tank),('Status',status)]:f.addRow(label,w)
    outer.addLayout(_action_row(_btn('Save Livestock',d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    try:
        with Session() as s:
            y=s.get(Livestock,lid) if lid else Livestock();y.tag=tag.text().strip();y.name=name.text().strip();y.species=species.text().strip();y.cost=cost.value();y.price=price.value();y.tank=tank.currentText().strip();y.status=status.currentText();s.add(y);s.flush();s.add(Audit(employee_id=self.e.id,action='LIVESTOCK_EDIT' if lid else 'LIVESTOCK_CREATE',details=f'{y.tag} {y.name} status={y.status}'));s.commit()
    except Exception as ex:QMessageBox.critical(self,'Livestock',str(ex));return
    self.refresh()

def change_livestock_status(self):
    r=self.lt.currentRow() if hasattr(self,'lt') else -1
    if r<0:return
    tag=self.lt.item(r,0).text();status,ok=QInputDialog.getItem(self,'Livestock Status','New status:',['Intake','Quarantine','Available','Display','Hold','Treatment','Sold','Deceased'],0,False)
    if ok:
        with Session() as s:x=s.query(Livestock).filter_by(tag=tag).first();x.status=status;s.add(Audit(employee_id=self.e.id,action='LIVESTOCK_STATUS',details=f'{tag} -> {status}'));s.commit()
        self.refresh()

def create_po_v18(self):
    with Session() as s:low=s.query(Product).filter(Product.quantity<=Product.reorder_point).all();suppliers=s.query(Supplier).filter_by(active=True).all()
    if not low:QMessageBox.information(self,'Purchasing','No products are currently at or below the reorder point.');return
    choices=[x.name for x in suppliers]+['Primary Aquarium Supplier']
    supplier,ok=QInputDialog.getItem(self,'Create Purchase Order','Supplier:',choices,0,False)
    if not ok:return
    with Session() as s:
        po=PurchaseOrder(supplier=supplier,status='DRAFT');s.add(po);s.flush()
        for p in low:
            qty=max(1,p.reorder_point*2-p.quantity);s.add(PurchaseItem(po_id=po.id,product_id=p.id,quantity=qty,unit_cost=p.cost));po.total+=qty*p.cost
        s.add(Audit(employee_id=self.e.id,action='PO_CREATE',details=f'PO #{po.id} {supplier} {_money(po.total)}'));s.commit()
    self.refresh();QMessageBox.information(self,'Purchase Order',f'PO #{po.id} created for {_money(po.total)}.')

def set_po_status(self,status):
    poid=_selected_id(self.po_table,0) if hasattr(self,'po_table') else None
    if poid is None:return
    with Session() as s:
        po=s.get(PurchaseOrder,poid)
        if po.status=='RECEIVED':QMessageBox.warning(self,'Purchasing','A received PO cannot be changed.');return
        po.status=status;s.add(Audit(employee_id=self.e.id,action='PO_STATUS',details=f'PO #{poid} -> {status}'));s.commit()
    self.refresh_v18()

def receive_po(self):
    poid=_selected_id(self.po_table,0) if hasattr(self,'po_table') else None
    if poid is None:QMessageBox.information(self,'Purchasing','Select a purchase order first.');return
    with Session() as s:
        po=s.get(PurchaseOrder,poid)
        if not po or po.status=='RECEIVED':QMessageBox.warning(self,'Purchasing','This PO is already received or unavailable.');return
        items=s.query(PurchaseItem).filter_by(po_id=poid).all()
        msg='\n'.join(f"{s.get(Product,i.product_id).name if s.get(Product,i.product_id) else i.product_id}: +{i.quantity}" for i in items)
    if QMessageBox.question(self,'Receive Purchase Order',f'Receive PO #{poid} into inventory?\n\n{msg}')!=QMessageBox.Yes:return
    with Session() as s:
        po=s.get(PurchaseOrder,poid);items=s.query(PurchaseItem).filter_by(po_id=poid).all()
        for i in items:
            p=s.get(Product,i.product_id)
            if p:p.quantity+=i.quantity;s.add(StockAdjustment(product_id=p.id,employee_id=self.e.id,change=i.quantity,reason='Purchase Order Receiving',notes=f'PO #{poid}'))
        po.status='RECEIVED';s.add(Audit(employee_id=self.e.id,action='PO_RECEIVE',details=f'Received PO #{poid}'));s.commit()
    self.refresh();QMessageBox.information(self,'Purchasing',f'PO #{poid} received and inventory updated.')

def open_cash_v18(self):
    with Session() as s:existing=s.query(CashSession).filter_by(status='OPEN').first()
    if existing:QMessageBox.warning(self,'Cash Drawer',f'Drawer session #{existing.id} is already open. Close it before opening another.');return
    self.open_cash()

def view_sale(self,*_):
    sid=_selected_id(self.ret,0) if hasattr(self,'ret') else None
    if sid is None:return
    with Session() as s:
        sale=s.get(Sale,sid);items=s.query(SaleItem).filter_by(sale_id=sid).all();cust=s.get(Customer,sale.customer_id) if sale and sale.customer_id else None
        rows=[]
        for it in items:
            p=s.get(Product,it.product_id);rows.append((p.name if p else f'Product #{it.product_id}',it.quantity,it.unit_price,it.quantity*it.unit_price))
    d=QDialog(self);d.setWindowTitle(f'Sale #{sid}');_fit_dialog_to_screen(d,self,720,500);v=QVBoxLayout(d);v.addWidget(QLabel(f"Sale #{sid} • {sale.created_at:%Y-%m-%d %H:%M} • {cust.name if cust else 'Walk-In'} • {sale.status}"));t=self.modern_table(['Item','Qty','Unit','Line Total']);t.setRowCount(len(rows));
    for r,row in enumerate(rows):
        for c,val in enumerate([row[0],row[1],_money(row[2]),_money(row[3])]):_set_item(t,r,c,val)
    v.addWidget(t);v.addWidget(QLabel(f'Subtotal: {_money(sale.subtotal)}   Discount: {_money(sale.discount)}   Tax: {_money(sale.tax)}   TOTAL: {_money(sale.total)}'));v.addWidget(_btn('Close',d.accept));d.exec()

def refund_v18(self):
    sid=_selected_id(self.ret,0) if hasattr(self,'ret') else None
    if sid is None:return
    with Session() as s:sale=s.get(Sale,sid)
    if not sale or sale.status=='REFUNDED':QMessageBox.warning(self,'Returns','That sale is already refunded or unavailable.');return
    reason,ok=QInputDialog.getText(self,'Refund Sale',f'Reason for refund of sale #{sid}:',text='Customer return')
    if not ok or not reason.strip():return
    if QMessageBox.question(self,'Confirm Refund',f'Refund the full sale amount of {_money(sale.total)} and return all items to inventory?')!=QMessageBox.Yes:return
    with Session() as s:
        sale=s.get(Sale,sid);s.add(Return(sale_id=sid,amount=sale.total,reason=reason.strip()));sale.status='REFUNDED'
        for item in s.query(SaleItem).filter_by(sale_id=sid).all():
            p=s.get(Product,item.product_id)
            if p:p.quantity+=item.quantity;s.add(StockAdjustment(product_id=p.id,employee_id=self.e.id,change=item.quantity,reason='Customer Return',notes=f'Sale #{sid}'))
        s.add(Audit(employee_id=self.e.id,action='REFUND',details=f'Sale #{sid} {_money(sale.total)}: {reason.strip()}'));s.commit()
    self.refresh();QMessageBox.information(self,'Returns',f'Sale #{sid} refunded and stock restored.')

def report_start(self):
    p=self.report_period.currentText() if hasattr(self,'report_period') else 'Today';now=datetime.now()
    if p=='Today':return now.replace(hour=0,minute=0,second=0,microsecond=0)
    if p=='Last 7 Days':return now-timedelta(days=7)
    if p=='Last 30 Days':return now-timedelta(days=30)
    return datetime(2000,1,1)

def export_report_csv(self):
    path,_=QFileDialog.getSaveFileName(self,'Export Sales Report',f'DPN_Aqua_Labs_Sales_{datetime.now():%Y%m%d}.csv','CSV Files (*.csv)')
    if not path:return
    with Session() as s:sales=s.query(Sale).filter(Sale.created_at>=report_start(self)).order_by(Sale.created_at).all()
    with open(path,'w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['Sale','Date','Payment','Subtotal','Discount','Tax','Total','Status']);
        for x in sales:w.writerow([x.id,x.created_at.isoformat(sep=' ',timespec='minutes'),x.payment_method,x.subtotal,x.discount,x.tax,x.total,x.status])
    QMessageBox.information(self,'Reports',f'CSV exported to:\n{path}')

def export_report_pdf(self):
    path,_=QFileDialog.getSaveFileName(self,'Export Sales Report',f'DPN_Aqua_Labs_Sales_{datetime.now():%Y%m%d}.pdf','PDF Files (*.pdf)')
    if not path:return
    with Session() as s:sales=s.query(Sale).filter(Sale.created_at>=report_start(self)).order_by(Sale.created_at).all()
    c=canvas.Canvas(path,pagesize=letter);y=760;c.setFont('Helvetica-Bold',18);c.drawString(45,y,'DPN AQUA LABS — SALES REPORT');y-=25;c.setFont('Helvetica',10);c.drawString(45,y,f'Period: {self.report_period.currentText()} • Generated {datetime.now():%Y-%m-%d %H:%M}');y-=28
    for x in sales:
        if y<70:c.showPage();y=760
        c.drawString(45,y,f'#{x.id}  {x.created_at:%Y-%m-%d %H:%M}  {x.payment_method}  {x.status}');c.drawRightString(555,y,_money(x.total));y-=16
    y-=8;c.setFont('Helvetica-Bold',12);c.drawString(45,y,f'Total completed revenue: {_money(sum(x.total for x in sales if x.status=="COMPLETED"))}');c.save();QMessageBox.information(self,'Reports',f'PDF exported to:\n{path}')

def refresh_v18(self,*_):
    # Start with the established v1.7 refresh for aquarium/control widgets and
    # compatible retail tables, then enrich the new workspaces.
    try:self._v17_refresh()
    except Exception as ex:
        # Do not hide startup failures, but isolate optional modern page refreshes.
        print('Base refresh warning:',ex)
    with Session() as s:
        products=s.query(Product).all()
        if hasattr(self,'inv'):
            q=self.inv_search.text().strip().lower() if hasattr(self,'inv_search') else '';cat=self.inv_cat.currentText() if hasattr(self,'inv_cat') else 'All Categories';cats=sorted({p.category for p in products if p.category});cur=cat;self.inv_cat.blockSignals(True);self.inv_cat.clear();self.inv_cat.addItem('All Categories');self.inv_cat.addItems(cats);self.inv_cat.setCurrentText(cur if cur in ['All Categories']+cats else 'All Categories');self.inv_cat.blockSignals(False)
            rows=[p for p in products if (not q or q in ' '.join([p.sku or '',p.barcode or '',p.name or '',p.category or '']).lower()) and (cat=='All Categories' or p.category==cat)];self.inv.setRowCount(len(rows))
            for r,p in enumerate(rows):
                margin=((p.price-p.cost)/p.price*100) if p.price else 0;status='OUT' if p.quantity<=0 else ('LOW' if p.quantity<=p.reorder_point else 'OK');vals=[p.sku,p.barcode,p.name,p.category,_money(p.cost),_money(p.price),f'{margin:.1f}%',p.quantity,p.reorder_point,status]
                for c,val in enumerate(vals):_set_item(self.inv,r,c,val,p.id if c in (0,1,2) else None)
            if hasattr(self,'inv_skus'):self.inv_skus.setText(str(len(products)));self.inv_units.setText(str(sum(p.quantity for p in products)));self.inv_retail.setText(_money(sum(p.price*p.quantity for p in products)));self.inv_low.setText(str(sum(p.quantity<=p.reorder_point for p in products)))
        if hasattr(self,'lt') and hasattr(self,'live_search'):
            rows=s.query(Livestock).all();q=self.live_search.text().strip().lower();rows=[x for x in rows if not q or q in ' '.join([x.tag or '',x.name or '',x.species or '',x.tank or '',x.status or '']).lower()];self.lt.setRowCount(len(rows))
            for r,x in enumerate(rows):
                for c,val in enumerate([x.tag,x.name,x.species,_money(x.cost),_money(x.price),x.tank,x.status]):_set_item(self.lt,r,c,val)
        if hasattr(self,'po_table'):
            q=self.po_supplier_filter.text().strip().lower() if hasattr(self,'po_supplier_filter') else '';rows=s.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).all();rows=[x for x in rows if not q or q in f'{x.id} {x.supplier} {x.status}'.lower()];self.po_table.setRowCount(len(rows))
            for r,x in enumerate(rows):
                cnt=s.query(PurchaseItem).filter_by(po_id=x.id).count();vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d'),x.supplier,x.status,_money(x.total),cnt]
                for c,val in enumerate(vals):_set_item(self.po_table,r,c,val,x.id if c==0 else None)
            if hasattr(self,'po_open'):self.po_open.setText(str(s.query(PurchaseOrder).filter(PurchaseOrder.status.in_(['DRAFT','ORDERED'])).count()))
        if hasattr(self,'cash_sessions'):
            rows=s.query(CashSession).order_by(CashSession.id.desc()).limit(50).all();self.cash_sessions.setRowCount(len(rows))
            for r,x in enumerate(rows):
                vals=[f'#{x.id}',x.opened_at.strftime('%Y-%m-%d %H:%M'),x.closed_at.strftime('%Y-%m-%d %H:%M') if x.closed_at else '—',_money(x.opening),_money(x.expected),_money(x.closing),_money(x.variance),x.status]
                for c,val in enumerate(vals):_set_item(self.cash_sessions,r,c,val,x.id if c==0 else None)
        if hasattr(self,'ret') and self.ret.columnCount()>=7:
            rows=s.query(Sale).order_by(Sale.id.desc()).limit(250).all();q=self.return_search.text().strip().lower() if hasattr(self,'return_search') else '';rows=[x for x in rows if not q or q in f'{x.id} {x.payment_method} {x.status}'.lower()];self.ret.setRowCount(len(rows))
            for r,x in enumerate(rows):
                cust=s.get(Customer,x.customer_id).name if x.customer_id and s.get(Customer,x.customer_id) else 'Walk-In';emp=s.get(Employee,x.employee_id).name if x.employee_id and s.get(Employee,x.employee_id) else '—';vals=[f'#{x.id}',x.created_at.strftime('%Y-%m-%d %H:%M'),cust,_money(x.total),x.payment_method,x.status,emp]
                for c,val in enumerate(vals):_set_item(self.ret,r,c,val,x.id if c==0 else None)
        if hasattr(self,'emp_active'):
            emps=s.query(Employee).all();self.emp_active.setText(str(sum(x.active for x in emps)));self.emp_admin.setText(str(sum(x.role=='Admin' and x.active for x in emps)));self.emp_disabled.setText(str(sum(not x.active for x in emps)))
        if hasattr(self,'et') and self.et.columnCount()>=6:
            rows=s.query(Employee).all();q=self.employee_search.text().strip().lower() if hasattr(self,'employee_search') else '';rows=[x for x in rows if not q or q in f'{x.username} {x.name} {x.role}'.lower()];self.et.setRowCount(len(rows))
            scope={'Admin':'Full system','Manager':'Store operations','Cashier':'Front counter'}
            for r,x in enumerate(rows):
                vals=[x.id,x.username,x.name,x.role,'ACTIVE' if x.active else 'DISABLED',scope.get(x.role,'Custom')]
                for c,val in enumerate(vals):_set_item(self.et,r,c,val,x.id if c==0 else None)
        if hasattr(self,'held_badge'):self.held_badge.setText(f"{s.query(HeldSale).count()} held")
        if hasattr(self,'report_period'):
            start=report_start(self);sales=s.query(Sale).filter(Sale.created_at>=start,Sale.status=='COMPLETED').all();gross=sum(x.total for x in sales);self.rep_sales.setText(_money(gross));self.rep_tx.setText(str(len(sales)));self.rep_avg.setText(_money(gross/len(sales) if sales else 0));self.rep_inv.setText(_money(sum(p.price*p.quantity for p in products)))
            mix={}
            for x in sales:mix.setdefault(x.payment_method,[0,0]);mix[x.payment_method][0]+=1;mix[x.payment_method][1]+=x.total
            self.payment_mix.setRowCount(len(mix))
            for r,(name,(count,revenue)) in enumerate(sorted(mix.items())):
                for c,val in enumerate([name,count,_money(revenue)]):_set_item(self.payment_mix,r,c,val)
            stats={}
            for sale in sales:
                for it in s.query(SaleItem).filter_by(sale_id=sale.id).all():
                    p=s.get(Product,it.product_id);name=p.name if p else f'Product #{it.product_id}';stats.setdefault(name,[0,0]);stats[name][0]+=it.quantity;stats[name][1]+=it.quantity*it.unit_price
            top=sorted(stats.items(),key=lambda kv:kv[1][0],reverse=True)[:20];self.top_products.setRowCount(len(top))
            for r,(name,(units,rev)) in enumerate(top):
                for c,val in enumerate([name,units,_money(rev)]):_set_item(self.top_products,r,c,val)
            self.report.setText(f"Selected period: {self.report_period.currentText()} • Completed revenue {_money(gross)} • {len(sales)} transaction(s)")
        if hasattr(self,'audit') and hasattr(self,'audit_search'):
            rows=s.query(Audit).order_by(Audit.id.desc()).limit(1000).all();q=self.audit_search.text().strip().lower();act=self.audit_action.currentText();rows=[x for x in rows if (not q or q in f'{x.action} {x.details}'.lower()) and (act=='All Actions' or x.action==act)][:300];self.audit.setRowCount(len(rows))
            for r,x in enumerate(rows):
                emp=s.get(Employee,x.employee_id).name if x.employee_id and s.get(Employee,x.employee_id) else 'System';vals=[x.created_at.strftime('%Y-%m-%d %H:%M:%S'),x.action,x.details,emp]
                for c,val in enumerate(vals):_set_item(self.audit,r,c,val)

def apply_modern_ui(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and EXTRA_STYLE not in mod.STYLE:mod.STYLE += EXTRA_STYLE
    Main._v17_page=Main.page;Main._v17_refresh=Main.refresh
    Main.page=page;Main.dashboard=dashboard;Main.pos=pos
    Main.load_pos_products_v18=load_pos_products_v18;Main.load_pos_products=load_pos_products_v18;Main.filter_pos_products=filter_pos_products;Main.pos_add_selected_v18=pos_add_selected_v18;Main.smart_add_cart=smart_add_cart;Main.add_product_to_cart=add_product_to_cart;Main.render_v18=render_v18;Main.change_cart_qty=change_cart_qty;Main.remove_cart_item=remove_cart_item;Main.clear_sale=clear_sale;Main.hold_sale=hold_sale;Main.recall_sale=recall_sale;Main.checkout_v18=checkout_v18
    Main.add_product_v18=add_product_v18;Main.add_product=add_product_v18;Main.edit_product=edit_product;Main.adjust_stock=adjust_stock;Main.receive_stock_dialog=receive_stock_dialog;Main.filter_inventory_v18=filter_inventory_v18
    Main.edit_customer=edit_customer;Main.customer_history=customer_history;Main.add_livestock=add_livestock;Main.edit_livestock=edit_livestock;Main.change_livestock_status=change_livestock_status
    Main.create_po_v18=create_po_v18;Main.set_po_status=set_po_status;Main.receive_po=receive_po;Main.open_cash_v18=open_cash_v18;Main.view_sale=view_sale;Main.refund_v18=refund_v18
    Main.export_report_csv=export_report_csv;Main.export_report_pdf=export_report_pdf;Main.refresh_v18=refresh_v18;Main.refresh=refresh_v18
