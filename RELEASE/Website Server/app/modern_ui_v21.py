"""DPN Aqua Labs v2.1 modern retail workspace.

This overlay focuses on operator ergonomics: a cleaner application shell,
command palette, collapsible navigation, quick actions, a denser operational
home screen, a more guided register, and a purpose-built staff administration
screen.  It keeps the proven v1.8/v1.9 retail/database workflows intact.
"""
import logging
from pathlib import Path
from datetime import datetime
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QShortcut, QKeySequence, QAction
from .db import Session, Alert, CashSession, Employee
from .modern_ui import _set_item
from .ui_safety import available_geometry, fit_dialog_to_screen


_LOG = logging.getLogger(__name__)
V21_STYLE = r'''
/* DPN Aqua Labs v2.1 — modern specialty retail workspace */
QMainWindow,QWidget{background:#08090D;color:#F6F7FB;font-family:'Segoe UI Variable','Segoe UI';font-size:13px}
QFrame#side{background:#0B0C11;border-right:1px solid #20222B}
QFrame#topbar{background:#0C0D12;border-bottom:1px solid #20222B}
QFrame#subbar{background:#0A0B10;border-bottom:1px solid #1B1D25}
QFrame#statusbar{background:#090A0E;border-top:1px solid #1D1F27}
QFrame#hero,QFrame#panel,QFrame#metricCard,QFrame#command,QFrame#accountCard,QFrame#registerBar{background:#111219;border:1px solid #292C36;border-radius:14px}
QFrame#hero{background:#12131B;border-color:#343744;border-radius:18px}
QFrame#checkoutCard{background:#0E0F15;border:1px solid #343744;border-radius:15px}
QFrame#quickTile{background:#111219;border:1px solid #292C36;border-radius:13px}
QFrame#quickTile:hover{border-color:#7657B7;background:#15131D}
QFrame#dangerCard{background:#211014;border:1px solid #57242D;border-radius:13px}
QFrame#successCard{background:#0E2117;border:1px solid #225437;border-radius:13px}
QFrame#warningCard{background:#241B0D;border:1px solid #5B4318;border-radius:13px}
QLabel#title{font-size:27px;font-weight:850;color:#FAFAFD}
QLabel#subtitle{font-size:12px;color:#9599A7}
QLabel#metric{font-size:29px;font-weight:850;color:#FAFAFD}
QLabel#metricPurple{font-size:29px;font-weight:850;color:#B99AF7}
QLabel#brand{font-size:16px;font-weight:900;color:#FAFAFD}
QLabel#eyebrow{font-size:10px;font-weight:900;color:#AA86F1;letter-spacing:1px}
QLabel#section{font-size:15px;font-weight:850;color:#F5F6FA}
QLabel#pageContext,QLabel#muted{font-size:11px;color:#8E92A0}
QLabel#navSection{font-size:9px;font-weight:900;color:#626673;padding:12px 10px 4px;letter-spacing:1px}
QLabel#statusPill{background:#161821;border:1px solid #30333F;border-radius:10px;padding:5px 9px;color:#C4C6D0;font-size:11px;font-weight:750}
QLabel#goodBadge{background:#0F281A;border:1px solid #215A38;border-radius:10px;padding:4px 8px;color:#8EF0AE;font-weight:800}
QLabel#warnBadge{background:#2A200B;border:1px solid #5E4718;border-radius:10px;padding:4px 8px;color:#F7D66C;font-weight:800}
QLabel#badBadge{background:#301316;border:1px solid #682A31;border-radius:10px;padding:4px 8px;color:#FDA4AF;font-weight:800}
QPushButton{background:#171821;color:#F4F4F8;border:1px solid #30333F;border-radius:9px;padding:8px 13px;min-height:22px;font-weight:680}
QPushButton:hover{background:#211B31;border-color:#805CC6}
QPushButton:pressed{background:#342450}
QPushButton#primary{background:#7C3AED;border:1px solid #8B5CF6;color:#FFF;font-weight:850}
QPushButton#primary:hover{background:#8B5CF6}
QPushButton#secondary{background:#14151C;border:1px solid #30333F}
QPushButton#danger{background:#301519;border-color:#632A33;color:#FDA4AF}
QPushButton#success{background:#10271A;border-color:#285F3F;color:#8EF0AE}
QPushButton#nav{text-align:left;padding:9px 11px;border:0;background:transparent;border-radius:9px;color:#A6AAB7;font-weight:680;min-height:25px}
QPushButton#nav:hover{background:#171821;color:#FFF}
QPushButton#nav:checked{background:#251A3C;color:#FFF;border-left:3px solid #9B72F2;padding-left:8px}
QPushButton#nav:disabled{color:#494C56}
QPushButton#collapse{background:transparent;border:1px solid #292C36;border-radius:8px;padding:5px;min-width:27px;max-width:27px}
QPushButton#quickAction{text-align:left;background:#111219;border:1px solid #292C36;border-radius:12px;padding:12px 14px;min-height:52px;font-weight:800}
QPushButton#quickAction:hover{background:#171522;border-color:#7657B7}
QPushButton#payment,QPushButton#paymentPrimary{min-height:52px;font-size:14px;font-weight:850}
QPushButton#paymentPrimary{background:#7C3AED;border-color:#8B5CF6}
QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox,QDateEdit,QDateTimeEdit,QTextEdit{background:#0E0F15;color:#F8F8FB;border:1px solid #30333D;border-radius:9px;padding:8px 10px;min-height:22px;selection-background-color:#6D3EC0}
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus,QDateEdit:focus,QDateTimeEdit:focus,QTextEdit:focus{border:1px solid #8B5CF6;background:#11121A}
QLineEdit#globalSearch{background:#12131A;border:1px solid #343744;border-radius:11px;padding:9px 13px;min-height:24px}
QLineEdit#scanner{font-size:16px;font-weight:750;padding:12px 14px;min-height:28px;border:1px solid #51406D;background:#11101A}
QTableWidget{background:#101117;border:1px solid #292C36;border-radius:11px;gridline-color:transparent;alternate-background-color:#13141B;selection-background-color:#2B203F;selection-color:#FFF;outline:none}
QTableWidget::item{padding:8px;border-bottom:1px solid #1F2129}
QTableWidget::item:selected{border-left:2px solid #9B72F2}
QHeaderView::section{background:#15161E;color:#ADB0BB;padding:9px 8px;border:none;border-bottom:1px solid #30333D;font-weight:760}
QTabWidget::pane{border:1px solid #292C36;border-radius:11px;background:#101117;top:-1px}
QTabBar::tab{background:#0F1016;color:#8F939F;padding:10px 16px;border:1px solid #272A33;border-bottom:none;min-width:92px}
QTabBar::tab:selected{background:#17131F;color:#FFF;border-top:2px solid #9B72F2}
QScrollArea{border:none;background:transparent}
QScrollBar:vertical{background:#0B0C11;width:9px;margin:2px;border-radius:4px}
QScrollBar::handle:vertical{background:#343641;border-radius:4px;min-height:35px}
QScrollBar::handle:vertical:hover{background:#7656B8}
QScrollBar:horizontal{background:#0B0C11;height:9px}
QScrollBar::handle:horizontal{background:#343641;border-radius:4px;min-width:35px}
QSplitter::handle{background:#20222A;width:2px;height:2px}
QMenu{background:#14151C;color:#F8F7FC;border:1px solid #343744;padding:6px;border-radius:8px}
QMenu::item{padding:8px 26px 8px 11px;border-radius:6px}
QMenu::item:selected{background:#2B2040}
QListWidget{background:#101117;border:1px solid #30333D;border-radius:10px;padding:5px;outline:none}
QListWidget::item{padding:10px;border-radius:7px}
QListWidget::item:selected{background:#2B2040;color:#FFF}
QToolTip{background:#181922;color:#FFF;border:1px solid #434653;padding:6px}
'''

