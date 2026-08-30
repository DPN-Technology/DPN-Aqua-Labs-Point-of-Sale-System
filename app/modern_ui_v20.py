"""DPN Aqua Labs v2.0 UI shell.

A presentation/workflow layer over the proven v1.9 retail functionality.  It
intentionally leaves the retail/database logic in v1.8/v1.9 intact while
replacing the application shell and common UI primitives so every screen uses
the same modern interaction model.
"""
import logging
from pathlib import Path
from datetime import datetime
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap


_LOG = logging.getLogger(__name__)
V20_STYLE = r'''
/* v2.0 workspace shell */
QMainWindow,QWidget{background:#090A0F;color:#F8F7FC;font-family:'Segoe UI Variable','Segoe UI';font-size:13px}
QFrame#side{background:#0C0D13;border-right:1px solid #242630}
QFrame#topbar{background:#0D0E14;border-bottom:1px solid #242630}
QFrame#statusbar{background:#0B0C11;border-top:1px solid #20222B}
QFrame#hero{background:#12131B;border:1px solid #30333E;border-radius:18px}
QFrame#card{background:#12131A;border:1px solid #292C36;border-radius:14px}
QFrame#panel{background:#111219;border:1px solid #292C36;border-radius:14px}
QFrame#command{background:#101119;border:1px solid #343744;border-radius:12px}
QFrame#accountCard{background:#11121A;border:1px solid #343744;border-radius:12px}
QFrame#registerBar{background:#11121A;border:1px solid #343744;border-radius:13px}
QFrame#attention{background:#21180D;border:1px solid #594118;border-radius:13px}
QFrame#metricCard{background:#12131A;border:1px solid #292C36;border-radius:14px}
QFrame#metricCard:hover{border-color:#5B4B7C;background:#15151F}
QLabel#title{font-size:27px;font-weight:800;color:#FAFAFC}
QLabel#subtitle{font-size:12px;color:#989BA7}
QLabel#metric{font-size:29px;font-weight:800;color:#FAFAFC}
QLabel#metricPurple{font-size:29px;font-weight:800;color:#B794F6}
QLabel#brand{font-size:17px;font-weight:900;color:#FAFAFC}
QLabel#eyebrow{font-size:10px;font-weight:900;color:#B794F6;letter-spacing:1px}
QLabel#section{font-size:15px;font-weight:800;color:#F7F7FB}
QLabel#pageContext{font-size:11px;color:#8D90A0}
QLabel#navSection{font-size:9px;font-weight:900;color:#666A78;padding:12px 10px 4px;letter-spacing:1px}
QLabel#statusPill{background:#171821;border:1px solid #30333F;border-radius:10px;padding:5px 9px;color:#B9BBC4;font-size:11px;font-weight:700}
QPushButton{background:#171821;color:#F4F2F8;border:1px solid #30333F;border-radius:9px;padding:8px 13px;min-height:22px;font-weight:650}
QPushButton:hover{background:#211B31;border-color:#8B5CF6}
QPushButton:pressed{background:#39275C}
QPushButton#primary{background:#7C3AED;border:1px solid #8B5CF6;color:#FFF;font-weight:800}
QPushButton#primary:hover{background:#8B5CF6}
QPushButton#secondary{background:#14151C;border:1px solid #30333F}
QPushButton#nav{text-align:left;padding:9px 11px;border:0;background:transparent;border-radius:9px;color:#A8ABB7;font-weight:650;min-height:24px}
QPushButton#nav:hover{background:#171821;color:#FFF}
QPushButton#nav:checked{background:#251A3C;color:#FFF;border-left:3px solid #9B72F2;padding-left:8px}
QPushButton#nav:disabled{color:#4E515B}
QPushButton#iconButton{background:#14151C;border:1px solid #2C2F39;border-radius:9px;padding:7px 10px;min-width:30px}
QPushButton#danger{background:#301519;border-color:#55252B;color:#FCA5A5}
QPushButton#success{background:#10271A;border-color:#245B3A;color:#86EFAC}
QPushButton#payment,QPushButton#paymentPrimary{min-height:45px;font-size:14px;font-weight:800}
QPushButton#paymentPrimary{background:#7C3AED;border-color:#8B5CF6}
QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox,QDateEdit,QDateTimeEdit{background:#0E0F15;color:#F8F7FC;border:1px solid #30333D;border-radius:9px;padding:8px 10px;min-height:22px}
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus,QDateEdit:focus,QDateTimeEdit:focus{border:1px solid #8B5CF6;background:#11121A}
QLineEdit#globalSearch{background:#12131A;border:1px solid #343744;border-radius:11px;padding:9px 13px;min-height:24px}
QTableWidget{background:#111219;border:1px solid #292C36;border-radius:11px;gridline-color:transparent;alternate-background-color:#14151D;selection-background-color:#2C2141;selection-color:#FFF;outline:none}
QTableWidget::item{padding:8px;border-bottom:1px solid #20222B}
QTableWidget::item:selected{border-left:2px solid #9B72F2}
QHeaderView::section{background:#15161E;color:#AEB0BA;padding:9px 8px;border:none;border-bottom:1px solid #30333D;font-weight:750}
QTabWidget::pane{border:1px solid #292C36;border-radius:11px;background:#111219;top:-1px}
QTabBar::tab{background:#0F1016;color:#90939F;padding:10px 16px;border:1px solid #272A33;border-bottom:none;min-width:90px}
QTabBar::tab:selected{background:#17131F;color:#FFF;border-top:2px solid #9B72F2}
QScrollArea{border:none;background:transparent}
QScrollBar:vertical{background:#0B0C11;width:9px;margin:2px;border-radius:4px}
QScrollBar::handle:vertical{background:#343641;border-radius:4px;min-height:35px}
QScrollBar::handle:vertical:hover{background:#7656B8}
QScrollBar:horizontal{background:#0B0C11;height:9px}
QScrollBar::handle:horizontal{background:#343641;border-radius:4px;min-width:35px}
QSplitter::handle{background:#20222A;width:2px;height:2px}
QMenu{background:#14151C;color:#F8F7FC;border:1px solid #343744;padding:6px;border-radius:8px}
QMenu::item{padding:7px 24px 7px 10px;border-radius:6px}
QMenu::item:selected{background:#2B2040}
QToolTip{background:#181922;color:#FFF;border:1px solid #434653;padding:6px}
'''

