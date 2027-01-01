"""DPN Aqua Labs v2.2 — advanced role-aware retail operating system.

This overlay builds on v2.1 and focuses on two things:
1) a richer, safer role/permission model for a real aquarium retail operation;
2) a more discoverable UI so every employee sees the right tools without clutter.

It is intentionally additive. Existing Admin/Manager/Cashier users remain valid and
existing role-permission rows are preserved. New roles are seeded only when missing.
"""
import logging
from collections import OrderedDict
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from .db import Session, Employee, RolePermission, Audit
from .auth import set_employee_pin, validate_pin
from .modern_ui import _dialog_shell


_LOG = logging.getLogger(__name__)
V22_STYLE = r'''
/* v2.2 role-aware usability layer */
QFrame#roleHero{background:#15121F;border:1px solid #43345A;border-radius:16px}
QFrame#roleCard{background:#101117;border:1px solid #2B2E38;border-radius:12px}
QFrame#accessCard{background:#0D1512;border:1px solid #214233;border-radius:12px}
QLabel#roleName{font-size:18px;font-weight:900;color:#E9DDFF}
QLabel#micro{font-size:10px;color:#777B88;font-weight:700}
QLabel#accessGood{color:#9BE7B1;font-weight:800}
QLabel#accessDim{color:#727784;font-weight:700}
QPushButton#softPrimary{background:#1E1730;border:1px solid #513A74;color:#DCCBFF;font-weight:800}
QPushButton#softPrimary:hover{background:#2A1D42;border-color:#8B5CF6}
QComboBox#rolePicker{min-width:220px}
QListWidget#roleList{background:#0D0E13;border:1px solid #2C2F39;border-radius:11px;padding:5px}
QListWidget#roleList::item{padding:11px;border-radius:8px;margin:1px}
QListWidget#roleList::item:selected{background:#2B2040;color:#FFF}
'''

# Canonical role profiles. Legacy Admin/Manager/Cashier names are retained so upgrades
# do not mutate existing identities without an operator making that choice.
ROLE_PROFILES = OrderedDict([
    ("Admin", ("System Administrator", "Full platform, security, setup and recovery authority.")),
    ("Owner / Executive", ("Owner / Executive", "Executive visibility plus full store and aquarium authority.")),
    ("General Manager", ("General Manager", "Runs the entire location, team, sales, inventory and aquatic operations.")),
    ("Store Manager", ("Store Manager", "Front-of-house, customers, cash, staff and daily store operations.")),
    ("Operations Manager", ("Operations Manager", "Store processes, fulfillment, closeout, facilities and operational control.")),
    ("Inventory Manager", ("Inventory & Purchasing", "Catalog, stock, suppliers, purchasing, receiving and cycle counts.")),
    ("Aquatics Manager", ("Aquatics Manager", "Livestock, tank operations, alerts, maintenance and aquatic safety.")),
    ("Aquarium Technician", ("Aquarium Systems Technician", "Tank systems, devices, equipment, thresholds and maintenance.")),
    ("Sales Lead", ("Sales Lead", "Register leadership, customers, returns, orders and day-to-day sales support.")),
    ("Cashier", ("Sales Associate / Cashier", "Fast checkout, customers, basic inventory lookup and returns.")),
    ("Customer Service", ("Customer Service", "Customer profiles, loyalty, orders, service issues and returns.")),
    ("Auditor", ("Finance / Auditor", "Read-only operational oversight, reports, closeout and audit visibility.")),
    ("Manager", ("Legacy Manager", "Compatibility profile for existing v2.1 manager accounts.")),
])

