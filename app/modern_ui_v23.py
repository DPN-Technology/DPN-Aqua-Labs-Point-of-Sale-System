"""DPN Aqua Labs retail merchandising and customer-experience layer.

Provides the production barcode-first Register, richer product merchandising
data, Customer 360 CRM, aquarium profiles, and interaction history.
"""
from __future__ import annotations
import logging
import sys, shutil, uuid
from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QShortcut, QKeySequence
from .db import *
from .modern_ui import _money, _set_item, _selected_id, _fit_dialog_to_screen, _dialog_shell
from .retail_hardware import normalize_barcode, scanner_status, payment_status


_LOG = logging.getLogger(__name__)
V23_STYLE = r'''
/* v2.3 premium retail workspace */
QMainWindow { background:#07080C; }
QWidget { font-family:"Segoe UI Variable","Segoe UI"; }
QFrame#v23Hero { background:#12101A; border:1px solid #372B4D; border-radius:10px; }
QFrame#v23Toolbar { background:#0D0F15; border:1px solid #272A34; border-radius:8px; }
QFrame#v23Inspector { background:#0C0E14; border:1px solid #292D39; border-radius:8px; }
QFrame#v23CustomerHero { background:#101421; border:1px solid #29334A; border-radius:8px; }
QFrame#v23Total { background:#181027; border:1px solid #563D80; border-radius:8px; }
QLabel#v23Price { font-size:22px; font-weight:900; color:#E9DDFF; }
QLabel#v23TotalValue { font-size:32px; font-weight:950; color:#D9C3FF; }
QLabel#v23Title { font-size:20px; font-weight:900; color:#F4F0FF; }
QLabel#v23Avatar { background:#201832; border:1px solid #513A74; border-radius:26px; min-width:52px; min-height:52px; max-width:52px; max-height:52px; font-size:18px; font-weight:900; color:#EADFFF; }
QLabel#v23Image { background:#080A0F; border:1px solid #292D38; border-radius:13px; }
QLabel#v23Badge { background:#21182F; border:1px solid #493663; border-radius:10px; padding:4px 9px; color:#D9C7F7; font-weight:800; }
QLabel#v23Good { background:#0D2318; border:1px solid #24543A; border-radius:10px; padding:4px 9px; color:#9BE7B1; font-weight:800; }
QLabel#v23Warn { background:#2A1D0C; border:1px solid #654516; border-radius:10px; padding:4px 9px; color:#FFD37A; font-weight:800; }
QListWidget#customerList { background:#090B11; border:1px solid #262A34; border-radius:13px; padding:6px; }
QListWidget#customerList::item { padding:11px 9px; margin:2px; border-radius:9px; }
QListWidget#customerList::item:selected { background:#251C35; color:#FFF; }
QLineEdit#v23Search { min-height:42px; font-size:14px; padding-left:13px; border-radius:11px; }
QPushButton#v23Primary { min-height:42px; background:#8B5CF6; color:white; border:none; border-radius:10px; font-weight:900; padding:0 16px; }
QPushButton#v23Primary:hover { background:#9D72FF; }
QPushButton#v23TileAction { min-height:38px; border-radius:10px; font-weight:800; }
QPushButton#v23Pay { min-height:66px; font-size:15px; font-weight:900; border-radius:12px; }
QPushButton#v23PayPrimary { min-height:66px; font-size:15px; font-weight:900; border-radius:12px; background:#8B5CF6; color:#FFF; border:none; }
    QFrame#v2109Hardware { background:#0A1115; border:1px solid #263842; border-radius:13px; }
    QFrame#v2109Scan { background:#11101A; border:1px solid #4B3765; border-radius:16px; }
    QLineEdit#v2109Scanner { min-height:44px; max-height:44px; font-size:16px; font-weight:800; padding:0 12px; border:2px solid #6D4D95; border-radius:8px; }
    QLabel#v2109Hint { color:#A7B0C0; font-size:12px; }
    QTableWidget#v2109ProductTable { font-size:13px; }
    QTableWidget#v2109Cart { font-size:14px; }
QTabWidget::pane { border:1px solid #292D38; border-radius:11px; background:#0A0C12; }
QTabBar::tab { min-height:36px; padding:0 15px; }
'''

IMG_DIR = APP_DATA / "product_images"
IMG_DIR.mkdir(parents=True, exist_ok=True)


def _profile(s, pid):
    p=s.query(ProductProfile).filter_by(product_id=pid).first()
    if not p:
        p=ProductProfile(product_id=pid); s.add(p); s.flush()
    return p


def _customer_profile(s, cid):
    p=s.query(CustomerProfile).filter_by(customer_id=cid).first()
    if not p:
        p=CustomerProfile(customer_id=cid); s.add(p); s.flush()
    return p


def _product_pixmap(product_id, profile=None):
    # v2.6: prefer the database-backed image so every store terminal sees it.
    try:
        with Session() as s:
            asset=s.query(ProductAsset).filter_by(product_id=product_id).first()
            if asset and asset.image_data:
                pm=QPixmap(); pm.loadFromData(bytes(asset.image_data))
                if not pm.isNull(): return pm
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    if profile and profile.image_path and Path(profile.image_path).exists():
        pm=QPixmap(profile.image_path)
        if not pm.isNull(): return pm
    return QPixmap()

def _initials(name):
    bits=[x for x in (name or "?").split() if x]
    return "".join(x[0].upper() for x in bits[:2]) or "?"


def page_shell_v23(self,title,subtitle="",actions=None):
    outer=QWidget(); root=QVBoxLayout(outer); root.setContentsMargins(10,8,10,8); root.setSpacing(7)
    hero=QFrame(); hero.setObjectName("v23Hero"); h=QHBoxLayout(hero); h.setContentsMargins(12,7,12,7); h.setSpacing(10)
    copy=QVBoxLayout(); ey=QLabel("DPN AQUA LABS  •  RETAIL OS"); ey.setObjectName("eyebrow"); copy.addWidget(ey)
    t=QLabel(title); t.setObjectName("v23Title"); copy.addWidget(t)
    if subtitle:
        s=QLabel(subtitle); s.setObjectName("subtitle"); s.setWordWrap(True); copy.addWidget(s)
    h.addLayout(copy,1)
    for text,slot,kind in actions or []:
        b=QPushButton(text); b.setObjectName("v23Primary" if kind=="primary" else ("danger" if kind=="danger" else "secondary")); b.clicked.connect(slot); h.addWidget(b)
    root.addWidget(hero)
    return outer,root