NAV_GROUPS = [
    ("CORE", [("⌂", "Overview", "Dashboard"),("▣", "Register", "POS"),("◎", "Customers", "Customers"),("◫", "Orders", "Orders"),("◇", "Loyalty", "Loyalty")]),
    ("MERCHANDISE", [("▤", "Inventory", "Inventory"),("◈", "Livestock", "Livestock"),("⇩", "Purchasing", "Purchasing"),("⌁", "Suppliers", "Suppliers")]),
    ("STORE", [("▰", "Cash Management", "Cash Drawer"),("↶", "Returns", "Returns"),("◷", "Time Clock", "Time Clock"),("✓", "End of Day", "End of Day"),("▥", "Reports", "Reports")]),
    ("AQUARIUM", [("≈", "Tank Overview", "Tanks"),("◉", "Tank Control", "Tank Control"),("!", "Emergency Center", "Emergency Center"),("⌁", "Devices", "Devices"),("⚙", "Equipment", "Equipment"),("≋", "Thresholds", "Thresholds"),("△", "Alerts", "Alerts"),("↯", "Automation", "Automation"),("◌", "Maintenance", "Maintenance")]),
    ("ADMIN", [("♙", "Team & Users", "Employees"),("◆", "Permissions", "Permissions"),("≡", "Audit Log", "Audit Log"),("⚙", "System Setup", "System Setup"),("⇧", "Backups", "Backups"),("↺", "Recovery", "Recovery"),("◫", "History", "History")]),
]