PERMISSION_CATALOG = OrderedDict([
    ("Retail & Customers", [
        ("pos", "Operate POS register"), ("customers", "Customer profiles"),
        ("orders", "Special orders & deposits"), ("loyalty", "Loyalty / store credit / gift cards"),
        ("returns", "Returns & refunds"),
    ]),
    ("Inventory & Purchasing", [
        ("inventory_view", "View inventory"), ("inventory", "Adjust / edit inventory"),
        ("livestock", "Livestock records"), ("purchasing", "Purchase orders & receiving"),
        ("suppliers", "Supplier management"),
    ]),
    ("Store Operations", [
        ("cash", "Cash drawer management"), ("timeclock", "Time clock"),
        ("endofday", "End-of-day closeout"), ("reports", "Reports & analytics"),
    ]),
    ("Aquarium Operations", [
        ("tank_view", "View tanks"), ("tanks", "Tank control"), ("emergency", "Emergency center"),
        ("devices", "Device provisioning / management"), ("equipment_view", "View equipment"),
        ("equipment_control", "Control equipment"), ("thresholds", "Threshold configuration"),
        ("alerts", "Alerts"), ("automation", "Automation rules"), ("notifications", "Notifications"),
        ("maintenance", "Maintenance"), ("history", "Telemetry / system history"),
    ]),
    ("Administration & Security", [
        ("users", "Team & user management"), ("permissions", "Role / permission administration"),
        ("audit", "Audit log"), ("settings", "System setup"), ("backups", "Backups"),
        ("recovery", "Disaster recovery"),
    ]),
])
ALL_PERMISSIONS = [p for group in PERMISSION_CATALOG.values() for p,_ in group]

DEFAULTS = {
    "Admin": set(ALL_PERMISSIONS),
    "Owner / Executive": set(ALL_PERMISSIONS),
    "General Manager": set(ALL_PERMISSIONS) - {"recovery"},
    "Store Manager": {"pos","customers","orders","loyalty","returns","inventory_view","inventory","livestock","cash","timeclock","endofday","reports","tank_view","alerts","maintenance","users","audit"},
    "Operations Manager": {"pos","customers","orders","returns","inventory_view","inventory","livestock","purchasing","suppliers","cash","timeclock","endofday","reports","tank_view","tanks","emergency","equipment_view","alerts","maintenance","audit"},
    "Inventory Manager": {"pos","customers","inventory_view","inventory","livestock","purchasing","suppliers","reports","tank_view","audit"},
    "Aquatics Manager": {"customers","orders","inventory_view","livestock","reports","tank_view","tanks","emergency","devices","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","history","audit"},
    "Aquarium Technician": {"inventory_view","livestock","tank_view","tanks","emergency","devices","equipment_view","equipment_control","thresholds","alerts","automation","maintenance","history"},
    "Sales Lead": {"pos","customers","orders","loyalty","returns","inventory_view","livestock","cash","timeclock","reports","tank_view","alerts"},
    "Cashier": {"pos","customers","orders","loyalty","returns","inventory_view","livestock","cash","timeclock","tank_view"},
    "Customer Service": {"customers","orders","loyalty","returns","inventory_view","livestock","reports","tank_view"},
    "Auditor": {"inventory_view","reports","tank_view","history","endofday","audit"},
    "Manager": {"pos","customers","orders","loyalty","returns","inventory_view","inventory","livestock","purchasing","suppliers","cash","timeclock","endofday","reports","tank_view","tanks","emergency","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","history","audit"},
}

PAGE_PERMISSION = {
    "Dashboard": None, "POS":"pos", "Customers":"customers", "Orders":"orders", "Loyalty":"loyalty",
    "Inventory":"inventory_view", "Livestock":"livestock", "Purchasing":"purchasing", "Suppliers":"suppliers",
    "Cash Drawer":"cash", "Returns":"returns", "Time Clock":"timeclock", "End of Day":"endofday", "Reports":"reports",
    "Tanks":"tank_view", "Tank Control":"tanks", "Emergency Center":"emergency", "Devices":"devices",
    "Device Provisioning":"devices", "Equipment":"equipment_view", "Thresholds":"thresholds", "Alerts":"alerts",
    "Automation":"automation", "Notifications":"notifications", "Maintenance":"maintenance", "History":"history",
    "Employees":"users", "Permissions":"permissions", "Audit Log":"audit", "System Setup":"settings",
    "Backups":"backups", "Recovery":"recovery",
}

