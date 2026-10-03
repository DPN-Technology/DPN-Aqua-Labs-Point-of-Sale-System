import logging
from pathlib import Path
from datetime import datetime
from PySide6.QtWidgets import *
from PySide6.QtCore import QTimer, Qt
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from .db import *
from .hardware import MQTTGateway
from .config import load as load_config, save as save_config
from .secrets import load_mqtt_secret
from .backups import create_backup
from .recovery import restore_backup, recovery_drill
from .safety import classify, FacilityState
from .retail import retail_settings, calculate_sale_totals
from .auth import verify_employee_pin, employee_uses_legacy_pin, set_employee_pin, validate_pin
from .ui_safety import fit_dialog_to_screen, scrollable_form_dialog, make_scroll_area
from PySide6.QtGui import QPainter, QPen, QColor, QPixmap


_LOG = logging.getLogger(__name__)
P="#8B5CF6"; P2="#6D28D9"; B="#08080B"; C="#121217"; C2="#191920"; T="#F5F3FF"; M="#A1A1AA"; R="#EF4444"; G="#22C55E"; O="#F59E0B"
STYLE=f"""
QMainWindow,QWidget{{background:{B};color:{T};font-family:'Segoe UI';font-size:13px}}
QFrame#side{{background:#09090D;border-right:1px solid #24242E}}
QFrame#topbar{{background:#0E0E14;border-bottom:1px solid #252530}}
QFrame#card{{background:{C};border:1px solid #292934;border-radius:14px}}
QFrame#panel{{background:#101016;border:1px solid #292934;border-radius:12px}}
QFrame#soft{{background:#0D0D12;border:1px solid #23232C;border-radius:10px}}
QLabel#title{{font-size:26px;font-weight:800}}
QLabel#subtitle{{font-size:12px;color:{M}}}
QLabel#metric{{font-size:27px;font-weight:800;color:{T}}}
QLabel#metricPurple{{font-size:27px;font-weight:800;color:{P}}}
QLabel#brand{{font-size:18px;font-weight:800;color:{T}}}
QLabel#eyebrow{{font-size:10px;font-weight:800;color:#A78BFA;letter-spacing:1px}}
QLabel#section{{font-size:15px;font-weight:800}}
QPushButton{{background:#17171F;color:{T};border:1px solid #30303B;border-radius:8px;padding:8px 13px;min-height:20px;font-weight:600}}
QPushButton:hover{{background:#211A34;border-color:{P}}}
QPushButton:pressed{{background:{P2}}}
QPushButton#primary{{background:{P};font-weight:800;border:none;color:white}}
QPushButton#primary:hover{{background:#7C3AED}}
QPushButton#secondary{{background:#101016;border:1px solid #333340}}
QPushButton#nav{{text-align:left;padding:10px 12px;border:0;background:transparent;border-radius:8px;color:#B8B7C4;font-weight:600}}
QPushButton#nav:hover{{background:#171720;color:#FFFFFF}}
QPushButton#nav:checked{{background:#251B3C;color:#FFFFFF;border-left:3px solid {P};padding-left:9px}}
QPushButton#danger{{background:#331317;border-color:#5C2028;color:#FCA5A5}}
QPushButton#success{{background:#10291C;border-color:#1F5A39;color:#86EFAC}}
QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox,QDateEdit,QDateTimeEdit{{background:#0E0E14;color:{T};border:1px solid #32323D;border-radius:8px;padding:9px 10px;min-height:20px}}
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus,QDateEdit:focus,QDateTimeEdit:focus{{border:1px solid {P}}}
QTableWidget{{background:{C};border:1px solid #292934;border-radius:10px;gridline-color:#24242D;alternate-background-color:#15151C;selection-background-color:#332050;selection-color:white;padding:2px}}
QTableWidget::item{{padding:7px;border-bottom:1px solid #202029}}
QHeaderView::section{{background:#15151D;color:#C7C5D1;padding:9px 8px;border:none;border-bottom:1px solid #30303A;font-weight:700}}
QScrollArea{{border:none;background:transparent}}
QScrollBar:vertical{{background:#0B0B10;width:10px;margin:2px;border-radius:5px}}
QScrollBar::handle:vertical{{background:#343441;border-radius:5px;min-height:30px}}
QScrollBar::handle:vertical:hover{{background:{P}}}
QToolButton{{background:transparent;border:0;color:{M}}}
QGroupBox{{border:1px solid #292934;border-radius:10px;margin-top:10px;padding:12px;font-weight:700}}
QGroupBox::title{{subcontrol-origin:margin;left:12px;padding:0 5px;color:#C4B5FD}}
QSplitter::handle{{background:#22222B;width:1px}}
QTabWidget::pane{{border:1px solid #292934;border-radius:10px;background:{C}}}
QTabBar::tab{{background:#121218;color:#AAA8B5;padding:10px 16px;border:1px solid #25252E}}
QTabBar::tab:selected{{background:#251B3C;color:white;border-bottom:2px solid {P}}}
QMainWindow{{background:qradialgradient(cx:.12,cy:.04,radius:1.18,fx:.12,fy:.04,stop:0 #211238,stop:.20 #0B0911,stop:.62 #08080B,stop:1 #050507)}}
QFrame#side{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0A0710,stop:.55 #09090D,stop:1 #10091A);border-right:1px solid #3A2556}}
QFrame#topbar{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #100C17,stop:.55 #0E0E14,stop:1 #130D1C);border-bottom:1px solid #36254A}}
QFrame#fabricbar{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #170D22,stop:.5 #0B0A10,stop:1 #120A1A);border-bottom:1px solid #2C203A}}
QFrame#aquaCommand{{background:qradialgradient(cx:.48,cy:.5,radius:.95,fx:.48,fy:.5,stop:0 #25133E,stop:.28 #15101E,stop:.72 #0C0C12,stop:1 #09090D);border-bottom:1px solid #35254A}}
QLabel#aquaKicker{{color:#A78BFA;font-size:10px;font-weight:900;letter-spacing:1px}}
QLabel#aquaHero{{color:#FFFFFF;font-size:21px;font-weight:900}}
QLabel#aquaCopy{{color:#9B96A6;font-size:11px}}
QFrame#aquaPillar{{background:#111018;border:1px solid #382B49;border-radius:10px}}
QLabel#aquaPillarKey{{color:#7F758D;font-size:9px;font-weight:800}}
QLabel#aquaPillarValue{{color:#EDE9FE;font-size:12px;font-weight:900}}
QLabel#fabricKey{{color:#756A82;font-size:9px;font-weight:800;letter-spacing:1px}}
QLabel#fabricState{{color:#C4B5FD;font-size:9px;font-weight:900;padding:4px 8px;border:1px solid #3B2A4E;border-radius:6px;background:#100C17}}
QLabel#fabricLive{{color:#86EFAC;font-size:9px;font-weight:900;padding:4px 8px;border:1px solid #21402D;border-radius:6px;background:#0B1710}}
QFrame#card,QFrame#panel{{border-color:#382B49}}
QFrame#card:hover,QFrame#panel:hover{{border-color:#6D4B97}}
QPushButton{{outline:0}}
QPushButton:focus{{border:1px solid #A78BFA}}
QPushButton#primary{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #A78BFA,stop:.45 {P},stop:1 {P2});border:1px solid #BCA7FF}}
QPushButton#primary:hover{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #C4B5FD,stop:.45 #8B5CF6,stop:1 #6D28D9)}}
QPushButton#nav:checked{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #33204F,stop:1 #17101F);color:#FFFFFF;border-left:3px solid {P};padding-left:9px}}
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus,QDateEdit:focus,QDateTimeEdit:focus{{border:1px solid #A78BFA;background:#12101A}}
QToolTip{{background:#17111F;color:#F5F3FF;border:1px solid #6747A1;padding:6px}}
QMenu{{background:#101016;color:#F5F3FF;border:1px solid #382B49;padding:6px}}
QMenu::item{{padding:7px 22px;border-radius:5px}}
QMenu::item:selected{{background:#342154;color:white}}
QStatusBar{{background:#09090D;color:#A1A1AA;border-top:1px solid #29213A}}
QProgressBar{{background:#0D0D12;border:1px solid #292934;border-radius:7px;text-align:center;color:#F5F3FF}}
QProgressBar::chunk{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #6D28D9,stop:.6 #8B5CF6,stop:1 #C4B5FD);border-radius:6px}}

/* DPN VISUAL FABRIC PHASE 3 — AQUA / NATIVE INTERACTION */
QPushButton:hover{{border-color:#A78BFA;color:#FFFFFF}}
QPushButton:pressed{{padding-top:9px;padding-bottom:7px}}
QPushButton#nav:hover{{background:#1D1528;border-left:2px solid #6D4B97;padding-left:10px}}
QTabBar::tab:hover{{background:#1B1525;color:#FFFFFF;border-color:#4A3564}}
QTableWidget::item:hover{{background:#21182D}}
QTableWidget::item:selected{{background:#3B2458;color:#FFFFFF;border-left:2px solid #A78BFA}}
QHeaderView::section:hover{{background:#21182C;color:#FFFFFF}}
QComboBox:hover,QLineEdit:hover,QSpinBox:hover,QDoubleSpinBox:hover{{border-color:#5F4778}}
"""

# DPN Visual Fabric Phase 2: shared retail command hierarchy lives in STYLE and the top-level fabric bar.