PAGE_SUB = {
    "Dashboard":"Live retail and life-support operations",
    "POS":"Fast checkout and customer service",
    "Customers":"Profiles, history, loyalty and account value",
    "Orders":"Deposits, special orders and fulfillment",
    "Loyalty":"Rewards, store credit and gift cards",
    "Inventory":"Catalog, stock, pricing and replenishment",
    "Livestock":"Specimen intake, status and availability",
    "Purchasing":"Reorder, receive and track purchase orders",
    "Suppliers":"Vendor directory and account references",
    "Cash Drawer":"Register sessions and reconciliation",
    "Returns":"Find transactions and process controlled refunds",
    "Time Clock":"Shift attendance and hours",
    "End of Day":"Daily financial close and audit snapshot",
    "Reports":"Sales, margin, product, customer and staff analytics",
    "Tanks":"Aquarium system overview",
    "Tank Control":"Live water parameters and system health",
    "Emergency Center":"Critical aquarium response workspace",
    "Devices":"Connected controllers and telemetry devices",
    "Equipment":"Life-support equipment control",
    "Thresholds":"Safe operating ranges and alarms",
    "Alerts":"Open facility notifications",
    "Automation":"Rules and response automation",
    "Maintenance":"Preventive maintenance schedule",
    "Employees":"Accounts, roles and access",
    "Permissions":"Role authorization matrix",
    "Audit Log":"Immutable operational activity trail",
    "System Setup":"Facility and integration configuration",
    "Backups":"Data protection and restore points",
    "Recovery":"Recovery validation and drills",
    "History":"Historical telemetry and records",
}


def _button(text, slot=None, kind="secondary"):
    b=QPushButton(text);b.setObjectName(kind)
    if slot:b.clicked.connect(slot)
    return b