ROLE_SCOPE = {k:v[1] for k,v in ROLE_PROFILES.items()}


def seed_roles():
    """Add missing role/permission rows without overwriting existing custom choices."""
    with Session() as s:
        for role in ROLE_PROFILES:
            existing = {r.permission for r in s.query(RolePermission).filter_by(role=role).all()}
            for perm in ALL_PERMISSIONS:
                if perm not in existing:
                    s.add(RolePermission(role=role, permission=perm, enabled=perm in DEFAULTS.get(role,set())))
        s.commit()


def effective_permissions(role):
    seed_roles()
    with Session() as s:
        rows = s.query(RolePermission).filter_by(role=role).all()
    if rows:
        return {r.permission for r in rows if r.enabled}
    return set(DEFAULTS.get(role,set()))


def can_access(self, page):
    perm = PAGE_PERMISSION.get(page)
    if perm is None: return True
    try: return perm in effective_permissions(self.e.role)
    except Exception: return perm in DEFAULTS.get(self.e.role,set())


def _mkbtn(text, slot=None, kind="secondary"):
    b=QPushButton(text); b.setObjectName(kind)
    if slot: b.clicked.connect(slot)
    return b


def build_v22(self):
    seed_roles()
    self._v22_old_build()
    # Enforce role-aware navigation after v2.1 builds its complete workspace.
    for key,b in getattr(self,"nav_buttons",{}).items():
        ok=can_access(self,key); b.setEnabled(ok); b.setVisible(ok)
    # Add role badge into the existing top bar without changing proven page construction.
    try:
        self.v21_crumb.setText("DPN Aqua Labs  /  Overview")
        self.setWindowTitle(f"DPN Aqua Labs POS — {self.e.name} — {ROLE_PROFILES.get(self.e.role,(self.e.role,''))[0]}")
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def go_v22(self,n):
    if not can_access(self,n):
        QMessageBox.warning(self,"Access Restricted",f"Your role ({self.e.role}) does not have access to {n}.")
        return
    self._v22_old_go(n)


def employee_dialog(self, employee=None):
    d,v,form=_dialog_shell(self,"Edit Team Member" if employee else "Create Team Member",620)
    intro=QLabel("Assign the employee a role that matches the work they perform. Access can be fine-tuned in Role & Permissions."); intro.setObjectName("subtitle"); intro.setWordWrap(True); form.addRow(intro)
    form.setHorizontalSpacing(16); form.setVerticalSpacing(10)
    username=QLineEdit(employee.username if employee else ""); name=QLineEdit(employee.name if employee else "")
    pin=QLineEdit(); pin.setEchoMode(QLineEdit.Password); pin.setPlaceholderText("Leave blank to keep current PIN" if employee else "4–20 digit employee PIN")
    role=QComboBox(); role.setObjectName("rolePicker"); role.addItems(list(ROLE_PROFILES.keys())); role.setCurrentText(employee.role if employee and employee.role in ROLE_PROFILES else "Cashier")
    role_help=QLabel(); role_help.setObjectName("subtitle"); role_help.setWordWrap(True)
    def update_help(r): role_help.setText(ROLE_PROFILES.get(r,(r,"Custom role"))[1])
    role.currentTextChanged.connect(update_help); update_help(role.currentText())
    active=QCheckBox("Account is active"); active.setChecked(employee.active if employee else True)
    form.addRow("Username",username); form.addRow("Display name",name); form.addRow("PIN",pin); form.addRow("Role",role); form.addRow("",role_help); form.addRow("",active)
    buttons=QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Save); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); v.addWidget(buttons)
    return d,username,name,pin,role,active


