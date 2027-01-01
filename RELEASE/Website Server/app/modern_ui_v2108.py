"""DPN Aqua Labs v2.11.6 — Advanced Terminal Administration.

Adds an authoritative live Store Hub terminal console, encrypted remote terminal
commands, lock-state presence, version/latency diagnostics and a global command
dispatcher that continues working across sign-in/sign-out transitions.
"""
from __future__ import annotations
import logging

import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QProcess
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (

    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QTextEdit,
    QTableWidgetItem, QVBoxLayout, QInputDialog, QSpinBox,
)
from sqlalchemy import func

from .config import load as load_config, save as save_config
from .db import Audit, DATABASE_MODE, Employee, Session, StoreNode
from .auth import verify_employee_pin, employee_uses_legacy_pin, set_employee_pin
from .ui_safety import fit_dialog_to_screen, make_scroll_area

_LOG = logging.getLogger(__name__)
from .presence import (
    ack_presence_command, cached_terminal_presence, cache_terminal_presence,
    force_presence_now, is_presence_disabled, pop_presence_commands,
    set_presence_disabled, set_presence_user, wake_terminal_presence,
)
from .secrets import load_database_secret


MANAGEMENT_ROLES = {
    "Sales Lead", "Inventory Manager", "Aquatics Manager", "Operations Manager",
    "Store Manager", "General Manager", "Owner", "Owner / Executive", "Manager", "Admin",
    "Administrator",
}
TERMINAL_TYPES = ["Register", "Store Hub", "Manager Station", "Inventory Station", "Stockroom", "Aquatics Station", "Aquatics Desk", "Office Workstation", "Office/Admin", "Receiving", "Service Desk"]
REMOTE_ACTIONS = {"LOCK_TERMINAL", "FORCE_SIGN_OUT", "RESTART_APP", "DISABLE_TERMINAL", "ENABLE_TERMINAL", "SET_IDENTITY"}


def _version() -> str:
    try:
        from .presence import runtime_app_version
        return runtime_app_version()
    except Exception:
        return "2.21.7"


def _audit(employee_id, action, details):
    try:
        with Session() as s:
            s.add(Audit(employee_id=employee_id, action=action, details=str(details)))
            s.commit()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def _has_management_access(self) -> bool:
    return str(getattr(getattr(self, "e", None), "role", "")) in MANAGEMENT_ROLES


def _hub_access():
    cfg = load_config(); net = cfg.get("network", {})
    mode = str(net.get("mode") or "")
    sec = load_database_secret()
    key = str(sec.get("password") or net.get("hub_key") or net.get("password") or "")
    host = "127.0.0.1" if mode == "embedded_hub" else str(net.get("host") or "127.0.0.1")
    port = int(net.get("port") or 47822)
    return cfg, net, mode, host, port, key




def _current_terminal_node_id() -> str:
    try:
        cfg=load_config(); net=cfg.get("network", {})
        return str(net.get("node_id") or "").strip()
    except Exception:
        return ""


def _is_current_workstation(t: dict | None) -> bool:
    if not t:
        return False
    nid=str(t.get("node_id") or "").strip()
    current=_current_terminal_node_id()
    return bool(nid and current and nid == current)


def _terminal_is_stale(t: dict | None, seconds: float = 30.0) -> bool:
    if not t:
        return True
    if not bool(t.get("online")):
        return True
    try:
        age=t.get("age")
        if age is None:
            return False
        return float(age) > float(seconds)
    except Exception:
        return False

def _fmt_relative(age: float) -> str:
    age = max(0, int(age))
    if age < 5: return "NOW"
    if age < 60: return f"{age}s ago"
    if age < 3600: return f"{age//60}m ago"
    return f"{age//3600}h {(age%3600)//60}m ago"


def _fmt_epoch(epoch) -> str:
    try:
        epoch = float(epoch or 0)
        if epoch <= 0: return "—"
        return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "—"


def _latency_label(value) -> tuple[str, str]:
    try:
        ms = float(value)
    except Exception:
        return "—", "UNKNOWN"
    if ms < 20: quality = "EXCELLENT"
    elif ms < 75: quality = "GOOD"
    elif ms < 150: quality = "FAIR"
    else: quality = "SLOW"
    return f"{ms:.0f} ms", quality


def _presence_snapshot(include_retired: bool = False):
    """Read authoritative Hub presence, with StoreNode as a history fallback."""
    cfg, net, mode, host, port, key = _hub_access()
    now = time.time(); rows = {}; hub_error = ""
    if mode in {"embedded_hub", "embedded_client"} and key:
        try:
            from .remote_sqlite import get_terminal_presence
            result = get_terminal_presence(host, port, key, timeout=2, include_retired=include_retired)
            now = float(result.get("server_time") or now)
            live_rows = list(result.get("terminals") or [])
            for item in live_rows:
                nid = str(item.get("node_id") or "").strip()
                if nid:
                    rows[nid] = dict(item)
            if live_rows:
                cache_terminal_presence(live_rows)
        except Exception as ex:
            hub_error = str(ex)
    elif mode in {"embedded_hub", "embedded_client"}:
        hub_error = "Store Hub pairing key is unavailable"

    # Local crash-safe cache is the first degraded fallback. It preserves the
    # last known terminal registry across process restarts and makes every stale
    # row visibly OFFLINE rather than collapsing the table to blank.
    try:
        for item in cached_terminal_presence():
            nid = str(item.get("node_id") or "").strip()
            if nid and nid not in rows:
                rows[nid] = dict(item)
    except Exception as exc:
        _LOG.debug("Presence cache read failed", exc_info=exc)

    # Fallback/history lets every client still display known terminals if the live
    # registry was restarted or temporarily unavailable.
    try:
        with Session() as s:
            db_rows = s.query(StoreNode).order_by(StoreNode.last_seen.desc()).all()
        db_now = datetime.utcnow()
        for node in db_rows:
            nid = str(node.node_id or node.id)
            item = rows.setdefault(nid, {})
            item.setdefault("node_id", nid)
            item.setdefault("node_name", node.node_name or "POS Terminal")
            item.setdefault("node_role", node.node_role or "Register")
            item.setdefault("computer_name", node.computer_name or "")
            item.setdefault("ip_address", node.ip_address or "")
            item.setdefault("location", node.location or "")
            item.setdefault("department", getattr(node, "department", "") or "")
            item.setdefault("asset_tag", getattr(node, "asset_tag", "") or "")
            item.setdefault("station", getattr(node, "station", "") or "")
            item.setdefault("assigned_to", getattr(node, "assigned_to", "") or "")
            item.setdefault("notes", node.notes or "")
            item.setdefault("app_version", node.app_version or "")
            item.setdefault("last_user", node.last_user or "")
            item.setdefault("state", node.state or "SIGNED OUT")
            item.setdefault("locked", bool(node.locked))
            item.setdefault("locked_by", node.locked_by or "")
            item.setdefault("locked_since_epoch", float(node.locked_since_epoch or 0))
            item.setdefault("signed_in_since_epoch", float(node.signed_in_since_epoch or 0))
            item.setdefault("disabled", bool(node.disabled))
            item.setdefault("latency_ms", node.latency_ms)
            item.setdefault("sort_order", int(node.sort_order or 0))
            item.setdefault("retired", bool(getattr(node, "retired", False)))
            item.setdefault("retired_at", getattr(node, "retired_at", None).isoformat(sep=" ") if getattr(node, "retired_at", None) else "")
            item.setdefault("retired_by", getattr(node, "retired_by", "") or "")
            item.setdefault("active", bool(node.active))
            if node.last_seen:
                try:
                    age = max(0.0, (db_now - node.last_seen).total_seconds())
                    db_seen_epoch = now - age
                    # Mobile/PWA clients update durable StoreNode.last_seen rather than the
                    # encrypted Windows-presence map. Always accept whichever heartbeat is newer.
                    if db_seen_epoch > float(item.get("last_seen_epoch") or 0):
                        item["last_seen_epoch"] = db_seen_epoch
                        item["active"] = bool(node.active)
                        item["_db_fallback"] = True
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

    # Never render a completely blank Terminal Command Center on a running
    # workstation.  The application-level presence service is authoritative for
    # this local process, and the durable Hub/StoreNode registry contributes all
    # other workstations. This also self-heals installations upgraded from builds
    # where the heartbeat thread never started after in-app network setup.
    try:
        from .presence import local_terminal_snapshot, wake_terminal_presence
        wake_terminal_presence()
        local=local_terminal_snapshot();nid=str(local.get("node_id") or "").strip()
        if nid:
            if nid in rows:
                # Preserve Hub-managed name/type/location/notes while refreshing
                # local runtime state immediately.
                managed={k:rows[nid].get(k) for k in ("node_name","node_role","location","department","asset_tag","station","assigned_to","notes","sort_order","retired","retired_at","retired_by") if rows[nid].get(k) not in (None,"")}
                rows[nid].update(local);rows[nid].update(managed)
            else:
                rows[nid]=local
    except Exception as ex:
        hub_error = hub_error or f"Local presence service error: {ex}"
    if not include_retired:
        rows={nid:item for nid,item in rows.items() if not bool(item.get("retired"))}
    try:
        cache_terminal_presence(list(rows.values()))
    except Exception as exc:
        _LOG.debug("Presence cache refresh failed", exc_info=exc)
    return now, list(rows.values()), hub_error


def _normalize_terminal(now: float, item: dict) -> dict:
    seen = float(item.get("last_seen_epoch") or 0)
    age = max(0.0, now - seen) if seen else 999999.0
    is_mobile_role = str(item.get("node_role") or "").lower() == "mobile scanner"
    online_grace = 90.0 if is_mobile_role else 20.0
    online = bool(item.get("active", True) and age <= online_grace)
    raw_state = str(item.get("state") or ("ACTIVE" if item.get("last_user") else "SIGNED OUT")).upper()
    if bool(item.get("retired")):
        state = "RETIRED"
    elif not online:
        state = "CONNECTION LOST"
    elif bool(item.get("disabled")) or raw_state == "DISABLED":
        state = "DISABLED"
    elif bool(item.get("locked")) or raw_state == "LOCKED":
        state = "LOCKED"
    else:
        state = raw_state if raw_state in {"ACTIVE", "SIGNED OUT"} else "ACTIVE"
    local_version = _version()
    app_version = str(item.get("app_version") or "").strip()
    is_mobile = str(item.get("node_role") or "").lower() == "mobile scanner" or app_version.lower().startswith("mobile ")
    expected_version = "Mobile 1.8.3" if is_mobile else local_version
    version_health = "CURRENT" if app_version and app_version == expected_version else ("MISMATCH" if app_version else "UNKNOWN")
    latency_text, latency_quality = _latency_label(item.get("latency_ms"))
    return {
        **item,
        "node_id": str(item.get("node_id") or ""),
        "node_name": str(item.get("node_name") or "POS Terminal"),
        "node_role": str(item.get("node_role") or "Register"),
        "computer_name": str(item.get("computer_name") or ""),
        "ip_address": str(item.get("ip_address") or ""),
        "location": str(item.get("location") or ""),
        "department": str(item.get("department") or ""),
        "asset_tag": str(item.get("asset_tag") or ""),
        "station": str(item.get("station") or ""),
        "assigned_to": str(item.get("assigned_to") or ""),
        "notes": str(item.get("notes") or ""),
        "sort_order": int(item.get("sort_order") or 0),
        "retired": bool(item.get("retired")),
        "retired_at": str(item.get("retired_at") or ""),
        "retired_by": str(item.get("retired_by") or ""),
        "last_user": str(item.get("last_user") or ""),
        "state": state,
        "online": online,
        "connectivity": "ONLINE" if online else "OFFLINE",
        "app_version": app_version,
        "version_health": version_health,
        "latency_text": latency_text,
        "latency_quality": latency_quality,
        "age": age,
        "last_seen_text": _fmt_relative(age) if seen else "—",
        "signed_in_since_text": _fmt_epoch(item.get("signed_in_since_epoch")),
        "locked_since_text": _fmt_epoch(item.get("locked_since_epoch")),
        "locked_by": str(item.get("locked_by") or ""),
        "disabled": bool(item.get("disabled")),
    }