NAV_GROUPS = [
    ("RETAIL", [("⌂","Overview","Dashboard"),("▣","Register","POS"),("◎","Customers","Customers"),("◫","Orders","Orders"),("◇","Loyalty & Credit","Loyalty")]),
    ("PRODUCT", [("▤","Inventory","Inventory"),("◈","Livestock","Livestock"),("⇩","Purchasing","Purchasing"),("⌁","Suppliers","Suppliers")]),
    ("STORE OPS", [("▰","Cash Management","Cash Drawer"),("↶","Returns","Returns"),("◷","Time Clock","Time Clock"),("✓","End of Day","End of Day"),("▥","Reports","Reports")]),
    ("AQUARIUM", [("≈","Tank Overview","Tanks"),("◉","Tank Control","Tank Control"),("!","Emergency Center","Emergency Center"),("⌁","Devices","Devices"),("+","Device Provisioning","Device Provisioning"),("⚙","Equipment","Equipment"),("≋","Thresholds","Thresholds"),("△","Alerts","Alerts"),("↯","Automation","Automation"),("✉","Notifications","Notifications"),("◌","Maintenance","Maintenance"),("◫","History","History")]),
    ("ADMIN", [("♙","Team & Users","Employees"),("◆","Permissions","Permissions"),("≡","Audit Log","Audit Log"),("⚙","System Setup","System Setup"),("⇧","Backups","Backups"),("↺","Recovery","Recovery")]),
]

PAGE_SUB = {
    "Dashboard":"Live store, staff, inventory and life-support operations",
    "POS":"Fast, guided checkout for counter staff",
    "Customers":"Profiles, purchases, loyalty, credit and service history",
    "Orders":"Deposits, special orders and customer fulfillment",
    "Loyalty":"Rewards, store credit and gift-card management",
    "Inventory":"Catalog, availability, pricing and stock movement",
    "Livestock":"Intake, quarantine, availability and specimen status",
    "Purchasing":"Replenishment, purchase orders and receiving",
    "Suppliers":"Vendor contacts and purchasing references",
    "Cash Drawer":"Register sessions, cash accountability and reconciliation",
    "Returns":"Transaction lookup and controlled refunds",
    "Time Clock":"Employee attendance and worked hours",
    "End of Day":"Manager closeout and daily audit snapshot",
    "Reports":"Sales, margin, products, customers and team performance",
    "Tanks":"Aquarium system overview",
    "Tank Control":"Live water parameters and life-support status",
    "Emergency Center":"Critical aquarium incident response",
    "Devices":"Connected controllers and sensor gateways",
    "Device Provisioning":"Add and configure aquarium control hardware",
    "Equipment":"Life-support equipment commands and status",
    "Thresholds":"Safe operating ranges and alarm limits",
    "Alerts":"Facility and aquarium notifications requiring action",
    "Automation":"Automatic response rules",
    "Notifications":"Alert delivery endpoints",
    "Maintenance":"Preventive maintenance workload",
    "Employees":"Staff identities, access roles and login control",
    "Permissions":"Role authorization matrix",
    "Audit Log":"Operational audit trail",
    "System Setup":"Facility and integration configuration",
    "Backups":"Data protection and restore points",
    "Recovery":"Recovery validation and drills",
    "History":"Historical telemetry and operational records",
}