def add_employee_v22(self):
    d,u,n,pin,role,active=employee_dialog(self)
    if d.exec()!=QDialog.Accepted:return
    if not u.text().strip() or not n.text().strip() or not pin.text().strip():
        QMessageBox.warning(self,"Team Management","Username, display name and PIN are required."); return
    if not validate_pin(pin.text().strip()):
        QMessageBox.warning(self,"Team Management","PIN must contain 4 to 20 digits.");return
    try:
        with Session() as s:
            emp=Employee(username=u.text().strip(),name=n.text().strip(),pin="",role=role.currentText(),active=active.isChecked());set_employee_pin(emp,pin.text().strip());s.add(emp)
            s.add(Audit(employee_id=self.e.id,action="USER_CREATE",details=f"Created {u.text().strip()} as {role.currentText()}")); s.commit()
        self.refresh()
    except Exception as ex: QMessageBox.critical(self,"Team Management",f"Could not create employee.\n\n{ex}")


def edit_employee_v22(self):
    r=self.et.currentRow() if hasattr(self,"et") else -1
    if r<0: QMessageBox.information(self,"Team Management","Select a team member first."); return
    eid=int(self.et.item(r,0).text())
    with Session() as s: e=s.get(Employee,eid)
    if not e:return
    d,u,n,pin,role,active=employee_dialog(self,e)
    if d.exec()!=QDialog.Accepted:return
    try:
        with Session() as s:
            x=s.get(Employee,eid); x.username=u.text().strip(); x.name=n.text().strip(); x.role=role.currentText(); x.active=active.isChecked()
            if pin.text().strip():
                if not validate_pin(pin.text().strip()):raise ValueError("PIN must contain 4 to 20 digits.")
                set_employee_pin(x,pin.text().strip())
            s.add(Audit(employee_id=self.e.id,action="USER_EDIT",details=f"Updated user #{eid}; role={x.role}; active={x.active}")); s.commit()
        self.refresh()
    except Exception as ex: QMessageBox.critical(self,"Team Management",str(ex))


def employees_page_v22(self):
    w,l=self.page_shell("Team & Access Center","Create employee identities, assign job-based roles and understand exactly what each person can access",[("＋ New Team Member",self.add_employee,"primary")])
    # Role-aware hero
    hero=QFrame(); hero.setObjectName("roleHero"); hv=QHBoxLayout(hero); hv.setContentsMargins(17,14,17,14)
    copy=QVBoxLayout(); ey=QLabel("ROLE-BASED ACCESS CONTROL"); ey.setObjectName("eyebrow"); copy.addWidget(ey); t=QLabel("Give each employee the tools they need — and nothing they don't."); t.setObjectName("section"); copy.addWidget(t); s=QLabel("Choose a job role here, then use Role & Permissions to fine-tune access by responsibility."); s.setObjectName("subtitle"); s.setWordWrap(True); copy.addWidget(s); hv.addLayout(copy,1); hv.addWidget(_mkbtn("Role & Permissions",lambda:self.go("Permissions"),"softPrimary")); l.addWidget(hero)
    cards=QHBoxLayout(); a,self.emp_active=self.stat_card("Active Users","0","Can sign in",True); cards.addWidget(a); b,self.emp_admin=self.stat_card("Administrators","0","System-level users"); cards.addWidget(b); c,self.emp_disabled=self.stat_card("Disabled","0","Sign-in blocked"); cards.addWidget(c); d,self.v21_clocked=self.stat_card("Clocked In","0","Active shifts"); cards.addWidget(d); l.addLayout(cards)
    bar=QFrame(); bar.setObjectName("command"); bh=QHBoxLayout(bar); bh.setContentsMargins(12,9,12,9)
    self.employee_search=QLineEdit(); self.employee_search.setPlaceholderText("Search name, username or role…"); self.employee_search.setClearButtonEnabled(True); self.employee_search.textChanged.connect(self.refresh); bh.addWidget(self.employee_search,1)
    self.v21_role_filter=QComboBox(); self.v21_role_filter.addItem("All Roles"); self.v21_role_filter.addItems(list(ROLE_PROFILES.keys())); self.v21_role_filter.currentTextChanged.connect(self.refresh); bh.addWidget(self.v21_role_filter)
    bh.addWidget(_mkbtn("Edit",self.edit_employee)); bh.addWidget(_mkbtn("Reset PIN",self.reset_employee_pin)); bh.addWidget(_mkbtn("Enable / Disable",self.toggle_employee)); l.addWidget(bar)
    f,v=self.panel("Employee Directory","Double-click a person to edit their account. Access scope is derived from the assigned role.")
    self.et=self.modern_table(["ID","Username","Employee","Role","Status","Access Scope"]); self.et.doubleClicked.connect(self.edit_employee); v.addWidget(self.et); l.addWidget(f,1)
    return w