def _set_cell(table, row, col, text, node_id="", foreground=None):
    """Update one table cell in place so heartbeat refreshes never rebuild rows."""
    item = table.item(row, col)
    if item is None:
        item = QTableWidgetItem()
        # Terminal rows are edited through the explicit details editor, not by
        # accidentally typing into a live status cell.
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        table.setItem(row, col, item)
    value = str(text)
    if item.text() != value:
        item.setText(value)
    if col == 0:
        item.setData(Qt.UserRole, str(node_id or ""))
    if foreground:
        item.setForeground(QColor(foreground))
    return item

def _render_local_terminal_recovery(self, error):
    """Last-resort renderer: a running workstation must never show a blank table."""
    table = getattr(self, "v2108_terminals", None)
    if table is None:
        return
    try:
        from .presence import local_terminal_snapshot
        now = time.time()
        t = _normalize_terminal(now, local_terminal_snapshot())
        # Local process is alive by definition.  Its UI recovery row should not
        # be downgraded to OFFLINE merely because a durable write failed.
        t["online"] = True; t["connectivity"] = "LOCAL ONLINE"; t["last_seen_text"] = "NOW"
        table.setSortingEnabled(False); table.setRowCount(1)
        values = [
            t["node_name"], t["node_role"], t["location"] or "—", t["department"] or "—",
            t["asset_tag"] or "—", t["station"] or "—", t["computer_name"], t["ip_address"],
            t["last_user"] or "—", t["state"], t["connectivity"], t["app_version"] or "—",
            t["version_health"], t["latency_text"], t["last_seen_text"],
        ]
        for c, val in enumerate(values):
            _set_cell(table, 0, c, val, t["node_id"], "#86EFAC" if c in {9,10} else None)
        self._v2108_terminal_cache = {t["node_id"]: t}
        self._v2108_terminal_order = [t["node_id"]]
        if hasattr(self, "v2108_online_metric"): self.v2108_online_metric.setText("1/1")
        if hasattr(self, "v2108_locked_metric"): self.v2108_locked_metric.setText("1" if t["state"] == "LOCKED" else "0")
        if hasattr(self, "v2108_issue_metric"): self.v2108_issue_metric.setText("1")
        if hasattr(self, "v2108_hub_state"):
            self.v2108_hub_state.setText("LOCAL TERMINAL RECOVERY")
            self.v2108_hub_state.setStyleSheet("font-weight:900;color:#FBBF24")
            self.v2108_hub_state.setToolTip(str(error))
    except Exception as ex:
        _LOG.error("Terminal recovery renderer failed: %s", ex)


def v2108_refresh_command_center(self):
    """Refresh live terminal cells while keeping every terminal on a stable row.

    Heartbeat timing never controls table order. v2.11.6 also reasserts the
    active GUI session into application-level presence on every refresh so an
    upgraded or repaired Store Network cannot remain blank.
    """
    # Reassert this GUI session into the application-level heartbeat on every
    # Command Center refresh. This self-heals upgraded installs where network
    # pairing was configured after startup or the presence service was absent.
    try:
        current_user = str(getattr(getattr(self, "e", None), "name", "") or "")
        set_presence_user(current_user)
        wake_terminal_presence()
        # Once every 10 seconds, force a synchronous publish while this screen is
        # open. This repairs upgraded installs where the background heartbeat was
        # alive but never successfully registered with the current Hub.
        if time.time() - float(getattr(self, "_v2108_last_forced_presence", 0) or 0) >= 10:
            self._v2108_last_forced_presence = time.time()
            force_presence_now(current_user)
    except Exception as ex:
        _LOG.debug("Terminal presence self-heal failed", exc_info=ex)
    table = getattr(self, "v2108_terminals", None)
    if table is None:
        return
    try:
        include_retired = bool(getattr(self, "v2108_show_retired", None) and self.v2108_show_retired.isChecked())
        now, raw, error = _presence_snapshot(include_retired=include_retired)
        terminals = [_normalize_terminal(now, x) for x in raw]
        cache = {x["node_id"]: x for x in terminals if x.get("node_id")}
        self._v2108_terminal_cache = cache

        selected = v2108_selected_node_id(self)
        old_order = [nid for nid in getattr(self, "_v2108_terminal_order", []) if nid in cache]
        new_ids = [nid for nid in cache if nid not in old_order]
        new_ids.sort(key=lambda nid: (
            0 if str(cache[nid].get("node_role", "")).lower() == "store hub" else 1,
            str(cache[nid].get("node_name") or "").casefold(),
            str(cache[nid].get("computer_name") or "").casefold(),
            nid,
        ))
        order = old_order + new_ids
        # First load also uses a deterministic order. Once assigned, heartbeat
        # timing can never move an existing terminal to another row.
        if not getattr(self, "_v2108_terminal_order", None):
            order.sort(key=lambda nid: (
                0 if str(cache[nid].get("node_role", "")).lower() == "store hub" else 1,
                str(cache[nid].get("node_name") or "").casefold(),
                str(cache[nid].get("computer_name") or "").casefold(),
                nid,
            ))
        self._v2108_terminal_order = order

        table.setUpdatesEnabled(False)
        try:
            table.setSortingEnabled(False)
            if table.rowCount() != len(order):
                table.setRowCount(len(order))
            selected_row = -1
            for r, nid in enumerate(order):
                t = cache[nid]
                state_color = "#86EFAC" if t["state"] == "ACTIVE" else ("#C4B5FD" if t["state"] == "LOCKED" else ("#FBBF24" if t["state"] in {"SIGNED OUT", "DISABLED"} else "#FCA5A5"))
                conn_color = "#86EFAC" if t["online"] else "#FCA5A5"
                version_color = "#86EFAC" if t["version_health"] == "CURRENT" else ("#FCA5A5" if t["version_health"] == "MISMATCH" else "#A1A1AA")
                values = [
                    t["node_name"], t["node_role"], t["location"] or "—", t["department"] or "—",
                    t["asset_tag"] or "—", t["station"] or "—", t["computer_name"], t["ip_address"],
                    t["last_user"] or "—", t["state"], t["connectivity"], t["app_version"] or "—",
                    t["version_health"], t["latency_text"], t["last_seen_text"],
                ]
                for c, val in enumerate(values):
                    color = state_color if c == 9 else (conn_color if c == 10 else (version_color if c == 12 else None))
                    _set_cell(table, r, c, val, nid, color)
                if selected and nid == selected:
                    selected_row = r
            if selected_row >= 0:
                table.selectRow(selected_row)
        finally:
            table.setUpdatesEnabled(True)
            table.viewport().update()

        online = sum(1 for t in terminals if t["online"])
        locked = sum(1 for t in terminals if t["state"] == "LOCKED")
        issues = sum(1 for t in terminals if (not t["online"] or t["version_health"] == "MISMATCH" or t["state"] in {"DISABLED","RETIRED"}))
        if hasattr(self, "v2108_online_metric"): self.v2108_online_metric.setText(f"{online}/{len(terminals)}")
        if hasattr(self, "v2108_locked_metric"): self.v2108_locked_metric.setText(str(locked))
        if hasattr(self, "v2108_issue_metric"): self.v2108_issue_metric.setText(str(issues))
        if hasattr(self, "v2108_hub_state"):
            self.v2108_hub_state.setText("STORE HUB CONNECTED" if not error else "STORE HUB DEGRADED")
            self.v2108_hub_state.setStyleSheet("font-weight:900;color:#86EFAC" if not error else "font-weight:900;color:#FBBF24")
            self.v2108_hub_state.setToolTip(error or "Encrypted terminal command channel online")
        v2108_update_action_buttons(self)
        v2108_apply_terminal_filters(self)
        v2108_refresh_admin_history(self)

        if time.time() - getattr(self, "_v2108_last_history_refresh", 0) >= 4:
            self._v2108_last_history_refresh = time.time()
            v2108_refresh_command_history(self)
    except Exception as ex:
        _LOG.error("Live Store Network refresh failed: %s", ex, exc_info=ex)
        _render_local_terminal_recovery(self, ex)

def v2108_selected_node_id(self):
    table = getattr(self, "v2108_terminals", None)
    if table is None:
        return None
    rows = table.selectionModel().selectedRows() if table.selectionModel() else []
    r = rows[0].row() if rows else table.currentRow()
    if r is None or r < 0: return None
    item = table.item(r, 0)
    return str(item.data(Qt.UserRole) or "") if item else None


def v2108_selected_terminal(self):
    nid = v2108_selected_node_id(self)
    return getattr(self, "_v2108_terminal_cache", {}).get(nid) if nid else None