def _button(text, slot=None, kind="secondary"):
    b=QPushButton(text); b.setObjectName(kind)
    if slot: b.clicked.connect(slot)
    return b


def _allowed(self,key):
    if self.e.role=="Cashier":
        return key in {"Dashboard","POS","Customers","Orders","Loyalty","Inventory","Livestock","Returns","Cash Drawer","Time Clock"}
    if self.e.role=="Manager" and key in {"Permissions","Backups","Recovery","System Setup"}:
        return False
    return True


def build_v21(self):
    geom=available_geometry(self)
    if geom is not None:
        target_w=max(720,min(1580,geom.width()-18));target_h=max(480,min(940,geom.height()-18))
        min_w=min(1100,max(640,geom.width()-50));min_h=min(680,max(420,geom.height()-50))
        self.setMinimumSize(min_w,min_h);self.resize(target_w,target_h)
        compact=geom.width()<1180
    else:
        self.setMinimumSize(900,600);self.resize(1500,900);compact=False
    self._v21_compact_shell=compact
    self._v21_sidebar_collapsed=False
    root=QWidget(); rl=QHBoxLayout(root); rl.setContentsMargins(0,0,0,0); rl.setSpacing(0)

    # Sidebar — fast, searchable, collapsible.
    self.v21_side=QFrame(); self.v21_side.setObjectName("side"); self.v21_side.setFixedWidth(252)
    sv=QVBoxLayout(self.v21_side); sv.setContentsMargins(12,12,10,10); sv.setSpacing(7)
    brand=QHBoxLayout(); brand.setSpacing(9)
    logo=Path(__file__).resolve().parents[1]/"assets"/"dpn_aqua_labs_logo.png"
    if logo.exists():
        pm=QPixmap(str(logo)).scaled(42,42,Qt.KeepAspectRatio,Qt.SmoothTransformation); self.v21_logo=QLabel(); self.v21_logo.setPixmap(pm); brand.addWidget(self.v21_logo)
    bt=QVBoxLayout(); self.v21_brand=QLabel("DPN AQUA LABS"); self.v21_brand.setObjectName("brand"); bt.addWidget(self.v21_brand); self.v21_edition=QLabel("RETAIL OS  •  v2.1"); self.v21_edition.setObjectName("eyebrow"); bt.addWidget(self.v21_edition); brand.addLayout(bt,1)
    c=_button("‹",self.toggle_sidebar_v21,"collapse"); c.setToolTip("Collapse navigation"); brand.addWidget(c); self.v21_collapse=c; sv.addLayout(brand)
    self.v21_new_sale=_button("＋  NEW SALE    F2",lambda:self.go("POS"),"primary"); sv.addWidget(self.v21_new_sale)
    self.v21_nav_search=QLineEdit(); self.v21_nav_search.setPlaceholderText("Find a workspace…"); self.v21_nav_search.setClearButtonEnabled(True); sv.addWidget(self.v21_nav_search)
    scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); host=QWidget(); nv=QVBoxLayout(host); nv.setContentsMargins(0,0,3,0); nv.setSpacing(2)
    self.nav_buttons={}; self._v21_nav_meta=[]; self._v21_group_labels=[]
    for group,items in NAV_GROUPS:
        cap=QLabel(group); cap.setObjectName("navSection"); nv.addWidget(cap); self._v21_group_labels.append(cap)
        for icon,label,key in items:
            b=QPushButton(f"{icon}   {label}"); b.setObjectName("nav"); b.setCheckable(True); b.setEnabled(_allowed(self,key)); b.setToolTip(PAGE_SUB.get(key,label)); b.clicked.connect(lambda checked=False,k=key:self.go(k)); nv.addWidget(b); self.nav_buttons[key]=b; self._v21_nav_meta.append((b,icon,label,key,cap))
    nv.addStretch(); scroll.setWidget(host); sv.addWidget(scroll,1)
    def filter_nav(text):
        q=text.strip().lower()
        for b,icon,label,key,cap in self._v21_nav_meta: b.setVisible(not q or q in label.lower() or q in key.lower() or q in PAGE_SUB.get(key,"").lower())
        for cap in self._v21_group_labels:
            children=[b for b,_,_,_,c in self._v21_nav_meta if c is cap]
            cap.setVisible((not q) or any(x.isVisible() for x in children))
    self.v21_nav_search.textChanged.connect(filter_nav)
    user=QFrame(); user.setObjectName("command"); uv=QHBoxLayout(user); uv.setContentsMargins(9,8,9,8); uv.setSpacing(8)
    avatar=QLabel((self.e.name or "U")[:1].upper()); avatar.setAlignment(Qt.AlignCenter); avatar.setFixedSize(32,32); avatar.setStyleSheet("background:#342154;border:1px solid #6747A1;border-radius:16px;font-weight:900"); uv.addWidget(avatar)
    self.v21_user_text=QWidget(); ut=QVBoxLayout(self.v21_user_text); ut.setContentsMargins(0,0,0,0); ut.setSpacing(0); un=QLabel(self.e.name); un.setStyleSheet("font-weight:800"); ur=QLabel(self.e.role); ur.setObjectName("subtitle"); ut.addWidget(un); ut.addWidget(ur); uv.addWidget(self.v21_user_text,1)
    out=_button("↪",self.sign_out,"collapse"); out.setToolTip("Sign out"); uv.addWidget(out); sv.addWidget(user); rl.addWidget(self.v21_side)

    # Workspace top bar.
    content=QWidget(); cv=QVBoxLayout(content); cv.setContentsMargins(0,0,0,0); cv.setSpacing(0)
    top=QFrame(); top.setObjectName("topbar"); tv=QHBoxLayout(top); tv.setContentsMargins(18,8,18,8); tv.setSpacing(10)
    ctx=QVBoxLayout(); ctx.setSpacing(0); self.v21_crumb=QLabel("DPN Aqua Labs  /  Overview"); self.v21_crumb.setStyleSheet("font-weight:850"); ctx.addWidget(self.v21_crumb); self.v21_context=QLabel(PAGE_SUB["Dashboard"]); self.v21_context.setObjectName("pageContext"); ctx.addWidget(self.v21_context); tv.addLayout(ctx); tv.addStretch()
    self.global_search=QLineEdit(); self.global_search.setObjectName("globalSearch"); self.global_search.setPlaceholderText("Search products, customers, sales…   Ctrl+K"); self.global_search.setMaximumWidth(270 if getattr(self,"_v21_compact_shell",False) else 430); self.global_search.returnPressed.connect(self.global_search_action); tv.addWidget(self.global_search)
    command=_button("⌘" if getattr(self,"_v21_compact_shell",False) else "⌘  Commands",self.command_palette_v21,"secondary"); command.setToolTip("Command palette  Ctrl+Shift+P"); tv.addWidget(command)
    quick=QToolButton(); quick.setText("＋" if getattr(self,"_v21_compact_shell",False) else "＋ Create"); quick.setPopupMode(QToolButton.InstantPopup); quick.setObjectName("secondary"); qm=QMenu(quick)
    entries=[("New sale",lambda:self.go("POS")),("New customer",self.add_customer),("New product",self.add_product),("Special order",self.new_special_order),("New supplier",self.add_supplier)]
    for text,slot in entries:
        a=QAction(text,quick); a.triggered.connect(slot); qm.addAction(a)
    quick.setMenu(qm); tv.addWidget(quick)
    self.v21_alert_btn=_button("△ 0",lambda:self.go("Alerts"),"secondary"); self.v21_alert_btn.setToolTip("Open alerts"); tv.addWidget(self.v21_alert_btn)
    self.v21_clock=QLabel(); self.v21_clock.setObjectName("statusPill"); tv.addWidget(self.v21_clock); cv.addWidget(top)

    # Context strip: frequently used actions stay one click away.
    sub=QFrame(); sub.setObjectName("subbar"); sh=QHBoxLayout(sub); sh.setContentsMargins(18,5,18,5); sh.setSpacing(6); self.v21_location=QLabel("WORKSPACE"); self.v21_location.setObjectName("eyebrow"); sh.addWidget(self.v21_location); sh.addStretch()
    for text,key in [("Register","POS"),("Inventory","Inventory"),("Orders","Orders"),("Tank Control","Tank Control")]: sh.addWidget(_button(text,lambda checked=False,k=key:self.go(k),"secondary"))
    cv.addWidget(sub)
    self.stack=QStackedWidget(); self.pages={}; cv.addWidget(self.stack,1)
    foot=QFrame(); foot.setObjectName("statusbar"); fv=QHBoxLayout(foot); fv.setContentsMargins(16,5,16,5); self.v21_system=QLabel("●  SYSTEM READY"); self.v21_system.setObjectName("pageContext"); fv.addWidget(self.v21_system); fv.addStretch(); self.v21_hint=QLabel("F2 Register  •  F3 Customers  •  F4 Inventory  •  F8 Orders  •  Ctrl+K Search  •  Ctrl+Shift+P Commands"); self.v21_hint.setObjectName("pageContext"); fv.addWidget(self.v21_hint); cv.addWidget(foot)
    rl.addWidget(content,1); self.setCentralWidget(root)

    pages=["Dashboard","POS","Customers","Orders","Loyalty","Inventory","Livestock","Tanks","Purchasing","Suppliers","Cash Drawer","Returns","Time Clock","End of Day","Reports","Tank Control","Emergency Center","History","Devices","Device Provisioning","Equipment","Thresholds","Alerts","Automation","Notifications","Maintenance","Employees","Permissions","Audit Log","System Setup","Backups","Recovery"]
    for n in pages: self.add(n,self.page(n))
    self.go("Dashboard")
    if getattr(self,"_v21_compact_shell",False):
        self.v21_context.setVisible(False);self.v21_hint.setVisible(False);self.toggle_sidebar_v21()
    self._v21_clock_timer=QTimer(self); self._v21_clock_timer.timeout.connect(self._v21_tick); self._v21_clock_timer.start(1000); self._v21_tick()
    try:
        QShortcut(QKeySequence("Ctrl+Shift+P"),self,activated=self.command_palette_v21)
        QShortcut(QKeySequence("F6"),self,activated=lambda:self.search.setFocus() if hasattr(self,"search") and self.current_page=="POS" else None)
        QShortcut(QKeySequence("Ctrl+H"),self,activated=lambda:self.hold_sale() if self.current_page=="POS" else None)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def tick_v21(self):
    if hasattr(self,"v21_clock"): self.v21_clock.setText(datetime.now().strftime("%a %b %d   %I:%M %p"))