def permissions_page_v22(self):
    seed_roles()
    w,l=self.page_shell("Role & Permission Studio","Design job-based access profiles with clear permission groups and an immediate access preview")
    split=QSplitter(Qt.Horizontal); split.setChildrenCollapsible(False)
    # Left role catalog
    left,lv=self.panel("Store Roles","Select a role to review or customize.")
    self.v22_role_list=QListWidget(); self.v22_role_list.setObjectName("roleList")
    for role,(label,desc) in ROLE_PROFILES.items():
        it=QListWidgetItem(f"{label}\n{desc}"); it.setData(Qt.UserRole,role); self.v22_role_list.addItem(it)
    lv.addWidget(self.v22_role_list,1); split.addWidget(left)
    # Right permission studio
    right,rv=self.panel("Permission Profile","Permissions are grouped by the work employees perform. Changes apply to every user assigned to this role.")
    head=QFrame(); head.setObjectName("roleHero"); hh=QHBoxLayout(head); hh.setContentsMargins(14,11,14,11); txt=QVBoxLayout(); self.v22_role_title=QLabel("Role"); self.v22_role_title.setObjectName("roleName"); txt.addWidget(self.v22_role_title); self.v22_role_desc=QLabel(""); self.v22_role_desc.setObjectName("subtitle"); self.v22_role_desc.setWordWrap(True); txt.addWidget(self.v22_role_desc); hh.addLayout(txt,1); self.v22_perm_count=QLabel("0 / 0 enabled"); self.v22_perm_count.setObjectName("statusPill"); hh.addWidget(self.v22_perm_count); rv.addWidget(head)
    tools=QHBoxLayout(); self.v22_perm_search=QLineEdit(); self.v22_perm_search.setPlaceholderText("Filter permissions…"); tools.addWidget(self.v22_perm_search,1); tools.addWidget(_mkbtn("Use Recommended",self.v22_apply_recommended,"secondary")); tools.addWidget(_mkbtn("Select All",lambda:self.v22_set_all(True))); tools.addWidget(_mkbtn("Clear",lambda:self.v22_set_all(False),"danger")); rv.addLayout(tools)
    self.perm_table=self.modern_table(["Category","Permission","Access"]); self.perm_table.setColumnWidth(0,180); rv.addWidget(self.perm_table,1)
    bottom=QHBoxLayout(); self.v22_access_preview=QLabel("Access preview: —"); self.v22_access_preview.setObjectName("subtitle"); self.v22_access_preview.setWordWrap(True); bottom.addWidget(self.v22_access_preview,1); bottom.addWidget(_mkbtn("Save Role Permissions",self.save_permission_matrix,"primary")); rv.addLayout(bottom)
    split.addWidget(right); split.setSizes([360,980]); l.addWidget(split,1)
    self.v22_role_list.currentItemChanged.connect(lambda *_:self.load_permission_matrix()); self.v22_perm_search.textChanged.connect(lambda *_:self.v22_filter_permissions()); self.v22_role_list.setCurrentRow(0); self.load_permission_matrix(); return w


def selected_role(self):
    if hasattr(self,"v22_role_list") and self.v22_role_list.currentItem(): return self.v22_role_list.currentItem().data(Qt.UserRole)
    if hasattr(self,"perm_role"): return self.perm_role.currentText()
    return "Admin"