def dashboard_v23(self):
    w,l=self.page_shell("Overview","Live store condition, sales activity and operational work")

    hero=QFrame();hero.setObjectName("v23Toolbar");hv=QHBoxLayout(hero);hv.setContentsMargins(12,8,12,8);hv.setSpacing(10)
    role_title=f"{self.e.role}  •  {self.e.name}";role=QLabel(role_title);role.setStyleSheet("font-size:16px;font-weight:900");hv.addWidget(role);hv.addStretch()
    self.v19_business_state=QLabel("CHECKING STORE STATUS")
    self.v19_business_state.setObjectName("v23Badge");hv.addWidget(self.v19_business_state)
    for text,slot,kind in [("New Sale",lambda:self.go("POS"),"v23Primary"),("Receive Stock",lambda:self.go("Purchasing"),"secondary")]:
        b=QPushButton(text);b.setObjectName(kind);b.clicked.connect(slot);hv.addWidget(b)
    l.addWidget(hero)

    cards=QGridLayout();cards.setContentsMargins(0,0,0,0);cards.setSpacing(8)
    for c,(title,value,caption,accent) in enumerate([
        ("Today's Revenue","$0.00","Completed sales",True),("Avg Ticket","$0.00","Today",False),
        ("Units On Hand","0","Retail inventory",False),("Low Stock","0","Needs replenishment",False),
        ("Open Orders","0","Customer commitments",False),("Open Alerts","0","Store + aquarium",False)]):
        card=QFrame();card.setObjectName("v23Inspector");cv=QVBoxLayout(card);cv.setContentsMargins(12,8,12,8);cv.setSpacing(2)
        title_label=QLabel(title.upper());title_label.setObjectName("eyebrow");cv.addWidget(title_label)
        value_label=QLabel(value);value_label.setStyleSheet("font-size:24px;font-weight:950;color:#D9C3FF" if accent else "font-size:24px;font-weight:950;color:#F4F0FF");cv.addWidget(value_label)
        caption_label=QLabel(caption);caption_label.setObjectName("subtitle");cv.addWidget(caption_label)
        cards.addWidget(card,c//6,c%6)
        if c==0:self.m1=value_label
        elif c==1:self.v19_avg_ticket=value_label
        elif c==2:self.m2=value_label
        elif c==3:self.m3=value_label
        elif c==4:self.v19_open_orders=value_label
        elif c==5:self.m4=value_label
    l.addLayout(cards)

    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    left,lv=self.panel("Priority Work Queue","Open work that needs attention")
    self.v19_tasks=self.modern_table(["Priority","Area","Task","Status"]);lv.addWidget(self.v19_tasks,1);self.v19_tasks.doubleClicked.connect(lambda *_:self._v20_open_task());split.addWidget(left)
    right,rv=self.panel("Recent Store Activity","Sales and customer orders, newest first")
    self.recent_sales=self.modern_table(["Activity","Time","Customer","Status","Total"]);rv.addWidget(self.recent_sales,1);split.addWidget(right)
    split.setSizes([520,760]);l.addWidget(split,1)

    facility,lv=self.panel("Aquarium Life-Support","Current facility status")
    bar=QHBoxLayout();self.health=QLabel("FACILITY STATUS: CHECKING");self.health.setObjectName("v23Badge");bar.addWidget(self.health);bar.addStretch()
    bar.addWidget(_button("Tank Control",lambda:self.go("Tank Control"))) if False else None
    tank=QPushButton("Tank Control");tank.setObjectName("secondary");tank.clicked.connect(lambda:self.go("Tank Control"));bar.addWidget(tank)
    lv.addLayout(bar)
    l.addWidget(facility)
    facility.setMaximumHeight(96)
    return w


def pos_v23(self):
    w,l=self.page_shell("Register","Scan, browse and complete a sale")

    bar=QFrame();bar.setObjectName("v23Toolbar");bh=QHBoxLayout(bar);bh.setContentsMargins(8,5,8,5);bh.setSpacing(6)
    self.v19_drawer_badge=QLabel("DRAWER: CHECKING");self.v19_drawer_badge.setObjectName("v23Badge");bh.addWidget(self.v19_drawer_badge)
    op=QLabel(f"{self.e.name}  •  {self.e.role}");op.setObjectName("v23Badge");bh.addWidget(op);self.held_badge=QLabel("0 HELD");self.held_badge.setObjectName("v23Badge");bh.addWidget(self.held_badge);bh.addStretch()
    for txt,slot,obj in [("Recall",self.recall_sale,"secondary"),("Hold",self.hold_sale,"secondary"),("Clear",self.clear_sale,"danger")]:
        b=QPushButton(txt);b.setObjectName(obj);b.clicked.connect(slot);bh.addWidget(b)
    l.addWidget(bar)

    hw=QFrame();hw.setObjectName("v2109Hardware");hh=QHBoxLayout(hw);hh.setContentsMargins(8,4,8,4);hh.setSpacing(6)
    st,sok=scanner_status(self.config);self.v2109_scanner_status=QLabel(st);self.v2109_scanner_status.setObjectName("v23Good" if sok else "v23Warn");hh.addWidget(self.v2109_scanner_status)
    pt,pok=payment_status(self.config);self.v2109_payment_status=QLabel(pt);self.v2109_payment_status.setObjectName("v23Good" if pok else "v23Warn");hh.addWidget(self.v2109_payment_status);hh.addStretch()
    setup=QPushButton("Hardware Setup");setup.setObjectName("secondary");setup.clicked.connect(self.edit_retail_hardware_settings);hh.addWidget(setup)
    diagnostics=QPushButton("Diagnostics");diagnostics.setObjectName("secondary");diagnostics.clicked.connect(self.open_hardware_diagnostics);hh.addWidget(diagnostics)
    l.addWidget(hw)

    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False);split.setHandleWidth(6)

    left=QWidget();lv=QVBoxLayout(left);lv.setContentsMargins(0,0,0,0);lv.setSpacing(6)
    scanbox=QFrame();scanbox.setObjectName("v2109Scan");sv=QVBoxLayout(scanbox);sv.setContentsMargins(8,5,8,5);sv.setSpacing(4)
    sh=QHBoxLayout();title=QLabel("SCAN OR SEARCH");title.setObjectName("eyebrow");sh.addWidget(title);sh.addStretch();shortcut=QLabel("F6 Scan  •  F9 Cash  •  F10 Card");shortcut.setObjectName("subtitle");sh.addWidget(shortcut);sv.addLayout(sh)
    sr=QHBoxLayout();self.search=QLineEdit();self.search.setObjectName("v2109Scanner");self.search.setPlaceholderText("Scan barcode, SKU or product name");self.search.returnPressed.connect(self.register_scan_or_search);self._v2109_search_timer=QTimer(w);self._v2109_search_timer.setSingleShot(True);self._v2109_search_timer.setInterval(180);self._v2109_search_timer.timeout.connect(self.refresh_v23_products);self.search.textChanged.connect(lambda *_:self._v2109_search_timer.start());sr.addWidget(self.search,1)
    add=QPushButton("ADD");add.setObjectName("v23Primary");add.setMinimumWidth(72);add.clicked.connect(self.v23_add_selected);sr.addWidget(add);sv.addLayout(sr)
    self.v2109_scan_feedback=QLabel("Keyboard scanner ready");self.v2109_scan_feedback.setObjectName("v2109Hint");sv.addWidget(self.v2109_scan_feedback);lv.addWidget(scanbox)

    fr=QHBoxLayout();self.pos_category=QComboBox();self.pos_category.addItem("All Categories");self.pos_category.currentTextChanged.connect(self.refresh_v23_products);fr.addWidget(self.pos_category,1);self.pos_stock=QComboBox();self.pos_stock.addItems(["All Inventory","In Stock","Low Stock","Out of Stock","Featured"]);self.pos_stock.currentTextChanged.connect(self.refresh_v23_products);fr.addWidget(self.pos_stock,1);self.v23_product_count=QLabel("0 products");self.v23_product_count.setObjectName("subtitle");fr.addWidget(self.v23_product_count);lv.addLayout(fr)

    self.v23_product_table=self.modern_table(["SKU","Product","Category","Price","On Hand","Barcode"]);self.v23_product_table.setObjectName("v2109ProductTable");self.v23_product_table.doubleClicked.connect(lambda *_:self.v23_add_selected());self.v23_product_table.itemSelectionChanged.connect(self.v23_show_product);self.pos_products=self.v23_product_table;lv.addWidget(self.v23_product_table,1)

    detail=QFrame();detail.setObjectName("v23Inspector");detail.setMaximumHeight(76);dv=QHBoxLayout(detail);dv.setContentsMargins(7,5,7,5);dv.setSpacing(8)
    self.v23_product_image=QLabel();self.v23_product_image.setObjectName("v23Image");self.v23_product_image.setAlignment(Qt.AlignCenter);self.v23_product_image.setFixedSize(58,58);dv.addWidget(self.v23_product_image)
    dc=QVBoxLayout();dc.setSpacing(1);self.v23_product_name=QLabel("Select a product");self.v23_product_name.setObjectName("v23Title");dc.addWidget(self.v23_product_name);self.v23_product_brand=QLabel("Product details");self.v23_product_brand.setObjectName("subtitle");dc.addWidget(self.v23_product_brand);self.v23_product_desc=QLabel("");self.v23_product_desc.setObjectName("subtitle");self.v23_product_desc.setWordWrap(True);dc.addWidget(self.v23_product_desc);dv.addLayout(dc,1)
    self.v23_product_price=QLabel("$0.00");self.v23_product_price.setObjectName("v23Price");dv.addWidget(self.v23_product_price);self.v23_product_stock=QLabel("—");self.v23_product_stock.setObjectName("v23Badge");dv.addWidget(self.v23_product_stock)
    edit=QPushButton("Edit");edit.setObjectName("secondary");edit.clicked.connect(self.v23_edit_selected_product);dv.addWidget(edit);lv.addWidget(detail)
    split.addWidget(left)

    sale=QFrame();sale.setObjectName("v23Inspector");cv=QVBoxLayout(sale);cv.setContentsMargins(8,8,8,8);cv.setSpacing(6)
    cr=QFrame();cr.setObjectName("v23CustomerHero");crow=QHBoxLayout(cr);crow.setContentsMargins(7,5,7,5);self.v23_customer_avatar=QLabel("WI");self.v23_customer_avatar.setObjectName("v23Avatar");self.v23_customer_avatar.setAlignment(Qt.AlignCenter);self.v23_customer_avatar.setFixedSize(34,34);crow.addWidget(self.v23_customer_avatar);cc=QVBoxLayout();cc.setSpacing(1);self.customer=QComboBox();self.customer.currentIndexChanged.connect(self.v23_customer_changed);cc.addWidget(self.customer);self.v19_customer_summary=QLabel("Walk-in customer");self.v19_customer_summary.setObjectName("subtitle");self.v19_customer_summary.setWordWrap(True);cc.addWidget(self.v19_customer_summary);crow.addLayout(cc,1);newc=QPushButton("＋");newc.setMaximumWidth(38);newc.setToolTip("Create customer");newc.clicked.connect(self.add_customer);crow.addWidget(newc);cv.addWidget(cr)

    self.pc=self.modern_table(["Item","Qty","Price","Line Total"]);self.pc.setObjectName("v2109Cart");self.pc.setMinimumHeight(0);self.pc.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding);cv.addWidget(self.pc,1)
    qr=QHBoxLayout();qr.setContentsMargins(0,0,0,0)
    for txt,slot,obj in [("− Qty",lambda:self.change_cart_qty(-1),"secondary"),("+ Qty",lambda:self.change_cart_qty(1),"secondary"),("Remove",self.remove_cart_item,"danger")]:
        b=QPushButton(txt);b.setObjectName(obj);b.clicked.connect(slot);qr.addWidget(b)
    qr.addStretch();self.cart_count=QLabel("0 items");self.cart_count.setObjectName("v23Badge");qr.addWidget(self.cart_count);cv.addLayout(qr)

    totalbox=QFrame();totalbox.setObjectName("v23Total");tv=QVBoxLayout(totalbox);tv.setContentsMargins(8,5,8,5);tv.setSpacing(2)
    dr=QHBoxLayout();dr.addWidget(QLabel("Discount"));self.disc=QDoubleSpinBox();self.disc.setRange(0,100);self.disc.setSuffix("%");self.disc.setMaximumWidth(95);self.disc.valueChanged.connect(self.render_v19);dr.addWidget(self.disc);dr.addStretch();tv.addLayout(dr)
    gr=QGridLayout();gr.setVerticalSpacing(1);gr.setHorizontalSpacing(8);gr.addWidget(QLabel("Subtotal"),0,0);self.pos_sub=QLabel("$0.00");gr.addWidget(self.pos_sub,0,1,Qt.AlignRight);gr.addWidget(QLabel("Discount"),1,0);self.pos_discount=QLabel("$0.00");gr.addWidget(self.pos_discount,1,1,Qt.AlignRight);gr.addWidget(QLabel("Tax"),2,0);self.pos_tax=QLabel("$0.00");gr.addWidget(self.pos_tax,2,1,Qt.AlignRight);gr.addWidget(QLabel("TOTAL"),3,0);self.total=QLabel("$0.00");self.total.setObjectName("v23TotalValue");gr.addWidget(self.total,3,1,Qt.AlignRight);tv.addLayout(gr);cv.addWidget(totalbox)

    pay=QGridLayout();pay.setSpacing(5)
    for i,(txt,method) in enumerate([("CASH","Cash"),("CARD TERMINAL","Card"),("STORE CREDIT","Store Credit"),("GIFT / OTHER",None)]):
        b=QPushButton(txt);b.setObjectName("v23PayPrimary" if i==0 else "v23Pay");b.setMinimumHeight(42);b.clicked.connect(lambda checked=False,m=method:self.checkout_v19(m));pay.addWidget(b,i//2,i%2)
    cv.addLayout(pay)
    split.addWidget(sale);split.setSizes([650,430]);l.addWidget(split,1)

    self._v2109_scan_shortcut=QShortcut(QKeySequence("F6"),w);self._v2109_scan_shortcut.activated.connect(lambda:self.search.setFocus())
    self._v2109_cash_shortcut=QShortcut(QKeySequence("F9"),w);self._v2109_cash_shortcut.activated.connect(lambda:self.checkout_v19("Cash"))
    self._v2109_card_shortcut=QShortcut(QKeySequence("F10"),w);self._v2109_card_shortcut.activated.connect(lambda:self.checkout_v19("Card"))
    self.search.setFocus();return w


def register_scan_or_search(self):
    try:self._v2109_search_timer.stop()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    q=normalize_barcode(self.search.text())
    if not q:return
    with Session() as s:
        exact=s.query(Product).filter((Product.barcode==q)|(Product.sku==q)).first()
    if exact:
        self.add_product_to_cart(exact.id);self.search.clear();self.search.setFocus();self.v2109_scan_feedback.setText(f"Added {exact.name} • {exact.barcode or exact.sku}");return
    self.refresh_v23_products();self.v2109_scan_feedback.setText(f"No exact barcode/SKU match for “{q}” • showing search results")

def refresh_v23_products(self,*_):
    if not hasattr(self,"v23_product_table"):return
    q=self.search.text().strip().lower() if hasattr(self,"search") else "";cat=self.pos_category.currentText() if hasattr(self,"pos_category") else "All Categories";stock=self.pos_stock.currentText() if hasattr(self,"pos_stock") else "All Inventory"
    selected=self.v23_selected_product_id() if self.v23_product_table.currentRow()>=0 else None
    with Session() as s:
        rows=s.query(Product).order_by(Product.name).all();profiles={x.product_id:x for x in s.query(ProductProfile).all()};cats=sorted({p.category for p in rows if p.category})
        cur=self.pos_category.currentText();self.pos_category.blockSignals(True);self.pos_category.clear();self.pos_category.addItem("All Categories");self.pos_category.addItems(cats);self.pos_category.setCurrentText(cur if cur in ["All Categories"]+cats else "All Categories");self.pos_category.blockSignals(False);cat=self.pos_category.currentText();data=[]
        for p in rows:
            prof=profiles.get(p.id);hay=f"{p.sku} {p.barcode} {p.name} {p.category} {getattr(prof,'brand','')} {getattr(prof,'tags','')}".lower()
            if q and q not in hay:continue
            if cat!="All Categories" and p.category!=cat:continue
            if stock=="In Stock" and p.quantity<=0:continue
            if stock=="Low Stock" and not (0<p.quantity<=p.reorder_point):continue
            if stock=="Out of Stock" and p.quantity>0:continue
            if stock=="Featured" and not (prof and prof.featured):continue
            data.append((p,prof))
    self.v23_product_table.setUpdatesEnabled(False);self.v23_product_table.setRowCount(len(data));restore=-1
    for r,(p,prof) in enumerate(data):
        vals=[p.sku,p.name,p.category,_money(p.price),p.quantity,p.barcode or ""]
        for c,val in enumerate(vals):_set_item(self.v23_product_table,r,c,val,p.id if c==0 else None)
        if p.id==selected:restore=r
    self.v23_product_table.setUpdatesEnabled(True);self.v23_product_count.setText(f"{len(data)} products")
    if restore>=0:self.v23_product_table.selectRow(restore)
    elif data and self.v23_product_table.currentRow()<0:self.v23_product_table.selectRow(0)

def v23_selected_product_id(self):
    return _selected_id(self.v23_product_table,0) if hasattr(self,"v23_product_table") else None

def v23_show_product(self):
    pid=self.v23_selected_product_id();
    if not pid:return
    with Session() as s:
        p=s.get(Product,pid); prof=s.query(ProductProfile).filter_by(product_id=pid).first()
        if not p:return
        self.v23_product_name.setText(p.name); self.v23_product_brand.setText(" • ".join(x for x in [prof.brand if prof else "",p.category,p.sku] if x)); self.v23_product_price.setText(_money(p.price)); self.v23_product_stock.setText(f"{p.quantity} ON HAND  •  REORDER {p.reorder_point}"); self.v23_product_desc.setText((prof.description if prof else "") or "No merchandising description yet.")
        self.v23_product_image.setPixmap(QPixmap())
        pm=_product_pixmap(p.id,prof)
        if not pm.isNull():
            self.v23_product_image.setPixmap(pm.scaled(self.v23_product_image.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation)); self.v23_product_image.setText("")
        else: self.v23_product_image.setText("NO PRODUCT IMAGE\nAdd one from Product Details")


def v23_add_selected(self):
    pid=self.v23_selected_product_id();
    if not pid:return
    with Session() as s: p=s.get(Product,pid)
    if not p or p.quantity<=0: QMessageBox.warning(self,"Register","This item is out of stock."); return
    item=self.cart.get(pid,{"p":p,"qty":0}); new=item["qty"]+1
    if new>p.quantity: QMessageBox.warning(self,"Register",f"Only {p.quantity} available.");return
    item["p"]=p; item["qty"]=new; self.cart[pid]=item; self.render_v19()


def _copy_product_image(path):
    if not path:return ""
    src=Path(path)
    if not src.exists():return ""
    dst=IMG_DIR/f"{uuid.uuid4().hex}{src.suffix.lower()}"; shutil.copy2(src,dst); return str(dst)


def product_dialog_v23(self, product=None):
    d=QDialog(self); d.setWindowTitle("Edit Product" if product else "New Product"); d.setSizeGripEnabled(True); _fit_dialog_to_screen(d,self,840,720); v=QVBoxLayout(d); tabs=QTabWidget(); v.addWidget(tabs,1)
    def _scroll_tab(widget):
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.NoFrame);area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);area.setWidget(widget);return area
    core=QWidget(); f=QFormLayout(core); fields={}
    def le(val=""): x=QLineEdit(str(val or "")); return x
    fields["sku"]=le(product.sku if product else ""); fields["barcode"]=le(product.barcode if product else ""); fields["name"]=le(product.name if product else ""); fields["category"]=le(product.category if product else ""); fields["cost"]=QDoubleSpinBox(); fields["cost"].setMaximum(999999); fields["cost"].setDecimals(2); fields["cost"].setValue(product.cost if product else 0); fields["price"]=QDoubleSpinBox(); fields["price"].setMaximum(999999); fields["price"].setDecimals(2); fields["price"].setValue(product.price if product else 0); fields["qty"]=QSpinBox(); fields["qty"].setMaximum(999999); fields["qty"].setValue(product.quantity if product else 0); fields["reorder"]=QSpinBox(); fields["reorder"].setMaximum(999999); fields["reorder"].setValue(product.reorder_point if product else 0); fields["taxable"]=QCheckBox("Taxable"); fields["taxable"].setChecked(product.taxable if product else True)
    for label,key in [("SKU","sku"),("Barcode","barcode"),("Product name","name"),("Category","category"),("Cost","cost"),("Retail price","price"),("On hand","qty"),("Reorder point","reorder")]: f.addRow(label,fields[key])
    f.addRow("",fields["taxable"]); tabs.addTab(_scroll_tab(core),"Product")
    merch=QWidget(); mf=QFormLayout(merch); pid=product.id if product else None
    with Session() as s: prof=s.query(ProductProfile).filter_by(product_id=pid).first() if pid else None
    for key,label in [("brand","Brand"),("vendor_sku","Vendor SKU"),("department","Department"),("subcategory","Subcategory"),("location","Bin / location"),("size_variant","Size / variant"),("tags","Tags")]: fields[key]=le(getattr(prof,key,"") if prof else ""); mf.addRow(label,fields[key])
    fields["description"]=QTextEdit(getattr(prof,"description","") if prof else ""); fields["description"].setMaximumHeight(110); mf.addRow("Description",fields["description"]); fields["target_stock"]=QSpinBox(); fields["target_stock"].setMaximum(999999); fields["target_stock"].setValue(getattr(prof,"target_stock",0) if prof else 0); fields["max_stock"]=QSpinBox(); fields["max_stock"].setMaximum(999999); fields["max_stock"].setValue(getattr(prof,"max_stock",0) if prof else 0); fields["warranty_days"]=QSpinBox(); fields["warranty_days"].setMaximum(3650); fields["warranty_days"].setValue(getattr(prof,"warranty_days",0) if prof else 0); fields["active"]=QCheckBox("Active item"); fields["active"].setChecked(getattr(prof,"active",True) if prof else True); fields["featured"]=QCheckBox("Feature on register"); fields["featured"].setChecked(getattr(prof,"featured",False) if prof else False); mf.addRow("Target stock",fields["target_stock"]); mf.addRow("Maximum stock",fields["max_stock"]); mf.addRow("Warranty days",fields["warranty_days"]); mf.addRow("",fields["active"]); mf.addRow("",fields["featured"]); tabs.addTab(_scroll_tab(merch),"Merchandising")
    media=QWidget(); mv=QVBoxLayout(media); preview=QLabel(); preview.setObjectName("v23Image"); preview.setAlignment(Qt.AlignCenter); preview.setMinimumHeight(330); imgpath=[getattr(prof,"image_path","") if prof else ""]
    def showimg():
        if imgpath[0] and Path(imgpath[0]).exists(): preview.setPixmap(QPixmap(imgpath[0]).scaled(460,320,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        else: preview.setPixmap(QPixmap()); preview.setText("NO IMAGE SELECTED")
    def choose():
        p,_=QFileDialog.getOpenFileName(d,"Select Product Image","","Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if p: imgpath[0]=p; showimg()
    showimg(); mv.addWidget(preview,1); b=QPushButton("Choose / Replace Image"); b.clicked.connect(choose); mv.addWidget(b); tabs.addTab(media,"Image")
    box=QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Save); box.rejected.connect(d.reject); box.accepted.connect(d.accept); v.addWidget(box)
    return d,fields,imgpath


def add_product_v23(self):
    d,f,img=product_dialog_v23(self)
    if d.exec()!=QDialog.Accepted:return
    if not f["sku"].text().strip() or not f["name"].text().strip(): QMessageBox.warning(self,"Product","SKU and product name are required.");return
    try:
        with Session() as s:
            p=Product(sku=f["sku"].text().strip(),barcode=f["barcode"].text().strip() or f["sku"].text().strip(),name=f["name"].text().strip(),category=f["category"].text().strip(),cost=f["cost"].value(),price=f["price"].value(),quantity=f["qty"].value(),reorder_point=f["reorder"].value(),taxable=f["taxable"].isChecked()); s.add(p); s.flush(); prof=ProductProfile(product_id=p.id); s.add(prof); s.flush(); _save_profile_fields(prof,f,img[0]); _sync_product_asset(s,p.id,prof.image_path); s.add(Audit(employee_id=self.e.id,action="PRODUCT_CREATE",details=f"Created {p.sku} {p.name}")); s.commit()
        self.refresh()
    except Exception as ex: QMessageBox.critical(self,"Product",str(ex))


def _save_profile_fields(prof,f,img):
    for k in ["brand","vendor_sku","department","subcategory","location","size_variant","tags"]: setattr(prof,k,f[k].text().strip())
    prof.description=f["description"].toPlainText().strip(); prof.target_stock=f["target_stock"].value(); prof.max_stock=f["max_stock"].value(); prof.warranty_days=f["warranty_days"].value(); prof.active=f["active"].isChecked(); prof.featured=f["featured"].isChecked(); prof.updated_at=datetime.now()
    if img and img!=prof.image_path:
        if Path(img).exists() and Path(img).parent!=IMG_DIR: prof.image_path=_copy_product_image(img)
        else: prof.image_path=img


def _sync_product_asset(s, product_id, source_path):
    if not source_path or not Path(source_path).exists(): return
    try:
        path=Path(source_path); data=path.read_bytes()
        if len(data)>12*1024*1024: return
        mime={".png":"image/png",".webp":"image/webp",".bmp":"image/bmp"}.get(path.suffix.lower(),"image/jpeg")
        asset=s.query(ProductAsset).filter_by(product_id=product_id).first()
        if not asset:
            asset=ProductAsset(product_id=product_id); s.add(asset)
        asset.filename=path.name; asset.mime_type=mime; asset.image_data=data; asset.updated_at=datetime.now()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

def edit_product_v23(self,pid=None):
    if pid is None:
        pid=self.v23_selected_product_id() if hasattr(self,"v23_product_tiles") else (_selected_id(self.it) if hasattr(self,"it") else None)
    if not pid: QMessageBox.information(self,"Product","Select a product first.");return
    with Session() as s: p=s.get(Product,pid)
    if not p:return
    d,f,img=product_dialog_v23(self,p)
    if d.exec()!=QDialog.Accepted:return
    try:
        with Session() as s:
            p=s.get(Product,pid); p.sku=f["sku"].text().strip(); p.barcode=f["barcode"].text().strip() or p.sku; p.name=f["name"].text().strip(); p.category=f["category"].text().strip(); p.cost=f["cost"].value(); p.price=f["price"].value(); p.quantity=f["qty"].value(); p.reorder_point=f["reorder"].value(); p.taxable=f["taxable"].isChecked(); prof=_profile(s,pid); _save_profile_fields(prof,f,img[0]); _sync_product_asset(s,p.id,prof.image_path); s.add(Audit(employee_id=self.e.id,action="PRODUCT_EDIT",details=f"Updated {p.sku} {p.name}")); s.commit()
        self.refresh()
    except Exception as ex: QMessageBox.critical(self,"Product",str(ex))


def v23_edit_selected_product(self): edit_product_v23(self)


def inventory_v23(self):
    w,l=self.page_shell("Inventory & Merchandising","Manage stock, pricing, rich product content, images and replenishment from one product workspace",[("＋ New Product",self.add_product,"primary")])
    cards=QHBoxLayout(); a,self.inv_skus=self.stat_card("Active SKUs","0","Catalog items",True); cards.addWidget(a); b,self.inv_units=self.stat_card("Units On Hand","0","All products"); cards.addWidget(b); c,self.inv_retail=self.stat_card("Retail Value","$0.00","On-hand retail"); cards.addWidget(c); d,self.inv_low=self.stat_card("Low / Out","0","Needs action"); cards.addWidget(d); l.addLayout(cards)
    toolbar=QFrame(); toolbar.setObjectName("v23Toolbar"); th=QHBoxLayout(toolbar); self.inv_search=QLineEdit(); self.inv_search.setObjectName("v23Search"); self.inv_search.setPlaceholderText("Search SKU, barcode, product, brand, department, tag or location…"); self._v2109_inventory_search_timer=QTimer(w);self._v2109_inventory_search_timer.setSingleShot(True);self._v2109_inventory_search_timer.setInterval(220);self._v2109_inventory_search_timer.timeout.connect(self.refresh);self.inv_search.textChanged.connect(lambda *_:self._v2109_inventory_search_timer.start()); th.addWidget(self.inv_search,1); self.inv_stock_filter=QComboBox(); self.inv_stock_filter.addItems(["All Stock","Low / Out","In Stock"]); self.inv_stock_filter.currentTextChanged.connect(self.refresh); th.addWidget(self.inv_stock_filter); e=QPushButton("Edit"); e.clicked.connect(self.edit_product); th.addWidget(e); adj=QPushButton("Adjust Stock"); adj.clicked.connect(self.adjust_stock); th.addWidget(adj); l.addWidget(toolbar)
    split=QSplitter(Qt.Horizontal); split.setChildrenCollapsible(False); tablebox=QFrame(); tablebox.setObjectName("v23Inspector"); tv=QVBoxLayout(tablebox); self.it=self.modern_table(["SKU","Product","Brand","Category","Location","On Hand","Reorder","Cost","Price","Margin","Status"]); self.it.itemSelectionChanged.connect(self.v23_inventory_detail); self.it.doubleClicked.connect(self.edit_product); tv.addWidget(self.it); split.addWidget(tablebox)
    ins=QFrame(); ins.setObjectName("v23Inspector"); iv=QVBoxLayout(ins); self.v23_inv_image=QLabel(); self.v23_inv_image.setObjectName("v23Image"); self.v23_inv_image.setAlignment(Qt.AlignCenter); self.v23_inv_image.setFixedHeight(230); iv.addWidget(self.v23_inv_image); self.v23_inv_title=QLabel("Select a product"); self.v23_inv_title.setObjectName("v23Title"); self.v23_inv_title.setWordWrap(True); iv.addWidget(self.v23_inv_title); self.v23_inv_meta=QLabel(""); self.v23_inv_meta.setObjectName("subtitle"); self.v23_inv_meta.setWordWrap(True); iv.addWidget(self.v23_inv_meta); self.v23_inv_desc=QLabel(""); self.v23_inv_desc.setObjectName("subtitle"); self.v23_inv_desc.setWordWrap(True); iv.addWidget(self.v23_inv_desc); iv.addStretch(); eb=QPushButton("Edit Product & Image"); eb.setObjectName("v23Primary"); eb.clicked.connect(self.edit_product); iv.addWidget(eb); split.addWidget(ins); split.setSizes([1050,350]); l.addWidget(split,1); return w


def v23_inventory_detail(self):
    pid=_selected_id(self.it) if hasattr(self,"it") else None
    if not pid:return
    with Session() as s:
        p=s.get(Product,pid); prof=s.query(ProductProfile).filter_by(product_id=pid).first()
        if not p:return
        self.v23_inv_title.setText(p.name); margin=((p.price-p.cost)/p.price*100) if p.price else 0; self.v23_inv_meta.setText(f"{prof.brand if prof else ''} • {p.sku} • {p.category}\n{p.quantity} on hand • {_money(p.price)} retail • {margin:.1f}% gross margin\nLocation: {(prof.location if prof else '') or 'Not assigned'} • Vendor SKU: {(prof.vendor_sku if prof else '') or '—'}"); self.v23_inv_desc.setText((prof.description if prof else "") or "No description entered.")
        pm=_product_pixmap(p.id,prof)
        if not pm.isNull(): self.v23_inv_image.setPixmap(pm.scaled(320,220,Qt.KeepAspectRatio,Qt.SmoothTransformation)); self.v23_inv_image.setText("")
        else: self.v23_inv_image.setPixmap(QPixmap()); self.v23_inv_image.setText("NO PRODUCT IMAGE")


def customer_dialog_v23(self,customer=None):
    d=QDialog(self); d.setWindowTitle("Edit Customer" if customer else "New Customer"); d.setSizeGripEnabled(True); _fit_dialog_to_screen(d,self,720,660); v=QVBoxLayout(d); tabs=QTabWidget(); v.addWidget(tabs,1); fields={}
    def _scroll_tab(widget):
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.NoFrame);area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);area.setWidget(widget);return area
    with Session() as s: prof=s.query(CustomerProfile).filter_by(customer_id=customer.id).first() if customer else None
    contact=QWidget(); f=QFormLayout(contact)
    for key,label,val in [("name","Full name",customer.name if customer else ""),("phone","Phone",customer.phone if customer else ""),("email","Email",customer.email if customer else ""),("company","Company",getattr(prof,"company","") if prof else ""),("address1","Address",getattr(prof,"address1","") if prof else ""),("address2","Address 2",getattr(prof,"address2","") if prof else ""),("city","City",getattr(prof,"city","") if prof else ""),("state","State",getattr(prof,"state","") if prof else ""),("postal_code","Postal code",getattr(prof,"postal_code","") if prof else "")]: fields[key]=QLineEdit(val); f.addRow(label,fields[key])
    tabs.addTab(_scroll_tab(contact),"Contact")
    rel=QWidget(); rf=QFormLayout(rel); fields["customer_type"]=QComboBox(); fields["customer_type"].addItems(["Retail","VIP","Commercial","Service","Wholesale"]); fields["customer_type"].setCurrentText(getattr(prof,"customer_type","Retail") if prof else "Retail"); fields["preferred_contact"]=QComboBox(); fields["preferred_contact"].addItems(["Email","Phone","SMS","No Preference"]); fields["preferred_contact"].setCurrentText(getattr(prof,"preferred_contact","Email") if prof else "Email"); fields["tags"]=QLineEdit(getattr(prof,"tags","") if prof else ""); fields["source"]=QLineEdit(getattr(prof,"source","") if prof else ""); fields["discount_pct"]=QDoubleSpinBox(); fields["discount_pct"].setRange(0,100); fields["discount_pct"].setSuffix("%"); fields["discount_pct"].setValue(getattr(prof,"discount_pct",0) if prof else 0); fields["credit_limit"]=QDoubleSpinBox(); fields["credit_limit"].setMaximum(999999); fields["credit_limit"].setPrefix("$"); fields["credit_limit"].setValue(getattr(prof,"credit_limit",0) if prof else 0); fields["marketing_opt_in"]=QCheckBox("Marketing opt-in"); fields["marketing_opt_in"].setChecked(getattr(prof,"marketing_opt_in",False) if prof else False); fields["do_not_contact"]=QCheckBox("Do not contact"); fields["do_not_contact"].setChecked(getattr(prof,"do_not_contact",False) if prof else False); fields["notes"]=QTextEdit(customer.notes if customer else ""); fields["notes"].setMaximumHeight(120)
    for label,key in [("Customer type","customer_type"),("Preferred contact","preferred_contact"),("Tags","tags"),("Acquisition source","source"),("Default discount","discount_pct"),("Credit limit","credit_limit")]:
        rf.addRow(label,fields[key])
    rf.addRow("",fields["marketing_opt_in"]); rf.addRow("",fields["do_not_contact"]); rf.addRow("Internal notes",fields["notes"]); tabs.addTab(_scroll_tab(rel),"Relationship")
    bb=QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Save); bb.rejected.connect(d.reject); bb.accepted.connect(d.accept); v.addWidget(bb); return d,fields