def toggle_sidebar_v21(self):
    self._v21_sidebar_collapsed=not getattr(self,"_v21_sidebar_collapsed",False); collapsed=self._v21_sidebar_collapsed
    self.v21_side.setFixedWidth(76 if collapsed else 252); self.v21_brand.setVisible(not collapsed); self.v21_edition.setVisible(not collapsed); self.v21_user_text.setVisible(not collapsed); self.v21_nav_search.setVisible(not collapsed); self.v21_new_sale.setText("＋" if collapsed else "＋  NEW SALE    F2"); self.v21_new_sale.setToolTip("New Sale (F2)")
    self.v21_collapse.setText("›" if collapsed else "‹")
    for cap in self._v21_group_labels: cap.setVisible(not collapsed)
    for b,icon,label,key,cap in self._v21_nav_meta: b.setText(icon if collapsed else f"{icon}   {label}"); b.setToolTip(f"{label}\n{PAGE_SUB.get(key,'')}")


def command_palette_v21(self):
    d=QDialog(self); d.setWindowTitle("DPN Aqua Labs — Command Palette"); fit_dialog_to_screen(d,self,640,560,minimum_width=340,minimum_height=320); v=QVBoxLayout(d); v.setContentsMargins(16,16,16,16); v.setSpacing(10)
    t=QLabel("COMMAND PALETTE"); t.setObjectName("eyebrow"); v.addWidget(t); q=QLineEdit(); q.setPlaceholderText("Type a workspace or action…"); v.addWidget(q); lst=QListWidget(); v.addWidget(lst,1)
    commands=[]
    for group,items in NAV_GROUPS:
        for icon,label,key in items:
            if _allowed(self,key): commands.append((f"{icon}  {label}",PAGE_SUB.get(key,""),lambda k=key:self.go(k)))
    commands += [("＋  New sale","Start a register transaction",lambda:self.go("POS")),("＋  New customer","Create a customer profile",self.add_customer),("＋  New product","Add an inventory item",self.add_product),("＋  Special order","Create a customer special order",self.new_special_order),("⌕  Global search","Search products, customers and sales",lambda:self.global_search.setFocus())]
    def render(text=""):
        needle=text.strip().lower(); lst.clear()
        for title,desc,slot in commands:
            if not needle or needle in title.lower() or needle in desc.lower():
                item=QListWidgetItem(f"{title}\n    {desc}"); item.setData(Qt.UserRole,slot); lst.addItem(item)
        if lst.count(): lst.setCurrentRow(0)
    def run():
        item=lst.currentItem()
        if not item:return
        slot=item.data(Qt.UserRole); d.accept(); slot()
    q.textChanged.connect(render); q.returnPressed.connect(run); lst.itemDoubleClicked.connect(lambda *_:run()); render(); q.setFocus(); d.exec()