def build_v20(self):
    root=QWidget();rl=QHBoxLayout(root);rl.setContentsMargins(0,0,0,0);rl.setSpacing(0)
    # Sidebar
    side=QFrame();side.setObjectName("side");side.setFixedWidth(238);sv=QVBoxLayout(side);sv.setContentsMargins(12,12,10,10);sv.setSpacing(6)
    brand=QHBoxLayout();logo=Path(__file__).resolve().parents[1]/"assets"/"dpn_aqua_labs_logo.png"
    if logo.exists():
        pm=QPixmap(str(logo)).scaled(43,43,Qt.KeepAspectRatio,Qt.SmoothTransformation);img=QLabel();img.setPixmap(pm);brand.addWidget(img)
    bt=QVBoxLayout();name=QLabel("DPN AQUA LABS");name.setObjectName("brand");bt.addWidget(name);edition=QLabel("POS • OPERATIONS");edition.setObjectName("eyebrow");bt.addWidget(edition);brand.addLayout(bt);brand.addStretch();sv.addLayout(brand)

    quick=QLineEdit();quick.setPlaceholderText("Find a section…");quick.setClearButtonEnabled(True);sv.addWidget(quick)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);host=QWidget();nv=QVBoxLayout(host);nv.setContentsMargins(0,0,3,0);nv.setSpacing(2)
    self.nav_buttons={};self._nav_meta=[]
    for group,items in NAV_GROUPS:
        cap=QLabel(group);cap.setObjectName("navSection");nv.addWidget(cap)
        for icon,label,key in items:
            b=QPushButton(f"{icon}   {label}");b.setObjectName("nav");b.setCheckable(True);b.setToolTip(PAGE_SUB.get(key,label));b.clicked.connect(lambda checked=False,k=key:self.go(k));self.nav_buttons[key]=b;self._nav_meta.append((b,label,key,cap))
            if self.e.role=="Cashier" and key not in {"Dashboard","POS","Customers","Orders","Loyalty","Inventory","Livestock","Returns","Cash Drawer","Time Clock"}:b.setEnabled(False)
            if self.e.role=="Manager" and key in {"Permissions","Backups","Recovery","System Setup"}:b.setEnabled(False)
            nv.addWidget(b)
    nv.addStretch();scroll.setWidget(host);sv.addWidget(scroll,1)
    def filter_nav(text):
        q=text.strip().lower()
        for b,label,key,cap in self._nav_meta:b.setVisible(not q or q in label.lower() or q in key.lower())
        # Keep captions only if they still have a visible child until next caption.
        for i in range(nv.count()):
            w=nv.itemAt(i).widget()
            if isinstance(w,QLabel) and w.objectName()=="navSection":
                vis=False
                for j in range(i+1,nv.count()):
                    x=nv.itemAt(j).widget()
                    if isinstance(x,QLabel) and x.objectName()=="navSection":break
                    if isinstance(x,QPushButton) and x.isVisible():vis=True;break
                w.setVisible(vis or not q)
    quick.textChanged.connect(filter_nav)
    user=QFrame();user.setObjectName("command");uv=QHBoxLayout(user);uv.setContentsMargins(9,8,9,8);avatar=QLabel(self.e.name[:1].upper());avatar.setAlignment(Qt.AlignCenter);avatar.setFixedSize(32,32);avatar.setStyleSheet("background:#342154;border:1px solid #6747A1;border-radius:16px;font-weight:900");uv.addWidget(avatar);ut=QVBoxLayout();un=QLabel(self.e.name);un.setStyleSheet("font-weight:800");ur=QLabel(self.e.role);ur.setObjectName("subtitle");ut.addWidget(un);ut.addWidget(ur);uv.addLayout(ut,1);out=_button("↪",self.sign_out,"iconButton");out.setToolTip("Sign out");uv.addWidget(out);sv.addWidget(user);rl.addWidget(side)

    # Main workspace
    content=QWidget();cv=QVBoxLayout(content);cv.setContentsMargins(0,0,0,0);cv.setSpacing(0)
    top=QFrame();top.setObjectName("topbar");tv=QHBoxLayout(top);tv.setContentsMargins(18,8,18,8);tv.setSpacing(10)
    ctx=QVBoxLayout();self.v20_crumb=QLabel("DPN Aqua Labs  /  Overview");self.v20_crumb.setStyleSheet("font-weight:800");ctx.addWidget(self.v20_crumb);self.v20_context=QLabel(PAGE_SUB["Dashboard"]);self.v20_context.setObjectName("pageContext");ctx.addWidget(self.v20_context);tv.addLayout(ctx);tv.addStretch()
    self.global_search=QLineEdit();self.global_search.setObjectName("globalSearch");self.global_search.setPlaceholderText("Search product, customer, sale…   Ctrl+K");self.global_search.setMaximumWidth(430);self.global_search.returnPressed.connect(self.global_search_action);tv.addWidget(self.global_search)
    self.v20_alert_btn=_button("Alerts  0",lambda:self.go("Alerts"),"iconButton");tv.addWidget(self.v20_alert_btn);self.v20_clock=QLabel();self.v20_clock.setObjectName("statusPill");tv.addWidget(self.v20_clock);cv.addWidget(top)
    self.stack=QStackedWidget();self.pages={};cv.addWidget(self.stack,1)
    foot=QFrame();foot.setObjectName("statusbar");fv=QHBoxLayout(foot);fv.setContentsMargins(16,5,16,5);self.v20_system=QLabel("●  SYSTEM READY");self.v20_system.setObjectName("pageContext");fv.addWidget(self.v20_system);fv.addStretch();hint=QLabel("F2 Register   •   F3 Customers   •   F4 Inventory   •   F8 Orders   •   Ctrl+K Search");hint.setObjectName("pageContext");fv.addWidget(hint);cv.addWidget(foot)
    rl.addWidget(content,1);self.setCentralWidget(root)
    pages=["Dashboard","POS","Customers","Orders","Loyalty","Inventory","Livestock","Tanks","Purchasing","Suppliers","Cash Drawer","Returns","Time Clock","End of Day","Reports","Tank Control","Emergency Center","History","Devices","Device Provisioning","Equipment","Thresholds","Alerts","Automation","Notifications","Maintenance","Employees","Permissions","Audit Log","System Setup","Backups","Recovery"]
    for n in pages:self.add(n,self.page(n))
    self.go("Dashboard")
    self._v20_clock_timer=QTimer(self);self._v20_clock_timer.timeout.connect(lambda:self.v20_clock.setText(datetime.now().strftime("%a %b %d   %I:%M %p")));self._v20_clock_timer.start(1000);self.v20_clock.setText(datetime.now().strftime("%a %b %d   %I:%M %p"))