def _save_customer_profile(prof,f):
    for k in ["company","address1","address2","city","state","postal_code","tags","source"]: setattr(prof,k,f[k].text().strip())
    prof.customer_type=f["customer_type"].currentText(); prof.preferred_contact=f["preferred_contact"].currentText(); prof.discount_pct=f["discount_pct"].value(); prof.credit_limit=f["credit_limit"].value(); prof.marketing_opt_in=f["marketing_opt_in"].isChecked(); prof.do_not_contact=f["do_not_contact"].isChecked(); prof.updated_at=datetime.now()


def add_customer_v23(self):
    d,f=customer_dialog_v23(self)
    if d.exec()!=QDialog.Accepted:return
    if not f["name"].text().strip(): QMessageBox.warning(self,"Customer","Customer name is required.");return
    with Session() as s:
        c=Customer(name=f["name"].text().strip(),phone=f["phone"].text().strip(),email=f["email"].text().strip(),notes=f["notes"].toPlainText().strip()); s.add(c); s.flush(); prof=CustomerProfile(customer_id=c.id); s.add(prof); _save_customer_profile(prof,f); s.add(CustomerAccount(customer_id=c.id)); s.add(Audit(employee_id=self.e.id,action="CUSTOMER_CREATE",details=f"Created customer #{c.id} {c.name}")); s.commit()
    self.refresh()