class SetupWizard(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle("DPN Aqua Labs — First Run Setup");self.setStyleSheet(STYLE);fit_dialog_to_screen(self,parent,620,500,minimum_width=320,minimum_height=300)
        f=QFormLayout(self);f.setRowWrapPolicy(QFormLayout.WrapLongRows);self.fac=QLineEdit("DPN Aqua Labs");self.host=QLineEdit("127.0.0.1");self.port=QSpinBox();self.port.setRange(1,65535);self.port.setValue(1883)
        self.tls=QCheckBox("Use TLS");self.user=QLineEdit();self.pw=QLineEdit();self.pw.setEchoMode(QLineEdit.Password)
        f.addRow("Facility Name",self.fac);f.addRow("MQTT Broker",self.host);f.addRow("MQTT Port",self.port);f.addRow("",self.tls);f.addRow("MQTT Username",self.user);f.addRow("MQTT Password",self.pw)
        b=QPushButton("FINISH SETUP");b.setObjectName("primary");b.clicked.connect(self.accept);f.addWidget(b)
    def values(self):
        return {"facility_name":self.fac.text() or "DPN Aqua Labs","mqtt":{"host":self.host.text(),"port":self.port.value(),"tls":self.tls.isChecked(),"username":self.user.text(),"password":self.pw.text()},"setup_complete":True}

class TelemetryChart(QWidget):
    def __init__(self):
        super().__init__();self.series=[];self.setMinimumHeight(260)
    def set_series(self,series):
        self.series=series;self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#121217"))
        if not self.series:return
        vals=[v for _,v in self.series];lo=min(vals);hi=max(vals)
        if hi==lo:hi=lo+1
        left,bottom,top,right=55,self.height()-35,25,self.width()-20
        pen=QPen(QColor("#8B5CF6"));pen.setWidth(3);p.setPen(pen)
        last=None
        for i,(_,v) in enumerate(self.series):
            x=left+(right-left)*i/max(1,len(self.series)-1)
            y=bottom-(bottom-top)*(v-lo)/(hi-lo)
            if last:p.drawLine(last[0],last[1],x,y)
            last=(x,y)
        p.setPen(QPen(QColor("#A1A1AA")))
        p.drawText(8,top+8,f"{hi:.2f}");p.drawText(8,bottom,f"{lo:.2f}")
        p.drawText(left,bottom+25,"Older");p.drawText(right-40,bottom+25,"Now")
        p.end()

class Login(QDialog):
    def __init__(self):
        super().__init__();self.setWindowTitle("DPN Aqua Labs — POS Login");self.setStyleSheet(STYLE);fit_dialog_to_screen(self,None,500,560,minimum_width=320,minimum_height=340);root=QVBoxLayout(self);root.setContentsMargins(12,12,12,12);body=QWidget();l=QVBoxLayout(body);l.setContentsMargins(22,18,22,18);l.setSpacing(12);root.addWidget(make_scroll_area(body),1)
        logo_path=Path(__file__).resolve().parents[1]/"assets"/"dpn_aqua_labs_logo.png"
        if logo_path.exists():
            pm=QPixmap(str(logo_path));pm=pm.scaled(330,190,Qt.KeepAspectRatio,Qt.SmoothTransformation);im=QLabel();im.setAlignment(Qt.AlignCenter);im.setPixmap(pm);l.addWidget(im)
        x=QLabel("POINT OF SALE LOGIN");x.setAlignment(Qt.AlignCenter);x.setStyleSheet(f"font-size:17px;font-weight:900;color:{P}");l.addWidget(x)
        self.u=QLineEdit();self.u.setPlaceholderText("Username");self.u.setMinimumHeight(42);self.p=QLineEdit();self.p.setPlaceholderText("PIN");self.p.setEchoMode(QLineEdit.Password);self.p.setMinimumHeight(42);b=QPushButton("SIGN IN");b.setObjectName("primary");b.setMinimumHeight(46);b.clicked.connect(self.go);l.addWidget(self.u);l.addWidget(self.p);l.addWidget(b);hint=QLabel("Use your assigned employee account. Contact an administrator if access is disabled.");hint.setWordWrap(True);hint.setAlignment(Qt.AlignCenter);hint.setObjectName("subtitle");l.addWidget(hint);self.emp=None
    def go(self):
        username=self.u.text().strip();pin=self.p.text().strip();self.emp=None
        with Session() as s:
            emp=s.query(Employee).filter_by(username=username,active=True).first()
            if emp and verify_employee_pin(emp,pin):
                if employee_uses_legacy_pin(emp):
                    set_employee_pin(emp,pin);s.info["skip_revision"]=True;s.commit()
                self.emp=emp
        if self.emp:self.accept()
        else:QMessageBox.warning(self,"Login failed","Invalid credentials.")


class FirstRunAdmin(QDialog):
    """Create the first real owner account for a clean installation."""
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle("DPN Aqua Labs — Create Owner Account");self.setStyleSheet(STYLE);fit_dialog_to_screen(self,parent,560,520,minimum_width=320,minimum_height=320)
        v=QVBoxLayout(self);v.setContentsMargins(28,24,28,24);title=QLabel("CREATE STORE OWNER ACCOUNT");title.setStyleSheet(f"font-size:20px;font-weight:900;color:{P}");v.addWidget(title)
        desc=QLabel("No employee accounts exist yet. Create the first Owner / Executive account for this store.");desc.setWordWrap(True);desc.setObjectName("subtitle");v.addWidget(desc)
        f=QFormLayout();self.name=QLineEdit();self.name.setPlaceholderText("Full name");self.username=QLineEdit();self.username.setPlaceholderText("Username");self.pin=QLineEdit();self.pin.setEchoMode(QLineEdit.Password);self.pin.setPlaceholderText("4–20 digit PIN");self.confirm=QLineEdit();self.confirm.setEchoMode(QLineEdit.Password);self.confirm.setPlaceholderText("Confirm PIN")
        f.addRow("Name",self.name);f.addRow("Username",self.username);f.addRow("PIN",self.pin);f.addRow("Confirm PIN",self.confirm);v.addLayout(f)
        b=QPushButton("CREATE OWNER ACCOUNT");b.setObjectName("primary");b.clicked.connect(self._validate);v.addWidget(b)
        self.account=None
    def _validate(self):
        name=self.name.text().strip();username=self.username.text().strip();pin=self.pin.text().strip()
        if not name or not username:QMessageBox.warning(self,"Owner Account","Name and username are required.");return
        if not pin.isdigit() or not (4<=len(pin)<=20):QMessageBox.warning(self,"Owner Account","PIN must contain 4 to 20 digits.");return
        if pin!=self.confirm.text().strip():QMessageBox.warning(self,"Owner Account","PIN confirmation does not match.");return
        self.account=(username,name,pin);self.accept()


class Main(QMainWindow):
    def __init__(self,e):
        super().__init__();self.e=e;self.cart={};self.mqtt=None;self.config=load_config()
        try: self.secure_mqtt=load_mqtt_secret()
        except Exception: self.secure_mqtt={"username":"","password":""}
        if not self.config.get("setup_complete"):
            d=SetupWizard(self)
            if d.exec():
                # Merge first-run facility/MQTT choices into the existing config.
                # Never replace the whole document: it may already contain Store
                # Hub pairing identity, terminal settings, or retail hardware.
                wizard=d.values()
                self.config["facility_name"]=wizard.get("facility_name",self.config.get("facility_name","DPN Aqua Labs"))
                self.config["mqtt"]=wizard.get("mqtt",self.config.get("mqtt",{}))
                self.config["setup_complete"]=True
                save_config(self.config)
        self.setWindowTitle(f"DPN Aqua Labs — {e.name}");self.resize(1500,920);self.setStyleSheet(STYLE);self.stack=QStackedWidget();self.pages={};self.build();self.refresh()
        # UI clock only. v2.10.9 removed the legacy timer that fabricated tank
        # readings every five seconds.
        self._ui_clock_timer=QTimer(self);self._ui_clock_timer.timeout.connect(self._update_ui_clock);self._ui_clock_timer.start(1000);self._update_ui_clock()
    def build(self):
        root=QWidget();root_l=QHBoxLayout(root);root_l.setContentsMargins(0,0,0,0);root_l.setSpacing(0)

        # Modern, scrollable navigation prevents modules from being cut off on smaller displays.
        side=QFrame();side.setObjectName("side");side.setFixedWidth(265);side_l=QVBoxLayout(side);side_l.setContentsMargins(14,14,10,12);side_l.setSpacing(5)
        brand=QHBoxLayout();logo_path=Path(__file__).resolve().parents[1]/"assets"/"dpn_aqua_labs_logo.png"
        if logo_path.exists():
            pm=QPixmap(str(logo_path));pm=pm.scaled(52,52,Qt.KeepAspectRatio,Qt.SmoothTransformation);im=QLabel();im.setPixmap(pm);brand.addWidget(im)
        brand_text=QVBoxLayout();lb=QLabel("DPN AQUA LABS");lb.setObjectName("brand");brand_text.addWidget(lb);st=QLabel("RETAIL • LIVESTOCK • SYSTEMS");st.setObjectName("subtitle");brand_text.addWidget(st);brand.addLayout(brand_text);brand.addStretch();side_l.addLayout(brand)
        user=QFrame();user.setObjectName("card");ul=QHBoxLayout(user);ul.setContentsMargins(10,8,10,8);av=QLabel(self.e.name[:1].upper());av.setAlignment(Qt.AlignCenter);av.setFixedSize(34,34);av.setStyleSheet(f"background:{P2};border-radius:17px;font-weight:900");ul.addWidget(av);uv=QVBoxLayout();un=QLabel(self.e.name);un.setStyleSheet("font-weight:800");ur=QLabel(self.e.role);ur.setObjectName("subtitle");uv.addWidget(un);uv.addWidget(ur);ul.addLayout(uv);side_l.addWidget(user)

        nav_host=QScrollArea();nav_host.setWidgetResizable(True);nav_host.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);nav=QWidget();nl=QVBoxLayout(nav);nl.setContentsMargins(0,8,4,8);nl.setSpacing(3)
        groups=[
            ("WORKSPACE",[("Dashboard","Dashboard"),("POS Register","POS"),("Customers","Customers"),("Orders & Deposits","Orders"),("Loyalty & Credit","Loyalty"),("Inventory","Inventory"),("Livestock","Livestock")]),
            ("STORE OPERATIONS",[("Tanks","Tanks"),("Purchasing","Purchasing"),("Suppliers","Suppliers"),("Cash Drawer","Cash Drawer"),("Returns","Returns"),("Time Clock","Time Clock"),("End of Day","End of Day"),("Reports & Analytics","Reports")]),
            ("AQUARIUM CONTROL",[("Tank Control","Tank Control"),("Emergency Center","Emergency Center"),("Devices","Devices"),("Device Provisioning","Device Provisioning"),("Equipment","Equipment"),("Thresholds","Thresholds"),("Alerts","Alerts"),("Automation","Automation"),("Notifications","Notifications"),("Maintenance","Maintenance")]),
            ("ADMINISTRATION",[("Store Network","Store Network"),("Employees & Users","Employees"),("Permissions","Permissions"),("Audit Log","Audit Log"),("System Setup","System Setup"),("Backups","Backups"),("Recovery","Recovery"),("History","History")]),
        ]
        self.nav_buttons={}
        for title,items in groups:
            cap=QLabel(title);cap.setStyleSheet("font-size:10px;font-weight:900;color:#666675;padding:9px 7px 3px;letter-spacing:1px");nl.addWidget(cap)
            for label,key in items:
                b=QPushButton(label);b.setObjectName("nav");b.setCheckable(True);b.clicked.connect(lambda checked,k=key:self.go(k));self.nav_buttons[key]=b
                # Cashiers see only store-safe workflows.
                if self.e.role=="Cashier" and key not in {"Dashboard","POS","Customers","Orders","Loyalty","Inventory","Livestock","Returns","Cash Drawer","Time Clock"}: b.setEnabled(False)
                if self.e.role=="Manager" and key in {"Permissions","Backups","Recovery","System Setup"}: b.setEnabled(False)
                nl.addWidget(b)
        nl.addStretch();nav_host.setWidget(nav);side_l.addWidget(nav_host,1)
        logout=QPushButton("Sign out");logout.clicked.connect(self.sign_out);side_l.addWidget(logout);root_l.addWidget(side)

        content=QWidget();cl=QVBoxLayout(content);cl.setContentsMargins(0,0,0,0);cl.setSpacing(0)
        top=QFrame();top.setObjectName("topbar");tl=QHBoxLayout(top);tl.setContentsMargins(20,10,20,10);crumb=QLabel("DPN Aqua Labs / Retail Operations");crumb.setStyleSheet("font-weight:700");tl.addWidget(crumb);tl.addStretch();self.global_search=QLineEdit();self.global_search.setPlaceholderText("Search products, customers, sales…  Ctrl+K");self.global_search.setMaximumWidth(360);self.global_search.returnPressed.connect(self.global_search_action);tl.addWidget(self.global_search);self.clock=QLabel();tl.addWidget(self.clock);cl.addWidget(top)
        # DPN VISUAL FABRIC PHASE 4 — AQUA / FLAGSHIP RETAIL + LIFE SUPPORT COMMAND
        command=QFrame();command.setObjectName("aquaCommand");cmd=QHBoxLayout(command);cmd.setContentsMargins(20,10,20,10);cmd.setSpacing(12)
        lead=QVBoxLayout();k=QLabel("AQUA OPERATIONS CORE");k.setObjectName("aquaKicker");lead.addWidget(k);h=QLabel("Retail meets life-support operations.");h.setObjectName("aquaHero");lead.addWidget(h);cp=QLabel("POS, inventory, livestock, tanks and store systems remain visible from one operating surface.");cp.setObjectName("aquaCopy");lead.addWidget(cp);cmd.addLayout(lead,2)
        for key,value in [("REGISTER","POINT OF SALE"),("LIVESTOCK","CARE + INVENTORY"),("TANKS","LIFE SUPPORT"),("STORE","OPERATIONS")]:
            p=QFrame();p.setObjectName("aquaPillar");pv=QVBoxLayout(p);pv.setContentsMargins(10,7,10,7);a=QLabel(key);a.setObjectName("aquaPillarKey");b=QLabel(value);b.setObjectName("aquaPillarValue");pv.addWidget(a);pv.addWidget(b);cmd.addWidget(p,1)
        cl.addWidget(command)
        self.stack=QStackedWidget();self.pages={};cl.addWidget(self.stack,1);root_l.addWidget(content,1);self.setCentralWidget(root)
        for n in ["Dashboard","POS","Customers","Orders","Loyalty","Inventory","Livestock","Tanks","Purchasing","Suppliers","Cash Drawer","Returns","Time Clock","End of Day","Reports","Tank Control","Emergency Center","History","Devices","Device Provisioning","Equipment","Thresholds","Alerts","Automation","Notifications","Maintenance","Store Network","Employees","Permissions","Audit Log","System Setup","Backups","Recovery"]:
            self.add(n,self.page(n))
        self.go("Dashboard")

    def _stop_session_services(self):
        """Stop user/session-owned background work before switching accounts."""
        try:
            if getattr(self, "timer", None):
                self.timer.stop()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        # Stop every child timer installed by the UI/network overlays.  This
        # includes terminal heartbeats, live presence, pairing countdowns and
        # clocks owned by this window.  A newly authenticated Main window will
        # create fresh timers for the next session.
        try:
            for t in self.findChildren(QTimer):
                try:
                    t.stop()
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        try:
            pair_host=getattr(self, "_v27_pair_host", None)
            if pair_host:
                pair_host.close()
                self._v27_pair_host=None
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        try:
            mqtt=getattr(self, "mqtt", None)
            if mqtt:
                disconnect=getattr(mqtt, "disconnect", None)
                if callable(disconnect):
                    disconnect()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

    def sign_out(self):
        """End the current employee session and return to Login without exiting."""
        answer=QMessageBox.question(
            self,
            "Sign out",
            f"Sign out {self.e.name}?\n\nDPN Aqua Labs will remain open and return to the sign-in screen.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return

        self._stop_session_services()
        try:
            from .presence import set_presence_user
            set_presence_user("")
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        self.hide()
        login=Login()
        if login.exec() == QDialog.Accepted and login.emp:
            try:
                from .presence import set_presence_user
                set_presence_user(login.emp.name)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            replacement=Main(login.emp)
            app=QApplication.instance()
            if app is not None:
                # Keep a strong reference because this window is created after
                # the launcher's original Main instance.
                app._dpn_main_window=replacement
            replacement.show()
            self.deleteLater()
            return

        # Closing the sign-in window is treated as an explicit application exit.
        app=QApplication.instance()
        if app is not None:
            app.quit()

    def add(self,n,w):
        # Every module gets its own scroll container so long tables/forms are never clipped.
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);scroll.setWidget(w);self.pages[n]=scroll;self.stack.addWidget(scroll)

    def go(self,n):
        if n not in self.pages:return
        self.stack.setCurrentWidget(self.pages[n]);self.current_page=n
        for key,b in self.nav_buttons.items(): b.setChecked(key==n)
        self.refresh()

    def head(self,a,b):
        w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(4,4,4,12);t=QLabel(a);t.setObjectName("title");z=QLabel(b);z.setObjectName("subtitle");l.addWidget(t);l.addWidget(z);return w

    def card(self,title,value,sub=""):
        f=QFrame();f.setObjectName("card");l=QVBoxLayout(f);l.setContentsMargins(16,14,16,14);x=QLabel(title.upper());x.setStyleSheet("font-size:10px;font-weight:900;color:#777686;letter-spacing:1px");l.addWidget(x);v=QLabel(value);v.setObjectName("metric");l.addWidget(v);s=QLabel(sub);s.setObjectName("subtitle");l.addWidget(s);return f

    def modern_table(self, headers, stretch_last=True):
        t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers)
        t.setAlternatingRowColors(True);t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.verticalHeader().setVisible(False);t.setShowGrid(False);t.setSortingEnabled(False)
        h=t.horizontalHeader();h.setMinimumSectionSize(70);h.setSectionResizeMode(QHeaderView.ResizeToContents)
        if stretch_last and headers:h.setSectionResizeMode(len(headers)-1,QHeaderView.Stretch)
        return t

    def page_shell(self,title,subtitle,actions=None):
        w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(24,20,24,26);l.setSpacing(14)
        top=QHBoxLayout();top.addWidget(self.head(title,subtitle),1)
        if actions:
            for text,slot,kind in actions:
                b=QPushButton(text);b.setObjectName(kind or 'secondary');b.clicked.connect(slot);top.addWidget(b)
        l.addLayout(top);return w,l

    def panel(self,title,subtitle=''):
        f=QFrame();f.setObjectName('card');v=QVBoxLayout(f);v.setContentsMargins(16,14,16,16);v.setSpacing(10)
        x=QLabel(title);x.setObjectName('section');v.addWidget(x)
        if subtitle:
            y=QLabel(subtitle);y.setObjectName('subtitle');y.setWordWrap(True);v.addWidget(y)
        return f,v

    def stat_card(self,title,value='—',caption='',accent=False):
        f=QFrame();f.setObjectName('card');v=QVBoxLayout(f);v.setContentsMargins(15,13,15,13);v.setSpacing(3)
        a=QLabel(title.upper());a.setObjectName('eyebrow');v.addWidget(a);m=QLabel(value);m.setObjectName('metricPurple' if accent else 'metric');v.addWidget(m)
        c=QLabel(caption);c.setObjectName('subtitle');v.addWidget(c);return f,m

    def search_toolbar(self,placeholder,primary_text=None,primary_slot=None,extra=None):
        row=QHBoxLayout();q=QLineEdit();q.setPlaceholderText(placeholder);q.setClearButtonEnabled(True);row.addWidget(q,1)
        if extra:
            for text,slot in extra:
                b=QPushButton(text);b.clicked.connect(slot);row.addWidget(b)
        if primary_text:
            b=QPushButton(primary_text);b.setObjectName('primary');b.clicked.connect(primary_slot);row.addWidget(b)
        return row,q

    def page(self,n):
        if n=="Dashboard":return self.dashboard()
        if n=="POS":return self.pos()
        if n=="Tank Control":return self.tank_control()
        if n=="Devices":return self.devices()
        if n=="Device Provisioning":return self.device_provisioning()
        if n=="Backups":return self.backups_page()
        if n=="Recovery":return self.recovery_page()
        if n=="Permissions":return self.permissions_page()
        if n=="Automation":return self.automation()
        if n=="Emergency Center":return self.emergency_center()
        if n=="History":return self.history_page()
        if n=="Equipment":return self.equipment()
        if n=="Thresholds":return self.thresholds()
        if n=="Notifications":return self.notifications_page()
        if n=="Maintenance":return self.maintenance_page()
        if n=="System Setup":return self.system_setup()

        actions=[]
        if n=="Inventory":actions=[("+ Add Product",self.add_product,"primary")]
        elif n=="Customers":actions=[("+ Add Customer",self.add_customer,"primary")]
        elif n=="Employees":actions=[("+ New User",self.add_employee,"primary")]
        elif n=="Alerts":actions=[("Acknowledge Selected",self.ack_alert,"primary")]
        elif n=="Purchasing":actions=[("Create Smart Reorder PO",self.create_po,"primary")]
        elif n=="Returns":actions=[("Refund Selected",self.refund,"danger")]
        w,l=self.page_shell(n,{"Inventory":"Catalog, pricing, stock levels and reorder control","Customers":"Customer profiles, contact history and account notes","Livestock":"Track specimens from intake and quarantine through sale","Tanks":"At-a-glance store tank status and latest water parameters","Alerts":"Operational and aquarium alerts requiring attention","Purchasing":"Low-stock purchasing recommendations and replenishment","Cash Drawer":"Shift drawer control and reconciliation","Returns":"Search completed sales and process controlled refunds","Employees":"Employee accounts, access roles, status and credentials","Reports":"Store performance, sales and inventory intelligence","Audit Log":"Immutable operational activity trail"}.get(n,f"DPN Aqua Labs • {n}"),actions)
        if n=="Inventory":
            row,self.inv_search=self.search_toolbar("Search SKU, barcode, product or category…");self.inv_search.textChanged.connect(self.filter_inventory);l.addLayout(row)
            f,v=self.panel("Product Catalog","Use search to instantly narrow the catalog. Double-click-ready layout with stock and margin visibility.");self.inv=self.modern_table(["SKU","Barcode","Product","Category","Cost","Price","Qty"]);v.addWidget(self.inv);l.addWidget(f,1)
        elif n=="Customers":
            row,self.ct_search=self.search_toolbar("Search name, phone or email…");l.addLayout(row);self.ct_search.textChanged.connect(lambda _=None:self.refresh())
            f,v=self.panel("Customer Directory","Keep account details together for faster checkout and service.");self.ct=self.modern_table(["ID","Customer","Phone","Email","Notes"]);v.addWidget(self.ct);l.addWidget(f,1)
        elif n=="Livestock":
            cards=QHBoxLayout();a, self.live_count=self.stat_card("Active Livestock","0","Available / in care",True);cards.addWidget(a);b,self.quar_count=self.stat_card("Quarantine","0","Currently isolated");cards.addWidget(b);c,self.live_value=self.stat_card("Retail Value","$0.00","Tracked livestock");cards.addWidget(c);l.addLayout(cards)
            f,v=self.panel("Livestock Registry","Specimen identity, species, location and sale status.");self.lt=self.modern_table(["Tag","Name","Species","Cost","Price","Tank","Status"]);v.addWidget(self.lt);l.addWidget(f,1)
        elif n=="Tanks":
            f,v=self.panel("Aquarium Fleet","Latest telemetry is presented with store location and operating state.");self.tt=self.modern_table(["Tank","Location","Status","Temp","pH","Salinity","Level"]);v.addWidget(self.tt);l.addWidget(f,1)
        elif n=="Alerts":
            f,v=self.panel("Active Alerts","Prioritize critical conditions first and acknowledge only after review.");self.at=self.modern_table(["Severity","Message","Created","Acknowledged"]);v.addWidget(self.at);l.addWidget(f,1)
        elif n=="Purchasing":
            cards=QHBoxLayout();a,self.po_low=self.stat_card("Low Stock","0","Products to review",True);cards.addWidget(a);b,self.po_cost=self.stat_card("Suggested Spend","$0.00","At current cost");cards.addWidget(b);c,self.po_open=self.stat_card("Draft POs","0","Awaiting action");cards.addWidget(c);l.addLayout(cards)
            f,v=self.panel("Replenishment Queue","Suggested quantities target approximately twice the configured reorder point.");self.pt=self.modern_table(["SKU","Product","Qty","Reorder","Suggested"]);v.addWidget(self.pt);l.addWidget(f,1)
        elif n=="Cash Drawer":
            cards=QHBoxLayout();a,self.cashbox=self.stat_card("Drawer Status","CHECKING","Current shift drawer",True);cards.addWidget(a);b,self.cash_expected=self.stat_card("Expected Cash","$0.00","Opening + cash sales");cards.addWidget(b);c,self.cash_variance=self.stat_card("Last Variance","$0.00","Most recent close");cards.addWidget(c);l.addLayout(cards)
            f,v=self.panel("Shift Controls","Open one drawer at shift start. Reconcile against expected cash at close.");row=QHBoxLayout();b=QPushButton("Open Drawer");b.setObjectName('primary');b.clicked.connect(self.open_cash);row.addWidget(b);b2=QPushButton("Close & Reconcile");b2.clicked.connect(self.close_cash);row.addWidget(b2);row.addStretch();v.addLayout(row);l.addWidget(f);l.addStretch()
        elif n=="Returns":
            f,v=self.panel("Sales & Returns","Select a completed transaction to issue a controlled full refund and restore inventory.");self.ret=self.modern_table(["Sale","Date","Total","Payment","Status"]);v.addWidget(self.ret);l.addWidget(f,1)
        elif n=="Employees":
            row=QHBoxLayout();self.employee_search=QLineEdit();self.employee_search.setPlaceholderText("Search employee, username or role…");self.employee_search.setClearButtonEnabled(True);self.employee_search.textChanged.connect(lambda _=None:self.refresh());row.addWidget(self.employee_search,1)
            for text,slot in [("Edit Selected",self.edit_employee),("Reset PIN",self.reset_employee_pin),("Activate / Disable",self.toggle_employee)]:b=QPushButton(text);b.clicked.connect(slot);row.addWidget(b)
            l.addLayout(row);f,v=self.panel("User & Access Directory","Manage staff identities here; role capabilities are configured in Permissions & Roles.");self.et=self.modern_table(["ID","Username","Name","Role","Status","Last Access"]);v.addWidget(self.et);l.addWidget(f,1)
        elif n=="Reports":
            cards=QHBoxLayout();a,self.rep_sales=self.stat_card("Today's Sales","$0.00","Gross completed sales",True);cards.addWidget(a);b,self.rep_tx=self.stat_card("Transactions","0","Completed today");cards.addWidget(b);c,self.rep_inv=self.stat_card("Inventory Retail","$0.00","Current retail value");cards.addWidget(c);l.addLayout(cards)
            f,v=self.panel("Executive Snapshot","Live summary for store operations. Additional exports can be layered onto this reporting workspace.");self.report=QLabel();self.report.setWordWrap(True);self.report.setStyleSheet("font-size:15px;line-height:1.5;padding:8px");v.addWidget(self.report);l.addWidget(f);l.addStretch()
        elif n=="Audit Log":
            f,v=self.panel("Activity Audit Trail","Sales, refunds, user management, permissions and equipment actions are recorded here.");self.audit=self.modern_table(["Date","Action","Details","Employee"]);v.addWidget(self.audit);l.addWidget(f,1)
        return w

    def dashboard(self):
        w,l=self.page_shell("Store Command Center","Sales, inventory, staff operations and aquarium health in one workspace",[("Open POS",lambda:self.go("POS"),"primary")])
        cards=QHBoxLayout();
        a,self.m1=self.stat_card("Today's Sales","$0.00","Completed transactions",True);cards.addWidget(a)
        b,self.m2=self.stat_card("Units on Hand","0","Retail inventory");cards.addWidget(b)
        c,self.m3=self.stat_card("Low Stock","0","At / below reorder point");cards.addWidget(c)
        d,self.m4=self.stat_card("Open Alerts","0","Aquarium + system");cards.addWidget(d);l.addLayout(cards)
        mid=QSplitter(Qt.Horizontal);mid.setChildrenCollapsible(False)
        left,ll=self.panel("Recent Sales","Latest completed and refunded store transactions");self.recent_sales=self.modern_table(["Sale","Time","Payment","Total"]);ll.addWidget(self.recent_sales);mid.addWidget(left)
        right,rl=self.panel("Inventory Attention","Items that require replenishment");self.dashboard_attention=self.modern_table(["Item","Qty","Reorder"]);rl.addWidget(self.dashboard_attention);mid.addWidget(right);mid.setSizes([700,500]);l.addWidget(mid,1)
        fac,fl=self.panel("Aquarium Facility Status","Live operational state across store, quarantine, display and propagation systems")
        sr=QHBoxLayout();self.health=QLabel("FACILITY STATUS: CHECKING");self.health.setStyleSheet(f"font-size:17px;font-weight:800;color:{M}");sr.addWidget(self.health);sr.addStretch();x=QPushButton("Open Tank Control");x.clicked.connect(lambda:self.go("Tank Control"));sr.addWidget(x);fl.addLayout(sr)
        self.tanks_grid=self.modern_table(["Tank","State","Temp","pH","Salinity","Level","Flow","Last Update"]);fl.addWidget(self.tanks_grid);l.addWidget(fac,1);return w

    def pos(self):
        w,l=self.page_shell("Point of Sale","Fast, keyboard-friendly checkout built for aquarium retail")
        status=QHBoxLayout();q=QLabel("REGISTER READY");q.setStyleSheet(f"font-weight:800;color:{G}");status.addWidget(q);status.addStretch();u=QLabel(f"Signed in: {self.e.name} • {self.e.role}");u.setObjectName('subtitle');status.addWidget(u);l.addLayout(status)
        split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
        catalog,cl=self.panel("Product Finder","Scan a barcode, enter an SKU, or search by product name. Double-click any row to add it.")
        search_row=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText("Scan barcode / SKU or search product…");self.search.setClearButtonEnabled(True);self.search.returnPressed.connect(self.add_cart);self.search.textChanged.connect(self.filter_pos_products);search_row.addWidget(self.search,1);b=QPushButton("Add");b.setObjectName('primary');b.clicked.connect(self.add_cart);search_row.addWidget(b);cl.addLayout(search_row)
        cats=QHBoxLayout();self.pos_category=QComboBox();self.pos_category.addItem("All Categories");self.pos_category.currentTextChanged.connect(self.filter_pos_products);cats.addWidget(QLabel("Category"));cats.addWidget(self.pos_category);cats.addStretch();cl.addLayout(cats)
        self.pos_products=self.modern_table(["SKU","Product","Price","Stock"]);self.pos_products.doubleClicked.connect(self.pos_add_selected);cl.addWidget(self.pos_products,1);split.addWidget(catalog)
        cart,rl=self.panel("Current Sale","Review quantities, customer, discount and payment before completing checkout.")
        hdr=QHBoxLayout();self.cart_count=QLabel("0 items");self.cart_count.setObjectName('subtitle');hdr.addWidget(self.cart_count);hdr.addStretch();clear=QPushButton("Clear Sale");clear.clicked.connect(lambda:(self.cart.clear(),self.render()));hdr.addWidget(clear);rl.addLayout(hdr)
        self.pc=self.modern_table(["Product","Qty","Unit","Disc.","Total"]);rl.addWidget(self.pc,1)
        form=QFormLayout();self.customer=QComboBox();form.addRow("Customer",self.customer);self.disc=QDoubleSpinBox();self.disc.setRange(0,100);self.disc.setSuffix("%");self.disc.valueChanged.connect(self.render);form.addRow("Sale Discount",self.disc);self.pay=QComboBox();self.pay.addItems(["Cash","Card","Check","Store Credit"]);form.addRow("Payment Method",self.pay);self.tender=QDoubleSpinBox();self.tender.setRange(0,999999);self.tender.setDecimals(2);self.tender.setPrefix("$");form.addRow("Tendered",self.tender);rl.addLayout(form)
        sums=QFrame();sums.setObjectName('soft');sv=QFormLayout(sums);self.pos_sub=QLabel("$0.00");self.pos_tax=QLabel("$0.00");self.pos_discount=QLabel("$0.00");self.total=QLabel("$0.00");self.total.setObjectName('metricPurple');sv.addRow("Subtotal",self.pos_sub);sv.addRow("Discount",self.pos_discount);sv.addRow("Tax",self.pos_tax);sv.addRow("TOTAL",self.total);rl.addWidget(sums)
        ok=QPushButton("CHARGE & COMPLETE SALE");ok.setObjectName("primary");ok.setMinimumHeight(48);ok.clicked.connect(self.checkout);rl.addWidget(ok);split.addWidget(cart);split.setSizes([760,520]);l.addWidget(split,1);self.load_pos_products();self.load_pos_customers();return w

    def load_pos_products(self):
        if not hasattr(self,'pos_products'):return
        with Session() as s:rows=s.query(Product).order_by(Product.name).all()
        if hasattr(self,'pos_category'):
            current=self.pos_category.currentText();cats=sorted({p.category for p in rows if p.category});self.pos_category.blockSignals(True);self.pos_category.clear();self.pos_category.addItem("All Categories");self.pos_category.addItems(cats);self.pos_category.setCurrentText(current if current in ["All Categories"]+cats else "All Categories");self.pos_category.blockSignals(False)
        self._pos_all_products=rows;self.filter_pos_products()

    def filter_pos_products(self,*_):
        if not hasattr(self,'pos_products'):return
        rows=getattr(self,'_pos_all_products',[]);q=self.search.text().strip().lower() if hasattr(self,'search') else '';cat=self.pos_category.currentText() if hasattr(self,'pos_category') else 'All Categories'
        rows=[p for p in rows if (not q or q in (p.sku or '').lower() or q in (p.barcode or '').lower() or q in (p.name or '').lower()) and (cat=='All Categories' or p.category==cat)]
        self.pos_products.setRowCount(len(rows))
        for r,p in enumerate(rows):
            for c,v in enumerate([p.sku,p.name,f"${p.price:.2f}",p.quantity]):self.pos_products.setItem(r,c,QTableWidgetItem(str(v)))

    def load_pos_customers(self):
        if not hasattr(self,'customer'):return
        current=self.customer.currentData();self.customer.blockSignals(True);self.customer.clear()
        with Session() as s:
            for c in s.query(Customer).order_by(Customer.name).all():self.customer.addItem(c.name,c.id)
        if current is not None:
            i=self.customer.findData(current)
            if i>=0:self.customer.setCurrentIndex(i)
        self.customer.blockSignals(False)

    def pos_add_selected(self):
        r=self.pos_products.currentRow()
        if r<0:return
        self.search.setText(self.pos_products.item(r,0).text());self.add_cart()

    def filter_inventory(self, text):
        if not hasattr(self,"inv"):return
        q=(text or "").strip().lower()
        with Session() as s:rows=s.query(Product).all()
        rows=[p for p in rows if not q or q in (p.sku or "").lower() or q in (p.barcode or "").lower() or q in (p.name or "").lower() or q in (p.category or "").lower()]
        self.inv.setRowCount(len(rows))
        for r,p in enumerate(rows):
            for c,v in enumerate([p.sku,p.barcode,p.name,p.category,f"${p.cost:.2f}",f"${p.price:.2f}",p.quantity]):self.inv.setItem(r,c,QTableWidgetItem(str(v)))

    def add_cart(self):
        q=self.search.text().strip()
        with Session() as s:p=s.query(Product).filter((Product.barcode==q)|(Product.sku==q)|(Product.name.ilike(f"%{q}%"))).first()
        if not p:QMessageBox.warning(self,"POS","Product not found.");return
        item=self.cart.get(p.id,{"p":p,"qty":0});item["qty"]+=1
        if item["qty"]>p.quantity:QMessageBox.warning(self,"POS","Insufficient inventory.");return
        self.cart[p.id]=item;self.search.clear();self.render()
    def render(self):
        if not hasattr(self,'pc'):return
        self.pc.setRowCount(len(self.cart));sub=0;d=self.disc.value()/100 if hasattr(self,'disc') else 0
        count=0
        for r,item in enumerate(self.cart.values()):
            p=item["p"];q=item["qty"];line=p.price*q;sub+=line;count+=q
            for c,v in enumerate([p.name,q,f"${p.price:.2f}",f"{d*100:.0f}%",f"${line*(1-d):.2f}"]):self.pc.setItem(r,c,QTableWidgetItem(str(v)))
        cid=self.customer.currentData() if hasattr(self,'customer') else None
        with Session() as s:
            settings=retail_settings(s);account=s.query(CustomerAccount).filter_by(customer_id=cid).first() if cid else None;totals=calculate_sale_totals(self.cart,d*100,settings,bool(account.tax_exempt) if account else False)
        if hasattr(self,'pos_sub'):self.pos_sub.setText(f"${totals.subtotal:.2f}");self.pos_discount.setText(f"-${totals.discount:.2f}");self.pos_tax.setText(f"${totals.tax:.2f}")
        self.total.setText(f"${totals.total:.2f}")
        if hasattr(self,'cart_count'):self.cart_count.setText(f"{count} item{'s' if count!=1 else ''}")

    def checkout(self):
        if not self.cart:return
        cid=self.customer.currentData() if hasattr(self,"customer") else None
        with Session() as s:
            settings=retail_settings(s);account=s.query(CustomerAccount).filter_by(customer_id=cid).first() if cid else None;totals=calculate_sale_totals(self.cart,self.disc.value(),settings,bool(account.tax_exempt) if account else False)
        sub,d,tax,tot=totals.subtotal,totals.discount,totals.tax,totals.total
        if self.pay.currentText()=="Cash" and self.tender.value()<tot:QMessageBox.warning(self,"POS","Insufficient cash.");return
        with Session() as s:
            sale=Sale(employee_id=self.e.id,customer_id=self.customer.currentData() if hasattr(self,"customer") else None,subtotal=sub,discount=d,tax=tax,total=tot,tendered=self.tender.value(),change_due=max(0,self.tender.value()-tot),payment_method=self.pay.currentText());s.add(sale);s.flush()
            for i in self.cart.values():p=s.get(Product,i["p"].id);p.quantity-=i["qty"];s.add(SaleItem(sale_id=sale.id,product_id=p.id,quantity=i["qty"],unit_price=p.price,discount=d));s.add(Audit(employee_id=self.e.id,action="SALE",details=f"Sale #{sale.id} ${tot:.2f}"))
            s.commit()
        self.make_receipt(sale);QMessageBox.information(self,"Complete",f"Sale #{sale.id}\nTotal ${tot:.2f}");self.cart.clear();self.tender.setValue(0);self.refresh()
    def make_receipt(self,sale):
        out=Path(__file__).resolve().parents[1]/"data"/f"receipt_{sale.id}.pdf";out.parent.mkdir(parents=True,exist_ok=True);c=canvas.Canvas(str(out),pagesize=letter);y=760;c.setFont("Helvetica-Bold",18);c.drawString(50,y,"DPN AQUA LABS");y-=25;c.setFont("Helvetica",10);c.drawString(50,y,f"Receipt #{sale.id} {sale.created_at:%Y-%m-%d %H:%M}");y-=30
        for i in self.cart.values():c.drawString(50,y,f"{i['qty']} x {i['p'].name}");c.drawRightString(540,y,f"${i['p'].price*i['qty']:.2f}");y-=16
        c.drawString(50,y,f"TOTAL: ${sale.total:.2f}");y-=16;c.drawString(50,y,f"Payment: {sale.payment_method}");c.save()
    def add_product(self):
        d,outer,l=scrollable_form_dialog(self,"Add Product",640,620);a=QLineEdit();b=QLineEdit();n=QLineEdit();cat=QLineEdit();cost=QDoubleSpinBox();price=QDoubleSpinBox();qty=QSpinBox();qty.setRange(0,100000);re=QSpinBox();re.setRange(0,100000)
        for x in [cost,price]:x.setMaximum(999999);x.setDecimals(2)
        for label,x in [("SKU",a),("Barcode",b),("Name",n),("Category",cat),("Cost",cost),("Price",price),("Qty",qty),("Reorder",re)]:l.addRow(label,x)
        ok=QPushButton("SAVE");ok.setObjectName("primary");ok.clicked.connect(d.accept);outer.addWidget(ok)
        if d.exec():
            with Session() as s:s.add(Product(sku=a.text(),barcode=b.text(),name=n.text(),category=cat.text(),cost=cost.value(),price=price.value(),quantity=qty.value(),reorder_point=re.value()));s.commit()
            self.refresh()
    def add_customer(self):
        d,outer,l=scrollable_form_dialog(self,"Add Customer",560,480);n=QLineEdit();p=QLineEdit();e=QLineEdit();l.addRow("Name",n);l.addRow("Phone",p);l.addRow("Email",e);b=QPushButton("SAVE");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
        if d.exec():
            with Session() as s:s.add(Customer(name=n.text(),phone=p.text(),email=e.text()));s.commit()
            self.refresh()
    def add_employee(self):
        d,outer,l=scrollable_form_dialog(self,"Add Employee",580,520);u=QLineEdit();n=QLineEdit();pin=QLineEdit();pin.setEchoMode(QLineEdit.Password);role=QComboBox();role.addItems(["Cashier","Manager","Admin"]);[l.addRow(x,y) for x,y in [("Username",u),("Name",n),("PIN",pin),("Role",role)]];b=QPushButton("SAVE");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
        if d.exec():
            if not validate_pin(pin.text().strip()):QMessageBox.warning(self,"User Management","PIN must contain 4 to 20 digits.");return
            with Session() as s:
                emp=Employee(username=u.text().strip(),name=n.text().strip(),pin="",role=role.currentText());set_employee_pin(emp,pin.text().strip());s.add(emp);s.commit()
            self.refresh()
    def edit_employee(self):
        r=self.et.currentRow() if hasattr(self,'et') else -1
        if r<0:return
        eid=int(self.et.item(r,0).text())
        with Session() as s:e=s.get(Employee,eid)
        if not e:return
        d,outer,f=scrollable_form_dialog(self,"Edit User",580,520);name=QLineEdit(e.name);user=QLineEdit(e.username);role=QComboBox();role.addItems(["Cashier","Manager","Admin"]);role.setCurrentText(e.role);active=QCheckBox("User is active");active.setChecked(e.active);f.addRow("Username",user);f.addRow("Display Name",name);f.addRow("Role",role);f.addRow("",active);b=QPushButton("SAVE CHANGES");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
        if d.exec():
            with Session() as s:
                x=s.get(Employee,eid);x.username=user.text().strip();x.name=name.text().strip();x.role=role.currentText();x.active=active.isChecked();s.add(Audit(employee_id=self.e.id,action="USER_EDIT",details=f"Updated user #{eid}"));s.commit()
            self.refresh()

    def reset_employee_pin(self):
        r=self.et.currentRow() if hasattr(self,'et') else -1
        if r<0:return
        eid=int(self.et.item(r,0).text());pin,ok=QInputDialog.getText(self,"Reset PIN","New PIN:",QLineEdit.Password)
        if ok and pin.strip():
            if not validate_pin(pin.strip()):QMessageBox.warning(self,"User Management","PIN must contain 4 to 20 digits.");return
            with Session() as s:
                x=s.get(Employee,eid);set_employee_pin(x,pin.strip());s.add(Audit(employee_id=self.e.id,action="PIN_RESET",details=f"Reset PIN for user #{eid}"));s.commit()
            QMessageBox.information(self,"User Management","PIN updated successfully.")

    def toggle_employee(self):
        r=self.et.currentRow() if hasattr(self,'et') else -1
        if r<0:return
        eid=int(self.et.item(r,0).text())
        if eid==self.e.id:QMessageBox.warning(self,"User Management","You cannot disable your own account.");return
        with Session() as s:
            x=s.get(Employee,eid);x.active=not x.active;s.add(Audit(employee_id=self.e.id,action="USER_STATUS",details=f"User #{eid} active={x.active}"));s.commit()
        self.refresh()

    def create_po(self):
        with Session() as s:
            low=s.query(Product).filter(Product.quantity<=Product.reorder_point).all()
            if not low:QMessageBox.information(self,"Purchasing","No low-stock products.");return
            po=PurchaseOrder(supplier="Primary Aquarium Supplier",status="DRAFT");s.add(po);s.flush()
            for p in low:
                qty=max(1,p.reorder_point*2-p.quantity);s.add(PurchaseItem(po_id=po.id,product_id=p.id,quantity=qty,unit_cost=p.cost));po.total+=qty*p.cost
            s.commit()
        QMessageBox.information(self,"Purchase Order",f"PO #{po.id} created for ${po.total:.2f}");self.refresh()
    def open_cash(self):
        d=QInputDialog.getDouble(self,"Open Cash Drawer","Opening cash:",100,0,999999,2)
        if d[1]:
            with Session() as s:s.add(CashSession(employee_id=self.e.id,opening=d[0]));s.commit()
            self.refresh()
    def close_cash(self):
        with Session() as s:
            cs=s.query(CashSession).filter_by(status="OPEN").order_by(CashSession.id.desc()).first()
            if not cs:return
            amt=QInputDialog.getDouble(self,"Close Drawer","Actual cash:",0,0,999999,2)
            if not amt[1]:return
            sales=sum(x.total for x in s.query(Sale).filter(Sale.payment_method=="Cash",Sale.created_at>=cs.opened_at).all());cs.expected=cs.opening+sales;cs.closing=amt[0];cs.variance=cs.closing-cs.expected;cs.status="CLOSED";cs.closed_at=datetime.now();s.commit()
        QMessageBox.information(self,"Reconciliation",f"Expected: ${cs.expected:.2f}\nActual: ${cs.closing:.2f}\nVariance: ${cs.variance:.2f}");self.refresh()
    def refund(self):
        r=self.ret.currentRow()
        if r<0:return
        saleid=int(self.ret.item(r,0).text());d=QInputDialog.getText(self,"Refund","Reason:",text="Customer return")
        if not d[1]:return
        with Session() as s:
            sale=s.get(Sale,saleid);s.add(Return(sale_id=saleid,amount=sale.total,reason=d[0]));sale.status="REFUNDED"
            for item in s.query(SaleItem).filter_by(sale_id=saleid).all():s.get(Product,item.product_id).quantity+=item.quantity
            s.add(Audit(employee_id=self.e.id,action="REFUND",details=f"Sale #{saleid} ${sale.total:.2f}"));s.commit()
        self.refresh()
    def ack_alert(self):
        r=self.at.currentRow()
        if r<0:return
        aid=int(self.at.item(r,0).data(0) or 0) if self.at.item(r,0) else 0
        with Session() as s:
            alerts=s.query(Alert).filter_by(acknowledged=False).all()
            if r<len(alerts):alerts[r].acknowledged=True;s.commit()
        self.refresh()
    def _update_ui_clock(self):
        if hasattr(self,"clock"):
            self.clock.setText(datetime.now().strftime("%a %b %d • %I:%M:%S %p"))
    def system_setup(self):
        w,l=self.page_shell("System Setup","Facility identity, MQTT connectivity and application configuration")
        f,v=self.panel("Facility Configuration","Settings are stored locally for this workstation. Use TLS and secured credentials for production MQTT.")
        form=QFormLayout();fac=QLineEdit(self.config.get("facility_name","DPN Aqua Labs"));host=QLineEdit(self.config.get("mqtt",{}).get("host","127.0.0.1"));port=QSpinBox();port.setRange(1,65535);port.setValue(self.config.get("mqtt",{}).get("port",1883));tls=QCheckBox("Require encrypted MQTT transport");tls.setChecked(self.config.get("mqtt",{}).get("tls",False));user=QLineEdit(self.config.get("mqtt",{}).get("username",""));pw=QLineEdit(self.config.get("mqtt",{}).get("password",""));pw.setEchoMode(QLineEdit.Password)
        for a,b in [("Facility Name",fac),("MQTT Broker",host),("MQTT Port",port),("Security",tls),("MQTT Username",user),("MQTT Password",pw)]:form.addRow(a,b)
        v.addLayout(form);saveb=QPushButton("Save Configuration");saveb.setObjectName("primary")
        def saveit():
            # Preserve Store Hub, pairing, terminal and retail-hardware settings.
            self.config["facility_name"]=fac.text().strip() or "DPN Aqua Labs"
            mqtt=self.config.setdefault("mqtt",{})
            mqtt.update({"host":host.text().strip(),"port":port.value(),"tls":tls.isChecked(),"username":user.text().strip(),"password":pw.text()})
            self.config["setup_complete"]=True
            save_config(self.config);self.secure_mqtt={"username":user.text().strip(),"password":pw.text()};QMessageBox.information(self,"DPN Aqua Labs","Configuration saved successfully.")
        saveb.clicked.connect(saveit);v.addWidget(saveb,0,Qt.AlignRight);l.addWidget(f);l.addStretch();return w
    def emergency_center(self):
        w,l=self.page_shell("Emergency Command Center","High-priority aquarium incidents and immediate response controls")
        banner=QFrame();banner.setObjectName('card');bl=QHBoxLayout(banner);self.ec_status=QLabel("SYSTEM NOMINAL");self.ec_status.setStyleSheet(f"font-size:23px;font-weight:900;color:{G}");bl.addWidget(self.ec_status);bl.addStretch();b=QPushButton("Acknowledge All Visible");b.clicked.connect(self.ack_all);bl.addWidget(b);l.addWidget(banner)
        f,v=self.panel("Active Incident Queue","Critical alarms should be reviewed before acknowledgement. Recommended response is shown for rapid triage.");self.ec=self.modern_table(["Severity","Tank","Alarm","Time","Ack","Recommended Response"]);v.addWidget(self.ec);l.addWidget(f,1);return w
    def history_page(self):
        w,l=self.page_shell("Telemetry History","Review tank trends and compare recent water parameters")
        f,v=self.panel("Trend Explorer","Choose a tank and metric, then load the latest 100 observations.");row=QHBoxLayout();self.hist_tank=QComboBox();self.hist_metric=QComboBox();self.hist_metric.addItems(["temperature","ph","salinity","water_level"]);b=QPushButton("Load Trend");b.setObjectName("primary");b.clicked.connect(self.load_graph);row.addWidget(QLabel("Tank"));row.addWidget(self.hist_tank);row.addWidget(QLabel("Metric"));row.addWidget(self.hist_metric);row.addWidget(b);row.addStretch();v.addLayout(row);self.chart=TelemetryChart();v.addWidget(self.chart);self.hist_table=self.modern_table(["Time","Temperature","pH","Salinity","Level"]);v.addWidget(self.hist_table);l.addWidget(f,1);return w
    def load_graph(self):
        tank=self.hist_tank.currentText()
        with Session() as s:
            t=s.query(Tank).filter_by(name=tank).first()
            if not t:return
            rows=s.query(Reading).filter_by(tank_id=t.id).order_by(Reading.created_at.desc()).limit(100).all()[::-1]
        metric=self.hist_metric.currentText();self.chart.set_series([(x.created_at,getattr(x,metric)) for x in rows])
        self.hist_table.setRowCount(len(rows))
        for r,x in enumerate(rows):
            vals=[x.created_at.strftime("%m/%d %H:%M"),x.temperature,x.ph,x.salinity,x.water_level]
            for c,v in enumerate(vals):self.hist_table.setItem(r,c,QTableWidgetItem(str(v)))
    def ack_all(self):
        with Session() as s:
            for a in s.query(Alert).filter_by(acknowledged=False).all():a.acknowledged=True
            s.commit()
        self.refresh()
    def equipment(self):
        w,l=self.page_shell("Equipment Control","Supervisory device commands with audit logging and MQTT dispatch")
        f,v=self.panel("Connected Equipment","Physical safety interlocks remain authoritative even when commands are issued from this console.");self.eq=self.modern_table(["Device","Type","Tank","Online","Last Seen","Last Command","Result"]);v.addWidget(self.eq);row=QHBoxLayout();self.cmd=QComboBox();self.cmd.addItems(["ON","OFF","RESET","STATUS"]);row.addWidget(QLabel("Command"));row.addWidget(self.cmd);b=QPushButton("Send to Selected Device");b.setObjectName('primary');b.clicked.connect(self.send_command);row.addWidget(b);row.addStretch();v.addLayout(row);l.addWidget(f,1);return w
    def thresholds(self):
        w,l=self.page_shell("Tank Thresholds","Warning and critical operating limits for every monitored water parameter")
        f,v=self.panel("Threshold Matrix","Edit the selected row to tune warning and critical boundaries without changing the underlying tank record.");self.th=self.modern_table(["Tank","Metric","Warn Low","Warn High","Critical Low","Critical High","Enabled"]);v.addWidget(self.th);b=QPushButton("Edit Selected Threshold");b.setObjectName('primary');b.clicked.connect(self.edit_threshold);v.addWidget(b,0,Qt.AlignRight);l.addWidget(f,1);return w
    def notifications_page(self):
        w,l=self.page_shell("Notifications","Escalation destinations for operational and aquarium alerts",[("+ Add Endpoint",self.add_endpoint,"primary")])
        f,v=self.panel("Alert Destinations","Local, email, push and webhook destinations can be staged here for alert delivery.");self.nt=self.modern_table(["Name","Type","Destination","Enabled","State"]);v.addWidget(self.nt);l.addWidget(f,1);return w
    def maintenance_page(self):
        w,l=self.page_shell("Maintenance","Preventive service tasks for pumps, sensors, gateways and life-support equipment",[("+ Add Task",self.add_maintenance,"primary")])
        f,v=self.panel("Service Schedule","Track upcoming maintenance by device so life-support work is visible before it becomes urgent.");self.mt=self.modern_table(["Device","Task","Due","Status","Notes","ID"]);v.addWidget(self.mt);l.addWidget(f,1);return w
    def send_command(self):
        r=self.eq.currentRow()
        if r<0:return
        with Session() as s:
            rows=s.query(Device).all()
            if r>=len(rows):return
            d=rows[r];cmd=self.cmd.currentText()
            c=EquipmentCommand(device_id=d.id,command=cmd,payload="{}")
            s.add(c);s.add(Audit(employee_id=self.e.id,action="EQUIPMENT_COMMAND",details=f"{d.name}: {cmd}"))
            s.commit()
            if self.mqtt and self.mqtt.connected:self.mqtt.publish(d.topic,{"command":cmd})
        self.refresh()
    def edit_threshold(self):
        r=self.th.currentRow()
        if r<0:return
        with Session() as s:
            rows=s.query(Threshold).all()
            if r>=len(rows):return
            x=rows[r]
            d,outer,f=scrollable_form_dialog(self,"Edit Threshold",560,520)
            vals=[]
            for label,val in [("Warn Low",x.low_warning),("Warn High",x.high_warning),("Critical Low",x.low_critical),("Critical High",x.high_critical)]:
                z=QDoubleSpinBox();z.setRange(-10000,10000);z.setDecimals(3);z.setValue(val if val is not None else 0);f.addRow(label,z);vals.append(z)
            b=QPushButton("SAVE");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
            if d.exec():
                x.low_warning,x.high_warning,x.low_critical,x.high_critical=[z.value() for z in vals];s.commit()
        self.refresh()
    def add_endpoint(self):
        d,outer,f=scrollable_form_dialog(self,"Add Notification Endpoint",600,500);n=QLineEdit();typ=QComboBox();typ.addItems(["LOCAL","EMAIL","PUSH","WEBHOOK"]);dest=QLineEdit();f.addRow("Name",n);f.addRow("Type",typ);f.addRow("Destination",dest);b=QPushButton("SAVE");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
        if d.exec():
            with Session() as s:s.add(NotificationEndpoint(name=n.text(),endpoint_type=typ.currentText(),destination=dest.text(),enabled=True));s.commit()
            self.refresh()
    def add_maintenance(self):
        d,outer,f=scrollable_form_dialog(self,"Add Maintenance Task",620,520);dev=QComboBox();title=QLineEdit();notes=QLineEdit()
        with Session() as s:
            for x in s.query(Device).all():dev.addItem(x.name,x.id)
        f.addRow("Device",dev);f.addRow("Task",title);f.addRow("Notes",notes);b=QPushButton("SAVE");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
        if d.exec():
            from datetime import timedelta
            with Session() as s:s.add(Maintenance(device_id=dev.currentData(),title=title.text(),due_at=datetime.now()+timedelta(days=30),notes=notes.text()));s.commit()
            self.refresh()
    def tank_control(self):
        w,l=self.page_shell("Tank Control Center","Live water parameters, state and system connectivity across the entire facility")
        cards=QHBoxLayout();a,self.tank_total=self.stat_card("Managed Tanks","0","Configured systems",True);cards.addWidget(a);b,self.tank_warning=self.stat_card("Warnings","0","Needs review");cards.addWidget(b);c,self.tank_critical=self.stat_card("Critical","0","Immediate action");cards.addWidget(c);l.addLayout(cards)
        f,v=self.panel("Live Tank Operations","Only readings received from configured hardware are shown. Flow and ORP remain unavailable until corresponding telemetry fields are configured.");self.control=self.modern_table(["Tank","Status","Temp","pH","Salinity","Level","Flow","ORP","Last Seen"]);v.addWidget(self.control);row=QHBoxLayout();b=QPushButton("Connect MQTT");b.setObjectName('primary');b.clicked.connect(self.connect_mqtt_dialog);row.addWidget(b);row.addStretch();v.addLayout(row);l.addWidget(f,1);return w
    def device_provisioning(self):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(self.head("Device Provisioning","Register a tank controller and bind its MQTT topic"))
        f=QFormLayout();name=QLineEdit();typ=QComboBox();typ.addItems(["MQTT Gateway","Temperature","pH","Salinity","Water Level","Flow","Heater","Chiller","Return Pump","ATO","Doser","Leak Sensor"]);tank=QComboBox()
        with Session() as s:
            for t in s.query(Tank).all():tank.addItem(t.name,t.id)
        topic=QLineEdit("dpn/tanks/");f.addRow("Device Name",name);f.addRow("Type",typ);f.addRow("Tank",tank);f.addRow("MQTT Topic",topic);l.addLayout(f)
        b=QPushButton("REGISTER DEVICE");b.setObjectName("primary")
        def add():
            with Session() as s:s.add(Device(tank_id=tank.currentData(),name=name.text(),device_type=typ.currentText(),topic=topic.text(),enabled=True,online=False));s.commit()
            self.refresh();QMessageBox.information(self,"Device","Device registered.")
        b.clicked.connect(add);l.addWidget(b);return w
    def backups_page(self):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(self.head("Encrypted Backups","Create and track local business-data backups"))
        self.bt=self.modern_table(["Created","Path","Result","Notes"]);l.addWidget(self.bt)
        b=QPushButton("CREATE BACKUP");b.setObjectName("primary");b.clicked.connect(self.make_backup);l.addWidget(b);return w
    def make_backup(self):
        from cryptography.fernet import Fernet
        key=Fernet.generate_key()
        path=Path.home()/".dpn_aqua_labs"/f"backup_{datetime.now():%Y%m%d_%H%M%S}.dpn"
        db_path=DB
        if not db_path.exists(): QMessageBox.warning(self,"Backup","Database file was not found.");return
        create_backup(db_path,path,key)
        with Session() as s:s.add(BackupRecord(path=str(path),result="SUCCESS",notes="Encryption key must be stored securely by the operator."));s.commit()
        QMessageBox.information(self,"Backup Created",f"Encrypted backup created:\n{path}\n\nStore the encryption key securely; without it the backup cannot be restored.")
        self.refresh()
    def recovery_page(self):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(self.head("Disaster Recovery","Verify the database and restore a backup into a protected pre-restore copy"))
        self.rec=QLabel("Recovery readiness: checking…");l.addWidget(self.rec)
        self.restore_path=QLineEdit();self.restore_path.setPlaceholderText("Path to encrypted .dpn backup")
        self.key=QLineEdit();self.key.setPlaceholderText("Fernet recovery key");self.key.setEchoMode(QLineEdit.Password)
        l.addWidget(self.restore_path);l.addWidget(self.key)
        row=QHBoxLayout();b=QPushButton("VERIFY LIVE DATABASE");b.clicked.connect(self.verify_recovery);row.addWidget(b);b=QPushButton("RESTORE BACKUP");b.setObjectName("primary");b.clicked.connect(self.restore_selected);row.addWidget(b);l.addLayout(row)
        return w
    def verify_recovery(self):
        try:
            ok=recovery_drill(str(DB))
            self.rec.setText("Recovery readiness: DATABASE INTEGRITY OK" if ok else "DATABASE INTEGRITY FAILED")
        except Exception as ex:self.rec.setText(f"Recovery check failed: {ex}")
    def restore_selected(self):
        if not self.restore_path.text() or not self.key.text():return
        try:
            safety=restore_backup(self.restore_path.text(),self.key.text().encode(),DB)
            self.rec.setText(f"RESTORE COMPLETE. Pre-restore copy: {safety}")
            self.refresh()
        except Exception as ex:QMessageBox.critical(self,"Restore Failed",str(ex))
    def permissions_page(self):
        w,l=self.page_shell("Permissions & Roles","Role-based access control for store, aquarium and administrative functions")
        roles=["Admin","Manager","Cashier"];perms=["pos","inventory","inventory_view","customers","livestock","tanks","tank_view","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","purchasing","cash","returns","reports","audit"]
        with Session() as s:
            if s.query(RolePermission).count()==0:
                defaults={"Admin":perms,"Manager":["pos","inventory","customers","livestock","tanks","tank_view","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","purchasing","cash","returns","reports","audit"],"Cashier":["pos","customers","livestock","inventory_view","returns","cash"]}
                for role in roles:
                    for perm in perms:s.add(RolePermission(role=role,permission=perm,enabled=perm in defaults.get(role,[])))
                s.commit()
        f,v=self.panel("Role Permission Matrix","Select a role, then enable only the capabilities that role needs. Changes are audit logged.");rr=QHBoxLayout();rr.addWidget(QLabel("Role"));self.perm_role=QComboBox();self.perm_role.addItems(roles);self.perm_role.currentTextChanged.connect(self.load_permission_matrix);rr.addWidget(self.perm_role);rr.addStretch();v.addLayout(rr);self.perm_table=self.modern_table(["Permission","Enabled"]);self.perm_table.setRowCount(len(perms));v.addWidget(self.perm_table);b=QPushButton("Save Role Permissions");b.setObjectName('primary');b.clicked.connect(self.save_permission_matrix);v.addWidget(b,0,Qt.AlignRight);l.addWidget(f,1);self.load_permission_matrix();return w

    def load_permission_matrix(self):
        if not hasattr(self,'perm_table'):return
        role=self.perm_role.currentText();
        with Session() as s:rows={x.permission:x.enabled for x in s.query(RolePermission).filter_by(role=role).all()}
        perms=[self.perm_table.item(r,0).text() if self.perm_table.item(r,0) else "" for r in range(self.perm_table.rowCount())]
        if not any(perms):
            perms=["pos","inventory","inventory_view","customers","livestock","tanks","tank_view","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","purchasing","cash","returns","reports","audit"]
            for r,p in enumerate(perms):self.perm_table.setItem(r,0,QTableWidgetItem(p))
        for r,p in enumerate(perms):
            chk=QCheckBox();chk.setChecked(bool(rows.get(p,False)));cell=QWidget();ll=QHBoxLayout(cell);ll.setContentsMargins(8,0,0,0);ll.addWidget(chk);ll.addStretch();self.perm_table.setCellWidget(r,1,cell)

    def save_permission_matrix(self):
        role=self.perm_role.currentText();
        with Session() as s:
            for r in range(self.perm_table.rowCount()):
                perm=self.perm_table.item(r,0).text();w=self.perm_table.cellWidget(r,1);chk=w.findChild(QCheckBox) if w else None
                x=s.query(RolePermission).filter_by(role=role,permission=perm).first()
                if not x:x=RolePermission(role=role,permission=perm);s.add(x)
                x.enabled=bool(chk.isChecked()) if chk else False
            s.add(Audit(employee_id=self.e.id,action="PERMISSIONS_UPDATE",details=f"Updated role permissions: {role}"));s.commit()
        QMessageBox.information(self,"Permissions","Role permissions saved.")

    def devices(self):
        w,l=self.page_shell("Device & Gateway Manager","MQTT endpoints, device health, heartbeat and tank assignment")
        f,v=self.panel("Registered Devices","Review whether each gateway, heater and pump is enabled, online and recently seen.");self.dv=self.modern_table(["Device","Type","Tank","Topic","Enabled","Online","Last Seen"]);v.addWidget(self.dv);l.addWidget(f,1);return w
    def automation(self):
        w,l=self.page_shell("Automation","Supervisory rules for alerts and equipment response",[("+ Add Rule",self.add_rule,"primary")])
        f,v=self.panel("Automation Rules","Rules supplement—not replace—independent physical safety interlocks.");self.ar=self.modern_table(["Rule","Condition","Action","Enabled"]);v.addWidget(self.ar);l.addWidget(f,1);return w
    def process_telemetry(self,tank_name,data,when):
        required=("temperature","ph","salinity","water_level")
        if not tank_name or not isinstance(data,dict) or any(data.get(k) is None for k in required):
            return
        try:
            values={k:float(data[k]) for k in required}
        except (TypeError,ValueError):
            return
        with Session() as s:
            t=s.query(Tank).filter_by(name=tank_name).first()
            if not t:return
            s.add(Reading(tank_id=t.id,temperature=values["temperature"],ph=values["ph"],salinity=values["salinity"],water_level=values["water_level"]))
            device=s.query(Device).filter_by(tank_id=t.id,device_type="MQTT Gateway").first()
            if device:device.online=True;device.last_seen=when
            thresholds=s.query(Threshold).filter_by(tank_id=t.id,enabled=True).all()
            for th in thresholds:
                raw_value = values.get(th.metric, data.get(th.metric))
                if raw_value is None:
                    continue
                try:
                    val = float(raw_value)
                except (TypeError, ValueError):
                    continue
                severity=None
                if th.low_critical is not None and val<th.low_critical:severity="CRITICAL"
                elif th.high_critical is not None and val>th.high_critical:severity="CRITICAL"
                elif th.low_warning is not None and val<th.low_warning:severity="WARNING"
                elif th.high_warning is not None and val>th.high_warning:severity="WARNING"
                if severity:
                    msg=f"{t.name}: {th.metric}={val} outside configured {severity.lower()} threshold"
                    s.add(Alert(tank_id=t.id,severity=severity,message=msg))
                    t.status=severity
                else:t.status="NORMAL"
            s.commit()
    def connect_mqtt_dialog(self):
        host,ok=QInputDialog.getText(self,"MQTT Gateway","Broker host:",text="127.0.0.1")
        if not ok:return
        port,ok=QInputDialog.getInt(self,"MQTT Gateway","Port:",1883,1,65535)
        if not ok:return
        try:
            self.mqtt=MQTTGateway(lambda topic,data,when:self.process_telemetry(data.get("tank"),data,when),lambda online:None)
            self.mqtt.connect(host,port,username=self.secure_mqtt.get("username") or None,password=self.secure_mqtt.get("password") or None,tls=self.config.get("mqtt",{}).get("tls",False))
            with Session() as s:
                for d in s.query(Device).filter_by(device_type="MQTT Gateway").all():self.mqtt.subscribe(d.topic)
                s.commit()
            QMessageBox.information(self,"MQTT","Connected. Registered tank topics subscribed.")
        except Exception as ex:QMessageBox.warning(self,"MQTT",str(ex))
    def add_rule(self):
        d,outer,f=scrollable_form_dialog(self,"Add Automation Rule",620,520);n=QLineEdit();c=QLineEdit();a=QLineEdit();f.addRow("Name",n);f.addRow("Condition",c);f.addRow("Action",a);b=QPushButton("SAVE");b.setObjectName("primary");b.clicked.connect(d.accept);outer.addWidget(b)
        if d.exec():
            with Session() as s:s.add(AutomationRule(name=n.text(),condition=c.text(),action=a.text(),enabled=True));s.commit()
            self.refresh()
    def refresh(self):
        with Session() as s:
            start=datetime.now().replace(hour=0,minute=0,second=0,microsecond=0);sales=s.query(Sale).filter(Sale.created_at>=start).all();products=s.query(Product).all();alerts=s.query(Alert).filter_by(acknowledged=False).all()
            if hasattr(self,"m1"):self.m1.setText(f"${sum(x.total for x in sales):,.2f}");self.m2.setText(str(sum(p.quantity for p in products)));self.m3.setText(str(sum(p.quantity<=p.reorder_point for p in products)));self.m4.setText(str(len(alerts)))
            if hasattr(self,"recent_sales"):
                recent=s.query(Sale).order_by(Sale.id.desc()).limit(12).all();self.recent_sales.setRowCount(len(recent))
                for r,x in enumerate(recent):
                    for c,v in enumerate([f"#{x.id}",x.created_at.strftime("%H:%M"),x.payment_method,f"${x.total:.2f}"]):self.recent_sales.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"dashboard_attention"):
                low=[p for p in products if p.quantity<=p.reorder_point];self.dashboard_attention.setRowCount(len(low))
                for r,p in enumerate(low):
                    for c,v in enumerate([p.name,p.quantity,p.reorder_point]):self.dashboard_attention.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"pos_products"):self.load_pos_products()
            if hasattr(self,"customer"):self.load_pos_customers()
            if hasattr(self,"inv"):
                self.inv.setRowCount(len(products))
                for r,p in enumerate(products):
                    for c,v in enumerate([p.sku,p.barcode,p.name,p.category,f"${p.cost:.2f}",f"${p.price:.2f}",p.quantity]):self.inv.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"ct"):
                rows=s.query(Customer).all();q=self.ct_search.text().strip().lower() if hasattr(self,'ct_search') else '';rows=[x for x in rows if not q or q in (x.name or '').lower() or q in (x.phone or '').lower() or q in (x.email or '').lower()];self.ct.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.id,x.name,x.phone,x.email,x.notes]):self.ct.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"lt"):
                rows=s.query(Livestock).all();self.lt.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.tag,x.name,x.species,x.cost,x.price,x.tank,x.status]):self.lt.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"tt"):
                tanks=s.query(Tank).all();self.tt.setRowCount(len(tanks))
                for r,t in enumerate(tanks):
                    rd=s.query(Reading).filter_by(tank_id=t.id).order_by(Reading.created_at.desc()).first()
                    for c,v in enumerate([t.name,t.location,t.status,rd.temperature if rd else "—",rd.ph if rd else "—",rd.salinity if rd else "—",rd.water_level if rd else "—"]):self.tt.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"at"):
                self.at.setRowCount(len(alerts))
                for r,a in enumerate(alerts):
                    for c,v in enumerate([a.severity,a.message,a.created_at.strftime("%m/%d %H:%M"),"NO"]):self.at.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"pt"):
                low=[p for p in products if p.quantity<=p.reorder_point];self.pt.setRowCount(len(low))
                for r,p in enumerate(low):
                    for c,v in enumerate([p.sku,p.name,p.quantity,p.reorder_point,max(1,p.reorder_point*2-p.quantity)]):self.pt.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"ret"):
                rows=s.query(Sale).order_by(Sale.id.desc()).limit(100).all();self.ret.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.id,x.created_at.strftime("%Y-%m-%d"),f"${x.total:.2f}",x.payment_method,x.status]):self.ret.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"et"):
                rows=s.query(Employee).all();q=self.employee_search.text().strip().lower() if hasattr(self,'employee_search') else '';rows=[x for x in rows if not q or q in (x.username or '').lower() or q in (x.name or '').lower() or q in (x.role or '').lower()];self.et.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    status="ACTIVE" if x.active else "DISABLED"
                    for c,v in enumerate([x.id,x.username,x.name,x.role,status,"—"]):self.et.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"audit"):
                rows=s.query(Audit).order_by(Audit.id.desc()).limit(200).all();self.audit.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.created_at.strftime("%Y-%m-%d %H:%M"),x.action,x.details,x.employee_id or "—"]):self.audit.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"control"):
                tanks=s.query(Tank).all();self.control.setRowCount(len(tanks))
                for r,t in enumerate(tanks):
                    rd=s.query(Reading).filter_by(tank_id=t.id).order_by(Reading.created_at.desc()).first()
                    vals=[t.name,t.status,rd.temperature if rd else "—",rd.ph if rd else "—",rd.salinity if rd else "—",rd.water_level if rd else "—","—","—",rd.created_at.strftime("%H:%M:%S") if rd else "—"]
                    for c,v in enumerate(vals):self.control.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"dv"):
                rows=s.query(Device).all();self.dv.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    tank=s.get(Tank,x.tank_id).name if x.tank_id else "—"
                    vals=[x.name,x.device_type,tank,x.topic,x.enabled,x.online,x.last_seen.strftime("%Y-%m-%d %H:%M:%S") if x.last_seen else "—"]
                    for c,v in enumerate(vals):self.dv.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"ar"):
                rows=s.query(AutomationRule).all();self.ar.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.name,x.condition,x.action,x.enabled]):self.ar.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"tanks_grid"):
                tanks=s.query(Tank).all();self.tanks_grid.setRowCount(len(tanks))
                critical=warning=0
                for r,t in enumerate(tanks):
                    reading=s.query(Reading).filter_by(tank_id=t.id).order_by(Reading.created_at.desc()).first()
                    devices=s.query(Device).filter_by(tank_id=t.id).all()
                    state=classify(type("T",(),{
                        "online": all(d.online for d in devices) if devices else True,
                        "leak":False,"sensor_failed":False,"flow":getattr(reading,"flow",100) if reading else 100,
                        "pump_failed":False,"temperature":reading.temperature if reading else 78,
                        "ph":reading.ph if reading else 8.1,"salinity":reading.salinity if reading else 1.025,
                        "water_level":reading.water_level if reading else 100})())
                    if state==FacilityState.CRITICAL:critical+=1
                    elif state==FacilityState.WARNING:warning+=1
                    vals=[t.name,state.value,reading.temperature if reading else "—",reading.ph if reading else "—",reading.salinity if reading else "—",reading.water_level if reading else "—",getattr(reading,"flow","—") if reading else "—",reading.created_at.strftime("%H:%M:%S") if reading else "—"]
                    for c,v in enumerate(vals):self.tanks_grid.setItem(r,c,QTableWidgetItem(str(v)))
                state="CRITICAL" if critical else ("WARNING" if warning else "NOMINAL")
                if hasattr(self,"health"):
                    self.health.setText(f"FACILITY STATUS: {state}")
                    self.health.setStyleSheet(f"font-size:24px;font-weight:900;color:{R if critical else (O if warning else G)}")
            if hasattr(self,"hist_tank"):
                current=self.hist_tank.currentText()
                self.hist_tank.blockSignals(True);self.hist_tank.clear();self.hist_tank.addItems([t.name for t in s.query(Tank).all()])
                if current and self.hist_tank.findText(current)>=0:self.hist_tank.setCurrentText(current)
                self.hist_tank.blockSignals(False)
            if hasattr(self,"ec"):
                rows=s.query(Alert).filter_by(acknowledged=False).order_by(Alert.created_at.desc()).all();self.ec.setRowCount(len(rows))
                self.ec_status.setText("CRITICAL CONDITIONS ACTIVE" if any(x.severity=="CRITICAL" for x in rows) else ("WARNINGS ACTIVE" if rows else "SYSTEM NOMINAL"))
                self.ec_status.setStyleSheet(f"font-size:28px;font-weight:900;color:{R if any(x.severity=='CRITICAL' for x in rows) else (O if rows else G)}")
                for r,x in enumerate(rows):
                    tank=s.get(Tank,x.tank_id).name if x.tank_id else "Facility"
                    resp="Inspect immediately" if x.severity=="CRITICAL" else "Review condition"
                    vals=[x.severity,tank,x.message,x.created_at.strftime("%Y-%m-%d %H:%M:%S"),"NO",resp]
                    for c,v in enumerate(vals):self.ec.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"bt"):
                rows=s.query(BackupRecord).order_by(BackupRecord.created_at.desc()).all();self.bt.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.created_at.strftime("%Y-%m-%d %H:%M"),x.path,x.result,x.notes]):self.bt.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"eq"):
                rows=s.query(Device).all();self.eq.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    tank=s.get(Tank,x.tank_id).name if x.tank_id else "—"
                    last=s.query(EquipmentCommand).filter_by(device_id=x.id).order_by(EquipmentCommand.id.desc()).first()
                    vals=[x.name,x.device_type,tank,x.online,x.last_seen.strftime("%H:%M:%S") if x.last_seen else "—",last.command if last else "—",last.result if last else "—"]
                    for c,v in enumerate(vals):self.eq.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"th"):
                rows=s.query(Threshold).all();self.th.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    tank_obj=s.get(Tank,x.tank_id);tank=tank_obj.name if tank_obj else f"Missing tank #{x.tank_id}"
                    vals=[tank,x.metric,x.low_warning,x.high_warning,x.low_critical,x.high_critical,x.enabled]
                    for c,v in enumerate(vals):self.th.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"nt"):
                rows=s.query(NotificationEndpoint).all();self.nt.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    for c,v in enumerate([x.name,x.endpoint_type,x.destination,x.enabled,"READY" if x.enabled else "DISABLED"]):self.nt.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"mt"):
                rows=s.query(Maintenance).order_by(Maintenance.due_at).all();self.mt.setRowCount(len(rows))
                for r,x in enumerate(rows):
                    dev=s.get(Device,x.device_id)
                    vals=[dev.name if dev else f"Missing device #{x.device_id}",x.title,x.due_at.strftime("%Y-%m-%d") if x.due_at else "—",x.status,x.notes,x.id]
                    for c,v in enumerate(vals):self.mt.setItem(r,c,QTableWidgetItem(str(v)))
            if hasattr(self,"live_count"):
                livestock=s.query(Livestock).all();self.live_count.setText(str(len(livestock)));self.quar_count.setText(str(sum((x.status or '').lower()=='quarantine' for x in livestock)));self.live_value.setText(f"${sum(x.price for x in livestock):,.2f}")
            if hasattr(self,"po_low"):
                low=[p for p in products if p.quantity<=p.reorder_point];self.po_low.setText(str(len(low)));self.po_cost.setText(f"${sum(max(1,p.reorder_point*2-p.quantity)*p.cost for p in low):,.2f}");self.po_open.setText(str(s.query(PurchaseOrder).filter_by(status='DRAFT').count()))
            if hasattr(self,"cashbox"):
                open_cs=s.query(CashSession).filter_by(status='OPEN').order_by(CashSession.id.desc()).first();self.cashbox.setText("OPEN" if open_cs else "CLOSED");self.cash_expected.setText(f"${(open_cs.opening + sum(x.total for x in sales if x.payment_method=='Cash')) if open_cs else 0:,.2f}");last=s.query(CashSession).filter_by(status='CLOSED').order_by(CashSession.id.desc()).first();self.cash_variance.setText(f"${(last.variance or 0) if last else 0:,.2f}")
            if hasattr(self,"tank_total"):
                ts=s.query(Tank).all();self.tank_total.setText(str(len(ts)));self.tank_warning.setText(str(sum(t.status=='WARNING' for t in ts)));self.tank_critical.setText(str(sum(t.status=='CRITICAL' for t in ts)))
            if hasattr(self,"report"):
                gross=sum(x.total for x in sales);cost=sum(sum(i.unit_price*i.quantity for i in s.query(SaleItem).filter_by(sale_id=x.id).all()) for x in sales)
                if hasattr(self,'rep_sales'):self.rep_sales.setText(f"${gross:,.2f}");self.rep_tx.setText(str(len(sales)));self.rep_inv.setText(f"${sum(p.price*p.quantity for p in products):,.2f}")
                self.report.setText(f"Today's sales: ${gross:,.2f}\nTransactions: {len(sales)}\nInventory retail value: ${sum(p.price*p.quantity for p in products):,.2f}\nInventory cost value: ${sum(p.cost*p.quantity for p in products):,.2f}\nEstimated gross sales less item retail basis: ${gross-cost:,.2f}")