def go_v21(self,n):
    self._v21_old_go(n)
    if n in self.pages:
        label="Overview" if n=="Dashboard" else n
        if hasattr(self,"v21_crumb"): self.v21_crumb.setText(f"DPN Aqua Labs  /  {label}")
        if hasattr(self,"v21_context"): self.v21_context.setText(PAGE_SUB.get(n,"Store operations workspace"))
        if hasattr(self,"v21_location"): self.v21_location.setText(label.upper())


def modern_table_v21(self,headers,stretch_last=True):
    t=QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers); t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection); t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.verticalHeader().setVisible(False); t.verticalHeader().setDefaultSectionSize(41); t.setShowGrid(False); t.setWordWrap(False); t.setCornerButtonEnabled(False); t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel); t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    h=t.horizontalHeader(); h.setMinimumSectionSize(76); h.setSectionResizeMode(QHeaderView.ResizeToContents)
    if stretch_last and headers:h.setSectionResizeMode(len(headers)-1,QHeaderView.Stretch)
    return t


def page_shell_v21(self,title,subtitle,actions=None):
    w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(22,18,22,24); l.setSpacing(13)
    header=QHBoxLayout(); copy=QVBoxLayout(); copy.setSpacing(2); ey=QLabel("DPN AQUA LABS  •  RETAIL OPERATIONS"); ey.setObjectName("eyebrow"); copy.addWidget(ey); t=QLabel(title); t.setObjectName("title"); copy.addWidget(t); s=QLabel(subtitle); s.setObjectName("subtitle"); s.setWordWrap(True); copy.addWidget(s); header.addLayout(copy,1)
    if actions:
        for text,slot,kind in actions: header.addWidget(_button(text,slot,kind or "secondary"))
    l.addLayout(header); return w,l


def panel_v21(self,title,subtitle=""):
    f=QFrame(); f.setObjectName("panel"); v=QVBoxLayout(f); v.setContentsMargins(15,13,15,15); v.setSpacing(9); row=QHBoxLayout(); x=QLabel(title); x.setObjectName("section"); row.addWidget(x); row.addStretch(); v.addLayout(row)
    if subtitle: y=QLabel(subtitle); y.setObjectName("subtitle"); y.setWordWrap(True); v.addWidget(y)
    return f,v