def edit_customer_v23(self):
    cid=self.v23_selected_customer_id();
    if not cid:return
    with Session() as s: c=s.get(Customer,cid)
    if not c:return
    d,f=customer_dialog_v23(self,c)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        c=s.get(Customer,cid); c.name=f["name"].text().strip(); c.phone=f["phone"].text().strip(); c.email=f["email"].text().strip(); c.notes=f["notes"].toPlainText().strip(); prof=_customer_profile(s,cid); _save_customer_profile(prof,f); s.add(Audit(employee_id=self.e.id,action="CUSTOMER_EDIT",details=f"Updated customer #{cid}")); s.commit()
    self.refresh()


def customers_v23(self):
    w,l=self.page_shell("Customer 360","Detailed customer relationships, purchase history, loyalty, aquarium profiles and service interactions",[("＋ New Customer",self.add_customer,"primary")])
    split=QSplitter(Qt.Horizontal); split.setChildrenCollapsible(False)
    left=QFrame(); left.setObjectName("v23Inspector"); lv=QVBoxLayout(left); self.v23_customer_search=QLineEdit(); self.v23_customer_search.setObjectName("v23Search"); self.v23_customer_search.setPlaceholderText("Search customer, phone, email, company, tag…"); self._v2109_customer_search_timer=QTimer(w);self._v2109_customer_search_timer.setSingleShot(True);self._v2109_customer_search_timer.setInterval(220);self._v2109_customer_search_timer.timeout.connect(self.refresh_v23_customers);self.v23_customer_search.textChanged.connect(lambda *_:self._v2109_customer_search_timer.start()); lv.addWidget(self.v23_customer_search); self.v23_customer_list=QListWidget(); self.v23_customer_list.setObjectName("customerList"); self.v23_customer_list.currentItemChanged.connect(lambda *_:self.v23_load_customer()); lv.addWidget(self.v23_customer_list,1); split.addWidget(left)
    right=QWidget(); rv=QVBoxLayout(right); rv.setContentsMargins(0,0,0,0); hero=QFrame(); hero.setObjectName("v23CustomerHero"); hv=QHBoxLayout(hero); self.v23_cust_avatar=QLabel("?"); self.v23_cust_avatar.setObjectName("v23Avatar"); self.v23_cust_avatar.setAlignment(Qt.AlignCenter); hv.addWidget(self.v23_cust_avatar); copy=QVBoxLayout(); self.v23_cust_name=QLabel("Select a customer"); self.v23_cust_name.setObjectName("v23Title"); copy.addWidget(self.v23_cust_name); self.v23_cust_contact=QLabel(""); self.v23_cust_contact.setObjectName("subtitle"); copy.addWidget(self.v23_cust_contact); hv.addLayout(copy,1); value=QPushButton("Edit Loyalty / Credit"); value.clicked.connect(self.edit_customer_value); hv.addWidget(value); edit=QPushButton("Edit Profile"); edit.clicked.connect(self.edit_customer_v23); hv.addWidget(edit); sale=QPushButton("New Sale"); sale.setObjectName("v23Primary"); sale.clicked.connect(lambda:self.go("POS")); hv.addWidget(sale); rv.addWidget(hero)
    cards=QHBoxLayout(); a,self.v23_cust_spend=self.stat_card("Lifetime Spend","$0.00","Completed sales",True); cards.addWidget(a); b,self.v23_cust_visits=self.stat_card("Transactions","0","Completed purchases"); cards.addWidget(b); c,self.v23_cust_points=self.stat_card("Loyalty","0 pts","Available points"); cards.addWidget(c); d,self.v23_cust_credit=self.stat_card("Store Credit","$0.00","Available balance"); cards.addWidget(d); rv.addLayout(cards)
    tabs=QTabWidget();
    overview=QWidget(); ov=QVBoxLayout(overview); self.v23_cust_overview=QLabel("Select a customer"); self.v23_cust_overview.setWordWrap(True); self.v23_cust_overview.setAlignment(Qt.AlignTop); ov.addWidget(self.v23_cust_overview); tabs.addTab(overview,"Overview")
    purchases=QWidget(); pv=QVBoxLayout(purchases); self.v23_cust_sales=self.modern_table(["Sale","Date","Status","Payment","Total"]); pv.addWidget(self.v23_cust_sales); tabs.addTab(purchases,"Purchase History")
    aqua=QWidget(); av=QVBoxLayout(aqua); ar=QHBoxLayout(); ar.addStretch(); b=QPushButton("＋ Aquarium"); b.clicked.connect(self.v23_add_aquarium); ar.addWidget(b); av.addLayout(ar); self.v23_aquariums=self.modern_table(["Name","Type","Gallons","Lighting","Filtration","Status"]); av.addWidget(self.v23_aquariums); tabs.addTab(aqua,"Aquariums")
    interactions=QWidget(); iv=QVBoxLayout(interactions); ir=QHBoxLayout(); ir.addStretch(); b=QPushButton("＋ Interaction / Note"); b.clicked.connect(self.v23_add_interaction); ir.addWidget(b); iv.addLayout(ir); self.v23_interactions=self.modern_table(["Date","Type","Subject","Employee","Notes"]); iv.addWidget(self.v23_interactions); tabs.addTab(interactions,"Interactions")
    rv.addWidget(tabs,1); split.addWidget(right); split.setSizes([330,1070]); l.addWidget(split,1); return w