def v2108_update_action_buttons(self):
    t = v2108_selected_terminal(self)
    manage = _has_management_access(self)
    for name in ["v2108_lock_btn", "v2108_signout_btn", "v2108_restart_btn", "v2108_disable_btn", "v2108_identity_btn", "v2108_edit_selected_btn", "v2108_remove_btn", "v2108_restore_btn", "v2108_purge_btn", "v2108_delete_now_btn", "v2108_save_identity_btn"]:
        btn = getattr(self, name, None)
        if btn:
            btn.setEnabled(bool(manage and t))
    if hasattr(self, "v2108_disable_btn"):
        self.v2108_disable_btn.setText("Enable Terminal" if t and t.get("disabled") else "Disable Terminal")
    retired=bool(t and t.get("retired"))
    if hasattr(self,"v2108_remove_btn"): self.v2108_remove_btn.setEnabled(bool(manage and t and not retired))
    if hasattr(self,"v2108_restore_btn"): self.v2108_restore_btn.setEnabled(bool(manage and t and retired))
    protected=_is_current_workstation(t)
    stale=_terminal_is_stale(t)
    if hasattr(self,"v2108_purge_btn"): self.v2108_purge_btn.setEnabled(bool(manage and t and retired and stale and not protected))
    if hasattr(self,"v2108_delete_now_btn"): self.v2108_delete_now_btn.setEnabled(bool(manage and t and stale and not protected))
    for name in ["v2108_lock_btn","v2108_signout_btn","v2108_restart_btn","v2108_disable_btn","v2108_save_identity_btn","v2108_identity_btn","v2108_edit_selected_btn"]:
        btn=getattr(self,name,None)
        if btn: btn.setEnabled(bool(manage and t and not retired))
    if hasattr(self, "v2108_permission_note"):
        self.v2108_permission_note.setText("Remote controls enabled • Sales Lead or above" if manage else "View only • Remote controls require Sales Lead or above")
        self.v2108_permission_note.setStyleSheet("color:#86EFAC;font-weight:800" if manage else "color:#FBBF24;font-weight:800")

    is_mobile=_mobile_selected(t)
    for name in ["v2213_mobile_login_btn","v2213_mobile_cache_btn","v2213_mobile_revoke_btn"]:
        btn=getattr(self,name,None)
        if btn:btn.setEnabled(bool(manage and is_mobile and not retired))
    if hasattr(self,"v2213_all_mobile_signout_btn"):self.v2213_all_mobile_signout_btn.setEnabled(bool(manage))
    if hasattr(self,"v2213_mobile_state"):
        if is_mobile:
            try:
                from .mobile_api import mobile_device_status
                ms=mobile_device_status(t["node_id"]);state="LOCKED" if ms.get("locked") else ("LOGIN DISABLED" if not ms.get("login_enabled",True) else "READY")
                self.v2213_mobile_state.setText(f"Android control • {state} • Last employee: {ms.get('last_employee_name') or '—'} • App {ms.get('app_version') or '—'}")
                if hasattr(self,"v2213_mobile_login_btn"):self.v2213_mobile_login_btn.setText("ENABLE MOBILE LOGIN" if not ms.get("login_enabled",True) else "DISABLE MOBILE LOGIN")
                if hasattr(self,"v2108_lock_btn"):self.v2108_lock_btn.setText("Unlock Mobile" if ms.get("locked") else "Lock Mobile")
            except Exception:self.v2213_mobile_state.setText("Android control • Mobile policy unavailable")
        else:
            self.v2213_mobile_state.setText("Select a mobile terminal for Android controls")
            if hasattr(self,"v2108_lock_btn"):self.v2108_lock_btn.setText("Remote Lock")

    # Do not overwrite a manager's in-progress name/type edit every 1.5 seconds
    # when the heartbeat refreshes. Reload only when selection changes, or when
    # the saved identity changed remotely and the editor is not being modified.
    if hasattr(self, "v2108_edit_name"):
        nid = str(t.get("node_id") or "") if t else ""
        if nid != str(getattr(self, "_v2108_editor_node_id", "") or ""):
            v2108_load_terminal_editor(self, t)
        elif t:
            try:
                source = getattr(self, "_v2108_editor_source", None)
                current = (self.v2108_edit_name.text(), self.v2108_edit_type.currentText(), self.v2108_edit_location.text(), self.v2108_edit_department.text(), self.v2108_edit_asset_tag.text(), self.v2108_edit_station.text(), self.v2108_edit_assigned_to.text(), self.v2108_edit_sort.value(), self.v2108_edit_notes.toPlainText())
                latest = (str(t.get("node_name") or ""), str(t.get("node_role") or "Register"), str(t.get("location") or ""), str(t.get("department") or ""), str(t.get("asset_tag") or ""), str(t.get("station") or ""), str(t.get("assigned_to") or ""), int(t.get("sort_order") or 0), str(t.get("notes") or ""))
                editing = any(w.hasFocus() for w in [self.v2108_edit_name,self.v2108_edit_type,self.v2108_edit_location,self.v2108_edit_department,self.v2108_edit_asset_tag,self.v2108_edit_station,self.v2108_edit_assigned_to,self.v2108_edit_sort,self.v2108_edit_notes])
                if not editing and source is not None and current == source and latest != source:
                    v2108_load_terminal_editor(self, t)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def v2108_load_terminal_editor(self, terminal=None):
    """Populate the explicit terminal editor from the selected stable row."""
    if not hasattr(self, "v2108_edit_name"):
        return
    t = terminal or v2108_selected_terminal(self)
    self._v2108_editor_loading = True
    try:
        if not t:
            self._v2108_editor_node_id = ""
            self._v2108_editor_source = None
            self.v2108_edit_name.clear()
            self.v2108_edit_type.setCurrentIndex(0)
            self.v2108_edit_location.clear()
            self.v2108_edit_department.clear()
            self.v2108_edit_asset_tag.clear()
            self.v2108_edit_station.clear()
            self.v2108_edit_assigned_to.clear()
            self.v2108_edit_sort.setValue(0)
            self.v2108_edit_notes.clear()
            self.v2108_edit_computer.setText("—")
            self.v2108_edit_ip.setText("—")
            self.v2108_edit_node.setText("—")
            self.v2108_edit_user.setText("—")
            return
        self._v2108_editor_node_id = str(t.get("node_id") or "")
        role = str(t.get("node_role") or "Register")
        self._v2108_editor_source = (str(t.get("node_name") or ""), role, str(t.get("location") or ""), str(t.get("department") or ""), str(t.get("asset_tag") or ""), str(t.get("station") or ""), str(t.get("assigned_to") or ""), int(t.get("sort_order") or 0), str(t.get("notes") or ""))
        self.v2108_edit_name.setText(str(t.get("node_name") or ""))
        idx = self.v2108_edit_type.findText(role)
        if idx < 0 and role:
            self.v2108_edit_type.addItem(role)
            idx = self.v2108_edit_type.findText(role)
        self.v2108_edit_type.setCurrentIndex(idx if idx >= 0 else 0)
        self.v2108_edit_location.setText(str(t.get("location") or ""))
        self.v2108_edit_department.setText(str(t.get("department") or ""))
        self.v2108_edit_asset_tag.setText(str(t.get("asset_tag") or ""))
        self.v2108_edit_station.setText(str(t.get("station") or ""))
        self.v2108_edit_assigned_to.setText(str(t.get("assigned_to") or ""))
        self.v2108_edit_sort.setValue(int(t.get("sort_order") or 0))
        self.v2108_edit_notes.setPlainText(str(t.get("notes") or ""))
        self.v2108_edit_computer.setText(str(t.get("computer_name") or "—"))
        self.v2108_edit_ip.setText(str(t.get("ip_address") or "—"))
        self.v2108_edit_node.setText(str(t.get("node_id") or "—"))
        self.v2108_edit_user.setText(str(t.get("last_user") or "SIGNED OUT"))
    finally:
        self._v2108_editor_loading = False


def v2108_save_terminal_identity(self):
    if not _has_management_access(self):
        QMessageBox.warning(self, "Terminal Editor", "Editing terminal settings requires Sales Lead or higher.")
        return
    t = v2108_selected_terminal(self)
    if not t:
        QMessageBox.information(self, "Terminal Editor", "Select a terminal first.")
        return
    name=self.v2108_edit_name.text().strip();role=self.v2108_edit_type.currentText().strip()
    location=self.v2108_edit_location.text().strip();department=self.v2108_edit_department.text().strip()
    asset_tag=self.v2108_edit_asset_tag.text().strip();station=self.v2108_edit_station.text().strip()
    assigned_to=self.v2108_edit_assigned_to.text().strip();sort_order=int(self.v2108_edit_sort.value())
    notes=self.v2108_edit_notes.toPlainText().strip()
    if not name:
        QMessageBox.warning(self,"Terminal Editor","Terminal Name cannot be blank.");self.v2108_edit_name.setFocus();return
    if len(name)>64:
        QMessageBox.warning(self,"Terminal Editor","Terminal Name must be 64 characters or fewer.");return
    changed_identity = name != t.get("node_name") or role != t.get("node_role")
    changed_registry = changed_identity or any([location != t.get("location",""), department != t.get("department",""), asset_tag != t.get("asset_tag",""), station != t.get("station",""), assigned_to != t.get("assigned_to",""), sort_order != int(t.get("sort_order") or 0), notes != t.get("notes","")])
    if not changed_registry:
        QMessageBox.information(self,"Terminal Editor","No terminal changes were made.");return
    cfg,net,mode,host,port,key=_hub_access()
    try:
        # Persist management settings immediately in the Hub-owned registry. This
        # works even when the target terminal is offline.
        if mode in {"embedded_hub","embedded_client"} and key:
            from .remote_sqlite import update_terminal_registry
            update_terminal_registry(host,port,key,t["node_id"],{"node_name":name,"node_role":role,"location":location,"department":department,"asset_tag":asset_tag,"station":station,"assigned_to":assigned_to,"sort_order":sort_order,"notes":notes},timeout=3)
        else:
            with Session() as s2:
                s2.info["skip_revision"]=True;node=s2.query(StoreNode).filter_by(node_id=t["node_id"]).first()
                if node:
                    node.node_name=name;node.node_role=role;node.location=location;node.department=department;node.asset_tag=asset_tag;node.station=station;node.assigned_to=assigned_to;node.sort_order=sort_order;node.notes=notes;s2.commit()
        if changed_identity:
            _queue_remote(self,"SET_IDENTITY",{"node_name":name,"node_role":role},86400)
        _audit(getattr(self.e,"id",None),"TERMINAL_SETTINGS_UPDATE",f"Updated terminal {t['node_id']} name={name} type={role} location={location} department={department} asset={asset_tag} station={station} assigned={assigned_to} order={sort_order}")
        # Update the local cache immediately so the row/editor does not wait for a
        # heartbeat. Existing row order remains unchanged.
        t.update({"node_name":name,"node_role":role,"location":location,"department":department,"asset_tag":asset_tag,"station":station,"assigned_to":assigned_to,"sort_order":sort_order,"notes":notes})
        self._v2108_editor_source=(name,role,location,department,asset_tag,station,assigned_to,sort_order,notes)
        v2108_refresh_command_center(self)
        QMessageBox.information(self,"Terminal Updated","Terminal settings saved. Name/type will also synchronize to the target workstation on its next heartbeat.")
    except Exception as ex:
        QMessageBox.critical(self,"Terminal Editor",str(ex))