def stat_card_v21(self,title,value="—",caption="",accent=False):
    f=QFrame(); f.setObjectName("metricCard"); v=QVBoxLayout(f); v.setContentsMargins(15,13,15,13); v.setSpacing(3); a=QLabel(title.upper()); a.setObjectName("eyebrow"); v.addWidget(a); m=QLabel(value); m.setObjectName("metricPurple" if accent else "metric"); v.addWidget(m); c=QLabel(caption); c.setObjectName("subtitle"); c.setWordWrap(True); v.addWidget(c); return f,m


def dashboard_v21(self):
    w,l=self.page_shell("Store Command Center","A role-aware home screen for sales, fulfillment, inventory, staff and aquarium life-support")
    hero=QFrame(); hero.setObjectName("hero"); hv=QHBoxLayout(hero); hv.setContentsMargins(20,16,20,16); hv.setSpacing(12)
    left=QVBoxLayout(); ey=QLabel("LIVE OPERATING STATE"); ey.setObjectName("eyebrow"); left.addWidget(ey); self.v19_business_state=QLabel("CHECKING STORE STATUS…"); self.v19_business_state.setStyleSheet("font-size:24px;font-weight:900"); left.addWidget(self.v19_business_state); desc=QLabel("Start common work here. Retail and aquarium exceptions are surfaced automatically so staff do not need to hunt through menus."); desc.setObjectName("subtitle"); desc.setWordWrap(True); left.addWidget(desc); hv.addLayout(left,1)
    for text,slot,kind in [("New Sale  F2",lambda:self.go("POS"),"primary"),("New Customer",self.add_customer,"secondary"),("Special Order",self.new_special_order,"secondary"),("Receive Stock",lambda:self.go("Purchasing"),"secondary")]: hv.addWidget(_button(text,slot,kind))
    l.addWidget(hero)
    cards=QHBoxLayout();
    a,self.m1=self.stat_card("Today's Revenue","$0.00","Completed sales",True);cards.addWidget(a)
    b,self.v19_avg_ticket=self.stat_card("Avg Ticket","$0.00","Today");cards.addWidget(b)
    c,self.m2=self.stat_card("Units On Hand","0","Retail inventory");cards.addWidget(c)
    d,self.m3=self.stat_card("Low Stock","0","Needs replenishment");cards.addWidget(d)
    e,self.v19_open_orders=self.stat_card("Open Orders","0","Customer commitments");cards.addWidget(e)
    f,self.m4=self.stat_card("Open Alerts","0","Aquarium + facility");cards.addWidget(f); l.addLayout(cards)
    quick=QHBoxLayout();
    for text,sub,key in [("▣  Register","Scan and checkout","POS"),("▤  Inventory","Stock and receiving","Inventory"),("◎  Customers","Profiles and history","Customers"),("◫  Orders","Deposits and pickup","Orders"),("◉  Tank Control","Life-support status","Tank Control")]:
        b=QPushButton(f"{text}\n{sub}"); b.setObjectName("quickAction"); b.clicked.connect(lambda checked=False,k=key:self.go(k)); quick.addWidget(b)
    l.addLayout(quick)
    split=QSplitter(Qt.Horizontal); split.setChildrenCollapsible(False); a,av=self.panel("Priority Work Queue","Double-click an item to jump directly to the responsible workspace"); self.v19_tasks=self.modern_table(["Priority","Area","Task","Status"]); self.v19_tasks.doubleClicked.connect(lambda *_:self._v20_open_task()); av.addWidget(self.v19_tasks); split.addWidget(a); b,bv=self.panel("Recent Store Activity","Sales and customer orders, newest first"); self.recent_sales=self.modern_table(["Activity","Time","Customer","Status","Total"]); bv.addWidget(self.recent_sales); split.addWidget(b); split.setSizes([600,760]); l.addWidget(split,1)
    fac,fv=self.panel("Aquarium Life-Support","Facility status remains visible to retail staff at all times."); bar=QHBoxLayout(); self.health=QLabel("FACILITY STATUS: CHECKING"); self.health.setObjectName("statusPill"); bar.addWidget(self.health); bar.addStretch(); bar.addWidget(_button("Tank Control",lambda:self.go("Tank Control"))); bar.addWidget(_button("Emergency Center",lambda:self.go("Emergency Center"),"danger")); fv.addLayout(bar); self.tanks_grid=self.modern_table(["Tank","Location","Temp","pH","Salinity","Water","Status"]); self.tanks_grid.setMaximumHeight(225); fv.addWidget(self.tanks_grid); l.addWidget(fac); return w