def refresh_v23_customers(self,*_):
    if not hasattr(self,"v23_customer_list"):return
    q=self.v23_customer_search.text().strip().lower(); current=self.v23_selected_customer_id(); self.v23_customer_list.clear()
    with Session() as s:
        customers=s.query(Customer).order_by(Customer.name).all()
        profiles={x.customer_id:x for x in s.query(CustomerProfile).all()}
        accounts={x.customer_id:x for x in s.query(CustomerAccount).all()}
        for c in customers:
            if c.name=="Walk-In Customer":continue
            p=profiles.get(c.id); hay=f"{c.name} {c.phone} {c.email} {getattr(p,'company','')} {getattr(p,'tags','')}".lower()
            if q and q not in hay:continue
            a=accounts.get(c.id); sub=" • ".join(x for x in [c.phone,c.email,(a.tier if a else "")] if x); it=QListWidgetItem(f"{c.name}\n{sub}"); it.setData(Qt.UserRole,c.id); self.v23_customer_list.addItem(it)
            if current==c.id:self.v23_customer_list.setCurrentItem(it)
    if self.v23_customer_list.count() and not self.v23_customer_list.currentItem():self.v23_customer_list.setCurrentRow(0)


def v23_selected_customer_id(self):
    it=self.v23_customer_list.currentItem() if hasattr(self,"v23_customer_list") else None; return int(it.data(Qt.UserRole)) if it else None