# DPN Aqua Labs modern retail workspace overlays.
from .modern_ui import apply_modern_ui
apply_modern_ui(Main)
from .modern_ui_v19 import apply_modern_ui_v19
apply_modern_ui_v19(Main)

from .modern_ui_v20 import apply_modern_ui_v20
apply_modern_ui_v20(Main)

from .modern_ui_v21 import apply_modern_ui_v21
apply_modern_ui_v21(Main)

from .modern_ui_v22 import apply_modern_ui_v22
apply_modern_ui_v22(Main)

from .modern_ui_v23 import apply_modern_ui_v23
apply_modern_ui_v23(Main)

# v2.4 advanced operations/UI overlay
from .modern_ui_v24 import apply_modern_ui_v24
apply_modern_ui_v24(Main)

# v2.5 advanced register, workforce and store-operations overlay
from .modern_ui_v25 import apply_modern_ui_v25
apply_modern_ui_v25(Main)

# v2.6 central multi-terminal store network overlay
from .modern_ui_v26 import apply_modern_ui_v26
apply_modern_ui_v26(Main)
from .modern_ui_v27 import apply_modern_ui_v27
apply_modern_ui_v27(Main)

# v2.8 one-click first Store Hub setup overlay
from .modern_ui_v28 import apply_modern_ui_v28
apply_modern_ui_v28(Main)