def pos_v21(self):
    w,l=self.page_shell("POS Register","A guided checkout workspace optimized for barcode scanning, fast product lookup and customer service")
    rb=QFrame(); rb.setObjectName("registerBar"); r=QHBoxLayout(rb); r.setContentsMargins(14,9,14,9); r.setSpacing(8); self.v19_drawer_badge=QLabel("DRAWER: CHECKING"); self.v19_drawer_badge.setObjectName("warnBadge"); r.addWidget(self.v19_drawer_badge); op=QLabel(f"OPERATOR  {self.e.name}"); op.setObjectName("statusPill"); r.addWidget(op); self.held_badge=QLabel("0 HELD"); self.held_badge.setObjectName("statusPill"); r.addWidget(self.held_badge); r.addStretch(); r.addWidget(_button("Recall Sale",self.recall_sale)); r.addWidget(_button("Hold Sale  Ctrl+H",self.hold_sale)); r.addWidget(_button("Clear",self.clear_sale,"danger")); l.addWidget(rb)
    split=QSplitter(Qt.Horizontal); split.setChildrenCollapsible(False)
    catalog,cl=self.panel("Sell Products","Scan first. Search and filters are available when a barcode is not convenient."); scanrow=QHBoxLayout(); self.search=QLineEdit(); self.search.setObjectName("scanner"); self.search.setPlaceholderText("Scan barcode, enter SKU, or type product name…    F6 focuses scanner"); self.search.returnPressed.connect(self.smart_add_cart); scanrow.addWidget(self.search,1); add=_button("Add Selected",self.pos_add_selected_v18,"primary"); scanrow.addWidget(add); cl.addLayout(scanrow)
    filters=QHBoxLayout(); self.pos_category=QComboBox(); self.pos_category.addItem("All Categories"); self.pos_category.currentTextChanged.connect(self.filter_pos_products); filters.addWidget(self.pos_category); self.pos_stock=QComboBox(); self.pos_stock.addItems(["All Inventory","In Stock","Low Stock"]); self.pos_stock.currentTextChanged.connect(self.filter_pos_products); filters.addWidget(self.pos_stock); filters.addStretch(); filters.addWidget(_button("Inventory",lambda:self.go("Inventory"))); cl.addLayout(filters)
    self.pos_products=self.modern_table(["SKU","Product","Category","Price","Stock"]); self.pos_products.doubleClicked.connect(self.pos_add_selected_v18); cl.addWidget(self.pos_products,1); split.addWidget(catalog)
    sale,sl=self.panel("Current Sale","Attach a customer when needed, verify the basket, then choose payment."); customer_card=QFrame(); customer_card.setObjectName("accountCard"); cv=QVBoxLayout(customer_card); crow=QHBoxLayout(); self.customer=QComboBox(); self.customer.setMinimumWidth(240); self.customer.currentIndexChanged.connect(self.update_customer_account_card); crow.addWidget(self.customer,1); crow.addWidget(_button("＋ Customer",self.add_customer)); cv.addLayout(crow); self.v19_customer_summary=QLabel("Walk-in customer • no loyalty account"); self.v19_customer_summary.setWordWrap(True); self.v19_customer_summary.setObjectName("subtitle"); cv.addWidget(self.v19_customer_summary); sl.addWidget(customer_card)
    self.pc=self.modern_table(["Item","Qty","Price","Line Total"]); self.pc.setMinimumHeight(270); sl.addWidget(self.pc,1); qty=QHBoxLayout(); qty.addWidget(_button("− Qty",lambda:self.change_cart_qty(-1))); qty.addWidget(_button("＋ Qty",lambda:self.change_cart_qty(1))); qty.addWidget(_button("Remove",self.remove_cart_item,"danger")); qty.addStretch(); self.cart_count=QLabel("0 items"); self.cart_count.setObjectName("statusPill"); qty.addWidget(self.cart_count); sl.addLayout(qty)
    checkout=QFrame(); checkout.setObjectName("checkoutCard"); ch=QVBoxLayout(checkout); opts=QHBoxLayout(); opts.addWidget(QLabel("Sale discount")); self.disc=QDoubleSpinBox(); self.disc.setRange(0,100); self.disc.setSuffix("%"); self.disc.valueChanged.connect(self.render_v19); opts.addWidget(self.disc); opts.addStretch(); ch.addLayout(opts); totals=QGridLayout(); totals.setHorizontalSpacing(18); totals.addWidget(QLabel("Subtotal"),0,0); self.pos_sub=QLabel("$0.00"); totals.addWidget(self.pos_sub,0,1,Qt.AlignRight); totals.addWidget(QLabel("Discount"),1,0); self.pos_discount=QLabel("$0.00"); totals.addWidget(self.pos_discount,1,1,Qt.AlignRight); totals.addWidget(QLabel("Tax"),2,0); self.pos_tax=QLabel("$0.00"); totals.addWidget(self.pos_tax,2,1,Qt.AlignRight); total_title=QLabel("TOTAL"); total_title.setStyleSheet("font-size:16px;font-weight:900"); totals.addWidget(total_title,3,0); self.total=QLabel("$0.00"); self.total.setStyleSheet("font-size:30px;font-weight:900;color:#C4A7FF"); totals.addWidget(self.total,3,1,Qt.AlignRight); ch.addLayout(totals); sl.addWidget(checkout)
    pays=QGridLayout(); pays.setSpacing(7); pays.addWidget(_button("Cash",lambda:self.checkout_v19("Cash"),"paymentPrimary"),0,0); pays.addWidget(_button("Card",lambda:self.checkout_v19("Card"),"payment"),0,1); pays.addWidget(_button("Store Credit",lambda:self.checkout_v19("Store Credit"),"payment"),1,0); pays.addWidget(_button("Gift Card / Other",lambda:self.checkout_v19(None),"payment"),1,1); sl.addLayout(pays); split.addWidget(sale); split.setSizes([850,590]); l.addWidget(split,1); return w