def v23_load_customer(self):
    cid=self.v23_selected_customer_id();
    if not cid:return
    with Session() as s:
        c=s.get(Customer,cid); p=s.query(CustomerProfile).filter_by(customer_id=cid).first(); a=s.query(CustomerAccount).filter_by(customer_id=cid).first(); sales=s.query(Sale).filter_by(customer_id=cid).order_by(Sale.created_at.desc()).all(); completed=[x for x in sales if x.status=="COMPLETED"]
        self.v23_cust_avatar.setText(_initials(c.name)); self.v23_cust_name.setText(c.name); self.v23_cust_contact.setText("  •  ".join(x for x in [c.phone,c.email,getattr(p,"company","") if p else ""] if x)); spend=sum(x.total for x in completed); self.v23_cust_spend.setText(_money(spend)); self.v23_cust_visits.setText(str(len(completed))); self.v23_cust_points.setText(f"{(a.loyalty_points if a else 0):,} pts"); self.v23_cust_credit.setText(_money(a.store_credit if a else 0))
        addr=", ".join(x for x in [getattr(p,"address1","") if p else "",getattr(p,"city","") if p else "",getattr(p,"state","") if p else "",getattr(p,"postal_code","") if p else ""] if x); self.v23_cust_overview.setText(f"CUSTOMER TYPE\n{getattr(p,'customer_type','Retail') if p else 'Retail'}\n\nADDRESS\n{addr or 'Not provided'}\n\nPREFERRED CONTACT\n{getattr(p,'preferred_contact','—') if p else '—'}\n\nTAGS\n{getattr(p,'tags','—') if p else '—'}\n\nDEFAULT DISCOUNT\n{getattr(p,'discount_pct',0) if p else 0:.1f}%\n\nACCOUNT\nTier: {a.tier if a else 'Member'}  •  Tax Exempt: {'YES' if a and a.tax_exempt else 'NO'}  •  Credit Limit: {_money(getattr(p,'credit_limit',0) if p else 0)}\n\nINTERNAL NOTES\n{c.notes or 'No notes'}")
        self.v23_cust_sales.setRowCount(len(sales));
        for r,x in enumerate(sales):
            for col,val in enumerate([f"#{x.id}",x.created_at.strftime("%Y-%m-%d %H:%M"),x.status,x.payment_method,_money(x.total)]):_set_item(self.v23_cust_sales,r,col,val)
        aq=s.query(CustomerAquarium).filter_by(customer_id=cid).order_by(CustomerAquarium.id.desc()).all(); self.v23_aquariums.setRowCount(len(aq));
        for r,x in enumerate(aq):
            for col,val in enumerate([x.name,x.aquarium_type,f"{x.gallons:g}",x.lighting,x.filtration,"ACTIVE" if x.active else "INACTIVE"]):_set_item(self.v23_aquariums,r,col,val,x.id if col==0 else None)
        ints=s.query(CustomerInteraction).filter_by(customer_id=cid).order_by(CustomerInteraction.id.desc()).all(); self.v23_interactions.setRowCount(len(ints));
        employee_ids={x.employee_id for x in ints if x.employee_id};employees={e.id:e for e in s.query(Employee).filter(Employee.id.in_(employee_ids)).all()} if employee_ids else {}
        for r,x in enumerate(ints):
            e=employees.get(x.employee_id) if x.employee_id else None
            for col,val in enumerate([x.created_at.strftime("%Y-%m-%d %H:%M"),x.interaction_type,x.subject,e.name if e else "System",x.notes]):_set_item(self.v23_interactions,r,col,val)


