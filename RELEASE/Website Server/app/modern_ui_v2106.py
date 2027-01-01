"""v2.10.6 reliable terminal lock with Sales Lead+ override.

This overlay replaces the v2.10.5 full-screen lock with a compact, application-modal
PIN prompt and force-rewires every Lock Terminal control after all older UI overlays
have initialized.
"""
from __future__ import annotations
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (

    QDialog, QFrame, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)
from sqlalchemy import func

from .db import Audit, Employee, Session
from .auth import verify_employee_pin, employee_uses_legacy_pin, set_employee_pin
from .ui_safety import fit_dialog_to_screen, make_scroll_area

_LOG = logging.getLogger(__name__)

_MANAGER_OVERRIDE_ROLES = {
    "Sales Lead",
    "Inventory Manager",
    "Aquatics Manager",
    "Operations Manager",
    "Store Manager",
    "General Manager",
    "Owner / Executive",
    "Manager",
    "Admin",
}


def _audit(employee_id, action, details):
    try:
        with Session() as s:
            s.add(Audit(employee_id=employee_id, action=action, details=details))
            s.commit()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


class TerminalPinLockDialog(QDialog):
    """Small, non-bypassable application-modal terminal lock prompt."""

    def __init__(self, employee, parent=None):
        super().__init__(parent)
        self.employee_id = int(employee.id)
        self.employee_name = str(employee.name or employee.username or "Employee")
        self.employee_username = str(employee.username or "")
        self._unlocked = False
        self._override_visible = False

        self.setWindowTitle("DPN Aqua Labs — Terminal Locked")
        self.setWindowModality(Qt.ApplicationModal)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        fit_dialog_to_screen(self,parent,540,620,minimum_width=320,minimum_height=360)
        self.setStyleSheet("""
            QDialog{background:#08080D;color:#F5F3FF;font-family:'Segoe UI';}
            QFrame#lockCard{background:#111118;border:1px solid #5B21B6;border-radius:18px;}
            QLabel#lockTitle{font-size:27px;font-weight:900;color:#C4B5FD;}
            QLabel#lockUser{font-size:18px;font-weight:800;color:#FFFFFF;}
            QLabel#lockSub{font-size:12px;color:#A1A1AA;}
            QLineEdit{background:#0B0B10;color:#FFFFFF;border:1px solid #4C1D95;
                      border-radius:9px;padding:11px;font-size:16px;min-height:24px;}
            QLineEdit:focus{border:1px solid #A78BFA;}
            QPushButton{background:#8B5CF6;color:#FFFFFF;border:0;border-radius:9px;
                        padding:11px 18px;font-weight:900;font-size:13px;}
            QPushButton:hover{background:#7C3AED;}
            QPushButton#secondary{background:#17171F;border:1px solid #3F3F4B;}
            QPushButton#secondary:hover{border-color:#8B5CF6;background:#211A34;}
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18,18,18,18)
        card = QFrame(self); card.setObjectName("lockCard")
        lay = QVBoxLayout(card); lay.setContentsMargins(32,28,32,28); lay.setSpacing(12)

        icon = QLabel("🔒"); icon.setAlignment(Qt.AlignCenter); icon.setStyleSheet("font-size:42px")
        title = QLabel("TERMINAL LOCKED"); title.setObjectName("lockTitle"); title.setAlignment(Qt.AlignCenter)
        user = QLabel(self.employee_name); user.setObjectName("lockUser"); user.setAlignment(Qt.AlignCenter)
        sub = QLabel("This employee session is still signed in. Enter the employee PIN to continue.")
        sub.setObjectName("lockSub"); sub.setWordWrap(True); sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(icon); lay.addWidget(title); lay.addWidget(user); lay.addWidget(sub)

        self.pin = QLineEdit(); self.pin.setPlaceholderText("Employee PIN")
        self.pin.setEchoMode(QLineEdit.Password); self.pin.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.pin)
        self.message = QLabel(""); self.message.setAlignment(Qt.AlignCenter)
        self.message.setWordWrap(True); self.message.setStyleSheet("color:#FCA5A5;font-weight:800")
        lay.addWidget(self.message)
        unlock = QPushButton("UNLOCK TERMINAL")
        unlock.clicked.connect(lambda: TerminalPinLockDialog.unlock_current_employee(self))
        self.pin.returnPressed.connect(lambda: TerminalPinLockDialog.unlock_current_employee(self))
        lay.addWidget(unlock)

        mgr = QPushButton("MANAGER OVERRIDE — SALES LEAD OR ABOVE")
        mgr.setObjectName("secondary"); mgr.clicked.connect(lambda: TerminalPinLockDialog.toggle_manager_override(self))
        lay.addWidget(mgr)

        self.override_box = QWidget(self)
        ov = QVBoxLayout(self.override_box); ov.setContentsMargins(0,4,0,0); ov.setSpacing(8)
        label = QLabel("Manager override requires the manager's own username and PIN.")
        label.setObjectName("lockSub"); label.setWordWrap(True); ov.addWidget(label)
        self.manager_username = QLineEdit(); self.manager_username.setPlaceholderText("Manager username")
        self.manager_pin = QLineEdit(); self.manager_pin.setPlaceholderText("Manager PIN")
        self.manager_pin.setEchoMode(QLineEdit.Password)
        ov.addWidget(self.manager_username); ov.addWidget(self.manager_pin)
        override = QPushButton("OVERRIDE & UNLOCK")
        override.clicked.connect(lambda: TerminalPinLockDialog.manager_override(self))
        self.manager_pin.returnPressed.connect(lambda: TerminalPinLockDialog.manager_override(self))
        ov.addWidget(override)
        self.override_box.setVisible(False)
        lay.addWidget(self.override_box)

        foot = QLabel("Locking does not sign out, close the POS, or stop Store Hub heartbeats.")
        foot.setObjectName("lockSub"); foot.setWordWrap(True); foot.setAlignment(Qt.AlignCenter); lay.addWidget(foot)
        outer.addWidget(make_scroll_area(card),1)
        QTimer.singleShot(100, self._focus_pin)

    def _focus_pin(self):
        try:
            self.raise_(); self.activateWindow(); self.pin.setFocus()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

    def _finish_unlock(self):
        self._unlocked = True
        super().accept()

    def unlock_current_employee(self):
        pin = self.pin.text().strip()
        if not pin:
            self.message.setText("Enter your employee PIN.")
            self.pin.setFocus(); return
        try:
            with Session() as s:
                emp=s.query(Employee).filter_by(id=self.employee_id,active=True).first()
                valid=bool(emp and verify_employee_pin(emp,pin))
                if valid and employee_uses_legacy_pin(emp):set_employee_pin(emp,pin);s.info["skip_revision"]=True;s.commit()
            if valid:
                _audit(self.employee_id, "TERMINAL_UNLOCK", f"Terminal unlocked by {self.employee_name} ({self.employee_username}).")
                self._finish_unlock(); return
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        self.pin.clear(); self.message.setText("Incorrect employee PIN. Terminal remains locked."); self.pin.setFocus()

    def toggle_manager_override(self):
        self._override_visible = not self._override_visible
        self.override_box.setVisible(self._override_visible)
        self.adjustSize()
        if self._override_visible:
            QTimer.singleShot(50, self.manager_username.setFocus)

    def manager_override(self):
        username = self.manager_username.text().strip()
        pin = self.manager_pin.text().strip()
        if not username or not pin:
            self.message.setText("Manager override requires a username and PIN.")
            return
        try:
            with Session() as s:
                manager=(s.query(Employee).filter(func.lower(Employee.username)==username.lower(),Employee.active==True).first())
                if manager and verify_employee_pin(manager,pin) and str(manager.role or "") in _MANAGER_OVERRIDE_ROLES:
                    if employee_uses_legacy_pin(manager):set_employee_pin(manager,pin);s.info["skip_revision"]=True;s.commit()
                    manager_id = int(manager.id); manager_name = str(manager.name or manager.username); manager_role = str(manager.role)
                else:
                    manager_id = None
            if manager_id is not None:
                _audit(manager_id, "TERMINAL_LOCK_OVERRIDE", f"{manager_name} ({manager_role}) overrode terminal lock for {self.employee_name} ({self.employee_username}).")
                self._finish_unlock(); return
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        self.manager_pin.clear()
        self.message.setText("Override denied. Use an active Sales Lead-or-higher account and the correct PIN.")
        self.manager_pin.setFocus()

    def reject(self):
        if self._unlocked:
            super().reject()

    def closeEvent(self, event):
        if self._unlocked:
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        # Do not allow Escape to dismiss the workstation lock.
        if event.key() == Qt.Key_Escape and not self._unlocked:
            event.ignore(); return
        super().keyPressEvent(event)


def lock_terminal_v2106(self):
    if getattr(self, "_terminal_lock_active", False):
        try:
            dlg = getattr(self, "_terminal_lock_dialog", None)
            if dlg:
                dlg.raise_(); dlg.activateWindow()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        return
    employee = getattr(self, "e", None)
    if employee is None:
        return
    self._terminal_lock_active = True
    _audit(getattr(employee, "id", None), "TERMINAL_LOCK", f"Terminal locked by {getattr(employee, 'name', '')} ({getattr(employee, 'username', '')}).")
    try:
        from .presence import set_presence_locked
        set_presence_locked(True, str(getattr(employee, "name", "") or getattr(employee, "username", "")))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    try:
        dlg = TerminalPinLockDialog(employee, self)
        self._terminal_lock_dialog = dlg
        # ApplicationModal + exec() blocks all POS interaction but leaves the
        # application event loop, heartbeat service, and Hub connection alive.
        dlg.exec()
    finally:
        self._terminal_lock_dialog = None
        self._terminal_lock_active = False
        try:
            from .presence import set_presence_locked
            set_presence_locked(False)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        try:
            self.show(); self.raise_(); self.activateWindow()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def _rewire_lock_controls(self):
    """Force every visible lock button/shortcut onto the v2.10.6 implementation."""
    for btn in self.findChildren(QPushButton):
        try:
            if "LOCK TERMINAL" not in (btn.text() or "").upper():
                continue
            try: btn.clicked.disconnect()
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            btn.clicked.connect(self.lock_terminal)
            btn.setEnabled(True); btn.setVisible(True)
            btn.setToolTip("Lock this terminal • employee PIN or Sales Lead+ manager override • Ctrl+L")
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    # Replace the old shortcut as well.
    try:
        old = getattr(self, "_v2105_lock_shortcut", None)
        if old:
            old.setEnabled(False)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
    shortcut.activated.connect(self.lock_terminal)
    self._v2106_lock_shortcut = shortcut


def apply_modern_ui_v2106(Main):
    Main.lock_terminal = lock_terminal_v2106
    old_init = Main.__init__
    def init(self, *a, **kw):
        old_init(self, *a, **kw)
        # Run after the complete window is built so no older overlay can retain
        # a stale lock callback.
        QTimer.singleShot(0, lambda: _rewire_lock_controls(self))
    Main.__init__ = init