def load_permission_matrix_v22(self):
    if not hasattr(self,"perm_table"):return
    role=selected_role(self); seed_roles()
    with Session() as s: enabled={x.permission:x.enabled for x in s.query(RolePermission).filter_by(role=role).all()}
    rows=[]
    for category,perms in PERMISSION_CATALOG.items():
        for perm,label in perms: rows.append((category,perm,label))
    self.perm_table.setRowCount(len(rows))
    for r,(cat,perm,label) in enumerate(rows):
        a=QTableWidgetItem(cat); a.setData(Qt.UserRole,perm); self.perm_table.setItem(r,0,a); self.perm_table.setItem(r,1,QTableWidgetItem(label))
        chk=QCheckBox(); chk.setChecked(bool(enabled.get(perm,perm in DEFAULTS.get(role,set())))); chk.stateChanged.connect(self.v22_update_preview); cell=QWidget(); ll=QHBoxLayout(cell); ll.setContentsMargins(8,0,0,0); ll.addWidget(chk); ll.addStretch(); self.perm_table.setCellWidget(r,2,cell)
    if hasattr(self,"v22_role_title"):
        label,desc=ROLE_PROFILES.get(role,(role,"Custom access role")); self.v22_role_title.setText(label); self.v22_role_desc.setText(desc)
    self.v22_filter_permissions(); self.v22_update_preview()


def save_permission_matrix_v22(self):
    role=selected_role(self)
    with Session() as s:
        for r in range(self.perm_table.rowCount()):
            it=self.perm_table.item(r,0); perm=it.data(Qt.UserRole) if it else None
            if not perm: continue
            w=self.perm_table.cellWidget(r,2); chk=w.findChild(QCheckBox) if w else None
            x=s.query(RolePermission).filter_by(role=role,permission=perm).first()
            if not x: x=RolePermission(role=role,permission=perm); s.add(x)
            x.enabled=bool(chk and chk.isChecked())
        s.add(Audit(employee_id=self.e.id,action="PERMISSIONS_UPDATE",details=f"Updated role profile: {role}")); s.commit()
    QMessageBox.information(self,"Role & Permissions",f"Permissions saved for {ROLE_PROFILES.get(role,(role,''))[0]}.")
    # Immediately re-apply access to current shell if editing own role.
    for key,b in getattr(self,"nav_buttons",{}).items():
        ok=can_access(self,key); b.setEnabled(ok); b.setVisible(ok)


def v22_set_all(self,state):
    for r in range(self.perm_table.rowCount()):
        w=self.perm_table.cellWidget(r,2); chk=w.findChild(QCheckBox) if w else None
        if chk and not self.perm_table.isRowHidden(r): chk.setChecked(state)
    self.v22_update_preview()


def v22_apply_recommended(self):
    role=selected_role(self); recommended=DEFAULTS.get(role,set())
    for r in range(self.perm_table.rowCount()):
        it=self.perm_table.item(r,0); perm=it.data(Qt.UserRole) if it else None; w=self.perm_table.cellWidget(r,2); chk=w.findChild(QCheckBox) if w else None
        if chk: chk.setChecked(perm in recommended)
    self.v22_update_preview()


def v22_filter_permissions(self):
    q=self.v22_perm_search.text().strip().lower() if hasattr(self,"v22_perm_search") else ""
    for r in range(self.perm_table.rowCount()):
        text=" ".join((self.perm_table.item(r,c).text() if self.perm_table.item(r,c) else "") for c in (0,1)).lower(); self.perm_table.setRowHidden(r,bool(q and q not in text))


def v22_update_preview(self,*_):
    if not hasattr(self,"perm_table"): return
    enabled=[]
    for r in range(self.perm_table.rowCount()):
        it=self.perm_table.item(r,0); perm=it.data(Qt.UserRole) if it else None; w=self.perm_table.cellWidget(r,2); chk=w.findChild(QCheckBox) if w else None
        if perm and chk and chk.isChecked(): enabled.append(perm)
    if hasattr(self,"v22_perm_count"): self.v22_perm_count.setText(f"{len(enabled)} / {len(ALL_PERMISSIONS)} enabled")
    pages=[]
    for page,perm in PAGE_PERMISSION.items():
        if page=="Dashboard" or (perm and perm in enabled): pages.append("Overview" if page=="Dashboard" else page)
    if hasattr(self,"v22_access_preview"):
        shown=", ".join(pages[:10]); more=max(0,len(pages)-10); self.v22_access_preview.setText("Access preview: "+shown+(f"  +{more} more" if more else ""))