def v23_add_aquarium(self):
    cid=self.v23_selected_customer_id();
    if not cid:return
    d,outer,f=_dialog_shell(self,"Add Customer Aquarium",700); name=QLineEdit("Home Aquarium"); typ=QComboBox(); typ.addItems(["Reef","Fish Only","Freshwater","Planted","Brackish","Pond","Other"]); gal=QDoubleSpinBox(); gal.setRange(0,100000); dims=QLineEdit(); light=QLineEdit(); filt=QLineEdit(); live=QTextEdit(); notes=QTextEdit(); live.setMinimumHeight(100); notes.setMinimumHeight(100)
    for lab,w in [("Name",name),("Type",typ),("Gallons",gal),("Dimensions",dims),("Lighting",light),("Filtration",filt),("Livestock notes",live),("Notes",notes)]:f.addRow(lab,w)
    bb=QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Save); bb.rejected.connect(d.reject); bb.accepted.connect(d.accept); outer.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:s.add(CustomerAquarium(customer_id=cid,name=name.text().strip(),aquarium_type=typ.currentText(),gallons=gal.value(),dimensions=dims.text().strip(),lighting=light.text().strip(),filtration=filt.text().strip(),livestock_notes=live.toPlainText().strip(),notes=notes.toPlainText().strip())); s.add(Audit(employee_id=self.e.id,action="CUSTOMER_AQUARIUM_ADD",details=f"Customer #{cid}")); s.commit()
    self.v23_load_customer()