def _queue_remote(self, action, payload=None, ttl=600):
    if not _has_management_access(self):
        QMessageBox.warning(self, "Terminal Command Center", "Remote terminal controls require Sales Lead or higher.")
        return None
    t = v2108_selected_terminal(self)
    if not t:
        QMessageBox.information(self, "Terminal Command Center", "Select a terminal first.")
        return None
    cfg, net, mode, host, port, key = _hub_access()
    if mode not in {"embedded_hub", "embedded_client"} or not key:
        QMessageBox.critical(self, "Terminal Command Center", "Encrypted Store Hub terminal commands are not available on this connection profile.")
        return None
    try:
        from .remote_sqlite import queue_terminal_command
        res = queue_terminal_command(
            host, port, key, t["node_id"], action, payload or {},
            requested_by=str(getattr(self.e, "name", "") or getattr(self.e, "username", "")),
            requested_role=str(getattr(self.e, "role", "")), ttl=ttl, timeout=3,
        )
        cmd = res.get("command") or {}
        _audit(getattr(self.e, "id", None), "REMOTE_TERMINAL_COMMAND", f"{action} queued for {t['node_name']} ({t['node_id']}) command={cmd.get('command_id','')}")
        v2108_refresh_command_history(self)
        return cmd
    except Exception as ex:
        QMessageBox.critical(self, "Terminal Command Failed", str(ex))
        return None


def _mobile_selected(t):
    return bool(t and str(t.get("node_id") or "").startswith("MOB-"))

def _mobile_admin(self, action, message=""):
    t=v2108_selected_terminal(self)
    if not t or not _mobile_selected(t): return None
    try:
        from .mobile_api import mobile_device_control
        who=str(getattr(self.e,"name","") or getattr(self.e,"username","") or "Management")
        result=mobile_device_control(t["node_id"],action,who,message)
        _audit(getattr(self.e,"id",None),"MOBILE_TERMINAL_CONTROL",f"{action} {t['node_name']} ({t['node_id']})")
        v2108_refresh_command_center(self)
        return result
    except Exception as ex:
        QMessageBox.critical(self,"Mobile Terminal Control",str(ex));return None