# v2.9 Store Database Doctor + self-hosted website / omnichannel overlay
from .modern_ui_v29 import apply_modern_ui_v29
apply_modern_ui_v29(Main)

# v2.10 connected-workstation performance overlay
from .modern_ui_v210 import apply_modern_ui_v210
apply_modern_ui_v210(Main)

# v2.10.6 reliable compact PIN lock + Sales Lead-or-higher manager override
from .modern_ui_v2106 import apply_modern_ui_v2106
apply_modern_ui_v2106(Main)
# v2.10.8 consolidated Terminal Command Center. This is the single active
# terminal-presence/management UI layer; obsolete competing refresh overlays
# were removed to keep terminal rows stable and terminal edits authoritative.
from .modern_ui_v2108 import apply_modern_ui_v2108
apply_modern_ui_v2108(Main)

# v2.11.1 advanced Store Operations, aquarium administration, recurring
# maintenance automation and production reporting overlay. Keep this final so
# its page/refresh implementations are authoritative.
from .modern_ui_v2110 import apply_modern_ui_v2110
apply_modern_ui_v2110(Main)

# v2.11.6 final Store Network routing hardening. Keep LAST so no legacy
# compatibility overlay can replace Terminal Command Center.
from .modern_ui_v2113 import apply_modern_ui_v2113
apply_modern_ui_v2113(Main)