def v23_add_interaction(self):
    cid=self.v23_selected_customer_id();
    if not cid:return
    d,outer,f=_dialog_shell(self,"Add Customer Interaction",620); typ=QComboBox(); typ.addItems(["Note","Phone Call","Email","In Store","Service Follow-up","Quote","Issue"]); subj=QLineEdit(); note=QTextEdit(); note.setMinimumHeight(140); f.addRow("Type",typ); f.addRow("Subject",subj); f.addRow("Notes",note); bb=QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Save); bb.rejected.connect(d.reject); bb.accepted.connect(d.accept); outer.addWidget(bb)
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:s.add(CustomerInteraction(customer_id=cid,employee_id=self.e.id,interaction_type=typ.currentText(),subject=subj.text().strip(),notes=note.toPlainText().strip())); s.add(Audit(employee_id=self.e.id,action="CUSTOMER_INTERACTION",details=f"Customer #{cid}: {subj.text().strip()}")); s.commit()
    self.v23_load_customer()


def v23_customer_changed(self,*_):
    try:self.update_customer_account_card()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    try:
        name=self.customer.currentText(); self.v23_customer_avatar.setText(_initials(name))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    # Customer tax-exempt status changes the live transaction totals. Refresh the
    # register totals immediately when the selected customer changes.
    try:self.render_v19()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def refresh_v23(self,*args,**kwargs):
    self._v23_old_refresh(*args,**kwargs)
    try:
        with Session() as s:
            products=s.query(Product).all()
            if hasattr(self,"it") and self.it.columnCount()==11:
                q=self.inv_search.text().strip().lower() if hasattr(self,"inv_search") else ""; sf=self.inv_stock_filter.currentText() if hasattr(self,"inv_stock_filter") else "All Stock"; data=[]
                profiles={x.product_id:x for x in s.query(ProductProfile).all()}
                for p in products:
                    prof=profiles.get(p.id); hay=f"{p.sku} {p.barcode} {p.name} {p.category} {getattr(prof,'brand','')} {getattr(prof,'department','')} {getattr(prof,'tags','')} {getattr(prof,'location','')}".lower()
                    if q and q not in hay:continue
                    if sf=="Low / Out" and p.quantity>p.reorder_point:continue
                    if sf=="In Stock" and p.quantity<=0:continue
                    data.append((p,prof))
                self.it.setRowCount(len(data))
                for r,(p,prof) in enumerate(data):
                    margin=((p.price-p.cost)/p.price*100) if p.price else 0; status="OUT" if p.quantity<=0 else ("LOW" if p.quantity<=p.reorder_point else "OK"); vals=[p.sku,p.name,getattr(prof,'brand',''),p.category,getattr(prof,'location',''),p.quantity,p.reorder_point,_money(p.cost),_money(p.price),f"{margin:.1f}%",status]
                    for c,val in enumerate(vals):_set_item(self.it,r,c,val,p.id if c==0 else None)
                if hasattr(self,"inv_skus"):self.inv_skus.setText(str(len(products)));self.inv_units.setText(f"{sum(p.quantity for p in products):,}");self.inv_retail.setText(_money(sum(p.quantity*p.price for p in products)));self.inv_low.setText(str(sum(p.quantity<=p.reorder_point for p in products)))
        refresh_v23_products(self); refresh_v23_customers(self)
    except Exception as ex: print("v2.3 refresh warning:",ex)


def page_v23(self,n):
    if n=="POS":return pos_v23(self)
    if n=="Inventory":return inventory_v23(self)
    if n=="Customers":return customers_v23(self)
    return self._v23_old_page(n)


def _validate_v23_bindings(Main):
    """Fail early during development if a v2.3 page references a missing backend action."""
    required = [
        "adjust_stock", "edit_product", "add_product", "add_customer",
        "go", "refresh", "modern_table", "page_shell"
    ]
    missing = [name for name in required if not hasattr(Main, name)]
    if missing:
        raise RuntimeError("DPN Aqua Labs UI binding error: missing " + ", ".join(missing))


def apply_modern_ui_v23(Main):
    _validate_v23_bindings(Main)
    mod=sys.modules.get(Main.__module__)
    if mod and V23_STYLE not in mod.STYLE:mod.STYLE += V23_STYLE
    Main._v23_old_page=Main.page; Main._v23_old_refresh=Main.refresh
    Main.page=page_v23; Main.page_shell=page_shell_v23; Main.pos=pos_v23; Main.dashboard=dashboard_v23; Main.refresh=refresh_v23
    Main.refresh_v23_products=refresh_v23_products; Main.register_scan_or_search=register_scan_or_search; Main.v23_selected_product_id=v23_selected_product_id; Main.v23_show_product=v23_show_product; Main.v23_add_selected=v23_add_selected; Main.v23_edit_selected_product=v23_edit_selected_product
    Main.add_product=add_product_v23; Main.edit_product=edit_product_v23; Main.v23_inventory_detail=v23_inventory_detail
    Main.add_customer=add_customer_v23; Main.edit_customer_v23=edit_customer_v23; Main.refresh_v23_customers=refresh_v23_customers; Main.v23_selected_customer_id=v23_selected_customer_id; Main.v23_load_customer=v23_load_customer; Main.v23_add_aquarium=v23_add_aquarium; Main.v23_add_interaction=v23_add_interaction; Main.v23_customer_changed=v23_customer_changed