def employees_v21(self):
    w,l=self.page_shell("Team & User Management","Manage individual employee identities, sign-in status and role assignment from one controlled workspace",[("＋ New User",self.add_employee,"primary")])
    cards=QHBoxLayout(); a,self.emp_active=self.stat_card("Active Users","0","Can sign in",True); cards.addWidget(a); b,self.emp_admin=self.stat_card("Administrators","0","Full access"); cards.addWidget(b); c,self.emp_disabled=self.stat_card("Disabled","0","Sign-in blocked"); cards.addWidget(c); d,self.v21_staff_on=self.stat_card("Clocked In","0","Currently working"); cards.addWidget(d); l.addLayout(cards)
    bar=QFrame(); bar.setObjectName("command"); bh=QHBoxLayout(bar); bh.setContentsMargins(12,9,12,9); self.employee_search=QLineEdit(); self.employee_search.setPlaceholderText("Search employee name, username or role…"); self.employee_search.setClearButtonEnabled(True); self.employee_search.textChanged.connect(self.refresh); bh.addWidget(self.employee_search,1); role=QComboBox(); role.addItems(["All Roles","Admin","Manager","Cashier"]); self.v21_role_filter=role; role.currentTextChanged.connect(self.refresh); bh.addWidget(role); bh.addWidget(_button("Edit",self.edit_employee)); bh.addWidget(_button("Reset PIN",self.reset_employee_pin)); bh.addWidget(_button("Enable / Disable",self.toggle_employee)); bh.addWidget(_button("Permissions",lambda:self.go("Permissions"))); l.addWidget(bar)
    f,v=self.panel("Employee Directory","Every employee should use an individual account. Disable accounts instead of sharing or reusing credentials."); self.et=self.modern_table(["ID","Username","Employee","Role","Status","Access Scope"]); self.et.doubleClicked.connect(self.edit_employee); v.addWidget(self.et); l.addWidget(f,1); return w


def page_v21(self,n):
    if n=="Dashboard": return dashboard_v21(self)
    if n=="POS": return pos_v21(self)
    if n=="Employees": return employees_v21(self)
    return self._v21_old_page(n)


def refresh_v21(self,*args,**kwargs):
    # Existing refresh stack is deliberately retained; shell/UI metrics are defensive.
    self._v21_old_refresh(*args,**kwargs)
    try:
        with Session() as s:
            alerts=s.query(Alert).filter_by(acknowledged=False).count(); drawer=s.query(CashSession).filter_by(status="OPEN").first(); clocked=0
            try:
                from .db import TimeEntry
                clocked=s.query(TimeEntry).filter_by(status="OPEN").count()
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            if hasattr(self,"v21_alert_btn"): self.v21_alert_btn.setText(f"△ {alerts}")
            if hasattr(self,"v21_system"): self.v21_system.setText(("● REGISTER OPEN" if drawer else "● REGISTER CLOSED")+(f"   •   {alerts} ALERT(S)" if alerts else "   •   SYSTEMS NOMINAL"))
            if hasattr(self,"v21_staff_on"): self.v21_staff_on.setText(str(clocked))
            # v2.1 role filter supplements the existing employee search without changing DB logic.
            if hasattr(self,"et") and hasattr(self,"v21_role_filter"):
                q=self.employee_search.text().strip().lower() if hasattr(self,"employee_search") else ""; rf=self.v21_role_filter.currentText(); rows=s.query(Employee).order_by(Employee.name).all(); rows=[x for x in rows if (not q or q in f"{x.username} {x.name} {x.role}".lower()) and (rf=="All Roles" or x.role==rf)]; self.et.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    scope={"Admin":"Full system","Manager":"Store operations","Cashier":"Front counter"}.get(x.role,"Role based"); vals=[x.id,x.username,x.name,x.role,"ACTIVE" if x.active else "DISABLED",scope]
                    for c,val in enumerate(vals): _set_item(self.et,r,c,val,x.id if c==0 else None)
                if hasattr(self,"emp_active"): self.emp_active.setText(str(sum(x.active for x in rows)))
                if hasattr(self,"emp_admin"): self.emp_admin.setText(str(sum(x.role=="Admin" for x in rows)))
                if hasattr(self,"emp_disabled"): self.emp_disabled.setText(str(sum(not x.active for x in rows)))
    except Exception as ex:
        print("v2.1 shell refresh warning:",ex)


def apply_modern_ui_v21(Main):
    mod=__import__(Main.__module__,fromlist=["*"])
    if V21_STYLE not in mod.STYLE: mod.STYLE += V21_STYLE
    Main._v21_old_go=Main.go; Main._v21_old_refresh=Main.refresh; Main._v21_old_page=Main.page
    Main.build=build_v21; Main.go=go_v21; Main.page=page_v21; Main.modern_table=modern_table_v21; Main.page_shell=page_shell_v21; Main.panel=panel_v21; Main.stat_card=stat_card_v21; Main.dashboard=dashboard_v21; Main.pos=pos_v21; Main.refresh=refresh_v21
    Main.toggle_sidebar_v21=toggle_sidebar_v21; Main.command_palette_v21=command_palette_v21; Main._v21_tick=tick_v21
    old_init=Main.__init__
    def init_v21(self,*a,**kw):
        old_init(self,*a,**kw)
        # The v2.1 shell owns the visible clock. Stop the older base timer so
        # only one one-second UI clock wakes the event loop.
        legacy=getattr(self,"_ui_clock_timer",None)
        if legacy is not None and legacy is not getattr(self,"_v21_clock_timer",None):
            try:legacy.stop()
            except Exception as exc:_LOG.debug("Could not stop legacy UI clock timer",exc_info=exc)
    Main.__init__=init_v21