def go_v20(self,n):
    self._v20_old_go(n)
    if n in self.pages:
        label="Overview" if n=="Dashboard" else n
        if hasattr(self,"v20_crumb"):self.v20_crumb.setText(f"DPN Aqua Labs  /  {label}")
        if hasattr(self,"v20_context"):self.v20_context.setText(PAGE_SUB.get(n,"Store operations workspace"))


def modern_table_v20(self,headers,stretch_last=True):
    t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.setAlternatingRowColors(True);t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setSelectionMode(QAbstractItemView.SingleSelection);t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.verticalHeader().setVisible(False);t.verticalHeader().setDefaultSectionSize(39);t.setShowGrid(False);t.setSortingEnabled(False);t.setWordWrap(False);t.setCornerButtonEnabled(False)
    h=t.horizontalHeader();h.setMinimumSectionSize(72);h.setSectionResizeMode(QHeaderView.ResizeToContents);h.setStretchLastSection(False)
    if stretch_last and headers:h.setSectionResizeMode(len(headers)-1,QHeaderView.Stretch)
    return t


def page_shell_v20(self,title,subtitle,actions=None):
    w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(22,18,22,24);l.setSpacing(13)
    header=QHBoxLayout();copy=QVBoxLayout();ey=QLabel("DPN AQUA LABS • OPERATIONS");ey.setObjectName("eyebrow");copy.addWidget(ey);t=QLabel(title);t.setObjectName("title");copy.addWidget(t);s=QLabel(subtitle);s.setObjectName("subtitle");s.setWordWrap(True);copy.addWidget(s);header.addLayout(copy,1)
    if actions:
        for text,slot,kind in actions:header.addWidget(_button(text,slot,kind or "secondary"))
    l.addLayout(header)
    return w,l


def panel_v20(self,title,subtitle=""):
    f=QFrame();f.setObjectName("panel");v=QVBoxLayout(f);v.setContentsMargins(15,13,15,15);v.setSpacing(9);row=QHBoxLayout();x=QLabel(title);x.setObjectName("section");row.addWidget(x);row.addStretch();v.addLayout(row)
    if subtitle:y=QLabel(subtitle);y.setObjectName("subtitle");y.setWordWrap(True);v.addWidget(y)
    return f,v


def stat_card_v20(self,title,value="—",caption="",accent=False):
    f=QFrame();f.setObjectName("metricCard");v=QVBoxLayout(f);v.setContentsMargins(15,13,15,13);v.setSpacing(3);a=QLabel(title.upper());a.setObjectName("eyebrow");v.addWidget(a);m=QLabel(value);m.setObjectName("metricPurple" if accent else "metric");v.addWidget(m);c=QLabel(caption);c.setObjectName("subtitle");c.setWordWrap(True);v.addWidget(c);return f,m