def v2213_toggle_mobile_login(self):
    t=v2108_selected_terminal(self)
    if not _mobile_selected(t): return
    from .mobile_api import mobile_device_status
    st=mobile_device_status(t["node_id"]);enabled=bool(st.get("login_enabled",True))
    action="DISABLE_LOGIN" if enabled else "ENABLE_LOGIN"
    text="Disable employee sign-in and force the current employee out?" if enabled else "Enable employee sign-in on this mobile terminal?"
    if QMessageBox.question(self,"Mobile Sign-In Control",text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    if _mobile_admin(self,action):QMessageBox.information(self,"Mobile Sign-In Control","Mobile employee sign-in is now "+("disabled." if enabled else "enabled."))

def v2213_revoke_mobile_pairing(self):
    t=v2108_selected_terminal(self)
    if not _mobile_selected(t):return
    prompt=f"Revoke the saved pairing for {t['node_name']}?\n\nThe device will be unable to use DPN Aqua Labs Mobile until it is paired again with a new 6-digit pairing code.\n\nType REVOKE to continue:"
    typed,ok=QInputDialog.getText(self,"Revoke Mobile Pairing",prompt)
    if not ok or typed.strip().upper()!="REVOKE":return
    if _mobile_admin(self,"REVOKE_PAIRING"):QMessageBox.information(self,"Mobile Pairing Revoked","The mobile device pairing has been revoked. Re-pair it before further use.")

def v2213_clear_mobile_cache(self):
    t=v2108_selected_terminal(self)
    if not _mobile_selected(t):return
    if _mobile_admin(self,"CLEAR_APP_CACHE"):QMessageBox.information(self,"Mobile App Refresh","Clear-cache command sent. The Android app will refresh its web cache on the next heartbeat.")

def v2213_force_all_mobile_signout(self):
    if not _has_management_access(self):return
    if QMessageBox.question(self,"Sign Out All Mobile Apps","Force every currently paired DPN Aqua Labs mobile terminal to sign out its employee session?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    try:
        from .db import MobileDeviceAuth
        from .mobile_api import mobile_device_control
        who=str(getattr(self.e,"name","") or getattr(self.e,"username","") or "Management")
        with Session() as ss: ids=[x.node_id for x in ss.query(MobileDeviceAuth).filter(MobileDeviceAuth.enabled==True).all()]
        for nid in ids: mobile_device_control(nid,"FORCE_SIGN_OUT",who)
        QMessageBox.information(self,"Mobile Fleet Control",f"Forced sign-out on {len(ids)} mobile terminal(s).")
        v2108_refresh_command_center(self)
    except Exception as ex: QMessageBox.critical(self,"Mobile Fleet Control",str(ex))

def v2108_remote_lock(self):
    t=v2108_selected_terminal(self)
    if _mobile_selected(t):
        from .mobile_api import mobile_device_status
        st=mobile_device_status(t["node_id"]);locked=bool(st.get("locked"))
        action="UNLOCK" if locked else "LOCK"
        msg=""
        if not locked:
            msg,ok=QInputDialog.getText(self,"Lock Mobile Terminal","Optional message shown to the employee:",QLineEdit.Normal,"This mobile terminal has been locked by management.")
            if not ok:return
        if _mobile_admin(self,action,msg):QMessageBox.information(self,"Mobile Terminal",("Unlocked." if locked else "Locked and current employee signed out."))
        return
    cmd = _queue_remote(self, "LOCK_TERMINAL", {}, 300)
    if cmd: QMessageBox.information(self, "Remote Lock", "Lock command queued. The terminal will lock on its next heartbeat.")


def v2108_force_signout(self):
    t = v2108_selected_terminal(self)
    if not t: return _queue_remote(self, "FORCE_SIGN_OUT")
    if QMessageBox.question(self, "Force Sign Out", f"Force the signed-in employee off {t['node_name']}?", QMessageBox.Yes|QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:return
    if _mobile_selected(t):
        if _mobile_admin(self,"FORCE_SIGN_OUT"):QMessageBox.information(self,"Force Sign Out","The mobile employee session has been revoked. The app will return to sign-in on its next request/heartbeat.")
        return
    cmd = _queue_remote(self, "FORCE_SIGN_OUT", {}, 300)
    if cmd: QMessageBox.information(self, "Force Sign Out", "Sign-out command queued.")


def v2108_restart_remote(self):
    t = v2108_selected_terminal(self)
    if not t:return
    if QMessageBox.question(self,"Restart / Reload DPN Aqua Labs",f"Restart or reload DPN Aqua Labs on {t['node_name']}?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    if _mobile_selected(t):
        if _mobile_admin(self,"RELOAD_APP"):QMessageBox.information(self,"Remote Mobile Reload","Reload command sent. The Android app shell will reload on its next heartbeat.")
        return
    cmd=_queue_remote(self,"RESTART_APP",{},300)
    if cmd:QMessageBox.information(self,"Remote Restart","Restart command queued.")


def v2108_toggle_disable(self):
    t = v2108_selected_terminal(self)
    if not t:return
    if _mobile_selected(t):
        return v2213_toggle_mobile_login(self)
    disabling = not bool(t.get("disabled"))
    action = "DISABLE_TERMINAL" if disabling else "ENABLE_TERMINAL"
    verb = "disable" if disabling else "enable"
    if QMessageBox.question(self, "Terminal Administration", f"{verb.title()} {t['node_name']}?", QMessageBox.Yes|QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return
    cmd = _queue_remote(self, action, {}, 86400)
    if cmd: QMessageBox.information(self, "Terminal Administration", f"{verb.title()} command queued.")


def v2108_edit_identity(self):
    t = v2108_selected_terminal(self)
    if not t:
        QMessageBox.information(self, "Terminal Editor", "Select a terminal first.")
        return
    v2108_load_terminal_editor(self, t)
    try:
        self.v2108_edit_name.setFocus()
        self.v2108_edit_name.selectAll()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

def v2108_diagnostics(self):
    t = v2108_selected_terminal(self)
    if not t:
        QMessageBox.information(self, "Terminal Diagnostics", "Select a terminal first."); return
    locked = f"{t.get('locked_by') or 'Employee'} since {t.get('locked_since_text')}" if t.get("state") == "LOCKED" else "No"
    text = (
        f"Terminal: {t['node_name']}\nType: {t['node_role']}\nNode ID: {t['node_id']}\n"
        f"Computer: {t['computer_name']}\nHub-observed IP: {t['ip_address'] or '—'}\n"
        f"Location: {t.get('location') or '—'}\nDepartment: {t.get('department') or '—'}\nAsset Tag: {t.get('asset_tag') or '—'}\nStation/Lane: {t.get('station') or '—'}\nAssigned To: {t.get('assigned_to') or '—'}\n"
        f"Connectivity: {t['connectivity']}\nState: {t['state']}\nSigned-in User: {t['last_user'] or '—'}\n"
        f"Signed In Since: {t['signed_in_since_text']}\nLocked: {locked}\n"
        f"Version: {t['app_version'] or '—'} ({t['version_health']})\n"
        f"Heartbeat Latency: {t['latency_text']} ({t['latency_quality']})\nLast Seen: {t['last_seen_text']}\n"
        f"Lifecycle: {'RETIRED' if t.get('retired') else 'ACTIVE'}"
    )
    QMessageBox.information(self, "Terminal Diagnostics", text)


def _update_terminal_registry_fields(self, t, fields: dict):
    cfg, net, mode, host, port, key = _hub_access()
    if mode in {"embedded_hub", "embedded_client"} and key:
        from .remote_sqlite import update_terminal_registry
        res=update_terminal_registry(host, port, key, t["node_id"], fields, timeout=3)
        if not bool(res.get("updated", True)):
            raise RuntimeError("Store Hub did not update the selected terminal record.")
    else:
        with Session() as s:
            s.info["skip_revision"] = True
            node=s.query(StoreNode).filter_by(node_id=t["node_id"]).first()
            if not node: raise RuntimeError("Terminal record was not found.")
            for k,v in fields.items():
                if hasattr(node,k): setattr(node,k,v)
            s.commit()


def v2108_remove_terminal(self):
    """Retire a terminal from the active fleet without losing its audit identity."""
    if not _has_management_access(self):
        QMessageBox.warning(self,"Terminal Lifecycle","Retiring terminals requires Sales Lead or higher."); return
    t=v2108_selected_terminal(self)
    if not t:return
    if t.get("retired"):
        QMessageBox.information(self,"Terminal Lifecycle","This terminal is already retired. Use Restore or Permanent Purge."); return
    if _is_current_workstation(t):
        QMessageBox.warning(self,"Protect Current Workstation","The terminal currently running this copy of DPN Aqua Labs cannot be retired from itself. Select an older Hub/terminal record instead, or move the Hub service first."); return
    prompt=(f"Retire {t['node_name']} from the active Store Network?\n\n"
            "This is the safe delete operation. The terminal disappears from the active fleet, its audit identity is retained, and if it reconnects the Hub will keep it retired and disable the workstation.\n\n"
            "Type RETIRE to continue:")
    typed,ok=QInputDialog.getText(self,"Retire / Remove Terminal",prompt)
    if not ok or typed.strip().upper()!="RETIRE":return
    actor=str(getattr(self.e,"name","") or getattr(self.e,"username","") or "Manager")
    try:
        # If online, deliver an immediate disable command. Hub retirement itself
        # remains authoritative even if this command is not received before exit.
        if t.get("online"):
            try:_queue_remote(self,"DISABLE_TERMINAL",{},86400)
            except Exception as exc:_LOG.debug("Retire disable command could not be queued",exc_info=exc)
        stamp=datetime.utcnow().isoformat(sep=" ",timespec="seconds")
        _update_terminal_registry_fields(self,t,{"retired":True,"retired_at":stamp,"retired_by":actor})
        t.update({"retired":True,"retired_at":stamp,"retired_by":actor})
        cache_terminal_presence([t])
        _audit(getattr(self.e,"id",None),"TERMINAL_RETIRED",f"Retired terminal {t['node_name']} ({t['node_id']}) by {actor}")
        if hasattr(self,"v2108_show_retired"):
            self.v2108_show_retired.setChecked(True)
        v2108_refresh_command_center(self)
        _select_terminal_row(self,t["node_id"])
        QMessageBox.information(self,"Terminal Retired",f"{t['node_name']} was removed from the active terminal fleet and remains selected so you can Restore or Permanently Purge it now.")
    except Exception as ex:QMessageBox.critical(self,"Terminal Lifecycle",str(ex))


def v2108_restore_terminal(self):
    if not _has_management_access(self):return
    t=v2108_selected_terminal(self)
    if not t or not t.get("retired"):return
    if QMessageBox.question(self,"Restore Terminal",f"Restore {t['node_name']} to the active Store Network?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    try:
        _update_terminal_registry_fields(self,t,{"retired":False,"retired_at":None,"retired_by":""})
        t.update({"retired":False,"retired_at":"","retired_by":""})
        cache_terminal_presence([t])
        if t.get("disabled") or t.get("online"):
            try:_queue_remote(self,"ENABLE_TERMINAL",{},86400)
            except Exception as exc:_LOG.debug("Restore enable command could not be queued",exc_info=exc)
        _audit(getattr(self.e,"id",None),"TERMINAL_RESTORED",f"Restored terminal {t['node_name']} ({t['node_id']})")
        v2108_refresh_command_center(self)
    except Exception as ex:QMessageBox.critical(self,"Restore Terminal",str(ex))


def _select_terminal_row(self, node_id: str):
    table=getattr(self,"v2108_terminals",None)
    if table is None:return
    node_id=str(node_id or "")
    for r in range(table.rowCount()):
        item=table.item(r,0)
        if item and str(item.data(Qt.UserRole) or "") == node_id:
            table.selectRow(r); table.scrollToItem(item); break


def _delete_terminal_everywhere(self, t: dict, *, require_stale: bool = True):
    """Delete a stale terminal registry record from Hub, local DB and local cache."""
    if _is_current_workstation(t):
        raise RuntimeError("The workstation currently running DPN Aqua Labs is protected and cannot delete its own live terminal identity.")
    if require_stale and not _terminal_is_stale(t):
        raise RuntimeError("This terminal is still actively heartbeating. Disable/retire it or shut that workstation down before permanent deletion.")
    node_id=str(t.get("node_id") or "").strip()
    if not node_id:
        raise RuntimeError("Selected terminal has no node ID.")
    cfg,net,mode,host,port,key=_hub_access()
    if mode in {"embedded_hub","embedded_client"} and key:
        from .remote_sqlite import forget_terminal, get_terminal_presence
        res=forget_terminal(host,port,key,node_id,timeout=3)
        if bool(res.get("protected")):
            raise RuntimeError(str(res.get("error") or "The active Store Hub is protected from deletion."))
        # Confirm the Hub durable registry no longer returns the stale identity.
        check=get_terminal_presence(host,port,key,timeout=3,include_retired=True)
        if any(str(x.get("node_id") or "") == node_id for x in (check.get("terminals") or [])):
            raise RuntimeError("Store Hub still reports this terminal after deletion. The record was not purged.")
    # Remove any local fallback copy as well. This is intentionally best-effort
    # because network clients may use a remote Session implementation.
    try:
        with Session() as s:
            s.info["skip_revision"]=True
            node=s.query(StoreNode).filter_by(node_id=node_id).first()
            if node:s.delete(node);s.commit()
    except Exception as exc:
        _LOG.debug("Local fallback terminal delete failed",exc_info=exc)
    try:
        from .presence import forget_cached_terminal
        forget_cached_terminal(node_id)
    except Exception as exc:_LOG.debug("Could not clear local terminal cache",exc_info=exc)
    getattr(self,"_v2108_terminal_cache",{}).pop(node_id,None)
    self._v2108_terminal_order=[x for x in getattr(self,"_v2108_terminal_order",[]) if x!=node_id]
    return True


def v2108_delete_terminal_now(self):
    """Direct permanent cleanup for old/offline terminal and Hub records."""
    if not _has_management_access(self):
        QMessageBox.warning(self,"Delete Terminal","Terminal deletion requires management access.");return
    t=v2108_selected_terminal(self)
    if not t:return
    if _is_current_workstation(t):
        QMessageBox.warning(self,"Protected Terminal","You cannot delete the terminal identity of the workstation you are currently using.");return
    if not _terminal_is_stale(t):
        QMessageBox.warning(self,"Terminal Still Live","This terminal is still heartbeating. Shut it down or use Retire / Remove first. Old or stale records can be deleted directly.");return
    typed,ok=QInputDialog.getText(self,"DELETE OLD TERMINAL / HUB",f"Permanently delete this stale Store Network record?\n\n{t['node_name']}\n{t['node_id']}\nLast seen: {t.get('last_seen_text') or 'unknown'}\n\nThis removes the Hub registry record and all local presence-cache copies. Audit history remains.\n\nType DELETE to continue.")
    if not ok or typed.strip().upper()!="DELETE":return
    try:
        _delete_terminal_everywhere(self,t,require_stale=True)
        _audit(getattr(self.e,"id",None),"TERMINAL_DELETED",f"Permanently deleted stale terminal {t['node_name']} ({t['node_id']})")
        v2108_refresh_command_center(self)
        QMessageBox.information(self,"Terminal Deleted",f"{t['node_name']} was permanently removed from the Store Network registry.")
    except Exception as ex:QMessageBox.critical(self,"Delete Terminal",str(ex))


def v2108_purge_terminal(self):
    """Permanently erase an already-retired stale/offline registry record."""
    if not _has_management_access(self):return
    t=v2108_selected_terminal(self)
    if not t:return
    if _is_current_workstation(t):
        QMessageBox.warning(self,"Permanent Purge","The current workstation cannot purge its own live terminal identity.");return
    if not t.get("retired"):
        QMessageBox.warning(self,"Permanent Purge","Retire the terminal first, or use Delete Old / Stale for a terminal that is already offline.");return
    if not _terminal_is_stale(t):
        QMessageBox.warning(self,"Permanent Purge","This terminal is still actively heartbeating. Shut it down first so it cannot immediately register itself again.");return
    typed,ok=QInputDialog.getText(self,"PERMANENT TERMINAL PURGE",f"This permanently deletes the retained terminal record for:\n\n{t['node_name']}\n{t['node_id']}\n\nType DELETE to continue.")
    if not ok or typed.strip().upper()!="DELETE":return
    try:
        _delete_terminal_everywhere(self,t,require_stale=True)
        _audit(getattr(self.e,"id",None),"TERMINAL_PURGED",f"Permanently purged retired terminal {t['node_name']} ({t['node_id']})")
        v2108_refresh_command_center(self)
        QMessageBox.information(self,"Permanent Purge",f"{t['node_name']} was permanently purged.")
    except Exception as ex:QMessageBox.critical(self,"Permanent Purge",str(ex))


def v2108_apply_terminal_filters(self):
    table=getattr(self,"v2108_terminals",None)
    if table is None:return
    query=str(getattr(self,"v2108_terminal_search",None).text() if getattr(self,"v2108_terminal_search",None) else "").strip().lower()
    status=str(getattr(self,"v2108_terminal_filter",None).currentText() if getattr(self,"v2108_terminal_filter",None) else "All Terminals")
    cache=getattr(self,"_v2108_terminal_cache",{})
    for r in range(table.rowCount()):
        item=table.item(r,0);nid=str(item.data(Qt.UserRole) or "") if item else "";t=cache.get(nid,{})
        hay=" ".join(str(t.get(k) or "") for k in ["node_name","node_role","location","department","asset_tag","station","assigned_to","computer_name","ip_address","last_user","state"]).lower()
        keep=(not query or query in hay)
        if status=="Online":keep=keep and bool(t.get("online")) and not t.get("retired")
        elif status=="Offline":keep=keep and not bool(t.get("online")) and not t.get("retired")
        elif status=="Signed In":keep=keep and bool(t.get("last_user")) and bool(t.get("online")) and not t.get("retired")
        elif status=="Locked":keep=keep and t.get("state")=="LOCKED"
        elif status=="Disabled":keep=keep and t.get("state")=="DISABLED"
        elif status=="Version Mismatch":keep=keep and t.get("version_health")=="MISMATCH"
        elif status=="Retired":keep=keep and bool(t.get("retired"))
        table.setRowHidden(r,not keep)


def v2108_refresh_admin_history(self):
    table=getattr(self,"v2108_admin_history",None)
    if table is None:return
    t=v2108_selected_terminal(self);nid=str(t.get("node_id") or "") if t else ""
    if not nid:table.setRowCount(0);return
    try:
        with Session() as s:
            rows=s.query(Audit).order_by(Audit.id.desc()).limit(1000).all()
        rows=[x for x in rows if nid in str(x.details or "") and (str(x.action or "").startswith("TERMINAL_") or str(x.action or "").startswith("REMOTE_TERMINAL"))][:80]
        table.setRowCount(len(rows))
        for r,x in enumerate(rows):
            vals=[x.created_at.strftime("%Y-%m-%d %H:%M:%S") if x.created_at else "—",x.action,x.details]
            for c,val in enumerate(vals):_set_cell(table,r,c,val,nid)
    except Exception as ex:_LOG.debug("Terminal audit history refresh failed",exc_info=ex)

def v2108_refresh_command_history(self):
    table = getattr(self, "v2108_commands", None)
    if table is None: return
    try:
        cfg, net, mode, host, port, key = _hub_access()
        if mode not in {"embedded_hub", "embedded_client"} or not key:
            table.setRowCount(0); return
        from .remote_sqlite import list_terminal_commands
        rows = (list_terminal_commands(host, port, key, timeout=2).get("commands") or [])[:60]
        table.setRowCount(len(rows))
        cache = getattr(self, "_v2108_terminal_cache", {})
        for r, cmd in enumerate(rows):
            node_id = str(cmd.get("node_id") or "")
            terminal = cache.get(node_id, {}).get("node_name") or node_id
            vals = [
                _fmt_epoch(cmd.get("created_epoch")), terminal, cmd.get("action") or "",
                cmd.get("requested_by") or "", cmd.get("status") or "", cmd.get("result") or "",
            ]
            for c, val in enumerate(vals): _set_cell(table, r, c, val)
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def _pairing_panel(self):
    card = QFrame(); card.setObjectName("card"); lay = QVBoxLayout(card); lay.setContentsMargins(16,14,16,16)
    title = QLabel("Store Mesh Pairing"); title.setObjectName("section"); lay.addWidget(title)
    sub = QLabel("Add registers and workstations through encrypted LAN discovery. Existing paired terminals do not need to be paired again.")
    sub.setObjectName("subtitle"); sub.setWordWrap(True); lay.addWidget(sub)
    grid = QGridLayout(); grid.setSpacing(10)
    self.v27_find_state = QLabel("Ready to find your store."); grid.addWidget(self.v27_find_state,0,0,1,2)
    self.v27_store_list = QListWidget(); self.v27_store_list.setMaximumHeight(100); grid.addWidget(self.v27_store_list,1,0,1,2)
    find = QPushButton("Find My Store"); find.clicked.connect(lambda: self.v27_discover()); grid.addWidget(find,2,0)
    pair = QPushButton("Pair Selected Computer"); pair.clicked.connect(lambda: self.v27_join_selected()); grid.addWidget(pair,2,1)
    self.v27_pair_code = QLabel("------"); self.v27_pair_code.setAlignment(Qt.AlignCenter); self.v27_pair_code.setStyleSheet("font-size:24px;font-weight:900;color:#C4B5FD")
    self.v27_pair_state = QLabel("PAIRING CLOSED"); self.v27_pair_state.setAlignment(Qt.AlignCenter)
    grid.addWidget(self.v27_pair_code,0,2); grid.addWidget(self.v27_pair_state,1,2)
    open_btn = QPushButton("Open Pairing 10 Minutes"); open_btn.clicked.connect(lambda: self.v27_enable_pairing()); open_btn.setEnabled(DATABASE_MODE=="network"); grid.addWidget(open_btn,2,2)
    lay.addLayout(grid)
    hub_actions=QHBoxLayout()
    hub_btn=QPushButton("Create / Repair DPN Store Hub"); hub_btn.clicked.connect(lambda:self.v28_create_hub()); hub_btn.setEnabled(_has_management_access(self)); hub_actions.addWidget(hub_btn)
    setup_btn=QPushButton("Open System Setup"); setup_btn.clicked.connect(lambda:self.go("System Setup")); hub_actions.addWidget(setup_btn)
    hub_actions.addStretch(); lay.addLayout(hub_actions)
    return card


def network_center_v2108(self):
    w, l = self.page_shell(
        "Terminal Command Center",
        "One authoritative live view for every DPN Aqua Labs workstation — stable rows, editable identity, signed-in users, lock state and remote management",
    )
    hero = QFrame(); hero.setObjectName("card"); hv = QHBoxLayout(hero); hv.setContentsMargins(18,14,18,14)
    left = QVBoxLayout()
    eyebrow=QLabel("DPN STORE NETWORK • v2.11.6 • ADVANCED TERMINAL ADMINISTRATION"); eyebrow.setObjectName("eyebrow"); left.addWidget(eyebrow)
    title=QLabel("Advanced Terminal Command Center"); title.setStyleSheet("font-size:27px;font-weight:950;color:#F5F3FF"); left.addWidget(title)
    subtitle=QLabel("Edit, control, retire, restore and audit every terminal from one authoritative live fleet console. v2.11.6 fixes the cached legacy Store Network page so these controls are now the page you actually see.")
    subtitle.setObjectName("subtitle"); subtitle.setWordWrap(True); left.addWidget(subtitle)
    self.v2108_hub_state=QLabel("CONNECTING TO STORE HUB"); left.addWidget(self.v2108_hub_state)
    hv.addLayout(left,1)
    self.v2108_permission_note=QLabel(); self.v2108_permission_note.setAlignment(Qt.AlignRight|Qt.AlignVCenter); hv.addWidget(self.v2108_permission_note)
    l.addWidget(hero)

    stats=QGridLayout(); stats.setSpacing(12)
    c1,self.v2108_online_metric=self.stat_card("Connected Terminals","—","Live heartbeat",True); stats.addWidget(c1,0,0)
    c2,self.v2108_locked_metric=self.stat_card("Locked","—","Workstations secured"); stats.addWidget(c2,0,1)
    c3,self.v2108_issue_metric=self.stat_card("Attention","—","Offline, disabled or version mismatch"); stats.addWidget(c3,0,2)
    c4,ver=self.stat_card("Release",_version(),"Version mismatch detection"); stats.addWidget(c4,0,3)
    l.addLayout(stats)

    row=QHBoxLayout(); row.setSpacing(12)
    card=QFrame(); card.setObjectName("card"); cv=QVBoxLayout(card); cv.setContentsMargins(16,14,16,16); cv.setSpacing(10)
    top=QHBoxLayout(); sec=QLabel("Store Terminal Fleet"); sec.setObjectName("section"); top.addWidget(sec); top.addStretch()
    self.v2108_terminal_search=QLineEdit(); self.v2108_terminal_search.setPlaceholderText("Search name, asset, location, user, IP..."); self.v2108_terminal_search.setMaximumWidth(290); self.v2108_terminal_search.textChanged.connect(lambda *_:v2108_apply_terminal_filters(self)); top.addWidget(self.v2108_terminal_search)
    self.v2108_terminal_filter=QComboBox(); self.v2108_terminal_filter.addItems(["All Terminals","Online","Offline","Signed In","Locked","Disabled","Version Mismatch","Retired"]); self.v2108_terminal_filter.currentTextChanged.connect(lambda *_:v2108_apply_terminal_filters(self)); top.addWidget(self.v2108_terminal_filter)
    self.v2108_show_retired=QCheckBox("Show Retired"); self.v2108_show_retired.toggled.connect(lambda *_:v2108_refresh_command_center(self)); top.addWidget(self.v2108_show_retired)
    refresh=QPushButton("Refresh Live Status"); refresh.clicked.connect(lambda:v2108_refresh_command_center(self)); top.addWidget(refresh)
    diag=QPushButton("Diagnostics"); diag.clicked.connect(lambda:v2108_diagnostics(self)); top.addWidget(diag)
    cv.addLayout(top)
    note=QLabel("Rows stay fixed while heartbeats update. Old/offline Hub and terminal records can be permanently deleted directly; the workstation you are currently using is always protected.")
    note.setObjectName("subtitle"); note.setWordWrap(True); cv.addWidget(note)
    self.v2108_terminals=self.modern_table(["Terminal","Type","Location","Department","Asset Tag","Station/Lane","Computer","IP","Signed-in User","State","Connectivity","Version","Version Health","Latency","Last Seen"])
    self.v2108_terminals.setSortingEnabled(False)
    self.v2108_terminals.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    self.v2108_terminals.setMinimumWidth(0)
    self.v2108_terminals.itemSelectionChanged.connect(lambda:(v2108_update_action_buttons(self),v2108_refresh_admin_history(self)))
    self.v2108_terminals.itemDoubleClicked.connect(lambda *_:v2108_edit_identity(self))
    cv.addWidget(self.v2108_terminals,1)
    # Screen-safe controls: grid prevents right-edge clipping on smaller/scaled displays.
    actions=QGridLayout(); actions.setHorizontalSpacing(8); actions.setVerticalSpacing(8)
    self.v2108_edit_selected_btn=QPushButton("EDIT SELECTED")
    self.v2108_edit_selected_btn.setObjectName("primary")
    self.v2108_edit_selected_btn.clicked.connect(lambda:v2108_edit_identity(self))
    actions.addWidget(self.v2108_edit_selected_btn,0,0)
    self.v2108_lock_btn=QPushButton("Remote Lock"); self.v2108_lock_btn.clicked.connect(lambda:v2108_remote_lock(self)); actions.addWidget(self.v2108_lock_btn,0,1)
    self.v2108_signout_btn=QPushButton("Force Sign Out"); self.v2108_signout_btn.clicked.connect(lambda:v2108_force_signout(self)); actions.addWidget(self.v2108_signout_btn,0,2)
    self.v2108_restart_btn=QPushButton("Restart App"); self.v2108_restart_btn.clicked.connect(lambda:v2108_restart_remote(self)); actions.addWidget(self.v2108_restart_btn,1,0)
    self.v2108_disable_btn=QPushButton("Disable Terminal"); self.v2108_disable_btn.setObjectName("danger"); self.v2108_disable_btn.clicked.connect(lambda:v2108_toggle_disable(self)); actions.addWidget(self.v2108_disable_btn,1,1)
    self.v2108_remove_btn=QPushButton("Retire / Remove"); self.v2108_remove_btn.setObjectName("danger"); self.v2108_remove_btn.clicked.connect(lambda:v2108_remove_terminal(self)); actions.addWidget(self.v2108_remove_btn,1,2)
    self.v2108_delete_now_btn=QPushButton("DELETE OLD / STALE"); self.v2108_delete_now_btn.setObjectName("danger"); self.v2108_delete_now_btn.setToolTip("Permanently remove an old offline Hub/terminal record without first retiring it."); self.v2108_delete_now_btn.clicked.connect(lambda:v2108_delete_terminal_now(self)); actions.addWidget(self.v2108_delete_now_btn,2,0)
    self.v2108_restore_btn=QPushButton("Restore Retired"); self.v2108_restore_btn.clicked.connect(lambda:v2108_restore_terminal(self)); actions.addWidget(self.v2108_restore_btn,2,1)
    self.v2108_purge_btn=QPushButton("Permanent Purge"); self.v2108_purge_btn.setObjectName("danger"); self.v2108_purge_btn.clicked.connect(lambda:v2108_purge_terminal(self)); actions.addWidget(self.v2108_purge_btn,2,2)
    cv.addLayout(actions)
    mobilebar=QGridLayout(); mobilebar.setHorizontalSpacing(8); mobilebar.setVerticalSpacing(8);self.v2213_mobile_state=QLabel("Select a mobile terminal for Android controls");self.v2213_mobile_state.setObjectName("subtitle");mobilebar.addWidget(self.v2213_mobile_state,0,0,1,4)
    self.v2213_mobile_login_btn=QPushButton("MOBILE LOGIN ON/OFF");self.v2213_mobile_login_btn.clicked.connect(lambda:v2213_toggle_mobile_login(self));mobilebar.addWidget(self.v2213_mobile_login_btn,1,0)
    self.v2213_mobile_cache_btn=QPushButton("CLEAR MOBILE CACHE");self.v2213_mobile_cache_btn.clicked.connect(lambda:v2213_clear_mobile_cache(self));mobilebar.addWidget(self.v2213_mobile_cache_btn,1,1)
    self.v2213_mobile_revoke_btn=QPushButton("REVOKE MOBILE PAIRING");self.v2213_mobile_revoke_btn.setObjectName("danger");self.v2213_mobile_revoke_btn.clicked.connect(lambda:v2213_revoke_mobile_pairing(self));mobilebar.addWidget(self.v2213_mobile_revoke_btn,1,2)
    self.v2213_all_mobile_signout_btn=QPushButton("SIGN OUT ALL MOBILE");self.v2213_all_mobile_signout_btn.setObjectName("danger");self.v2213_all_mobile_signout_btn.clicked.connect(lambda:v2213_force_all_mobile_signout(self));mobilebar.addWidget(self.v2213_all_mobile_signout_btn,1,3);cv.addLayout(mobilebar)
    row.addWidget(card, 4)

    editor=QFrame(); editor.setObjectName("card"); ev=QVBoxLayout(editor); ev.setContentsMargins(16,14,16,16); ev.setSpacing(10)
    et=QLabel("Edit Selected Terminal"); et.setObjectName("section"); ev.addWidget(et)
    es=QLabel("Manage the permanent Hub-owned terminal profile. Identity and asset fields survive workstation restarts and never get overwritten by heartbeat traffic.")
    es.setObjectName("subtitle"); es.setWordWrap(True); ev.addWidget(es)
    ev.addWidget(QLabel("Terminal Name"))
    self.v2108_edit_name=QLineEdit(); self.v2108_edit_name.setPlaceholderText("Example: Front Register 1"); self.v2108_edit_name.setMaxLength(64); ev.addWidget(self.v2108_edit_name)
    ev.addWidget(QLabel("Terminal Type"))
    self.v2108_edit_type=QComboBox(); self.v2108_edit_type.addItems(TERMINAL_TYPES); ev.addWidget(self.v2108_edit_type)
    ev.addWidget(QLabel("Physical Location"))
    self.v2108_edit_location=QLineEdit(); self.v2108_edit_location.setPlaceholderText("Example: Front Counter"); self.v2108_edit_location.setMaxLength(160); ev.addWidget(self.v2108_edit_location)
    pair=QGridLayout(); pair.setHorizontalSpacing(8); pair.setVerticalSpacing(6)
    pair.addWidget(QLabel("Department"),0,0); pair.addWidget(QLabel("Asset Tag"),0,1)
    self.v2108_edit_department=QLineEdit(); self.v2108_edit_department.setPlaceholderText("Retail / Aquatics / Management"); self.v2108_edit_department.setMaxLength(120); pair.addWidget(self.v2108_edit_department,1,0)
    self.v2108_edit_asset_tag=QLineEdit(); self.v2108_edit_asset_tag.setPlaceholderText("DPN-POS-001"); self.v2108_edit_asset_tag.setMaxLength(80); pair.addWidget(self.v2108_edit_asset_tag,1,1)
    pair.addWidget(QLabel("Station / Lane"),2,0); pair.addWidget(QLabel("Assigned To"),2,1)
    self.v2108_edit_station=QLineEdit(); self.v2108_edit_station.setPlaceholderText("Lane 1 / Desk A"); self.v2108_edit_station.setMaxLength(120); pair.addWidget(self.v2108_edit_station,3,0)
    self.v2108_edit_assigned_to=QLineEdit(); self.v2108_edit_assigned_to.setPlaceholderText("Employee / team / department"); self.v2108_edit_assigned_to.setMaxLength(160); pair.addWidget(self.v2108_edit_assigned_to,3,1)
    pair.addWidget(QLabel("Display Order"),4,0); self.v2108_edit_sort=QSpinBox(); self.v2108_edit_sort.setRange(0,9990); self.v2108_edit_sort.setSingleStep(10); pair.addWidget(self.v2108_edit_sort,5,0)
    ev.addLayout(pair)
    ev.addWidget(QLabel("Management Notes"))
    self.v2108_edit_notes=QTextEdit(); self.v2108_edit_notes.setPlaceholderText("Purpose, assigned lane, hardware notes, service notes..."); self.v2108_edit_notes.setMaximumHeight(90); ev.addWidget(self.v2108_edit_notes)
    info=QGridLayout(); info.setHorizontalSpacing(10); info.setVerticalSpacing(8)
    info.addWidget(QLabel("Computer"),0,0); self.v2108_edit_computer=QLabel("—"); self.v2108_edit_computer.setTextInteractionFlags(Qt.TextSelectableByMouse); info.addWidget(self.v2108_edit_computer,0,1)
    info.addWidget(QLabel("IP"),1,0); self.v2108_edit_ip=QLabel("—"); self.v2108_edit_ip.setTextInteractionFlags(Qt.TextSelectableByMouse); info.addWidget(self.v2108_edit_ip,1,1)
    info.addWidget(QLabel("Signed-in User"),2,0); self.v2108_edit_user=QLabel("—"); info.addWidget(self.v2108_edit_user,2,1)
    info.addWidget(QLabel("Terminal ID"),3,0); self.v2108_edit_node=QLabel("—"); self.v2108_edit_node.setWordWrap(True); self.v2108_edit_node.setTextInteractionFlags(Qt.TextSelectableByMouse); info.addWidget(self.v2108_edit_node,3,1)
    ev.addLayout(info)
    self.v2108_save_identity_btn=QPushButton("SAVE TERMINAL SETTINGS"); self.v2108_save_identity_btn.setObjectName("primary"); self.v2108_save_identity_btn.clicked.connect(lambda:v2108_save_terminal_identity(self)); ev.addWidget(self.v2108_save_identity_btn)
    self.v2108_identity_btn=QPushButton("Focus Terminal Name"); self.v2108_identity_btn.clicked.connect(lambda:v2108_edit_identity(self)); ev.addWidget(self.v2108_identity_btn)
    ev.addStretch()
    row.addWidget(editor, 2)
    l.addLayout(row, 2)

    cmd=QFrame(); cmd.setObjectName("card"); qv=QVBoxLayout(cmd); qv.setContentsMargins(16,14,16,16)
    ct=QLabel("Remote Command Audit"); ct.setObjectName("section"); qv.addWidget(ct)
    cs=QLabel("Recent queued/completed terminal actions from the encrypted Store Hub command broker."); cs.setObjectName("subtitle"); qv.addWidget(cs)
    self.v2108_commands=self.modern_table(["Requested","Terminal","Command","Requested By","Status","Result"]); self.v2108_commands.setMaximumHeight(170); qv.addWidget(self.v2108_commands)
    l.addWidget(cmd)
    hist=QFrame(); hist.setObjectName("card"); hh=QVBoxLayout(hist); hh.setContentsMargins(16,14,16,16)
    ht=QLabel("Selected Terminal Administration History"); ht.setObjectName("section"); hh.addWidget(ht)
    hs=QLabel("Persistent edits, lifecycle changes and remote-management activity for the selected terminal."); hs.setObjectName("subtitle"); hh.addWidget(hs)
    self.v2108_admin_history=self.modern_table(["Time","Action","Details"]); self.v2108_admin_history.setMaximumHeight(170); hh.addWidget(self.v2108_admin_history)
    l.addWidget(hist)
    l.addWidget(_pairing_panel(self))
    wake_terminal_presence()
    QTimer.singleShot(0, lambda:v2108_refresh_command_center(self))
    QTimer.singleShot(0, lambda:v2108_update_action_buttons(self))
    # Keep every command-center panel reachable on smaller/scaled monitors.
    return make_scroll_area(w, horizontal=True)


class TerminalAdminDisabledDialog(QDialog):
    """Application-modal administrative disable screen with Sales Lead+ override."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._allowed_close=False
        self.setWindowTitle("DPN Aqua Labs — Terminal Disabled")
        self.setWindowModality(Qt.ApplicationModal)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        fit_dialog_to_screen(self,parent,540,560,minimum_width=320,minimum_height=340)
        self.setStyleSheet("""
            QDialog{background:#08080D;color:#F5F3FF;font-family:'Segoe UI'}
            QFrame{background:#141017;border:1px solid #7F1D1D;border-radius:18px}
            QLineEdit{background:#0B0B10;color:white;border:1px solid #4C1D95;border-radius:9px;padding:11px;font-size:15px}
            QPushButton{background:#8B5CF6;color:white;border:0;border-radius:9px;padding:11px;font-weight:900}
        """)
        outer=QVBoxLayout(self); card=QFrame(); lay=QVBoxLayout(card); lay.setContentsMargins(30,28,30,28); lay.setSpacing(12)
        icon=QLabel("⛔"); icon.setAlignment(Qt.AlignCenter); icon.setStyleSheet("font-size:42px"); lay.addWidget(icon)
        title=QLabel("TERMINAL DISABLED"); title.setAlignment(Qt.AlignCenter); title.setStyleSheet("font-size:26px;font-weight:950;color:#FCA5A5"); lay.addWidget(title)
        sub=QLabel("Store management disabled this workstation. DPN Aqua Labs remains connected so the Hub can re-enable it remotely."); sub.setWordWrap(True); sub.setAlignment(Qt.AlignCenter); lay.addWidget(sub)
        mgr=QLabel("Sales Lead or higher may reactivate locally with their own username and PIN."); mgr.setWordWrap(True); mgr.setAlignment(Qt.AlignCenter); mgr.setStyleSheet("color:#C4B5FD;font-weight:800"); lay.addWidget(mgr)
        self.username=QLineEdit(); self.username.setPlaceholderText("Manager username"); lay.addWidget(self.username)
        self.pin=QLineEdit(); self.pin.setPlaceholderText("Manager PIN"); self.pin.setEchoMode(QLineEdit.Password); lay.addWidget(self.pin)
        self.message=QLabel(""); self.message.setAlignment(Qt.AlignCenter); self.message.setStyleSheet("color:#FCA5A5;font-weight:800"); lay.addWidget(self.message)
        btn=QPushButton("MANAGER REACTIVATE"); btn.clicked.connect(lambda:TerminalAdminDisabledDialog.manager_reactivate(self)); self.pin.returnPressed.connect(lambda:TerminalAdminDisabledDialog.manager_reactivate(self)); lay.addWidget(btn)
        outer.addWidget(make_scroll_area(card),1)

    def manager_reactivate(self):
        username=self.username.text().strip(); pin=self.pin.text().strip()
        try:
            with Session() as s:
                emp=s.query(Employee).filter(func.lower(Employee.username)==username.lower(),Employee.active==True).first()
                if emp and verify_employee_pin(emp,pin) and str(emp.role or "") in MANAGEMENT_ROLES:
                    if employee_uses_legacy_pin(emp):set_employee_pin(emp,pin);s.info["skip_revision"]=True;s.commit()
                    eid=int(emp.id); name=str(emp.name or emp.username); role=str(emp.role)
                else: eid=None
            if eid is not None:
                set_presence_disabled(False)
                _audit(eid,"TERMINAL_REACTIVATED",f"{name} ({role}) locally reactivated a disabled terminal.")
                self.allow_close(); return
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        self.pin.clear(); self.message.setText("Override denied. Use an active Sales Lead-or-higher account and correct PIN.")

    def allow_close(self):
        self._allowed_close=True
        super().accept()

    def reject(self):
        if self._allowed_close: super().reject()

    def closeEvent(self,event):
        if self._allowed_close: event.accept()
        else: event.ignore()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape and not self._allowed_close:
            event.ignore(); return
        super().keyPressEvent(event)


def _ensure_disabled_dialog(app, parent=None):
    dlg=getattr(app,"_dpn_disabled_dialog",None)
    if dlg is not None:
        try: dlg.show(); dlg.raise_(); dlg.activateWindow()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        return dlg
    dlg=TerminalAdminDisabledDialog(parent)
    app._dpn_disabled_dialog=dlg
    dlg.finished.connect(lambda *_: setattr(app,"_dpn_disabled_dialog",None))
    dlg.show(); dlg.raise_(); dlg.activateWindow()
    return dlg


def _close_disabled_dialog(app):
    dlg=getattr(app,"_dpn_disabled_dialog",None)
    if dlg is not None:
        try: dlg.allow_close()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        app._dpn_disabled_dialog=None


def _apply_identity(payload):
    cfg=load_config(); net=cfg.setdefault("network",{})
    name=str((payload or {}).get("node_name") or "").strip(); role=str((payload or {}).get("node_role") or "").strip()
    if name: net["node_name"]=name
    if role: net["node_role"]=role
    save_config(cfg); wake_terminal_presence()


def _restart_application(app, command_id=""):
    try:
        if getattr(sys,"frozen",False):
            program=sys.executable; args=[]
        else:
            program=sys.executable; args=[str(Path(__file__).resolve().parents[1]/"launcher.py")]
        result=QProcess.startDetached(program,args)
        ok=bool(result[0]) if isinstance(result,tuple) else bool(result)
        if command_id: ack_presence_command(command_id,"COMPLETED" if ok else "FAILED","Application restart launched" if ok else "Could not start replacement process")
        if ok: QTimer.singleShot(150,app.quit)
        return ok
    except Exception as ex:
        if command_id: ack_presence_command(command_id,"FAILED",str(ex))
        return False


def v2108_force_sign_out_local(self, command_id=""):
    try:
        dlg=getattr(self,"_terminal_lock_dialog",None)
        if dlg is not None:
            dlg._unlocked=True; dlg.accept()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    if command_id: ack_presence_command(command_id,"COMPLETED","Employee session forced to sign-in screen")
    _audit(getattr(getattr(self,"e",None),"id",None),"REMOTE_FORCE_SIGN_OUT","Store Network remotely forced this employee session to sign out.")
    self._stop_session_services(); set_presence_user(""); self.hide()
    app=QApplication.instance()
    if app is not None: app._dpn_main_window=None
    from .main import Login, Main
    login=Login()
    if login.exec()==QDialog.Accepted and login.emp:
        set_presence_user(login.emp.name)
        replacement=Main(login.emp)
        if app is not None: app._dpn_main_window=replacement
        replacement.show(); self.deleteLater(); return
    if app is not None: app.quit()


def v2108_handle_remote_command(self, cmd: dict):
    action=str(cmd.get("action") or "").upper(); cid=str(cmd.get("command_id") or ""); requested_by=str(cmd.get("requested_by") or "Store Management")
    if action=="LOCK_TERMINAL":
        ack_presence_command(cid,"COMPLETED",f"Terminal lock accepted from {requested_by}")
        _audit(getattr(self.e,"id",None),"REMOTE_TERMINAL_LOCK",f"Remote terminal lock requested by {requested_by}.")
        QTimer.singleShot(0,lambda:self.lock_terminal()); return
    if action=="FORCE_SIGN_OUT":
        QTimer.singleShot(0,lambda:v2108_force_sign_out_local(self,cid)); return
    if action=="RESTART_APP":
        _audit(getattr(self.e,"id",None),"REMOTE_APP_RESTART",f"Remote application restart requested by {requested_by}.")
        QTimer.singleShot(0,lambda:_restart_application(QApplication.instance(),cid)); return
    if action=="DISABLE_TERMINAL":
        try:
            dlg=getattr(self,"_terminal_lock_dialog",None)
            if dlg is not None: dlg._unlocked=True; dlg.accept()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        set_presence_disabled(True); ack_presence_command(cid,"COMPLETED",f"Terminal disabled by {requested_by}")
        _audit(getattr(self.e,"id",None),"REMOTE_TERMINAL_DISABLED",f"Terminal disabled remotely by {requested_by}.")
        _ensure_disabled_dialog(QApplication.instance(),self); return
    if action=="ENABLE_TERMINAL":
        set_presence_disabled(False); ack_presence_command(cid,"COMPLETED",f"Terminal enabled by {requested_by}")
        _audit(getattr(self.e,"id",None),"REMOTE_TERMINAL_ENABLED",f"Terminal enabled remotely by {requested_by}.")
        _close_disabled_dialog(QApplication.instance()); return
    if action=="SET_IDENTITY":
        _apply_identity(cmd.get("payload") or {}); ack_presence_command(cid,"COMPLETED","Terminal identity updated")
        _audit(getattr(self.e,"id",None),"TERMINAL_IDENTITY_UPDATED",f"Terminal identity updated remotely by {requested_by}.")
        return
    ack_presence_command(cid,"FAILED",f"Unsupported command: {action}")


def dispatch_application_commands(app):
    """Application-level command pump; survives sign-out/login windows."""
    commands=pop_presence_commands()
    if not commands:
        if is_presence_disabled(): _ensure_disabled_dialog(app,getattr(app,"_dpn_main_window",None))
        return
    main=getattr(app,"_dpn_main_window",None)
    active_main=main if main is not None and getattr(main,"isVisible",lambda:False)() else None
    for cmd in commands:
        action=str(cmd.get("action") or "").upper(); cid=str(cmd.get("command_id") or ""); requested_by=str(cmd.get("requested_by") or "Store Management")
        if active_main is not None:
            v2108_handle_remote_command(active_main,cmd)
            # Force sign-out/restart can invalidate the current Main instance.
            if action in {"FORCE_SIGN_OUT","RESTART_APP"}: break
            continue
        if action=="SET_IDENTITY":
            _apply_identity(cmd.get("payload") or {}); ack_presence_command(cid,"COMPLETED","Terminal identity updated at sign-in screen")
        elif action=="DISABLE_TERMINAL":
            set_presence_disabled(True); ack_presence_command(cid,"COMPLETED",f"Terminal disabled by {requested_by}"); _ensure_disabled_dialog(app,None)
        elif action=="ENABLE_TERMINAL":
            set_presence_disabled(False); ack_presence_command(cid,"COMPLETED",f"Terminal enabled by {requested_by}"); _close_disabled_dialog(app)
        elif action=="RESTART_APP":
            _restart_application(app,cid); break
        elif action in {"LOCK_TERMINAL","FORCE_SIGN_OUT"}:
            # The sign-in screen is already a locked/signed-out security boundary.
            ack_presence_command(cid,"COMPLETED","Terminal already at secure sign-in screen")
        else:
            ack_presence_command(cid,"FAILED",f"Unsupported command: {action}")



def _rewire_session_controls_v2108(self):
    """Final safety wiring for Sign Out and Lock Terminal controls."""
    for btn in self.findChildren(QPushButton):
        try:
            text=(btn.text() or "").strip().upper()
            if text == "SIGN OUT":
                try: btn.clicked.disconnect()
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
                btn.clicked.connect(self.sign_out)
                btn.setToolTip("Sign out and return to the DPN Aqua Labs login screen")
            elif "LOCK TERMINAL" in text:
                try: btn.clicked.disconnect()
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
                btn.clicked.connect(self.lock_terminal)
                btn.setToolTip("Lock this terminal • employee PIN or Sales Lead+ override • Ctrl+L")
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def _install_terminal_shortcuts_v2108(self):
    """Install the one supported local lock control; older duplicate controls were removed."""
    try:
        if not getattr(self, "_v2108_lock_button", None):
            btn=QPushButton("🔒 LOCK TERMINAL", self)
            btn.setObjectName("secondary")
            btn.setToolTip("Lock this terminal • Ctrl+L")
            btn.clicked.connect(self.lock_terminal)
            self.statusBar().addPermanentWidget(btn)
            self._v2108_lock_button=btn
        shortcut=QShortcut(QKeySequence("Ctrl+L"), self)
        shortcut.activated.connect(self.lock_terminal)
        self._v2108_lock_shortcut=shortcut
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def _expose_terminal_center_v2108(self):
    """Make the command center unmistakably visible in the existing Administration navigation."""
    try:
        btn=self.nav_buttons.get("Store Network")
        if btn:
            btn.setText("Terminal Command Center")
            btn.setToolTip("Live terminals, users, status, naming and remote controls")
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

def page_v2108(self,name):
    if name=="Store Network": return network_center_v2108(self)
    return self._v2108_old_page(name)


def apply_modern_ui_v2108(Main):
    Main._v2108_old_page=Main.page
    Main.page=page_v2108
    Main.v2108_refresh_command_center=v2108_refresh_command_center
    Main.v2108_selected_node_id=v2108_selected_node_id
    Main.v2108_selected_terminal=v2108_selected_terminal
    Main.v2108_update_action_buttons=v2108_update_action_buttons
    Main.v2108_remote_lock=v2108_remote_lock
    Main.v2108_force_signout=v2108_force_signout
    Main.v2108_restart_remote=v2108_restart_remote
    Main.v2108_toggle_disable=v2108_toggle_disable
    Main.v2108_edit_identity=v2108_edit_identity
    Main.v2108_diagnostics=v2108_diagnostics
    Main.v2108_remove_terminal=v2108_remove_terminal
    Main.v2108_restore_terminal=v2108_restore_terminal
    Main.v2108_purge_terminal=v2108_purge_terminal
    Main.v2108_delete_terminal_now=v2108_delete_terminal_now
    Main.v2108_apply_terminal_filters=v2108_apply_terminal_filters
    Main.v2108_refresh_admin_history=v2108_refresh_admin_history
    Main.v2108_refresh_command_history=v2108_refresh_command_history
    Main.v2108_handle_remote_command=v2108_handle_remote_command
    Main.v2108_force_sign_out_local=v2108_force_sign_out_local
    Main.v2108_load_terminal_editor=v2108_load_terminal_editor
    Main.v2108_save_terminal_identity=v2108_save_terminal_identity

    old_init=Main.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw)
        self._v2108_terminal_cache={}
        self._v2108_terminal_order=[]
        self._v2108_last_history_refresh=0.0
        self._v2108_last_forced_presence=0.0
        _expose_terminal_center_v2108(self)
        _install_terminal_shortcuts_v2108(self)
        _rewire_session_controls_v2108(self)
        self.v2108_center_timer=QTimer(self)
        self.v2108_center_timer.timeout.connect(lambda:v2108_refresh_command_center(self) if getattr(self,"current_page","")=="Store Network" else None)
        self.v2108_center_timer.start(1500)
        if is_presence_disabled(): QTimer.singleShot(0,lambda:_ensure_disabled_dialog(QApplication.instance(),self))
        QTimer.singleShot(0,lambda:v2108_refresh_command_center(self))
    Main.__init__=init