# v2.11.6 cached-page replacement. v2.7 constructs Store Network directly
# during build(), so this MUST remain last to replace any already-created
# legacy page with the actual advanced Terminal Command Center.
from .modern_ui_v2116 import apply_modern_ui_v2116
apply_modern_ui_v2116(Main)


# v2.12.0 DPN AquaNode tank sensor-controller integration. Keep LAST so the
# live tank page and telemetry parser support the full sensor suite.
from .modern_ui_v2120 import apply_modern_ui_v2120
apply_modern_ui_v2120(Main)

# v2.13.0 unified supplier, purchasing, inventory and live-stock operations.
# Keep LAST so these four command-center pages are the authoritative visible UI.
from .modern_ui_v2130 import apply_modern_ui_v2130
apply_modern_ui_v2130(Main)

# v2.15.0 register customer-search, safe-drop, receipt/drawer hardware and
# customer-facing display integration. Keep LAST so register peripherals wrap
# the authoritative checkout/cash/EOD/report pages.
from .modern_ui_v2150 import apply_modern_ui_v2150
apply_modern_ui_v2150(Main)

# v2.16.0 controlled returns/exchanges/livestock guarantees and dual-safe Cash Office.
# Keep LAST so Returns and Cash Drawer use the authoritative v2.16 workflows.
from .modern_ui_v2160 import apply_modern_ui_v2160
apply_modern_ui_v2160(Main)

# v2.17 — audited customer selection + loyalty earning/redemption integrity.
from .modern_ui_v2170 import apply_modern_ui_v2170
apply_modern_ui_v2170(Main)


# v2.21.7 release identity sync — title is always sourced from VERSION/fallback.
from .versioning import window_title as _dpn_window_title
_v2214_previous_init = Main.__init__
def _v2214_init(self,*a,**kw):
    _v2214_previous_init(self,*a,**kw)
    who=str(getattr(getattr(self,"e",None),"name","") or "")
    self.setWindowTitle(_dpn_window_title(who))
Main.__init__=_v2214_init