def dashboard_v20(self):
    w,l=self.page_shell("Store Command Center","A single operational view for front counter, inventory, customer commitments, staff and aquarium life-support")
    hero=QFrame();hero.setObjectName("hero");hv=QHBoxLayout(hero);hv.setContentsMargins(20,16,20,16);left=QVBoxLayout();ey=QLabel("LIVE OPERATING STATE");ey.setObjectName("eyebrow");left.addWidget(ey);self.v19_business_state=QLabel("CHECKING STORE STATUS…");self.v19_business_state.setStyleSheet("font-size:24px;font-weight:900");left.addWidget(self.v19_business_state);desc=QLabel("Run the store from the actions at right. Critical aquarium conditions remain visible without leaving retail operations.");desc.setObjectName("subtitle");desc.setWordWrap(True);left.addWidget(desc);hv.addLayout(left,1);hv.addWidget(_button("New Sale  F2",lambda:self.go("POS"),"primary"));hv.addWidget(_button("New Order",self.new_special_order));hv.addWidget(_button("Receive Stock",lambda:self.go("Purchasing")));l.addWidget(hero)
    cards=QHBoxLayout();a,self.m1=self.stat_card("Today's Revenue","$0.00","Completed sales",True);cards.addWidget(a);b,self.v19_avg_ticket=self.stat_card("Avg Ticket","$0.00","Today");cards.addWidget(b);c,self.m3=self.stat_card("Low Stock","0","Replenishment needed");cards.addWidget(c);d,self.v19_open_orders=self.stat_card("Open Orders","0","Customer commitments");cards.addWidget(d);e,self.m4=self.stat_card("Open Alerts","0","Life-support + facility");cards.addWidget(e);l.addLayout(cards)
    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False);a,av=self.panel("Operational Queue","Items that deserve attention now");self.v19_tasks=self.modern_table(["Priority","Area","Task","Status"]);self.v19_tasks.doubleClicked.connect(lambda *_:self._v20_open_task());av.addWidget(self.v19_tasks);split.addWidget(a);b,bv=self.panel("Recent Activity","Sales and special orders in chronological order");self.recent_sales=self.modern_table(["Activity","Time","Customer","Status","Total"]);bv.addWidget(self.recent_sales);split.addWidget(b);split.setSizes([570,790]);l.addWidget(split,1)
    fac,fv=self.panel("Aquarium Operations","Retail staff can see life-support state without navigating away.");bar=QHBoxLayout();self.health=QLabel("FACILITY STATUS: CHECKING");self.health.setObjectName("statusPill");bar.addWidget(self.health);bar.addStretch();bar.addWidget(_button("Tank Control",lambda:self.go("Tank Control")));bar.addWidget(_button("Emergency Center",lambda:self.go("Emergency Center"),"danger"));fv.addLayout(bar);self.tanks_grid=self.modern_table(["Tank","Location","Temp","pH","Salinity","Water","Status"]);self.tanks_grid.setMaximumHeight(220);fv.addWidget(self.tanks_grid);l.addWidget(fac);return w


def open_task(self):
    try:
        r=self.v19_tasks.currentRow();area=self.v19_tasks.item(r,1).text() if r>=0 and self.v19_tasks.item(r,1) else ""
        dest={"Inventory":"Inventory","Orders":"Orders","Aquarium":"Emergency Center"}.get(area)
        if dest:self.go(dest)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def refresh_v20(self,*args,**kwargs):
    self._v20_old_refresh(*args,**kwargs)
    # Top shell status is intentionally defensive: UI chrome must never crash app refresh.
    try:
        from .db import Session, Alert, CashSession
        with Session() as s:
            alerts=s.query(Alert).filter_by(acknowledged=False).count();drawer=s.query(CashSession).filter_by(status="OPEN").first()
        if hasattr(self,"v20_alert_btn"):self.v20_alert_btn.setText(f"Alerts  {alerts}")
        if hasattr(self,"v20_system"):
            self.v20_system.setText(("●  REGISTER OPEN" if drawer else "●  REGISTER CLOSED")+(f"   •   {alerts} ALERT(S)" if alerts else "   •   SYSTEMS NOMINAL"))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def apply_modern_ui_v20(Main):
    mod=__import__(Main.__module__,fromlist=["*"])
    if V20_STYLE not in mod.STYLE:mod.STYLE += V20_STYLE
    Main._v20_old_go=Main.go;Main._v20_old_refresh=Main.refresh
    Main.build=build_v20;Main.go=go_v20;Main.modern_table=modern_table_v20;Main.page_shell=page_shell_v20;Main.panel=panel_v20;Main.stat_card=stat_card_v20;Main.dashboard=dashboard_v20;Main.refresh=refresh_v20;Main._v20_open_task=open_task