def page_v22(self,n):
    if n=="Employees": return employees_page_v22(self)
    if n=="Permissions": return permissions_page_v22(self)
    return self._v22_old_page(n)


def refresh_v22(self,*args,**kwargs):
    self._v22_old_refresh(*args,**kwargs)
    try:
        if hasattr(self,"et"):
            with Session() as s: rows=s.query(Employee).order_by(Employee.name).all()
            q=self.employee_search.text().strip().lower() if hasattr(self,"employee_search") else ""; rf=self.v21_role_filter.currentText() if hasattr(self,"v21_role_filter") else "All Roles"
            rows=[x for x in rows if (not q or q in f"{x.username} {x.name} {x.role}".lower()) and (rf=="All Roles" or x.role==rf)]
            self.et.setRowCount(len(rows))
            for r,x in enumerate(rows):
                label=ROLE_PROFILES.get(x.role,(x.role,""))[0]; scope=ROLE_SCOPE.get(x.role,"Custom access profile")
                vals=[x.id,x.username,x.name,label,"ACTIVE" if x.active else "DISABLED",scope]
                for c,val in enumerate(vals): self.et.setItem(r,c,QTableWidgetItem(str(val)))
            if hasattr(self,"emp_active"): self.emp_active.setText(str(sum(x.active for x in rows)))
            if hasattr(self,"emp_admin"): self.emp_admin.setText(str(sum(x.role in {"Admin","Owner / Executive"} and x.active for x in rows)))
            if hasattr(self,"emp_disabled"): self.emp_disabled.setText(str(sum(not x.active for x in rows)))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def dashboard_v22(self):
    # Start from the proven v2.1 command center and add role-aware guidance at the top.
    w=self._v22_old_dashboard()
    try:
        l=w.layout(); card=QFrame(); card.setObjectName("roleHero"); h=QHBoxLayout(card); h.setContentsMargins(16,11,16,11)
        role_label,desc=ROLE_PROFILES.get(self.e.role,(self.e.role,"Custom role")); left=QVBoxLayout(); ey=QLabel("MY WORKSPACE"); ey.setObjectName("eyebrow"); left.addWidget(ey); title=QLabel(f"{role_label}  •  {self.e.name}"); title.setObjectName("section"); left.addWidget(title); sub=QLabel(desc); sub.setObjectName("subtitle"); sub.setWordWrap(True); left.addWidget(sub); h.addLayout(left,1)
        perms=effective_permissions(self.e.role); badge=QLabel(f"{len(perms)} permissions active"); badge.setObjectName("goodBadge"); h.addWidget(badge)
        l.insertWidget(0,card)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return w


def apply_modern_ui_v22(Main):
    mod=__import__(Main.__module__,fromlist=["*"])
    if V22_STYLE not in mod.STYLE: mod.STYLE += V22_STYLE
    seed_roles()
    Main._v22_old_build=Main.build; Main._v22_old_go=Main.go; Main._v22_old_page=Main.page; Main._v22_old_refresh=Main.refresh; Main._v22_old_dashboard=Main.dashboard
    Main.build=build_v22; Main.go=go_v22; Main.page=page_v22; Main.refresh=refresh_v22; Main.dashboard=dashboard_v22
    Main.add_employee=add_employee_v22; Main.edit_employee=edit_employee_v22
    Main.load_permission_matrix=load_permission_matrix_v22; Main.save_permission_matrix=save_permission_matrix_v22
    Main.v22_set_all=v22_set_all; Main.v22_apply_recommended=v22_apply_recommended; Main.v22_filter_permissions=v22_filter_permissions; Main.v22_update_preview=v22_update_preview
